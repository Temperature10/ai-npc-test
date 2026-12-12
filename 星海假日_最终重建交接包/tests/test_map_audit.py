"""Regression data for the frozen town and C1 route set, independent of model calls."""
import json
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO

import pytest

from backend.geometry import load_map
from eval import map_audit


def _run(*args):
    output = StringIO()
    with redirect_stdout(output):
        assert map_audit.main(list(args)) == 0
    return json.loads(output.getvalue())


@pytest.fixture(scope="module")
def base():
    return _run()


def test_default_cli_audits_all_walkable_and_landmark_pairs(base):
    assert "stress_geometry_only" not in base
    grid = base["grid"]
    assert grid["walkable"] == grid["reachable_from_spawn"] == 735
    assert (grid["blocked"], grid["interior_blocked"], grid["undirected_edges"]) == (165, 49, 1380)
    assert grid["interior_blocked_fraction"] == 0.0625
    cells = base["all_walkable_pairs"]
    assert cells["pairs"] == 735 * 734 // 2
    assert (cells["detoured"], cells["max_steps"], cells["mean_steps_over_manhattan"]) == (9984, 54, 1.006207)
    assert base["spawn"] == [15, 17]
    assert base["spawn_steps"] == {"agency": 0, "fountain": 9, "cafe": 8, "shop": 9, "workshop": 14, "bench": 14}
    lm = base["landmarks"]
    assert lm["astar_matches_bfs"] and lm["pairs"] == len(lm["pair_steps"]) == 15
    assert (lm["min_steps"], lm["max_steps"], lm["mean_steps"]) == (8, 23, 14.133333)
    assert lm["mean_steps_over_manhattan"] == 1.116296
    assert lm["extra_steps_over_manhattan"] == {"agency-fountain": 4, "cafe-workshop": 4, "shop-bench": 4}


def test_planned_coverage_excludes_bystanders_and_honours_waypoints(base):
    c1 = base["c1_planned"]
    assert (c1["dev"]["cases"], c1["dev"]["planned_cells"], c1["stress"]["cases"]) == (6, 58, 3)
    assert c1["heldout"] == {
        "cases": 24, "navigation": 22, "ordered_trips": 17,
        "directed_endpoints": 14, "undirected_endpoints": 10,
        "legs": 26, "directed_legs": 17, "undirected_legs": 11, "detoured_legs": 4,
        "mean_direct_steps": 15.227273, "mean_required_steps": 19.227273,
        "planned_cells": 93, "planned_fraction": 0.126531,
    }
    assert c1["dev_heldout_overlap"] == {
        "directed_endpoints": [],
        "reversed_endpoints_in_heldout": [["cafe", "bench"], ["shop", "agency"]],
        "directed_legs": [["bench", "cafe"], ["fountain", "workshop"], ["workshop", "bench"]],
        "planned_cells": 50,
    }


def test_opt_in_stress_keeps_base_and_c1_unchanged(base):
    game = load_map()
    before = deepcopy(game.grid)
    report = _run("--stress-overlay")
    stress = report.pop("stress_geometry_only")
    assert report == base
    assert game.grid == before and "c1_planned" not in stress
    assert len(stress["added_cells"]) == 26
    assert stress["grid"]["walkable"] == stress["grid"]["reachable_from_spawn"] == 709
    assert stress["landmarks"]["astar_matches_bfs"]
    assert (stress["landmarks"]["detoured"], stress["landmarks"]["mean_steps"]) == (13, 18)
    assert stress["all_walkable_pairs"]["detoured"] == 47134
    assert stress["significant_extra_steps"] == {
        "agency-cafe": 10, "agency-shop": 8, "fountain-cafe": 6, "cafe-shop": 14,
    }


@pytest.mark.parametrize(("cells", "error"), [
    ({(15, 17)}, "blocked"),
    ({(11, z) for z in range(1, 29)}, "disconnected"),
    ({(1, 1)}, "three significant detours"),
])
def test_invalid_overlay_fails_without_mutating_input(monkeypatch, base, cells, error):
    town = deepcopy(load_map())
    monkeypatch.setattr(map_audit, "STRESS_CELLS", cells)
    with pytest.raises(ValueError, match=error):
        map_audit._stress(town, base["landmarks"]["pair_steps"])
    assert town.grid == load_map().grid


def test_invalid_astar_fails_even_if_it_has_the_right_length(monkeypatch):
    original = map_audit.astar

    def illegal_path(town, start, goal):
        path = original(town, start, goal)
        if len(path) > 2:
            path[1] = start
        return path

    monkeypatch.setattr(map_audit, "astar", illegal_path)
    with pytest.raises(ValueError, match="A\\* path"):
        map_audit.audit()
