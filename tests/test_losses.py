"""Step 15: robots that break down mid-run and stay where they died. Run: venv/bin/python -m pytest tests/"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sim.config import SimConfig  # noqa: E402
from sim.pathfinding import bfs_distances  # noqa: E402
from sim.robot import State  # noqa: E402
from sim.simulation import Simulation  # noqa: E402
from test_sim import _toy_mine  # noqa: E402

FIXES = dict(swap_relocating=True, ring_relocating=True)


@pytest.mark.parametrize("comms, clear", [("portal", False), ("swarm", False), ("swarm", True)])
def test_the_rest_keep_mining_and_no_rock_goes_missing(comms, clear):
    lost = ((400, 0), (400, 1), (700, 3), (900, 5))             # a scout, a digger, two haulers
    sim = Simulation(SimConfig.realistic(seed=1, ticks=1800, comms=comms, robot_losses=lost, clear_wrecks=clear, **FIXES),
                     record_frames=False)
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


def _drift_with_a_wreck(second_lane, **overrides):
    sim, m = _toy_mine(**FIXES, **overrides)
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


def test_a_wreck_is_carried_off_once_and_the_road_stays_clear():
    sim, live, wreck, row = _drift_with_a_wreck(second_lane=False, clear_wrecks=True)
    sim.mine.tunnel[row + 1, 23] = True                         # a cut-out three cells further on
    sim._refresh_paths()
    first = _drive(sim, live, 30, 60)
    assert first is not None and first >= sim.cfg.shove_ticks   # towing it costs more than one shove
    assert wreck.pos == (row + 1, 23) and wreck.state == State.BROKEN
    assert _drive(sim, live, 10, 60) == 0 and _drive(sim, live, 30, 60) == 0     # and never again


def test_a_wreck_is_never_parked_where_it_cuts_the_mine_in_two():
    sim, live, wreck, row = _drift_with_a_wreck(second_lane=False, clear_wrecks=True)
    m, second = sim.mine, [r for r in sim.robots if r.role == "hauler"][2]
    m.tunnel[row + 1, 23] = True                                # one cut-out, and a second robot already dead in it
    sim._refresh_paths()
    second.pos = (row + 1, 23)
    sim.break_down(second)
    assert _drive(sim, live, 30, 60) is not None
    from sim.pathfinding import UNREACHABLE, bfs_distances
    dead = {wreck.pos, second.pos}
    reach, _ = bfs_distances(m.tunnel, m.entrance, blocked=dead)
    open_cells = [tuple(c) for c in np.argwhere(m.tunnel) if tuple(c) not in dead]
    assert all(reach[c] < UNREACHABLE for c in open_cells)


def test_a_dead_diggers_cable_does_not_keep_the_living_away():
    sim, m = _toy_mine(**FIXES)
    row = m.entrance[0]
    m.tunnel[row, m.entrance[1]:20] = True                      # one short drift: every face is near the wreck
    sim._refresh_paths()
    a, b = [r for r in sim.robots if r.role == "digger"][:2]
    a.pos, b.pos = (row, 17), (row, 14)
    near = lambda: _faces_in_reach(sim, b)                      # noqa: E731
    assert near() is None or np.hypot(near()[0] - row, near()[1] - 17) > sim.cfg.tether_exclusion_cells
    sim.swarm.value_maps = {k: np.zeros_like(v) for k, v in sim.swarm.value_maps.items()}
    for k in ("forager", "forager_grade", "scout"):
        sim.swarm.value_maps[k][row + 1, 17] = 5.0              # rich rock right beside robot a
    assert near() != (row + 1, 17)                              # alive: its cable is in the way
    sim.break_down(a)
    assert near() == (row + 1, 17)                              # dead: the cable no longer moves


def _faces_in_reach(sim, r):
    choice = sim.swarm.choose_face(r)
    return None if choice is None else choice[0]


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


def _scout_with_one_far_hole(**kw):
    """A charged scout at the base. The only rock it hasn't drilled is 118 cells away down a long drift."""
    sim = Simulation(SimConfig.realistic(seed=5, ticks=10, comms="ideal", **kw), record_frames=False)
    mine, scout = sim.mine, sim.robots[0]
    row, col = scout.pos[0], scout.pos[1]
    mine.tunnel[row, col:58] = True                 # out along one row, up, and back along another
    mine.tunnel[4:row + 1, 57] = True
    mine.tunnel[4, 10:58] = True
    sim.sensing.probed[:] = True
    sim.sensing.probed[0:4, 10:12] = False
    sim.dist_home_f = bfs_distances(mine.tunnel, scout.pos)[0].astype(float)
    scout.battery = 95.0
    return sim, scout


def test_a_charged_scout_walks_to_a_far_hole_when_travel_is_priced_by_time():
    sim, scout = _scout_with_one_far_hole()
    assert scout.role == "scout" and sim.swarm.choose_probe(scout) is None      # the old toll: 118 cells is too far
    sim, scout = _scout_with_one_far_hole(toll_by_time="scouts")
    face, path, cells = sim.swarm.choose_probe(scout)
    assert face[0] < 4 and len(path) > 100          # about a minute's walk for a half-hour hole


def test_the_toll_by_time_only_changes_the_robots_it_names():
    for mode, scout_toll, digger_toll in (("", 0.006, 0.006), ("scouts", 0.006 / 90, 0.006), ("all", 0.006 / 90, 0.006 / 90)):
        sim = Simulation(SimConfig.realistic(seed=5, ticks=10, toll_by_time=mode), record_frames=False)
        assert np.isclose(sim.swarm.toll(sim.robots[0]), scout_toll)
        assert np.isclose(sim.swarm.toll(sim.robots[1]), digger_toll)
    classic = Simulation(SimConfig(seed=5, ticks=10, toll_by_time="all"), record_frames=False)
    assert np.isclose(classic.swarm.toll(classic.robots[0]), 0.006)             # 1 cell a minute: nothing to correct
