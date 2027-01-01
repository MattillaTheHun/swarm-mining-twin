"""Step 16 on: the bigger colony (four times the mine, up to 64 robots)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sim.config import SimConfig  # noqa: E402
from sim.simulation import Simulation  # noqa: E402

BIG = dict(width=120, height=80, n_veins=16, swap_relocating=True, ring_relocating=True)


def colony(n, **over):
    over = {**BIG, **dict(n_robots=n, n_diggers=n // 4, n_bays=n // 8), **over}
    return Simulation(SimConfig.realistic(**over), record_frames=False)


@pytest.mark.parametrize("n_bays", [1, 4, 5, 8, 12])
def test_every_charging_bay_has_its_own_spot_in_the_yard(n_bays):
    mine = Simulation(SimConfig(width=120, height=80, n_bays=n_bays), record_frames=False).mine
    assert len(set(mine.bays)) == n_bays
    assert all(mine.is_yard(b) for b in mine.bays)


def test_all_eight_bays_of_a_64_robot_colony_can_fill_up():
    sim = colony(64, seed=1)
    for r in sim.robots[:8]:
        sim.swarm.request_bay(r)
    assert len({r.pos for r in sim.robots[:8]}) == 8
