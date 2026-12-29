"""The viewer's extras: they must show the models, not change them."""
import numpy as np
import pytest

import hud
from core import config as c, mission
from core.city import SITE
from core.duel import MANOEUVRES, Search
from core.entities import Turret3D
from core.estimators import RawEstimator
from core.player import Trigger, aim_along
from core.search import search
from core.simulation import Simulation


@pytest.mark.parametrize("method", mission.METHODS)
def test_recording_the_search_does_not_change_it(method):
    grid = mission.plan()[2]
    order = []
    plain = search(grid, mission.START, mission.GOAL, method)
    assert search(grid, mission.START, mission.GOAL, method, order) == plain
    assert len(order) == len(set(order)) == plain[2]
    assert order[0] == mission.START and order[-1] == mission.GOAL


@pytest.mark.parametrize("depth", [1, 2])
def test_duel_keeps_a_score_for_every_drawn_move(depth):
    finder = Search(SITE, depth)
    here = (450.0, 300.0, 150.0)
    bullet = finder.shot(here, (c.DRONE_SPEED, 0.0, 0.0))
    move, value = finder.best_move(here, [1, 1], [bullet])
    assert len(finder.root) == len(MANOEUVRES)
    assert finder.root[move] == value == min(finder.root)


def test_player_turret_only_fires_when_told():
    player = Turret3D("You", SITE, RawEstimator(), Trigger())
    sim = Simulation(15, 1, auto_reset=False, turrets=[player])
    for _ in range(200):
        sim.update()
    assert player.shots == 0


@pytest.mark.parametrize("pattern", ["straight", "diagonal", "turning"])
def test_leading_the_target_with_the_mouse_hits(pattern):
    player = Turret3D("You", SITE, RawEstimator(), Trigger())
    sim = Simulation(15, 1, pattern, auto_reset=False, turrets=[player])
    for _ in range(90):
        sim.update()
    drone = sim.drone
    # a perfect player clicks where the drone will be when the bullet arrives
    t = 0.0
    for _ in range(8):
        lead = drone.position + drone.velocity * t
        t = np.linalg.norm(lead - player.position) / c.PROJECTILE_SPEED
    camera = np.array([450.0, -700.0, 430.0])
    target = aim_along(camera, lead, player.position, drone.position,
                       drone.velocity)
    assert player.fire_at(target)
    for _ in range(int(t * 60) + 10):
        sim.update()
    assert player.hits == 1


def test_every_mode_has_a_plain_caption():
    for mode in range(len(hud.MODES)):
        for variant in hud.LABELS:
            story, key = hud.captions({"mode": mode, "watched": "Kalman",
                                       "variant": variant})
            assert story and key
            assert max(len(story), len(key)) * hud.TEXT + 36 <= 960
