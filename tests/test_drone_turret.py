"""REQ-05 to REQ-08: drone paths, projectile/turret, lead aiming, leaderboard.

>>> EDIT THE IMPORTS AND CALLS BELOW TO MATCH YOUR REAL CODE <<<
"""
import math
import numpy as np
import pytest

# ---- EDIT: change to your real module / class names ----
from drone import Drone
from projectile import Projectile
from turret import Turret, KalmanTurret
from leaderboard import Leaderboard
# --------------------------------------------------------

DT = 1 / 60


# ---------- REQ-05: drone paths ----------
def test_req05_straight_path_has_constant_velocity():
    d = Drone(path="straight", speed=130)
    v0 = np.array(d.velocity, dtype=float)
    for _ in range(300):
        d.update(DT)
    assert np.allclose(d.velocity, v0)


def test_req05_diagonal_path_moves_in_both_axes():
    d = Drone(path="diagonal", speed=130)
    p0 = np.array(d.position, dtype=float)
    for _ in range(60):
        d.update(DT)
    dx, dy = np.array(d.position) - p0
    assert abs(dx) > 1 and abs(dy) > 1


def test_req05_turning_path_changes_heading_25_deg_after_3s():
    d = Drone(path="turning", speed=130)
    h0 = math.atan2(d.velocity[1], d.velocity[0])
    for _ in range(int(3.5 / DT)):
        d.update(DT)
    h1 = math.atan2(d.velocity[1], d.velocity[0])
    assert abs(math.degrees(h1 - h0)) == pytest.approx(25, abs=1)


def test_req05_invalid_path_rejected():
    with pytest.raises(ValueError):   # EDIT: the error type your code raises
        Drone(path="zigzag", speed=130)


# ---------- REQ-06: projectile and turret ----------
def test_req06_projectile_moves():
    p = Projectile(pos=(0, 0), direction=(1, 0), speed=400)
    p.update(1.0)
    assert p.pos[0] == pytest.approx(400)


def test_req06_projectile_removed_off_screen():
    p = Projectile(pos=(0, 0), direction=(-1, 0), speed=400)
    for _ in range(60):
        p.update(DT)
    assert p.is_offscreen(width=900, height=600)


def test_req06_projectile_detects_hit():
    p = Projectile(pos=(100, 100), direction=(1, 0), speed=400)
    assert p.hits(drone_pos=(100, 100), radius=15)
    assert not p.hits(drone_pos=(500, 500), radius=15)


def test_req06_cooldown_blocks_second_shot_for_half_second():
    t = Turret(pos=(450, 580))
    assert t.fire(aim=(450, 0)) is not None
    assert t.fire(aim=(450, 0)) is None            # still cooling down
    for _ in range(int(0.5 / DT) + 1):
        t.update(DT)
    assert t.fire(aim=(450, 0)) is not None        # ready again


def test_req06_hit_rate_is_hits_over_shots():
    t = Turret(pos=(450, 580))
    t.shots, t.hits = 8, 2
    assert t.hit_rate() == pytest.approx(25.0)
    t.shots, t.hits = 0, 0
    assert t.hit_rate() == 0.0                      # no divide-by-zero


# ---------- REQ-07: lead point ----------
def test_req07_aim_is_ahead_of_moving_drone():
    kt = KalmanTurret(pos=(450, 580), proj_speed=400)
    est = np.array([200.0, 100.0, 130.0, 0.0])      # moving right
    aim = kt.lead_point(est)
    assert aim[0] > 200.0
    assert aim[1] == pytest.approx(100.0, abs=1.0)


def test_req07_stationary_drone_aim_equals_position():
    kt = KalmanTurret(pos=(450, 580), proj_speed=400)
    aim = kt.lead_point(np.array([200.0, 100.0, 0.0, 0.0]))
    assert np.allclose(aim, [200.0, 100.0])


def test_req07_lead_matches_travel_time():
    kt = KalmanTurret(pos=(450, 580), proj_speed=400)
    est = np.array([200.0, 100.0, 130.0, 0.0])
    aim = np.array(kt.lead_point(est))
    t_flight = np.linalg.norm(aim - np.array(kt.pos)) / 400
    assert aim[0] == pytest.approx(200 + 130 * t_flight, abs=3.0)


# ---------- REQ-08: leaderboard ----------
def test_req08_keeps_top_5_per_level(tmp_path):
    lb = Leaderboard(tmp_path / "scores.json")
    for i, s in enumerate([3, 9, 5, 1, 7, 8, 2]):
        lb.add(f"p{i}", "Easy", s)
    assert [s for _, s in lb.top("Easy")] == [9, 8, 7, 5, 3]


def test_req08_one_line_per_player_best_score(tmp_path):
    lb = Leaderboard(tmp_path / "scores.json")
    lb.add("Hira", "Easy", 4)
    lb.add("Hira", "Easy", 9)
    lb.add("Hira", "Easy", 6)
    assert lb.top("Easy") == [("Hira", 9)]


def test_req08_levels_are_separate(tmp_path):
    lb = Leaderboard(tmp_path / "scores.json")
    lb.add("A", "Easy", 5)
    lb.add("B", "Hard", 2)
    assert lb.top("Easy") == [("A", 5)]
    assert lb.top("Hard") == [("B", 2)]
