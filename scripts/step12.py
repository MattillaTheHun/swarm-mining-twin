"""Step 12: does weighing the bet before every drive cut the waste, and what would a perfect survey save?

Same 20 mines and 14 days as step 10, at the default vein width and a thin one (0.7 m):

- base      a digger with no ore in reach always drives a search tunnel (every earlier step)
- bet       it drives only where expected ore pays for the waste on the way, else it stops (sim/search.py)
- bet3      the same, but ore pays for half as much waste (3 t per t instead of 6)
- bet_wait  the bet, but it also waits while the scouts still have holes worth drilling
- perfect   the bet with a perfect map: nobody has this, it shows what the best possible survey could save
- lean, lean_aim, lean_perfect      step 13: bet_wait and perfect without the old look-ahead rule
- top_up, holes_8m                 step 14: lean_aim with scouts that top up their battery, then with 8 m holes
- surface_*                        step 14: lean_aim with a surface hole every 15 or 5 m along each vein first
- *_patient                        step 14: slower to give up on a mine after an unlucky start

    venv/bin/python scripts/step12.py               # every setup, 20 mines, 2 widths
    venv/bin/python scripts/step12.py --report

Finished runs are kept, so an interrupted batch resumes. Traffic fixes are on in every setup. Illustrative model.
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

FIXES = dict(swap_relocating=True, ring_relocating=True)
RULES = {"base": {}, "bet": dict(weigh_the_bet=True), "bet3": dict(weigh_the_bet=True, waste_per_ore=3.0),
         "bet_wait": dict(weigh_the_bet=True, survey_first=True),
         "perfect": dict(weigh_the_bet=True, perfect_map=True),
         # step 13: no look-ahead, so a barren face beside the vein is no longer "worth digging" for what lies behind it
         "lean": dict(weigh_the_bet=True, survey_first=True, lookahead_discount=0.0),
         "lean_aim": dict(weigh_the_bet=True, survey_first=True, lookahead_discount=0.0, aim_at_ore=True),
         "lean_perfect": dict(weigh_the_bet=True, perfect_map=True, lookahead_discount=0.0, aim_at_ore=True)}
# step 14: can better drilling, not tunnelling, find the vein? All on top of lean_aim, whose holes are 4 m.
# No 15 m probe holes: one would take 90% of a scout's battery, so it could never drill it and get home
TOP_UP = dict(RULES["lean_aim"], scout_tops_up=True)
RULES.update({"top_up": TOP_UP, "holes_8m": dict(TOP_UP, probe_len_cells=16),
              "surface_15m": dict(RULES["lean_aim"], surface_hole_spacing_m=15.0),
              "surface_5m": dict(RULES["lean_aim"], surface_hole_spacing_m=5.0),
              "surface_5m_8m": dict(TOP_UP, surface_hole_spacing_m=5.0, probe_len_cells=16)})
# With 8 m holes the bet quit three runs with no ore found: it counts every barren cell as separate evidence, but
# neighbours mostly repeat each other. "patient" counts four cells as one, so the first guess takes longer to overturn
PATIENT = dict(ore_share_weight=1600.0)
RULES.update({k + "_patient": dict(RULES[k], **PATIENT) for k in ("holes_8m", "surface_5m_8m")})
WIDTHS = {"default": {}, "thin": dict(vein_sigma=0.55)}
MARKS = (50, 80)        # % of the ore metal broken


def one(job):
    seed, width, rule, days, out = job
    from sim.config import SimConfig
    from sim.simulation import Simulation
    t0 = time.time()
    cfg = SimConfig.realistic(seed=seed, ticks=int(days * 1440), **FIXES, **WIDTHS[width], **RULES[rule])
    sim = Simulation(cfg, record_frames=False)
    summary = sim.run()
    m = sim.mine
    ore = m.ore_mask() & ~m.yard
    dug = np.argwhere(m.dug_tick >= 0)
    dug = dug[np.argsort(m.dug_tick[tuple(dug.T)], kind="stable")]
    is_ore = ore[tuple(dug.T)]
    metal = np.cumsum(m.grade[tuple(dug.T)] * is_ore) / m.grade[ore].sum() * 100
    n_ore = np.cumsum(is_ore)
    at = {}
    for k in MARKS:
        i = int(np.searchsorted(metal, k)) if len(metal) and metal[-1] >= k else None
        at[k] = None if i is None else dict(waste_per_ore=float((i + 1 - n_ore[i]) / n_ore[i]),
                                            day=float(m.dug_tick[tuple(dug[i])] / 1440))
    n = int(n_ore[-1]) if len(n_ore) else 0
    res = dict(seed=seed, width=width, rule=rule, seconds=round(time.time() - t0), at=at,
               metal_pct=float(metal[-1]) if len(metal) else 0.0, ore_cells=n, waste_cells=len(dug) - n,
               last_dig_day=float(m.dug_tick.max() / 1440), oxide_kg=summary["kg_treo_recovered"])
    Path(out, f"{width}__{rule}__{seed}.json").write_text(json.dumps(res))
    return width, rule, seed, res["seconds"]


def report(out):
    from scipy.stats import wilcoxon
    res = {}
    for f in Path(out).glob("*.json"):
        r = json.loads(f.read_text())
        res[(r["width"], r["rule"], r["seed"])] = r
    per = lambda r: r["waste_cells"] / r["ore_cells"] if r["ore_cells"] else np.inf     # noqa: E731
    print(f"{'vein':8s} {'rule':20s} {'mines':>5s} {'metal':>6s} {'waste/ore':>9s} {'@50%':>6s} {'@80%':>6s} {'day@80%':>7s} "
          f"{'<80%':>4s} {'last dig':>8s} {'oxide':>6s} {'less waste than base':>21s}")
    for w in WIDTHS:
        for k in RULES:
            seeds = [s for s in SEEDS if (w, k, s) in res and (w, "base", s) in res]
            if not seeds:
                continue
            R = [res[(w, k, s)] for s in seeds]
            B = [res[(w, "base", s)] for s in seeds]
            mark = lambda m, key: np.median([r["at"][str(m)][key] if r["at"][str(m)] else np.inf for r in R])   # noqa: E731
            a, b = np.array([per(r) for r in R]), np.array([per(r) for r in B])
            ok = np.isfinite(a) & np.isfinite(b)
            p = wilcoxon(a[ok], b[ok]).pvalue if k != "base" and ok.sum() > 5 and np.any(a[ok] != b[ok]) else 1.0
            print(f"{w:8s} {k:20s} {len(R):5d} {np.median([r['metal_pct'] for r in R]):5.0f}% {np.median(a):9.2f} "
                  f"{mark(50, 'waste_per_ore'):6.2f} {mark(80, 'waste_per_ore'):6.2f} {mark(80, 'day'):7.1f} "
                  f"{sum(r['at']['80'] is None for r in R):4d} {np.median([r['last_dig_day'] for r in R]):8.1f} "
                  f"{np.median([r['oxide_kg'] for r in R]):6.0f} {int((a < b).sum()):6d} of {len(R)}, p={p:.3f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    ap.add_argument("--rules", nargs="+", default=list(RULES))
    ap.add_argument("--workers", type=int, default=9)
    ap.add_argument("--out", default=str(ROOT / "runs/step12"))
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    if not a.report:
        jobs = [(s, w, k, a.days, a.out) for s in a.seeds for w in WIDTHS for k in a.rules
                if not Path(a.out, f"{w}__{k}__{s}.json").exists()]
        print(f"{len(jobs)} runs on {a.workers} workers, started {time.strftime('%H:%M')}", flush=True)
        with ProcessPoolExecutor(a.workers) as ex:
            futs = {ex.submit(one, j): j for j in jobs}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    print(time.strftime("%H:%M"), f"{i}/{len(jobs)}", *f.result(), flush=True)
                except Exception as e:      # one bad mine must not sink the batch
                    print(f"FAILED {futs[f][:3]}: {e!r}", flush=True)
    report(a.out)
