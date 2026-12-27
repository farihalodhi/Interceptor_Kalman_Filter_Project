import numpy as np
import pytest

from core import config as c
from core.city import SITE
from core.duel import AceDrone, Search
from core.entities import Turret3D
from core.estimators import KalmanFilter3D
from core.simulation import Simulation


def positions(n=30):
    rng = np.random.default_rng(0)
    return rng.uniform((50, 100, 60), (850, 500, 240), (n, 3))


@pytest.mark.parametrize("depth", [2, 3])
def test_alpha_beta_agrees_with_minimax_and_visits_less(depth):
    full, pruned = Search(SITE, depth, False), Search(SITE, depth)
    for p in positions(10 if depth == 2 else 4):
        p = tuple(map(float, p))
        bullets = [full.shot(p, (c.DRONE_SPEED, 0.0, 0.0))]
        assert full.best_move(p, [1, 1], bullets) == \
            pruned.best_move(p, [1, 1], bullets)
    assert pruned.nodes < full.nodes


def test_drone_leaves_the_path_of_a_bullet():
    search = Search(SITE, 1)
    p = (450.0, 300.0, 150.0)
    bullet = search.shot(p, (c.DRONE_SPEED, 0.0, 0.0))
    move, value = search.best_move(p, [1, 1], [bullet])
    assert move != 0 and value < 1


def test_ace_crosses_the_arena_untouched_by_a_kalman_turret():
    turret = Turret3D("t", SITE, KalmanFilter3D(15, c.KALMAN_ACCEL))
    sim = Simulation(15, 101, auto_reset=False, turrets=[turret])
    sim.drone = AceDrone(SITE, 2)
    for _ in range(1500):
        sim.update()
        x, y, z = sim.drone.position
        assert 0 <= y <= c.SIZE_Y and 0 <= z <= c.SIZE_Z
        if sim.drone.is_out():
            break
    assert sim.drone.is_out() and turret.shots > 5 and turret.hits == 0


def test_delayed_drone_does_not_see_a_new_bullet():
    drone = AceDrone(SITE, 1, reaction=0.5)
    drone.see([object()])
    assert drone.visible == []
