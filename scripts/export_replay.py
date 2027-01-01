"""Export one realistic run as a rich replay file for the Godot 3D view.

The Godot view never simulates anything: it replays this file. Python stays the single source of
truth, so the 3D view shows exactly the run the README reports (seed 42, one week, by default).

    venv/bin/python scripts/export_replay.py                         # godot/data/seed42_7d.json.gz
    venv/bin/python scripts/export_replay.py --seed 3 --days 14      # godot/data/seed3_14d.json.gz
    venv/bin/python scripts/export_replay.py --setup nogps           # the same mine with no GPS and no network

What it holds (cells are [row, col]; 1 cell = 0.5 m; 1 tick = 1 minute):
- static: the hidden grade, leachability and rock-strength fields, the portal, robots and their roles,
  when every cell was dug and filled (so the viewer can jump to any minute), probe holes
- per tick: every robot (cell, state, activity, battery, bucket fill and grade, off-map haul leg,
  the face it is working on),
  cells dug, muck piles that changed, beacons dropped or buried
- every 10 ticks: beacon pheromone strengths; every 30 ticks: radio links
- the sum behind every choice of rock, and who can hear whom
- with no GPS: where each robot thinks it is, how unsure it is, and where each beacon was really dropped
- with no network: the separate map each scout and digger has built (every 120 ticks)
- where wheels have passed, for the ruts (scripts/add_tracks.py)
- every 60 ticks: the swarm's grade map and its uncertainty (8-bit), and the KPIs
"""
import argparse
import base64
import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.add_tracks import tracks  # noqa: E402
from sim.config import SimConfig  # noqa: E402
from sim.robot import STATE_CODES  # noqa: E402
from sim.simulation import Simulation  # noqa: E402

ACTIVITY_CODES = {a: i for i, a in enumerate(["idle", "travel", "dig", "probe", "haul", "charging", "queue", "blocked"])}
SETUPS = {     # name: (title in the viewer, overrides of the realistic preset)
    "base": ("Shared map, exact positions", {}),
    "nogps": ("No GPS, no network: beacons only", dict(localization="beacons", comms="swarm",
                                                       swap_relocating=True, ring_relocating=True)),
    "lidar": ("No GPS, no network: lidar + beacons", dict(localization="fusion", comms="swarm",
                                                          swap_relocating=True, ring_relocating=True)),
    # step 17: four times the mine and the fleet, with nobody in charge. Still one way in
    "colony": ("32 robots, no GPS, no network", dict(
        localization="fusion", comms="swarm", width=120, height=80, n_veins=16, n_robots=32, n_diggers=8, n_bays=4,
        swap_relocating=True, ring_relocating=True, keep_trying=True, max_at_pile=1)),
}
GRADE_MAX, STD_MAX = 3.0, 0.6       # % TREO ranges for the 8-bit map snapshots


def b64_u8(a, vmax):
    """A float grid as base64 of row-major uint8, 0..vmax mapped to 0..255."""
    q = np.clip(np.round(np.asarray(a, dtype=float) / vmax * 255.0), 0, 255).astype(np.uint8)
    return base64.b64encode(q.tobytes()).decode("ascii")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--days", type=float, default=7.0)
    ap.add_argument("--setup", default="base", choices=SETUPS)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    ticks = int(a.days * 1440)
    out = Path(a.out or ROOT / "godot" / "data" / f"seed{a.seed}_{a.days:g}d{'' if a.setup == 'base' else '_' + a.setup}.json.gz")
    out.parent.mkdir(parents=True, exist_ok=True)

    title, over = SETUPS[a.setup]
    cfg = SimConfig.realistic(seed=a.seed, ticks=ticks, **over)
    sim = Simulation(cfg, record_frames=False)
    sim.why = {}
    own_maps, prev_groups, bent = [], None, {}
    m = sim.mine
    t0 = time.time()

    meta_robots = [dict(id=r.id, role=r.role, tethered=bool(r.tethered)) for r in sim.robots]
    per_tick, pher, links, maps, kpis = [], [], [], [], []
    prev_muck, prev_beacons = {}, set()
    fill_tick = np.full((m.h, m.w), -1, dtype=int)
    fill_type = np.zeros((m.h, m.w), dtype=int)
    initial_tunnel = np.argwhere(m.tunnel).tolist()

    def snapshot_maps(tick):
        maps.append(dict(t=tick, mean=b64_u8(sim.belief.mean, GRADE_MAX), std=b64_u8(sim.belief.std, STD_MAX)))

    snapshot_maps(0)
    while sim.tick < ticks:
        sim.step()
        t = sim.tick
        log = sim.log_ticks[-1]
        robots = []
        for r in sim.robots:
            load = r.load_t
            grade = (sum(c[1] * c[3] for c in r.cargo) / load) if load > 1e-9 else 0.0
            robots.append([int(r.pos[0]), int(r.pos[1]), STATE_CODES[r.state.value],
                           ACTIVITY_CODES.get(getattr(r, "activity", "idle"), 0), int(round(r.battery)),
                           int(round(100 * load / cfg.payload_t)), int(round(grade * 100)),
                           1 if getattr(r, "dwell", 0) > 0 else 0,
                           # the rock face it is working on or heading for, or -1, -1
                           *([int(r.target_face[0]), int(r.target_face[1])] if r.target_face is not None else [-1, -1])])
        entry = dict(r=robots)
        if log["dug"]:
            entry["d"] = log["dug"]
        for row, col, kind in log.get("filled", []):
            fill_tick[row, col], fill_type[row, col] = t, kind
        muck = {}
        for cell, lots in m.muck.items():
            tonnes = sum(l[3] for l in lots)
            if tonnes > 1e-9:
                g = sum(l[1] * l[3] for l in lots) / tonnes
                muck[(int(cell[0]), int(cell[1]))] = (round(tonnes, 3), round(g, 2))
        changed = [[c[0], c[1], v[0], v[1]] for c, v in muck.items() if prev_muck.get(c) != v]
        changed += [[c[0], c[1], 0, 0] for c in prev_muck if c not in muck]
        if changed:
            entry["m"] = changed
        prev_muck = muck
        now = {(int(p[0]), int(p[1])) for p in sim.beacons.pos}
        if now != prev_beacons:
            if now - prev_beacons:
                entry["b+"] = sorted(map(list, now - prev_beacons))
            if prev_beacons - now:
                entry["b-"] = sorted(map(list, prev_beacons - now))
            prev_beacons = now
        if sim.why:
            entry["w"] = {str(i): {k: round(v, 4) if isinstance(v, float) else v for k, v in w.items()}
                          for i, w in sim.why.items()}
            sim.why = {}
        if sim.loc is not None:          # cm: position error (row, col), then the doubt as an ellipse (sd, sd, tilt)
            est = []
            for r in sim.robots:
                e, P = sim.loc.err[r.id], sim.loc.P[r.id]
                val, vec = np.linalg.eigh(P)
                est.append([int(round(100 * e[0])), int(round(100 * e[1])), int(round(100 * np.sqrt(max(val[1], 0)))),
                            int(round(100 * np.sqrt(max(val[0], 0)))), int(round(np.degrees(np.arctan2(vec[0, 1], vec[1, 1]))))])
            entry["e"] = est
            for c, b in sim.loc.beacon_err.items():
                bent.setdefault(f"{c[0]},{c[1]}", [int(round(100 * b[0])), int(round(100 * b[1]))])
        if sim.knowledge is not None:
            groups = [[-1 if i == sim.knowledge.nest else i for i in g] for g in sim.knowledge.groups if len(g) > 1]
            if groups != prev_groups:
                entry["g"] = prev_groups = groups
            if t % 120 == 0:
                own_maps.append(dict(t=t, m={str(r.id): b64_u8(sim.knowledge.maps[r.id].grade.mean, GRADE_MAX)
                                             for r in sim.robots if r.role != "hauler"
                                             and sim.knowledge.maps[r.id].value_maps is not None}))
        per_tick.append(entry)
        if t % 10 == 0 and len(sim.beacons):
            s = sim.beacons.current(t)
            pher.append(dict(t=t, b=[[int(p[0]), int(p[1]), round(float(v), 3)]
                                     for p, v in zip(sim.beacons.pos, s) if v > 0.005]))
        if t % 30 == 0 and getattr(sim.beacons, "radio", None) is not None:
            nodes = np.vstack([np.asarray(m.entrance, dtype=float)[None, :], sim.beacons.pos])
            ls = [[int(nodes[i][0]), int(nodes[i][1]), int(nodes[j][0]), int(nodes[j][1])]
                  for i, j in sim.beacons.links if i < len(nodes) and j < len(nodes)]
            cut = [[int(p[0]), int(p[1])] for p, ok in zip(sim.beacons.pos, sim.beacons.route) if not ok]
            links.append(dict(t=t, l=ls, cut=cut))
        if t % 60 == 0:
            snapshot_maps(t)
            row = sim.kpi.rows[-1]
            kpis.append(dict(t=t, oxide_kg=round(row["kg_treo"], 2), ore_t=round(row["ore_t"], 2),
                             waste_t=round(row["waste_t"], 2), waste_fill_t=round(sim.waste_fill_t, 2), cells_dug=row["cells_dug"], queue=row["queue_len"],
                             beacons=row["beacons"],
                             recovery_pct=round(100 * row["kg_treo"] / row["metal_fed_kg"], 1) if row["metal_fed_kg"] else 0.0,
                             map_known_pct=round(row.get("map_confident_pct", 0.0), 1),
                             ore_found_pct=round(row.get("ore_found_pct", 0.0), 1),
                             in_contact=sum(bool(r.in_contact) for r in sim.robots)))
        if t % 1440 == 0:
            print(f"  day {t // 1440}: {sim.leach.recovered_kg:.0f} kg oxide, {sim.cells_dug} cells dug "
                  f"({time.time() - t0:.0f}s)", flush=True)

    summary = sim.kpi.summary(sim)
    ore = m.ore_mask()
    data = dict(
        version=2, setup=a.setup, localization=cfg.localization, title=title, seed=a.seed, ticks=ticks, width=m.w, height=m.h, cell_m=cfg.cell_m, drift_h_m=0.7,
        cutoff=cfg.cutoff_grade, payload_t=cfg.payload_t, grade_max=GRADE_MAX, std_max=STD_MAX,
        states=list(STATE_CODES), activities=list(ACTIVITY_CODES),
        robots=meta_robots,
        portal=dict(entrance=list(m.entrance), dump=list(m.dump), bays=[list(b) for b in m.bays],
                    yard=np.argwhere(m.yard).tolist()),
        grade=np.round(m.grade, 3).tolist(), leach=np.round(m.leachability, 3).tolist(),
        ucs=np.round(m.ucs, 1).tolist() if cfg.rock_field else None,
        ore=ore.astype(int).tolist(),
        initial_tunnel=initial_tunnel, dug_tick=m.dug_tick.tolist(),
        fill_tick=fill_tick.tolist(), fill_type=fill_type.tolist(),
        faults=[[float(x) for x in np.ravel(f)] for f in getattr(m, "faults", [])],
        probe_holes=sim.sensing.holes if sim.sensing is not None else [],
        surface_holes=sim.surface_holes,
        own_maps=own_maps, beacon_err=bent,
        ticks_data=per_tick, pheromones=pher, links=links, maps=maps, kpis=kpis,
        summary=dict(oxide_kg=summary["kg_treo_recovered"], ore_mined_pct=summary["ore_cells_mined_pct"],
                     ore_found_pct=summary["ore_found_pct"], plant_recovery_pct=summary["plant_recovery_pct"],
                     localization=summary.get("localization"), swarm=summary.get("swarm_knowledge")),
    )
    data = json.loads(json.dumps(data, default=float))
    data["tracks"] = tracks(data)
    raw = json.dumps(data, separators=(",", ":"), default=float).encode()
    out.write_bytes(gzip.compress(raw, 6))
    print(f"wrote {out}  ({len(raw) / 1e6:.1f} MB json, {out.stat().st_size / 1e6:.1f} MB gzipped) in "
          f"{time.time() - t0:.0f}s; oxide {summary['kg_treo_recovered']:.2f} kg")


if __name__ == "__main__":
    main()
