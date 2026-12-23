"""Turret and radar placement as a constraint satisfaction problem.

Variables: three turrets and one radar. Domains: street intersections.
Constraints: turrets at least SPACING apart, the radar within LINK of every
turret, and every zone seen by at least one turret.
"""
import numpy as np

from core.search import RANGE, ALTITUDE, line_of_sight

MAST = 80.0
SPACING, LINK = 250.0, 450.0
SITES = [(x, y) for x in range(75, 900, 75) for y in range(75, 600, 75)]
ZONES = [(x, y) for x in (150, 450, 750) for y in (150, 375)]
VARIABLES = ("T1", "T2", "T3", "Radar")


def position(site):
    return np.array([site[0], site[1], MAST], dtype=float)


class PlacementCSP:
    def __init__(self, buildings, spacing=SPACING):
        self.spacing = spacing
        self.sees = {}
        for s in SITES:
            self.sees[s] = set()
            for z in ZONES:
                target = np.array([z[0], z[1], ALTITUDE], dtype=float)
                if (np.linalg.norm(target - position(s)) <= RANGE
                        and line_of_sight(position(s), target, buildings)):
                    self.sees[s].add(z)
        self.nodes = 0

    def consistent(self, var, value, other, other_value):
        d = np.hypot(value[0] - other_value[0], value[1] - other_value[1])
        if "Radar" in (var, other):
            return 0 < d <= LINK
        return d >= self.spacing

    def coverable(self, assigned, domains):
        seen = set()
        for var in VARIABLES[:3]:
            for s in ([assigned[var]] if var in assigned else domains[var]):
                seen |= self.sees[s]
        return len(seen) == len(ZONES)

    def solve(self, smart=True):
        """smart=True adds MRV and forward checking to backtracking."""
        self.nodes = 0
        return self._backtrack({}, {v: list(SITES) for v in VARIABLES}, smart)

    def _backtrack(self, assigned, domains, smart):
        if len(assigned) == len(VARIABLES):
            return assigned if self.coverable(assigned, domains) else None
        left = [v for v in VARIABLES if v not in assigned]
        var = min(left, key=lambda v: len(domains[v])) if smart else left[0]
        for value in domains[var]:
            if not all(self.consistent(var, value, o, assigned[o])
                       for o in assigned):
                continue
            self.nodes += 1
            if self.nodes > 200000:
                return None
            new = dict(assigned, **{var: value})
            narrowed = domains
            if smart:
                narrowed = {v: [s for s in domains[v]
                                if self.consistent(v, s, var, value)]
                            for v in VARIABLES if v not in new}
                if not all(narrowed.values()) \
                        or not self.coverable(new, narrowed):
                    continue
            result = self._backtrack(new, narrowed, smart)
            if result:
                return result
        return None
