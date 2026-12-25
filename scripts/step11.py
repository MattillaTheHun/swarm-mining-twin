"""Step 11 of the realism pass: no GPS, no network, nobody in charge. What does each one cost?

Until now robots always knew exactly where they were, and shared one map over the beacon chain. This
takes those away one at a time, on the same 20 mines for 14 days:

- where am I?     perfect positions -> dead reckoning -> dead reckoning + beacon fixes (Kalman filter),
                  with small (3%) and large (10%) wheel-and-gyro drift
- who knows what? one shared map over the beacons -> each robot knows only what it saw or was told
                  directly by another robot
- both at once, with and without the pheromone trails

    venv/bin/python scripts/step11.py                      # 160 runs, ~3-4 h on 10 cores
    venv/bin/python scripts/step11.py --report             # table + runs/step11.json
    venv/bin/python scripts/step11.py --days 0.2 --seeds 42 3 --out runs/step11_smoke   # quick check

Each finished run is saved on its own, so an interrupted batch resumes where it stopped. Every setup has
both traffic fixes on (swap_relocating, ring_relocating). Illustrative model.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from step7 import SEEDS, SERIES_EVERY, days_to, load  # noqa: E402
from step9 import SERIES_KEYS  # noqa: E402

FIXES = dict(swap_relocating=True, ring_relocating=True)
DR, KF, SWARM = dict(localization="dead_reckoning"), dict(localization="beacons"), dict(comms="swarm")
SETUPS = {   # name: (label, overrides of the realistic preset)
    "base": ("Perfect positions, shared map", {}),
    "dr_3": ("Dead reckoning, 3% drift", DR),
    "kf_3": ("Beacons + Kalman, 3% drift", KF),
    "dr_10": ("Dead reckoning, 10% drift", dict(DR, drift_pct=10.0)),
    "kf_10": ("Beacons + Kalman, 10% drift", dict(KF, drift_pct=10.0)),
    "swarm": ("No network: news travels robot to robot", SWARM),
    "both": ("No GPS (3%, beacons) and no network", dict(KF, **SWARM)),
    "lidar_10": ("Lidar + beacons, 10% drift", dict(localization="fusion", drift_pct=10.0)),
    "both_lidar": ("No GPS (3%, lidar + beacons) and no network", dict(localization="fusion", **SWARM)),
    "both_no_scent": ("... and no pheromone trails", dict(KF, **SWARM, pheromone_weight=0.0)),
}
SETUPS = {n: (label, {**over, **FIXES}) for n, (label, over) in SETUPS.items()}


def one(args):
    seed, name, ticks, out = args
    from sim.config import SimConfig
    from sim.simulation import Simulation
    t0 = time.time()
    cfg = SimConfig.realistic(seed=seed, ticks=ticks, **SETUPS[name][1])
    sim = Simulation(cfg, record_frames=False)
    summary = sim.run()
    m = sim.mine
    ore = m.ore_mask() & ~m.yard
    res = dict(seed=seed, name=name, label=SETUPS[name][0], seconds=round(time.time() - t0, 1), summary=summary,
               slice_ore_t=float(ore.sum() * cfg.cell_tonnes),
               slice_ore_metal_kg=float((m.grade[ore] / 100.0).sum() * cfg.cell_tonnes * 1000.0),
               series={k: [round(float(r[k]), 3) for r in sim.kpi.rows[SERIES_EVERY - 1::SERIES_EVERY]]
                       for k in SERIES_KEYS})
    Path(out, f"{name}__{seed}.json").write_text(json.dumps(res, default=float))
    return name, seed, res["seconds"]


def report(out):
    """Each setup against the same mine with perfect positions and a shared map (paired)."""
    import numpy as np
    from scipy.stats import wilcoxon
    from sim.config import SimConfig
    cell_t = SimConfig.realistic().cell_tonnes
    res = load(out)
    base = res["base"]
    rows = {}
    print(f"{'setup':14s} {'mines':>5s} {'oxide':>6s} {'d.oxide':>7s} {'won/lost':>8s} {'p':>6s} {'d>80%':>6s} {'<80%':>4s} "
          f"{'mined':>6s} {'worst':>6s} {'misrt':>6s} {'waste/ore':>9s} {'strand':>6s} {'err map':>7s} {'err mine':>8s} {'right cell':>10s} {'touch nest':>10s}")
    for name, (label, _) in SETUPS.items():
        runs = res.get(name, {})
        seeds = sorted(s for s in runs if s in base)
        if not seeds:
            continue
        S = lambda f, rr=runs: np.array([f(rr[s]["summary"]) for s in seeds], dtype=float)  # noqa: E731
        kg, kg0 = S(lambda s: s["kg_treo_recovered"]), S(lambda s: s["kg_treo_recovered"], base)
        with np.errstate(invalid="ignore", divide="ignore"):   # a mine with no oxide yet: no % change
            change = np.where(kg0 > 0, 100.0 * (kg / kg0 - 1), np.nan)
        p = float(wilcoxon(kg, kg0).pvalue) if name != "base" and np.any(kg != kg0) else 1.0
        d80 = np.array([days_to(runs[s], 80) for s in seeds])
        mined = S(lambda s: s["ore_cells_mined_pct"])
        end = [(runs[s]["series"]["cells_dug"][-1] * cell_t, runs[s]["series"]["ore_t"][-1]) for s in seeds
               if runs[s]["series"]["ore_t"]]
        waste = [dug / ore - 1 for dug, ore in end if ore > 0]
        L = lambda k: float(np.median(S(lambda s: s["localization"][k]))) if "localization" in runs[seeds[0]]["summary"] else None  # noqa: E731
        K = lambda k: float(np.median(S(lambda s: s["swarm_knowledge"][k]))) if "swarm_knowledge" in runs[seeds[0]]["summary"] else None  # noqa: E731
        rows[name] = r = dict(
            label=label, mines=len(seeds), oxide_kg=float(np.median(kg)), oxide_change_pct=float(np.nanmedian(change)),
            won=int((kg > kg0).sum()), lost=int((kg < kg0).sum()), p=p, days_to_80=float(np.median(d80)),
            mines_not_at_80=int(np.isinf(d80).sum()), ore_mined_pct=float(np.median(mined)), worst_mined_pct=float(mined.min()),
            loads_misrouted_pct=float(np.median(S(lambda s: s["sensing"]["loads_misrouted_pct"]))),
            waste_per_ore_end=float(np.median(waste)) if waste else None,
            stranded=int(S(lambda s: s["stranded_robots"]).sum()),
            error_vs_swarm_map_m=L("error_vs_swarm_map_m"), error_vs_real_mine_m=L("error_vs_real_mine_m"),
            right_cell_pct=L("readings_filed_in_right_cell_pct"), nest_contact_pct=K("time_in_touch_with_nest_pct"))
        f = lambda v, spec: format(v, spec) if v is not None else "-"  # noqa: E731
        print(f"{name:14s} {r['mines']:5d} {r['oxide_kg']:6.0f} {r['oxide_change_pct']:+6.1f}% {r['won']:3d}/{r['lost']:<4d} {p:6.3f} "
              f"{r['days_to_80']:6.2f} {r['mines_not_at_80']:4d} {r['ore_mined_pct']:5.0f}% {r['worst_mined_pct']:5.0f}% "
              f"{r['loads_misrouted_pct']:5.1f}% {f(r['waste_per_ore_end'], '.2f'):>9s} {r['stranded']:6d} {f(r['error_vs_swarm_map_m'], '.2f'):>7s} "
              f"{f(r['error_vs_real_mine_m'], '.2f'):>8s} {f(r['right_cell_pct'], '.0f'):>10s} {f(r['nest_contact_pct'], '.0f'):>10s}")
    Path(out).with_suffix(".json").write_text(json.dumps(rows, indent=1))
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--days", type=float, default=14.0)
    ap.add_argument("--seeds", type=int, nargs="*", default=SEEDS)
    ap.add_argument("--only", nargs="*", default=list(SETUPS))
    ap.add_argument("--out", default=str(ROOT / "runs/step11"))
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    if not a.report:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        # mine by mine, so a batch cut short still compares every setup on the same mines
        jobs = [(s, n, int(a.days * 1440), str(out)) for s in a.seeds for n in a.only
                if not (out / f"{n}__{s}.json").exists()]
        print(f"{len(jobs)} runs on {a.workers} workers, started {time.strftime('%H:%M')}", flush=True)
        with ProcessPoolExecutor(a.workers) as ex:
            futs = {ex.submit(one, j): j for j in jobs}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    n, s, sec = f.result()
                    print(f"{time.strftime('%H:%M')} {i}/{len(jobs)} {n} seed {s} {sec:.0f} s", flush=True)
                except Exception as e:      # one bad run shouldn't lose the night
                    print(f"FAILED {futs[f][1]} seed {futs[f][0]}: {type(e).__name__}: {e}", flush=True)
    report(a.out)
