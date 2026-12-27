"""Record a flight once, then score any firing policy on it.

Firing does not change the drone or the tracker, so whether a shot taken at a
given frame would hit can be worked out in advance.
"""
from dataclasses import dataclass

import numpy as np

from core import config as c
from core.city import SITE
from core.entities import Turret3D
from core.firing import Observer
from core.gru import GRUEstimator
from core.simulation import Simulation, segment_hit


@dataclass
class Episode:
    rows: np.ndarray      # observation at each frame where firing is possible
    hits: np.ndarray      # would a shot fired at that frame hit?
    frames: np.ndarray    # frame number of each row


class _Recorder:
    def __init__(self):
        self.observer, self.log = Observer(), []

    def reset(self):
        self.observer.reset()

    def step(self, turret, z, noise):
        row = self.observer.observe(turret, z, noise)
        self.log.append((row, turret.aim_point.copy()))
        return False


def cooldown_frames(dt=c.DT):
    """Frames between shots, counted the same way the turret's timer does."""
    timer, frames = c.TURRET_COOLDOWN, 0
    while timer > 0:
        timer -= dt
        frames += 1
    return frames


def would_hit(start, aim, path, frame):
    """Follow one bullet fired at `frame` against the drone's real path.

    path[f] is the drone's position after frame f (path[0] = before the start).
    """
    length = np.linalg.norm(aim - start)
    if length == 0:
        return False
    step = (aim - start) / length * c.PROJECTILE_SPEED * c.DT
    count = len(path) - frame
    if count <= 0:
        return False
    ends = start + step * np.arange(1, count + 1)[:, None]
    limits = np.array([c.SIZE_X, c.SIZE_Y, c.SIZE_Z])
    outside = np.any((ends < 0) | (ends > limits), axis=1)
    if outside.any():
        count = int(outside.argmax()) + 1
    begin = ends[:count] - step
    a = begin - path[frame - 1:frame - 1 + count]
    b = ends[:count] - path[frame:frame + count] - a
    lengths = np.einsum("ij,ij->i", b, b)
    s = np.clip(-np.einsum("ij,ij->i", a, b) / np.maximum(lengths, 1e-12), 0, 1)
    gap = np.linalg.norm(a + s[:, None] * b, axis=1)
    return bool((gap <= c.DRONE_RADIUS + c.PROJECTILE_RADIUS).any())


def record(noise, seed, pattern="straight", drone=None, estimator=None):
    recorder = _Recorder()
    turret = Turret3D("rec", SITE,
                      GRUEstimator(noise) if estimator is None else estimator,
                      recorder)
    sim = Simulation(noise, seed, pattern, auto_reset=False, turrets=[turret])
    if drone is not None:
        sim.drone = drone
    path, frames = [sim.drone.position], []
    while not sim.drone.is_out():
        before = len(recorder.log)
        sim.update()
        path.append(sim.drone.position)
        if len(recorder.log) > before:
            frames.append(sim.frames)
    path = np.array(path)
    return Episode(
        np.array([row for row, _ in recorder.log]),
        np.array([would_hit(turret.position, aim, path, f)
                  for (_, aim), f in zip(recorder.log, frames)]),
        np.array(frames))


def play(episode, policy):
    """(hits, shots) the policy would have scored on this flight."""
    wants = policy.decide(episode.rows)
    cooldown = cooldown_frames()
    ready, hits, shots = 0, 0, 0
    for i in np.flatnonzero(wants):
        if episode.frames[i] >= ready:
            ready = episode.frames[i] + cooldown
            shots += 1
            hits += int(episode.hits[i])
    return hits, shots
