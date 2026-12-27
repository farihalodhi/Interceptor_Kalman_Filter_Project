"""Evolve an evasive flight plan with a genetic algorithm: python evolve_drone.py

Fitness is the average number of hits taken per crossing (lower is better)
from the always-firing GRU turret. Radar noise and the moment of the turret's
first shot change every generation, so a plan cannot memorise them. Evolution
uses TRAIN_SEEDS, settings are chosen on TUNE_SEEDS.
"""
import csv
import json
from itertools import product

import numpy as np
import torch

from core import batch, config as c, evasion as e

LEVELS = (15, 40, 60, 80, 100)
POPULATION, GENERATIONS = 60, 60
ELITE, TOURNAMENT = 2, 3
PER_LEVEL = 2                        # scenarios per noise level
MUTATION = (0.03, 0.1, 0.25)         # chance that a gene mutates
RUNS = 5                             # evolution seeds, to show the spread


def scenarios(seeds, delayed=True):
    """One scenario per (noise level, seed): start, radar errors, delay."""
    out = []
    for noise, seed in product(LEVELS, seeds):
        rng = np.random.default_rng([seed, noise])
        out.append((noise, rng.uniform((200, 100), (400, 200)),
                    batch.radar_noise(noise, seed, e.MAX_FRAMES),
                    int(rng.integers(31)) if delayed else 0))
    return out


def evaluate(plans, cases):
    """Mean hits and shots per crossing for every plan."""
    hits, shots = np.zeros(len(plans)), np.zeros(len(plans))
    for noise in LEVELS:
        group = [s for s in cases if s[0] == noise]
        many = np.repeat(plans, len(group), axis=0)
        starts = np.tile([s[1] for s in group], (len(plans), 1))
        errors = np.tile([s[2] for s in group], (len(plans), 1, 1))
        delays = np.tile([s[3] for s in group], len(plans))
        path, length = e.paths(many, starts)
        h, s = batch.hits_and_shots(path, length, noise, errors, delays)
        hits += h.reshape(len(plans), -1).sum(1)
        shots += s.reshape(len(plans), -1).sum(1)
    return hits / len(cases), shots / len(cases)


def random_plans(rng, n):
    return rng.uniform(e.LOW, e.HIGH, (n, e.GENES, 2))


def breed(rng, plans, score, mutation):
    """Next generation: elitism, tournaments, two-point crossover, mutation."""
    order = np.argsort(score)                    # fewest hits first
    children = [plans[i].copy() for i in order[:ELITE]]
    while len(children) < len(plans):
        mother, father = (plans[min(rng.choice(len(plans), TOURNAMENT),
                                    key=lambda i: score[i])] for _ in range(2))
        a, b = sorted(rng.integers(e.GENES + 1, size=2))
        child = mother.copy()
        child[a:b] = father[a:b]
        change = rng.random(e.GENES) < mutation
        child[change] += rng.normal(0, 0.5 * e.HIGH, (change.sum(), 2))
        children.append(np.clip(child, e.LOW, e.HIGH))
    return np.array(children)


def evolve(seed, mutation, generations=GENERATIONS):
    """Returns the final population and the history of the best and mean."""
    rng = np.random.default_rng(seed)
    plans, history = random_plans(rng, POPULATION), []
    train = list(c.TRAIN_SEEDS)
    for generation in range(generations):
        cases = scenarios(rng.choice(train, PER_LEVEL, replace=False).tolist())
        score, _ = evaluate(plans, cases)
        history.append((generation + 1, score.min(), score.mean()))
        if generation < generations - 1:
            plans = breed(rng, plans, score, mutation)
    return plans, score, history


def pick(plans, cases):
    score, shots = evaluate(plans, cases)
    best = int(np.argmin(score))
    return plans[best], score[best], shots[best]


def main():
    torch.set_num_threads(1)
    tune = scenarios(list(c.TUNE_SEEDS)[:10])
    table, found = [], []
    for mutation in MUTATION:
        plans, score, history = evolve(0, mutation)
        plan, hits, _ = pick(plans[np.argsort(score)[:10]], tune)
        found.append((hits, mutation, plan, history))
        print(f"mutation {mutation}: {hits:.2f} hits per crossing", flush=True)
    best_hits, mutation, plan, history = min(found, key=lambda x: x[0])
    table += [("genetic", f"mutation={m}", 0, h) for h, m, _, _ in found]
    for seed in range(1, RUNS):
        plans, score, _ = evolve(seed, mutation)
        _, hits, _ = pick(plans[np.argsort(score)[:10]], tune)
        table.append(("genetic", f"mutation={mutation}", seed, hits))
        print(f"seed {seed}: {hits:.2f}", flush=True)

    # random search with the same number of fitness evaluations
    rng = np.random.default_rng(0)
    train = list(c.TRAIN_SEEDS)
    finalists = []
    for _ in range(GENERATIONS):
        plans = random_plans(rng, POPULATION)
        cases = scenarios(rng.choice(train, PER_LEVEL, replace=False).tolist())
        finalists.append(plans[np.argmin(evaluate(plans, cases)[0])])
    search, hits, _ = pick(np.array(finalists), tune)
    table.append(("random_search", "", 0, hits))

    weaves = list(product((20, 40, 60), (0.0, 0.2, 0.4), (1, 2, 3, 4)))
    plans = np.array([e.weave_plan(*w) for w in weaves])
    weave, hits, _ = pick(plans, tune)
    setting = weaves[int(np.argmin(evaluate(plans, tune)[0]))]
    table.append(("weave", str(setting), 0, hits))
    table.append(("straight", "", 0,
                  evaluate(e.straight_plan()[None], tune)[0][0]))

    for row in table:
        print(*row)
    with open("results/ga_tuning.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["method", "setting", "seed", "hits_per_crossing"])
        out.writerows((m, s, n, f"{h:.3f}") for m, s, n, h in table)
    with open("results/ga_history.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["generation", "best", "mean"])
        out.writerows((g, f"{b:.3f}", f"{m:.3f}") for g, b, m in history)
    # the saved plan is the one from the best mutation setting, seed 0
    with open(e.MODEL_PATH, "w") as f:
        json.dump({"genetic": plan.tolist(), "random_search": search.tolist(),
                   "weave": weave.tolist()}, f)


if __name__ == "__main__":
    main()
