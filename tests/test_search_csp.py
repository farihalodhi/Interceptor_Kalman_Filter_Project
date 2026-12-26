import math

from core import mission
from core.csp import PlacementCSP, ZONES


def test_astar_is_optimal_and_expands_no_more_than_ucs():
    routes = mission.plan()[3]
    assert math.isclose(routes["astar"][1], routes["ucs"][1])
    assert routes["astar"][2] <= routes["ucs"][2]
    assert len(routes["bfs"][0]) <= len(routes["ucs"][0])
    assert routes["bfs"][1] >= routes["ucs"][1] - 1e-6


def test_routes_stay_out_of_buildings():
    _, _, grid, routes = mission.plan()
    for path, _, _ in routes.values():
        assert all(grid.free(n) for n in path)


def test_placement_satisfies_constraints():
    buildings, placement, _, _ = mission.plan()
    solver = PlacementCSP(buildings)
    for a in placement:
        for b in placement:
            if a != b:
                assert solver.consistent(a, placement[a], b, placement[b])
    seen = set().union(*(solver.sees[placement[v]] for v in ("T1", "T2", "T3")))
    assert seen == set(ZONES)


def test_impossible_placement_returns_none():
    assert PlacementCSP(mission.plan()[0], spacing=2000).solve() is None


def test_routed_drone_reaches_the_goal():
    sim = mission.routed_simulation("astar", auto_reset=False)
    for _ in range(3000):
        sim.update()
        if sim.drone.is_out():
            break
    assert sim.drone.is_out()
