"""3D world constants. x = east, y = north, z = up (Panda3D's axes)."""
from settings import (DRONE_RADIUS, DRONE_SPEED, PROJECTILE_SPEED,
                      PROJECTILE_RADIUS, TURRET_COOLDOWN, TURN_TIME,
                      TURN_ANGLE, KALMAN_WARMUP_FRAMES)

SIZE_X, SIZE_Y, SIZE_Z = 900.0, 600.0, 300.0
DT = 1.0 / 60
TEST_SEEDS = range(1, 31)        # final results only
TUNE_SEEDS = range(101, 131)     # choosing parameters and windows
TRAIN_SEEDS = range(1000, 6000)  # training ML models

# tracker settings, chosen on TUNE_SEEDS (see tune_trackers.py)
LS_WINDOW = 5.0
KALMAN_ACCEL = 40
IMM_PARAMS = {"cruise": 1, "manoeuvre": 50, "stay": 0.999}
