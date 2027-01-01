"""Step 16: a real colony. Does the swarm still work when the mine and the fleet are four times bigger?

The mine is 60 m x 40 m (four times the area) with 16 veins, so it also holds about four times the ore.
Fleets of 8, 16, 32 and 64 robots keep today's mix: a quarter scouts, a quarter tethered diggers, half haulers,
and one charging bay per 8 robots. There is still only one way in.

- net     one map shared over the beacons
- alone   no network: robots pass on news only when they meet

Prediction, written before the first run: output per robot holds from 8 to 16, then falls, because every robot
uses the same access drift. At 64 robots, more than a third of robot time is spent blocked.

    venv/bin/python scripts/step16.py
    venv/bin/python scripts/step16.py --report

Finished runs are kept, so an interrupted batch resumes. Illustrative model.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from step7 import SEEDS  # noqa: E402

DAY = 1440
BIG = dict(width=120, height=80, n_veins=16, swap_relocating=True, ring_relocating=True)
COMMS = {"net": {}, "alone": dict(comms="swarm")}
SETUPS = [("net", 8), ("net", 16), ("net", 32), ("alone", 32), ("net", 64)]


def one(job):
    seed, comms, n, days, out = job
    from sim.config import SimConfig
    from sim.simulation import Simulation
    t0 = time.time()
    cfg = SimConfig.realistic(seed=seed, ticks=int(days * DAY), n_robots=n, n_diggers=n // 4, n_bays=n // 8,
                              **BIG, **COMMS[comms])
    sim = Simulation(cfg, record_frames=False)
    summary = sim.run()
    m = sim.mine
    ore = m.ore_mask() & ~m.yard
    dug = m.dug_tick >= 0
    res = dict(seed=seed, comms=comms, robots=n, days=days, seconds=round(time.time() - t0),
               metal_pct=float(100 * m.grade[ore & dug].sum() / m.grade[ore].sum()),
               ore_cells=int((ore & dug).sum()), waste_cells=int((dug & ~ore).sum()),
               oxide_by_half_day=[round(float(r["kg_treo"]), 2) for r in sim.kpi.rows[DAY // 2 - 1:: DAY // 2]],
               summary=summary)
    Path(out, f"{comms}_{n}__{seed}.json").write_text(json.dumps(res, default=float))
    return comms, n, seed, res["seconds"]


def report(out):
    R = {}
    for f in Path(out).glob("*.json"):
        r = json.loads(f.read_text())
        R[r["comms"], r["robots"], r["seed"]] = r
    print(f"{'setup':10s} {'mines':>5s} {'oxide kg':>9s} {'kg/robot':>9s} {'metal':>6s} {'worst':>6s}  median fleet time split, %")
    for c, n in SETUPS:
        rs = [r for (a, b, _), r in R.items() if (a, b) == (c, n)]
        if not rs:
            continue
        ox = np.array([r["oxide_by_half_day"][-1] for r in rs])
        split = [r["summary"]["fleet_time_split_pct"] for r in rs]
        keys = sorted({k for s in split for k in s})
        print(f"{c + '_' + str(n):10s} {len(rs):5d} {np.median(ox):9.0f} {np.median(ox) / n:9.1f} "
              f"{np.median([r['metal_pct'] for r in rs]):5.0f}% {min(r['metal_pct'] for r in rs):5.0f}%  "
              + ", ".join(f"{k} {np.median([s.get(k, 0) for s in split]):.0f}" for k in keys))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=7)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS)[:8])
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "runs/step16"))
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    if not a.report:
        jobs = [(s, c, n, a.days, a.out) for c, n in SETUPS for s in a.seeds
                if not Path(a.out, f"{c}_{n}__{s}.json").exists()]
        print(f"{len(jobs)} runs on {a.workers} workers, started {time.strftime('%H:%M')}", flush=True)
        with ProcessPoolExecutor(a.workers) as ex:
            futs, failed = {ex.submit(one, j): j for j in jobs}, 0
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    print(time.strftime("%H:%M"), f"{i}/{len(jobs)}", *f.result(), flush=True)
                except Exception as e:      # one bad mine must not sink the batch
                    failed += 1
                    print(f"FAILED {futs[f][:3]}: {e!r}", flush=True)
    report(a.out)
    if not a.report and failed:
        sys.exit(f"{failed} of {len(jobs)} runs failed: the table above is missing them")
