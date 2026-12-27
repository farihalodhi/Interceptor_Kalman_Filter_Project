import numpy as np
import torch

import train_gru
from core import config as c
from core.estimators import KalmanFilter3D
from core.gru import Corrector, GRUEstimator, load_model


def test_untrained_network_is_the_plain_kalman_filter():
    gru = GRUEstimator(15, Corrector().eval())
    kalman = KalmanFilter3D(15, c.KALMAN_ACCEL)
    for z in train_gru.flight(1)[:60]:
        gru.step(z, c.DT)
        kalman.step(z, c.DT)
    assert np.allclose(gru.predict_ahead(1.0), kalman.predict_ahead(1.0))


def test_saved_model_beats_kalman_on_unseen_flights():
    seeds = range(5900, 5920)          # outside training and validation
    rows = [train_gru.example(s) for s in seeds]
    x, error = (torch.from_numpy(np.stack(p)) for p in zip(*rows))
    with torch.no_grad():
        trained = train_gru.loss_of(load_model(), x, error)
        plain = train_gru.loss_of(Corrector(), x, error)
    assert trained < plain


def test_reset_clears_the_memory():
    gru = GRUEstimator(15)
    path = train_gru.flight(2)[:40]
    results = []
    for _ in range(2):
        gru.reset()
        for z in path:
            gru.step(z, c.DT)
        results.append(gru.predict_ahead(1.0))
    assert np.allclose(*results)
