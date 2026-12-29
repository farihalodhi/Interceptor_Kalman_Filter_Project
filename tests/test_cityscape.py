import pytest

cityscape = pytest.importorskip("cityscape")

from panda3d.core import NodePath

from core import city, config as c


def test_scenery_stands_where_the_planner_thinks_it_does():
    arena, outer = cityscape.buildings(NodePath("root"))
    for group, wanted in ((arena, True), (outer, False)):
        ours = [b for b in city.generate() if wanted == (
            b.y < c.SIZE_Y and b.x + b.width > 0 and b.x < c.SIZE_X)]
        walls = [n.getTightBounds() for n in group.findAllMatches("walls")
                 if n.getTightBounds()]
        low = min(w[0][0] for w in walls)
        top = max(w[1][2] for w in walls)
        assert low == pytest.approx(min(b.x for b in ours), abs=.1)
        assert top == pytest.approx(max(b.height for b in ours), abs=.1)


def test_sky_and_ground_build():
    root = NodePath("root")
    cityscape.sky(root)
    cityscape.horizon(root)
    cityscape.ground(root)
    assert root.getTightBounds() is not None
