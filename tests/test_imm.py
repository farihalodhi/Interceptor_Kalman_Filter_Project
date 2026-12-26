import numpy as np

from core.estimators import KalmanFilter3D
from core.imm import IMMEstimator


def readings(turn_at=None, frames=240, noise=5):
    rng = np.random.default_rng(0)
    position, velocity = np.array([0.0, 100, 100]), np.array([130.0, 0, 0])
    for i in range(frames):
        if i == turn_at:
            velocity = np.array([0.0, 130, 0])
        position = position + velocity / 60
        yield position + rng.normal(0, noise, 3)


def test_identical_modes_give_the_plain_kalman_filter():
    imm, kalman = IMMEstimator(5, 60, 60), KalmanFilter3D(5, 60)
    for z in readings(turn_at=100):
        imm.step(z, 1 / 60)
        kalman.step(z, 1 / 60)
    assert np.allclose(imm.predict_ahead(1.0), kalman.predict_ahead(1.0))


def test_sharp_turn_raises_the_manoeuvre_probability():
    imm, history = IMMEstimator(5), []
    for z in readings(turn_at=120):
        imm.step(z, 1 / 60)
        history.append(imm.mode_probabilities()["manoeuvre"])
        assert abs(imm.mu.sum() - 1) < 1e-9
    assert history[119] < 0.5
    assert max(history[120:180]) > 0.9


def test_reset_forgets_the_last_track():
    imm = IMMEstimator()
    for z in readings(frames=30):
        imm.step(z, 1 / 60)
    imm.reset()
    imm.step([1, 2, 3], 1 / 60)
    assert np.allclose(imm.position(), [1, 2, 3])
    assert np.allclose(imm.velocity(), 0)
