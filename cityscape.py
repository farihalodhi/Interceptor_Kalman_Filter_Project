"""The night city behind every mode: looks only, no effect on the simulation.

The sky follows the 2D game: navy fading to purple, with stars. Buildings keep
the footprint and height that route planning uses (core/city.py).
"""
import math
import random

from panda3d.core import (Geom, GeomNode, GeomPoints, GeomTriangles,
                          GeomVertexData, GeomVertexFormat, GeomVertexWriter,
                          PNMImage, SamplerState, Texture)

from core import city, config as c

ZENITH = (.030, .036, .098)
HORIZON = (.180, .095, .300)
NEON = ((.31, .86, 1.0), (.74, .47, 1.0), (1.0, .38, .66))
ROOF = (.105, .100, .215)
CENTRE = (c.SIZE_X / 2, 300.0)


class Mesh:
    """Collects many coloured quads into one piece of geometry."""

    def __init__(self):
        self.data = GeomVertexData("mesh", GeomVertexFormat.getV3c4t2(),
                                   Geom.UHStatic)
        self.vertex = GeomVertexWriter(self.data, "vertex")
        self.colour = GeomVertexWriter(self.data, "color")
        self.uv = GeomVertexWriter(self.data, "texcoord")
        self.triangles = GeomTriangles(Geom.UHStatic)
        self.count = 0

    def quad(self, corners, colours, uvs=((0, 0),) * 4):
        for corner, colour, uv in zip(corners, colours, uvs):
            self.vertex.addData3(*corner)
            self.colour.addData4(*colour, 1)
            self.uv.addData2(*uv)
        n = self.count
        self.triangles.addVertices(n, n + 1, n + 2)
        self.triangles.addVertices(n, n + 2, n + 3)
        self.count += 4

    def flat(self, x0, y0, x1, y1, z, colour):
        self.quad([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)],
                  [colour] * 4)

    def walls(self, x0, y0, x1, y1, z0, z1, base=.45, top=1.0, textured=True):
        """Four sides, darker at street level; each side its own shade."""
        sides = (((x0, y0), (x1, y0), 1.0), ((x1, y0), (x1, y1), .72),
                 ((x1, y1), (x0, y1), .60), ((x0, y1), (x0, y0), .84))
        for (ax, ay), (bx, by), shade in sides:
            u = math.dist((ax, ay), (bx, by)) / 48 if textured else 0
            low, high = base * shade, top * shade
            self.quad([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)],
                      [(low,) * 3] * 2 + [(high,) * 3] * 2,
                      ((0, z0 / 48), (u, z0 / 48), (u, z1 / 48), (0, z1 / 48)))

    def solid(self, x0, y0, x1, y1, z0, z1, colour):
        """A plain box in one colour."""
        for (ax, ay), (bx, by) in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
                                   ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            self.quad([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)],
                      [colour] * 4)
        self.flat(x0, y0, x1, y1, z1, colour)

    def attach(self, parent, name, texture=None):
        geom = Geom(self.data)
        geom.addPrimitive(self.triangles)
        node = GeomNode(name)
        node.addGeom(geom)
        path = parent.attachNewNode(node)
        path.setLightOff(1)
        path.setTwoSided(True)
        if texture:
            path.setTexture(texture, 1)
        return path


def window_texture(seed, lit_colour):
    """A dark facade with floor lines and a scattering of lit windows."""
    rng = random.Random(seed)
    image = PNMImage(64, 64)
    image.fill(.165, .160, .330)
    for wy in range(3, 64, 10):
        busy = rng.random() < .3                 # a floor working late
        for wx in range(3, 64, 10):
            lit = rng.random() < (.55 if busy else .07)
            glow = rng.uniform(.7, 1.0)
            colour = (tuple(v * glow for v in lit_colour) if lit
                      else (.085, .085, .185))
            for x in range(wx, min(wx + 6, 64)):
                for y in range(wy, min(wy + 5, 64)):
                    image.setXel(x, y, *colour)
    texture = Texture()
    texture.load(image)
    texture.setMagfilter(SamplerState.FT_nearest)
    texture.setMinfilter(SamplerState.FT_linear_mipmap_linear)
    return texture


def sky(parent, segments=48):
    """A gradient dome, a moon and stars. Fog does not touch them."""
    root = parent.attachNewNode("sky")
    dome = Mesh()
    bands = ((-600, ZENITH), (0, HORIZON), (260, (.115, .070, .230)),
             (900, (.050, .048, .135)), (2900, ZENITH))
    for (z0, low), (z1, high) in zip(bands, bands[1:]):
        for i in range(segments):
            a, b = (2 * math.pi * k / segments for k in (i, i + 1))
            p, q = ((CENTRE[0] + 3600 * math.cos(t),
                     CENTRE[1] + 3600 * math.sin(t)) for t in (a, b))
            dome.quad([(*p, z0), (*q, z0), (*q, z1), (*p, z1)],
                      [low, low, high, high])
    dome.attach(root, "dome")

    moon = Mesh()
    for radius, colour in ((150, (.20, .16, .38)), (110, (.93, .93, 1.0))):
        x, y, z = -900.0, 3250.0 + radius * .1, 760.0
        for i in range(32):
            a, b = (2 * math.pi * k / 32 for k in (i, i + 1))
            moon.quad([(x, y, z), (x + radius * math.cos(a), y,
                                   z + radius * math.sin(a)),
                       (x + radius * math.cos(b), y, z + radius * math.sin(b)),
                       (x, y, z)], [colour] * 4)
    moon.attach(root, "moon")

    rng = random.Random(3)
    data = GeomVertexData("stars", GeomVertexFormat.getV3c4(), Geom.UHStatic)
    vertex = GeomVertexWriter(data, "vertex")
    colour = GeomVertexWriter(data, "color")
    points = GeomPoints(Geom.UHStatic)
    for i in range(500):
        angle, lift = rng.uniform(0, 2 * math.pi), rng.uniform(.08, .9)
        flat = math.cos(lift) * 3400
        vertex.addData3(CENTRE[0] + flat * math.cos(angle),
                        CENTRE[1] + flat * math.sin(angle),
                        math.sin(lift) * 2600)
        level = rng.uniform(.35, 1)
        colour.addData4(level * .85, level * .9, level, 1)
        points.addVertex(i)
    geom = Geom(data)
    geom.addPrimitive(points)
    node = GeomNode("stars")
    node.addGeom(geom)
    stars = root.attachNewNode(node)
    stars.setRenderModeThickness(2)
    stars.setLightOff(1)
    root.setFogOff(1)
    return root


def horizon(parent):
    """Far-off silhouettes, so the city does not stop at an edge."""
    rng = random.Random(11)
    far = Mesh()
    for ring, shade in ((2500, (.105, .065, .215)), (1900, (.075, .055, .170))):
        angle = 0.0
        while angle < 2 * math.pi:
            x = CENTRE[0] + ring * math.cos(angle)
            y = CENTRE[1] + ring * math.sin(angle)
            half = rng.uniform(35, 80)
            top = rng.uniform(40, 190 if ring > 2000 else 120)
            far.solid(x - half, y - half, x + half, y + half, -5, top, shade)
            if rng.random() < .25:
                far.solid(x - 3, y - half - 3, x + 3, y - half, top - 25,
                          top - 19, rng.choice(NEON))
            angle += (half * 2 + rng.uniform(5, 60)) / ring
    far.attach(parent, "horizon").setFogOff(1)


def ground(parent):
    """Asphalt, raised city blocks and street markings."""
    road, lots, paint = Mesh(), Mesh(), Mesh()
    road.flat(-1700, -1300, 2600, 2400, -1.5, (.028, .032, .075))
    size = city.BLOCK
    for i in range(-6, 18):
        for j in range(-3, 16):
            x, y = i * size, j * size
            inside = 0 <= x < c.SIZE_X and 0 <= y < c.SIZE_Y
            colour = (.052, .060, .132) if inside else (.070, .066, .150)
            lots.flat(x + 9, y + 9, x + size - 9, y + size - 9, -.6, colour)
    for i in range(-6, 19):                      # dashed lane lines
        x = i * size
        for k in range(-225, 1200, 30):
            paint.flat(x - .7, k, x + .7, k + 13, -.3, (.15, .21, .44))
    for j in range(-3, 17):
        y = j * size
        for k in range(-450, 1350, 30):
            paint.flat(k, y - .7, k + 13, y + .7, -.3, (.15, .21, .44))
    rng = random.Random(4)
    for _ in range(170):                         # street lamps
        x = rng.randrange(-4, 16) * size + 7
        y = rng.uniform(-150, 1000)
        paint.flat(x - 1.6, y - 1.6, x + 1.6, y + 1.6, .2, (.95, .74, .38))
    for name, mesh in (("road", road), ("lots", lots), ("paint", paint)):
        mesh.attach(parent, name)


def tower(walls, roofs, trim, b, rng):
    """One building: setbacks on tall ones, roof clutter and some neon."""
    x0, y0, x1, y1 = b.x, b.y, b.x + b.width, b.y + b.depth
    steps = 3 if b.height > 165 else 2 if b.height > 105 else 1
    z = 0.0
    for step, share in enumerate({1: (1,), 2: (.68, .32),
                                  3: (.55, .28, .17)}[steps]):
        inset = step * min(b.width, b.depth) * .13
        box = (x0 + inset, y0 + inset, x1 - inset, y1 - inset)
        top = z + b.height * share
        walls.walls(*box, z, top, base=.55 if step == 0 else .85)
        roofs.flat(*box, top, ROOF)
        z = top
    neon = rng.choice(NEON)
    if b.height > 45 and rng.random() < .42:     # glowing roof edge
        a, bb, d, e = box
        for edge in ((a, bb, d, bb + 1.6), (a, e - 1.6, d, e),
                     (a, bb, a + 1.6, e), (d - 1.6, bb, d, e)):
            trim.flat(*edge, z + .4, neon)
    if b.height > 120 and rng.random() < .25:    # a neon strip up one corner
        trim.solid(x0 - .8, y0 - .8, x0 + 1, y0 + 1, 8, b.height * .5, neon)
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    if b.height > 170:                           # mast with a red beacon
        roofs.solid(mx - .9, my - .9, mx + .9, my + .9, z, z + 34,
                    (.35, .37, .5))
        trim.solid(mx - 2.6, my - 2.6, mx + 2.6, my + 2.6, z + 34, z + 39,
                   (1.0, .3, .35))
    elif b.height > 14 and rng.random() < .55:   # plant room on the roof
        roofs.solid(mx - 9, my - 4, mx + 3, my + 8, z, z + 6,
                    (.17, .16, .31))


def buildings(parent):
    """Returns (towers inside the arena, towers around it)."""
    textures = [window_texture(1, (1.0, .80, .42)),
                window_texture(2, (.45, .85, 1.0)),
                window_texture(3, (.85, .60, 1.0))]
    groups = [parent.attachNewNode("arena-towers"),
              parent.attachNewNode("outer-towers")]
    meshes = [([Mesh() for _ in textures], Mesh(), Mesh()) for _ in groups]
    rng = random.Random(9)
    for b in city.generate():
        inside = b.y < c.SIZE_Y and b.x + b.width > 0 and b.x < c.SIZE_X
        walls, roofs, trim = meshes[0 if inside else 1]
        style = rng.choices((0, 1, 2), (.55, .25, .2))[0]
        tower(walls[style], roofs, trim, b, rng)
    for group, (walls, roofs, trim) in zip(groups, meshes):
        for i, mesh in enumerate(walls):
            mesh.attach(group, "walls", textures[i])
        roofs.attach(group, "roofs")
        trim.attach(group, "trim")
    return tuple(groups)
