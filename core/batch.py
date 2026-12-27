"""Score many flights against the always-firing GRU turret in one go.

Same numbers as running Simulation once per flight, but the Kalman filter and
the GRU work on all flights together, which makes evolution practical.
"""
import numpy as np
import torch

from core import config as c
from core.city import SITE
from core.entities import Radar3D
from core.episodes import cooldown_frames, would_hit
from core.estimators import KalmanFilter3D
from core.gru import load_model


def radar_noise(noise, seed, frames):
    """The errors Radar3D(noise, seed) would add, frame by frame."""
    rng = Radar3D(noise, seed).rng
    return np.array([[rng.gauss(0, noise) for _ in range(3)]
                     for _ in range(frames)])


def track(readings, noise):
    """Kalman + GRU on (n, frames, 3) readings that share one noise level.

    Returns position, velocity (both including the GRU's correction).
    """
    n, frames, _ = readings.shape
    kalman = KalmanFilter3D(noise, c.KALMAN_ACCEL)
    state = np.zeros((n, 6))
    rows = np.zeros((n, frames, 11), np.float32)
    states = np.zeros((n, frames, 6))
    F = np.eye(6)
    F[:3, 3:] = np.eye(3) * c.DT
    for i in range(frames):
        z = readings[:, i]
        if i == 0:
            kalman.update(z[0])          # sets the starting covariance
            state[:, :3] = z
            innovation = np.zeros((n, 3))
        else:
            # the covariance, and so the gain, is the same for every flight
            kalman.predict(c.DT)
            state = state @ F.T
            innovation = z - state[:, :3]
            S = kalman.H @ kalman.P @ kalman.H.T + kalman.R
            gain = kalman.P @ kalman.H.T @ np.linalg.inv(S)
            state = state + innovation @ gain.T
            kalman.P = (np.eye(6) - gain @ kalman.H) @ kalman.P
        states[:, i] = state
        rows[:, i, :3] = innovation / 100
        rows[:, i, 3:6] = (z - state[:, :3]) / 100
        rows[:, i, 6:9] = state[:, 3:] / 200
        rows[:, i, 9] = noise / 100
        rows[:, i, 10] = min((i + 1) * c.DT, 5.0) / 5
    with torch.no_grad():
        out, _ = load_model()(torch.from_numpy(rows))
    states += out.numpy()
    return states[:, :, :3], states[:, :, 3:]


def hits_and_shots(path, length, noise, errors, delays):
    """Hits and shots per flight for flights sharing one noise level.

    path: (n, frames + 1, 3) from evasion.paths. errors: (n, frames, 3) radar
    errors. delays: extra frames each turret waits before its first shot.
    """
    frames = int(length.max())
    position, velocity = track(path[:, 1:frames + 1] + errors[:, :frames],
                               noise)
    turret = np.array(SITE)
    cooldown = cooldown_frames()
    hits, shots = np.zeros(len(path), int), np.zeros(len(path), int)
    for k in range(len(path)):
        flown = path[k, :length[k] + 1]
        ready = c.KALMAN_WARMUP_FRAMES + delays[k]
        for frame in range(c.KALMAN_WARMUP_FRAMES, length[k] + 1):
            if frame < ready or flown[frame, 0] <= 0:
                continue
            p, v = position[k, frame - 1], velocity[k, frame - 1]
            t = 0.0
            for _ in range(5):
                t = np.linalg.norm(p + v * t - turret) / c.PROJECTILE_SPEED
            shots[k] += 1
            hits[k] += would_hit(turret, p + v * t, flown, frame)
            ready = frame + cooldown
    return hits, shots
