"""Test the drones against every turret: python experiments_ga.py

Uses TEST_SEEDS. Writes results/ga_test.csv, ga_test_summary.txt, ga_fitness.png
and ga_paths.png.
"""
import csv
from multiprocessing import Pool

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from core import config as c, evasion as e, firing
from core.city import SITE
from core.entities import Turret3D
from core.gru import GRUEstimator
from core.simulation import Simulation, default_turrets
from experiments3d import NOISE_LEVELS

DRONES = ("straight", "weave", "random_search", "genetic")


def plan_of(name):
    return e.straight_plan() if name == "straight" else e.load_plan(name)


def run(job):
    name, noise, seed = job
    turrets = default_turrets(noise) + [Turret3D(
        "RL trigger", SITE, GRUEstimator(noise), firing.load_policy("qtable"))]
    sim = Simulation(noise, seed, auto_reset=False, turrets=turrets)
    sim.drone = e.EvasiveDrone(plan_of(name), name)
    while not sim.drone.is_out():
        sim.update()
    return [(name, noise, seed, t.name, t.hits, t.shots) for t in sim.turrets]


def summarise(rows):
    totals, turrets = {}, []
    for name, _, _, turret, hits, shots in rows:
        h, s, n = totals.get((turret, name), (0, 0, 0))
        totals[(turret, name)] = (h + int(hits), s + int(shots), n + 1)
        if turret not in turrets:
            turrets.append(turret)
    lines = []
    for title, value in (("Hits per crossing", lambda h, s, n: h / n),
                         ("Turret hit rate %",
                          lambda h, s, n: 100 * h / max(s, 1))):
        lines.append(title)
        lines.append(f"{'turret':16}" + "".join(f"{d:>15}" for d in DRONES))
        lines += [f"{t:16}" + "".join(f"{value(*totals[(t, d)]):15.2f}"
                                      for d in DRONES) for t in turrets]
        lines.append("")
    return "\n".join(lines)


def charts():
    with open("results/ga_history.csv") as f:
        history = np.array([[float(v) for v in r] for r in list(csv.reader(f))[1:]])
    plt.figure(figsize=(7, 4))
    plt.plot(history[:, 0], history[:, 1], label="Best plan")
    plt.plot(history[:, 0], history[:, 2], label="Population mean")
    plt.xlabel("Generation")
    plt.ylabel("Hits per crossing (lower is better)")
    plt.legend()
    plt.tight_layout()
    plt.savefig("results/ga_fitness.png", dpi=150)

    plt.figure(figsize=(9, 7))
    for axis, label, column in ((1, "y (top view)", 1), (2, "height", 2)):
        plt.subplot(2, 1, axis)
        for name in DRONES:
            path = e.EvasiveDrone(plan_of(name)).path
            plt.plot(path[:, 0], path[:, column], label=name)
        plt.xlabel("x")
        plt.ylabel(label)
    plt.legend()
    plt.tight_layout()
    plt.savefig("results/ga_paths.png", dpi=150)


def main():
    jobs = [(d, n, s) for d in DRONES for n in NOISE_LEVELS
            for s in c.TEST_SEEDS]
    with Pool() as pool:
        rows = [row for part in pool.map(run, jobs) for row in part]
    with open("results/ga_test.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["drone", "noise", "seed", "turret", "hits", "shots"])
        out.writerows(rows)
    text = summarise(rows)
    print(text)
    with open("results/ga_test_summary.txt", "w") as f:
        f.write(text)
    charts()


if __name__ == "__main__":
    main()
