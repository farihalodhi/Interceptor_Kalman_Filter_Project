"""Everything that only affects how the world looks."""
import math
import random

from direct.filter.CommonFilters import CommonFilters  # noqa: F401
from panda3d.core import AmbientLight, DirectionalLight, Fog, LineSegs

import cityscape
from core import city, config as c
from theme import CYAN, GOLD, OUTLINE, PURPLE, RED, VISOR, WHITE



def rgb(colour):
    return tuple(v / 255 for v in colour)


def box(loader, parent, size, centre, colour, glow=False):
    node = loader.loadModel("models/box")
    node.reparentTo(parent)
    node.setTextureOff(1)
    node.setScale(*size)
    node.setPos(*(p - s / 2 for p, s in zip(centre, size)))
    node.setColor(*colour, 1)
    if glow:
        node.setLightOff(1)
    return node


def ball(loader, parent, size, centre, colour, glow=False):
    node = loader.loadModel("models/misc/sphere")
    node.reparentTo(parent)
    node.setTextureOff(1)
    node.setScale(*size)
    node.setPos(*centre)
    node.setColor(*colour, 1)
    if glow:
        node.setLightOff(1)
    return node


def polyline(parent, points, colour, thickness=2):
    lines = LineSegs()
    lines.setThickness(thickness)
    lines.setColor(*colour, 1)
    lines.moveTo(*points[0])
    for p in points[1:]:
        lines.drawTo(*p)
    node = parent.attachNewNode(lines.create())
    node.setLightOff(1)
    return node


def build_world(base):
    """Returns the (arena, outer) tower groups so a mode can hide or flatten
    them."""
    base.setBackgroundColor(*cityscape.ZENITH, 1)
    world = base.render.attachNewNode("world")
    cityscape.sky(world)
    cityscape.horizon(world)
    cityscape.ground(world)
    for radius in (150, 300, 450):          # radar rings round the turrets
        polyline(world, [(city.SITE[0] + radius * math.cos(a / 30 * math.pi),
                          city.SITE[1] + radius * math.sin(a / 30 * math.pi), 1)
                         for a in range(61)], (.20, .55, .80))
    towers = cityscape.buildings(world)

    ambient = AmbientLight("ambient")
    ambient.setColor((.5, .52, .66, 1))
    base.render.setLight(base.render.attachNewNode(ambient))
    moon = DirectionalLight("moon")
    moon.setColor((.75, .78, .9, 1))
    node = base.render.attachNewNode(moon)
    node.setHpr(30, -50, 0)
    base.render.setLight(node)

    fog = Fog("haze")
    fog.setColor(.10, .065, .20)
    fog.setExpDensity(.00018)
    base.render.setFog(fog)
    return towers


def set_glow(base, filters, on):
    """Bloom. Some graphics drivers cannot run it, so it starts switched off."""
    if on:
        filters.setBloom(blend=(.3, .4, .3, 0), mintrigger=.5, intensity=1.2,
                         size="medium")
    else:
        filters.delBloom()


def make_drone(base):
    """The 2D game's quadcopter: red body, pale visor, spinning rotors."""
    root = base.render.attachNewNode("drone")
    root.setScale(1.5)
    loader = base.loader
    ball(loader, root, (14, 10, 8), (0, 0, 0), rgb(RED))
    ball(loader, root, (6, 7, 4.5), (9, 0, 2), rgb(VISOR), glow=True)
    ball(loader, root, (1.8, 1.8, 1.8), (-9, 0, 7), rgb(GOLD), glow=True)
    rotors = []
    for sx in (-1, 1):
        box(loader, root, (3, 18, 2), (sx * 8, 0, -8), rgb(OUTLINE))
        for sy in (-1, 1):
            box(loader, root, (12, 3, 2), (sx * 10, sy * 10, 1),
                (.6, .62, .72))
            hub = root.attachNewNode("rotor")
            hub.setPos(sx * 16, sy * 15, 5)
            box(loader, hub, (20, 2.5, 1), (0, 0, 0), (.85, .88, 1), glow=True)
            rotors.append(hub)
    return root, rotors


def make_turret_base(base, position):
    """A chunky platform with a glowing rim, shared by the turrets."""
    loader = base.loader
    root = base.render.attachNewNode("turret-base")
    root.setPos(*position)
    box(loader, root, (70, 70, 4), (0, 0, 2), rgb(PURPLE), glow=True)
    box(loader, root, (62, 62, 10), (0, 0, 7), (.14, .15, .30))
    return root


def make_turret(base, colour):
    """Dome, visor and barrel. lookAt() aims the +y axis."""
    pivot = base.render.attachNewNode("turret")
    ball(base.loader, pivot, (10, 10, 10), (0, 0, 0), rgb(colour))
    ball(base.loader, pivot, (5.5, 4, 3.5), (0, 8, 3), rgb(VISOR), glow=True)
    box(base.loader, pivot, (4.5, 24, 4.5), (0, 19, -2), rgb(colour),
        glow=True)
    ball(base.loader, pivot, (3.5, 3.5, 3.5), (0, 31, -2), rgb(WHITE),
         glow=True)
    return pivot


def make_bullet(base, colour):
    node = ball(base.loader, base.render, (c.PROJECTILE_RADIUS + 1,) * 3,
                (0, 0, 0), rgb(colour), glow=True)
    return node


def make_dot(base):
    return ball(base.loader, base.render, (2.2,) * 3, (0, 0, 0),
                rgb(CYAN), glow=True)


def make_defences(base, placement, mast):
    """Turret masts and the radar at the sites the CSP chose."""
    root = base.render.attachNewNode("defences")
    for name, (x, y) in placement.items():
        colour = rgb(CYAN) if name == "Radar" else rgb(GOLD)
        box(base.loader, root, (6, 6, mast), (x, y, mast / 2), (.4, .45, .6))
        size = (34, 34, 4) if name == "Radar" else (16, 16, 12)
        box(base.loader, root, size, (x, y, mast), colour, glow=True)
    return root


def make_flag(base, parent, position, colour):
    """A pole with a banner, marking the start or the goal."""
    x, y = position[0], position[1]
    box(base.loader, parent, (4, 4, 70), (x, y, 35), (.85, .88, 1), glow=True)
    box(base.loader, parent, (30, 3, 20), (x + 16, y, 60), colour, glow=True)


def route_line(base, points, exposed, width=7):
    """The route as bars: red where a gun can reach it, green where not."""
    root = base.render.attachNewNode("route")
    for a, b, seen in zip(points, points[1:], exposed):
        bar = base.loader.loadModel("models/box")
        bar.reparentTo(root)
        bar.setTextureOff(1)
        bar.setScale(width, math.dist(a, b), 2)
        bar.setPos(*a)
        bar.lookAt(*b)
        bar.setColor(*((1, .25, .28) if seen else (.3, 1, .5)), 1)
    root.setLightOff(1)
    root.setDepthTest(False)          # never hidden behind a block
    root.setBin("fixed", 1)
    return root


def range_ring(parent, centre, radius):
    """How far one gun site reaches."""
    ring = polyline(parent, [(centre[0] + radius * math.cos(a / 30 * math.pi),
                              centre[1] + radius * math.sin(a / 30 * math.pi),
                              4) for a in range(61)], (.85, .2, .3), 3)
    ring.setDepthTest(False)
    ring.setBin("fixed", 0)
    return ring
