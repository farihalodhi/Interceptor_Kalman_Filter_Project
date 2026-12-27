import pygame
import pytest

import hud


@pytest.fixture(autouse=True)
def fonts():
    pygame.font.init()


def state(**changes):
    base = {"mode": 0, "variant": "straight", "noise": 15, "behaviour": None,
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
