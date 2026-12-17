"""Step 8 of the realism pass: honest exploration.

Steps 1-7 gave the swarm a kind world: smooth, continuous veins with one starting near the portal,
and probe holes whose readings came back instantly and unbiased. Step 8 takes both away and asks
what exploration really costs:

- rough geology: faults offset the veins, barren gaps, pinch-and-swell, nugget scatter, and no
  guarantee that a vein starts beside the portal
- honest probes: chips read on the spot by a portable XRF (noisy, each scout's analyser off by its
  own factor), or bagged and sent to the lab (good, but back 36 h later)
- a head start that real mines have: surface drill holes aimed at where the veins were mapped
  before faulting moved them

New KPIs: probe metres drilled per tonne of ore delivered, waste tonnes per tonne of ore, and days
until the first 10% of the slice's ore metal reaches the plant (how long the swarm searches).

Every setup runs on the same 20 mines (default 14 days, since rough mines are slower). Each finished
run is saved on its own in runs/step8/<setup>__<seed>.json, so an interrupted batch resumes.

    venv/bin/python scripts/step8.py                      # 220 runs, ~3 h on 10 cores
    venv/bin/python scripts/step8.py --report             # table + runs/step8.png
    venv/bin/python scripts/step8.py --days 0.2 --seeds 42 3 --out runs/step8_smoke   # quick check

Illustrative model: fault offsets, barren share and the pXRF error are estimates (see
docs/scale_sheet.md), not fitted to a real deposit.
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

from step7 import SEEDS, SERIES_EVERY, days_to, fleet, load, mined_curve  # noqa: E402

ROUGH = dict(geology="rough", vein_near_portal=False)
PXRF = dict(ROUGH, probe_assay="pxrf")
SETUPS = {   # name: (label, overrides of the realistic preset)
    "base": ("Step 7 world: smooth veins, instant probe results", {}),
    "smooth_pxrf": ("Smooth veins, pXRF probes", dict(probe_assay="pxrf")),
    "rough": ("Rough geology, instant probe results", ROUGH),
    "rough_pxrf": ("Rough geology, pXRF probes", PXRF),
    "rough_lab": ("Rough geology, probes to the lab (36 h)", dict(ROUGH, probe_assay="lab")),
    "rough_pxrf_slow": ("Rough, pXRF, probes drilled at half speed", dict(PXRF, probe_ticks_per_cell=8)),
    "rough_pxrf_2m": ("Rough, pXRF, 2 m probe holes (vs 4 m)", dict(PXRF, probe_len_cells=4)),
    "rough_no_probes": ("Rough geology, no probe holes", dict(ROUGH, scout_probes=False)),
    "rough_pxrf_holes": ("Rough, pXRF, surface holes every 15 m", dict(PXRF, surface_hole_spacing_m=15.0)),
    "rough_pxrf_scout": ("Rough, pXRF, one more scout", dict(PXRF, add_scouts=1)),
    "rough_pxrf_1scout": ("Rough, pXRF, one scout fewer", dict(PXRF, add_scouts=-1)),
    "rough_pxrf_floor": ("Rough, pXRF, map no longer biased low", dict(PXRF, noise_floor_grade=0.15)),
}


def one(args):
    seed, name, ticks, out = args
    from sim.config import KIND_WORLD, SimConfig
    from sim.simulation import Simulation
    t0 = time.time()
    over = dict(SETUPS[name][1])
    add = over.pop("add_scouts", 0)
    if add:   # the default fleet plus extra scouts (diggers, haulers and bays unchanged)
        d = SimConfig.realistic()
        sc = int(round(d.n_robots * d.scout_fraction))
        over.update(fleet(sc + add, d.n_diggers, d.n_robots - sc - d.n_diggers, d.n_bays))
    cfg = SimConfig.realistic(seed=seed, ticks=ticks, **{**KIND_WORLD, **over})
    sim = Simulation(cfg, record_frames=False)
    summary = sim.run()
    m = sim.mine
    ore = m.ore_mask() & ~m.yard
    res = dict(seed=seed, name=name, label=SETUPS[name][0], seconds=round(time.time() - t0, 1), summary=summary,
               slice_ore_t=float(ore.sum() * cfg.cell_tonnes),
               slice_ore_metal_kg=float((m.grade[ore] / 100.0).sum() * cfg.cell_tonnes * 1000.0),
               surface_holes=len(sim.surface_holes),
               series={k: [round(float(r[k]), 3) for r in sim.kpi.rows[SERIES_EVERY - 1::SERIES_EVERY]]
                       for k in ("kg_treo", "metal_fed_kg", "ore_t", "waste_t", "cells_dug", "ore_found_pct")})
    Path(out, f"{name}__{seed}.json").write_text(json.dumps(res, default=float))
    return name, seed, res["seconds"]


def probe_m_per_t(r):
    """Probe metres drilled per tonne of ore delivered to the plant."""
    ore_t = r["series"]["ore_t"][-1]
    return r["summary"].get("sensing", {}).get("probe_m_drilled", 0.0) / ore_t if ore_t > 0 else float("nan")


def waste_per_t(r, cell_t):
    """Tonnes of non-ore rock dug per tonne of ore delivered (drives, crosscuts, dilution, misses)."""
    s = r["series"]
    dug_t = s["cells_dug"][-1] * cell_t
    return (dug_t - s["ore_t"][-1]) / s["ore_t"][-1] if s["ore_t"][-1] > 0 else float("nan")


def report(out):
    import numpy as np
    from scipy.stats import wilcoxon
    from sim.config import SimConfig
    cell_t = SimConfig.realistic().cell_tonnes
    res = load(out)
    ref = res.get("rough_pxrf") or res["base"]
    rows = {}
    print(f"{'setup':20s} {'mines':>5s} {'ore t':>6s} {'oxide':>6s} {'d→10%':>6s} {'d→80%':>6s} {'>end':>4s} "
          f"{'probe m/t':>9s} {'waste t/t':>9s} {'found':>6s} {'mined':>6s} {'<80%':>4s}  vs rough_pxrf")
    for name in SETUPS:
        runs = res.get(name, {})
        seeds = sorted(runs)
        if not seeds:
            continue
        g = lambda f: np.array([f(runs[s]) for s in seeds], dtype=float)  # noqa: E731
        kg = g(lambda r: r["summary"]["kg_treo_recovered"])
        d10, d80 = g(lambda r: days_to(r, 10)), g(lambda r: days_to(r, 80))
        pm, wt = g(probe_m_per_t), g(lambda r: waste_per_t(r, cell_t))
        found = g(lambda r: r["summary"]["ore_found_pct"])
        mined = g(lambda r: r["summary"]["ore_cells_mined_pct"])
        ore_t = g(lambda r: r["slice_ore_t"])
        both = [s for s in seeds if s in ref]
        p, wl = 1.0, (0, 0)
        if name != "rough_pxrf" and both:
            a = np.array([runs[s]["summary"]["kg_treo_recovered"] for s in both])
            b = np.array([ref[s]["summary"]["kg_treo_recovered"] for s in both])
            wl = (int((a > b).sum()), int((a < b).sum()))
            try:
                p = float(wilcoxon(a, b).pvalue) if np.any(a != b) else 1.0
            except ValueError:
                p = 1.0
        med = lambda v: float(np.nanmedian(v)) if np.isfinite(v).any() else float("inf")  # noqa: E731
        row = dict(label=SETUPS[name][0], mines=len(seeds), slice_ore_t_median=float(np.median(ore_t)),
                   oxide_median_kg=float(np.median(kg)), days_to_10_median=med(d10), days_to_80_median=med(d80),
                   mines_not_at_80=int(np.isinf(d80).sum()), probe_m_per_t_median=float(np.nanmedian(pm)),
                   waste_t_per_t_median=float(np.nanmedian(wt)), ore_found_median_pct=float(np.median(found)),
                   ore_mined_median_pct=float(np.median(mined)), mines_under_80_pct_mined=int((mined < 80).sum()),
                   worst_mine_mined_pct=float(mined.min()), won_lost_vs_rough_pxrf=wl, p_vs_rough_pxrf=p)
        rows[name] = row
        print(f"{name:20s} {len(seeds):5d} {row['slice_ore_t_median']:6.0f} {row['oxide_median_kg']:6.0f} "
              f"{row['days_to_10_median']:6.2f} {row['days_to_80_median']:6.2f} {row['mines_not_at_80']:4d} "
              f"{row['probe_m_per_t_median']:9.2f} {row['waste_t_per_t_median']:9.2f} {row['ore_found_median_pct']:5.0f}% "
              f"{row['ore_mined_median_pct']:5.0f}% {row['mines_under_80_pct_mined']:4d}  {wl[0]:2d}/{wl[1]:<2d} p={p:.3f}")
    Path(out, "..", "step8.json").resolve().write_text(json.dumps(rows, indent=1))
    return rows


def figure(res, path, days):
    import numpy as np
    import matplotlib.pyplot as plt
    from sim.config import SimConfig
    from viz import style as S
    S.apply()
    cell_t = SimConfig.realistic().cell_tonnes
    seeds = sorted(set().union(*[set(v) for v in res.values()]))
    BLUE, ORANGE, GREEN, PINK, AMBER, GREY = "#3987e5", "#d95926", "#199e70", "#d55181", "#c98500", "#898781"
    fig = plt.figure(figsize=(13.2, 8.8), dpi=110)
    fig.text(0.015, 0.966, "STEP 8: WHAT EXPLORATION REALLY COSTS", fontsize=13, weight="bold", color=S.INK)
    fig.text(0.015, 0.938, f"{len(seeds)} mines × {days:g} days per setup · same mines for every setup · "
             "dot = a mine, bar = median · illustrative model", fontsize=8.5, color=S.MUTED)
    gs = fig.add_gridspec(2, 3, left=0.105, right=0.975, top=0.86, bottom=0.07, hspace=0.58, wspace=0.62)
    rng = np.random.default_rng(0)
    CAP = days + 0.6

    def title(ax, t, sub):
        ax.set_title(t, loc="left", fontsize=10, pad=20)
        ax.text(0, 1.035, sub, transform=ax.transAxes, fontsize=7.5, color=S.MUTED)

    def strip(ax, rows, f, xlim, xticks, fmt):
        rows = [r for r in rows if r[0] in res]
        for i, (n, lab, col) in enumerate(rows):
            v = np.array([f(res[n][s]) for s in sorted(res[n])], dtype=float)
            v = v[~np.isnan(v)]
            if not v.size:
                continue
            ax.scatter(np.clip(v, *xlim), i + rng.uniform(-0.14, 0.14, len(v)), s=26, color=col,
                       edgecolor=S.SURFACE, linewidth=1.2, zorder=3)
            med = np.median(v)
            ax.plot([min(med, xlim[1])] * 2, [i - 0.3, i + 0.3], color=S.INK, linewidth=2, zorder=4)
            ax.text(xlim[1] + 0.03 * (xlim[1] - xlim[0]), i, fmt(med, v), fontsize=6.8, color=S.INK_2, va="center")
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([lab for _, lab, _ in rows], fontsize=7.3, color=S.INK_2)
        ax.set_ylim(len(rows) - 0.45, -0.55)
        ax.set_xlim(xlim[0], xlim[1] + 0.32 * (xlim[1] - xlim[0]))
        ax.set_xticks(xticks)
        ax.grid(axis="y", visible=False)

    WORLDS = [("base", "Smooth, instant\n(step 7)", GREY), ("smooth_pxrf", "Smooth, pXRF", GREY),
              ("rough", "Rough, instant", BLUE), ("rough_pxrf", "Rough, pXRF", ORANGE),
              ("rough_lab", "Rough, lab 36 h", PINK), ("rough_no_probes", "Rough, no probes", AMBER)]
    LEVERS = [("rough_pxrf", "Rough, pXRF", ORANGE), ("rough_pxrf_slow", "+ probes at\nhalf speed", ORANGE),
              ("rough_pxrf_2m", "+ 2 m probes\n(vs 4 m)", ORANGE),
              ("rough_pxrf_holes", "+ surface holes\nevery 15 m", GREEN), ("rough_pxrf_scout", "+ one more\nscout", AMBER),
              ("rough_pxrf_1scout", "+ one scout\nfewer", AMBER),
              ("rough_pxrf_floor", "+ map not\nbiased low", BLUE)]

    # --- A: progress curves
    ax = fig.add_subplot(gs[0, 0])
    for n, lab, col in [("base", "Smooth, instant (step 7)", GREY), ("rough", "Rough, instant", BLUE),
                        ("rough_pxrf", "Rough, pXRF", ORANGE), ("rough_lab", "Rough, lab 36 h", PINK),
                        ("rough_no_probes", "Rough, no probes", AMBER)]:
        curves = [mined_curve(r) for r in res.get(n, {}).values() if r.get("series")]
        if not curves:
            continue
        L = min(len(c) for c in curves)
        c = np.array([x[:L] for x in curves])
        t = (np.arange(L) + 1) * SERIES_EVERY / 1440
        ax.plot(t, np.median(c, 0), color=col, linewidth=2, label=lab,
                linestyle=(0, (3, 2)) if n == "base" else "-")
        if n == "rough_pxrf":
            ax.fill_between(t, *np.percentile(c, [25, 75], 0), color=col, alpha=0.12, linewidth=0)
    ax.axhline(80, color=S.MUTED, linewidth=1, linestyle=(0, (3, 3)))
    ax.set_xlim(0, days); ax.set_ylim(0, 100)
    ax.set_xlabel("day"); ax.set_ylabel("% of the ore metal delivered")
    ax.legend(loc="lower right", fontsize=6.8)
    title(ax, "HOW FAST THE SLICE GETS MINED", "median of the mines · band = middle half, rough + pXRF")

    # --- B: days until the first 10% (the search)
    ax = fig.add_subplot(gs[0, 1])
    strip(ax, WORLDS, lambda r: days_to(r, 10), (0, CAP), list(range(0, int(days) + 1, 2)),
          lambda m, v: (f"{m:.1f} d" if np.isfinite(m) else "never") + (f" ({int(np.isinf(v).sum())} never)" if np.isinf(v).any() else ""))
    ax.set_xlabel("days until 10% of the ore metal is delivered")
    title(ax, "HOW LONG THE SWARM SEARCHES", f"right edge = not within {days:g} days")

    # --- C: days to 80%, worlds and levers
    ax = fig.add_subplot(gs[0, 2])
    strip(ax, WORLDS[2:] + LEVERS[1:], lambda r: days_to(r, 80), (0, CAP), list(range(0, int(days) + 1, 2)),
          lambda m, v: (f"{m:.1f} d" if np.isfinite(m) else "> end") + (f" ({int(np.isinf(v).sum())} >end)" if np.isinf(v).any() else ""))
    ax.set_xlabel("days until 80% of the ore metal is delivered")
    title(ax, "DAYS TO MINE OUT A SLICE", "fewer is better · levers vs rough + pXRF")

    # --- D: probe metres per tonne of ore
    ax = fig.add_subplot(gs[1, 0])
    rows = [r for r in WORLDS + LEVERS[1:] if r[0] != "rough_no_probes"]
    strip(ax, rows, probe_m_per_t, (0, 12), [0, 3, 6, 9, 12], lambda m, v: f"{m:.1f} m/t")
    ax.set_xlabel("probe metres per tonne of ore delivered")
    title(ax, "EXPLORATION DRILLING PER TONNE", "what the map costs in drill metres · right edge = off scale")

    # --- E: waste per tonne of ore
    ax = fig.add_subplot(gs[1, 1])
    strip(ax, WORLDS + LEVERS[1:], lambda r: waste_per_t(r, cell_t), (0, 6), [0, 2, 4, 6], lambda m, v: f"{m:.2f} t/t")
    ax.set_xlabel("waste tonnes per tonne of ore delivered")
    title(ax, "WASTE PER TONNE OF ORE", "drives, crosscuts, dilution, misses · right edge = off scale")

    # --- F: fragile mines
    ax = fig.add_subplot(gs[1, 2])
    strip(ax, WORLDS + LEVERS[1:], lambda r: r["summary"]["ore_cells_mined_pct"], (0, 100), [0, 25, 50, 75, 100],
          lambda m, v: f"{int((v < 80).sum())} below 80%")
    ax.set_xlabel("% of the ore cells mined by the end")
    title(ax, "FRAGILE MINES", "mines where part of the vein was never found")
    fig.savefig(path, facecolor=S.PAGE)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=14.0)
    ap.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    ap.add_argument("--setups", nargs="+", default=list(SETUPS))
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "runs" / "step8"))
    ap.add_argument("--report", action="store_true", help="compare the finished runs; run nothing")
    a = ap.parse_args()
    out = Path(a.out)
    if a.report:
        report(out)
        figure(load(out), str(out.parent / f"{out.name}.png"), a.days)
        print(f"figure: {out.parent / (out.name + '.png')}")
        return
    out.mkdir(parents=True, exist_ok=True)
    ticks = int(a.days * 1440)
    jobs = [(s, n, ticks, str(out)) for s in a.seeds for n in a.setups if not (out / f"{n}__{s}.json").exists()]
    print(f"{len(jobs)} runs to do ({len(a.seeds) * len(a.setups) - len(jobs)} already done)", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(one, j) for j in jobs]
        for k, f in enumerate(as_completed(futs), 1):
            name, seed, secs = f.result()
            print(f"[{k}/{len(jobs)}] {name} seed {seed}: {secs:.0f}s  (elapsed {(time.time() - t0) / 60:.0f} min)",
                  flush=True)


if __name__ == "__main__":
    main()
