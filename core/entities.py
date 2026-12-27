import math

import numpy as np

from radar_sensor import RadarSensor
from core import config as c

PATTERNS = ("straight", "diagonal", "turning")
# pattern: (start y, start z, heading in degrees, climb speed as a fraction)
_STARTS = {"straight": (300, 150, 0, 0.0),
           "diagonal": (180, 80, 18, 0.15),
           "turning": (250, 150, 0, 0.0)}


class Drone3D:
    def __init__(self, pattern="straight", speed=c.DRONE_SPEED):
        if pattern not in PATTERNS:
            raise ValueError("pattern must be one of " + str(PATTERNS))
        self.pattern = pattern
        self.speed = speed
        self.reset()

    def reset(self):
        y, z, heading, climb = _STARTS[self.pattern]
        self.time = 0.0
        self.turned = False
        self.position = np.array([-c.DRONE_RADIUS, y, z], dtype=float)
        self.set_velocity(heading, climb * self.speed)

    def set_velocity(self, heading, vz):
        a = math.radians(heading)
        self.velocity = np.array([self.speed * math.cos(a),
                                  self.speed * math.sin(a), vz])

    def update(self, dt):
        self.time += dt
        if (self.pattern == "turning" and not self.turned
                and self.time >= c.TURN_TIME):
            self.set_velocity(c.TURN_ANGLE, 0.2 * self.speed)
            self.turned = True
        self.position = self.position + self.velocity * dt

    def see(self, bullets):
        """Bullets in the air. Only drones that dodge look at them."""

    def is_out(self):
        x, y, z = self.position
        return (x > c.SIZE_X + c.DRONE_RADIUS or not 0 <= y <= c.SIZE_Y
                or not 0 <= z <= c.SIZE_Z)


class Radar3D(RadarSensor):
    """Same noise setting and seeded generator as the 2D radar."""

    def measure(self, drone):
        return np.array([p + self.rng.gauss(0, self.noise)
                         for p in drone.position])


class Projectile3D:
    def __init__(self, start, direction):
        self.position = np.array(start, dtype=float)
        self.velocity = direction * c.PROJECTILE_SPEED
        self.alive = True

    def update(self, dt):
        self.position = self.position + self.velocity * dt
        limits = (c.SIZE_X, c.SIZE_Y, c.SIZE_Z)
        if any(p < 0 or p > m for p, m in zip(self.position, limits)):
            self.alive = False


class Turret3D:
    def __init__(self, name, position, estimator, policy=None):
        self.name = name
        self.policy = policy          # None = fire whenever reloaded
        self.position = np.array(position, dtype=float)
        self.estimator = estimator
        self.timer = 0.0
        self.projectiles = []
        self.shots = self.hits = 0
        self.aim_point = None

    def lead_point(self):
        """Point where a bullet fired now should meet the target."""
        t = 0.0
        for _ in range(5):
            aim = self.estimator.predict_ahead(t)
            t = np.linalg.norm(aim - self.position) / c.PROJECTILE_SPEED
        return self.estimator.predict_ahead(t)

    def fire_at(self, point):
        direction = point - self.position
        length = np.linalg.norm(direction)
        if self.timer > 0 or length == 0:
            return False
        self.timer = c.TURRET_COOLDOWN
        self.projectiles.append(Projectile3D(self.position, direction / length))
        self.shots += 1
        return True

    def hit_rate(self):
        return 100 * self.hits / self.shots if self.shots else 0.0
