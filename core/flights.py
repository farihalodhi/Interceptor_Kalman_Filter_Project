"""Random flights through the arena, for training and testing firing policies."""
import random

import numpy as np

from core import config as c
from core.entities import Drone3D


class RandomDrone(Drone3D):
    """Crosses the arena west to east with 0 to 3 sharp turns."""

    def __init__(self, seed):
        self.seed, self.pattern = seed, "random"
        self.reset()

    def reset(self):
        rng = self.rng = random.Random(self.seed)
        self.time = 0.0
        self.speed = rng.uniform(80, 200)
        self.position = np.array([-c.DRONE_RADIUS, rng.uniform(150, 450),
                                  rng.uniform(80, 200)])
        self.turns = sorted(rng.uniform(1.0, 5.0)
                            for _ in range(rng.randint(0, 3)))
        self.set_velocity(rng.uniform(-25, 25),
                          rng.uniform(-0.15, 0.15) * self.speed)

    def update(self, dt):
        self.time += dt
        if self.turns and self.time >= self.turns[0]:
            self.turns.pop(0)
            self.set_velocity(self.rng.uniform(-70, 70),
                              self.rng.uniform(-0.2, 0.2) * self.speed)
        self.position = self.position + self.velocity * dt
