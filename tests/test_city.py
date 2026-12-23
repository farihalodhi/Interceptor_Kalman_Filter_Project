import numpy as np

from core import city
from core.entities import PATTERNS, Drone3D


def test_same_seed_gives_same_city():
    assert city.generate(3) == city.generate(3)


def test_no_building_blocks_a_line_of_fire():
    buildings = city.generate()
    site = np.array(city.SITE)
    for pattern in PATTERNS:
        drone = Drone3D(pattern)
        while not drone.is_out():
            drone.update(0.1)
            if drone.position[0] < 0:
                continue
            for s in np.linspace(0, 1, 100):
                x, y, z = site + s * (drone.position - site)
                for b in buildings:
                    assert not (b.x <= x <= b.x + b.width
                                and b.y <= y <= b.y + b.depth
                                and z < b.height)
