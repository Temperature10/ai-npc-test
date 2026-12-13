"""Swept clearance against scenery and other characters in each live harbor."""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from itertools import islice

from .map import Cell
from .solids import Point, RADIUS, nearest, surface

MOVEMENT_VERSION = "solids-v2"
CLEARANCE = 2 * RADIUS


def _blocker(start: Point, end: Point, peers: tuple[Body, ...]) -> Body | None:
    """Sweep the whole segment, allowing an already touching pair to separate."""
    x, z = start
    dx, dz = end[0] - x, end[1] - z
    length2 = dx * dx + dz * dz
    for peer in peers:
        px, pz = peer.pos[0] - x, peer.pos[1] - z
        dot = px * dx + pz * dz
        if dot <= 0:
            continue
        t = min(1., dot / length2)
        if (px - t * dx) ** 2 + (pz - t * dz) ** 2 < CLEARANCE ** 2 - 1e-9:
            return peer
    return None


@dataclass
class Body:
    pos: Point
    yaw: float = 0.
    moving: bool = False
    steps: deque[Cell] = field(default_factory=deque)
    distance: float = 0.
    peers: tuple[Body, ...] = field(default=(), repr=False, compare=False)
    yielding: tuple[Body, Cell] | None = field(default=None, repr=False, compare=False)
    dock: Cell | None = None
    seat_height: float = 0.
    seat_id: str = ""
    seat_pose: float = 0.

    @staticmethod
    def share_space(*bodies: Body):
        for body in bodies:
            body.peers = tuple(other for other in bodies if other is not body)

    @property
    def cell(self) -> Cell:
        if self.dock is not None:
            return self.dock
        x, z = self.pos
        return round(x), round(z)

    def stop(self):
        self.steps.clear()
        self.yielding = None
        self.moving = False

    def plan(self, goal: Cell):
        if self.steps and self.steps[-1] == goal:
            return
        route = surface().route(self.cell, goal)
        if not route:
            raise ValueError("这段路走不通")
        self.yielding = None
        self.steps = deque(route if math.dist(self.pos, surface().at(self.cell)) > 1e-8 else route[1:])

    def face(self, target: Point):
        x, z = self.pos
        if target != self.pos:
            self.yaw = math.atan2(target[0] - x, target[1] - z)

    def occupied_arrival(self, goal: Cell) -> bool:
        # A guide and player can arrive on opposite sides of one landmark.
        goal = surface().at(goal)
        return math.dist(self.pos, goal) <= 1.45 and any(
            math.dist(other.pos, goal) < CLEARANCE for other in self.peers)

    def _detour(self, other: Body) -> bool:
        """Patch only a short prefix. Keep the shared map and cached route immutable."""
        ahead = list(islice(self.steps, 6))
        joins = set(ahead[1:])
        floor = surface()
        end = floor.at(self.steps[-1])
        occupied_end = self.steps[-1] == ahead[-1] and any(math.dist(p.pos, end) < CLEARANCE for p in self.peers)
        # Explore the right shoulder first so opposing walkers prefer opposite sides.
        dx, dz = ahead[0][0] - self.pos[0], ahead[0][1] - self.pos[1]
        fx, fz = (1 if dx > 0 else -1, 0) if abs(dx) > abs(dz) else (0, 1 if dz > 0 else -1)
        directions = ((-fz, fx), (fx, fz), (fz, -fx), (-fx, -fz))
        queue = deque([(self.cell, ())])
        seen = {self.cell}
        oncoming = tuple(islice(other.steps, 12))
        passage = (other.pos, *map(floor.at, oncoming))
        pullout = ()
        while queue:
            (x, z), prefix = queue.popleft()
            if len(prefix) >= 10:
                continue
            start = floor.at(prefix[-1]) if prefix else self.pos
            for ax, az in directions:
                cell = x + ax, z + az
                target = floor.at(cell)
                if (cell in seen or cell not in floor.cells or floor.barrier(start, target)
                        or _blocker(start, target, self.peers)):
                    continue
                seen.add(cell)
                path = prefix + (cell,)
                if cell in joins or (occupied_end and math.dist(target, end) <= 1.45):
                    # Keep an occupied goal queued until we actually reach its vicinity.
                    skip = ahead.index(cell) + 1 if cell in joins else len(ahead) - 1
                    for _ in range(skip):
                        self.steps.popleft()
                    self.steps.extendleft(reversed(path))
                    return True
                # A wall can push a nominal bay inwards. Test the other
                # walker's path and leave a way back once they stop at their goal.
                if (not pullout and self.cell in oncoming[:2] and cell not in oncoming
                        and other.steps[-1] not in path
                        and all(math.dist(target, nearest(target, a, b)) >= CLEARANCE
                                for a, b in zip(passage, passage[1:]))):
                    pullout = path
                queue.append((cell, path))
        if pullout and other.yielding is None:
            # Single-file bend: step into a passing bay, let the other walker by,
            # then return along the same cells without losing our original route.
            trip = pullout + tuple(reversed(pullout[:-1])) + (self.cell,)
            self.yielding = other, pullout[-1]
            self.steps.extendleft(reversed(trip))
            return True
        return False

    def advance(self, metres: float):
        self.moving = False
        while self.steps and metres > 1e-8:
            cell = self.steps[0]
            dest = surface().at(cell)
            if self.yielding and self.pos == surface().at(self.yielding[1]):
                passing = self.yielding[0]
                if cell in islice(passing.steps, 12) or math.dist(passing.pos, dest) < CLEARANCE:
                    break
                self.yielding = None
            d = math.dist(dest, self.pos)
            if d < 1e-8:
                self.steps.popleft()
                continue
            if surface().barrier(self.pos, dest):
                # A replan or a detour from a partial step can start off-centre.
                if cell == self.cell or self.pos == surface().at(self.cell):
                    break
                self.steps.appendleft(self.cell)
                continue
            other = _blocker(self.pos, dest, self.peers)
            if other:
                if len(self.steps) == 1 and self.occupied_arrival(cell):
                    self.steps.clear()
                    break
                if not self._detour(other):
                    break  # No free shoulder. Wait and retry without pushing a bystander.
                continue
            self.moving = True
            self.face(dest)
            if d <= metres + 1e-8:
                self.steps.popleft()
                self.pos = dest
            else:
                self.pos = tuple(x + (y - x) * metres / d for x, y in zip(self.pos, dest))
            self.distance += min(d, metres)
            metres -= d

    def manual(self, dx: float, dz: float, metres: float):
        self.stop()
        norm = math.hypot(dx, dz)
        if not norm:
            return
        count = max(1, math.ceil(metres / .18))
        sx, sz = metres * dx / norm / count, metres * dz / norm / count
        self.yaw = math.atan2(dx, dz)
        floor = surface()
        # Test the full swept disk first. Project the remaining input along
        # the obstacle tangent or a grid boundary instead of sticking to it.
        for _ in range(count):
            x, z = self.pos
            target = x + sx, z + sz
            wall = floor.barrier(self.pos, target)
            if wall or not floor.on_street(self.pos, target):
                options = [(x + sx, z), (x, z + sz)]
                if wall:
                    ax, az = nearest(self.pos, wall.a, wall.b)
                    nx, nz = x - ax, z - az
                    dot = (sx * nx + sz * nz) / (nx * nx + nz * nz or 1.)
                    options.append((x + sx - dot * nx, z + sz - dot * nz))
                options.sort(key=lambda p: (p[0] - x) * sx + (p[1] - z) * sz, reverse=True)
                target = next((p for p in options if not floor.barrier(self.pos, p)
                               and floor.on_street(self.pos, p)), self.pos)
            other = _blocker(self.pos, target, self.peers)
            if other:
                nx, nz = other.pos[0] - x, other.pos[1] - z
                side = 1 if nx * sz - nz * sx >= 0 else -1
                stride = side * metres / count / math.hypot(nx, nz)
                target = x - nz * stride, z + nx * stride
                if (not floor.on_street(self.pos, target) or floor.barrier(self.pos, target)
                        or _blocker(self.pos, target, self.peers)):
                    break
            step = math.dist(self.pos, target)
            if step < 1e-8:
                break
            self.distance += step
            self.moving = True
            self.pos = target

    def connect(self, goal: Point, metres: float):
        """Walk a furniture connector. WASD cannot use off-grid points."""
        if self.dock is None:
            raise ValueError("missing seat entry")
        self.moving = False
        d = math.dist(self.pos, goal)
        if d < 1e-8:
            return
        t = min(1., metres / d)
        end = goal if t == 1 else tuple(a + (b - a) * t for a, b in zip(self.pos, goal))
        if surface().barrier(self.pos, end, self.seat_id) or _blocker(self.pos, end, self.peers):
            return
        self.face(goal)
        self.distance += d * t
        self.moving = True
        self.pos = end

    def view(self):
        return {"x": round(self.pos[0], 3), "z": round(self.pos[1], 3),
                "yaw": round(self.yaw, 3), "moving": self.moving,
                **({"seat_id": self.seat_id, "seat_pose": self.seat_pose} if self.seat_id else {}),
                **({"seat_height": self.seat_height} if self.seat_height else {})}
