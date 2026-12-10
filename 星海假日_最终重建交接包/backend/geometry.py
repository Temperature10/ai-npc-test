"""The single spatial source of truth: data/map_grid.json and its grid <-> world conversions."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache

from .config import DATA_DIR


@dataclass(frozen=True)
class Landmark:
    id: str
    name: str
    gx: int
    gz: int
    x: float
    z: float
    width: int
    height: int
    cells: tuple[tuple[int, int], ...]
    approach: tuple[int, int]
    seats: tuple[dict, ...] = ()

    @property
    def label(self) -> str:
        """Landmarks are always written as `中文名 (landmark_id)` in memories and prompts (L16)."""
        return f"{self.name} ({self.id})"


class TownMap:
    def __init__(self, payload: dict) -> None:
        self.width: int = payload["width"]
        self.height: int = payload["height"]
        self.cell_size: int = payload["cell_size"]
        self.grid: list[list[int]] = payload["grid"]
        self.spawn: tuple[int, int] = tuple(payload["spawn"])  # type: ignore[assignment]
        self.landmarks: dict[str, Landmark] = {}
        for entry in payload["landmarks"]:
            landmark = Landmark(
                id=entry["id"],
                name=entry["name"],
                gx=entry["gx"],
                gz=entry["gz"],
                x=float(entry["x"]),
                z=float(entry["z"]),
                width=entry["width"],
                height=entry["height"],
                cells=tuple((c[0], c[1]) for c in entry["cells"]),
                approach=(entry["approach"][0], entry["approach"][1]),
                seats=tuple(entry.get("seats", ())),
            )
            self.landmarks[landmark.id] = landmark

    # -- conversions -------------------------------------------------------
    def grid_to_world(self, gx: int, gz: int) -> tuple[float, float]:
        return ((gx - 15) * 2 + 1, (gz - 15) * 2 + 1)

    def world_to_grid(self, x: float, z: float) -> tuple[int, int]:
        return (int(round((x - 1) / 2)) + 15, int(round((z - 1) / 2)) + 15)

    def in_bounds(self, gx: int, gz: int) -> bool:
        return 0 <= gx < self.width and 0 <= gz < self.height

    def walkable(self, gx: int, gz: int) -> bool:
        return self.in_bounds(gx, gz) and self.grid[gz][gx] == 0

    def nearest_walkable(self, gx: int, gz: int) -> tuple[int, int]:
        if self.walkable(gx, gz):
            return (gx, gz)
        for radius in range(1, max(self.width, self.height)):
            best: tuple[int, int] | None = None
            for dz in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    if max(abs(dx), abs(dz)) != radius:
                        continue
                    cand = (gx + dx, gz + dz)
                    if self.walkable(*cand):
                        if best is None or (abs(dx) + abs(dz)) < (abs(best[0] - gx) + abs(best[1] - gz)):
                            best = cand
            if best is not None:
                return best
        return (gx, gz)

    # -- landmark helpers --------------------------------------------------
    def landmark(self, landmark_id: str) -> Landmark | None:
        return self.landmarks.get(landmark_id)

    def landmark_label(self, landmark_id: str) -> str:
        landmark = self.landmarks.get(landmark_id)
        return landmark.label if landmark else landmark_id

    def landmark_name(self, landmark_id: str) -> str:
        landmark = self.landmarks.get(landmark_id)
        return landmark.name if landmark else landmark_id

    def approach_world(self, landmark_id: str) -> tuple[float, float]:
        landmark = self.landmarks[landmark_id]
        return self.grid_to_world(*landmark.approach)

    def landmark_center(self, landmark_id: str) -> tuple[float, float]:
        landmark = self.landmarks[landmark_id]
        return (landmark.x, landmark.z)

    def landmark_at(self, x: float, z: float, radius: float = 4.0) -> str | None:
        best: tuple[float, str] | None = None
        for landmark in self.landmarks.values():
            distance = math.dist((x, z), (landmark.x, landmark.z))
            if distance <= radius and (best is None or distance < best[0]):
                best = (distance, landmark.id)
        return best[1] if best else None

    def nearest_landmark(self, x: float, z: float) -> str:
        return min(self.landmarks.values(), key=lambda lm: math.dist((x, z), (lm.x, lm.z))).id

    def ids(self) -> list[str]:
        return list(self.landmarks.keys())


@lru_cache(maxsize=1)
def load_map() -> TownMap:
    payload = json.loads((DATA_DIR / "map_grid.json").read_text(encoding="utf-8"))
    return TownMap(payload)


def distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.dist(a, b)


def heading_to(origin: tuple[float, float], target: tuple[float, float]) -> float:
    """Yaw in radians with +Z forward, matching the three.js character rigs."""
    return math.atan2(target[0] - origin[0], target[1] - origin[1])
