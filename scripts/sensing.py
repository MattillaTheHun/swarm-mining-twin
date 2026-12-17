"""Step 5 of the realism pass: what realistic sensing costs, and what lab fusion, calibration and probe
holes buy back. Several sensing setups x several mines, run in parallel.

    venv/bin/python scripts/sensing.py                      # 6 setups x 9 mines x 7 days (~6 min)
    venv/bin/python scripts/sensing.py --days 2 --seeds 42 1

Writes runs/sensing.png and runs/sensing.json (git-ignored). Illustrative model.
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

SETUPS = {   # name: (label, overrides of the realistic preset)
    "classic": ("Classic: sees 1 m into rock, instant assays", dict(sensing="classic")),
    "realistic": ("Realistic: surface XRF + gamma + probes + 36 h labs", dict()),
    "no_probes": ("Realistic, no probe holes", dict(scout_probes=False)),
    "xrf_only": ("Realistic, labs ignored (XRF only)", dict(lab_fusion="off")),
    "factory_cal": ("Out-of-the-box XRF, calibrated by labs", dict(xrf_robot_bias_sd=0.3)),
    "factory_nocal": ("Out-of-the-box XRF, not calibrated", dict(xrf_robot_bias_sd=0.3, lab_fusion="map")),
}
EVERY = 360     # ticks between time-series samples (6 h)


def _near_workings_rmse(sim):
    """Map error on the rock the swarm is actually deciding about: unmined rock within 1 m of a drift."""
    from sim.mine_map import dilate4
    m = sim.mine
    zone = m.solid & dilate4(dilate4(m.tunnel)) & ~m.yard
    return float(np.sqrt(((sim.belief.mean - m.grade)[zone] ** 2).mean())) if zone.any() else 0.0


def one(args):
    seed, name, ticks = args
    from sim.config import KIND_WORLD, SimConfig
    from sim.simulation import Simulation
    sim = Simulation(SimConfig.realistic(seed=seed, ticks=ticks, **{**KIND_WORLD, **SETUPS[name][1]}),
                     record_frames=False)
    series = {"hours": [], "cal_err_pct": [], "map_rmse": [], "misrouted_pct": []}
    snap = None
    while sim.tick < ticks:
        sim.step()
        if sim.tick % EVERY == 0:
            s = sim.sensing
            series["hours"].append(sim.tick / 60)
            series["cal_err_pct"].append(s.calibration_error(sim.robots)["now_pct"] if s else 0.0)
            series["map_rmse"].append(_near_workings_rmse(sim))
            series["misrouted_pct"].append(100.0 * s.loads_misrouted / max(s.loads_classified, 1) if s else 0.0)
        if seed == 42 and name == "realistic" and sim.tick == min(2880, ticks):
            m = sim.mine
            snap = dict(mean=sim.belief.mean.copy(), std=sim.belief.std.copy(), tunnel=m.tunnel.copy(),
                        probed=sim.sensing.probed.copy(), grade=m.grade, yard=m.yard, tick=sim.tick,
                        lab=np.array(sorted(sim.sensing.lab_value)) if sim.sensing.lab_value else np.zeros((0, 2)))
    return dict(seed=seed, name=name, summary=sim.kpi.summary(sim), series=series, snap=snap,
                mine=sim.mine if snap is not None else None)


def figure(res, path, days):
    from viz import style as S
    from viz.render import belief_rgb, truth_rgb, uncertainty_rgb
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    S.apply()
    by = {(r["seed"], r["name"]): r for r in res}
    seeds = sorted({r["seed"] for r in res})
    fig = plt.figure(figsize=(13.2, 8.6), dpi=110)
    fig.text(0.015, 0.965, "SENSING AND GRADE CONTROL: WHAT A SMALL ROBOT CAN REALLY MEASURE", fontsize=13,
             weight="bold", color=S.INK)
    fig.text(0.015, 0.937, f"realistic preset, step 5 · {len(seeds)} mines · {days:g} days · XRF reads only exposed faces; "
             "gamma only the first layer of wall; probe holes 4 m; lab results 36 h later · illustrative",
             fontsize=8.5, color=S.MUTED)
    gs = fig.add_gridspec(2, 3, left=0.06, right=0.985, top=0.86, bottom=0.08, hspace=0.45, wspace=0.28,
                          height_ratios=[1.0, 1.0])
    # --- maps for seed 42 at 48 h
    r42 = by.get((42, "realistic"))
    if r42 and r42["snap"] is not None:
        sn, mine = r42["snap"], r42["mine"]
        cfg = r42["summary"]
        imgs = [("WHAT'S REALLY THERE", truth_rgb(mine, sn["tunnel"])),
                ("WHAT THE SWARM BELIEVES", belief_rgb(mine, sn["tunnel"], sn["mean"], sn["std"], 0.55)),
                ("HOW SURE IT IS (BRIGHT = UNSURE)", uncertainty_rgb(mine, sn["tunnel"], sn["std"], 0.55))]
        for i, (title, img) in enumerate(imgs):
            ax = fig.add_subplot(gs[0, i])
            ax.imshow(img, interpolation="nearest")
            if i == 1:
                pr = np.argwhere(sn["probed"])
                ax.scatter(pr[:, 1], pr[:, 0], s=3, color=S.INK, linewidths=0, alpha=0.75)
            ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
            for sp in ax.spines.values():
                sp.set_visible(False)
            ax.set_title(title, loc="left", fontsize=10, pad=20)
        fig.text(0.06, 0.885 - 0.0, "", fontsize=1)
        axs = fig.axes
        axs[0].text(0, 1.03, f"seed 42 after {sn['tick'] // 60} h", transform=axs[0].transAxes, fontsize=7.5, color=S.MUTED)
        axs[1].text(0, 1.03, "white dots = probe-hole intervals", transform=axs[1].transAxes, fontsize=7.5, color=S.MUTED)
        axs[2].text(0, 1.03, "unexplored rock stays unknown until probed", transform=axs[2].transAxes, fontsize=7.5, color=S.MUTED)
    # --- calibration over time (factory-calibrated XRF)
    ax = fig.add_subplot(gs[1, 0])
    for name, col, lab in (("factory_nocal", "#d95926", "Not calibrated"), ("factory_cal", "#3987e5", "Calibrated by lab results")):
        runs = [by[(s, name)] for s in seeds if (s, name) in by]
        h = np.array(runs[0]["series"]["hours"]) / 24
        E = np.array([r["series"]["cal_err_pct"] for r in runs])
        ax.plot(h, np.median(E, 0), color=col, linewidth=2, label=lab)
    ax.axvline(1.5, color=S.MUTED, linewidth=0.8, linestyle=(0, (2, 3)))
    ax.text(1.55, ax.get_ylim()[1] * 0.92, "first lab\nresults", fontsize=7, color=S.MUTED, va="top")
    ax.set_xlabel("days"); ax.set_ylim(bottom=0)
    ax.set_title("XRF CALIBRATION ERROR", loc="left", fontsize=10, pad=20)
    ax.text(0, 1.035, "out-of-the-box analysers · median error of each robot's offset, %", transform=ax.transAxes,
            fontsize=7.5, color=S.MUTED)
    ax.legend(loc="center right", fontsize=7.5)
    # --- grade control outcomes
    ax = fig.add_subplot(gs[1, 1])
    names = [("realistic", "Realistic"), ("xrf_only", "XRF only,\nno labs"), ("factory_cal", "Bad XRF,\ncalibrated"),
             ("factory_nocal", "Bad XRF,\nnot calibrated")]
    keys = [("loads_misrouted_pct", "Loads misrouted", "#d55181"), ("ore_loss_pct", "Ore lost to waste", "#c98500"),
            ("misclassification_dilution_pct", "Waste in plant feed", "#898781")]
    ax.axhspan(5, 15, color=S.INK, alpha=0.07, linewidth=0)
    wbar = 0.24
    for j, (k, lab, col) in enumerate(keys):
        vals = [np.median([by[(s, n)]["summary"]["sensing"][k] for s in seeds if (s, n) in by]) for n, _ in names]
        xs = np.arange(len(names)) + (j - 1) * wbar
        ax.bar(xs, vals, width=wbar - 0.04, color=col, label=lab, linewidth=0)
    ax.set_xticks(range(len(names))); ax.set_xticklabels([n for _, n in names], fontsize=7.5, color=S.INK_2)
    ax.grid(axis="x", visible=False); ax.set_ylim(0, 25)
    ax.set_yticks([0, 5, 10, 15, 20, 25]); ax.set_yticklabels(["0", "5", "10", "15", "20", "25%"])
    ax.set_title("SORTING ORE FROM WASTE", loc="left", fontsize=10, pad=20)
    ax.text(0, 1.035, "median of mines vs the truth · band = real 5–15%",
            transform=ax.transAxes, fontsize=7.5, color=S.MUTED)
    ax.legend(loc="upper right", fontsize=7, ncol=1)
    # --- exploration: whole-slice extraction per mine
    ax = fig.add_subplot(gs[1, 2])
    rows = [("classic", "Classic\nsensing", "#898781"), ("realistic", "Realistic,\nwith probes", "#3987e5"),
            ("no_probes", "Realistic,\nno probes", "#d95926")]
    rng = np.random.default_rng(0)
    for i, (n, lab, col) in enumerate(rows):
        vals = np.array([by[(s, n)]["summary"]["ore_cells_mined_pct"] for s in seeds if (s, n) in by])
        kg = np.median([by[(s, n)]["summary"]["kg_treo_recovered"] for s in seeds if (s, n) in by])
        ax.scatter(vals, i + rng.uniform(-0.13, 0.13, len(vals)), s=40, color=col, edgecolor=S.SURFACE, linewidth=1.5, zorder=3)
        med = np.median(vals)
        ax.plot([med, med], [i - 0.28, i + 0.28], color=S.INK, linewidth=2, zorder=4)
        ax.text(103, i, f"{med:.0f}%\n{kg:.0f} kg", fontsize=7.5, color=S.INK_2, va="center")
    ax.set_yticks(range(len(rows))); ax.set_yticklabels([lab for _, lab, _ in rows], fontsize=7.5, color=S.INK_2)
    ax.set_ylim(len(rows) - 0.45, -0.55); ax.set_xlim(0, 122); ax.grid(axis="y", visible=False)
    ax.set_xticks([0, 25, 50, 75, 100]); ax.set_xticklabels(["0", "25", "50", "75", "100%"])
    ax.set_title("FINDING THE VEINS", loc="left", fontsize=10, pad=20)
    ax.text(0, 1.035, "slice's ore mined · dot = a mine, bar = median", transform=ax.transAxes,
            fontsize=7.5, color=S.MUTED)
    fig.savefig(path, facecolor=S.PAGE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=7.0)
    ap.add_argument("--seeds", type=int, nargs="+", default=[42, 1, 2, 3, 4, 5, 6, 7, 8])
    ap.add_argument("--setups", nargs="+", default=list(SETUPS))
    ap.add_argument("--replot", action="store_true", help="redraw from runs/sensing.json (reruns only the map snapshot)")
    a = ap.parse_args()
    out = ROOT / "runs"
    if a.replot:
        res = json.loads((out / "sensing.json").read_text())
        snap = one((42, "realistic", 2880))
        for r in res:
            r["snap"] = r["mine"] = None
            if (r["seed"], r["name"]) == (42, "realistic"):
                r["snap"], r["mine"] = snap["snap"], snap["mine"]
        days = res[0]["summary"]["run_hours"] / 24
        figure(res, out / "sensing.png", days)
        return
    ticks = int(a.days * 1440)
    jobs = [(s, n, ticks) for s in a.seeds for n in a.setups]
    with ProcessPoolExecutor(max_workers=10) as ex:
        res = list(ex.map(one, jobs))
    out.mkdir(exist_ok=True)
    (out / "sensing.json").write_text(json.dumps(
        [{k: r[k] for k in ("seed", "name", "summary", "series")} for r in res], indent=1, default=float))
    if set(SETUPS) <= set(a.setups):
        figure(res, out / "sensing.png", a.days)
    for n in a.setups:
        rs = [r for r in res if r["name"] == n]
        med = lambda f: float(np.median([f(r) for r in rs]))  # noqa: E731
        line = (f"{n:14s} oxide {med(lambda r: r['summary']['kg_treo_recovered']):6.0f} kg  "
                f"ore mined {med(lambda r: r['summary']['ore_cells_mined_pct']):5.1f}%  "
                f"map err near workings {med(lambda r: r['series']['map_rmse'][-1]):.3f}")
        if "sensing" in rs[0]["summary"]:
            line += (f"  misrouted {med(lambda r: r['summary']['sensing']['loads_misrouted_pct']):4.1f}%"
                     f"  ore loss {med(lambda r: r['summary']['sensing']['ore_loss_pct']):4.1f}%"
                     f"  dilution {med(lambda r: r['summary']['sensing']['misclassification_dilution_pct']):4.1f}%"
                     f"  cal err {med(lambda r: r['summary']['sensing']['calibration_error']['now_pct']):4.1f}%")
        print(line)


if __name__ == "__main__":
    main()
