"""Train the Kalman corrector on random flights: python train_gru.py

Uses TRAIN_SEEDS only. The game's three fixed paths are never used, so the
network cannot memorise when or where their turn happens.
"""
import math
import os
import random
from multiprocessing import Pool

import numpy as np
import torch

from core import config as c
from core.estimators import KalmanFilter3D
from core.gru import MODEL_PATH, Corrector, features

STEPS = 420                     # 7 s of radar readings per flight
HORIZONS = (0, 15, 30, 60, 90, 120, 150)      # frames ahead to be scored
FLIGHTS, VALIDATION = 4000, 400
EPOCHS, BATCH = 40, 64


def flight(seed):
    """True positions of a random flight with 0 to 3 sharp turns."""
    rng = random.Random(seed)
    total = STEPS + max(HORIZONS)
    turns = set(rng.sample(range(40, STEPS), rng.randint(0, 3)))
    speed = rng.uniform(80, 200)
    heading = rng.uniform(-math.pi, math.pi)
    climb = rng.uniform(-0.25, 0.25)
    position, path = np.zeros(3), []
    for i in range(total):
        if i in turns:
            heading += rng.uniform(-math.pi / 2, math.pi / 2)
            climb = rng.uniform(-0.25, 0.25)
        position = position + speed * c.DT * np.array(
            [math.cos(heading), math.sin(heading), climb])
        path.append(position)
    return np.array(path)


def example(seed):
    """Inputs, and the Kalman error the network has to cancel."""
    path = flight(seed)
    rng = np.random.default_rng(seed)
    noise = rng.uniform(5, 110)
    kalman = KalmanFilter3D(noise, c.KALMAN_ACCEL)
    x = np.empty((STEPS, 11), np.float32)
    error = np.empty((STEPS, len(HORIZONS), 3), np.float32)
    for i in range(STEPS):
        z = path[i] + rng.normal(0, noise, 3)
        x[i] = features(kalman, z, noise, c.DT, (i + 1) * c.DT)
        for k, h in enumerate(HORIZONS):
            error[i, k] = path[i + h] - kalman.predict_ahead(h * c.DT)
    return x, error


def dataset(seeds):
    with Pool() as pool:
        rows = pool.map(example, seeds, chunksize=20)
    return tuple(torch.from_numpy(np.stack(part)) for part in zip(*rows))


def loss_of(model, x, error):
    """Mean miss distance (px), skipping the filter's warm-up."""
    out, _ = model(x)
    t = torch.tensor(HORIZONS) * c.DT
    correction = out[:, :, None, :3] + out[:, :, None, 3:] * t[:, None]
    miss = torch.sqrt(((error - correction) ** 2).sum(-1) + 1)
    return miss[:, c.KALMAN_WARMUP_FRAMES:].mean()


def main():
    torch.manual_seed(0)
    seeds = list(c.TRAIN_SEEDS)[:FLIGHTS + VALIDATION]
    x, error = dataset(seeds[:FLIGHTS])
    vx, verror = dataset(seeds[FLIGHTS:])
    model = Corrector()
    optimiser = torch.optim.Adam(model.parameters(), lr=0.005)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, EPOCHS)
    with torch.no_grad():
        print(f"plain Kalman miss: {loss_of(model, vx, verror).item():.2f} px")
    best, history = math.inf, []
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    for epoch in range(1, EPOCHS + 1):
        total = 0.0
        batches = torch.randperm(len(x)).split(BATCH)
        for batch in batches:
            optimiser.zero_grad()
            loss = loss_of(model, x[batch], error[batch])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimiser.step()
            total += loss.item()
        schedule.step()
        with torch.no_grad():
            val = loss_of(model, vx, verror).item()
        history.append((epoch, total / len(batches), val))
        print(f"epoch {epoch:2d}  train {history[-1][1]:.2f}  val {val:.2f}",
              flush=True)
        if val < best:
            best = val
            torch.save(model.state_dict(), MODEL_PATH)
    with open("results/gru_training.csv", "w") as f:
        f.write("epoch,train_miss_px,val_miss_px\n")
        f.writelines(f"{e},{a:.3f},{b:.3f}\n" for e, a, b in history)


if __name__ == "__main__":
    main()
