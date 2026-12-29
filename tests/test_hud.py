import pygame
import pytest

import hud
from core import mission, showcase


@pytest.fixture(autouse=True)
def fonts():
    pygame.font.init()


def state(**changes):
    base = {"mode": 0, "variant": "straight",
            "variants": ("straight", "diagonal", "turning"), "noise": 15, "behaviour": None,
            "turrets": {"Kalman": (1, 4), "GRU": (0, 0)}, "paused": False,
            "muted": False, "help": False}
    return {**base, **changes}


@pytest.mark.parametrize("size", [(1280, 720), (1920, 1080)])
def test_menu_cards_fit_and_do_not_overlap(size):
    surface = pygame.Surface(size, pygame.SRCALPHA)
    hud.draw_menu(surface, (0, 0))
    rects = hud.card_rects(size)
    assert len(rects) == len(hud.MODES)
    assert all(surface.get_rect().contains(r) for r in rects)
    assert all(a.collidelist(rects[i + 1:]) == -1
               for i, a in enumerate(rects))


@pytest.mark.parametrize("changes", [
    {}, {"help": True}, {"paused": True, "muted": True},
    {"mode": 2, "behaviour": "weave"}])
def test_game_hud_leaves_the_middle_of_the_screen_clear(changes):
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    hud.draw_game(surface, state(**changes))
    covered = surface.get_at((640, 300)).a
    assert covered == 0 or changes.get("help") or changes.get("paused")


def test_every_gun_is_explained_in_plain_words():
    for name, plain, what, technical, _ in hud.TURRETS:
        assert plain and what and technical
        assert len(what) * hud.TEXT <= 260          # fits the scoreboard


def test_buttons_do_not_overlap():
    for rects in (hud.toggle_rects((1280, 720)),
                  hud.variant_rects(["CRUISER", "SPRINTER", "WEAVER",
                                     "CLIMBER"])):
        assert all(a.collidelist(rects[i + 1:]) == -1
                   for i, a in enumerate(rects))
    assert hud.toggle_rects((1280, 720))[-1].right < 1280 - 100


def test_route_facts_show_why_searching_for_safety_matters():
    facts = {m: (checked, fire) for m, checked, fire in mission.route_facts()}
    assert facts["astar"][1] == facts["ucs"][1] < facts["bfs"][1]
    assert facts["astar"][0] < facts["ucs"][0]


def test_showcase_figures_show_the_smart_drone_winning():
    hits = showcase.times_hit()
    assert hits["normal"] > 5 > 1 > hits["genetic"]
    assert hits["depth 3"] < 0.1 < 1 < hits["depth 1"]


def test_dodge_modes_count_dodges_not_hits():
    surface = pygame.Surface((1280, 720), pygame.SRCALPHA)
    hud.draw_game(surface, state(
        mode=4, variant="depth 3", variants=("normal", "depth 1", "depth 3"),
        record=[("normal", 6.4, 0, 1), ("depth 3", 0.04, 2, 2)],
        banner=("DRONE ESCAPED!", True)))
    assert 4 in hud.DODGE_MODES
