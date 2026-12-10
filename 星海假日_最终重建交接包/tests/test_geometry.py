"""Stage 0: one coordinate source, lossless conversions, every landmark reachable."""
from backend.geometry import load_map
from backend.navigation import astar, path_world


def test_grid_world_roundtrip_is_exact():
    town = load_map()
    for gx in range(town.width):
        for gz in range(town.height):
            x, z = town.grid_to_world(gx, gz)
            assert town.world_to_grid(x, z) == (gx, gz)


def test_conversion_matches_the_documented_formula():
    town = load_map()
    assert town.grid_to_world(15, 15) == (1, 1)
    assert town.grid_to_world(0, 0) == (-29, -29)
    assert town.cell_size == 2 and town.width == 30 and town.height == 30


def test_spawn_reaches_every_landmark():
    town = load_map()
    for landmark in town.landmarks.values():
        path = astar(town, town.spawn, landmark.approach)
        assert path, f"{landmark.id} unreachable from spawn"
        assert path[-1] == landmark.approach


def test_landmark_footprints_block_and_approach_cells_are_free():
    town = load_map()
    for landmark in town.landmarks.values():
        for gx, gz in landmark.cells:
            assert not town.walkable(gx, gz), f"{landmark.id} footprint cell {(gx, gz)} is walkable"
        assert town.walkable(*landmark.approach), f"{landmark.id} approach cell is blocked"


def test_path_world_ends_on_the_goal():
    town = load_map()
    start = town.grid_to_world(*town.spawn)
    goal = town.approach_world("workshop")
    points = path_world(town, start, goal)
    assert points and points[-1] == goal


def test_cafe_has_five_seats():
    town = load_map()
    assert len(town.landmarks["cafe"].seats) == 5
