"""Seat reservations and short, reversible connectors outside the OSM street graph."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from .map import Cell
from .solids import furniture, surface
from .motion import Body, Point, CLEARANCE


@dataclass(frozen=True)
class Seat:
    id: str
    label: str
    zone: str
    entry: Cell
    path: tuple[Point, ...]
    yaw: float
    height: float

    @property
    def pos(self):
        return self.path[-1]


@lru_cache(maxsize=1)
def seats() -> dict[str, Seat]:
    out = {}
    for fixture in furniture():
        angle = fixture["yaw"]
        c, s = math.cos(angle), math.sin(angle)
        bench = fixture["kind"] == "bench"
        for index, sign in enumerate((-1, 1)):
            entry = tuple(fixture["entries"][index])
            if entry not in surface().cells or surface().at(entry) != entry:
                raise ValueError("seat entry is not walkable")
            offset = (.485 if bench else 1.06) * sign
            x, z = fixture["x"] + c * offset, fixture["z"] - s * offset
            yaw = angle if bench else angle - sign * math.pi / 2
            # Approach benches from the open front, chairs from the side of the table.
            side = .805 if bench else -.87
            via = tuple(fixture["via"][index]) if "via" in fixture else (x + s * side, z + c * side)
            key = fixture["id"] + ("-l" if sign < 0 else "-r")
            extra = fixture.get("approach", [[], []])[index]
            path = (entry, *map(tuple, extra), via, (x, z))
            for a, b in zip(path, path[1:]):
                if surface().barrier(a, b, key if b == path[-1] else ""):
                    raise ValueError(f"obstructed seating path: {key}")
            out[key] = Seat(key, fixture["label"], fixture["zone"], entry,
                            path, yaw, .509 if bench else .545)
    return out


@dataclass
class Reservation:
    seat: Seat
    phase: str = "approach"
    waypoint: int = 0
    wait: float = 0.
    blocked: float = 0.
    with_player: bool = False
    remembered: bool = False


class Seating:
    def __init__(self):
        self.occupied: dict[str, Reservation] = {}
        self.cooldown: dict[str, int] = {}

    def nearest(self, body, target="", zone=""):
        used = {r.seat.id for r in self.occupied.values()}
        options = [s for s in seats().values()
                   if s.id not in used and (not target or s.id == target) and (not zone or s.zone == zone)
                   and all(math.dist(s.entry, other.pos) >= CLEARANCE for other in body.peers)]
        return min(options, key=lambda s: math.dist(body.pos, s.pos), default=None)

    def reserve(self, who: str, body: Body, seat: Seat, *, with_player=False):
        if who in self.occupied or any(r.seat.id == seat.id for r in self.occupied.values()):
            raise ValueError("这个座位已经有人了")
        body.stop()
        body.plan(seat.entry)
        self.occupied[who] = Reservation(seat, with_player=with_player)

    def companion(self, person, seat):
        if person.id in self.occupied:
            return
        neighbor = seat.id[:-1] + ("l" if seat.id.endswith("r") else "r")
        other = self.nearest(person.body, target=neighbor)
        if other:
            self.reserve(person.id, person.body, other, with_player=True)

    def shared_rest(self, world, person):
        r = self.occupied.get(person.id)
        player = self.occupied.get("player")
        if (not r or not player or not r.with_player or r.remembered
                or r.phase != "seated" or player.phase != "seated"
                or r.seat.id[:-1] != player.seat.id[:-1]):
            return
        r.remembered = True
        person.memory.add(f"我和联络官一起在{r.seat.label}坐过，歇了一会儿。",
                          "WITNESS", world.tick, world.stamp, private_with_player=True,
                          topic_tags=["shared_rest"], event_id=f"rest:{world.tick}",
                          event_day=world.date, event_location=r.seat.zone)
        world.log("shared_rest", f"{person.name}和你一起坐在{r.seat.label}上。", who=person.id)

    def leave(self, who, body):
        r = self.occupied.get(who)
        if not r or r.phase in ("rise", "exit"):
            return
        body.stop()
        if r.phase == "approach":
            del self.occupied[who]
            return
        if r.phase == "seated":
            body.seat_height = 0.
            r.phase, r.wait = "rise", .08
            r.waypoint = len(r.seat.path) - 2
        else:
            r.phase, r.waypoint = "exit", max(0, r.waypoint - 1)
        r.blocked = 0.

    def advance(self, who, body, dt, tick):
        r = self.occupied[who]
        seat = r.seat
        if r.phase == "approach":
            body.advance(dt * (3.6 if who == "player" else 2.4))
            if math.dist(body.pos, seat.entry) < .001:
                body.stop()
                body.dock = seat.entry
                r.phase, r.waypoint, r.blocked = "enter", 1, 0.
            elif not body.moving:
                r.blocked += dt
                if r.blocked >= 5:
                    self.leave(who, body)
                    self.cooldown[who] = tick + 100
                elif not body.steps:
                    # Navigation may finish next to a temporarily occupied landmark;
                    # the furniture connector must start at the exact entry cell.
                    body.plan(seat.entry)
            else:
                r.blocked = 0.
            return
        if r.phase == "seated":
            body.moving = False
            body.yaw = seat.yaw
            if who != "player" and not r.with_player:
                r.wait -= dt
                if r.wait <= 0:
                    self.leave(who, body)
            return
        if r.phase == "rise":
            r.wait -= dt
            if r.wait <= 0:
                r.phase = "exit"
            return
        goal = seat.path[r.waypoint]
        # Only the final, reversible segment may overlap the reserved seat.
        # Turn and blend into the seated pose before the feet reach the cushion.
        contact = r.waypoint == len(seat.path) - (1 if r.phase == "enter" else 2)
        body.seat_id = seat.id if contact else ""
        body.connect(goal, dt * 2.25)
        if contact:
            remaining = math.dist(body.pos, seat.pos)
            if remaining < .83:
                body.yaw = seat.yaw
            body.seat_pose = seat.height if remaining < (.59 if r.phase == "enter" else .14) else 0.
        if math.dist(body.pos, goal) > .001:
            r.blocked = 0. if body.moving else r.blocked + dt
            if r.phase == "enter" and r.blocked > 3:
                self.leave(who, body)
            return
        if r.phase == "enter":
            if r.waypoint < len(seat.path) - 1:
                r.waypoint += 1
            else:
                body.stop()
                body.yaw, body.seat_height = seat.yaw, seat.height
                r.phase, r.wait = "seated", 52.
        elif r.waypoint:
            body.seat_id, body.seat_pose = "", 0.
            r.waypoint -= 1
        else:
            body.stop()
            body.dock = None
            body.seat_id, body.seat_pose = "", 0.
            del self.occupied[who]
            self.cooldown[who] = tick + 450

    def view(self, body):
        r = self.occupied.get("player")
        seat = r.seat if r else self.nearest(body)
        if not seat:
            return None
        return {"id": seat.id, "label": seat.label, "phase": r.phase if r else "idle",
                "distance": round(math.dist(body.pos, seat.pos), 1)}
