"""Everything that only affects how the world looks."""
import random

from direct.filter.CommonFilters import CommonFilters
from panda3d.core import (AmbientLight, DirectionalLight, Fog, LineSegs,
                          PNMImage, SamplerState, Texture, TextureStage)

from core import city, config as c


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


def window_texture(seed):
    rng = random.Random(seed)
    image = PNMImage(64, 64)
    image.fill(.10, .14, .26)
    for wx in range(4, 60, 10):
        for wy in range(4, 60, 10):
            lit = rng.random()
            colour = ((1, .78, .35) if lit < .28 else
                      (.25, .8, 1) if lit < .42 else (.16, .22, .38))
            for x in range(wx, wx + 5):
                for y in range(wy, wy + 6):
                    image.setXel(x, y, *colour)
    texture = Texture()
    texture.load(image)
    texture.setMagfilter(SamplerState.FT_nearest)
    texture.setMinfilter(SamplerState.FT_linear_mipmap_linear)
    return texture


def build_world(base):
    base.setBackgroundColor(.04, .06, .16, 1)
    world = base.render.attachNewNode("world")
    box(base.loader, world, (3000, 2400, 2), (450, 700, -2), (.05, .06, .12))

    lines = LineSegs()
    lines.setColor(.1, .7, .95, 1)
    for x in range(-300, 1201, int(city.BLOCK)):
        lines.moveTo(x, 0, 0)
        lines.drawTo(x, 975, 0)
    for y in range(0, 976, int(city.BLOCK)):
        lines.moveTo(-300, y, 0)
        lines.drawTo(1200, y, 0)
    world.attachNewNode(lines.create()).setLightOff(1)

    textures = [window_texture(i) for i in range(5)]
    for i, b in enumerate(city.generate()):
        centre = (b.x + b.width / 2, b.y + b.depth / 2, b.height / 2)
        node = box(base.loader, world, (b.width, b.depth, b.height), centre,
                   (1, 1, 1), glow=True)
        node.setTexture(textures[i % 5], 2)
        node.setTexScale(TextureStage.getDefault(), b.width / 45,
                         max(b.height / 45, .4))
        box(base.loader, world, (b.width, b.depth, 1.5),
            (centre[0], centre[1], b.height), (.14, .36, .55), glow=True)

    ambient = AmbientLight("ambient")
    ambient.setColor((.45, .48, .62, 1))
    base.render.setLight(base.render.attachNewNode(ambient))
    moon = DirectionalLight("moon")
    moon.setColor((.7, .75, .9, 1))
    node = base.render.attachNewNode(moon)
    node.setHpr(30, -50, 0)
    base.render.setLight(node)

    fog = Fog("haze")
    fog.setColor(.04, .06, .16)
    fog.setExpDensity(.00022)
    base.render.setFog(fog)



def set_glow(base, filters, on):
    """Bloom. Some graphics drivers cannot run it, so it starts switched off."""
    if on:
        filters.setBloom(blend=(.3, .4, .3, 0), mintrigger=.5, intensity=1.2,
                         size="medium")
    else:
        filters.delBloom()


def make_drone(base):
    root = base.render.attachNewNode("drone")
    root.setScale(1.4)
    loader = base.loader
    box(loader, root, (22, 11, 7), (0, 0, 0), (.9, .12, .12))
    box(loader, root, (4, 4, 4), (13, 0, 0), (1, .9, .3), glow=True)
    rotors = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(loader, root, (14, 3, 2), (sx * 9, sy * 9, 1), (.5, .5, .55))
            hub = root.attachNewNode("rotor")
            hub.setPos(sx * 15, sy * 14, 5)
            box(loader, hub, (18, 2, 1), (0, 0, 0), (.3, .9, 1), glow=True)
            rotors.append(hub)
    return root, rotors


def make_turret(base):
    loader = base.loader
    root = base.render.attachNewNode("turret")
    root.setPos(*city.SITE)
    box(loader, root, (44, 44, 8), (0, 0, 4), (.3, .35, .45))
    box(loader, root, (24, 24, 12), (0, 0, 14), (.55, .6, .7))
    return root


def make_barrel(base, offset, colour):
    """A barrel that pivots at its near end; lookAt() aims its +y axis."""
    pivot = base.render.attachNewNode("barrel")
    pivot.setPos(city.SITE[0] + offset, city.SITE[1], 24)
    box(base.loader, pivot, (5, 34, 5), (0, 17, 0), colour, glow=True)
    return pivot


def polyline(parent, points, colour):
    lines = LineSegs()
    lines.setThickness(2)
    lines.setColor(*colour, 1)
    lines.moveTo(*points[0])
    for p in points[1:]:
        lines.drawTo(*p)
    node = parent.attachNewNode(lines.create())
    node.setLightOff(1)
    return node


def make_defences(base, placement, mast):
    """Turret masts and the radar at the sites the CSP chose."""
    root = base.render.attachNewNode("defences")
    for name, (x, y) in placement.items():
        colour = (.2, 1, .6) if name == "Radar" else (1, .75, .2)
        box(base.loader, root, (6, 6, mast), (x, y, mast / 2), (.4, .45, .6))
        size = (34, 34, 4) if name == "Radar" else (16, 16, 12)
        box(base.loader, root, size, (x, y, mast), colour, glow=True)
    return root
