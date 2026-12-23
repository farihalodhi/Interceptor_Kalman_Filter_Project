import numpy as np

from core.entities import Drone3D
from core.estimators import KalmanFilter3D, LeastSquaresEstimator
from core.simulation import Simulation, segment_hit


def fly(estimator):
    start, velocity = np.array([0.0, 10, 50]), np.array([100.0, 20, 5])
    for i in range(1, 121):
        estimator.step(start + velocity * i / 60, 1 / 60)
    return estimator.predict_ahead(1.0), start + velocity * 3.0


def test_trackers_predict_a_clean_straight_path():
    for estimator in (KalmanFilter3D(noise=1), LeastSquaresEstimator()):
        got, expected = fly(estimator)
        assert np.linalg.norm(got - expected) < 1.0


def test_turning_drone_climbs_after_the_turn():
    drone = Drone3D("turning")
    for _ in range(240):
        drone.update(1 / 60)
    assert drone.turned and drone.velocity[2] > 0


def test_fast_bullet_cannot_pass_through():
    p = np.array
    assert segment_hit(p([-50.0, 0, 0]), p([50.0, 0, 0]),
                       p([0.0, 0, 0]), p([0.0, 0, 0]), 5)


def test_same_seed_same_result():
    scores = []
    for _ in range(2):
        sim = Simulation(seed=7, auto_reset=False)
        for _ in range(300):
            sim.update()
        scores.append([(t.hits, t.shots) for t in sim.turrets])
    assert scores[0] == scores[1]
