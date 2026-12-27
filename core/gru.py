"""A GRU that learns to correct the Kalman filter's prediction.

The Kalman filter still does the tracking. At every step the GRU reads what the
filter saw and outputs a position and a velocity correction (dp, dv), so that
prediction(t) = kalman.predict_ahead(t) + dp + dv * t.
"""
import os
from functools import lru_cache

import numpy as np
import torch
from torch import nn

from core import config as c
from core.estimators import KalmanFilter3D

MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                          "models", "gru.pt")
FEATURES = 11
SCALE = 50.0          # the network works in units of 50 px (and px/s)


def features(kalman, z, noise, dt, age):
    """Inputs for one radar reading; updates the filter. Position independent."""
    kalman.predict(dt)
    innovation = z - kalman.x[:3] if kalman.initialized else np.zeros(3)
    kalman.update(z)
    return np.concatenate([innovation / 100, (z - kalman.x[:3]) / 100,
                           kalman.x[3:] / 200,
                           [noise / 100, min(age, 5.0) / 5]]).astype(np.float32)


class Corrector(nn.Module):
    def __init__(self, hidden=64):
        super().__init__()
        self.gru = nn.GRU(FEATURES, hidden, batch_first=True)
        self.head = nn.Linear(hidden, 6)
        nn.init.zeros_(self.head.weight)    # untrained = plain Kalman filter
        nn.init.zeros_(self.head.bias)

    def forward(self, x, state=None):
        out, state = self.gru(x, state)
        return self.head(out) * SCALE, state


torch.set_num_threads(1)     # fastest for one tiny model, and repeatable


@lru_cache(maxsize=None)
def load_model(path=MODEL_PATH):
    if not os.path.exists(path):
        raise FileNotFoundError(path + " is missing: run python train_gru.py")
    model = Corrector()
    model.load_state_dict(torch.load(path, weights_only=True))
    return model.eval()


class GRUEstimator:
    def __init__(self, noise=15, model=None):
        self.model = load_model() if model is None else model
        self.kalman = KalmanFilter3D(noise, c.KALMAN_ACCEL)
        self.reset()

    def set_noise(self, noise):
        self.kalman.set_noise(noise)

    def reset(self):
        self.kalman.reset()
        self.state = None
        self.age = 0.0
        self.correction = np.zeros(6)

    def step(self, z, dt):
        self.age += dt
        row = features(self.kalman, np.asarray(z, dtype=float),
                       self.kalman.noise, dt, self.age)
        with torch.no_grad():
            out, self.state = self.model(torch.from_numpy(row)[None, None],
                                         self.state)
        self.correction = out[0, 0].numpy().astype(float)

    def predict_ahead(self, t):
        return (self.kalman.predict_ahead(t)
                + self.correction[:3] + self.correction[3:] * t)
