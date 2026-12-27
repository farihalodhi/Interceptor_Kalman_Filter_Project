"""The dodge duel on TEST_SEEDS: python experiments_duel.py [delay|turrets|nodes]

delay    search depth against reaction delay (Kalman turret)
turrets  one-move dodging against three-move search, for the other turrets
nodes    how many positions minimax and alpha-beta visit
Each drone faces one turret at a time, so it dodges only that turret's bullets.
Finished runs are kept in results/duel_runs.csv; delete it to start again.
"""
import csv
import os
import sys
from itertools import product
from multiprocessing import Pool

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import torch

from core import config as c, firing
from core.city import SITE
from core.duel import AceDrone, Search
from core.entities import Turret3D
from core.gru import GRUEstimator
from core.simulation import Simulation, default_turrets
from experiments3d import NOISE_LEVELS

RUNS = "results/duel_runs.csv"
DELAYS = (0.0, 0.25, 0.5, 0.75, 1.0)
DEPTHS = (1, 2, 3)
OTHERS = ("Least squares", "IMM", "GRU", "RL trigger")
LATE = 0.75                      # delay used for the turret comparison


def make_turret(name, noise):
    if name == "RL trigger":
        return Turret3D(name, SITE, GRUEstimator(noise),
                        firing.load_policy("qtable"))
    return next(t for t in default_turrets(noise) if t.name == name)


def run(job):
    name, depth, delay, noise, seed = job
    torch.set_num_threads(1)
    turret = make_turret(name, noise)
    sim = Simulation(noise, seed, auto_reset=False, turrets=[turret])
    sim.drone = AceDrone(SITE, depth, delay)
    while not sim.drone.is_out():
        sim.update()
    return (*job, turret.hits, turret.shots)


def key(values):
    return (values[0], int(values[1]), float(values[2]), int(values[3]),
            int(values[4]))


def run_all(jobs):
    done = {}
    if os.path.exists(RUNS):
        with open(RUNS) as f:
            for row in list(csv.reader(f))[1:]:
                done[key(row)] = (int(row[5]), int(row[6]))
    todo = [j for j in jobs if key(j) not in done]
    new = not os.path.exists(RUNS)
    with open(RUNS, "a", newline="") as f, Pool() as pool:
        out = csv.writer(f)
        if new:
            out.writerow(["turret", "depth", "delay", "noise", "seed",
                          "hits", "shots"])
        for i, row in enumerate(pool.imap(run, todo), 1):
            out.writerow(row)
            f.flush()
            done[key(row)] = row[5:]
            if i % 150 == 0:
                print(f"{i}/{len(todo)}", flush=True)
    return done


def mean_hits(done, name, depth, delay):
    hits = [done[(name, depth, delay, n, s)][0]
            for n, s in product(NOISE_LEVELS, c.TEST_SEEDS)]
    return sum(hits) / len(hits)


def delay_part():
    done = run_all([("Kalman", d, r, n, s) for d, r, n, s in
                    product(DEPTHS, DELAYS, NOISE_LEVELS, c.TEST_SEEDS)])
    lines = ["Hits per crossing, Kalman turret",
             f"{'delay (s)':12}" + "".join(f"{'depth ' + str(d):>10}"
                                           for d in DEPTHS)]
    for r in DELAYS:
        lines.append(f"{r:<12}" + "".join(
            f"{mean_hits(done, 'Kalman', d, r):10.2f}" for d in DEPTHS))
    save("duel_delay_summary.txt", lines)
    plt.figure(figsize=(7, 4))
    for d in DEPTHS:
        plt.plot(DELAYS, [mean_hits(done, "Kalman", d, r) for r in DELAYS],
                 marker="o", label=f"depth {d}")
    plt.xlabel("Reaction delay (s)")
    plt.ylabel("Hits per crossing")
    plt.title("Looking ahead matters when the drone reacts late")
    plt.legend()
    plt.tight_layout()
    plt.savefig("results/duel_delay.png", dpi=150)


def turret_part():
    done = run_all([(t, d, LATE, n, s) for t, d, n, s in
                    product(OTHERS, (1, 3), NOISE_LEVELS, c.TEST_SEEDS)])
    lines = [f"Hits per crossing, reaction delay {LATE} s",
             f"{'turret':16}{'depth 1':>10}{'depth 3':>10}"]
    for name in OTHERS:
        lines.append(f"{name:16}" + "".join(
            f"{mean_hits(done, name, d, LATE):10.2f}" for d in (1, 3)))
    save("duel_turrets_summary.txt", lines)


def nodes_part():
    """Same positions searched with and without pruning."""
    lines = [f"{'depth':8}{'minimax':>10}{'alpha-beta':>12}{'saved':>8}"]
    bullet = (*SITE, 0.0, 0.0, 0.0)
    for depth in DEPTHS:
        counts = []
        for prune in (False, True):
            search = Search(SITE, depth, prune)
            for x in range(100, 900, 100):
                position = (float(x), 300.0, 150.0)
                shot = search.shot(position, (c.DRONE_SPEED, 0.0, 0.0))
                search.best_move(position, [1, 1], [shot, bullet])
            counts.append(search.nodes / 8)
        lines.append(f"{depth:<8}{counts[0]:10.0f}{counts[1]:12.0f}"
                     f"{100 * (1 - counts[1] / counts[0]):7.0f}%")
    save("duel_nodes.txt", lines)


def save(name, lines):
    text = "\n".join(lines) + "\n"
    print(text)
    with open("results/" + name, "w") as f:
        f.write(text)


if __name__ == "__main__":
    parts = {"nodes": nodes_part, "delay": delay_part, "turrets": turret_part}
    for part in sys.argv[1:] or parts:
        parts[part]()
