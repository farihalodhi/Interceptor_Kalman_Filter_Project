"""REQ-09 to REQ-12: game flow, controls, timed levels, lab mode.

These test game STATE (not pixels) using headless Pygame.
>>> EDIT THE IMPORTS AND ATTRIBUTE NAMES TO MATCH YOUR REAL CODE <<<
"""
import pygame
import pytest

# ---- EDIT: change to your real module / class names ----
from game import Game
# --------------------------------------------------------

DT = 1 / 60


def key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k)


def click(pos):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos)


@pytest.fixture
def game():
    pygame.init()
    g = Game()
    yield g
    pygame.quit()


# ---------- REQ-09: game flow ----------
def test_req09_full_flow(game):
    assert game.state == "title"
    for ch in "Hira":
        game.handle_event(key(getattr(pygame, f"K_{ch.lower()}")))
    game.handle_event(key(pygame.K_RETURN))
    assert game.player_name == "Hira" and game.state == "loading"
    for _ in range(600):
        game.update(DT)                      # let loading finish
    assert game.state == "level_select"
    game.select_level("Easy")
    assert game.state == "playing"
    for _ in range(int(61 / DT)):
        game.update(DT)
    assert game.state == "results"


def test_req09_empty_name_not_accepted(game):
    game.handle_event(key(pygame.K_RETURN))
    assert game.state == "title"             # EDIT if your game allows it


# ---------- REQ-10: controls ----------
@pytest.fixture
def playing(game):
    game.player_name = "Hira"
    game.select_level("Easy")
    return game


def test_req10_mouse_aims(playing):
    pygame.mouse.set_pos((300, 200))
    playing.update(DT)
    assert playing.turret.aim == pytest.approx((300, 200), abs=1)


def test_req10_left_click_fires(playing):
    before = playing.turret.shots
    playing.handle_event(click((300, 200)))
    assert playing.turret.shots == before + 1


def test_req10_p_toggles_pause(playing):
    playing.handle_event(key(pygame.K_p))
    assert playing.paused is True
    t = playing.time_left
    playing.update(DT)
    assert playing.time_left == t            # timer frozen while paused
    playing.handle_event(key(pygame.K_p))
    assert playing.paused is False


def test_req10_m_toggles_mute(playing):
    playing.handle_event(key(pygame.K_m))
    assert playing.muted is True
    playing.handle_event(key(pygame.K_m))
    assert playing.muted is False


def test_req10_f11_toggles_fullscreen_flag(playing):
    playing.handle_event(key(pygame.K_F11))
    assert playing.fullscreen is True
    playing.handle_event(key(pygame.K_F11))
    assert playing.fullscreen is False


def test_req10_escape_goes_back(playing):
    playing.handle_event(key(pygame.K_ESCAPE))
    assert playing.state == "level_select"


# ---------- REQ-11: timed levels ----------
@pytest.mark.parametrize("level", ["Easy", "Medium", "Hard"])
def test_req11_level_lasts_60_seconds(game, level):
    game.player_name = "Hira"
    game.select_level(level)
    for _ in range(int(59 / DT)):
        game.update(DT)
    assert game.state == "playing"
    for _ in range(int(2 / DT)):
        game.update(DT)
    assert game.state == "results"


def test_req11_results_show_correct_hit_count(game):
    game.player_name = "Hira"
    game.select_level("Easy")
    game.turret.hits = 7
    for _ in range(int(61 / DT)):
        game.update(DT)
    assert game.results.score == 7


# ---------- REQ-12: Lab mode ----------
@pytest.fixture
def lab(game):
    game.player_name = "Hira"
    game.select_level("Lab")
    return game


def test_req12_up_down_change_noise(lab):
    n = lab.radar_noise
    lab.handle_event(key(pygame.K_UP))
    assert lab.radar_noise > n
    lab.handle_event(key(pygame.K_DOWN))
    lab.handle_event(key(pygame.K_DOWN))
    assert lab.radar_noise < n


def test_req12_noise_stays_in_range(lab):
    for _ in range(100):
        lab.handle_event(key(pygame.K_UP))
    assert lab.radar_noise <= 100
    for _ in range(100):
        lab.handle_event(key(pygame.K_DOWN))
    assert lab.radar_noise >= 5


def test_req12_t_cycles_drone_path(lab):
    seen = {lab.drone.path_name}
    for _ in range(3):
        lab.handle_event(key(pygame.K_t))
        seen.add(lab.drone.path_name)
    assert seen == {"straight", "diagonal", "turning"}
