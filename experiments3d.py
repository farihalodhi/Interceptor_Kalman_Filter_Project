"""Headless 3D experiment: python experiments3d.py -> results/results3d.csv"""
import csv

from core import config as c
from core.entities import PATTERNS
from core.simulation import Simulation

NOISE_LEVELS = (15, 40, 60, 80, 100)


def run(seed, pattern, noise):
    sim = Simulation(noise, seed, pattern, auto_reset=False)
    while not sim.drone.is_out():
        sim.update()
    return {t.name: (t.hits, t.shots) for t in sim.turrets}


def main():
    with open("results/results3d.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["pattern", "noise", "seed", "turret", "hits", "shots"])
        for pattern in PATTERNS:
            for noise in NOISE_LEVELS:
                totals = {}
                for seed in c.TEST_SEEDS:
                    for name, (hits, shots) in run(seed, pattern, noise).items():
                        out.writerow([pattern, noise, seed, name, hits, shots])
                        h, s = totals.get(name, (0, 0))
                        totals[name] = (h + hits, s + shots)
                print(pattern, noise, "  ".join(
                    f"{n}: {100 * h / max(s, 1):.1f}%"
                    for n, (h, s) in totals.items()))


if __name__ == "__main__":
    main()
