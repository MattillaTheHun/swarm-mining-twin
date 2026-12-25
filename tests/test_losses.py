"""Step 15: robots that break down mid-run and stay where they died. Run: venv/bin/python -m pytest tests/"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sim.config import SimConfig  # noqa: E402
from sim.robot import State  # noqa: E402
from sim.simulation import Simulation  # noqa: E402
from test_sim import _toy_mine  # noqa: E402

FIXES = dict(swap_relocating=True, ring_relocating=True)


@pytest.mark.parametrize("comms", ["portal", "swarm"])
def test_the_rest_keep_mining_and_no_rock_goes_missing(comms):
    lost = ((400, 0), (400, 1), (700, 3), (900, 5))             # a scout, a digger, two haulers
    sim = Simulation(SimConfig.realistic(seed=1, ticks=1800, comms=comms, robot_losses=lost, **FIXES), record_frames=False)
    cfg, dead_battery, dug_before = sim.cfg, {}, None
    for _ in range(cfg.ticks):
        sim.step()
        cells = [r.pos for r in sim.robots if not sim.mine.is_yard(r.pos)]
        assert len(cells) == len(set(cells)), f"collision at tick {sim.tick}"
        for t, i in lost:
            r = sim.robots[i]
            assert (r.state == State.BROKEN) == (sim.tick >= t)
            if sim.tick >= t:                                   # it does nothing, uses nothing, holds nothing
                assert not r.path and r.target_face is None and r.probe is None and r.claim is None
                assert r.battery == dead_battery.setdefault(i, r.battery)
        if sim.tick == 900:
            dug_before = sim.cells_dug
    assert sim.cells_dug > dug_before
    assert not any(b is not None and b.state == State.BROKEN for b in sim.swarm.bays)
    leach = sim.leach
    out = (leach.ore_t + leach.waste_t + sum(sim.muck_at(c) for c in sim.mine.muck)
           + sum(r.load_t for r in sim.robots) + sim.waste_fill_t)
    assert out == pytest.approx(sim.cells_dug * cfg.cell_tonnes + sim.fill_dilution_t)


def _drive(sim, r, col, ticks):
    """Send one robot along the drift and let time pass; returns the tick it arrived, or None."""
    row = r.pos[0]
    step = 1 if col > r.pos[1] else -1
    r.go(State.TRAVEL, [(row, c) for c in range(r.pos[1] + step, col + step, step)])
    for t in range(ticks):
        r.wants_move = r.relocate == 0 and bool(r.path)
        r.relocate = max(r.relocate - 1, 0)
        for _ in range(sim.cfg.cells_per_tick):
            r.moved = False
            sim.swarm.move_all()
        if r.pos == (row, col):
            return t
    return None


def _drift_with_a_wreck(second_lane):
    sim, m = _toy_mine(**FIXES)
    row = m.entrance[0]
    m.tunnel[row, m.entrance[1]:40] = True
    if second_lane:
        m.tunnel[row + 1, m.entrance[1]:40] = True
    sim._refresh_paths()
    live, wreck = [r for r in sim.robots if r.role == "hauler"][:2]
    live.pos, wreck.pos = (row, 10), (row, 20)
    sim.break_down(wreck)
    return sim, live, wreck, row


def test_a_wreck_in_a_one_lane_drift_is_shoved_aside_and_that_takes_time():
    sim, live, wreck, row = _drift_with_a_wreck(second_lane=False)
    t = _drive(sim, live, 30, 60)
    assert t is not None and t >= sim.cfg.shove_ticks
    assert wreck.pos == (row, 19)                               # one cell back the way the other robot came
    assert wreck.state == State.BROKEN


def test_a_wreck_is_driven_round_when_there_is_another_lane():
    sim, live, wreck, row = _drift_with_a_wreck(second_lane=True)
    t = _drive(sim, live, 30, 60)
    assert t is not None and t < sim.cfg.shove_ticks
    assert wreck.pos == (row, 20)


def test_what_only_the_lost_robot_knew_is_lost():
    sim = Simulation(SimConfig.realistic(seed=1, ticks=10, comms="swarm", **FIXES), record_frames=False)
    scout, k = sim.robots[0], sim.knowledge
    m = sim.mine
    m.tunnel[m.entrance[0], m.entrance[1]:50] = True
    sim._refresh_paths()
    scout.pos = (m.entrance[0], 45)                             # out of everyone's radio reach
    k.take(scout, sim.sensing.sim.hardness.add, (5, 5, 3.0, 0.2))
    sim.break_down(scout)
    for r in sim.robots[1:3]:
        r.pos = (m.entrance[0], 44)                             # they drive right up to the wreck
    k.exchange()
    known = [bool(k.known["hard"][a, len(k.hard) - 1]) for a in range(len(sim.robots) + 1)]
    assert known == [True] + [False] * len(sim.robots)
