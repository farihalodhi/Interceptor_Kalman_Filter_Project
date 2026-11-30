"""Tests for Drone (drone.py), Projectile (projectile.py) and Turret (turret.py).

All physical constants are imported from settings.py, so the tests keep
working if you retune the game.
"""
import math

import pytest

from drone import Drone, PATTERNS
from projectile import Projectile
from turret import Turret
from settings import (WIDTH, HEIGHT, DRONE_RADIUS, DRONE_SPEED, TURN_TIME,
                      TURN_ANGLE, PROJECTILE_SPEED, PROJECTILE_RADIUS,
                      TURRET_COOLDOWN)

DT = 1 / 60


def heading_deg(d):
    return math.degrees(math.atan2(d.vy, d.vx))


def speed_of(d):
    return math.hypot(d.vx, d.vy)


def run(drone, seconds):
    for _ in range(round(seconds / DT)):
        drone.update(DT)


# =============================================================== Drone
class TestDrone:
    def test_patterns_constant(self):
        assert set(PATTERNS) == {"straight", "diagonal", "turning"}

    def test_invalid_pattern_rejected_in_constructor(self):
        with pytest.raises(ValueError):
            Drone("zigzag")

    def test_invalid_pattern_rejected_in_set_pattern(self):
        d = Drone("straight")
        with pytest.raises(ValueError):
            d.set_pattern("zigzag")
        assert d.pattern == "straight"          # unchanged after the failure

    @pytest.mark.parametrize("pattern", PATTERNS)
    def test_starts_just_off_the_left_edge(self, pattern):
        d = Drone(pattern)
        assert d.x == -DRONE_RADIUS
        assert d.time == 0.0 and d.turned is False

    @pytest.mark.parametrize("pattern,y", [("straight", 200), ("diagonal", 100),
                                           ("turning", 150)])
    def test_default_start_heights(self, pattern, y):
        assert Drone(pattern).y == y

    def test_start_y_override(self):
        assert Drone("diagonal", start_y=321).y == 321

    def test_default_and_custom_speed(self):
        assert Drone("straight").speed == DRONE_SPEED
        d = Drone("straight", speed=180)
        assert d.speed == 180 and speed_of(d) == pytest.approx(180)

    def test_straight_moves_right_at_constant_velocity(self):
        d = Drone("straight")
        v0 = (d.vx, d.vy)
        run(d, 5)
        assert (d.vx, d.vy) == v0
        assert d.vy == pytest.approx(0)
        assert d.y == pytest.approx(200)
        assert d.x == pytest.approx(-DRONE_RADIUS + DRONE_SPEED * 5, abs=0.1)

    def test_diagonal_heads_down_right_at_18_degrees(self):
        d = Drone("diagonal")
        assert heading_deg(d) == pytest.approx(18)
        assert speed_of(d) == pytest.approx(DRONE_SPEED)
        y0 = d.y
        run(d, 1)
        assert d.y > y0 and d.x > -DRONE_RADIUS

    def test_turning_flies_straight_before_the_turn(self):
        d = Drone("turning")
        run(d, TURN_TIME - 0.2)
        assert d.turned is False
        assert heading_deg(d) == pytest.approx(0)

    def test_turning_turns_once_to_turn_angle(self):
        d = Drone("turning")
        run(d, TURN_TIME + 0.2)
        assert d.turned is True
        assert heading_deg(d) == pytest.approx(TURN_ANGLE)
        assert speed_of(d) == pytest.approx(DRONE_SPEED)   # speed preserved
        v = (d.vx, d.vy)
        run(d, 1)
        assert (d.vx, d.vy) == v                            # no second turn

    @pytest.mark.parametrize("pattern", ["straight", "diagonal"])
    def test_only_turning_pattern_ever_turns(self, pattern):
        d = Drone(pattern)
        h0 = heading_deg(d)
        run(d, TURN_TIME + 2)
        assert d.turned is False and heading_deg(d) == pytest.approx(h0)

    def test_reset_restores_start_state(self):
        d = Drone("turning")
        run(d, TURN_TIME + 1)
        d.reset()
        assert d.x == -DRONE_RADIUS and d.y == 150
        assert d.time == 0 and d.turned is False
        assert heading_deg(d) == pytest.approx(0)

    def test_set_pattern_switches_and_resets(self):
        d = Drone("straight")
        run(d, 2)
        d.set_pattern("diagonal")
        assert d.pattern == "diagonal"
        assert d.x == -DRONE_RADIUS and heading_deg(d) == pytest.approx(18)

    def test_is_out_only_after_passing_right_edge(self):
        d = Drone("straight")
        assert not d.is_out()
        d.x = WIDTH
        assert not d.is_out()
        d.x = WIDTH + DRONE_RADIUS + 1
        assert d.is_out()

    def test_straight_drone_leaves_in_expected_time(self):
        d = Drone("straight")
        expected = (WIDTH + 2 * DRONE_RADIUS) / DRONE_SPEED
        run(d, expected - 0.3)
        assert not d.is_out()
        run(d, 0.6)
        assert d.is_out()


# ========================================================== Projectile
class TestProjectile:
    def test_velocity_follows_angle(self):
        right = Projectile(0, 0, 0)
        up = Projectile(0, 0, -math.pi / 2)
        assert (right.vx, right.vy) == pytest.approx((PROJECTILE_SPEED, 0), abs=1e-9)
        assert (up.vx, up.vy) == pytest.approx((0, -PROJECTILE_SPEED), abs=1e-9)

    @pytest.mark.parametrize("angle", [0.3, 1.0, -2.0, 2.8])
    def test_speed_is_constant_for_any_angle(self, angle):
        p = Projectile(0, 0, angle)
        assert math.hypot(p.vx, p.vy) == pytest.approx(PROJECTILE_SPEED)

    def test_update_moves_it(self):
        p = Projectile(100, 100, 0)
        p.update(0.1)
        assert p.x == pytest.approx(100 + PROJECTILE_SPEED * 0.1)
        assert p.y == pytest.approx(100)
        assert p.alive

    @pytest.mark.parametrize("x,y,angle", [
        (5, HEIGHT / 2, math.pi),                  # off the left edge
        (WIDTH - 5, HEIGHT / 2, 0),                # off the right edge
        (WIDTH / 2, 5, -math.pi / 2),              # off the top
        (WIDTH / 2, HEIGHT - 5, math.pi / 2),      # off the bottom
    ])
    def test_dies_when_leaving_screen(self, x, y, angle):
        p = Projectile(x, y, angle)
        p.update(0.5)
        assert p.alive is False

    def test_hits_at_same_position(self):
        d = Drone("straight")
        d.x, d.y = 300, 200
        assert Projectile(300, 200, 0).hits(d)

    def test_hit_boundary_is_sum_of_radii(self):
        d = Drone("straight")
        d.x, d.y = 300, 200
        reach = DRONE_RADIUS + PROJECTILE_RADIUS
        assert Projectile(300 + reach - 0.01, 200, 0).hits(d)
        assert not Projectile(300 + reach + 0.01, 200, 0).hits(d)

    def test_miss_when_far_away(self):
        d = Drone("straight")
        d.x, d.y = 300, 200
        assert not Projectile(600, 500, 0).hits(d)


# ============================================================== Turret
class TestTurret:
    def make(self):
        return Turret(WIDTH // 2, HEIGHT - 40, "T")

    def test_initial_state(self):
        t = self.make()
        assert t.name == "T" and t.shots == 0 and t.hits == 0
        assert t.projectiles == [] and t.timer == 0
        assert t.angle == pytest.approx(-math.pi / 2)       # points up

    def test_default_name(self):
        assert Turret(0, 0).name == "Turret"

    def test_aim_straight_up_and_right(self):
        t = self.make()
        t.aim_at(t.x, 0)
        assert t.angle == pytest.approx(-math.pi / 2)
        t.aim_at(t.x + 100, t.y)
        assert t.angle == pytest.approx(0)

    def test_fire_spawns_projectile_at_turret_with_its_angle(self):
        t = self.make()
        t.aim_at(t.x + 50, t.y - 50)
        assert t.fire() is True
        p = t.projectiles[0]
        assert (p.x, p.y) == (t.x, t.y)
        assert math.atan2(p.vy, p.vx) == pytest.approx(t.angle)
        assert t.shots == 1 and t.timer == TURRET_COOLDOWN

    def test_cooldown_blocks_second_shot(self):
        t = self.make()
        assert t.fire()
        assert t.fire() is False
        assert t.shots == 1 and len(t.projectiles) == 1

    def test_can_fire_again_after_cooldown(self):
        t = self.make()
        t.fire()
        for _ in range(round(TURRET_COOLDOWN / DT) + 2):
            t.update(DT)
        assert t.fire() is True and t.shots == 2

    def test_update_moves_projectiles_and_removes_dead_ones(self):
        t = self.make()
        t.aim_at(t.x, 0)
        t.fire()
        t.update(DT)
        assert len(t.projectiles) == 1 and t.projectiles[0].y < t.y
        for _ in range(300):                       # long enough to leave screen
            t.update(DT)
        assert t.projectiles == []

    def test_check_hit_scores_and_consumes_projectile(self):
        t = self.make()
        d = Drone("straight")
        d.x, d.y = 300, 200
        t.projectiles.append(Projectile(300, 200, 0))
        assert t.check_hit(d) is True
        assert t.hits == 1
        assert t.projectiles[0].alive is False
        t.update(DT)
        assert t.projectiles == []
        assert t.check_hit(d) is False             # can't score twice

    def test_check_hit_false_on_miss(self):
        t = self.make()
        d = Drone("straight")
        d.x, d.y = 300, 200
        t.projectiles.append(Projectile(700, 500, 0))
        assert t.check_hit(d) is False and t.hits == 0

    def test_hit_rate(self):
        t = self.make()
        t.shots, t.hits = 8, 2
        assert t.hit_rate() == pytest.approx(25.0)

    def test_hit_rate_with_no_shots_is_zero(self):
        assert self.make().hit_rate() == 0.0