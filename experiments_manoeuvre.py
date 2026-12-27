"""Prediction miss on unseen random flights with sharp turns.

python experiments_manoeuvre.py -> results/manoeuvre.csv
"""
import csv

import numpy as np

from core import config as c
from core.estimators import KalmanFilter3D, LeastSquaresEstimator
from core.gru import GRUEstimator
from core.imm import IMMEstimator
from train_gru import STEPS, flight

SEEDS = range(7000, 7200)        # never used for training or tuning
NOISE_LEVELS = (15, 40, 60, 80, 100)
HORIZONS = (30, 60, 90)          # frames ahead: 0.5, 1.0, 1.5 s


def run(seed, noise):
    path = flight(seed)
    rng = np.random.default_rng(seed)
    trackers = {"Least squares": LeastSquaresEstimator(c.LS_WINDOW),
                "Kalman": KalmanFilter3D(noise, c.KALMAN_ACCEL),
                "IMM": IMMEstimator(noise, **c.IMM_PARAMS),
                "GRU": GRUEstimator(noise)}
    misses = {name: [] for name in trackers}
    for i in range(STEPS):
        z = path[i] + rng.normal(0, noise, 3)
        for name, tracker in trackers.items():
            tracker.step(z, c.DT)
            if i >= c.KALMAN_WARMUP_FRAMES and i % 10 == 0:
                misses[name] += [np.linalg.norm(
                    tracker.predict_ahead(h * c.DT) - path[i + h])
                    for h in HORIZONS]
    return {name: np.mean(m) for name, m in misses.items()}


def main():
    with open("results/manoeuvre.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["noise", "tracker", "mean_miss_px"])
        for noise in NOISE_LEVELS:
            rows = [run(seed, noise) for seed in SEEDS]
            means = {n: np.mean([r[n] for r in rows]) for n in rows[0]}
            out.writerows((noise, n, f"{v:.2f}") for n, v in means.items())
            print(noise, "  ".join(f"{n}: {v:.1f}" for n, v in means.items()),
                  flush=True)


if __name__ == "__main__":
    main()
