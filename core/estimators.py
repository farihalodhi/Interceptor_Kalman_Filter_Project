"""Every tracker has reset(), step(z, dt) and predict_ahead(t)."""
from collections import deque

import numpy as np


class RawEstimator:
    """Latest radar reading, no velocity (the baseline)."""

    def reset(self):
        self.z = None

    def __init__(self):
        self.reset()

    def step(self, z, dt):
        self.z = np.array(z, dtype=float)

    def predict_ahead(self, t):
        return self.z.copy()


class LeastSquaresEstimator:
    """Straight-line fit through the last `window` seconds of readings."""

    def __init__(self, window=1.0):
        self.window = window
        self.reset()

    def reset(self):
        self.time = 0.0
        self.data = deque()
        self.fit = None

    def step(self, z, dt):
        self.time += dt
        self.data.append((self.time, np.array(z, dtype=float)))
        while self.data[0][0] < self.time - self.window:
            self.data.popleft()
        self.fit = None       # refit once per step, however often it is asked

    def predict_ahead(self, t):
        if len(self.data) < 2:
            return self.data[-1][1].copy()
        if self.fit is None:
            times = np.array([d[0] for d in self.data]) - self.time
            points = np.array([d[1] for d in self.data])
            self.fit = np.polyfit(times, points, 1)
        slope, now = self.fit
        return now + slope * t


class KalmanFilter3D:
    """Constant-velocity Kalman filter, state [x, y, z, vx, vy, vz]."""

    def __init__(self, noise=15, accel_noise=60):
        self.accel_noise = accel_noise
        self.H = np.hstack([np.eye(3), np.zeros((3, 3))])
        self.set_noise(noise)
        self.reset()

    def set_noise(self, noise):
        self.noise = noise
        self.R = np.eye(3) * max(noise, 1e-3) ** 2

    def reset(self):
        self.x = np.zeros(6)
        self.P = np.eye(6)
        self.initialized = False

    def predict(self, dt):
        if not self.initialized:
            return
        I = np.eye(3)
        F = np.eye(6)
        F[:3, 3:] = I * dt
        Q = self.accel_noise ** 2 * np.block(
            [[I * dt**4 / 4, I * dt**3 / 2],
             [I * dt**3 / 2, I * dt**2]])
        self.x = F @ self.x
        self.P = F @ self.P @ F.T + Q

    def update(self, z):
        z = np.asarray(z, dtype=float)
        if not self.initialized:
            self.x = np.concatenate([z, np.zeros(3)])
            self.P = np.diag([max(self.noise, 1e-3) ** 2] * 3 + [200.0**2] * 3)
            self.initialized = True
            return
        S = self.H @ self.P @ self.H.T + self.R
        K = self.P @ self.H.T @ np.linalg.inv(S)
        self.x = self.x + K @ (z - self.H @ self.x)
        self.P = (np.eye(6) - K @ self.H) @ self.P

    def step(self, z, dt):
        self.predict(dt)
        self.update(z)

    def position(self):
        return self.x[:3].copy()

    def velocity(self):
        return self.x[3:].copy()

    def predict_ahead(self, t):
        return self.x[:3] + self.x[3:] * t
