"""REQ-01 to REQ-04: radar noise, Kalman filter, RMSE, reproducibility.

>>> EDIT THE IMPORTS AND CALLS BELOW TO MATCH YOUR REAL CODE <<<
"""
import numpy as np
import pytest

# ---- EDIT: change to your real module / class names ----
from radar import Radar
from kalman_filter import KalmanFilter
from experiments import run_experiment
# --------------------------------------------------------

DT = 1 / 60


# ---------- REQ-01: Gaussian noise on true x and y ----------
@pytest.mark.parametrize("noise", [5, 30, 100])
def test_req01_noise_std_matches_setting(noise):
    radar = Radar(noise=noise, seed=1)
    true = np.array([400.0, 300.0])
    errs = np.array([radar.read(true) - true for _ in range(5000)])
    assert errs[:, 0].std() == pytest.approx(noise, rel=0.1)   # x
    assert errs[:, 1].std() == pytest.approx(noise, rel=0.1)   # y
    assert abs(errs.mean()) < noise * 0.1                      # unbiased


def test_req01_zero_noise_returns_true_position():
    radar = Radar(noise=0, seed=1)
    true = np.array([10.0, 20.0])
    assert np.allclose(radar.read(true), true)


# ---------- REQ-02: init from first reading, then predict/update ----------
def test_req02_initialises_from_first_reading():
    kf = KalmanFilter(dt=DT, accel_noise=60, meas_noise=15)
    kf.init_state(np.array([100.0, 250.0]))
    assert kf.x[0] == 100.0 and kf.x[1] == 250.0   # position from reading
    assert kf.P[2, 2] > kf.P[0, 0]                  # large velocity uncertainty


def test_req02_state_is_x_y_vx_vy_after_cycles():
    kf = KalmanFilter(dt=DT, accel_noise=60, meas_noise=15)
    kf.init_state(np.array([0.0, 0.0]))
    for i in range(1, 300):
        kf.predict()
        kf.update(np.array([120.0 * i * DT, 0.0]))
    assert kf.x.shape == (4,)
    assert kf.x[2] == pytest.approx(120.0, abs=3.0)   # vx learned
    assert kf.x[3] == pytest.approx(0.0, abs=3.0)     # vy learned


def test_req02_predict_moves_position_by_velocity():
    kf = KalmanFilter(dt=DT, accel_noise=60, meas_noise=15)
    kf.x = np.array([0.0, 0.0, 120.0, -60.0])
    kf.predict()
    assert kf.x[0] == pytest.approx(120.0 * DT)
    assert kf.x[1] == pytest.approx(-60.0 * DT)


def test_req02_update_reduces_uncertainty():
    kf = KalmanFilter(dt=DT, accel_noise=60, meas_noise=15)
    kf.init_state(np.array([0.0, 0.0]))
    kf.predict()
    before = np.trace(kf.P)
    kf.update(np.array([1.0, 1.0]))
    assert np.trace(kf.P) < before


# ---------- REQ-03: Kalman RMSE < raw RMSE ----------
@pytest.mark.parametrize("path", ["straight", "diagonal", "turning"])
@pytest.mark.parametrize("noise", [15, 60, 100])
def test_req03_kalman_rmse_lower_than_raw(path, noise):
    res = run_experiment(path=path, noise=noise, seeds=range(1, 11))
    assert res.rmse_kalman < res.rmse_raw


# ---------- REQ-04: reproducibility ----------
def test_req04_same_seed_same_results():
    a = run_experiment(path="turning", noise=30, seeds=[7])
    b = run_experiment(path="turning", noise=30, seeds=[7])
    assert a.rmse_kalman == b.rmse_kalman
    assert a.hit_rate_kalman == b.hit_rate_kalman


def test_req04_different_seed_changes_noise():
    a = Radar(noise=30, seed=1).read(np.array([0.0, 0.0]))
    b = Radar(noise=30, seed=2).read(np.array([0.0, 0.0]))
    assert not np.allclose(a, b)
