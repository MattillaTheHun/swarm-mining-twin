"""Step 16 on: the bigger colony (four times the mine, up to 64 robots)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sim.belief import GPBelief  # noqa: E402
from sim.config import SimConfig  # noqa: E402
from sim.sensing import GAMMA  # noqa: E402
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


def test_a_minute_counts_as_blocked_only_if_most_of_it_was_spent_waiting():
    sim = colony(32, seed=42, ticks=1)
    for _ in range(1440):
        sim.step()
        for r in sim.robots:
            if r.activity == "blocked" and r.state.value != "dig":
                assert r.held > r.cells_moved


def test_robots_that_meet_head_on_sort_it_out_within_the_minute():
    """Two haulers nose to nose in a one-lane drift squeeze past in seconds. The old shortcut skipped the rest of
    the minute as soon as nobody moved, so the same squeeze took minutes."""
    minutes = {}
    for fix in (False, True):
        sim = colony(8, seed=1, keep_trying=fix)
        m, row = sim.mine, sim.mine.mid
        m.tunnel[row, 3:40] = True
        m.tunnel[row + 1, 20:40] = False
        sim._refresh_paths()
        a, b = [r for r in sim.robots if r.role == "hauler"][:2]
        a.pos, b.pos = (row, 30), (row, 31)
        from sim.robot import State
        a.go(State.TRAVEL, [(row, c) for c in range(31, 39)])
        b.go(State.TRAVEL, [(row, c) for c in range(30, 20, -1)])
        for minute in range(1, 10):
            for r in (a, b):
                r.wants_move = bool(r.path)
            sim._move_fast()
            if not a.path and not b.path:
                break
        minutes[fix] = minute
    assert minutes[True] == 1 and minutes[False] > 1


# ------------------------------------------------- one controller, or nobody in charge, when radio is jammed
def _some_steps(n=8, ticks=900, **over):
    sim = colony(n, ticks=ticks, **over)
    sim.run()
    return sim


@pytest.mark.parametrize("share", [0.0, 0.25, 0.5, 1.0])
def test_jamming_covers_the_share_of_the_shift_it_says(share):
    sim = colony(8, seed=1, ticks=4800, comms="swarm", jam_share=share)
    assert np.mean([sim.jammed_at(t) for t in range(1, 4801)]) == pytest.approx(share)


def test_while_jammed_robots_talk_only_when_they_almost_touch():
    sim = colony(8, seed=1, comms="swarm", jam_share=1.0)
    sim.step()
    row, k = sim.mine.mid, sim.knowledge
    a, b = sim.robots[0], sim.robots[1]
    for r in sim.robots[2:]:
        r.pos = sim.mine.entrance
    a.pos, b.pos = (row, 6), (row, 10)              # 2 m apart in a clear drift
    k.exchange(end_of_tick=True)
    assert not any(a.id in g and b.id in g for g in k.groups)
    b.pos = (row, 8)                                # 1 m apart
    k.exchange(end_of_tick=True)
    assert any(a.id in g and b.id in g for g in k.groups)


def test_a_cut_off_robot_gets_no_orders_and_comes_back_for_them():
    sim = colony(8, seed=1, comms="boss", jam_share=1.0)
    digger = next(r for r in sim.robots if r.role == "digger")
    digger.pos = (sim.mine.mid, 9)
    sim.knowledge.exchange(end_of_tick=True)
    assert not digger.in_contact
    sim.swarm.assign(digger)
    assert digger.target_face is None and digger.path[-1] == sim.mine.entrance
    digger.pos = sim.mine.entrance                  # back at base it can hear the controller again
    sim.knowledge.exchange(end_of_tick=True)
    sim.swarm.assign(digger)
    assert digger.target_face is not None


def test_the_controller_reaches_robots_down_the_drift_when_radio_works():
    sim = colony(8, seed=1, comms="boss")
    digger = next(r for r in sim.robots if r.role == "digger")
    digger.pos = (sim.mine.mid, 9)
    sim.knowledge.exchange(end_of_tick=True)
    assert digger.in_contact
    sim.swarm.assign(digger)
    assert digger.target_face is not None


def test_a_cut_off_robot_keeps_the_last_map_the_controller_sent():
    sim = colony(8, seed=1, comms="boss", jam_share=1.0, boss_jobs_ahead=4)
    know = sim.knowledge
    away, home = [r for r in sim.robots if r.role == "scout"]
    know.exchange(end_of_tick=True)
    know.map_of(away)
    away.pos = (sim.mine.mid, 9)
    know.exchange(end_of_tick=True)
    before = know.map_of(away).grade.mean.copy()
    for _ in range(3):                              # the scout at the base reports rich rock to the controller
        know.take(home, sim.sensing._store, (20, 20, 2.0, GAMMA, home.id, 0.05, None))
    sim.tick += 60
    know.exchange(end_of_tick=True)
    assert know.map_of(home).grade.mean[20, 20] > before[20, 20] + 0.2
    assert np.array_equal(know.map_of(away).grade.mean, before)
    away.pos = sim.mine.entrance
    know.exchange(end_of_tick=True)
    assert know.map_of(away) is know.map_of(home)   # back in touch: the live map again


def test_a_job_list_lasts_for_as_many_jobs_as_the_controller_handed_out():
    sim = colony(8, seed=1, comms="boss", jam_share=1.0, boss_jobs_ahead=2)
    digger = next(r for r in sim.robots if r.role == "digger")
    sim.knowledge.exchange(end_of_tick=True)        # at the base: gets its list
    digger.pos = (sim.mine.mid, 9)
    sim.knowledge.exchange(end_of_tick=True)
    got = []
    for _ in range(3):
        digger.target_face = None
        sim.swarm.assign(digger)
        got.append(digger.target_face is not None)
    assert got == [True, True, False]               # two more jobs while cut off, then back for a new list


@pytest.mark.parametrize("comms,share", [("boss", 0.0), ("boss", 0.5), ("swarm", 0.5)])
def test_jammed_runs_repeat_and_no_rock_goes_missing(comms, share):
    a, b = (_some_steps(seed=5, comms=comms, jam_share=share) for _ in range(2))
    assert a.kpi.summary(a) == b.kpi.summary(b)
    left = sum(lot[3] for lots in a.mine.muck.values() for lot in lots) + sum(r.load_t for r in a.robots)
    dug = a.cells_dug * a.cfg.cell_tonnes + a.fill_dilution_t
    assert np.isclose(dug, a.leach.ore_t + a.leach.waste_t + a.waste_fill_t + left)


# ------------------------------------------------- idle scouts lend a hand
@pytest.mark.parametrize("comms", ["portal", "swarm"])
def test_a_scout_with_no_hole_to_drill_carries_rock_if_told_to_help(comms):
    for helps in (False, True):
        sim = colony(8, seed=1, comms=comms, scouts_haul=helps)
        scout = next(r for r in sim.robots if r.role == "scout")
        sim.swarm.choose_probe = lambda robot: None
        row = sim.mine.mid
        sim.mine.muck[(row, 8)] = [[(row, 8), 1.0, 0.8, 0.5, 1.0, 0.1]]
        scout.pos = (row, 5)
        if sim.knowledge is not None:
            sim.knowledge.exchange(end_of_tick=True)
        sim.swarm.assign(scout)
        assert (scout.fetch == (row, 8)) == helps


@pytest.mark.parametrize("comms", ["portal", "swarm"])
def test_haulers_leave_a_crowded_pile_alone(comms):
    for limit, goes in ((0, True), (2, False), (3, True)):
        sim = colony(8, seed=1, comms=comms, max_at_pile=limit)
        row = sim.mine.mid
        pile = (row, 8)
        sim.mine.muck[pile] = [[pile, 1.0, 0.8, 0.5, 1.0, 0.1]]
        haulers = [r for r in sim.robots if r.role == "hauler"]
        for i, h in enumerate(haulers):
            h.pos = (row, 4 + i)
        for h in haulers[1:3]:                      # two are already on their way
            h.claim = (pile, 0.1)
            sim.swarm.claims[pile] = sim.swarm.claims.get(pile, 0.0) + 0.1
        if sim.knowledge is not None:
            sim.knowledge.exchange(end_of_tick=True)
        assert (sim.swarm._choose_pile(haulers[0]) is not None) == goes


def test_sharing_the_map_work_changes_nothing():
    rng = np.random.default_rng(3)
    memo, maps = {}, []
    for reuse in (None, memo, memo):
        gp = GPBelief((20, 30), 0.3, 0.4, 2.5)
        r = np.random.default_rng(3)
        gp.add(r.integers(0, 20, 40), r.integers(0, 30, 40), r.random(40), 0.1)
        gp.refit(reuse)
        maps.append(gp)
    assert len(memo) == 1
    assert all(np.array_equal(maps[0].mean, m.mean) and np.array_equal(maps[0].std, m.std) for m in maps[1:])
    maps[1].mean[0, 0] = 99.0                                       # one robot's copy is its own
    assert maps[2].mean[0, 0] != 99.0
    maps[2].add([5], [5], [rng.random()], 0.1)
    maps[2].refit(memo)
    assert len(memo) == 2 and not np.array_equal(maps[2].mean, maps[0].mean)
