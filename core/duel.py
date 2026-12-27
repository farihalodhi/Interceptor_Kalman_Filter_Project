"""Adversarial search: the dodge duel between a turret and an ace drone.

The two take turns. The drone (MIN) flies one manoeuvre, then the turret (MAX)
fires a bullet at one of the places the drone could be heading, then the drone
moves again. Minimax with alpha-beta pruning picks the drone's next manoeuvre.

The drone knows the bullets already in the air. It does not know where the real
turret will aim next, so it assumes the worst choice for itself.
"""
import math

import numpy as np

from core import config as c
from core.entities import Drone3D
from core.evasion import FLOOR, START

# (heading in degrees, climb as a fraction of speed); same limits as evasion
MANOEUVRES = ((0, 0.0), (60, 0.0), (-60, 0.0), (0, 0.4), (0, -0.4))
HIT_COST = 100.0
NEAR = 80.0                  # misses closer than this still cost a little
PLY = 31                     # frames per turn: one turret cooldown
REPLAN = 15                  # frames between searches
RADIUS = c.DRONE_RADIUS + c.PROJECTILE_RADIUS
LIMITS = ((None, None), (c.DRONE_RADIUS, c.SIZE_Y - c.DRONE_RADIUS),
          (FLOOR, c.SIZE_Z - c.DRONE_RADIUS))


def velocity_of(move, flip, speed):
    heading, climb = MANOEUVRES[move]
    angle = math.radians(heading)
    return (speed * math.cos(angle), speed * math.sin(angle) * flip[0],
            speed * climb * flip[1])


def closest(bullet, drone, velocity, duration):
    """Smallest gap between a bullet and the drone during `duration` seconds."""
    px, py, pz = (bullet[i] - drone[i] for i in range(3))
    vx, vy, vz = (bullet[3 + i] - velocity[i] for i in range(3))
    size = vx * vx + vy * vy + vz * vz
    t = 0.0 if size == 0 else -(px * vx + py * vy + pz * vz) / size
    t = min(max(t, 0.0), duration)
    return math.sqrt((px + vx * t) ** 2 + (py + vy * t) ** 2
                     + (pz + vz * t) ** 2)


def cost(miss):
    return HIT_COST if miss <= RADIUS else max(0.0, 1 - miss / NEAR)


class Search:
    """Depth = how many drone moves to look ahead (1 = only dodge)."""

    def __init__(self, turret, depth, prune=True, speed=c.DRONE_SPEED):
        self.turret = tuple(float(v) for v in turret)
        self.depth, self.prune, self.speed = depth, prune, speed
        self.nodes = 0

    def best_move(self, position, flip, bullets):
        """bullets: tuples (x, y, z, vx, vy, vz). Returns (move, value)."""
        state = tuple((b, math.inf) for b in bullets)
        best, value = 0, math.inf
        self.root = []               # per move; above the best = lower bound
        for move in range(len(MANOEUVRES)):
            score = self.after_move(position, flip, state, move, 1,
                                    -math.inf, value)
            self.root.append(score)
            if score < value:
                best, value = move, score
        return best, value

    def advance(self, position, flip, move):
        """Where one manoeuvre ends, with its velocity and wall bounces."""
        duration = PLY * c.DT
        velocity = list(velocity_of(move, flip, self.speed))
        flip = list(flip)
        for axis in (1, 2):                      # bounce off the walls
            low, high = LIMITS[axis]
            if not low <= position[axis] + velocity[axis] * duration <= high:
                velocity[axis] *= -1
                flip[axis - 1] *= -1
        moved = tuple(position[i] + velocity[i] * duration for i in range(3))
        return moved, velocity, flip

    def after_move(self, position, flip, bullets, move, depth, alpha, beta):
        """The drone flies `move`; returns the value of what follows."""
        self.nodes += 1
        duration = PLY * c.DT
        moved, velocity, flip = self.advance(position, flip, move)
        flown = []
        for bullet, miss in bullets:
            miss = min(miss, closest(bullet, position, velocity, duration))
            later = tuple(bullet[i] + bullet[3 + i] * duration
                          for i in range(3)) + bullet[3:]
            flown.append((later, miss))
        if depth == self.depth:                  # leaf: follow bullets to end
            return sum(cost(min(miss, closest(b, moved, velocity, math.inf)))
                       for b, miss in flown)
        return self.turret_turn(moved, flip, tuple(flown), depth, alpha, beta)

    def turret_turn(self, position, flip, bullets, depth, alpha, beta):
        """MAX: choose which predicted manoeuvre to shoot at."""
        value = -math.inf
        for guess in range(len(MANOEUVRES)):
            shot = self.shot(position, velocity_of(guess, flip, self.speed))
            value = max(value, self.drone_turn(
                position, flip, bullets + ((shot, math.inf),), depth,
                alpha, beta))
            alpha = max(alpha, value)
            if self.prune and alpha >= beta:
                break
        return value

    def drone_turn(self, position, flip, bullets, depth, alpha, beta):
        """MIN: the drone sees the new bullet and answers it."""
        value = math.inf
        for move in range(len(MANOEUVRES)):
            value = min(value, self.after_move(position, flip, bullets, move,
                                               depth + 1, alpha, beta))
            beta = min(beta, value)
            if self.prune and alpha >= beta:
                break
        return value

    def shot(self, position, velocity):
        """A bullet aimed to meet a drone that keeps this velocity."""
        t = 0.0
        for _ in range(5):
            aim = [position[i] + velocity[i] * t - self.turret[i]
                   for i in range(3)]
            length = math.sqrt(sum(v * v for v in aim))
            t = length / c.PROJECTILE_SPEED
        return self.turret + tuple(c.PROJECTILE_SPEED * v / length
                                   for v in aim)


class AceDrone(Drone3D):
    """A drone that sees the bullets and searches for its next manoeuvre."""

    def __init__(self, turret, depth=2, reaction=0.0, start=START,
                 speed=c.DRONE_SPEED):
        self.search = Search(turret, depth, speed=speed)
        self.delay = round(reaction / c.DT)     # frames before a shot is seen
        self.start, self.speed = start, speed
        self.pattern = "ace"
        self.reset()

    def reset(self):
        self.time, self.frame, self.move = 0.0, 0, 0
        self.position = np.array([-c.DRONE_RADIUS, *self.start], float)
        self.velocity = np.array([self.speed, 0.0, 0.0])
        self.flip = [1, 1]
        self.seen, self.visible, self.known = {}, [], set()
        self.search.nodes, self.decisions = 0, 0

    def see(self, bullets):
        self.seen = {b: self.seen.get(b, self.frame) for b in bullets}
        self.visible = [b for b, first in self.seen.items()
                        if self.frame - first >= self.delay]

    def update(self, dt):
        fresh = any(b not in self.known for b in self.visible)
        if fresh or self.frame % REPLAN == 0:
            bullets = [(*map(float, b.position), *map(float, b.velocity))
                       for b in self.visible]
            self.move, _ = self.search.best_move(
                tuple(map(float, self.position)), self.flip, bullets)
            self.known = set(self.visible)
            self.decisions += 1
        velocity = np.array(velocity_of(self.move, self.flip, self.speed))
        for axis in (1, 2):
            low, high = LIMITS[axis]
            if not low <= self.position[axis] + velocity[axis] * dt <= high:
                velocity[axis] *= -1
                self.flip[axis - 1] *= -1
        self.velocity = velocity
        self.position = self.position + velocity * dt
        self.time += dt
        self.frame += 1

    def is_out(self):
        return self.position[0] > c.SIZE_X + c.DRONE_RADIUS
