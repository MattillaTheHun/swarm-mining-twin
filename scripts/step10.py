"""Step 10 of the realism pass: the narrow veins the idea is for, and the guesses with no source.

Checking the model against real mines (docs/scale_sheet.md, step 10) left two questions:

- widths: the default veins are ~1.6 m wide, wide enough for a crew. Does the swarm move less waste
  per tonne of ore than a crewed mine would on veins of ~1.1, 0.8 and 0.5 m? Do more scouts, surface
  drill holes or a smaller fleet help there?
- guesses: barren share, faults per slice and field XRF error have no solid source. Do the results
  depend on them, or can we stop worrying?

Same 20 mines and 14 days as step 9, with its own "base" runs: every setup here has the head-on traffic
fix (swap_relocating), because narrow veins froze without it. Each finished run is saved on its own in runs/step10/, so an interrupted batch resumes.

    venv/bin/python scripts/step10.py --workers 8         # 240 runs
    venv/bin/python scripts/step10.py --report            # table
    venv/bin/python scripts/step10.py --days 0.5 --seeds 1 2 --out runs/step10_smoke   # quick check

Illustrative model: see docs/scale_sheet.md for where each number comes from.
"""
import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import step9  # noqa: E402
from step7 import SEEDS, SERIES_EVERY, days_to, fleet, load  # noqa: E402

# vein width scales with vein_sigma (cells); the default 1.1 gives a median of ~1.6 m above cut-off
NARROW = dict(vein_sigma=0.55)
SETUPS = {   # name: (label, overrides of the realistic preset)
    "base": ("Default (~1.6 m)", {}),
    # widths
    "width_11": ("Veins ~1.1 m", dict(vein_sigma=0.77)),
    "width_08": ("Veins ~0.8 m", NARROW),
    "width_05": ("Veins ~0.5 m", dict(vein_sigma=0.35)),
    # what helps on ~0.8 m veins
    "w08_scouts_3": ("Veins ~0.8 m, 3 scouts", {**NARROW, **fleet(3, 2, 4)}),
    "w08_haulers_3": ("Veins ~0.8 m, 3 haulers", {**NARROW, **fleet(2, 2, 3)}),
    "w08_surface": ("Veins ~0.8 m, surface holes every 15 m", {**NARROW, "surface_hole_spacing_m": 15.0}),
    # guesses with no source, on the default veins
    "barren_10": ("10% of each vein barren (default 25%)", dict(barren_share=0.10)),
    "barren_40": ("40% of each vein barren", dict(barren_share=0.40)),
    "faults_0": ("No faults (default 2)", dict(n_faults=0)),
    "faults_4": ("4 faults", dict(n_faults=4)),
    "xrf_poor": ("Field XRF without good calibration (error 0.50, offset 0.40)",
                 dict(probe_pxrf_logsd=0.50, probe_pxrf_bias_sd=0.40)),
}
# every setup runs with the head-on traffic fix, so step 9's runs (without it) are not the reference here
SETUPS = {n: (label, {**over, "swap_relocating": True}) for n, (label, over) in SETUPS.items()}
# waste a crewed mine would move: widening the stope to its minimum width, plus development drives
CREW_WIDTHS_M = (1.5, 2.4)      # Bokan's assumed mining width; Lucky Friday's narrowest
CREW_DEVELOPMENT = 0.38         # t of development waste per t of ore, Lucky Friday life-of-mine plan


def one(args):
    step9.SETUPS.update(SETUPS)     # worker processes import step9 fresh
    return step9.one(args)


def vein_widths(cfg):
    """True width (m) of every productive half-metre step along the veins, across the vein, above cut-off."""
    import numpy as np
    from sim.mine_map import MineMap
    out = []
    for v in MineMap(cfg, np.random.default_rng(cfg.seed)).veins:
        g = np.maximum(v["grade_along"] / cfg.cutoff_grade, 1.0)
        w = 2 * v["sigma_along"] * np.sqrt(2 * np.log(g)) * cfg.cell_m
        out.extend(w[w > 0])
    return np.array(out)


def crew_waste(widths, stope_m):
    """Tonnes of waste per tonne of vein if a crew mined these widths (ore and waste equally dense)."""
    import numpy as np
    mined = np.maximum(widths, stope_m).sum() / widths.sum()     # t broken in the stope per t of vein
    return (mined - 1.0) + CREW_DEVELOPMENT * mined


def report(out):
    """Waste per tonne of ore at the 80% mark and at the end, against a crewed mine on the same veins."""
    import json
    import numpy as np
    from sim.config import SimConfig
    res = load(out)
    cell_t = SimConfig.realistic().cell_tonnes
    rows = {}
    print(f"{'setup':14s} {'mines':>5s} {'width m':>7s} {'ore t':>6s} {'d>80%':>6s} {'<80%':>4s} {'waste@80':>8s} "
          f"{'waste end':>9s} {'crew1.5':>7s} {'crew2.4':>7s} {'beats1.5':>8s} {'beats2.4':>8s} {'found':>6s} {'mined':>6s}")
    for name, (label, over) in SETUPS.items():
        runs = res.get(name, {})
        if not runs:
            continue
        w80, wend, crew, d80, med_w = [], [], [], [], []
        for s, r in sorted(runs.items()):
            ore = np.array(r["series"]["ore_t"])
            waste = np.array(r["series"]["cells_dug"]) * cell_t - ore
            if not ore.size:        # shorter than one progress sample (quick checks only)
                continue
            d = days_to(r, 80)
            i = int(round(d * 1440 / SERIES_EVERY)) - 1 if np.isfinite(d) else None
            w80.append(waste[i] / ore[i] if i is not None and ore[i] > 0 else np.nan)
            wend.append(waste[-1] / ore[-1] if ore[-1] > 0 else np.nan)
            w = vein_widths(SimConfig.realistic(seed=s, **over))
            crew.append([crew_waste(w, c) for c in CREW_WIDTHS_M])
            d80.append(d)
            med_w.append(np.median(w))
        if not crew:
            continue
        crew, w80 = np.array(crew), np.array(w80)
        # a mine that never reaches 80% counts as a loss, and as endless waste in the median: leaving it out
        # would make a setup look better the more often it fails
        beats = [int((w80 < crew[:, k]).sum()) for k in range(2)]
        S = lambda k, rr=runs: float(np.median([r["summary"][k] for r in rr.values()]))  # noqa: E731
        rows[name] = dict(label=label, mines=len(runs), vein_width_m=float(np.median(med_w)),
                          slice_ore_t=float(np.median([r["slice_ore_t"] for r in runs.values()])),
                          days_to_80=float(np.median(d80)), mines_not_at_80=int(np.isinf(d80).sum()),
                          waste_at_80=float(np.median(np.where(np.isfinite(w80), w80, np.inf))), waste_end=float(np.nanmedian(wend)),
                          crew_waste_1_5=float(np.median(crew[:, 0])), crew_waste_2_4=float(np.median(crew[:, 1])),
                          mines_beating_crew_1_5=beats[0], mines_beating_crew_2_4=beats[1],
                          ore_found_pct=S("ore_found_pct"), ore_mined_pct=S("ore_cells_mined_pct"),
                          oxide_kg=S("kg_treo_recovered"))
        r = rows[name]
        print(f"{name:14s} {r['mines']:5d} {r['vein_width_m']:7.2f} {r['slice_ore_t']:6.0f} {r['days_to_80']:6.2f} "
              f"{r['mines_not_at_80']:4d} {r['waste_at_80']:8.2f} {r['waste_end']:9.2f} {r['crew_waste_1_5']:7.2f} "
              f"{r['crew_waste_2_4']:7.2f} {beats[0]:5d}/{r['mines']:<2d} {beats[1]:5d}/{r['mines']:<2d} "
              f"{r['ore_found_pct']:5.0f}% {r['ore_mined_pct']:5.0f}%")
    Path(out).with_suffix(".json").write_text(json.dumps(rows, indent=1))
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    ap.add_argument("--setups", nargs="+", default=list(SETUPS))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=str(ROOT / "runs/step10"))
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    if not a.report:
        ticks = int(a.days * 1440)
        # widths first, mine by mine, so a batch cut short still answers the main question
        jobs = [(s, n, ticks, a.out) for n in a.setups for s in a.seeds if not Path(a.out, f"{n}__{s}.json").exists()]
        print(f"{len(jobs)} runs on {a.workers} workers, started {time.strftime('%H:%M')}", flush=True)
        failed = 0
        with ProcessPoolExecutor(a.workers) as ex:
            futs = {ex.submit(one, j): j for j in jobs}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    n, s, sec = f.result()
                    print(f"{time.strftime('%H:%M')} {i}/{len(jobs)} {n} seed {s} {sec:.0f} s", flush=True)
                except Exception as e:      # one bad mine must not sink the batch
                    failed += 1
                    print(f"{time.strftime('%H:%M')} {i}/{len(jobs)} FAILED {futs[f][1]} seed {futs[f][0]}: {e!r}", flush=True)
        print(f"finished {time.strftime('%H:%M')}, {failed} failed", flush=True)
    report(a.out)
