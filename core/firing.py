"""Firing policies: when should a turret pull the trigger?

The tracker still decides where to aim. A policy only answers fire or hold.
Every policy has reset(), step(turret, z, noise) for the live simulation and
decide(rows) for a whole array of observations.
"""
import json
import os

import numpy as np

from core import config as c

MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                          "models", "firing.json")
FEATURES = ("flight_time", "noise", "speed", "crossing", "aim_jitter",
            "velocity_change", "surprise", "age", "aim_inside")


class Observer:
    """Turns what the turret knows into numbers of roughly 0 to 1."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.aim = None
        self.velocities = []
        self.jitter = self.surprise = 0.0
        self.age = 0

    def observe(self, turret, z, noise):
        aim = turret.aim_point
        now = turret.estimator.predict_ahead(0.0)
        velocity = turret.estimator.predict_ahead(1.0) - now
        line = aim - turret.position
        distance = max(np.linalg.norm(line), 1e-9)
        unit = line / distance
        crossing = np.linalg.norm(velocity - (velocity @ unit) * unit)
        moved = 0.0 if self.aim is None else np.linalg.norm(aim - self.aim)
        miss = np.linalg.norm(z - now) / max(noise, 1.0)
        first = self.age == 0
        self.jitter = moved if first else 0.9 * self.jitter + 0.1 * moved
        self.surprise = miss if first else 0.9 * self.surprise + 0.1 * miss
        self.velocities = (self.velocities + [velocity])[-31:]
        self.aim, self.age = aim, self.age + 1
        limits = (c.SIZE_X, c.SIZE_Y, c.SIZE_Z)
        return np.array([
            distance / c.PROJECTILE_SPEED,
            noise / 100,
            np.linalg.norm(velocity) / 200,
            crossing / 200,
            min(self.jitter / 10, 2.0),
            min(np.linalg.norm(velocity - self.velocities[0]) / 100, 2.0),
            min(self.surprise / 3, 2.0),
            min(self.age / 180, 1.0),
            float(all(0 <= p <= m for p, m in zip(aim, limits)))])


class Policy:
    def __init__(self):
        self.observer = Observer()

    def reset(self):
        self.observer.reset()

    def step(self, turret, z, noise):
        row = self.observer.observe(turret, z, noise)
        return bool(self.decide(row[None])[0])


class AlwaysFire(Policy):
    def decide(self, rows):
        return np.ones(len(rows), bool)


class ThresholdRule(Policy):
    """Hand-written baseline: fire only if the bullet arrives soon enough."""

    def __init__(self, max_time):
        super().__init__()
        self.max_time = max_time

    def decide(self, rows):
        return rows[:, 0] <= self.max_time


class HitClassifier(Policy):
    """Supervised: logistic regression for the chance that a shot hits."""

    def __init__(self, weights, bias, minimum):
        super().__init__()
        self.weights, self.bias = np.array(weights), bias
        self.minimum = minimum

    def decide(self, rows):
        chance = 1 / (1 + np.exp(-(expand(rows) @ self.weights + self.bias)))
        return chance >= self.minimum


def expand(rows):
    """Features and their squares, so the classifier can bend."""
    return np.hstack([rows, rows ** 2])


class QTable(Policy):
    """Tabular Q-learning over a few coarse features."""

    # column -> bin edges
    BINS = {0: (0.5, 0.75, 1.0, 1.35), 1: (0.25, 0.5, 0.75),
            4: (0.1, 0.25, 0.5, 1.0), 5: (0.15, 0.4, 0.8), 8: (0.5,)}
    SHAPE = tuple(len(edges) + 1 for edges in BINS.values())

    def __init__(self, q):
        super().__init__()
        self.q = np.array(q, dtype=float).reshape(-1, 2)

    @classmethod
    def states(cls, rows):
        parts = [np.digitize(rows[:, col], edges)
                 for col, edges in cls.BINS.items()]
        return np.ravel_multi_index(parts, cls.SHAPE)

    def decide(self, rows):
        q = self.q[self.states(rows)]
        return q[:, 1] > q[:, 0]          # column 1 = fire


class DQN(Policy):
    """Deep Q-network; runs in numpy so the game does not need to train."""

    def __init__(self, layers):
        super().__init__()
        self.layers = [(np.array(w), np.array(b)) for w, b in layers]

    def q_values(self, rows):
        out = rows
        for i, (w, b) in enumerate(self.layers):
            out = out @ w.T + b
            if i < len(self.layers) - 1:
                out = np.maximum(out, 0)
        return out

    def decide(self, rows):
        q = self.q_values(rows)
        return q[:, 1] > q[:, 0]


KINDS = {"rule": ThresholdRule, "classifier": HitClassifier,
         "qtable": QTable, "dqn": DQN}


def load_policy(kind, path=MODEL_PATH):
    """A trained policy by name: 'rule', 'classifier', 'qtable' or 'dqn'."""
    if not os.path.exists(path):
        raise FileNotFoundError(path + " is missing: run python train_rl.py")
    with open(path) as f:
        return KINDS[kind](**json.load(f)[kind])
