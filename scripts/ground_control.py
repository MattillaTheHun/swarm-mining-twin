"""Step 4 of the realism pass: compare the backfill modes (span limit always on) across several mines.

    venv/bin/python scripts/ground_control.py                  # 9 mines x 3 modes x 7 days (~3 min, parallel)
    venv/bin/python scripts/ground_control.py --days 2 --seeds 42 1 2

Writes runs/ground_control.png and runs/ground_control.json (both git-ignored). Illustrative model.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

MODES = ["none", "waste", "cemented_waste"]


def one(args):
    seed, mode, ticks = args
    from sim.config import KIND_WORLD, SimConfig
    from sim.simulation import Simulation
    t0 = time.time()
    s = Simulation(SimConfig.realistic(seed=seed, ticks=ticks, **KIND_WORLD, backfill=mode), record_frames=False)
    summ = s.run()
    m = s.mine
    ore = m.ore_mask() & ~m.yard
    hours = np.arange(0, ticks + 1, 60)
    dug_t = m.dug_tick[ore]
    extr = [(float(((dug_t >= 0) & (dug_t <= h)).sum()) / max(ore.sum(), 1)) for h in hours]
    kg = s.kpi.series("kg_treo")
    rec = dict(seed=seed, mode=mode, summary=summ, secs=time.time() - t0,
               hours=(hours / 60).tolist(), extraction=extr, kg=[0.0] + kg[59::60].tolist())
    if seed == 42:
        rec["maps"] = dict(dug_tick=m.dug_tick, fill_state=m.fill_state, filled_tick=m.filled_tick,
                           tunnel=m.tunnel, grade=m.grade, yard=m.yard, span_cells=m.span_cells, ucs=m.ucs,
                           blocked=m.span_blocked(m.faces()), cure_until=m.cure_until, tick=s.tick)
    return rec


def figure(res, path, days):
    from viz import style as S
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    S.apply()
    MODES = [("none", "HAUL OUT, NO FILL", "#d95926"), ("waste", "WASTE FILL ONLY", "#199e70"),
             ("cemented_waste", "CEMENTED + WASTE FILL", "#3987e5")]
    C_ORE, C_WALL, C_OPEN, C_ACCESS = "#5a3d0a", "#fab219", "#9a9a94", "#5c5c58"
    C_WASTE, C_CEM = "#199e70", "#3987e5"

    fig = plt.figure(figsize=(13.2, 8.4), dpi=110)
    fig.text(0.015, 0.965, f"GROUND CONTROL: SPAN LIMIT + BACKFILL, {days:g} DAYS", fontsize=13, weight="bold", color=S.INK)
    fig.text(0.015, 0.937, "realistic preset, step 4 · 8 robots (2 scouts, 2 tethered diggers, 4 haulers) · paste cures 3 days · illustrative",
             fontsize=8.5, color=S.MUTED)
    gs = fig.add_gridspec(2, 3, left=0.075, right=0.985, top=0.86, bottom=0.07, hspace=0.42, wspace=0.08,
                          height_ratios=[1.0, 0.95])
    by = {(r["seed"], r["mode"]): r for r in res}
    for i, (mode, title, col) in enumerate(MODES):
        r = by[(42, mode)]; m = r["maps"]; g = r["summary"]["ground_control"]
        ore = (m["grade"] >= 0.30) & ~m["yard"]
        img = np.zeros(m["grade"].shape + (3,)); img[:] = S.hex_rgb(S.ROCK)
        img[ore] = S.hex_rgb(C_ORE)
        dug = m["dug_tick"] >= 0
        img[m["tunnel"] & ~dug] = S.hex_rgb(C_ACCESS)
        img[m["tunnel"] & dug] = S.hex_rgb(C_OPEN)
        img[m["fill_state"] == 2] = S.hex_rgb(C_WASTE)
        img[m["fill_state"] == 3] = S.hex_rgb(C_CEM)
        img[m["fill_state"] == 1] = 0.5 * S.hex_rgb(C_WASTE) + 0.5 * S.hex_rgb(S.ROCK)
        walls = m["blocked"] & ore
        img[walls] = S.hex_rgb(C_WALL)
        ax = fig.add_subplot(gs[0, i])
        ax.imshow(img, interpolation="nearest")
        ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
        for sp in ax.spines.values(): sp.set_visible(False)
        ax.set_title(title, loc="left", fontsize=10, pad=24, color=S.INK)
        ax.text(0, 1.035, f"seed 42 · {g['extraction_pct']:.0f}% of the ore mined · {r['summary']['kg_treo_recovered']:.0f} kg oxide",
                transform=ax.transAxes, fontsize=7.5, color=S.MUTED)
    fig.legend(handles=[Patch(color=C_ORE, label="Ore not yet mined"), Patch(color=C_WALL, label="Ore the span limit forbids"),
                        Patch(color=C_OPEN, label="Open drift"), Patch(color=C_CEM, label="Cemented fill"),
                        Patch(color=C_WASTE, label="Waste-rock fill"), Patch(color=C_ACCESS, label="Original access")],
               loc="upper center", ncol=6, fontsize=7.5, frameon=False, bbox_to_anchor=(0.5, 0.515), labelcolor=S.INK_2)

    # worked-area extraction per mine against the published bands
    bottom = gs[1, :].subgridspec(1, 3, wspace=0.42, width_ratios=[2.05, 0.0, 1.0])
    ax = fig.add_subplot(bottom[0, 0])
    seeds = sorted({r["seed"] for r in res})
    bands = [(90, 95, "cut-and-fill\n90–95%"), (84.5, 85.5, "shrinkage\n~85%"), (60, 75, "room-and-pillar\n60–75%")]
    for lo, hi, lab in bands:
        ax.axvspan(lo, hi, color=S.INK, alpha=0.08, linewidth=0)
        ax.text((lo + hi) / 2, 2.62, lab, fontsize=7, color=S.MUTED, ha="center", va="bottom")
    rng = np.random.default_rng(0)
    for i, (mode, title, col) in enumerate(MODES):
        vals = np.array([by[(s, mode)]["summary"]["ground_control"]["extraction_worked_area_pct"] for s in seeds])
        kg = np.median([by[(s, mode)]["summary"]["kg_treo_recovered"] for s in seeds])
        jit = rng.uniform(-0.13, 0.13, len(vals))
        ax.scatter(vals, i + jit, s=46, color=col, edgecolor=S.SURFACE, linewidth=1.5, zorder=3)
        med = np.median(vals)
        ax.plot([med, med], [i - 0.28, i + 0.28], color=S.INK, linewidth=2, zorder=4)
        ax.text(100.6, i, f"{med:.0f}% · {kg:.0f} kg", fontsize=7.5, color=S.INK_2, va="center")
    ax.set_yticks(range(3)); ax.set_yticklabels(["Haul out,\nno fill", "Waste fill\nonly", "Cemented +\nwaste fill"], color=S.INK_2, fontsize=8)
    ax.set_ylim(2.55 + 0.6, -0.55); ax.set_xlim(55, 108)
    ax.set_xticks([60, 70, 80, 90, 100]); ax.set_xticklabels(["60", "70", "80", "90", "100%"])
    ax.grid(axis="y", visible=False)
    ax.set_title("ORE MINED WHERE THE SWARM WORKED, PER MINE", loc="left", fontsize=10, pad=20)
    ax.text(0, 1.035, f"{len(seeds)} mines · ore within 1 m of the workings · dot = one mine, bar = median, kg = median oxide",
            transform=ax.transAxes, fontsize=7.5, color=S.MUTED)

    # where the waste went (median over seeds)
    ax = fig.add_subplot(bottom[0, 2])
    kinds = [("waste_to_surface_t", "Hauled to surface", "#898781"), ("waste_backfilled_t", "Back underground", C_WASTE),
             ("paste_fill_t", "Paste poured", C_CEM)]
    for i, (mode, title, col) in enumerate(MODES):
        left = 0.0
        for key, lab, kc in kinds:
            v = float(np.median([by[(s, mode)]["summary"]["ground_control"][key] for s in seeds]))
            if v > 0:
                ax.barh(i, max(v - 0.4, 0.05), left=left + 0.2, height=0.56, color=kc, linewidth=0)
            left += v
        ax.text(left + 1.0, i, f"{left:.0f} t", fontsize=7.5, color=S.INK_2, va="center")
    ax.set_yticks(range(3)); ax.set_yticklabels(["Haul out", "Waste fill", "Cemented +\nwaste"], color=S.INK_2, fontsize=8)
    ax.invert_yaxis(); ax.grid(axis="y", visible=False)
    ax.set_title("WHERE THE WASTE WENT", loc="left", fontsize=10, pad=20)
    ax.text(0, 1.035, "tonnes, median of the same mines", transform=ax.transAxes, fontsize=7.5, color=S.MUTED)
    ax.set_xlim(0, 215)
    ax.legend(handles=[Patch(color=c, label=l) for _, l, c in kinds], loc="upper center", fontsize=7, ncol=3,
              bbox_to_anchor=(0.45, -0.1), handlelength=1.2, columnspacing=1.0)
    fig.savefig(path, facecolor=S.PAGE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=7.0)
    ap.add_argument("--seeds", type=int, nargs="+", default=[42, 1, 2, 3, 4, 5, 6, 7, 8])
    a = ap.parse_args()
    ticks = int(a.days * 1440)
    jobs = [(s, m, ticks) for s in a.seeds for m in MODES]
    with ProcessPoolExecutor(max_workers=10) as ex:
        res = list(ex.map(one, jobs))
    out = ROOT / "runs"
    out.mkdir(exist_ok=True)
    (out / "ground_control.json").write_text(json.dumps(
        [{k: r[k] for k in ("seed", "mode", "summary")} for r in res], indent=1, default=float))
    if 42 in a.seeds:
        figure(res, out / "ground_control.png", a.days)
    for mode in MODES:
        rs = [r for r in res if r["mode"] == mode]
        ex_w = [r["summary"]["ground_control"]["extraction_worked_area_pct"] for r in rs]
        kg = [r["summary"]["kg_treo_recovered"] for r in rs]
        surf = [r["summary"]["ground_control"]["waste_to_surface_t"] for r in rs]
        print(f"{mode:15s} median: worked-area extraction {np.median(ex_w):.1f}%  oxide {np.median(kg):.0f} kg  "
              f"waste to surface {np.median(surf):.0f} t")


if __name__ == "__main__":
    main()
