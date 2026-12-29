"""Figures for the two "the drone wins" screens, read from the saved tests.

All rows use the Kalman gun, TEST_SEEDS and the same five noise levels.
"""
import csv
import os

RESULTS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "results")
LATE = 1.0                    # reaction delay shown in the duel, seconds


def _mean(file, wanted):
    with open(os.path.join(RESULTS, file)) as f:
        hits = [int(r["hits"]) for r in csv.DictReader(f) if wanted(r)]
    return sum(hits) / len(hits)


def times_hit():
    """{variant: average hits on the drone per crossing}."""
    out = {name: _mean("ga_test.csv", lambda r: r["turret"] == "Kalman"
                       and r["drone"] == drone)
           for name, drone in (("normal", "straight"), ("genetic", "genetic"),
                               ("weave", "weave"),
                               ("random_search", "random_search"))}
    for depth in (1, 3):
        out[f"depth {depth}"] = _mean(
            "duel_runs.csv", lambda r: r["turret"] == "Kalman"
            and int(r["depth"]) == depth and float(r["delay"]) == LATE)
    return out
