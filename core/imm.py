"""Interacting Multiple Model filter: an HMM over motion modes + Kalman filters.

Hidden mode (HMM state): 'cruise' (small acceleration) or 'manoeuvre' (large).
Each mode has its own constant-velocity Kalman filter. Every step the filters
are mixed using the HMM transition matrix, run, and re-weighted by how well
each one predicted the new radar reading.
"""
import numpy as np

from core.estimators import KalmanFilter3D

MODES = ("cruise", "manoeuvre")


class IMMEstimator:
    def __init__(self, noise=15, cruise=5, manoeuvre=200, stay=0.99):
        # stay = chance of keeping the same mode from one 1/60 s step to the next
        self.filters = [KalmanFilter3D(noise, cruise),
                        KalmanFilter3D(noise, manoeuvre)]
        self.transition = np.array([[stay, 1 - stay],
                                    [1 - stay, stay]])
        self.reset()

    def set_noise(self, noise):
        for f in self.filters:
            f.set_noise(noise)

    def reset(self):
        for f in self.filters:
            f.reset()
        self.mu = np.full(len(MODES), 1 / len(MODES))   # mode probabilities
        self.x = np.zeros(6)
        self.initialized = False

    def step(self, z, dt):
        z = np.asarray(z, dtype=float)
        if not self.initialized:
            for f in self.filters:
                f.update(z)
            self.x = self.filters[0].x.copy()
            self.initialized = True
            return

        # 1. HMM prediction, then mix the filters' previous estimates
        prior = self.transition.T @ self.mu
        mix = self.transition * self.mu[:, None] / prior    # [from, to]
        states = np.array([f.x for f in self.filters])
        covs = np.array([f.P for f in self.filters])
        for j, f in enumerate(self.filters):
            x = mix[:, j] @ states
            d = states - x
            f.x = x
            f.P = np.einsum("i,ijk->jk", mix[:, j],
                            covs + d[:, :, None] * d[:, None, :])

        # 2. each filter predicts, is scored against z, then updates
        log_likelihood = np.empty(len(MODES))
        for j, f in enumerate(self.filters):
            f.predict(dt)
            y = z - f.H @ f.x
            S = f.H @ f.P @ f.H.T + f.R
            log_likelihood[j] = -0.5 * (y @ np.linalg.solve(S, y)
                                        + np.linalg.slogdet(S)[1])
            f.update(z)

        # 3. HMM update of the mode probabilities (scaled to avoid underflow)
        self.mu = prior * np.exp(log_likelihood - log_likelihood.max())
        self.mu /= self.mu.sum()
        self.x = self.mu @ np.array([f.x for f in self.filters])

    def position(self):
        return self.x[:3].copy()

    def velocity(self):
        return self.x[3:].copy()

    def mode_probabilities(self):
        return dict(zip(MODES, self.mu.tolist()))

    def predict_ahead(self, t):
        return self.x[:3] + self.x[3:] * t
