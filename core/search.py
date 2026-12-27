"""BFS, UCS and A* route planning over a grid at low altitude."""
import heapq
import math
from collections import deque

import numpy as np

from core import config as c

CELL = 15.0          # the streets (multiples of 75) lie on this grid
ALTITUDE = 22.0
MARGIN = 10.0
RANGE = 330.0        # turret range
MOVES = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]


def line_of_sight(a, b, buildings, samples=80):
    points = a + np.linspace(0, 1, samples)[:, None] * (b - a)
    x, y, z = points.T
    return not any(np.any((x >= h.x) & (x <= h.x + h.width) & (y >= h.y)
                          & (y <= h.y + h.depth) & (z < h.height))
                   for h in buildings)


def point(node):
    return np.array([node[0] * CELL, node[1] * CELL, ALTITUDE])


class Grid:
    def __init__(self, buildings, turrets=(), danger=4.0):
        self.nx, self.ny = int(c.SIZE_X / CELL), int(c.SIZE_Y / CELL)
        self.blocked = set()
        for i in range(self.nx + 1):
            for j in range(self.ny + 1):
                x, y = i * CELL, j * CELL
                if any(b.height > ALTITUDE - MARGIN
                       and b.x - MARGIN <= x <= b.x + b.width + MARGIN
                       and b.y - MARGIN <= y <= b.y + b.depth + MARGIN
                       for b in buildings):
                    self.blocked.add((i, j))
        # exposure = how many turrets can see and reach each free cell
        self.exposure = {}
        for i in range(self.nx + 1):
            for j in range(self.ny + 1):
                p = point((i, j))
                if (i, j) not in self.blocked:
                    self.exposure[(i, j)] = sum(
                        np.linalg.norm(p - t) <= RANGE
                        and line_of_sight(t, p, buildings) for t in turrets)
        self.danger = danger

    def free(self, node):
        return node in self.exposure

    def neighbours(self, node):
        i, j = node
        for dx, dy in MOVES:
            nxt = (i + dx, j + dy)
            # no cutting across a building corner
            if self.free(nxt) and self.free((i + dx, j)) \
                    and self.free((i, j + dy)):
                yield nxt

    def cost(self, a, b):
        return CELL * math.dist(a, b) * (1 + self.danger * self.exposure[b])


def search(grid, start, goal, method="astar", order=None):
    """Returns (path, cost, nodes expanded). path is None if unreachable."""
    if method not in ("bfs", "ucs", "astar"):
        raise ValueError(method)

    def h(node):   # straight-line distance never overestimates the cost
        return CELL * math.dist(node, goal) if method == "astar" else 0.0

    frontier = deque([start]) if method == "bfs" else [(h(start), start)]
    parent, best, done = {start: None}, {start: 0.0}, set()
    while frontier:
        node = (frontier.popleft() if method == "bfs"
                else heapq.heappop(frontier)[1])
        if node in done:
            continue
        done.add(node)
        if order is not None:
            order.append(node)           # for showing the search spread
        if node == goal:
            path = []
            while node is not None:
                path.append(node)
                node = parent[node]
            path.reverse()
            cost = sum(grid.cost(a, b) for a, b in zip(path, path[1:]))
            return path, cost, len(done)
        for nxt in grid.neighbours(node):
            new = best[node] + grid.cost(node, nxt)
            if method == "bfs":
                if nxt not in parent:
                    parent[nxt], best[nxt] = node, new
                    frontier.append(nxt)
            elif new < best.get(nxt, math.inf):
                parent[nxt], best[nxt] = node, new
                heapq.heappush(frontier, (new + h(nxt), nxt))
    return None, math.inf, len(done)
