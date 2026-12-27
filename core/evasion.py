"""Evasive drones. A plan is a list of (heading, climb) genes, one per 0.5 s.

heading is in degrees (0 = east) and climb is a fraction of the speed. The
heading is limited, so every drone still crosses the arena from west to east.
"""
import json
import math
import os

import numpy as np

from core import config as c
from core.entities import Drone3D

MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                          "models", "evasion.json")
GENES = 30
SEGMENT = 30                       # frames each gene lasts
MAX_HEADING, MAX_CLIMB = 60.0, 0.4
LOW = np.array([-MAX_HEADING, -MAX_CLIMB])
HIGH = -LOW
FLOOR = 20.0
MAX_FRAMES = 1200
START = (300.0, 150.0)             # default start (y, z)


def paths(plans, starts, speed=c.DRONE_SPEED):
    """Fly many plans at once.

    plans: (n, GENES, 2). starts: (n, 2) giving y and z. Returns positions of
    shape (n, frames + 1, 3) and each flight's length in frames. The drone
    bounces off the sides, floor and ceiling, so it cannot leave that way.
    """
    n = len(plans)
    position = np.column_stack([np.full(n, -c.DRONE_RADIUS), starts]).astype(float)
    flip = np.ones((n, 2))                  # sideways and vertical bounces
    out = [position.copy()]
    length = np.zeros(n, int)
    for frame in range(MAX_FRAMES):
        flying = length == 0
        if not flying.any():
            break
        gene = plans[:, (frame // SEGMENT) % plans.shape[1]]
        heading = np.radians(gene[:, 0])
        velocity = speed * np.column_stack([
            np.cos(heading), np.sin(heading) * flip[:, 0],
            gene[:, 1] * flip[:, 1]])
        step = velocity * c.DT
        for axis, low, high in ((1, c.DRONE_RADIUS, c.SIZE_Y - c.DRONE_RADIUS),
                                (2, FLOOR, c.SIZE_Z - c.DRONE_RADIUS)):
            ahead = position[:, axis] + step[:, axis]
            bounce = (ahead < low) | (ahead > high)
            step[bounce, axis] *= -1
            flip[bounce, axis - 1] *= -1
        position = position + step * flying[:, None]
        out.append(position.copy())
        done = flying & (position[:, 0] > c.SIZE_X + c.DRONE_RADIUS)
        length[done] = frame + 1
    length[length == 0] = MAX_FRAMES
    return np.stack(out, axis=1), length


class EvasiveDrone(Drone3D):
    """Flies one plan inside the simulation."""

    def __init__(self, plan, name="evasive", start=START, speed=c.DRONE_SPEED):
        path, length = paths(np.asarray(plan, float)[None],
                             np.asarray(start, float)[None], speed)
        self.path = path[0, :length[0] + 1]
        self.pattern, self.speed = name, speed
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


def straight_plan():
    return np.zeros((GENES, 2))


def weave_plan(heading, climb, hold):
    """Hand-written baseline: zigzag, switching every `hold` genes."""
    side = np.where((np.arange(GENES) // hold) % 2 == 0, 1.0, -1.0)
    return np.column_stack([heading * side, climb * side])


def load_plan(name, path=MODEL_PATH):
    """A saved plan: 'weave', 'random_search' or 'genetic'."""
    if not os.path.exists(path):
        raise FileNotFoundError(path + " is missing: run python evolve_drone.py")
    with open(path) as f:
        return np.array(json.load(f)[name])
