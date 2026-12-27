"""Hit drama for the viewer: flashes, shake, slow motion, a falling drone."""
import math
import random

from panda3d.core import Point3, TransparencyAttrib

import scene3d

DOWN_TIME = 1.5          # seconds of simulated time the wreck takes
SLOW_TIME = 0.55         # real seconds of slow motion after a hit
SLOW_RATE = 0.3


class Drama:
    def __init__(self, base):
        self.base = base
        self.puffs, self.flashes = [], []
        self.clear()

    def clear(self):
        for node, *_ in self.puffs + self.flashes:
            node.removeNode()
        self.puffs, self.flashes = [], []
        self.fall = None          # [start, velocity, age]
        self.slow = self.shake = self.smoke_due = 0.0

    def flash(self, barrel):
        tip = self.base.render.getRelativePoint(barrel, Point3(0, 33, -2))
        node = scene3d.ball(self.base.loader, self.base.render, (9, 9, 9),
                            tip, (1, .9, .5), glow=True)
        self.flashes.append([node, 0.0])

    def down(self, position, velocity):
        self.fall = [tuple(position), tuple(velocity), 0.0]
        self.slow, self.shake = SLOW_TIME, 1.0

    @property
    def falling(self):
        return self.fall is not None

    def time_rate(self):
        return SLOW_RATE if self.slow > 0 else 1.0

    def update(self, real, simulated, drone):
        """Moves the wreck. Returns True when it has finished falling."""
        self.slow = max(0.0, self.slow - real)
        self.shake = max(0.0, self.shake - real * 2.5)
        for item in self.flashes[:]:
            item[1] += real
            if item[1] > .08:
                item[0].removeNode()
                self.flashes.remove(item)
        for item in self.puffs[:]:
            node, age = item
            item[1] = age + simulated
            node.setScale(4 + 14 * age)
            node.setZ(node.getZ() + 22 * simulated)
            node.setAlphaScale(max(0.0, 1 - age / 1.1))
            if age > 1.1:
                node.removeNode()
                self.puffs.remove(item)
        if self.fall is None:
            return False
        start, velocity, age = self.fall
        age += simulated
        self.fall[2] = age
        x = start[0] + velocity[0] * age * .6
        y = start[1] + velocity[1] * age * .6
        z = max(8.0, start[2] - 110 * age * age)
        drone.setPos(x, y, z)
        drone.setHpr(age * 420, age * 260, math.sin(age * 9) * 50)
        self.smoke_due -= simulated
        if self.smoke_due <= 0 and simulated:
            self.smoke_due = .06
            node = scene3d.ball(
                self.base.loader, self.base.render, (4, 4, 4),
                (x + random.uniform(-5, 5), y, z), (.45, .45, .52), glow=True)
            node.setTransparency(TransparencyAttrib.MAlpha)
            self.puffs.append([node, 0.0])
        if age >= DOWN_TIME:
            self.fall = None
            drone.setHpr(0, 0, 0)
            return True
        return False

    def jolt(self, camera):
        if self.shake:
            size = 7 * self.shake
            camera.setPos(camera, random.uniform(-size, size), 0,
                          random.uniform(-size, size))
