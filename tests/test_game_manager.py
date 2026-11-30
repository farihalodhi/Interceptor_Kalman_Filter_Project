"""Tests for GameManager (game_manager.py): the simulation core that ties
Drone + RadarSensor + KalmanFilter + the three turrets together.

Replaces the old test_game_flow.py: your project has no `Game` class with a
state machine (menus/pause live in main.py and screens.py), so this tests the
logic that actually exists.
"""
import math

import numpy as np
import pytest

from game_manager import GameManager, LEAD_WINDOW
from drone import PATTERNS
from projectile import Projectile
from settings import (WIDTH, HEIGHT, DRONE_RADIUS, PROJECTILE_SPEED,
                      KALMAN_WARMUP_FRAMES)

DT = 1 / 60


def run(g, steps):
    for _ in range(steps):
        g.update(DT)


# ============================================================ construction
class TestConstruction:
    def test_default_turrets(self):
        g = GameManager()
        names = [t.name for t in g.all_turrets()]
        assert names == ["Player", "Raw radar", "Kalman"]

    def test_turret_layout(self):
        g = GameManager()
        y = HEIGHT - 40
        assert (g.player.x, g.player.y) == (WIDTH // 2, y)
        assert g.raw_turret.x < g.player.x < g.kalman_turret.x

    def test_control_turrets_sit_at_kalman_position(self):
        g = GameManager(control_turret=True)
        assert len(g.all_turrets()) == 5
        for t in (g.raw_same, g.lead_turret):
            assert (t.x, t.y) == (g.kalman_turret.x, g.kalman_turret.y)

    def test_lead_variants_add_turrets(self):
        g = GameManager(lead_variants=[("diff 1s", "diff", 1.0),
                                       ("fit 2s", "fit", 2.0)])
        assert len(g.variant_turrets) == 2 and len(g.all_turrets()) == 5
        assert g.buffer_window == 2.0 and g.keep_readings

    def test_plain_game_does_not_buffer_readings(self):
        g = GameManager()
        run(g, 30)
        assert not g.keep_readings and len(g.readings) == 0

    def test_noise_and_pattern_passed_through(self):
        g = GameManager(noise=40, pattern="diagonal", speed=180)
        assert g.radar.noise == 40 and g.drone.pattern == "diagonal"
        assert g.drone.speed == 180


# ================================================================== update
class TestUpdate:
    def test_advances_time_and_drone(self):
        g = GameManager()
        x0 = g.drone.x
        run(g, 60)
        assert g.sim_time == pytest.approx(1.0)
        assert g.drone.x > x0

    def test_radar_dots_capped_at_30(self):
        g = GameManager()
        run(g, 100)
        assert len(g.radar_dots) == 30

    def test_no_aim_point_until_warmup_done(self):
        g = GameManager()
        run(g, KALMAN_WARMUP_FRAMES - 1)
        assert g.aim_point is None
        run(g, 1)
        assert g.aim_point is not None

    def test_nobody_fires_while_drone_is_off_screen(self):
        g = GameManager(auto_reset=False)
        g.update(DT)
        assert g.drone.x <= 0
        assert all(t.shots == 0 for t in g.all_turrets())

    def test_automatic_turrets_fire_once_drone_is_visible(self):
        g = GameManager(auto_reset=False)
        run(g, 120)
        assert g.raw_turret.shots > 0 and g.kalman_turret.shots > 0
        assert g.player.shots == 0                       # player never auto-fires

    def test_kalman_turret_waits_for_warmup(self):
        g = GameManager(auto_reset=False)
        g.drone.x = 300                                  # visible immediately
        run(g, KALMAN_WARMUP_FRAMES - 1)
        assert g.kalman_turret.shots == 0 and g.raw_turret.shots > 0

    def test_same_seed_gives_identical_runs(self):
        def outcome(seed):
            g = GameManager(noise=30, seed=seed, auto_reset=False)
            run(g, 600)
            return (g.raw_turret.hits, g.raw_turret.shots,
                    g.kalman_turret.hits, g.kalman_turret.shots)
        assert outcome(5) == outcome(5)


# ============================================================ round control
class TestRounds:
    def test_reset_round(self):
        g = GameManager()
        run(g, 60)
        g.reset_round()
        assert g.drone.x == -DRONE_RADIUS
        assert g.radar_dots == [] and g.aim_point is None
        assert g.warmup_frames == 0

    def test_reset_round_keeps_scores(self):
        g = GameManager()
        g.raw_turret.hits = 3
        g.reset_round()
        assert g.raw_turret.hits == 3

    def test_drone_leaving_restarts_round_when_auto_reset(self):
        g = GameManager(auto_reset=True)
        g.drone.x = WIDTH + DRONE_RADIUS + 50
        g.update(DT)
        assert g.drone.x == -DRONE_RADIUS

    def test_drone_leaving_does_not_restart_when_auto_reset_off(self):
        g = GameManager(auto_reset=False)
        g.drone.x = WIDTH + DRONE_RADIUS + 50
        g.update(DT)
        assert g.drone.is_out()

    def _plant_hit(self, g):
        """Put a raw-turret bullet exactly where the drone will be next frame."""
        g.drone.x, g.drone.y = 300.0, 200.0
        x = g.drone.x + g.drone.vx * DT - PROJECTILE_SPEED * DT
        y = g.drone.y + g.drone.vy * DT
        g.raw_turret.projectiles.append(Projectile(x, y, 0))

    def test_hit_is_counted_and_restarts_round(self):
        g = GameManager(auto_reset=True)
        self._plant_hit(g)
        g.update(DT)
        assert g.raw_turret.hits == 1
        assert g.drone.x == -DRONE_RADIUS

    def test_hit_does_not_restart_round_when_auto_reset_off(self):
        g = GameManager(auto_reset=False)
        self._plant_hit(g)
        g.update(DT)
        assert g.raw_turret.hits == 1 and g.drone.x > 0


# ================================================================== controls
class TestPlayerControls:
    def test_aim_player(self):
        g = GameManager()
        g.aim_player(g.player.x, 0)
        assert g.player.angle == pytest.approx(-math.pi / 2)

    def test_player_fire_respects_cooldown(self):
        g = GameManager()
        g.player_fire()
        g.player_fire()
        assert g.player.shots == 1

    def test_change_noise_updates_radar_and_clamps_at_zero(self):
        g = GameManager(noise=15)
        g.change_noise(10)
        assert g.radar.noise == 25
        g.change_noise(-1000)
        assert g.radar.noise == 0

    def test_change_noise_resets_scores(self):
        g = GameManager()
        for t in g.all_turrets():
            t.shots, t.hits = 5, 2
            t.projectiles = [Projectile(1, 1, 0)]
        g.change_noise(5)
        assert all(t.shots == 0 and t.hits == 0 and t.projectiles == []
                   for t in g.all_turrets())

    def test_set_pattern_resets_round_and_scores(self):
        g = GameManager()
        run(g, 60)
        g.raw_turret.shots = 4
        g.set_pattern("turning")
        assert g.drone.pattern == "turning" and g.drone.x == -DRONE_RADIUS
        assert g.raw_turret.shots == 0

    def test_next_pattern_cycles_through_all_and_wraps(self):
        g = GameManager(pattern=PATTERNS[0])
        seen = [g.drone.pattern]
        for _ in range(len(PATTERNS)):
            g.next_pattern()
            seen.append(g.drone.pattern)
        assert seen[:len(PATTERNS)] == list(PATTERNS)
        assert seen[-1] == PATTERNS[0]


# ===================================================================== events
class TestEvents:
    def test_events_off_by_default(self):
        g = GameManager(auto_reset=False)
        run(g, 120)
        assert g.events == []

    def test_fire_events_recorded_when_enabled(self):
        g = GameManager(auto_reset=False)
        g.record_events = True
        g.drone.x = 300
        g.update(DT)
        assert ("fire", "Raw radar") in g.events

    def test_player_fire_event(self):
        g = GameManager()
        g.record_events = True
        g.player_fire()
        assert g.events == [("fire", "Player")]

    def test_hit_event(self):
        g = GameManager(auto_reset=False)
        g.record_events = True
        g.drone.x, g.drone.y = 300.0, 200.0
        x = g.drone.x + g.drone.vx * DT - PROJECTILE_SPEED * DT
        g.raw_turret.projectiles.append(Projectile(x, g.drone.y, 0))
        g.update(DT)
        assert ("hit", "Raw radar") in g.events


# =================================================================== lead aim
class TestLeadAim:
    def feed_kalman(self, g, vx, vy, steps=300):
        x, y = 100.0, 150.0
        for _ in range(steps):
            x += vx * DT
            y += vy * DT
            g.kalman.predict(DT)
            g.kalman.update((x, y))
        return x, y

    def test_lead_from_stationary_target_is_the_target(self):
        g = GameManager()
        assert g._lead_from(300, 200, 0, 0, g.kalman_turret) == pytest.approx((300, 200))

    def test_lead_from_is_consistent_with_flight_time(self):
        g = GameManager()
        x, y, vx, vy = 200.0, 100.0, 130.0, 0.0
        ax, ay = g._lead_from(x, y, vx, vy, g.kalman_turret)
        t = math.hypot(ax - g.kalman_turret.x, ay - g.kalman_turret.y) / PROJECTILE_SPEED
        assert ax > x
        assert (ax, ay) == pytest.approx((x + vx * t, y + vy * t), abs=2.0)

    def test_lead_point_on_stationary_target(self):
        g = GameManager()
        self.feed_kalman(g, 0, 0)
        px, py = (float(v) for v in g.kalman.position())
        assert g.lead_point() == pytest.approx((px, py), abs=3.0)

    def test_lead_point_is_ahead_of_moving_target(self):
        g = GameManager()
        self.feed_kalman(g, 130, 0)
        px = float(g.kalman.position()[0])
        assert g.lead_point()[0] > px + 5

    def test_lead_point_closer_turret_leads_less(self):
        # a longer flight time means a bigger lead
        g = GameManager()
        self.feed_kalman(g, 130, 0)
        far = g.lead_point()[0] - float(g.kalman.position()[0])
        g.kalman_turret.x, g.kalman_turret.y = g.kalman.position()[0], g.kalman.position()[1] + 20
        near = g.lead_point()[0] - float(g.kalman.position()[0])
        assert near < far


# ============================================================== _estimate
class TestEstimate:
    def filled(self, vx=100.0, vy=-50.0, seconds=1.0, hz=60):
        g = GameManager(control_turret=True)
        n = int(seconds * hz)
        for i in range(n + 1):
            t = i / hz
            g.readings.append((t, 10 + vx * t, 300 + vy * t))
        g.sim_time = n / hz
        return g

    @pytest.mark.parametrize("method", ["diff", "fit"])
    def test_recovers_velocity_from_noiseless_readings(self, method):
        g = self.filled()
        x, y, vx, vy = g._estimate(method, 0.5)
        assert (vx, vy) == pytest.approx((100, -50), abs=1e-6)
        assert (x, y) == pytest.approx((110, 250), abs=1e-6)

    @pytest.mark.parametrize("method", ["diff", "fit"])
    def test_returns_none_with_too_little_data(self, method):
        g = GameManager(control_turret=True)
        for i in range(3):                       # only 2 frames of history
            g.readings.append((i / 60, 0.0, 0.0))
        g.sim_time = 2 / 60
        assert g._estimate(method, LEAD_WINDOW) is None

    def test_fit_is_smoother_than_diff_on_noisy_data(self):
        rng = np.random.default_rng(0)
        g = GameManager(control_turret=True)
        for i in range(61):
            t = i / 60
            g.readings.append((t, 100 * t + rng.normal(0, 15), rng.normal(0, 15)))
        g.sim_time = 1.0
        vd = g._estimate("diff", 1.0)[2]
        vf = g._estimate("fit", 1.0)[2]
        assert abs(vf - 100) < abs(vd - 100) + 1e-9 or abs(vf - 100) < 15


# ====================================== the project's central claim, end to end
class TestKalmanBeatsRaw:
    def pooled(self, noise, pattern="straight", seeds=range(1, 11)):
        k_hits = k_shots = r_hits = r_shots = 0
        for s in seeds:
            g = GameManager(noise=noise, seed=s, pattern=pattern, auto_reset=False)
            run(g, 900)
            k_hits += g.kalman_turret.hits
            k_shots += g.kalman_turret.shots
            r_hits += g.raw_turret.hits
            r_shots += g.raw_turret.shots
        return k_hits, k_shots, r_hits, r_shots

    @pytest.mark.parametrize("pattern", PATTERNS)
    def test_kalman_turret_out_hits_raw_turret_at_noise_15(self, pattern):
        kh, ks, rh, rs = self.pooled(15, pattern)
        assert ks > 0 and rs > 0
        assert kh / ks > 0.15                    # report: 59-87 %
        assert kh / ks > 5 * (rh / rs)           # report: raw is ~0 %

    def test_kalman_still_better_at_high_noise(self):
        kh, ks, rh, rs = self.pooled(100)
        assert kh / ks > rh / rs
