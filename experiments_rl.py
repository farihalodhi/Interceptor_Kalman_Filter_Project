"""Test the firing policies: python experiments_rl.py [game|random|chart]

game    the game's three paths, TEST_SEEDS
random  200 unseen random flights per noise level
chart   hit rate against hits kept, from results/rl_tuning.csv
With no argument it does all three. Every turret aims with the GRU tracker, so
only the decision to fire differs.
"""
import csv
import sys
from itertools import product

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from core import config as c
from core import firing as f
from core.entities import PATTERNS
from core.episodes import play, record
from core.flights import RandomDrone
from experiments3d import NOISE_LEVELS

RANDOM_SEEDS = range(7000, 7200)      # never used for training or tuning
NAMES = {"always": "Always fire", "rule": "Threshold rule",
         "classifier": "Hit classifier", "qtable": "Q-learning",
         "dqn": "DQN"}


def policies():
    out = {"always": f.AlwaysFire()}
    out.update({kind: f.load_policy(kind) for kind in f.KINDS})
    return out


def evaluate(name, conditions):
    """conditions: (path name, noise, seeds, function that records a flight)."""
    firing, per_policy, rows = policies(), {}, []
    for path, noise, seeds, make in conditions:
        totals = {kind: [0, 0] for kind in firing}
        for seed in seeds:
            episode = make(noise, seed)
            for kind, policy in firing.items():
                hits, shots = play(episode, policy)
                rows.append((path, noise, seed, NAMES[kind], hits, shots))
                totals[kind][0] += hits
                totals[kind][1] += shots
        for kind, (hits, shots) in totals.items():
            per_policy.setdefault(kind, []).append(
                (100 * hits / max(shots, 1), hits, shots))
        print(path, noise, "done", flush=True)
    with open(f"results/rl_{name}.csv", "w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["path", "noise", "seed", "policy", "hits", "shots"])
        writer.writerows(rows)

    means = {kind: [sum(column) / len(column) for column in zip(*values)]
             for kind, values in per_policy.items()}
    lines = [f"{'policy':16}{'hit rate':>10}{'hits kept':>11}{'shots':>8}"]
    for kind, (rate, hits, shots) in means.items():
        lines.append(f"{NAMES[kind]:16}{rate:9.1f}%"
                     f"{100 * hits / means['always'][1]:10.1f}%"
                     f"{100 * shots / means['always'][2]:7.1f}%")
    text = "\n".join(lines)
    print(text)
    with open(f"results/rl_{name}_summary.txt", "w") as out:
        out.write("Means over conditions; hits and shots are relative to "
                  "always firing\n" + text + "\n")


def game():
    evaluate("game", [
        (p, n, c.TEST_SEEDS, lambda noise, seed, p=p: record(noise, seed, p))
        for p, n in product(PATTERNS, NOISE_LEVELS)])


def random_flights():
    evaluate("random", [
        ("random", n, RANDOM_SEEDS, lambda noise, seed: record(
            noise, seed, drone=RandomDrone(seed)))
        for n in NOISE_LEVELS])


def chart():
    with open("results/rl_tuning.csv") as source:
        rows = list(csv.DictReader(source))
    plt.figure(figsize=(7, 4.5))
    for kind, marker in (("rule", "s"), ("classifier", "^"),
                         ("qtable", "o"), ("dqn", "x")):
        points = sorted((100 * float(r["hits_kept"]), float(r["hit_rate"]))
                        for r in rows if r["policy"] == kind
                        and float(r["hits_kept"]) > 0.5)
        plt.scatter(*zip(*points), marker=marker, label=NAMES[kind])
    always = next(r for r in rows if r["policy"] == "always")
    plt.scatter(100, float(always["hit_rate"]), marker="*", s=150,
                color="black", label=NAMES["always"])
    plt.axvline(90, linestyle="--", color="grey", linewidth=1)
    plt.xlabel("Hits kept compared with always firing (%)")
    plt.ylabel("Hit rate (%)")
    plt.title("Firing policies on the tuning flights")
    plt.legend()
    plt.tight_layout()
    plt.savefig("results/rl_tradeoff.png", dpi=150)


if __name__ == "__main__":
    parts = {"game": game, "random": random_flights, "chart": chart}
    for part in sys.argv[1:] or parts:
        parts[part]()
