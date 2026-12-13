"""Grid A* used by both the live world and the benchmark SimPlayer (one pathfinder, no cheats)."""
from __future__ import annotations

import heapq
from functools import lru_cache

from .geometry import TownMap, load_map

NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def astar(town: TownMap, start: tuple[int, int], goal: tuple[int, int]) -> list[tuple[int, int]]:
    """Four-neighbour A* over walkable cells. Characters are soft bodies, only terrain blocks (L10)."""
    start = town.nearest_walkable(*start)
    goal = town.nearest_walkable(*goal)
    if start == goal:
        return [start]

    def heuristic(cell: tuple[int, int]) -> int:
        return abs(cell[0] - goal[0]) + abs(cell[1] - goal[1])

    open_heap: list[tuple[int, int, tuple[int, int]]] = [(heuristic(start), 0, start)]
    came_from: dict[tuple[int, int], tuple[int, int]] = {}
    best_cost: dict[tuple[int, int], int] = {start: 0}
    while open_heap:
        _, cost, current = heapq.heappop(open_heap)
        if current == goal:
            path = [current]
            while current in came_from:
                current = came_from[current]
                path.append(current)
            return list(reversed(path))
        if cost > best_cost.get(current, 1 << 30):
            continue
        for dx, dz in NEIGHBOURS:
            nxt = (current[0] + dx, current[1] + dz)
            if not town.walkable(*nxt):
                continue
            new_cost = cost + 1
            if new_cost < best_cost.get(nxt, 1 << 30):
                best_cost[nxt] = new_cost
                came_from[nxt] = current
                heapq.heappush(open_heap, (new_cost + heuristic(nxt), new_cost, nxt))
    return []


def path_world(town: TownMap, start_world: tuple[float, float], goal_world: tuple[float, float]) -> list[tuple[float, float]]:
    cells = astar(town, town.world_to_grid(*start_world), town.world_to_grid(*goal_world))
    points = [town.grid_to_world(*cell) for cell in cells[1:]]
    if not town.walkable(*town.world_to_grid(*goal_world)):
        return points  # Keep A*'s reachable endpoint instead of re-entering a building.
    if points:
        points[-1] = goal_world
    elif cells:
        points = [goal_world]
    return points


@lru_cache(maxsize=64)
def landmark_path_length(from_id: str, to_id: str) -> int:
    town = load_map()
    start = town.landmarks[from_id].approach
    goal = town.landmarks[to_id].approach
    return max(0, len(astar(town, start, goal)) - 1)


def all_landmarks_connected() -> bool:
    town = load_map()
    spawn = town.spawn
    return all(astar(town, spawn, lm.approach) for lm in town.landmarks.values())
