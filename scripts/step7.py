"""Step 7 of the realism pass: tune the fleet and re-check every rule on the realistic preset.

Every setup runs on the same 20 mines for 7 days. Each finished run is saved on its own, in
runs/step7/<setup>__<seed>.json, so an interrupted batch picks up where it stopped when re-run.

    venv/bin/python scripts/step7.py                        # ~340 runs, ~2 h on 10 cores
    venv/bin/python scripts/step7.py --days 0.05 --seeds 42 --out runs/step7_smoke   # quick check

Setups:
- fleet mix: scouts / diggers / haulers / charging bays around the default 2 / 2 / 4 / 1
- rules: pheromones off, the old smell rule, plant feedback off
- power: all-battery, battery 2030 (vs the tethered-digger hybrid)
- comms: ideal (vs the map living at the portal, the realistic default)

Illustrative model.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SEEDS = [42, 1, 2, 3, 4, 5, 6, 7, 8] + list(range(9, 20))
SERIES_EVERY = 360   # ticks (6 h) between progress samples


def fleet(scouts, diggers, haulers, bays=1):
    n = scouts + diggers + haulers
    return dict(n_robots=n, scout_fraction=scouts / n, n_diggers=diggers, n_bays=bays)


SETUPS = {   # name: (label, overrides of the realistic preset)
    "base": ("Default: 2 scouts, 2 diggers, 4 haulers, 1 bay", fleet(2, 2, 4)),
    "haulers_2": ("2 haulers", fleet(2, 2, 2)),
    "haulers_3": ("3 haulers", fleet(2, 2, 3)),
    "haulers_5": ("5 haulers", fleet(2, 2, 5)),
    "haulers_6": ("6 haulers", fleet(2, 2, 6)),
    "haulers_8": ("8 haulers", fleet(2, 2, 8)),
    "diggers_1": ("1 digger", fleet(2, 1, 4)),
    "diggers_3": ("3 diggers", fleet(2, 3, 4)),
    "scouts_1": ("1 scout", fleet(1, 2, 4)),
    "scouts_3": ("3 scouts", fleet(3, 2, 4)),
    "bays_2": ("2 charging bays", fleet(2, 2, 4, bays=2)),
    "haulers_6_bays_2": ("6 haulers, 2 bays", fleet(2, 2, 6, bays=2)),
    "no_pheromones": ("Pheromones off", dict(pheromone_weight=0.0)),
    "old_smell": ("Old rule: trail smell alone can open a face", dict(pheromone_opens_faces=True)),
    "no_feedback": ("Plant feedback off", dict(feedback=False)),
    "battery": ("All battery (no tethers)", dict(power_mode="battery")),
    "battery_2030": ("All battery, 2030 packs", dict(power_mode="battery_2030")),
    "ideal_comms": ("Ideal comms (map shared instantly)", dict(comms="ideal")),
}


def one(args):
    seed, name, ticks, out = args
    from sim.config import KIND_WORLD, SimConfig
    from sim.simulation import Simulation
    t0 = time.time()
    sim = Simulation(SimConfig.realistic(seed=seed, ticks=ticks, **{**KIND_WORLD, **SETUPS[name][1]}),
                     record_frames=False)
    summary = sim.run()
    m = sim.mine
    ore = m.ore_mask() & ~m.yard
    res = dict(seed=seed, name=name, label=SETUPS[name][0], seconds=round(time.time() - t0, 1), summary=summary,
               # the slice's ore, so progress can be read as a share of what there was to mine
               slice_ore_t=float(ore.sum() * sim.cfg.cell_tonnes),
               slice_ore_metal_kg=float((m.grade[ore] / 100.0).sum() * sim.cfg.cell_tonnes * 1000.0),
               # progress every SERIES_EVERY ticks: cumulative oxide recovered, metal fed, ore and waste tonnes
               series={k: [round(float(r[k]), 3) for r in sim.kpi.rows[SERIES_EVERY - 1::SERIES_EVERY]]
                       for k in ("kg_treo", "metal_fed_kg", "ore_t", "waste_t", "cells_dug")})
    Path(out, f"{name}__{seed}.json").write_text(json.dumps(res, default=float))
    return name, seed, res["seconds"]


def load(out):
    """{setup: {seed: result}} for every finished run in `out`."""
    res = {}
    for f in Path(out).glob("*__*.json"):
        d = json.loads(f.read_text())
        res.setdefault(d["name"], {})[d["seed"]] = d
    return res


def mined_curve(r):
    """Share of the slice's ore metal delivered to the plant, every SERIES_EVERY ticks (%)."""
    s = r.get("series")
    if not s:
        return None
    import numpy as np
    return 100.0 * np.array(s["metal_fed_kg"]) / max(r["slice_ore_metal_kg"], 1e-9)


def days_to(r, pct=80.0):
    """Days until the plant has received `pct`% of the slice's ore metal (inf: not within the run)."""
    import numpy as np
    c = mined_curve(r)
    if c is None:
        return float("nan")
    hit = np.flatnonzero(c >= pct)
    return float((hit[0] + 1) * SERIES_EVERY / 1440) if hit.size else float("inf")


def report(out):
    """Paired comparison of every setup against the default fleet, mine by mine."""
    import numpy as np

    def nanmed(v):   # median that skips runs without a progress series (nan); inf = never reached
        v = v[~np.isnan(v)]
        return float(np.median(v)) if v.size else float("nan")
    from scipy.stats import wilcoxon
    res = load(out)
    base = res["base"]
    rows = {}
    print(f"{'setup':18s} {'mines':>5s} {'oxide':>6s} {'vs default':>10s} {'won/lost':>8s} {'p':>6s} "
          f"{'days to 80%':>11s} {'Δdays':>6s} {'mines <80% mined':>16s} {'worst':>6s}")
    for name in SETUPS:
        runs = res.get(name, {})
        seeds = sorted(s for s in runs if s in base)
        if not seeds:
            continue
        kg = np.array([runs[s]["summary"]["kg_treo_recovered"] for s in seeds])
        kg0 = np.array([base[s]["summary"]["kg_treo_recovered"] for s in seeds])
        ch = 100.0 * (kg / np.maximum(kg0, 1e-9) - 1)
        try:
            p = float(wilcoxon(kg, kg0).pvalue) if name != "base" and np.any(kg != kg0) else 1.0
        except ValueError:
            p = 1.0
        dd = np.array([days_to(runs[s]) for s in seeds])
        dd0 = np.array([days_to(base[s]) for s in seeds])
        with np.errstate(invalid="ignore"):   # both never at 80%: no change
            dd_change = np.where(np.isinf(dd) & np.isinf(dd0), 0.0, dd - dd0)
        mined = np.array([runs[s]["summary"]["ore_cells_mined_pct"] for s in seeds])
        row = dict(label=SETUPS[name][0], mines=len(seeds), oxide_median_kg=float(np.median(kg)),
                   oxide_change_median_pct=float(np.median(ch)), oxide_change_total_pct=float(100 * (kg.sum() / kg0.sum() - 1)),
                   won=int((kg > kg0).sum()), lost=int((kg < kg0).sum()), p=p,
                   days_to_80_median=nanmed(dd), days_change_median=nanmed(dd_change),
                   mines_under_80_pct_mined=int((mined < 80).sum()), worst_mine_mined_pct=float(mined.min()),
                   robots=runs[seeds[0]]["summary"]["robots"])
        rows[name] = row
        print(f"{name:18s} {len(seeds):5d} {row['oxide_median_kg']:6.0f} {row['oxide_change_median_pct']:+9.1f}% "
              f"{row['won']:3d}/{row['lost']:<3d} {p:6.3f} {row['days_to_80_median']:11.2f} "
              f"{row['days_change_median']:+6.2f} {row['mines_under_80_pct_mined']:16d} {row['worst_mine_mined_pct']:5.0f}%")
    Path(out, "..", "step7.json").resolve().write_text(json.dumps(rows, indent=1))
    return rows


def figure(res, path, days=7.0):
    import numpy as np
    import matplotlib.pyplot as plt
    from viz import style as S
    S.apply()
    base = res["base"]
    seeds = sorted(base)
    BLUE, ORANGE, GREEN, PINK, AMBER, GREY = "#3987e5", "#d95926", "#199e70", "#d55181", "#c98500", "#898781"
    fig = plt.figure(figsize=(13.2, 8.8), dpi=110)
    fig.text(0.015, 0.966, "STEP 7: SIZING THE FLEET AND RE-CHECKING THE RULES ON THE REALISTIC MINE", fontsize=13,
             weight="bold", color=S.INK)
    fig.text(0.015, 0.938, f"{len(seeds)} mines × {days:g} days per setup · same mines for every setup · "
             "dot = a mine, bar = median · illustrative model", fontsize=8.5, color=S.MUTED)
    gs = fig.add_gridspec(2, 3, left=0.085, right=0.975, top=0.86, bottom=0.07, hspace=0.58, wspace=0.5)
    rng = np.random.default_rng(0)
    CAP = days + 0.6        # where mines that never reach 80% in the run are drawn

    def title(ax, t, sub):
        ax.set_title(t, loc="left", fontsize=10, pad=20)
        ax.text(0, 1.035, sub, transform=ax.transAxes, fontsize=7.5, color=S.MUTED)

    def strip(ax, rows, f, xlim, xticks, xlabels, fmt, zero=None):
        for i, (n, lab, col) in enumerate(rows):
            ss = [s for s in seeds if s in res.get(n, {})]
            v = np.array([f(n, s) for s in ss], dtype=float)
            v = v[~np.isnan(v)]
            if not v.size:
                continue
            ax.scatter(np.clip(v, *xlim), i + rng.uniform(-0.14, 0.14, len(v)), s=28, color=col,
                       edgecolor=S.SURFACE, linewidth=1.2, zorder=3)
            med = np.median(v)
            ax.plot([med, med], [i - 0.3, i + 0.3], color=S.INK, linewidth=2, zorder=4)
            ax.text(xlim[1] + 0.03 * (xlim[1] - xlim[0]), i, fmt(med, v), fontsize=6.8, color=S.INK_2, va="center")
        if zero is not None:
            ax.axvline(zero, color=S.MUTED, linewidth=1)
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([lab for _, lab, _ in rows], fontsize=7.5, color=S.INK_2)
        ax.set_ylim(len(rows) - 0.45, -0.55)
        ax.set_xlim(xlim[0], xlim[1] + 0.3 * (xlim[1] - xlim[0]))
        ax.set_xticks(xticks)
        ax.set_xticklabels(xlabels)
        ax.grid(axis="y", visible=False)

    # --- A: progress curves
    ax = fig.add_subplot(gs[0, 0])
    t = None
    for n, lab, col in (("haulers_2", "2 haulers", GREY), ("haulers_3", "3 haulers", PINK),
                        ("base", "4 haulers (default)", BLUE), ("haulers_6", "6 haulers", GREEN)):
        curves = [mined_curve(res[n][s]) for s in seeds if s in res.get(n, {}) and res[n][s].get("series")]
        if not curves:
            continue
        c = np.array(curves)
        t = (np.arange(c.shape[1]) + 1) * SERIES_EVERY / 1440
        ax.plot(t, np.median(c, 0), color=col, linewidth=2, label=lab)
        if n == "base":
            ax.fill_between(t, *np.percentile(c, [25, 75], 0), color=col, alpha=0.12, linewidth=0)
    ax.axhline(80, color=S.MUTED, linewidth=1, linestyle=(0, (3, 3)))
    ax.text(0.1, 81.5, "80%", fontsize=7, color=S.MUTED)
    ax.set_xlim(0, days); ax.set_ylim(0, 100)
    ax.set_xlabel("day"); ax.set_ylabel("% of the ore metal delivered")
    ax.legend(loc="lower right", fontsize=7)
    title(ax, "HOW FAST THE SLICE GETS MINED", "median of the mines · band = middle half, default fleet")

    # --- B: days to 80%, fleet levers
    ax = fig.add_subplot(gs[0, 1])
    rows = [("haulers_2", "2 haulers", GREY), ("haulers_3", "3 haulers", PINK), ("base", "4 haulers\n(default)", BLUE),
            ("haulers_5", "5 haulers", GREEN), ("haulers_6", "6 haulers", GREEN), ("haulers_8", "8 haulers", GREEN),
            ("diggers_1", "1 digger", ORANGE), ("diggers_3", "3 diggers", ORANGE),
            ("scouts_1", "1 scout", AMBER), ("scouts_3", "3 scouts", AMBER), ("bays_2", "2 charging bays", PINK)]
    rows = [r for r in rows if any(x.get("series") for x in res.get(r[0], {}).values())]
    strip(ax, rows, lambda n, s: days_to(res[n][s]), (1, CAP), [2, 3, 4, 5, 6, 7], ["2", "3", "4", "5", "6", "7"],
          lambda m, v: (f"{m:.1f} d" if np.isfinite(m) and m < days else "> wk") + f"  ({int((v > days).sum())} > wk)")
    ax.set_xlabel("days until 80% of the slice's ore metal reaches the plant")
    title(ax, "FLEET MIX: DAYS TO MINE OUT A SLICE", f"right edge = not within {days:g} days · fewer is better")

    # --- C: where each role's time goes (default fleet)
    ax = fig.add_subplot(gs[0, 2])
    acts = ["travel", "dig", "haul", "charging", "queue", "blocked", "idle"]
    roles = ("scout", "digger", "hauler")
    split = {ro: [np.median([base[s]["summary"]["role_time_split_pct"].get(ro, {}).get(a if a != "dig" or ro != "scout" else "probe", 0.0)
                             for s in seeds]) for a in acts] for ro in roles}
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
    title(ax, "WHERE THE DEFAULT FLEET'S TIME GOES", "scouts wait for work · haulers wait in traffic")

    # --- D: rules, % change in oxide vs default
    def pct(n, s):
        k0 = base[s]["summary"]["kg_treo_recovered"]
        return 100.0 * (res[n][s]["summary"]["kg_treo_recovered"] / max(k0, 1e-9) - 1)

    def fmt_pct(m, v):
        p = lambda x: "0%" if abs(x) < 0.5 else f"{x:+.0f}%"  # noqa: E731
        return f"median {p(m)}"

    ax = fig.add_subplot(gs[1, 0])
    rows = [("no_pheromones", "Pheromones\noff", AMBER), ("old_smell", "Old smell\nrule", GREEN),
            ("no_feedback", "Plant feed-\nback off", PINK), ("ideal_comms", "Ideal comms", BLUE)]
    rows = [r for r in rows if r[0] in res]
    strip(ax, rows, pct, (-80, 80), [-80, -40, 0, 40, 80], ["-80", "-40", "0", "+40", "+80%"], fmt_pct, zero=0)
    ax.set_xlabel("% change in oxide after a week, each mine vs itself")
    title(ax, "THE RULES, RE-CHECKED", "vs the default on the same mine · axis cut at ±80%")

    # --- E: fragile mines
    ax = fig.add_subplot(gs[1, 1])
    order = [("base", "Default", BLUE), ("no_pheromones", "Pheromones off", AMBER),
             ("old_smell", "Old smell\nrule", GREEN), ("no_feedback", "Feedback off", PINK),
             ("haulers_6", "6 haulers", GREY), ("scouts_1", "1 scout", GREY), ("bays_2", "2 bays", GREY)]
    order = [r for r in order if r[0] in res]
    strip(ax, order, lambda n, s: res[n][s]["summary"]["ore_cells_mined_pct"], (0, 100), [0, 25, 50, 75, 100],
          ["0", "25", "50", "75", "100%"], lambda m, v: f"{int((v < 80).sum())} below 80%")
    ax.set_xlabel("share of the slice's ore cells mined in a week")
    title(ax, "FRAGILE MINES", "a few mines stall for days; which ones shifts with small changes")

    # --- F: power
    ax = fig.add_subplot(gs[1, 2])
    rows = [("battery", "All battery\n(today's packs)", ORANGE), ("battery_2030", "All battery,\n2030 packs", AMBER)]
    rows = [r for r in rows if r[0] in res]
    strip(ax, rows, pct, (-100, 0), [-100, -75, -50, -25, 0], ["-100", "-75", "-50", "-25", "0%"], fmt_pct, zero=0)
    ax.set_xlabel("% change in oxide vs tethered diggers")
    title(ax, "POWER: WHY THE DIGGERS ARE TETHERED", "each mine vs itself with the hybrid fleet")
    fig.savefig(path, facecolor=S.PAGE)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=7.0)
    ap.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    ap.add_argument("--setups", nargs="+", default=list(SETUPS))
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "runs" / "step7"))
    ap.add_argument("--report", action="store_true", help="compare the finished runs; run nothing")
    a = ap.parse_args()
    out = Path(a.out)
    if a.report:
        report(out)
        figure(load(out), str(out.parent / "step7.png"), a.days)
        print(f"figure: {out.parent / 'step7.png'}")
        return
    out.mkdir(parents=True, exist_ok=True)
    ticks = int(a.days * 1440)
    # seed-major order, so every setup has a few mines done early if the batch is cut short
    def done(n, s):   # a finished run that already carries the progress series
        f = out / f"{n}__{s}.json"
        return f.exists() and "series" in json.loads(f.read_text())
    jobs = [(s, n, ticks, str(out)) for s in a.seeds for n in a.setups if not done(n, s)]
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
