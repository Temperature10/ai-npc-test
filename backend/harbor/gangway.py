"""Short on-foot links from the street graph to the water, outside both networks."""
from __future__ import annotations

from dataclasses import dataclass
from math import dist

from .map import harbor
from .solids import surface

# The terrace link bends around both tables and the lamp at (74, 6.3).
JETTY = {
    "cafe": ((73.45, 2.1), (73.53, 4.65), (73.22, 6.75), (73.22, 8.05)),
    "pier": ((37.6, 65.15), (39.9, 64.5), (39.9, 62.7), (39.9, 61.55)),
}


def link(site):
    return (harbor().points[site], *JETTY[site])


def inbound(body, site):
    points = link(site)
    floor = surface()
    for i in (1, 0):
        if not floor.barrier(body.pos, points[i]):
            return list(points[i:])
    raise ValueError("请走近甲板中央，再试一次。")


@dataclass
class Crossing:
    site: str
    leaving: bool
    boat: tuple
    paths: list
    blocked: float = 0.

    def step(self, w, dt):
        moving = False
        finished = True
        for body, path in self.paths:
            body.moving = False
            if not path:
                continue
            body.connect(path[0], dt * 3.85)
            moving |= body.moving
            if dist(body.pos, path[0]) < .001:
                path.pop(0)
            if path:
                finished = False
        self.blocked = 0 if moving else self.blocked + dt
        return finished


def boardwalk(w, guest, site, boat, landings=None):
    people = [w.player] + ([w.people[guest].body] if guest else [])
    if landings:
        # Player leads away from the boat. The guest follows one stride behind.
        ramp = list(reversed(JETTY[site]))
        paths = []
        for i, (body, goal) in enumerate(zip(people, landings)):
            points = ramp[1-i:] + [goal]
            if any(surface().barrier(a, b) for a, b in zip(points, points[1:])):
                raise ValueError("请等甲板出口空出来再上岸。")
            paths.append((body, points))
        for body, points in paths:
            body.pos = points.pop(0)
    else:
        paths = [(body, inbound(body, site)) for body in people]
        # Nearest walker goes to the end, second walker stops behind.
        paths.sort(key=lambda pair: dist(pair[0].pos, JETTY[site][0]))
        if len(paths) == 2:
            paths[1][1].pop()
    for body, _ in paths:
        body.stop()
        body.dock = w.map.points[site]
    return Crossing(site, bool(landings), boat, paths)
