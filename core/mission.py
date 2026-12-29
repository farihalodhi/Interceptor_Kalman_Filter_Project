"""Puts placement, routing and the simulation together."""
import math
from functools import lru_cache

import numpy as np

from core import city, config as c
from core.csp import PlacementCSP, position
from core.entities import Drone3D
from core.search import Grid, point, search
from core.simulation import Simulation, default_turrets

START, GOAL = (0, 20), (60, 20)
METHODS = ("bfs", "ucs", "astar")


@lru_cache(maxsize=1)
def plan():
    buildings = city.generate()
    placement = PlacementCSP(buildings).solve()
    turrets = [position(placement[v]) for v in ("T1", "T2", "T3")]
    grid = Grid(buildings, turrets)
    routes = {m: search(grid, START, GOAL, m) for m in METHODS}
    return buildings, placement, grid, routes


@lru_cache(maxsize=1)
def route_facts():
    """(method, places checked, % of the route within a gun's reach)."""
    _, _, grid, routes = plan()
    facts = []
    for method in METHODS:
        path, _, checked = routes[method]
        steps = [(math.dist(a, b), grid.exposure[b])
                 for a, b in zip(path, path[1:])]
        under = sum(length for length, seen in steps if seen)
        facts.append((method, checked,
                      round(100 * under / sum(s[0] for s in steps))))
    return facts


class RoutedDrone(Drone3D):
    def __init__(self, path, name, speed=c.DRONE_SPEED):
        self.waypoints = [point(n) for n in path]
        self.pattern, self.speed = name, speed
        self.reset()

    def reset(self):
        self.time, self.target = 0.0, 1
        self.position = self.waypoints[0].copy()
        self.velocity = np.array([self.speed, 0.0, 0.0])

    def update(self, dt):
        self.time += dt
        left = self.speed * dt
        while left > 0 and not self.is_out():
            step = self.waypoints[self.target] - self.position
            length = np.linalg.norm(step)
            self.velocity = step / length * self.speed
            if length <= left:
                self.position = self.waypoints[self.target].copy()
                self.target += 1
            else:
                self.position = self.position + step / length * left
            left -= length

    def is_out(self):
        return self.target >= len(self.waypoints)


def routed_simulation(method, noise=15, seed=1, auto_reset=True):
    """The trackers share the CSP's first turret site."""
    buildings, placement, _, routes = plan()
    site = position(placement["T1"])
    turrets = default_turrets(noise, site)
    sim = Simulation(noise, seed, auto_reset=auto_reset, turrets=turrets)
    sim.drone = RoutedDrone(routes[method][0], method)
    sim.buildings = buildings
    return sim
