"""Tests for RadarSensor (radar_sensor.py) and KalmanFilter (kalman_filter.py).

Thresholds are deliberately loose so tests are robust, but tight enough to
catch real bugs. Numbers come from the project report (e.g. Kalman RMSE ~4-6 px
vs raw ~21 px at noise 15).

ASSUMPTIONS to check against your code (marked ASSUMPTION):
  - RadarSensor.measure(drone) reads drone.x and drone.y and returns (x, y)
  - KalmanFilter.position() / velocity() return 2 values (tuple, list or array)
  - KalmanFilter.predict_ahead(t) returns the predicted (x, y)
"""
import numpy as np
import pytest

from kalman_filter import KalmanFilter
from radar_sensor import RadarSensor

DT = 1 / 60


class FakeDrone:
    """Minimal stand-in so sensor tests don't need the real Drone."""  # ASSUMPTION: x, y attributes

    def __init__(self, x=100.0, y=100.0):
        self.x = x
        self.y = y


def vec(v):
    return np.asarray(v, dtype=float).ravel()[:2]


def run_filter(noise, seed, steps=600, start=(50.0, 200.0), vel=(130.0, 40.0)):
    """Feed a constant-velocity target through radar + filter.
    Returns (kalman_rmse, raw_rmse, final_kf, final_true_vel)."""
    kf = KalmanFilter(noise=noise)
    radar = RadarSensor(noise=noise, seed=seed)
    se_k = se_r = n = 0
    for i in range(steps):
        t = i * DT
        tx, ty = start[0] + vel[0] * t, start[1] + vel[1] * t
        z = vec(radar.measure(FakeDrone(tx, ty)))
        kf.predict(DT)
        kf.update(z)
        if i >= 20:  # warm-up, same as the game
            p = vec(kf.position())
            se_k += (p[0] - tx) ** 2 + (p[1] - ty) ** 2
            se_r += (z[0] - tx) ** 2 + (z[1] - ty) ** 2
            n += 1
    return np.sqrt(se_k / n), np.sqrt(se_r / n), kf, vel


# ------------------------------------------------------------------ RadarSensor
class TestRadarSensor:
    def sample(self, noise, seed=3, n=5000):
        radar = RadarSensor(noise=noise, seed=seed)
        d = FakeDrone(100, 100)
        return np.array([vec(radar.measure(d)) for _ in range(n)]) - 100

    def test_unbiased(self):
        err = self.sample(15)
        assert np.all(np.abs(err.mean(axis=0)) < 1.5)  # SE ~0.2 px

    @pytest.mark.parametrize("noise", [5, 15, 60, 100])
    def test_per_axis_std_matches_noise(self, noise):
        err = self.sample(noise)
        assert err.std(axis=0) == pytest.approx([noise, noise], rel=0.08)

    def test_rmse_is_noise_times_sqrt2(self):
        # report: raw RMSE 21.2 at noise 15, 141.5 at noise 100
        err = self.sample(15)
        rmse = np.sqrt((err ** 2).sum(axis=1).mean())
        assert rmse == pytest.approx(15 * np.sqrt(2), rel=0.08)

    def test_same_seed_is_reproducible(self):
        d = FakeDrone()
        a = [vec(RadarSensor(15, seed=7).measure(d)) for _ in range(1)]
        b = [vec(RadarSensor(15, seed=7).measure(d)) for _ in range(1)]
        assert np.allclose(a, b)

    def test_different_seeds_differ(self):
        d = FakeDrone()
        assert not np.allclose(vec(RadarSensor(15, seed=1).measure(d)),
                               vec(RadarSensor(15, seed=2).measure(d)))

    def test_set_noise_changes_spread(self):
        radar = RadarSensor(noise=5, seed=4)
        d = FakeDrone()
        small = np.std([vec(radar.measure(d))[0] for _ in range(2000)])
        radar.set_noise(60)
        big = np.std([vec(radar.measure(d))[0] for _ in range(2000)])
        assert big > 8 * small


# ----------------------------------------------------------------- KalmanFilter
class TestKalmanFilter:
    def test_first_reading_initialises_position(self):
        kf = KalmanFilter(noise=15)
        kf.update((123.0, 45.0))
        assert vec(kf.position()) == pytest.approx([123.0, 45.0])

    def test_reset_forgets_previous_track(self):
        kf = KalmanFilter(noise=15)
        for _ in range(50):
            kf.predict(DT)
            kf.update((500.0, 500.0))
        kf.reset()
        kf.update((10.0, 20.0))
        assert vec(kf.position()) == pytest.approx([10.0, 20.0])

    def test_converges_on_stationary_target(self):
        for seed in range(1, 6):
            rng = np.random.default_rng(seed)
            kf = KalmanFilter(noise=15)
            for _ in range(300):
                kf.predict(DT)
                kf.update((300 + rng.normal(0, 15), 200 + rng.normal(0, 15)))
            err = np.linalg.norm(vec(kf.position()) - [300, 200])
            assert err < 15  # one sigma of the raw sensor; observed max ~8

    @pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
    def test_estimates_velocity(self, seed):
        _, _, kf, vel = run_filter(noise=15, seed=seed)
        assert np.linalg.norm(vec(kf.velocity()) - vel) < 25  # observed worst ~10

    @pytest.mark.parametrize("noise", [15, 60, 100])
    def test_beats_raw_radar(self, noise):
        # The central claim of the project: filtering cuts position error.
        for seed in range(1, 6):
            k, r, _, _ = run_filter(noise=noise, seed=seed)
            assert k < r / 2  # report shows a 4-6x improvement

    def test_rmse_in_reported_range_at_noise_15(self):
        k, r, _, _ = run_filter(noise=15, seed=1)
        assert 2 < k < 8        # report: 4.4 px
        assert 18 < r < 25      # report: 21.2 px

    def test_predict_ahead_zero_is_current_position(self):
        _, _, kf, _ = run_filter(noise=15, seed=1)
        assert vec(kf.predict_ahead(0.0)) == pytest.approx(vec(kf.position()))

    def test_predict_ahead_is_linear_extrapolation(self):
        _, _, kf, _ = run_filter(noise=15, seed=1)
        t = 0.5
        expected = vec(kf.position()) + vec(kf.velocity()) * t
        assert vec(kf.predict_ahead(t)) == pytest.approx(expected, abs=1e-6)

    def test_predict_ahead_lands_near_true_future_position(self):
        _, _, kf, vel = run_filter(noise=15, seed=1, steps=600)
        t_end = 599 * DT
        now = np.array([50 + 130 * t_end, 200 + 40 * t_end])
        future = now + np.array(vel) * 0.5
        assert np.linalg.norm(vec(kf.predict_ahead(0.5)) - future) < 20

    def test_higher_noise_trusts_the_sensor_less(self):
        def jump(noise):
            kf = KalmanFilter(noise=noise)
            for _ in range(100):
                kf.predict(DT)
                kf.update((0.0, 0.0))
            kf.predict(DT)
            kf.update((100.0, 0.0))  # sudden outlier
            return vec(kf.position())[0]

        assert jump(100) < jump(5)

    def test_is_deterministic(self):
        a = run_filter(15, seed=9)[0]
        b = run_filter(15, seed=9)[0]
        assert a == b