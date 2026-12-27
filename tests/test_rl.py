import numpy as np
import pytest

from core import firing as f
from core.city import SITE
from core.entities import Turret3D
from core.episodes import cooldown_frames, play, record
from core.flights import RandomDrone
from core.gru import GRUEstimator
from core.simulation import Simulation


def live(policy, noise, seed, pattern):
    turret = Turret3D("t", SITE, GRUEstimator(noise), policy)
    sim = Simulation(noise, seed, pattern, auto_reset=False, turrets=[turret])
    while not sim.drone.is_out():
        sim.update()
    return turret.hits, turret.shots


@pytest.mark.parametrize("policy", [None, f.ThresholdRule(1.2)])
@pytest.mark.parametrize("pattern,seed", [("straight", 101), ("turning", 102)])
def test_replay_matches_the_live_simulation(policy, pattern, seed):
    episode = record(15, seed, pattern)
    replay = play(episode, policy or f.AlwaysFire())
    assert replay == live(policy, 15, seed, pattern)


@pytest.mark.parametrize("kind", list(f.KINDS))
def test_saved_policy_is_the_same_live_and_replayed(kind):
    episode = record(40, 103, "diagonal")
    assert play(episode, f.load_policy(kind)) == live(
        f.load_policy(kind), 40, 103, "diagonal")


def test_shots_respect_the_cooldown():
    episode = record(15, 101)
    hits, shots = play(episode, f.AlwaysFire())
    span = episode.frames[-1] - episode.frames[0]
    assert shots == span // cooldown_frames() + 1
    assert 0 <= hits <= shots


def test_random_flight_repeats_after_reset():
    drone = RandomDrone(5)
    paths = []
    for _ in range(2):
        drone.reset()
        for _ in range(300):
            drone.update(1 / 60)
        paths.append(drone.position)
    assert np.allclose(*paths)


def test_q_learning_learns_to_hold_bad_shots():
    import train_rl
    rows = np.zeros((400, len(f.FEATURES)))
    rows[::2, 0] = 2.0              # long flight time: these shots miss
    rows[1::2, 0] = 0.6             # short flight time: these shots hit
    hits = rows[:, 0] < 1
    data = (rows, hits, np.array([400]), np.full(400, 400))
    policy = f.QTable(train_rl.q_learning(data, 0.5, 0.97, episodes=300))
    assert list(policy.decide(rows[:2])) == [False, True]
