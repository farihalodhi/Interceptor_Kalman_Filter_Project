import numpy as np

from core import config as c
from core.simulation import Simulation
from core.tracks import (BEHAVIOURS, ReplayDrone, TrackClusterer,
                         TrackMonitor, behaviour_flight, features, track_of)

EXPECTED = {"cruiser": "cruising", "sprinter": "sprinting",
            "weaver": "weaving", "climber": "climbing"}


def test_straight_line_has_no_turning():
    points = np.array([[65.0 * i, 0, 0] for i in range(8)])
    speed, mean_turn, max_turn, straightness, climb = features(points)
    assert np.isclose(speed, 130)
    assert mean_turn == max_turn == climb == 0
    assert np.isclose(straightness, 1)


def test_saved_clusters_recognise_unseen_flights():
    model = TrackClusterer()
    assert sorted(model.names) == sorted(EXPECTED.values())
    right = sum(model.classify(track_of(behaviour_flight(k, s), 15, s))
                == EXPECTED[k] for k in BEHAVIOURS for s in range(8000, 8010))
    assert right >= 36


def test_short_tracks_are_not_classified():
    monitor = TrackMonitor()
    for position in behaviour_flight("cruiser", 1)[:100]:
        monitor.step(position)
    assert monitor.features() is None


def test_replay_drone_follows_its_path_in_the_simulation():
    sim = Simulation(turrets=[], auto_reset=False)
    sim.drone = ReplayDrone("weaver")
    for _ in range(100):
        sim.update(c.DT)
    assert np.allclose(sim.drone.position, sim.drone.path[100])
