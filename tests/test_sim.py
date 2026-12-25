"""Invariants the simulation must always satisfy. Run: venv/bin/python -m pytest tests/"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sim.belief import GPBelief  # noqa: E402
from sim.config import KIND_WORLD, SimConfig  # noqa: E402
from sim.pheromones import BeaconNetwork  # noqa: E402
from sim.processing import kinetic_fraction  # noqa: E402
from sim.simulation import Simulation  # noqa: E402

SHORT = dict(ticks=400)


def test_same_seed_same_result():
    a = Simulation(SimConfig(seed=11, **SHORT), record_frames=False).run()
    b = Simulation(SimConfig(seed=11, **SHORT), record_frames=False).run()
    assert json.dumps(a, sort_keys=True, default=float) == json.dumps(b, sort_keys=True, default=float)


def test_different_seed_different_mine():
    a = Simulation(SimConfig(seed=1, **SHORT), record_frames=False)
    b = Simulation(SimConfig(seed=2, **SHORT), record_frames=False)
    assert not np.allclose(a.mine.grade, b.mine.grade)


@pytest.mark.parametrize("seed", [3, 42])
def test_one_robot_per_tunnel_cell_and_battery_bounds(seed):
    sim = Simulation(SimConfig(seed=seed, **SHORT), record_frames=False)
    for _ in range(sim.cfg.ticks):
        sim.step()
        cells = [r.pos for r in sim.robots if not sim.mine.is_yard(r.pos)]
        assert len(cells) == len(set(cells)), f"collision at tick {sim.tick}"
        for r in sim.robots:
            assert 0.0 <= r.battery <= 100.0
            assert sim.mine.tunnel[r.pos], "robot inside solid rock"
    assert all(r.state.value != "stranded" for r in sim.robots)


def test_mass_balance_closes():
    sim = Simulation(SimConfig(seed=5, **SHORT), record_frames=False)
    sim.run()
    cfg, leach = sim.cfg, sim.leach
    in_buckets = sum(len(r.cargo) for r in sim.robots) * cfg.cell_tonnes
    dug_t = sim.cells_dug * cfg.cell_tonnes
    assert leach.ore_t + leach.waste_t + in_buckets == pytest.approx(dug_t)
    assert 0 <= leach.recovered_kg <= leach.metal_fed_kg


def test_gp_recovers_a_known_field():
    rng = np.random.default_rng(0)
    rr, cc = np.indices((30, 30))
    truth = 0.5 + 0.4 * np.sin(rr / 5.0) * np.cos(cc / 6.0)
    gp = GPBelief(truth.shape, prior_mean=0.5, signal_std=0.4, length_scale=3.0)
    pts = rng.integers(0, 30, size=(250, 2))
    gp.add(pts[:, 0], pts[:, 1], truth[pts[:, 0], pts[:, 1]] + rng.normal(0, 0.05, 250), 0.05)
    gp.refit()
    rmse = np.sqrt(((gp.mean - truth) ** 2).mean())
    assert rmse < 0.08
    # uncertainty is lower where we measured than far away from every reading
    far = GPBelief((30, 30), 0.5, 0.4, 3.0)
    assert gp.std.mean() < far.std.mean()


def test_pheromone_evaporates_and_gossips():
    cfg = SimConfig()
    net = BeaconNetwork(cfg, (20, 20))
    net.maybe_drop((10, 5), 0)
    net.maybe_drop((10, 5 + int(cfg.beacon_spacing) + 1), 0)
    net.deposit((10, 5), 1.0, 0)
    assert net.read((10, 5), 0) == pytest.approx(1.0)
    later = net.read((10, 5), int(cfg.pheromone_tau))
    assert later == pytest.approx(np.exp(-1), rel=1e-6)
    net.gossip(10)
    assert net.current(10)[1] > 0          # the neighbour picked some up


def test_leach_kinetics_behave():
    assert 0 < kinetic_fraction(35, 1.8, 24) < 1
    assert kinetic_fraction(50, 1.8, 24) > kinetic_fraction(25, 1.8, 24)   # Arrhenius: hotter is faster
    assert kinetic_fraction(35, 1.8, 24) > kinetic_fraction(35, 3.5, 24)   # pH away from optimum is slower


# ------------------------------------------------------------------ classic stays reproducible
CLASSIC_SEED42_400_SHA256 = "2a563d112dfcd49619769effdfab6da4a47bb8156dfc79f5ea5b5cebdf6e0530"


def test_classic_preset_is_unchanged():
    """The realism pass must never move the classic model: same seed, same summary as the published runs."""
    import hashlib
    cfg = SimConfig(seed=42, ticks=400)
    assert cfg.preset == "classic" and cfg.payload_t == 0.0 and cfg.cells_per_tick == 1
    s = Simulation(cfg, record_frames=False).run()
    digest = hashlib.sha256(json.dumps(s, sort_keys=True, default=float).encode()).hexdigest()
    assert digest == CLASSIC_SEED42_400_SHA256


# ------------------------------------------------------------------ realistic preset
REAL_SHORT = dict(ticks=300)


def test_realistic_preset_is_deterministic():
    a = Simulation(SimConfig.realistic(seed=11, **REAL_SHORT), record_frames=False).run()
    b = Simulation(SimConfig.realistic(seed=11, **REAL_SHORT), record_frames=False).run()
    assert json.dumps(a, sort_keys=True, default=float) == json.dumps(b, sort_keys=True, default=float)


@pytest.mark.parametrize("seed", [3, 42])
def test_realistic_invariants_and_mass_balance(seed):
    sim = Simulation(SimConfig.realistic(seed=seed, **REAL_SHORT), record_frames=False)
    cfg = sim.cfg
    for _ in range(cfg.ticks):
        sim.step()
        cells = [r.pos for r in sim.robots if not sim.mine.is_yard(r.pos)]
        assert len(cells) == len(set(cells)), f"collision at tick {sim.tick}"
        for r in sim.robots:
            assert 0.0 <= r.battery <= 100.0
            assert sim.mine.tunnel[r.pos]
            assert r.load_t <= cfg.payload_t + 1e-9
    leach = sim.leach
    piles = sum(sim.muck_at(c) for c in sim.mine.muck)
    buckets = sum(r.load_t for r in sim.robots)
    out = leach.ore_t + leach.waste_t + piles + buckets + sim.waste_fill_t
    assert out == pytest.approx(sim.cells_dug * cfg.cell_tonnes + sim.fill_dilution_t)
    assert all(r.state.value != "stranded" for r in sim.robots)
    assert sim.leach.ore_t + sim.leach.waste_t > 0          # haul trips (incl. the surface leg) complete


def test_rock_field_is_tied_to_the_veins_and_keeps_the_same_mine():
    real = Simulation(SimConfig.realistic(seed=42, ticks=1, **KIND_WORLD), record_frames=False).mine
    classic = Simulation(SimConfig(seed=42, ticks=1), record_frames=False).mine
    assert np.array_equal(real.grade, classic.grade)              # same geology in both presets (kind world)
    ore = real.grade >= 0.30
    assert np.median(real.ucs[ore]) < np.median(real.ucs[~ore])  # veins + altered margins are softer
    fin = np.isfinite(real.dig_need)
    assert (~fin).any() and fin.mean() > 0.6                      # some rock too strong to cut, most cuttable
    assert np.all(real.dig_need[~fin] == np.inf) and np.all(real.ucs[~fin] > 200)
    # the dig curve passes through the scale-sheet anchors
    ticks, kwh = real._dig_curves(np.array([35.0, 100.0, 175.0]))
    assert ticks.tolist() == [3.0, 20.0, 120.0] and np.allclose(kwh, [0.75, 5.0, 8.75])


@pytest.mark.parametrize("mode", ["hybrid", "battery", "battery_2030"])
def test_roles_and_power_modes(mode):
    cfg = SimConfig.realistic(seed=7, power_mode=mode, ticks=600)
    sim = Simulation(cfg, record_frames=False)
    roles = [r.role for r in sim.robots]
    assert roles.count("digger") == cfg.n_diggers and roles.count("scout") == 2 and roles.count("hauler") == 4
    for _ in range(cfg.ticks):
        sim.step()
        for r in sim.robots:
            if r.tethered:      # cable power: never charges, battery untouched
                assert r.state.value not in ("charge", "queue", "to_charge") and r.battery == 100.0
            if r.role == "hauler":
                assert r.state.value != "dig"
            else:
                assert not r.cargo                 # diggers and scouts leave their muck for haulers
        for cell, claimed in sim.swarm.claims.items():
            assert claimed <= sim.muck_at(cell) + 1e-9
    assert all(r.tethered == (mode == "hybrid" and r.role == "digger") for r in sim.robots)
    if mode == "battery_2030":
        assert cfg.battery_kwh == pytest.approx(5.0)


# ------------------------------------------------------------------ ground control (step 4)
from sim.mine_map import FILL_CEMENT, FILL_NONE, FILL_PENDING, FILL_WASTE, _box_sums  # noqa: E402
from sim.pathfinding import UNREACHABLE, bfs_distances  # noqa: E402
from scipy.ndimage import minimum_filter  # noqa: E402


def _span_violations(mine):
    """All-open k x k squares of roof wider than the weakest rock in them allows."""
    closed = (~mine.open_roof()).astype(np.int64)
    bad = []
    for k in range(2, int(mine.span_cells.max()) + 3):
        open_sq = _box_sums(closed, k) == 0
        wmin = minimum_filter(mine.span_cells, size=k, mode="nearest")[k // 2:k // 2 + open_sq.shape[0],
                                                                      k // 2:k // 2 + open_sq.shape[1]]
        bad += [(k, r, c) for r, c in zip(*np.nonzero(open_sq & (k > wmin)))]
    return bad


def test_span_check_on_a_toy_drift():
    sim = Simulation(SimConfig.realistic(seed=42, ticks=1), record_frames=False)
    m = sim.mine
    m.tunnel[:] = False
    m.tunnel[m.yard] = True
    m.tunnel[10:13, 20:30] = True                      # a drift 3 cells (1.5 m) wide ...
    m.tunnel[13, 22:25] = True                         # ... with a 3-cell notch cut into one wall
    faces = m.faces()
    m.span_cells[:] = 3
    blocked = m.span_blocked(faces)
    assert blocked[13, 25] and blocked[13, 21]         # either would open a 4 x 4 (2 m) roof
    assert not blocked[11, 30] and not blocked[9, 25]  # advancing, or a single notch, is fine
    m.span_cells[:] = 4
    assert not m.span_blocked(faces)[13, 25]
    m.span_cells[10, 25] = 3                           # weak rock anywhere under that roof: the weakest rules
    assert m.span_blocked(faces)[13, 25]
    # sealing the dead-end tip keeps the network whole; sealing a 1-wide corridor would cut it
    m.tunnel[:] = False
    m.tunnel[11, 20:30] = True
    assert m.closing_keeps_connected((11, 29)) and not m.closing_keeps_connected((11, 25))


@pytest.mark.parametrize("mode", ["none", "waste", "cemented_waste"])
def test_ground_control_invariants(mode):
    sim = Simulation(SimConfig.realistic(seed=42, backfill=mode, ticks=1500), record_frames=False)
    cfg, m = sim.cfg, sim.mine
    for _ in range(cfg.ticks):
        sim.step()
        for r in sim.robots:
            assert m.tunnel[r.pos] and m.fill_state[r.pos] == FILL_NONE, "robot inside fill"
        for cell, claimed in sim.swarm.fill_claims.items():
            assert m.fill_state[cell] == FILL_PENDING and m.fill_t[cell] + claimed <= sim.fill_cap_t + 1e-9
        if sim.tick % 100 == 0:
            assert not _span_violations(m), f"roof wider than the rock allows at tick {sim.tick}"
            dist, _ = bfs_distances(m.tunnel, m.entrance)
            assert (dist[m.tunnel] < UNREACHABLE).all(), "backfill cut off part of the workings"
    filled = m.fill_state
    if mode == "none":
        assert (filled == FILL_NONE).all()
    else:
        assert ((filled == FILL_WASTE) | (filled == FILL_PENDING)).any()
    if mode != "cemented_waste":
        assert not (filled == FILL_CEMENT).any() and not sim.paste_queue
    # waste fill is never exposed; cemented fill only after it cures
    for r, c in zip(*np.nonzero(m.dug_tick >= 0)):
        for n in m.neighbors((r, c)):
            dug, placed = m.dug_tick[r, c], m.filled_tick[n]
            if filled[n] == FILL_CEMENT:
                assert dug < placed or dug >= m.cure_until[n]
            if filled[n] == FILL_WASTE:
                assert dug < placed
    s = sim.kpi.summary(sim)["ground_control"]
    assert s["max_open_span_m"] <= cfg.span_curve_m[-1]
    piles = sum(sim.muck_at(c) for c in m.muck)
    buckets = sum(r.load_t for r in sim.robots)
    out = sim.leach.ore_t + sim.leach.waste_t + piles + buckets + sim.waste_fill_t
    assert out == pytest.approx(sim.cells_dug * cfg.cell_tonnes + sim.fill_dilution_t)


@pytest.mark.parametrize("seed", [2, 3])
def test_realistic_swarm_makes_progress_on_other_mines(seed):
    """Regression: diggers must develop toward ore that isn't next to the portal (seed 2), and robots
    must never lock up in a ring in the two-lane access drift (seed 3 did at tick ~250). The stalls were
    found on these kind-world mines, so the test keeps them."""
    sim = Simulation(SimConfig.realistic(seed=seed, ticks=1200, **KIND_WORLD), record_frames=False)
    out = sim.run()
    assert out["cells_dug"] >= 40          # the stalls this guards against dug 7-28 cells by now
    assert out["role_time_split_pct"]["digger"]["dig"] > 50
    assert out["role_time_split_pct"]["hauler"].get("blocked", 0) < 50


# ------------------------------------------------------------------ sensing and grade control (step 5)
from sim.mine_map import dilate4  # noqa: E402
from sim.processing import LeachColumn  # noqa: E402
from sim.sensing import GAMMA, LAB, XRF  # noqa: E402


def test_surface_sensors_never_see_through_rock_and_labs_wait():
    cfg = SimConfig.realistic(seed=42, ticks=900, lab_delay_ticks=300)
    sim = Simulation(cfg, record_frames=False)
    sim.run()
    s, m = sim.sensing, sim.mine
    kind, rows, cols = np.array(s.kind), np.array(s.rows), np.array(s.cols)
    ever_open = m.tunnel | (m.fill_state != 0)
    surface = (kind == XRF) | (kind == GAMMA)
    assert surface.any() and dilate4(ever_open)[rows[surface], cols[surface]].all()
    assert (kind == 3).any()                                   # scouts drilled probe holes
    due = int(((m.dug_tick >= 0) & (m.dug_tick <= sim.tick - cfg.lab_delay_ticks)).sum())
    assert len(s.lab_value) == due and (kind == LAB).sum() == due   # every lab result, and only when due


def test_calibration_learns_a_badly_calibrated_xrf():
    cfg = SimConfig.realistic(seed=42, ticks=1500, xrf_robot_bias_sd=0.3, lab_delay_ticks=60)
    sim = Simulation(cfg, record_frames=False)
    sim.run()
    err = sim.sensing.calibration_error(sim.robots)
    assert err["lab_pairs"] > 50 and err["now_pct"] < 0.5 * err["before_lab_pct"]


def test_loads_are_routed_on_measured_grade():
    cfg = SimConfig.realistic()
    col = LeachColumn(cfg, np.random.default_rng(0))
    ore_lot = ((5, 5), 1.2, 0.8, 0.1, 1.2, 0.1)
    col.receive([ore_lot], 0, measured=0.1)                    # rich rock, but measured as waste
    assert col.waste_t == pytest.approx(0.1) and col.ore_lost_t == pytest.approx(0.1) and col.ore_t == 0
    col.receive([((6, 6), 0.1, 0.8, 0.1, 0.1, 0.1)], 0, measured=0.5)   # waste measured as ore
    assert col.ore_t == pytest.approx(0.1) and col.feed_waste_grade_t == pytest.approx(0.1)
    summary = Simulation(SimConfig.realistic(seed=3, ticks=600), record_frames=False).run()["sensing"]
    assert 0 <= summary["loads_misrouted_pct"] <= 100 and 0 <= summary["ore_loss_pct"] <= 100


# --- realism step 6: radio along the tunnels --------------------------------------------------
def _toy_mine(radio="tunnel", **overrides):
    sim = Simulation(SimConfig.realistic(seed=42, ticks=1, radio=radio, **overrides), record_frames=False)
    m = sim.mine
    m.tunnel[:] = False
    m.tunnel[m.yard] = True
    return sim, m


def test_radio_follows_drifts_dies_at_corners_and_in_rock():
    sim, m = _toy_mine()
    radio = sim.beacons.radio
    m.tunnel[5, 3:58] = True                               # a long straight drift
    assert radio.linked([(5, 5)], [(5, 5 + 34)])[0]        # 17 m along a clear drift: yes
    assert not radio.linked([(5, 5)], [(5, 5 + 36)])[0]    # 18 m: no
    m.tunnel[5:30, 40] = True                              # a side drift at a right angle
    assert radio.linked([(5, 38)], [(7, 40)])[0]           # 1 m either side of the corner: yes
    assert not radio.linked([(5, 37)], [(8, 40)])[0]       # further round the bend: no
    m.tunnel[20, 3:38] = True                              # two parallel drifts ...
    m.tunnel[22, 3:38] = True                              # ... behind one cell (0.5 m) of rock
    m.tunnel[25, 3:38] = True                              # ... and behind two cells (1 m)
    assert radio.linked([(20, 10)], [(22, 10)])[0]         # 0.5 m of rock, straight across: yes
    assert not radio.linked([(20, 10)], [(22, 20)])[0]     # at a slant the rock is thicker: no
    assert not radio.linked([(22, 10)], [(25, 10)])[0]     # 1 m of rock: never


def test_pheromones_do_not_leak_through_rock():
    for radio, leaks in (("classic", True), ("tunnel", False)):
        sim, m = _toy_mine(radio)
        m.tunnel[10, 5:30] = True
        m.tunnel[13, 5:30] = True                          # parallel drift behind 1 m of rock
        b = sim.beacons                                    # one beacon in each drift
        b.pos, b.strength, b.t_written = np.array([[10.0, 15.0], [13.0, 15.0]]), np.array([2.0, 0.0]), np.zeros(2)
        b.route = np.zeros(2, dtype=bool)
        b._map_cache = (None, None)
        assert (b.field(0)[13, 15] > 0) == leaks           # smell across the rock
        b.gossip(0)
        assert (b.strength[1] > 0) == leaks                # gossip across the rock
        assert b.field(0)[10, 16] > 0 and b.field(0)[9, 15] > 0   # along its own drift, and its faces


def test_beacon_chain_keeps_robots_in_contact_with_the_portal():
    sim = Simulation(SimConfig.realistic(seed=42, ticks=1440), record_frames=False)
    sim.run()
    c = sim.kpi.summary(sim)["comms"]
    assert c["beacons_now"] >= 5
    assert c["robot_time_in_contact_pct"] >= 95 and c["beacons_with_route_pct"] >= 90
    sim.beacons.update_routes()
    assert sim.beacons.route.mean() >= 0.9


# --- realism step 7: the map lives at the portal --------------------------------------------
def test_out_of_contact_robots_hold_readings_and_use_their_last_map():
    sim = Simulation(SimConfig.realistic(seed=42, ticks=1), record_frames=False)
    assert sim.portal_comms
    r = sim.robots[0]
    got = []
    r.in_contact = False
    sim.report(r, got.append, "reading")                   # out of contact: held, not delivered
    assert got == [] and len(r.outbox) == 1 and sim.readings_held == 1
    r.pos = sim.mine.entrance                               # back at the portal: uploaded
    sim._update_contact()
    assert got == ["reading"] and r.outbox == [] and r.in_contact and r.view is None
    m = sim.mine                                            # a pocket no radio can reach
    m.tunnel[5, 50] = True
    r.pos = (5, 50)
    sim._update_contact()
    assert not r.in_contact and r.view is not None
    old = r.view["mean"]
    sim._refit()                                            # the portal's map moves on ...
    assert r.view["mean"] is old                            # ... the robot keeps its copy


def test_trail_smell_cannot_open_a_waste_face_on_its_own():
    """Step 7: beside a strong trail, a digger takes the face the map rates as ore, not the smelly waste face."""
    for opens in (True, False):
        sim, m = _toy_mine(pheromone_opens_faces=opens)
        row = m.entrance[0]
        m.tunnel[row, m.entrance[1]:40] = True             # one drift out from the portal
        b = sim.beacons                                    # a strong trail around column 20
        b.pos, b.strength, b.t_written = np.array([[row, 20.0]]), np.array([2.0]), np.zeros(1)
        b.route = np.ones(1, dtype=bool)
        b._map_cache = (None, None)
        sim._refresh_paths()
        ore_face = (row + 1, 30)                           # the only face the map rates above cut-off
        sim.swarm.value_maps = {k: np.zeros(m.grade.shape) for k in ("scout", "forager", "scout_grade", "forager_grade")}
        for k in ("forager", "forager_grade"):
            sim.swarm.value_maps[k][ore_face] = 0.6
        sim.expected_dig_ticks = np.full(m.grade.shape, 20.0)
        digger = next(r for r in sim.robots if r.role == "digger")
        digger.pos = (row, 25)
        face, _ = sim.swarm.choose_face(digger)
        assert b.field(0)[face] > 0 or face == ore_face
        if opens:       # classic rule: smell alone lifts a zero-grade face beside the trail over the ore face
            assert face != ore_face and sim.swarm.value_maps["forager"][face] == 0
        else:           # step 7: smell only ranks faces the map already rates worth digging
            assert face == ore_face


def test_ideal_comms_is_the_same_swarm_as_portal_comms_in_full_contact():
    a = Simulation(SimConfig.realistic(seed=1, ticks=300, comms="ideal"), record_frames=False).run()
    b = Simulation(SimConfig.realistic(seed=1, ticks=300), record_frames=False).run()
    if b["comms"]["readings_held_in_blackouts"] == 0 and b["comms"]["decisions_on_an_old_map"] == 0:
        a.pop("comms"); b.pop("comms")
        assert a == b


# --- realism step 8: honest exploration --------------------------------------------------------
from sim.sensing import PROBE  # noqa: E402


def test_rough_geology_is_seeded_and_leaves_smooth_mines_alone():
    smooth = Simulation(SimConfig.realistic(seed=42, ticks=1, **KIND_WORLD), record_frames=False).mine
    rough = [Simulation(SimConfig.realistic(seed=42, ticks=1), record_frames=False).mine   # step 9: rough by default
             for _ in range(2)]
    assert np.array_equal(rough[0].grade, rough[1].grade)            # same seed, same rough mine
    assert len(rough[0].faults) == SimConfig.realistic().n_faults
    assert not np.array_equal(smooth.grade, rough[0].grade)
    assert rough[0].ore_mask().sum() < smooth.ore_mask().sum()        # barren gaps and pinches cost ore
    assert all("mapped" in v for v in rough[0].veins)                  # the pre-fault trace a geologist would draw


def test_lab_probes_reach_the_map_only_after_the_lab_delay():
    sim = Simulation(SimConfig.realistic(seed=42, ticks=900, probe_assay="lab", lab_delay_ticks=300),
                     record_frames=False)
    s = sim.sensing
    while sim.tick < 300:
        sim.step()
    assert s.probe_cells > 0 and (np.array(s.kind) == PROBE).sum() == 0    # holes drilled, nothing back yet
    while sim.tick < 900:
        sim.step()
    assert (np.array(s.kind) == PROBE).sum() > 0


def test_pxrf_scouts_each_read_off_by_their_own_factor():
    sim = Simulation(SimConfig.realistic(seed=42, ticks=600, probe_assay="pxrf"), record_frames=False)
    sim.run()
    offs = np.array(list(sim.sensing.chip_offset.values()))
    assert len(set(np.round(offs, 6))) == len(offs) and np.abs(offs).max() > 0
    assert (np.array(sim.sensing.kind) == PROBE).sum() > 0


def test_surface_holes_are_in_the_map_from_day_one():
    cfg = SimConfig.realistic(seed=42, ticks=1, geology="rough", vein_near_portal=False, surface_hole_spacing_m=15.0)
    a, b = (Simulation(cfg, record_frames=False) for _ in range(2))
    assert a.surface_holes and a.surface_holes == b.surface_holes
    s = a.sensing
    labs = {(r, c) for r, c, k in zip(s.rows, s.cols, s.kind) if k == LAB}
    assert set(a.surface_holes) <= labs and a.tick == 0


# --- realism step 9: the honest world is the default -------------------------------------------
def test_realistic_default_is_the_honest_world_and_kind_world_restores_step_7():
    d = SimConfig.realistic()
    assert (d.geology, d.vein_near_portal, d.probe_assay, d.noise_floor_grade) == ("rough", False, "pxrf", 0.15)
    k = SimConfig.realistic(**KIND_WORLD)
    assert all(getattr(k, f) == getattr(SimConfig(), f) for f in KIND_WORLD)   # the old defaults, field by field
    # step 8's "rough geology, pXRF, map not biased low" setup is exactly the new default
    step8 = SimConfig.realistic(**{**KIND_WORLD, "geology": "rough", "vein_near_portal": False,
                                   "probe_assay": "pxrf", "noise_floor_grade": 0.15})
    assert step8 == d


# --- step 10: head-on traffic ------------------------------------------------------------------
@pytest.mark.parametrize("fix", [False, True])
def test_diggers_rerouting_cables_do_not_block_a_drift_forever(fix):
    """Two tethered diggers meet in a one-lane drift, each re-routing its cable whenever it sets off again."""
    from sim.robot import State
    sim, m = _toy_mine(swap_relocating=fix)
    row = m.entrance[0]
    m.tunnel[row, m.entrance[1]:40] = True
    sim._refresh_paths()
    a, b = [r for r in sim.robots if r.role == "digger"][:2]
    a.pos, b.pos = (row, 20), (row, 21)
    goals = {a: 35, b: 5}

    def set_off(r):                                        # as assign() does for a long move
        step = 1 if goals[r] > r.pos[1] else -1
        r.go(State.TRAVEL, [(row, c) for c in range(r.pos[1] + step, goals[r] + step, step)])
        r.relocate = sim.cfg.tether_relocate_ticks

    set_off(a)
    a.relocate = 0                                         # out of step: one waits while the other re-routes
    set_off(b)
    for _ in range(200):
        for r in (a, b):
            r.moved = False
            if r.state == State.IDLE and r.pos[1] != goals[r]:
                set_off(r)
            r.wants_move = r.state == State.TRAVEL and r.relocate == 0 and bool(r.path)
            r.relocate = max(r.relocate - 1, 0)
        sim.swarm.move_all()
    assert (a.pos[1] > b.pos[1]) == fix                    # past each other only with the fix


# --- step 11: robots that have to work out where they are ----------------------------------------
def test_kalman_gain_is_the_whiteboard_formula():
    """One axis, one range: new doubt must be (1 - K) P with K = P / (P + R)."""
    sim, m = _toy_mine(localization="beacons", drift_pct=0.0, range_sd_m=0.2)
    row, c0 = m.entrance
    m.tunnel[row, c0:40] = True
    r, loc = sim.robots[0], sim.loc
    sim.beacons.pos = np.zeros((0, 2))              # only the surveyed portal radio is left to range to
    r.pos = (row, c0 + 20)
    loc.err[0], loc.P[0] = (0.0, 0.5), np.diag([0.09, 0.09])
    loc.correct(r)
    k = 0.09 / (0.09 + 0.2 ** 2)
    assert np.isclose(loc.P[0][1, 1], (1 - k) * 0.09)       # along the drift: sharper
    assert np.isclose(loc.P[0][0, 0], 0.09)                 # across it: a range says nothing


def test_beacon_fixes_keep_robots_in_step_with_the_map():
    """Rough ground (10% drift): beacon fixes must cut the error, and each robot's own doubt must be fair."""
    out = {}
    for mode in ("dead_reckoning", "beacons"):
        sim = Simulation(SimConfig.realistic(seed=5, ticks=900, localization=mode, drift_pct=10.0), record_frames=False)
        sim.run()
        out[mode] = sim.loc.summary()
        assert out[mode]["within_95pct_ellipse_pct"] > 80
    assert out["beacons"]["error_vs_swarm_map_m"] < 0.6 * out["dead_reckoning"]["error_vs_swarm_map_m"], out


def test_lidar_and_beacons_fix_different_directions():
    """In a long straight drift lidar pins the robot between the walls, a beacon range pins it along them."""
    sim, m = _toy_mine(localization="fusion", drift_pct=0.0)
    row, c0 = m.entrance
    m.tunnel[row, c0:] = True
    r, loc = sim.robots[0], sim.loc
    loc.wall_err[row, c0:] = 0.0
    sim.beacons.pos = np.zeros((0, 2))
    r.pos = (row, c0 + 24)                          # both ends further off than the laser reaches
    loc.cfg.lidar_range_m = 5.0
    loc.beams = loc.beams[:, :50]                   # 5 m
    loc.err[0], loc.P[0] = (0.4, 0.4), np.diag([0.25, 0.25])
    loc.scan(r)
    assert loc.P[0][0, 0] < 0.02 and np.isclose(loc.P[0][1, 1], 0.25)       # across: known. along: no idea
    loc.correct(r)
    assert loc.P[0][1, 1] < 0.1                                              # the portal radio fills the gap
    # a dead end does tell it how far along it is
    m.tunnel[row, c0 + 27:] = False
    loc.P[0] = np.diag([0.25, 0.25])
    loc.scan(r)
    assert loc.P[0][1, 1] < 0.02


def test_lidar_beats_beacons_on_rough_ground():
    """These drifts are short and twisty, so lidar alone does well; adding beacons must not make it worse."""
    out = {}
    for mode in ("beacons", "lidar", "fusion"):
        sim = Simulation(SimConfig.realistic(seed=5, ticks=900, localization=mode, drift_pct=10.0), record_frames=False)
        sim.run()
        out[mode] = sim.loc.summary()
        assert out[mode]["within_95pct_ellipse_pct"] > 80, out
    err = {m: v["error_vs_swarm_map_m"] for m, v in out.items()}
    assert err["lidar"] < 0.5 * err["beacons"] and err["fusion"] < 1.2 * err["lidar"], err


def test_localization_run_is_repeatable():
    runs = [Simulation(SimConfig.realistic(seed=5, ticks=1000, localization="beacons"), record_frames=False).run()
            for _ in range(2)]
    assert runs[0] == runs[1]


@pytest.mark.parametrize("fix", [False, True])
def test_a_digger_rerouting_its_cable_does_not_lock_a_ring(fix):
    """Four robots in a 2 x 2 block, each waiting for the next one's cell; one is re-routing its cable."""
    from sim.robot import State
    sim, m = _toy_mine(resolve_cycles=True, ring_relocating=fix)
    ring = [(10, 30), (10, 31), (11, 31), (11, 30)]
    for c in ring:
        m.tunnel[c] = True
    robots = sim.robots[:4]
    for k, r in enumerate(robots):
        r.pos = ring[k]
        r.go(State.TRAVEL, [ring[(k + 1) % 4], ring[(k + 2) % 4]])
        r.wants_move, r.moved = True, False
    robots[0].relocate, robots[0].wants_move = 5, False
    sim.swarm.move_all()
    assert [r.pos for r in robots] == ([ring[(k + 1) % 4] for k in range(4)] if fix else ring)


# --- step 11: robots that only know what they saw or were told -------------------------------------
def _swarm_mine():
    """Two robots in a long straight drift, and two more round a corner, out of everyone's radio reach."""
    sim, m = _toy_mine(comms="swarm")
    row, c0 = m.entrance
    m.tunnel[row, c0:45] = True
    m.tunnel[2:row, 44] = True                      # a long side drift off the far end
    sim._refresh_paths()
    for r in sim.robots:
        r.pos = m.entrance
    return sim, m, row


def test_a_robot_does_not_know_what_nobody_told_it():
    sim, m, row = _swarm_mine()
    k, a, b = sim.knowledge, sim.robots[0], sim.robots[4]
    a.pos, b.pos = (3, 44), (row, 30)               # no line of sight between them, nor from a to the nest
    k.exchange(end_of_tick=True)
    sim.sensing._record(5, 45, 2.0, 0, a.id, 0.2, src=a)            # a rich reading only `a` has
    a.target_face = (5, 45)
    k.exchange(end_of_tick=True)
    i = len(sim.sensing.raw) - 1
    assert k.known["grade"][a.id, i] and not k.known["grade"][b.id, i] and not k.known["grade"][k.nest, i]
    assert (5, 45) not in sim.swarm._targets_of_others(b)
    a.pos = (row, 40)                               # it comes back round the corner: now they can talk
    k.exchange(end_of_tick=True)
    assert k.known["grade"][b.id, i]
    assert (5, 45) in sim.swarm._targets_of_others(b)
    assert not a.in_contact or k.known["grade"][k.nest, i]


def test_haulers_do_not_know_about_unseen_broken_rock():
    sim, m, row = _swarm_mine()
    k = sim.knowledge
    h = next(r for r in sim.robots if r.role == "hauler")
    m.muck[(4, 44)] = [[(4, 45), 1.0, 0.8, 0.5, 1.0, 0.1]]
    k.exchange(end_of_tick=True)
    assert sim.swarm._choose_pile(h) is None        # it's there, but nobody has told this hauler
    h.pos = (7, 44)
    k.exchange(end_of_tick=True)
    assert sim.swarm._choose_pile(h)[0] == (4, 44)  # now it can see it


def test_swarm_comms_runs_repeat_and_balance():
    runs = []
    for _ in range(2):
        sim = Simulation(SimConfig.realistic(seed=5, ticks=700, comms="swarm", localization="beacons",
                                             swap_relocating=True, ring_relocating=True), record_frames=False)
        runs.append(sim.run())
    assert runs[0] == runs[1]
    left = sum(lot[3] for lots in sim.mine.muck.values() for lot in lots) + sum(r.load_t for r in sim.robots)
    dug = sim.cells_dug * sim.cfg.cell_tonnes + sim.fill_dilution_t
    assert np.isclose(dug, sim.leach.ore_t + sim.leach.waste_t + sim.waste_fill_t + left)


# ---------------------------------------------------------------- step 12: is it worth digging further?
def _bet(ore=(), unknown=True, **over):
    """A bare 60 x 40 slice with one access drift, a map we write by hand, and the bet a digger would make."""
    from sim.search import best_drive
    cfg = SimConfig.realistic(seed=3, **over)
    mine = Simulation(cfg, record_frames=False).mine
    mean = np.full(mine.grade.shape, 0.05)
    std = np.full(mine.grade.shape, cfg.gp_signal_std if unknown else 0.05)
    for c in ore:
        mean[c], std[c] = 1.5, 0.05
    return best_drive(cfg, mine, mean, std, mine.faces()), mine


def test_the_bet_drives_to_ore_it_knows_and_stops_when_nothing_is_left():
    (_, _, _), mine = _bet()
    faces = np.argwhere(mine.faces())
    r, c = faces[np.argmax(faces[:, 1])]                     # the face furthest into the rock
    ore = [(r + i, c + 6 + j) for i in (-1, 0, 1) for j in (0, 1, 2)]
    (face, worth, waste), _ = _bet(ore=ore, unknown=False)
    assert face is not None and worth > 0 and 0 < waste <= 8
    (face, worth, _), _ = _bet(unknown=False)               # everything surveyed, all of it barren
    assert face is None and worth <= 0


def test_the_bet_gets_gloomier_as_ore_pays_for_less_waste():
    worths = [_bet(waste_per_ore=k)[0][1] for k in (0.0, 1.0, 3.0, 6.0)]
    assert worths == sorted(worths) and worths[0] <= 0 < worths[-1]
    assert _bet(ore_share_prior=0.0)[0][0] is None          # sure there is no ore: don't start


def test_bet_runs_repeat():
    cfg = dict(seed=5, ticks=900, weigh_the_bet=True)
    a, b = (Simulation(SimConfig.realistic(**cfg), record_frames=False).run() for _ in range(2))
    assert json.dumps(a, sort_keys=True, default=float) == json.dumps(b, sort_keys=True, default=float)


def test_in_a_barren_mine_the_bet_digs_less_and_a_sure_pessimist_never_starts():
    def dug(**over):
        sim = Simulation(SimConfig.realistic(seed=5, ticks=1440, **over), record_frames=False)
        sim.mine.grade[:] = 0.05
        sim.run()
        return sim.cells_dug
    assert 0 < dug(weigh_the_bet=True) < 0.75 * dug()
    assert dug(weigh_the_bet=True, ore_share_prior=0.0) == 0


# ---------------------------------------------------------------- step 13: a planned mine on the same rock
def _plan(ore, k, **kw):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from step13 import plan
    start = np.zeros_like(ore)
    start[10, :3] = True
    return plan(ore, start, k, **kw)


def test_plan_takes_the_shortest_way_and_keeps_its_width():
    ore = np.zeros((20, 30), dtype=bool)
    ore[10, 8:20] = True                            # a thin vein, 5 cells of waste away
    narrow, wide = _plan(ore, 1), _plan(ore, 3)
    assert (narrow & ore).sum() == (wide & ore).sum() == 12
    assert (narrow & ~ore).sum() == 5               # exactly the drive, nothing beside the vein
    assert (wide & ~ore).sum() >= 2 * 12            # three wide on a one-wide vein: two of waste for each of ore
    assert (wide[:, 10:18].sum(axis=0) >= 3).all()


def test_plan_leaves_ore_that_does_not_pay():
    ore = np.zeros((20, 30), dtype=bool)
    ore[10, 25] = True                              # one cell of ore behind 22 of waste
    assert not _plan(ore, 1).any()
    assert _plan(ore, 1, price=30.0).any()


def test_without_look_ahead_the_swarm_stops_shaving_barren_rock_beside_the_vein():
    waste = {}
    for ahead in (0.8, 0.0):
        cfg = SimConfig.realistic(seed=5, ticks=1000, swap_relocating=True, ring_relocating=True, weigh_the_bet=True,
                                  perfect_map=True, aim_at_ore=ahead == 0.0, lookahead_discount=ahead)
        sim = Simulation(cfg, record_frames=False)
        sim.run()
        dug, ore = sim.mine.dug_tick >= 0, sim.mine.ore_mask()
        assert (dug & ore).sum() > 20
        waste[ahead] = (dug & ~ore).sum() / (dug & ore).sum()
    assert waste[0.0] < 0.6 * waste[0.8]


def test_a_scout_that_cannot_afford_its_next_hole_tops_up():
    waiting = {}
    for tops_up in (False, True):
        cfg = SimConfig.realistic(seed=5, ticks=1000, weigh_the_bet=True, survey_first=True, lookahead_discount=0.0,
                                  aim_at_ore=True, probe_len_cells=16, scout_tops_up=tops_up)
        sim = Simulation(cfg, record_frames=False)
        n = 0
        for _ in range(cfg.ticks):
            sim.step()
            n += sum(r.role == "scout" and r.state.name == "IDLE" and r.battery < 90 for r in sim.robots)
        waiting[tops_up] = n
    assert waiting[True] < 0.5 * waiting[False]
