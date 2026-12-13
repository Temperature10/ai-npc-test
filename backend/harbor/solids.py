"""Physical footprints for live walkers. The OSM grid and benchmark paths stay immutable."""
from __future__ import annotations

import json
import math
from collections import defaultdict
from functools import lru_cache
from typing import NamedTuple

from ..config import DATA_DIR
from ..navigation import astar
from .map import Cell, harbor

Point = tuple[float, float]
RADIUS = .47  # Half the one-metre lane, also used for two walkers passing.
TRIM = .25  # Street-level masonry, window frames and door surrounds.
BUCKET = 4


@lru_cache(maxsize=1)
def furniture():
    return json.loads((DATA_DIR / "harbor_furniture.json").read_bytes())


def nearest(p: Point, a: Point, b: Point) -> Point:
    if a == b:
        return a
    dx, dz = b[0] - a[0], b[1] - a[1]
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / (dx * dx + dz * dz)
    if t <= 0:
        return a
    if t >= 1:
        return b
    return a[0] + dx * t, a[1] + dz * t


def side(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


class Solid(NamedTuple):
    """A thick line segment, or a disk when the two endpoints coincide."""
    a: Point
    b: Point
    width: float
    fixture: str = ""

    def gap(self, p):
        return math.dist(p, nearest(p, self.a, self.b)) - self.width

    def blocks(self, p, q, seat=""):
        # A reserved seat is approached only on its own short connector.
        # Knees can fit under its tabletop, but the torso cannot pass through it.
        radius = RADIUS
        if seat and self.fixture:
            group = seat.rsplit("-", 1)[0]
            if self.fixture in (seat, group):
                return False
            if self.fixture == group + "-table":
                radius = .36
        limit = self.width + radius - 1e-8
        a, b = self.a, self.b
        if math.dist(a, nearest(a, p, q)) < limit:
            return True
        if a == b:
            return False
        # Interior crossings plus the four endpoint-to-segment distances are
        # sufficient even for a long step past the very tip of a building.
        return (math.dist(b, nearest(b, p, q)) < limit
                or math.dist(p, nearest(p, a, b)) < limit
                or math.dist(q, nearest(q, a, b)) < limit
                or (side(p, q, a) * side(p, q, b) < 0 and side(a, b, p) * side(a, b, q) < 0))


def outline(points, width, fixture=""):
    for a, b in zip(points, points[1:] + points[:1]):
        yield Solid(tuple(a), tuple(b), width, fixture)


def frame(p, yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return lambda x, z: (p[0] + c * x + s * z, p[1] - s * x + c * z)


def disk(p, radius, fixture=""):
    return Solid(p, p, radius, fixture)


def fixtures(town):
    # Anchor positions come from the map. Local dimensions match coast/sites,
    # agency and fountain. Include the outer stone course, not just the column.
    def at(name, x, z):
        a, b = town.points[name]
        return a + x, b + z

    yield disk(at("fountain", -3.8, 3.9), 2.882, "fountain")
    office = frame(at("agency", -8.6, -11.14), .864)
    yield from outline([office(-3.66, -1.85), office(3.66, -1.85), office(3.66, 2.482),
                        office(-3.66, 2.482)], 0, "agency")
    for sign in (-1, 1):
        yield disk(office(sign * 3.093, 1.986), .355)
    for f in furniture():
        local = frame((f["x"], f["z"]), f["yaw"])
        key = f["id"]
        if f["kind"] == "bench":
            yield from outline([local(-1.11, -.37), local(1.11, -.37),
                                local(1.11, .29), local(-1.11, .29)], 0, key)
        else:
            yield disk(local(0, 0), .675, key + "-table")
            for sign, suffix in ((-1, "-l"), (1, "-r")):
                yield disk(local(1.06 * sign, 0), .38, key + suffix)

    # Other street furniture emitted by promenade.js and the iron dock cleats.
    cart = frame(at("shop", -5, 4), 2.37)
    yield Solid(cart(-.96, 0), cart(.96, 0), .55)
    yield disk(at("workshop", -1.5, 1.3), .48)
    for offset in ((1.68, -3.47), (-2.64, -2.72)):
        yield disk(at("pier", *offset), .23)
    for p in ((-36.6, -5.8), (-7.8, 7.5), (-15.2, 21.8), (-41.4, 6.6), (-40.6, 19.4),
              (-31.3, -20), (34, 64), (41, 68), (104, 143), (116.2, 143), (74, 6.3),
              (-14.82, 18.3), (-34.9, 25)):
        yield disk(p, .15)
    for p in ((-36, 1.1), (-38.7, 21.1), (-17, 24), (-16.9, 22.7), (-8, 5), (-6, 3.7),
              (-15, 19.4), at("cafe", -3.8, 6.52), at("cafe", 5.8, 3.98), (108.4, 138.2)):
        yield disk(p, .425)
    yield disk((112.68, 147.7), .425, "east-planter")
    # Same gaps as the promenade's mooring rail. Keep boarding lanes open.
    shore = town.data["shore"]
    for (x, z), (a, b) in zip(shore, shore[1:]):
        span = math.hypot(a - x, b - z)
        if not (-16 <= x <= 106 and -10 <= z <= 58) or 65 <= x < 76 or span < 3:
            continue
        n = math.ceil(span / 3.65)
        for j in range(n):
            samples = [(x + (a - x) * (j + k / 12) / n, z + (b - z) * (j + k / 12) / n)
                       for k in range(13)]
            if not any((math.floor(u + .5), math.floor(v + .5)) in town.cells for u, v in samples):
                yield Solid(samples[0], samples[-1], .11)

def buckets(a: Point, b: Point, padding=0.):
    for x in range(math.floor((min(a[0], b[0]) - padding) / BUCKET),
                   math.floor((max(a[0], b[0]) + padding) / BUCKET) + 1):
        for z in range(math.floor((min(a[1], b[1]) - padding) / BUCKET),
                       math.floor((max(a[1], b[1]) + padding) / BUCKET) + 1):
            yield x, z


class WalkSurface:
    def __init__(self, town):
        self.fixtures = tuple(fixtures(town))
        self.index = defaultdict(list)
        walls = (s for building in town.data["buildings"]
                 for s in outline(building["footprint"], TRIM))
        for solid in (*walls, *self.fixtures):
            for key in buckets(solid.a, solid.b, solid.width + RADIUS):
                self.index[key].append(solid)

        # Some OSM cell centres miss a diagonal facade by just millimetres.
        # Nudge those waypoints within their original cell. Keep the street
        # connected without narrowing every lane by a full grid square.
        self.offsets = {}
        cells = set(town.cells)
        for cell in town.cells:
            local = self.index.get((cell[0] // BUCKET, cell[1] // BUCKET))
            if not local:
                continue
            wall = min(local, key=lambda s: s.gap(cell))
            gap = wall.gap(cell)
            if gap >= RADIUS:
                continue
            anchor = nearest(cell, wall.a, wall.b)
            scale = (RADIUS + .04 - gap) / (math.dist(cell, anchor) or 1)
            p = tuple(x + (x - a) * scale for x, a in zip(cell, anchor))
            if any(abs(x - y) > .45 for x, y in zip(cell, p)) or self.barrier(p, p):
                cells.remove(cell)
            else:
                self.offsets[cell] = p

        # Both endpoints can be valid while the chord cuts through a corner.
        # Retire only the less accessible endpoint of an unsafe edge.
        unsafe = set()
        for x, z in cells:
            start = (x, z)
            for end in ((x + 1, z), (x, z + 1)):
                if end in cells and (wall := self.barrier(self.at(start), self.at(end))):
                    unsafe.add(min(start, end, key=wall.gap))
        self.cells = frozenset(cells - unsafe)

    def at(self, cell: Cell) -> Point:
        return self.offsets.get(cell, cell)

    def barrier(self, p: Point, q: Point, seat="") -> Solid | None:
        for key in buckets(p, q):
            for s in self.index.get(key, ()):
                if s.blocks(p, q, seat):
                    return s
        return None

    def on_street(self, p: Point, q: Point) -> bool:
        """Short manual step. Never cut through a blocked diagonal corner."""
        x, z = round(p[0]), round(p[1])
        u, v = round(q[0]), round(q[1])
        if (u, v) not in self.cells:
            return False
        if x != u and z != v and ((x, v) not in self.cells or (u, z) not in self.cells):
            return False
        # The player can switch to navigation at any time, even beside a corner.
        return not self.barrier(q, self.at((u, v)))

    def walkable(self, x, z):
        return (x, z) in self.cells

    def nearest_walkable(self, x, z):
        if (x, z) not in self.cells:
            raise ValueError("目的地不在步行区域")
        return x, z

    @lru_cache(maxsize=768)
    def route(self, start: Cell, goal: Cell):
        return tuple(astar(self, start, goal))

    def view(self):
        return {"radius": RADIUS, "trim": TRIM, "fixtures": self.fixtures}


@lru_cache(maxsize=1)
def surface():
    return WalkSurface(harbor())
