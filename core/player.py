"""The human gunner in "You vs AI"."""
import numpy as np

from core import config as c
from core.duel import closest


class Trigger:
    """A turret policy that never fires by itself; the player pulls it."""

    def reset(self):
        pass

    def step(self, turret, z, noise):
        return False


def aim_along(ray_start, ray_end, turret, drone, velocity):
    """The point under the mouse that the player most plausibly means.

    A mouse gives a line into the screen, not a depth. This picks the depth
    whose bullet passes closest to the drone. The player still has to lead the
    target: left, right, up and down come only from the mouse.
    """
    ray_start, turret = np.asarray(ray_start, float), np.asarray(turret, float)
    way = np.asarray(ray_end, float) - ray_start
    way /= np.linalg.norm(way)
    reach = np.linalg.norm(np.asarray(drone) - ray_start)
    best, best_gap = None, np.inf
    for depth in np.linspace(0.4 * reach, 1.6 * reach, 400):
        point = ray_start + way * depth
        line = point - turret
        length = np.linalg.norm(line)
        if length < 1:
            continue
        bullet = (*turret, *(line / length * c.PROJECTILE_SPEED))
        gap = closest(bullet, drone, velocity, 5.0)
        if gap < best_gap:
            best, best_gap = point, gap
    return best
