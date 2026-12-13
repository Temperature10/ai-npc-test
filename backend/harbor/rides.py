"""Local, player-driven harbor rentals. Only helm inputs cross the wire."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from math import atan2, ceil, cos, dist, exp, pi, sin, tau

from . import ride_guide as guide
from .gangway import JETTY, Crossing, boardwalk
from .map import harbor
from .solids import buckets, nearest, surface

# Surveyed centre lines are just hints for the compass. Never used for motion.
ROAD = ((-142, -56), (-152, -63), (-182, -93), (-186, -99), (-181, -101),
        (-165, -101), (-146, -97), (-135, -92), (-125, -90), (-110, -94),
        (-81, -96), (-69, -95), (-52, -88), (-43, -82), (-38, -76),
        guide.FORK)


def agency_road():
    # Leave the starting footpath and guide clear. Follow the avenue to the market.
    x, z = harbor().points["agency"]
    return ((x + 1.35, z - 2.75), (-42.06, 13.83), (-54.95, 9.24), (-68.16, 1.93),
            (-82.27, -8.96), (-99.22, -23.93), (-130.51, -41.75), (-142.23, -52.46),
            *ROAD[1:])


BAY = ((39.7, 59.6), (44, 48), (66, 37), (70.5, 26), (70, 17), (74, 10))
PATHS = {"agency": agency_road(), "shop": ROAD, "pier": BAY, "cafe": BAY[::-1]}
DEST = {"agency": "workshop", "shop": "workshop", "pier": "cafe", "cafe": "pier"}
PARKED = ("agency", "pier")
# Moorings in promenade.js and coast/Launches.tsx. Include fenders, yaw and swell.
SHIPS = ((4, 10, 5.6), (13, 5, 5.6), (27, 24, 5.6), (41, 25, 5.6),
         (61, 28, 5.6), (81, 34, 5.6), (104, 38, 5.6), (16, 41, 5.6),
         (80, 18, 5.6), (71, 80, 5.6), (93, 91, 5.6), (32.88, 57.5, 3.6),
         (46.6, 59.9, 3.5), (19.2, 3.86, 3.4), (-3.6, 12.6, 3.2),
         (48, 8.6, 3.4), (58.3, 12.1, 3.7), (22, 36.5, 3.4),
         (106, 8, 4.2), (84, 6, 3.3))
DECKS = ((37, 66, .16, 5.2, 2.55), (74, 4, .26, 5.7, 2.8))


@lru_cache(maxsize=1)
def channel():
    # Trace the bay along the real OSM shoreline, then close at the outer moorings.
    ring = [*harbor().data["shore"][15:34], (109, 52), (104, 72), (70, 73)]
    return tuple(zip(ring, ring[1:] + ring[:1]))


def afloat(p, radius):
    x, z = p
    for a, b, r in SHIPS:
        if (a - x)**2 + (b - z)**2 < (radius + r)**2:
            return False
    for a, b, angle, width, depth in DECKS:
        u = (x - a)*cos(angle) - (z - b)*sin(angle)
        v = (x - a)*sin(angle) + (z - b)*cos(angle)
        if abs(u) < width + radius and abs(v) < depth + radius:
            return False
    inside = False
    for a, b in channel():
        if (a[1] > z) != (b[1] > z) and x < a[0] + (b[0]-a[0])*(z-a[1])/(b[1]-a[1]):
            inside = not inside
        if dist(p, nearest(p, a, b)) < radius:
            return False
    return inside


def offset(p, yaw, along, side=0.):
    return p[0]+sin(yaw)*along+cos(yaw)*side, p[1]+cos(yaw)*along-sin(yaw)*side


def clear(p, yaw, boat, pedestrians=()):
    if boat:
        # Three overlapping hull disks, plus the two swept paddle blades.
        return (all(afloat(offset(p, yaw, t), .86) for t in (-1.1, 0, 1.1))
                and all(afloat(offset(p, yaw, 0, t), .58) for t in (-1.65, 1.65)))
    floor = surface()
    # On broad quays the 1 m pedestrian raster leaves unmarked strips
    # between parallel lanes. Allow a shoulder but never drive into the bay.
    x, z = round(p[0]), round(p[1])
    if (x, z) not in floor.cells and not any(
            (u, v) in floor.cells and dist(p, (u, v)) < 1.85
            for u in range(x-2, x+3) for v in range(z-2, z+3)):
        return False
    if x >= -18 and z >= -40:
        shore = harbor().data["shore"]
        if any(dist(p, nearest(p, a, b)) < 1.36 for a, b in zip(shore, shore[1:])):
            return False
    for t in (-.54, 0., .54):
        q = offset(p, yaw, t)
        if guide.blocks(q) or any(dist(q, other) < 1.32 for other in pedestrians):
            return False
        if any(w.gap(q) < .86 for k in buckets(q, q, .9) for w in floor.index.get(k, ())):
            return False
    return True


def heading(path):
    (x, z), (a, b) = path[:2]
    return atan2(a-x, b-z)


def at_pickup(w, site, body):
    # Approach the parked kart itself, or the street end of the boat's gangway.
    point = PATHS[site][0] if site == "agency" else w.map.points[site]
    # Both walkers may finish on adjacent cells when one occupies the meeting point.
    return (not body.dock and dist(body.pos, point) <= 4.6
            and not surface().barrier(body.pos, point))


def parked_vehicles(w):
    for site in PARKED:
        boat = site in JETTY
        if w.ride and w.ride.boat == boat:
            continue
        path = PATHS[site]
        available = not (w.ride or w.companion or w.chatting or "player" in w.seating.occupied)
        yield {"site": site, "mode": "boat" if boat else "kart",
               "mooring": (path[0], heading(path)), "dock_link": JETTY.get(site),
               "ready": available and at_pickup(w, site, w.player)}


def approach(x, goal, change):
    return max(x-change, min(x+change, goal))


def landing(origin, taken, allow):
    """Find a street cell connected to the landing. Never exit into water or a prop."""
    floor = surface()
    x, z = origin
    places = [(a, b) for a in range(round(x)-4, round(x)+5)
              for b in range(round(z)-4, round(z)+5) if (a, b) in floor.cells]
    for cell in sorted(places, key=lambda c: dist(origin, floor.at(c))):
        q = floor.at(cell)
        if (not floor.barrier(origin, q) and all(dist(q, v) >= 1.03 for v in taken)
                and allow(q)):
            return q
    raise ValueError("落脚点有人，请稍等一下或换个停车位置。")


@dataclass
class Rental:
    key: str
    site: str
    guest: str
    active: bool = False
    arrived: bool = False
    speed: float = 0.
    steering: float = 0.
    thrust: float = 0.
    brake: bool = False
    drift: bool = False
    slip: float = 0.
    stroke: float = 0.
    pull: float = 0.
    metres: float = 0.
    blocked: float = 0.
    idle: float = 0.
    visited: bool = False
    relayed: bool = False
    returning: bool = False
    looped: bool = False
    breadcrumbs: list = field(default_factory=list)
    crossing: Crossing | None = None

    @property
    def path(self):
        if self.boat:
            return PATHS[self.site]
        if self.returning or self.looped:
            return guide.RETURN
        return PATHS[self.site] + (guide.WEST if self.relayed else guide.EAST)

    @property
    def notice(self):
        return "delivery:" + self.key + ":v1"

    def route_view(self, w):
        if self.crossing:
            return {"crossing": "exit" if self.crossing.leaving else "board",
                    "mooring": self.crossing.boat, "busy_deck": self.crossing.blocked >= 1.2,
                    "dock_link": JETTY[self.crossing.site]}
        if self.boat and not self.active:
            return {"dock_link": JETTY[self.site]}
        if not self.active:
            return {}
        path = self.path
        cue = guide.instruction(w.player.pos, w.player.yaw, path, self.boat, self.returning, self.arrived)
        if self.arrived and self.boat and not self.dock(w.player.pos):
            cue = "可以自由划行，回任一泊位都能上岸。"
        elif self.arrived and not self.boat and dist(w.player.pos, guide.UNLOAD)>4.:
            cue = "已到过卸货区，路边停稳就能下车。"
        if self.visited and not self.relayed and not self.arrived:
            cue = "正门有台阶，不能卸货。核对一下工坊消息。"
        if self.blocked:
            cue = "先倒划，留出转向的空间。" if self.boat else "先直线倒车，离开障碍再转向。"
        if self.speed < -.2 and not self.boat:
            cue = "箱子我扶好了，慢慢倒。" if self.guest else "留意车尾，慢慢倒。"
        return {"cue": cue, **({} if self.boat else {
            "notice": self.notice, "relayed": self.relayed, "visited": self.visited,
            "returning": self.returning, "gates": guide.GATES,
            "turn": guide.FORK, "visitor": guide.VISIT, "unload": guide.UNLOAD})}

    def remember(self, w, text, event, place, source="WITNESS"):
        if self.guest:
            w.people[self.guest].memory.add(
                text, source, w.tick, w.stamp, private_with_player=True, seen_by=[self.guest],
                topic_tags=["ride", self.mode], event_id=self.key + ":" + event,
                event_day=w.date, event_location=place)

    def relay(self, w, req):
        if (self.boat or req.target != self.guest or req.ticket != self.notice
                or self.relayed or self.arrived):
            raise ValueError("此行没有可转告给这位乘客的新消息。")
        self.relayed = True
        self.remember(w, "联络官转告我，这一趟要把仪器箱送到工坊侧门卸货区。",
                      "relay", "workshop", "HEARSAY")
        text = ("已标出侧门，沿黄线进卸货区。" if not self.guest else
                w.people[self.guest].name + " · " + (
                    "改口改口！正门不收货，去侧门！" if self.guest == "nicole"
                    else "收到，改走工坊侧门。"))
        if self.visited:
            self.returning = True
        return self.record(w, "relay" if self.guest else "mark_gate", text,
                           ticket=self.notice, recipient=self.guest or "player")


    @property
    def boat(self):
        return self.site in JETTY

    @property
    def mode(self):
        return "boat" if self.boat else "kart"

    def dock(self, p):
        return next((k for k in ("pier", "cafe") if dist(PATHS[k][0], p) <= 2.8
                     and dist(JETTY[k][-1], p) <= 3.55), "")

    def record(self, w, event, text, **extra):
        receipt = dict(event=event, trip=self.key, mode=self.mode, guest=self.guest,
                       origin=self.site, position=tuple(round(a, 2) for a in w.player.pos),
                       metres=round(self.metres, 2), **extra)
        w.log("ride", text, **receipt)
        return {"ride_event": receipt, "text": text}

    def present(self, w, who=""):
        body = w.people[who].body if who else w.player
        return at_pickup(w, self.site, body)

    def view(self, w):
        return {"id": self.key, "site": self.site, "mode": self.mode, "guest": self.guest,
                "active": self.active, "arrived": self.arrived, "destination": DEST[self.site],
                "dock": self.dock(w.player.pos) if self.active and self.boat else "",
                "path": self.path, **self.route_view(w), "ready": self.active or self.present(w),
                "waiting": bool(self.guest and not self.active and not self.present(w, self.guest)),
                "blocked": self.blocked > 0, "metres": round(self.metres, 1),
                **self.motion()}

    def motion(self):
        return {"speed": round(self.speed, 3), "stroke": round(self.stroke, 4),
                "steer": self.steering, "rowing": self.pull, "brake": self.brake,
                "slip": round(self.slip, 3)}

    def resident(self, w, person, dt):
        body = person.body
        person.hold = w.tick + 3
        if self.crossing:
            person.activity = "走过跳板"
        elif self.active:
            person.activity = "和你划船" if self.boat else "坐在副驾"
        elif self.present(w, person.id):
            body.stop()
            body.face(w.player.pos)
            person.activity = "在等你出发"
        else:
            body.plan(w.map.points[self.site])
            body.advance(dt * 18.)
            person.activity = "去和你会合"

    def others(self, w):
        return [p.body.pos for who, p in w.people.items() if who != self.guest]

    def board(self, w):
        if self.active or not self.present(w):
            raise ValueError("先到出发点再上车或登艇。")
        if self.guest and not self.present(w, self.guest):
            raise ValueError("同行者还在路上。")
        path = PATHS[self.site]
        p, yaw = path[0], heading(path)
        if not clear(p, yaw, self.boat, self.others(w)):
            raise ValueError("出发点有人经过，稍等一下再试。")
        crossing = boardwalk(w, self.guest, self.site, (p, yaw)) if self.boat else None
        w.stop()
        if not w.ride:
            w.ride = self
            self.record(w, "reserve", "在" + w.map.name(self.site) + "就近出发。")
        if crossing:
            self.crossing = crossing
            return self.record(w, "boarding", "正在登艇。")
        return self.start(w, p, yaw)

    def cross(self, w, dt):
        crossing = self.crossing
        if not crossing.step(w, dt):
            # A wandering pedestrian may pause on a gangway. Let the player
            # abort safely instead of pushing them off the landing.
            return
        self.crossing = None
        if crossing.leaving:
            for body, _ in crossing.paths:
                body.stop()
                body.dock = None
            if self.guest:
                w.player.face(w.people[self.guest].body.pos)
                w.people[self.guest].body.face(w.player.pos)
            self.release(w, False, crossing.site, travelled=True)
        else:
            self.start(w, *crossing.boat)

    def start(self, w, p, yaw):
        self.active = True
        w.player.stop()
        w.player.pos, w.player.yaw = p, yaw
        self.breadcrumbs.append(p)
        self.remember(w, "我和联络官从" + w.map.name(self.site) +
                      ("上艇，联络官掌舵，我配合划桨。" if self.boat else "上车，联络官开卡丁车，我坐副驾。"),
                      "board", self.site)
        w.player.dock = w.map.points[self.site] if self.boat else None
        w.update_bumpers()
        if self.guest:
            w.people[self.guest].body.stop()
            self.seat_guest(w)
        return self.record(w, "board", "已登艇，按 W 划桨。" if self.boat else "已上车，按 W 起步。")

    def seat_guest(self, w):
        body = w.people[self.guest].body
        body.pos = offset(w.player.pos, w.player.yaw, .68 if self.boat else -.18,
                          0 if self.boat else -.34)
        body.yaw, body.dock = w.player.yaw, w.player.dock
        body.moving = w.player.moving

    def finish(self, w, cancel):
        destination = self.site
        if self.crossing and cancel:
            self.crossing = None
            self.active = True  # use the same verified recovery landing as an underway trip
        if self.active:
            if not cancel and abs(self.speed) > .48:
                raise ValueError("按住空格停稳，再按 R。")
            origin = w.map.points[self.site]
            if not cancel:
                if self.boat:
                    destination = self.dock(w.player.pos)
                    if not destination:
                        raise ValueError("靠近码头或茶座的泊位再上岸。按 X 可返回出发点。")
                    origin = w.map.points[destination]
                else:
                    origin, destination = w.player.pos, w.map.near(w.player.pos, 5.)
                    if dist(origin, guide.UNLOAD) < 3.:
                        destination = "workshop"
            taken = self.others(w)
            if not self.boat:
                taken.extend(disc.pos for disc in w.parked_bumpers)
            ramp = JETTY[destination][0] if self.boat and not cancel else None
            foot = landing(origin, taken, lambda q: not ramp or not surface().barrier(ramp, q))
            if self.guest:
                other = landing(origin, [*taken, foot], lambda q: dist(q, foot) <= 3.5 and
                                (not ramp or (not surface().barrier(ramp, q)
                                 and dist(foot, nearest(foot, ramp, q)) >= .95)))
            if ramp:
                self.crossing = boardwalk(w, self.guest, destination, (w.player.pos, w.player.yaw),
                                          [foot, other] if self.guest else [foot])
                self.halt()
                self.active = False
                result = self.record(w, "docking", "已靠泊，正在上岸。", landing=destination)
                result["track"] = self.breadcrumbs
                return result
            if self.guest:
                body = w.people[self.guest].body
                body.stop()
                body.pos, body.dock = other, None
                body.face(foot)
            w.player.pos, w.player.dock = foot, None
            if self.guest:
                w.player.face(other)
        return self.release(w, cancel, destination, travelled=self.active)

    def release(self, w, cancel, destination, *, travelled):
        if self.guest:
            person = w.people[self.guest]
            if self.guest not in w.seating.occupied:
                person.body.stop()
            person.hold = w.tick + 42
            person.activity = "稍作停留"
        w.stop()
        w.ride = None
        w.update_bumpers()
        text = ("已返回出发点。" if self.active else "已取消行程。") if cancel else (
            "已在" + w.map.name(destination) + "上岸。" if self.boat else "已停车，恢复步行。")
        if travelled:
            self.remember(w, ("我们取消了行程，返回出发点。" if cancel else
                              "我和联络官" + ("一起上岸了。" if self.boat else "停好卡丁车下车了。")),
                          "cancel" if cancel else "leave", destination)
        result = self.record(w, "cancel" if cancel else "leave", text,
                             landing=destination if travelled else "", arrived=self.arrived,
                             visited_front=self.visited, informed=self.relayed)
        if self.breadcrumbs:
            result["track"] = self.breadcrumbs
        return result

    def halt(self):
        self.speed = self.slip = self.steering = self.thrust = self.pull = 0.
        self.brake = self.drift = False

    def tick(self, w, dt):
        self.idle += dt
        if self.idle > .85 and (self.steering or self.thrust or self.brake):
            # Never latch a key when a tab vanishes or an input packet is lost.
            self.halt()
        self.blocked = max(0., self.blocked - dt)
        others = self.others(w)
        before = w.player.pos, w.player.yaw
        count = ceil(dt / .0125)
        for _ in range(count):
            self.integrate(w.player, dt/count, others)
        w.player.moving = before != (w.player.pos, w.player.yaw)
        if self.guest:
            self.seat_guest(w)
        goal = DEST[self.site]
        if dist(w.player.pos, self.breadcrumbs[-1]) >= 1.:
            self.breadcrumbs.append(tuple(round(a, 2) for a in w.player.pos))
            if len(self.breadcrumbs) > 2048:
                self.breadcrumbs = self.breadcrumbs[::2]
        if not self.arrived and ((self.dock(w.player.pos) == goal and abs(self.speed) <= .48)
                                 if self.boat else guide.relocate(self, w)):
            self.arrived = True
            self.returning = False
            location = w.map.name(goal) + ("" if self.boat else "卸货区")
            self.record(w, "arrive", "抵达" + location, destination=goal,
                        gate=goal if self.boat else "unload", informed=self.relayed)
            self.remember(w, "我和联络官一起到达了" + location + "。", "arrive", goal)

    def integrate(self, driver, dt, others):
        throttle = 0. if self.brake else self.thrust
        steer = self.steering
        if self.boat:
            # One powered catch and a gliding recovery per complete stroke.
            if self.pull:
                limit = int(self.stroke) + 1
                self.stroke += dt * (.94 if self.pull > 0 else .72)
                power = max(0., sin(tau * self.stroke))
                self.speed += dt * self.pull * (10.5 if self.pull > 0 else 7.) * power
                if not throttle and self.stroke >= limit:
                    self.stroke, self.pull = float(limit), 0.
            self.speed *= exp(-dt * (.26 + .065 * abs(self.speed)))
            self.speed = approach(self.speed, 0., dt * (5.8 if self.brake else .09))
            turn = -steer * (1.17 - .036 * abs(self.speed))
        else:
            sliding = self.drift and abs(self.speed) > 3. and not self.brake
            if self.brake:
                self.speed = approach(self.speed, 0., 15. * dt)
            elif throttle:
                acceleration = 12. if self.speed * throttle < 0 else 6.8
                self.speed = approach(self.speed, throttle * (11.5 if throttle > 0 else 4.5),
                                      dt * acceleration * abs(throttle))
            else:
                self.speed = approach(self.speed, 0., dt * (1.8 + .16 * abs(self.speed)))
            turn = -steer * (1.65 if sliding else 1.48 - .041 * abs(self.speed))
            if self.speed < -.1:
                turn = -turn
            self.slip = approach(self.slip, -.42 * turn if sliding else 0., dt * 2.2)
            if sliding:
                self.speed *= exp(-dt * .38)
        yaw = driver.yaw + turn * dt
        if turn and not clear(driver.pos, yaw, self.boat, others):
            yaw = driver.yaw
            self.blocked = .62
        driver.yaw = (yaw + pi) % tau - pi
        if not self.speed:
            return
        stride = self.speed * dt
        target = offset(driver.pos, yaw + self.slip, stride)
        if clear(target, yaw, self.boat, others):
            driver.pos = target
            self.metres += abs(stride)
        else:
            self.speed = self.slip = 0.
            self.blocked = .62


COMMANDS = frozenset({"ride", "board", "drive", "relay_ride", "leave_ride", "cancel_ride"})


def execute(w, req):
    trip = w.ride
    direct = req.kind == "board" and not req.trip
    if req.kind == "ride" or direct:
        if trip or w.companion or w.chatting or "player" in w.seating.occupied:
            raise ValueError("请先起身并结束当前交谈或同行。")
        if req.target not in PATHS or (req.guest and req.guest not in w.people):
            raise ValueError("出发点或同行者无效。")
        trip = Rental(req.request_id, req.target, req.guest)
        if direct:
            if req.target not in PARKED or req.guest:
                raise ValueError("请走到停放的车船旁独自出发，邀请同行者请按 T。")
            return trip.board(w)
        if trip.present(w):
            w.stop()
        else:
            w.navigate(req.target)
        if req.guest:
            w.interrupt(req.guest)
            person = w.people[req.guest]
            w.seating.leave(req.guest, person.body)
            person.busy = True
        w.ride = trip
        if trip.site == "shop":
            w.update_bumpers()
        if w.destination:
            text = "前往" + w.map.name(trip.site) + "，到达后按 R 出发。"
        else:
            text = "等待同行者会合。" if req.guest else "已到出发点，按 R 出发。"
        return trip.record(w, "reserve", text)
    if not trip or req.trip != trip.key:
        raise ValueError("这段行程已结束。")
    if trip.crossing and req.kind != "cancel_ride":
        raise ValueError("请先走完甲板。")
    if req.kind == "board":
        return trip.board(w)
    if req.kind == "cancel_ride":
        return trip.finish(w, True)
    if not trip.active:
        raise ValueError("请先上车或登艇。")
    if req.kind == "relay_ride":
        return trip.relay(w, req)
    if req.kind == "leave_ride":
        return trip.finish(w, False)
    trip.idle = 0.
    if trip.boat:
        if req.brake:
            trip.pull = 0.
        elif req.dz:
            # A tap commits one full catch. Holding repeats. Reversing starts
            # a fresh catch, so it never waits for a powerless half-cycle.
            if req.dz * trip.pull <= 0:
                trip.stroke = float(ceil(trip.stroke))
            trip.pull = req.dz
    trip.steering, trip.thrust = req.dx, req.dz
    trip.brake, trip.drift = req.brake, req.sprint
    return {}


def check_action(w, kind, target):
    if not w.ride or kind in COMMANDS or kind in ("frequency", "stop"):
        return
    if not w.ride.active and not w.ride.crossing and (kind == "move" or (kind == "navigate" and target == w.ride.site)):
        return
    raise ValueError("请先下车、上岸或按 X 取消行程。")
