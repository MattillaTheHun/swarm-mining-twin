"""Step 16, recheck: does the skipped-minute bug change anything already published?

Until step 16, if no robot could move for one instant, the simulator skipped the rest of that minute for everyone who
was waiting. Every realistic run up to step 15 had this bug. Here the original 8-robot mine is run again on the same
20 mines for 14 days, with the bug and with the fix, for the claims it could touch:

- "past 6 haulers, traffic in the drifts takes over" (step 7): 4, 6 and 8 haulers
- "no network: nothing measurable" and "no GPS and no network: about 10% of the output with beacons, 2% with lidar too"
  (step 11). The lidar pair was added after the first 200 runs: they had only checked the beacon version, and the 2% is
  the number on the front page.

Prediction, written before the first run: the fix brings 80% of the metal forward by up to a day, oxide after 14 days
moves by less than 3%, the no-GPS and no-network conclusions stand, and 8 haulers stop being slower than 6. For the
lidar pair, written before its first run: the loss stays between 1% and 4%, with the bug and with the fix.

    venv/bin/python scripts/step16_recheck.py
    venv/bin/python scripts/step16_recheck.py --report

Finished runs are kept, so an interrupted batch resumes. Illustrative model.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from step7 import SEEDS, SERIES_EVERY, days_to, fleet, load  # noqa: E402

TRAFFIC = dict(swap_relocating=True, ring_relocating=True)
SWARMS = {"4 haulers": {}, "6 haulers": fleet(2, 2, 6), "8 haulers": fleet(2, 2, 8),
          "no network": dict(comms="swarm"), "no GPS, no network": dict(comms="swarm", localization="beacons"),
          "no GPS, no network, lidar": dict(comms="swarm", localization="fusion")}
SETUPS = {f"{name}, {bug}": {**over, **TRAFFIC, "keep_trying": bug == "fixed"}
          for name, over in SWARMS.items() for bug in ("bug", "fixed")}


def one(job):
    seed, name, ticks, out = job
    from sim.config import SimConfig
    from sim.simulation import Simulation
    t0 = time.time()
    sim = Simulation(SimConfig.realistic(seed=seed, ticks=ticks, **SETUPS[name]), record_frames=False)
    summary = sim.run()
    m = sim.mine
    ore = m.ore_mask() & ~m.yard
    res = dict(seed=seed, name=name, seconds=round(time.time() - t0, 1), summary=summary,
               slice_ore_metal_kg=float((m.grade[ore] / 100.0).sum() * sim.cfg.cell_tonnes * 1000.0),
               series={k: [round(float(r[k]), 3) for r in sim.kpi.rows[SERIES_EVERY - 1::SERIES_EVERY]]
                       for k in ("kg_treo", "metal_fed_kg")})
    Path(out, f"{name}__{seed}.json").write_text(json.dumps(res, default=float))
    return name, seed, res["seconds"]


def report(out):
    res = load(out)

    def against(a, b):
        """Total oxide of a against b over the mines both have, and the typical change in days to 80%."""
        both = sorted(set(res.get(a, {})) & set(res.get(b, {})))
        if len(both) < 6:
            return "-"
        kg = np.array([[res[x][s]["summary"]["kg_treo_recovered"] for s in both] for x in (a, b)])
        cap = lambda d: min(d, 14.0)                                # noqa: E731  (not reached: count the whole run)
        d80 = np.array([cap(days_to(res[a][s])) - cap(days_to(res[b][s])) for s in both])
        p = wilcoxon(kg[0], kg[1]).pvalue if np.any(kg[0] != kg[1]) else 1.0
        pd = wilcoxon(d80).pvalue if np.any(d80) else 1.0
        return (f"oxide {100 * (kg[0].sum() / kg[1].sum() - 1):+5.1f}% (p = {p:.2f})   "
                f"80% of the metal {d80.mean():+5.2f} days (p = {pd:.3f}, sooner on {(d80 < 0).sum()} of {len(both)})")

    print(f"{'setup':34s}{'mines':>6s}{'oxide kg':>10s}{'day at 80%':>12s}{'held up':>9s}")
    for name in SETUPS:
        rs = res.get(name, {})
        if rs:
            print(f"{name:34s}{len(rs):6d}{np.median([r['summary']['kg_treo_recovered'] for r in rs.values()]):10.0f}"
                  f"{np.median([days_to(r) for r in rs.values()]):12.2f}"
                  f"{np.mean([r['summary']['held_up_pct'] for r in rs.values()]):8.1f}%")
    print("\nWhat the fix changes")
    for name in SWARMS:
        print(f"  {name:28s}{against(name + ', fixed', name + ', bug')}")
    for bug in ("bug", "fixed"):
        print(f"\nThe published comparisons, {bug}")
        for a, b in (("6 haulers", "4 haulers"), ("8 haulers", "6 haulers"), ("no network", "4 haulers"),
                     ("no GPS, no network", "4 haulers"), ("no GPS, no network, lidar", "4 haulers")):
            print(f"  {a + ' against ' + b:44s}{against(f'{a}, {bug}', f'{b}, {bug}')}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "runs/step16_recheck"))
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    failed = 0
    if not a.report:
        jobs = [(s, n, int(a.days * 1440), a.out) for s in a.seeds for n in SETUPS if not Path(a.out, f"{n}__{s}.json").exists()]
        print(f"{len(jobs)} runs on {a.workers} workers, started {time.strftime('%H:%M')}", flush=True)
        with ProcessPoolExecutor(a.workers) as ex:
            futs = {ex.submit(one, j): j for j in jobs}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    print(time.strftime("%H:%M"), f"{i}/{len(jobs)}", *f.result(), flush=True)
                except Exception as e:      # one bad mine must not sink the batch
                    failed += 1
                    print(f"FAILED {futs[f][:2]}: {e!r}", flush=True)
    report(a.out)
    if failed:
        sys.exit(f"{failed} runs failed: the tables above are missing them")
