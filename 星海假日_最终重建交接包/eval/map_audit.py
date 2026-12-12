"""Offline geometry audit. Run python eval/map_audit.py [--stress-overlay].

Distances are four-neighbour unit steps between approach cells. Coverage uses
one deterministic A* plan per prescribed leg, not observed player trajectories.
The optional barriers exist only in a private copy of the geometry.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, deque
from copy import deepcopy
from itertools import combinations
from pathlib import Path
from statistics import mean
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import DATA_DIR  # noqa: E402
from backend.geometry import TownMap  # noqa: E402
from backend.navigation import astar  # noqa: E402

Cell = tuple[int, int]
Graph = dict[Cell, list[Cell]]
Plans = dict[tuple[str, str], list[Cell]]

# Two staggered screens with open passages around both ends. Never used by the game.
STRESS_CELLS = frozenset(
    {(11, z) for z in range(10, 22)} | {(19, z) for z in range(12, 26)}
)
MIN_EXTRA_STEPS = 6
MIN_DISTANCE_RATIO = 1.5


def _l1(a: Cell, b: Cell) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _bfs(graph: Graph, start: Cell) -> dict[Cell, int]:
    distances = {start: 0}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        for other in graph[cell]:
            if other not in distances:
                distances[other] = distances[cell] + 1
                queue.append(other)
    return distances


def _all_pairs(graph: Graph) -> Iterable[tuple[int, int]]:
    # Stream one BFS at a time, counting each distinct unordered pair once.
    for start in graph:
        for goal, steps in _bfs(graph, start).items():
            if start < goal:
                yield steps, _l1(start, goal)


def _stats(pairs: Iterable[tuple[int, int]]) -> dict:
    n = total = detours = longest = 0
    shortest = float("inf")
    ratios = 0.0
    for steps, lower_bound in pairs:
        n += 1
        total += steps
        detours += steps > lower_bound
        shortest = min(shortest, steps)
        longest = max(longest, steps)
        ratios += steps / lower_bound
    return {
        "pairs": n, "min_steps": shortest, "max_steps": longest, "mean_steps": round(total / n, 6),
        "detoured": detours, "detoured_fraction": round(detours / n, 6),
        "mean_steps_over_manhattan": round(ratios / n, 6),
    }


def _geometry(town: TownMap) -> tuple[dict, Plans]:
    # Independent reference graph from grid[z][x], without A* snapping or its neighbour table.
    cells = {(x, z) for z, row in enumerate(town.grid) for x, value in enumerate(row) if value == 0}
    graph = {(x, z): [p for p in ((x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1)) if p in cells]
             for x, z in cells}
    points = {key: lm.approach for key, lm in town.landmarks.items()}
    if len(set(points.values())) != len(points) or len(points) < 2:
        raise ValueError("need at least two landmarks with distinct approach cells")
    if town.spawn not in graph or any(cell not in graph for cell in points.values()):
        raise ValueError("spawn or landmark approach is blocked")
    reached = _bfs(graph, town.spawn)
    if len(reached) != len(graph):
        raise ValueError("walkable grid is disconnected from spawn")

    plans = {}
    for a, start in points.items():
        distances = _bfs(graph, start)
        for b, end in points.items():
            path = astar(town, start, end)
            if (not path or path[0] != start or path[-1] != end or len(path) - 1 != distances[end]
                    or any(v not in graph[u] for u, v in zip(path, path[1:]))):
                raise ValueError(f"A* path is invalid or not BFS-optimal: {a} -> {b}")
            plans[a, b] = path

    total = town.width * town.height
    interior = (town.width - 2) * (town.height - 2)
    inside = sum(0 < x < town.width - 1 and 0 < z < town.height - 1 for x, z in graph)
    pairs = list(combinations(points, 2))
    distances = {f"{a}-{b}": len(plans[a, b]) - 1 for a, b in pairs}
    lower_bounds = {f"{a}-{b}": _l1(points[a], points[b]) for a, b in pairs}
    return {
        "grid": {
            "size": [town.width, town.height], "cell_m": town.cell_size, "walkable": len(graph),
            "reachable_from_spawn": len(reached), "blocked": total - len(graph),
            "blocked_fraction": round((total - len(graph)) / total, 6),
            "interior_blocked": interior - inside, "interior_blocked_fraction": round((interior - inside) / interior, 6),
            "undirected_edges": sum(map(len, graph.values())) // 2,
            "degree_counts": dict(sorted(Counter(str(len(v)) for v in graph.values()).items())),
        },
        "all_walkable_pairs": _stats(_all_pairs(graph)),
        "spawn": town.spawn, "spawn_steps": {key: reached[cell] for key, cell in points.items()},
        "landmarks": {
            **_stats((steps, lower_bounds[key]) for key, steps in distances.items()),
            "mean_m": round(mean(distances.values()) * town.cell_size, 6),
            "astar_matches_bfs": True, "pair_steps": distances,
            "extra_steps_over_manhattan": {key: steps - lower_bounds[key] for key, steps in distances.items()
                                           if steps > lower_bounds[key]},
        },
    }, plans


def _c1(cases: list[dict], plans: Plans, walkable: int) -> dict:
    report = {}
    endpoints, legs, coverage = {}, {}, {}
    for split in ("dev", "heldout", "stress"):
        rows = [case for case in cases if case["split"] == split]
        trips = []
        for case in rows:
            if case["require_navigation"]:
                truth = case["ground_truth"]
                start, via, goal = case["start_landmark"], truth.get("waypoint_landmark"), truth["goal_landmark"]
                trips.append((start, via, goal) if via else (start, goal))
        direct = [(trip[0], trip[-1]) for trip in trips]
        segments = [leg for trip in trips for leg in zip(trip, trip[1:])]
        endpoints[split], legs[split] = set(direct), set(segments)
        coverage[split] = {cell for leg in segments for cell in plans[leg]}
        paths = [plans[leg] for leg in segments]
        report[split] = {
            "cases": len(rows), "navigation": len(trips), "ordered_trips": len(set(trips)),
            "directed_endpoints": len(endpoints[split]),
            "undirected_endpoints": len({frozenset(p) for p in direct}),
            "legs": len(segments), "directed_legs": len(legs[split]),
            "undirected_legs": len({frozenset(p) for p in segments}),
            "detoured_legs": sum(len(path) - 1 > _l1(path[0], path[-1]) for path in paths),
            "mean_direct_steps": round(mean(len(plans[p]) - 1 for p in direct), 6) if trips else None,
            "mean_required_steps": round(sum(len(path) - 1 for path in paths) / len(trips), 6) if trips else None,
            "planned_cells": len(coverage[split]), "planned_fraction": round(len(coverage[split]) / walkable, 6),
        }
    report["dev_heldout_overlap"] = {
        "directed_endpoints": sorted(endpoints["heldout"] & endpoints["dev"]),
        "reversed_endpoints_in_heldout": sorted((a, b) for a, b in endpoints["heldout"] if (b, a) in endpoints["dev"]),
        "directed_legs": sorted(legs["heldout"] & legs["dev"]),
        "planned_cells": len(coverage["heldout"] & coverage["dev"]),
    }
    return report


def _stress(town: TownMap, base_steps: dict[str, int]) -> dict:
    overlay = deepcopy(town)
    for x, z in STRESS_CELLS:
        if not overlay.walkable(x, z):
            raise ValueError(f"overlay cell is not walkable on the base map: {(x, z)}")
        overlay.grid[z][x] = 1
    report, _ = _geometry(overlay)
    changed = report["landmarks"]["pair_steps"]
    # At least 12 extra metres AND 50% longer than the same base-map route.
    significant = {key: changed[key] - steps for key, steps in base_steps.items()
                   if changed[key] - steps >= MIN_EXTRA_STEPS and changed[key] >= steps * MIN_DISTANCE_RATIO}
    if len(significant) < 3:
        raise ValueError("stress overlay must cause at least three significant detours")
    return {
        **report, "added_cells": sorted(STRESS_CELLS),
        "threshold_vs_base": {"min_extra_steps": MIN_EXTRA_STEPS, "min_distance_ratio": MIN_DISTANCE_RATIO},
        "significant_extra_steps": significant,
    }


def audit(stress_overlay: bool = False) -> dict:
    map_bytes = (DATA_DIR / "map_grid.json").read_bytes()
    route_bytes = (DATA_DIR / "benchmark" / "exp_a_c1_routes.json").read_bytes()
    town = TownMap(json.loads(map_bytes))
    report, plans = _geometry(town)
    report["sha256"] = {"map": hashlib.sha256(map_bytes).hexdigest(), "routes": hashlib.sha256(route_bytes).hexdigest()}
    report["c1_planned"] = _c1(json.loads(route_bytes)["cases"], plans, report["grid"]["walkable"])
    if stress_overlay:
        report["stress_geometry_only"] = _stress(town, report["landmarks"]["pair_steps"])
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stress-overlay", action="store_true",
                        help="also audit temporary barriers (geometry only, excluded from C1)")
    args = parser.parse_args(argv)
    print(json.dumps(audit(args.stress_overlay), separators=(",", ":"), allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
