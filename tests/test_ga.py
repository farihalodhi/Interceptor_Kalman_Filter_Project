import numpy as np
import pytest

import evolve_drone as g
from core import batch, config as c, evasion as e
from core.city import SITE
from core.entities import Turret3D
from core.gru import GRUEstimator
from core.simulation import Simulation


def plans(n, seed=1):
    return g.random_plans(np.random.default_rng(seed), n)


def test_every_plan_crosses_without_leaving_the_arena():
    path, length = e.paths(plans(20), np.tile(e.START, (20, 1)))
    assert (length < e.MAX_FRAMES).all()
    for p, n in zip(path, length):
        assert p[n, 0] > c.SIZE_X
        assert (p[:n + 1, 1] >= 0).all() and (p[:n + 1, 1] <= c.SIZE_Y).all()
        assert (p[:n + 1, 2] >= 0).all() and (p[:n + 1, 2] <= c.SIZE_Z).all()


@pytest.mark.parametrize("noise", [15, 80])
def test_batch_scoring_matches_the_live_simulation(noise):
    flights = plans(3)
    path, length = e.paths(flights, np.tile(e.START, (3, 1)))
    errors = np.array([batch.radar_noise(noise, s, e.MAX_FRAMES)
                       for s in (101, 102, 103)])
    hits, shots = batch.hits_and_shots(path, length, noise, errors, [0] * 3)
    for i, seed in enumerate((101, 102, 103)):
        turret = Turret3D("t", SITE, GRUEstimator(noise))
        sim = Simulation(noise, seed, auto_reset=False, turrets=[turret])
        sim.drone = e.EvasiveDrone(flights[i])
        while not sim.drone.is_out():
            sim.update()
        assert (hits[i], shots[i]) == (turret.hits, turret.shots)


def test_breeding_keeps_the_best_and_respects_limits():
    rng = np.random.default_rng(0)
    parents = plans(8)
    score = np.arange(8.0)[::-1]
    children = g.breed(rng, parents, score, 0.5)
    assert np.array_equal(children[0], parents[7])
    assert (children >= e.LOW).all() and (children <= e.HIGH).all()


@pytest.mark.parametrize("name", ["weave", "random_search", "genetic"])
def test_saved_plans_load(name):
    assert e.load_plan(name).shape == (e.GENES, 2)
