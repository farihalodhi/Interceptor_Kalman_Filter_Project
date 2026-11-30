import os

# Run Pygame without opening a window or needing a sound device
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import numpy as np
import pytest


@pytest.fixture
def rng():
    return np.random.default_rng(1)  # fixed seed so tests are repeatable
