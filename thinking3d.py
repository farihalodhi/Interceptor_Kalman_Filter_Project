"""Draws what the AI is working on. Every mark comes from the real model."""
from panda3d.core import (Geom, GeomNode, GeomPoints, GeomVertexData,
                          GeomVertexFormat, GeomVertexWriter,
                          TransparencyAttrib)

import scene3d
from core.duel import HIT_COST, MANOEUVRES
from core.search import point

CHOSEN, DANGER, OTHER = (.35, 1, .5), (1, .25, .3), (.55, .65, 1)


def make_ghost(base):
    """A see-through drone: where the watched tracker expects the real one."""
    root, _ = scene3d.make_drone(base)
    root.setTransparency(TransparencyAttrib.MAlpha)
    root.setLightOff(1)
    root.hide()
    return root


def tint(ghost, colour):
    ghost.setColor(*scene3d.rgb(colour), .38, 1)


def branches(parent, drone):
    """The ace drone's next moves, and the moves that could follow each."""
    root = parent.attachNewNode("branches")
    search, here = drone.search, tuple(map(float, drone.position))
    for move, score in enumerate(getattr(search, "root", [])):
        end, _, flip = search.advance(here, drone.flip, move)
        chosen = move == drone.move
        colour = (CHOSEN if chosen else
                  DANGER if score >= HIT_COST else OTHER)
        scene3d.polyline(root, [here, end], colour, 7 if chosen else 3)
        if search.depth > 1:
            for after in range(len(MANOEUVRES)):
                further, _, _ = search.advance(end, flip, after)
                scene3d.polyline(root, [end, further],
                                 tuple(v * .55 for v in colour), 1)
    return root


def explored(parent, nodes, colour):
    """A patch of dots for grid places the planner has just checked."""
    data = GeomVertexData("explored", GeomVertexFormat.getV3(), Geom.UHStatic)
    vertex = GeomVertexWriter(data, "vertex")
    dots = GeomPoints(Geom.UHStatic)
    for i, node in enumerate(nodes):
        vertex.addData3(*point(node))
        dots.addVertex(i)
    geom = Geom(data)
    geom.addPrimitive(dots)
    holder = GeomNode("explored")
    holder.addGeom(geom)
    path = parent.attachNewNode(holder)
    path.setRenderModeThickness(5)
    path.setColor(*colour, 1)
    path.setLightOff(1)
    return path
