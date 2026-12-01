"""Invariants the simulation must always satisfy. Run: venv/bin/python -m pytest tests/"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sim.belief import GPBelief  # noqa: E402
from sim.config import SimConfig  # noqa: E402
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
    assert leach.ore_t + leach.waste_t + piles + buckets == pytest.approx(sim.cells_dug * cfg.cell_tonnes)
    assert all(r.state.value != "stranded" for r in sim.robots)
    assert sim.leach.ore_t + sim.leach.waste_t > 0          # haul trips (incl. the surface leg) complete


def test_rock_field_is_tied_to_the_veins_and_keeps_the_same_mine():
    real = Simulation(SimConfig.realistic(seed=42, ticks=1), record_frames=False).mine
    classic = Simulation(SimConfig(seed=42, ticks=1), record_frames=False).mine
    assert np.array_equal(real.grade, classic.grade)              # same geology in both presets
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
