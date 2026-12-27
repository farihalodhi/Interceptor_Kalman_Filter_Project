"""Unsupervised learning: group flight tracks by how the drone moves.

K-Means is fitted on features of radar tracks (after Kalman smoothing), with
no behaviour labels. A new track is put in the nearest cluster.
"""
import json
import math
import os
import random

import numpy as np

from core import config as c
from core.entities import Drone3D
from core.estimators import KalmanFilter3D

MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                          "models", "tracks.json")
FEATURE_NAMES = ("speed", "mean_turn", "max_turn", "straightness", "climb")
# behaviour: (speed range, seconds between turns, climb range)
BEHAVIOURS = {"cruiser": ((90, 130), None, (0.0, 0.1)),
              "sprinter": ((180, 230), None, (0.0, 0.1)),
              "weaver": ((100, 150), (0.8, 1.3), (0.0, 0.1)),
              "climber": ((90, 130), None, (0.45, 0.7))}
SAMPLE = 30                  # one point every 0.5 s
MIN_POINTS = 5               # 2 s of track before it can be classified


def behaviour_flight(kind, seed, frames=420):
    """True positions of one flight. The label is only used for evaluation."""
    speeds, every, climbs = BEHAVIOURS[kind]
    rng = random.Random(seed)
    speed, heading = rng.uniform(*speeds), rng.uniform(-math.pi, math.pi)
    climb = rng.choice((-1, 1)) * rng.uniform(*climbs)
    next_turn = rng.uniform(*every) if every else math.inf
    position, side, path = np.zeros(3), rng.choice((-1, 1)), []
    for i in range(frames):
        if i * c.DT >= next_turn:
            heading += side * rng.uniform(math.pi / 4, math.pi / 2)
            side = -side
            next_turn += rng.uniform(*every)
        position = position + speed * c.DT * np.array(
            [math.cos(heading), math.sin(heading), climb])
        path.append(position)
    return np.array(path)


def features(points):
    """Five numbers describing points sampled every 0.5 s."""
    steps = np.diff(np.asarray(points), axis=0)
    flat = np.linalg.norm(steps[:, :2], axis=1)
    heading = np.unwrap(np.arctan2(steps[:, 1], steps[:, 0]))
    turn = np.abs(np.diff(heading))
    length = np.linalg.norm(steps, axis=1).sum()
    net = np.linalg.norm(points[-1] - points[0])
    return np.array([flat.sum() / (len(steps) * SAMPLE * c.DT),
                     turn.mean(), turn.max(), net / max(length, 1e-9),
                     np.abs(steps[:, 2]).sum() / max(flat.sum(), 1e-9)])


class ReplayDrone(Drone3D):
    """Flies one behaviour flight in the simulation, for the viewer."""

    def __init__(self, kind, seed=1):
        path = behaviour_flight(kind, seed)
        path = path - path.mean(0) + (c.SIZE_X / 2, 300, 0)
        path[:, 2] += 40 - path[:, 2].min()        # stay above the ground
        self.path, self.pattern = path, kind
        self.reset()

    def reset(self):
        self.time, self.index = 0.0, 0
        self.position = self.path[0].copy()
        self.velocity = (self.path[1] - self.path[0]) / c.DT

    def update(self, dt):              # one path point per fixed time step
        self.time += dt
        self.index = min(self.index + 1, len(self.path) - 1)
        self.velocity = (self.path[self.index] - self.position) / dt
        self.position = self.path[self.index].copy()

    def is_out(self):
        return self.index >= len(self.path) - 1


class TrackMonitor:
    """Feed it radar readings; it collects the smoothed track."""

    def __init__(self, noise=15):
        self.kalman = KalmanFilter3D(noise, c.KALMAN_ACCEL)
        self.reset()

    def reset(self):
        self.kalman.reset()
        self.frames, self.points = 0, []

    def step(self, z, dt=c.DT):
        self.kalman.step(z, dt)
        self.frames += 1
        # skip the first second while the filter's velocity settles
        if self.frames >= 60 and self.frames % SAMPLE == 0:
            self.points.append(self.kalman.position())

    def features(self):
        if len(self.points) < MIN_POINTS:
            return None
        return features(np.array(self.points))


def track_of(path, noise, seed):
    """Features of a whole flight seen through the noisy radar."""
    monitor = TrackMonitor(noise)
    rng = np.random.default_rng(seed)
    for position in path:
        monitor.step(position + rng.normal(0, noise, 3))
    return monitor.features()


class TrackClusterer:
    def __init__(self, path=MODEL_PATH):
        with open(path) as f:
            model = json.load(f)
        self.mean = np.array(model["mean"])
        self.scale = np.array(model["scale"])
        self.centres = np.array(model["centres"])
        self.names = model["names"]

    def classify(self, row):
        z = (row - self.mean) / self.scale
        return self.names[int(((self.centres - z) ** 2).sum(1).argmin())]
