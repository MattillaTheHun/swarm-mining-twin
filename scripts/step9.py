"""Step 9 of the realism pass: the re-baseline.

Step 8 showed that steps 1-7 ran in a kind world: smooth veins with one beside the portal, and probe
results that came back instantly and unbiased. From step 9 the realistic preset uses the honest world
by default (rough geology, probe chips read by portable XRF, the map no longer biased low). This
script re-checks the main lessons of steps 7 and 8 in that world:

- fleet: do haulers still set the pace, does a third digger, scout or charging bay help?
- rules: pheromones, the old smell rule, plant feedback, ideal comms
- power: all-battery fleets vs tethered diggers
- exploration: probes off, probes to the lab, shorter probes, surface holes, the old map bias

Every setup runs on the same 20 mines for 14 days. Each finished run is saved on its own in
runs/step9/<setup>__<seed>.json, so an interrupted batch resumes where it stopped.

    venv/bin/python scripts/step9.py                      # 360 runs, ~6 h on 10 cores
    venv/bin/python scripts/step9.py --report             # table + runs/step9.png
    venv/bin/python scripts/step9.py --days 0.2 --seeds 42 3 --out runs/step9_smoke   # quick check

Illustrative model: see docs/scale_sheet.md for where each number comes from.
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
from step8 import probe_m_per_t, waste_per_t  # noqa: E402

SETUPS = {   # name: (label, overrides of the realistic preset, which is now the honest world)
    "base": ("Default: honest world, 2 scouts, 2 diggers, 4 haulers, 1 bay", {}),
    # fleet
    "haulers_3": ("3 haulers", fleet(2, 2, 3)),
    "haulers_6": ("6 haulers", fleet(2, 2, 6)),
    "diggers_3": ("3 diggers", fleet(2, 3, 4)),
    "scouts_1": ("1 scout", fleet(1, 2, 4)),
    "scouts_3": ("3 scouts", fleet(3, 2, 4)),
    "bays_2": ("2 charging bays", fleet(2, 2, 4, bays=2)),
    # rules
    "no_pheromones": ("Pheromones off", dict(pheromone_weight=0.0)),
    "old_smell": ("Old rule: trail smell alone can open a face", dict(pheromone_opens_faces=True)),
    "no_feedback": ("Plant feedback off", dict(feedback=False)),
    "ideal_comms": ("Ideal comms (map shared instantly)", dict(comms="ideal")),
    # power
    "battery": ("All battery (no tethers)", dict(power_mode="battery")),
    "battery_2030": ("All battery, 2030 packs", dict(power_mode="battery_2030")),
    # exploration
    "no_probes": ("No probe holes", dict(scout_probes=False)),
    "lab_probes": ("Probe chips to the lab (36 h)", dict(probe_assay="lab")),
    "probes_2m": ("2 m probe holes (vs 4 m)", dict(probe_len_cells=4)),
    "surface_holes": ("Surface holes every 15 m", dict(surface_hole_spacing_m=15.0)),
    "old_map_bias": ("Old error model (map biased low)", dict(noise_floor_grade=0.0)),
}
SERIES_KEYS = ("kg_treo", "metal_fed_kg", "ore_t", "waste_t", "cells_dug", "ore_found_pct")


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
               surface_holes=len(sim.surface_holes),
               series={k: [round(float(r[k]), 3) for r in sim.kpi.rows[SERIES_EVERY - 1::SERIES_EVERY]]
                       for k in SERIES_KEYS})
    Path(out, f"{name}__{seed}.json").write_text(json.dumps(res, default=float))
    return name, seed, res["seconds"]


def report(out):
    """Each setup against the new default, mine by mine (paired Wilcoxon on oxide recovered)."""
    import numpy as np
    from scipy.stats import wilcoxon
    from sim.config import SimConfig
    cell_t = SimConfig.realistic().cell_tonnes
    res = load(out)
    base = res["base"]
    rows = {}
    print(f"{'setup':15s} {'mines':>5s} {'ore t':>5s} {'oxide':>6s} {'Δoxide':>7s} {'won/lost':>8s} {'p':>6s} "
          f"{'d→10%':>6s} {'d→80%':>6s} {'Δd80':>6s} {'slow/fast':>9s} {'p days':>6s} {'>end':>4s} {'probe m/t':>9s} {'waste t/t':>9s} "
          f"{'found':>6s} {'mined':>6s} {'<80%':>4s} {'worst':>6s}")
    for name in SETUPS:
        runs = res.get(name, {})
        seeds = sorted(s for s in runs if s in base)
        if not seeds:
            continue
        g = lambda f, rr=runs: np.array([f(rr[s]) for s in seeds], dtype=float)  # noqa: E731
        kg, kg0 = g(lambda r: r["summary"]["kg_treo_recovered"]), g(lambda r: r["summary"]["kg_treo_recovered"], base)
        with np.errstate(invalid="ignore", divide="ignore"):   # a mine with no oxide yet: no % change
            ch = np.where(kg0 > 0, 100.0 * (kg / kg0 - 1), np.nan)
        try:
            p = float(wilcoxon(kg, kg0).pvalue) if name != "base" and np.any(kg != kg0) else 1.0
        except ValueError:
            p = 1.0
        d10, d80, d80_0 = g(lambda r: days_to(r, 10)), g(lambda r: days_to(r, 80)), g(lambda r: days_to(r, 80), base)
        with np.errstate(invalid="ignore"):   # both never at 80%: no change
            dd = np.where(np.isinf(d80) & np.isinf(d80_0), 0.0, d80 - d80_0)
        # paired test on days to 80% too (oxide after two weeks saturates); a mine not at 80% counts as just past the end
        last = max(len(r["series"]["metal_fed_kg"]) for r in runs.values()) * SERIES_EVERY / 1440
        a80, b80 = np.where(np.isinf(d80), last + 0.25, d80), np.where(np.isinf(d80_0), last + 0.25, d80_0)
        try:
            p_days = float(wilcoxon(a80, b80).pvalue) if name != "base" and np.any(a80 != b80) else 1.0
        except ValueError:
            p_days = 1.0
        mined = g(lambda r: r["summary"]["ore_cells_mined_pct"])
        med = lambda v: float(np.nanmedian(v)) if np.isfinite(v).any() or np.isinf(v).any() else float("nan")  # noqa: E731
        row = dict(label=SETUPS[name][0], mines=len(seeds), robots=runs[seeds[0]]["summary"]["robots"],
                   slice_ore_t_median=float(np.median(g(lambda r: r["slice_ore_t"]))),
                   oxide_median_kg=float(np.median(kg)), oxide_change_median_pct=float(np.nanmedian(ch)) if np.isfinite(ch).any() else 0.0,
                   oxide_change_total_pct=float(100 * (kg.sum() / max(kg0.sum(), 1e-9) - 1)),
                   won=int((kg > kg0).sum()), lost=int((kg < kg0).sum()), p=p,
                   days_to_10_median=med(d10), days_to_80_median=med(d80), days_change_median=med(dd), p_days=p_days,
                   slower_faster_days=(int((a80 > b80).sum()), int((a80 < b80).sum())),
                   mines_not_at_80=int(np.isinf(d80).sum()),
                   probe_m_per_t_median=float(np.nanmedian(g(probe_m_per_t))),
                   waste_t_per_t_median=float(np.nanmedian(g(lambda r: waste_per_t(r, cell_t)))),
                   ore_found_median_pct=float(np.median(g(lambda r: r["summary"]["ore_found_pct"]))),
                   ore_mined_median_pct=float(np.median(mined)), mines_under_80_pct_mined=int((mined < 80).sum()),
                   worst_mine_mined_pct=float(mined.min()))
        row["robot_days_per_slice"] = row["robots"] * row["days_to_80_median"]
        rows[name] = row
        print(f"{name:15s} {len(seeds):5d} {row['slice_ore_t_median']:5.0f} {row['oxide_median_kg']:6.0f} "
              f"{row['oxide_change_median_pct']:+6.1f}% {row['won']:3d}/{row['lost']:<4d} {p:6.3f} "
              f"{row['days_to_10_median']:6.2f} {row['days_to_80_median']:6.2f} {row['days_change_median']:+6.2f} "
              f"{row['slower_faster_days'][0]:4d}/{row['slower_faster_days'][1]:<4d} {p_days:6.3f} "
              f"{row['mines_not_at_80']:4d} {row['probe_m_per_t_median']:9.2f} {row['waste_t_per_t_median']:9.2f} "
              f"{row['ore_found_median_pct']:5.0f}% {row['ore_mined_median_pct']:5.0f}% "
              f"{row['mines_under_80_pct_mined']:4d} {row['worst_mine_mined_pct']:5.0f}%")
    Path(out, "..", f"{Path(out).name}.json").resolve().write_text(json.dumps(rows, indent=1))
    return rows


def figure(res, path, days, kind=None):
    """kind: step 8's runs of the kind world ({seed: result}), drawn for the before/after, if available."""
    import numpy as np
    import matplotlib.pyplot as plt
    from viz import style as S
    S.apply()
    base = res["base"]
    seeds = sorted(base)
    BLUE, ORANGE, GREEN, PINK, AMBER, GREY = "#3987e5", "#d95926", "#199e70", "#d55181", "#c98500", "#898781"
    fig = plt.figure(figsize=(13.2, 8.8), dpi=110)
    fig.text(0.015, 0.966, "STEP 9: THE HONEST WORLD BECOMES THE DEFAULT. DO THE LESSONS HOLD?", fontsize=13,
             weight="bold", color=S.INK)
    fig.text(0.015, 0.938, f"{len(seeds)} mines × {days:g} days per setup · rough geology, pXRF probe chips · "
             "same mines for every setup · dot = a mine, bar = median · illustrative model", fontsize=8.5, color=S.MUTED)
    gs = fig.add_gridspec(2, 3, left=0.105, right=0.975, top=0.86, bottom=0.07, hspace=0.58, wspace=0.62)
    rng = np.random.default_rng(0)
    CAP = days + 0.6

    def title(ax, t, sub):
        ax.set_title(t, loc="left", fontsize=10, pad=20)
        ax.text(0, 1.035, sub, transform=ax.transAxes, fontsize=7.5, color=S.MUTED)

    def strip(ax, rows, f, xlim, xticks, fmt, zero=None):
        rows = [r for r in rows if r[0] in res]
        for i, (n, lab, col) in enumerate(rows):
            v = np.array([f(n, s) for s in seeds if s in res[n]], dtype=float)
            v = v[~np.isnan(v)]
            if not v.size:
                continue
            ax.scatter(np.clip(v, *xlim), i + rng.uniform(-0.14, 0.14, len(v)), s=26, color=col,
                       edgecolor=S.SURFACE, linewidth=1.2, zorder=3)
            med = np.median(v)
            ax.plot([min(med, xlim[1])] * 2, [i - 0.3, i + 0.3], color=S.INK, linewidth=2, zorder=4)
            ax.text(xlim[1] + 0.03 * (xlim[1] - xlim[0]), i, fmt(med, v), fontsize=6.8, color=S.INK_2, va="center")
        if zero is not None:
            ax.axvline(zero, color=S.MUTED, linewidth=1)
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([lab for _, lab, _ in rows], fontsize=7.3, color=S.INK_2)
        ax.set_ylim(len(rows) - 0.45, -0.55)
        ax.set_xlim(xlim[0], xlim[1] + 0.32 * (xlim[1] - xlim[0]))
        ax.set_xticks(xticks)
        ax.grid(axis="y", visible=False)

    d80 = lambda n, s: days_to(res[n][s], 80)  # noqa: E731
    dticks = list(range(0, int(days) + 1, 2))

    def fmt_days(m, v):
        late = int(np.isinf(v).sum())
        return (f"{m:.1f} d" if np.isfinite(m) else "> end") + (f" ({late} >end)" if late else "")

    # --- A: progress curves, kind world vs honest world, and the hauler lever
    ax = fig.add_subplot(gs[0, 0])
    curves_by = [("kind", "Kind world (steps 1-8)", GREY, kind or {}),
                 ("haulers_3", "3 haulers", PINK, res.get("haulers_3", {})),
                 ("base", "Honest default (4 haulers)", BLUE, base),
                 ("haulers_6", "6 haulers", GREEN, res.get("haulers_6", {}))]
    for n, lab, col, runs in curves_by:
        curves = [mined_curve(r) for r in runs.values() if r.get("series")]
        if not curves:
            continue
        L = min(len(c) for c in curves)
        c = np.array([x[:L] for x in curves])
        t = (np.arange(L) + 1) * SERIES_EVERY / 1440
        ax.plot(t, np.median(c, 0), color=col, linewidth=2, label=lab, linestyle=(0, (3, 2)) if n == "kind" else "-")
        if n == "base":
            ax.fill_between(t, *np.percentile(c, [25, 75], 0), color=col, alpha=0.12, linewidth=0)
    ax.axhline(80, color=S.MUTED, linewidth=1, linestyle=(0, (3, 3)))
    ax.set_xlim(0, days); ax.set_ylim(0, 100)
    ax.set_xlabel("day"); ax.set_ylabel("% of the ore metal delivered")
    ax.legend(loc="lower right", fontsize=6.8)
    title(ax, "HOW FAST THE SLICE GETS MINED", "median of the mines · band = middle half, honest default")

    # --- B: fleet levers
    ax = fig.add_subplot(gs[0, 1])
    strip(ax, [("haulers_3", "3 haulers", PINK), ("base", "4 haulers\n(default)", BLUE), ("haulers_6", "6 haulers", GREEN),
               ("diggers_3", "3 diggers", ORANGE), ("scouts_1", "1 scout", AMBER), ("scouts_3", "3 scouts", AMBER),
               ("bays_2", "2 charging bays", PINK)], d80, (0, CAP), dticks, fmt_days)
    ax.set_xlabel("days until 80% of the ore metal is delivered")
    title(ax, "FLEET MIX: DAYS TO MINE OUT A SLICE", "fewer is better · right edge = not within the run")

    # --- C: where each role's time goes (default fleet)
    ax = fig.add_subplot(gs[0, 2])
    acts = ["travel", "dig", "haul", "charging", "queue", "blocked", "idle"]
    roles = ("scout", "digger", "hauler")
    split = {ro: [np.median([base[s]["summary"]["role_time_split_pct"].get(ro, {}).get(
        a if a != "dig" or ro != "scout" else "probe", 0.0) for s in seeds]) for a in acts] for ro in roles}
    left = np.zeros(len(roles))
    for k, a in enumerate(acts):
        vals = np.array([split[ro][k] for ro in roles])
        ax.barh(range(len(roles)), vals, left=left, height=0.5, color=S.STATE_COLORS[a],
                label=S.STATE_LABELS[a] if a != "dig" else "Digging / probing", edgecolor=S.SURFACE, linewidth=1.5)
        for i, (v, l) in enumerate(zip(vals, left)):
            if v >= 9:
                ax.text(l + v / 2, i, f"{v:.0f}", ha="center", va="center", fontsize=7, color=S.PAGE)
        left += vals
    ax.set_yticks(range(len(roles)), ["Scouts", "Diggers", "Haulers"], fontsize=8)
    ax.set_ylim(len(roles) - 0.5, -0.5); ax.set_xlim(0, 100)
    ax.set_xlabel("% of each role's time (median mine)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.42, -0.17), ncol=4, fontsize=6.3, handlelength=1, columnspacing=0.8)
    title(ax, "WHERE THE DEFAULT FLEET'S TIME GOES", f"median of {len(seeds)} mines over {days:g} days")

    # --- D: the rules
    ax = fig.add_subplot(gs[1, 0])
    strip(ax, [("base", "Default", BLUE), ("no_pheromones", "Pheromones off", AMBER),
               ("old_smell", "Old smell rule", GREEN), ("no_feedback", "Plant feed-\nback off", PINK),
               ("ideal_comms", "Ideal comms", GREY)], d80, (0, CAP), dticks, fmt_days)
    ax.set_xlabel("days until 80% of the ore metal is delivered")
    title(ax, "THE RULES, RE-CHECKED", "same mines, one rule changed at a time")

    # --- E: exploration
    ax = fig.add_subplot(gs[1, 1])
    strip(ax, [("base", "Default (4 m probes,\npXRF chips)", BLUE), ("no_probes", "No probe holes", AMBER),
               ("lab_probes", "Chips to the\nlab (36 h)", PINK), ("probes_2m", "2 m probes", ORANGE),
               ("surface_holes", "+ surface holes\nevery 15 m", GREEN), ("old_map_bias", "Old map bias\n(biased low)", GREY)],
          d80, (0, CAP), dticks, fmt_days)
    ax.set_xlabel("days until 80% of the ore metal is delivered")
    title(ax, "EXPLORATION, RE-CHECKED", "probes and the map-bias fix in the honest world")

    # --- F: power
    def pct(n, s):
        k0 = base[s]["summary"]["kg_treo_recovered"]
        return 100.0 * (res[n][s]["summary"]["kg_treo_recovered"] / max(k0, 1e-9) - 1)

    ax = fig.add_subplot(gs[1, 2])
    strip(ax, [("battery", "All battery\n(today's packs)", ORANGE), ("battery_2030", "All battery,\n2030 packs", AMBER)],
          pct, (-100, 0), [-100, -75, -50, -25, 0], lambda m, v: f"median {m:+.0f}%", zero=0)
    ax.set_xlabel("% change in oxide vs tethered diggers")
    title(ax, "POWER: WHY THE DIGGERS ARE TETHERED", "each mine vs itself with the hybrid fleet")
    fig.savefig(path, facecolor=S.PAGE)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=14.0)
    ap.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    ap.add_argument("--setups", nargs="+", default=list(SETUPS))
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "runs" / "step9"))
    ap.add_argument("--kind", default=str(ROOT / "runs" / "step8"), help="step 8 runs, for the kind-world curve")
    ap.add_argument("--report", action="store_true", help="compare the finished runs; run nothing")
    a = ap.parse_args()
    out = Path(a.out)
    if a.report:
        report(out)
        kind = load(a.kind).get("base") if Path(a.kind).exists() else None
        png = out.parent / f"{out.name}.png"
        figure(load(out), str(png), a.days, kind)
        print(f"figure: {png}")
        return
    out.mkdir(parents=True, exist_ok=True)
    ticks = int(a.days * 1440)
    # seed-major order, so every setup has a few mines done early if the batch is cut short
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
