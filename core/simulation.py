"""The whole 3D world, with no graphics code."""
import numpy as np

from core import config as c
from core.city import SITE
from core.search import line_of_sight
from core.entities import Drone3D, Radar3D, Turret3D
from core.estimators import (KalmanFilter3D, LeastSquaresEstimator,
                             RawEstimator)
from core.gru import GRUEstimator
from core.imm import IMMEstimator


def default_turrets(noise, site=SITE):
    # one shared position, so only the tracking method differs
    return [Turret3D("Raw radar", site, RawEstimator()),
            Turret3D("Least squares", site, LeastSquaresEstimator(c.LS_WINDOW)),
            Turret3D("Kalman", site, KalmanFilter3D(noise, c.KALMAN_ACCEL)),
            Turret3D("IMM", site, IMMEstimator(noise, **c.IMM_PARAMS)),
            Turret3D("GRU", site, GRUEstimator(noise))]


def segment_hit(a0, a1, b0, b1, radius):
    """Did two points moving in straight lines come within radius this step?"""
    start = a0 - b0
    move = (a1 - b1) - start
    length = move @ move
    s = 0.0 if length == 0 else np.clip(-(start @ move) / length, 0, 1)
    return np.linalg.norm(start + s * move) <= radius


class Simulation:
    def __init__(self, noise=15, seed=1, pattern="straight",
                 speed=c.DRONE_SPEED, auto_reset=True, turrets=None):
        self.drone = Drone3D(pattern, speed)
        self.radar = Radar3D(noise, seed)
        self.turrets = default_turrets(noise) if turrets is None else turrets
        self.auto_reset = auto_reset
        self.buildings = []          # set these to make buildings block shots
        self.readings = []
        self.frames = 0

    def reset_round(self):
        self.drone.reset()
        self.readings = []
        self.frames = 0
        for turret in self.turrets:
            turret.estimator.reset()
            turret.aim_point = None
            if turret.policy is not None:
                turret.policy.reset()

    def update(self, dt=c.DT):
        old_drone = self.drone.position
        self.drone.see([p for t in self.turrets for p in t.projectiles])
        self.drone.update(dt)
        reading = self.radar.measure(self.drone)
        self.readings = (self.readings + [reading])[-30:]
        self.frames += 1
        hit = False
        for turret in self.turrets:
            turret.estimator.step(reading, dt)
            turret.timer -= dt
            if (self.frames >= c.KALMAN_WARMUP_FRAMES
                    and self.drone.position[0] > 0):
                turret.aim_point = turret.lead_point()
                # the policy is asked every frame, so it can watch the target
                approved = (turret.policy is None or turret.policy.step(
                    turret, reading, self.radar.noise))
                if approved and (not self.buildings or line_of_sight(
                        turret.position, turret.aim_point, self.buildings)):
                    turret.fire_at(turret.aim_point)
            for p in turret.projectiles:
                old = p.position
                p.update(dt)
                if segment_hit(old, p.position, old_drone, self.drone.position,
                               c.DRONE_RADIUS + c.PROJECTILE_RADIUS):
                    p.alive = False
                    turret.hits += 1
                    hit = True
            turret.projectiles = [p for p in turret.projectiles if p.alive]
        if self.auto_reset and (hit or self.drone.is_out()):
            self.reset_round()
