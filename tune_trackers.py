"""Choose tracker settings on TUNE_SEEDS only: python tune_trackers.py

One setting per tracker is used for every path and noise level, because an
online tracker is not told which condition it is in. Writes results/tuning.csv.
"""
import csv
from itertools import product
from multiprocessing import Pool

from core import config as c
from core.city import SITE
from core.entities import PATTERNS, Turret3D
from core.estimators import KalmanFilter3D, LeastSquaresEstimator
from core.imm import IMMEstimator
from core.simulation import Simulation
from experiments3d import NOISE_LEVELS

WINDOWS = (0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0)
ACCELS = (2, 5, 10, 20, 40, 60, 120)
IMM_GRID = list(product((1, 5, 10), (50, 100, 200, 400),
                        (0.98, 0.99, 0.998, 0.999)))


def candidates(noise):
    out = [(f"ls window={w}", LeastSquaresEstimator(w)) for w in WINDOWS]
    out += [(f"kalman accel={a}", KalmanFilter3D(noise, a)) for a in ACCELS]
    out += [(f"imm cruise={q} manoeuvre={m} stay={s}",
             IMMEstimator(noise, q, m, s)) for q, m, s in IMM_GRID]
    return out


def run(job):
    pattern, noise, seed = job
    turrets = [Turret3D(n, SITE, e) for n, e in candidates(noise)]
    sim = Simulation(noise, seed, pattern, auto_reset=False, turrets=turrets)
    while not sim.drone.is_out():
        sim.update()
    return pattern, noise, {t.name: (t.hits, t.shots) for t in sim.turrets}


def summarise(results):
    """Mean over conditions of each candidate's pooled hit rate (%)."""
    totals = {}
    for pattern, noise, scores in results:
        for name, (hits, shots) in scores.items():
            h, s = totals.setdefault(name, {}).get((pattern, noise), (0, 0))
            totals[name][(pattern, noise)] = (h + hits, s + shots)
    return {name: sum(100 * h / max(s, 1) for h, s in cond.values()) / len(cond)
            for name, cond in totals.items()}


def main():
    jobs = list(product(PATTERNS, NOISE_LEVELS, c.TUNE_SEEDS))
    with Pool() as pool:
        scores = summarise(pool.map(run, jobs))
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    with open("results/tuning.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["candidate", "mean_hit_rate"])
        out.writerows((n, f"{v:.2f}") for n, v in ranked)
    for family in ("ls ", "kalman ", "imm "):
        name, value = next(kv for kv in ranked if kv[0].startswith(family))
        print(f"best {name}: {value:.2f}%")


if __name__ == "__main__":
    main()
