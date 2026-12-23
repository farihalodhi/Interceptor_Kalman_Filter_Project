"""City layout as plain data, so routing and placement can reuse it later."""
import random
from dataclasses import dataclass

from core import config as c

BLOCK = 75.0
SITE = (c.SIZE_X * 0.6, 40.0, 0.0)   # the turret position


@dataclass(frozen=True)
class Building:
    x: float        # south-west corner
    y: float
    width: float
    depth: float
    height: float


def generate(seed=5):
    rng = random.Random(seed)
    buildings = []
    for i in range(-3, 15):
        for j in range(1, 13):
            x, y = i * BLOCK + 12, j * BLOCK + 12
            width, depth = rng.uniform(34, 52), rng.uniform(34, 52)
            inside = 0 <= x < c.SIZE_X and y < c.SIZE_Y
            if inside:
                # stay under the turret's line of fire
                cap = min(70.0, (y - SITE[1]) * 0.22)
                height = rng.uniform(0.35, 1.0) * cap
            else:
                height = rng.uniform(40, 220)      # skyline behind the arena
            if rng.random() < 0.85:
                buildings.append(Building(x, y, width, depth, height))
    return buildings
