"""Step 17: one controller, or nobody in charge, when the radio is jammed?

Same mines (60 m x 40 m, 16 veins), same 32 robots, same jamming. Only who decides is different.

- boss    One controller at the portal holds the only map and gives every job. A robot it can't reach finishes its
          job, then comes back to base for the next one.
- list    The same controller, but every robot carries a list of 4 more jobs, so it can keep working for a while when
          cut off. (Added after the first two-day trial on two mines, before any full run.)
- swarm   Nobody in charge. Each robot decides from what it saw itself or was told by robots it met.

Jamming comes in 2-hour spells covering 0 to 100% of the run. While it lasts, robots can only talk when they are
within 1 m of each other, or standing at the base. A higher share adds spells to those of the lower shares.

Both sides follow the same traffic rules (one hauler per pile of broken rock at a time, step 18), and both keep two
advantages, so neither is set up to lose: robots always know where they are, and they can still
see beacons along a clear drift. The controller is a simple one: it gives one job at a time, best first, from one
complete map.

Prediction, written before the first run: with working radio the controller is level or slightly ahead (it never
sends two robots after the same news). By 50% jamming the swarm is ahead, because cut-off diggers keep walking back
for orders. The swarm loses less than 10% of its output between no jamming and full jamming. The job list (written
before its first run) helps the controller when jammed, but the swarm is still ahead at 75% and 100%.

After the first 8 mines (tie with working radio, swarm 4.7 points ahead when fully jammed, but on only 6 of 8 mines)
the two ends are run again on 16 mines nobody has looked at. Prediction, written before that run: no jamming, the
average gap is under 3 points either way; full jamming, the swarm is ahead on at least 12 of the 16.

    venv/bin/python scripts/step17.py --seeds 101 102 ... 116 --shares 0 1 --sides boss swarm --out runs/step17_confirm

    venv/bin/python scripts/step17.py
    venv/bin/python scripts/step17.py --report
    venv/bin/python scripts/step17.py --figure --repeat runs/step17_confirm      ->  media/step17.png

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
COLONY = dict(width=120, height=80, n_veins=16, n_robots=32, n_diggers=8, n_bays=4,
              swap_relocating=True, ring_relocating=True, keep_trying=True, max_at_pile=1)
SHARES = (0.0, 0.25, 0.5, 0.75, 1.0)
SIDES = {"boss": dict(comms="boss"), "list": dict(comms="boss", boss_jobs_ahead=4), "swarm": dict(comms="swarm")}


def one(job):
    seed, comms, share, days, out = job
    from sim.config import SimConfig
    from sim.simulation import Simulation
    t0 = time.time()
    sim = Simulation(SimConfig.realistic(seed=seed, ticks=int(days * DAY), jam_share=share, **SIDES[comms], **COLONY),
                     record_frames=False)
    summary = sim.run()
    m = sim.mine
    ore, dug = m.ore_mask() & ~m.yard, m.dug_tick >= 0
    res = dict(seed=seed, comms=comms, share=share, days=days, seconds=round(time.time() - t0),
               metal_pct=float(100 * m.grade[ore & dug].sum() / m.grade[ore].sum()),
               ore_cells=int((ore & dug).sum()), waste_cells=int((dug & ~ore).sum()),
               oxide_by_half_day=[round(float(r["kg_treo"]), 2) for r in sim.kpi.rows[DAY // 2 - 1:: DAY // 2]],
               summary=summary)
    Path(out, f"{comms}_{int(100 * share)}__{seed}.json").write_text(json.dumps(res, default=float))
    return comms, share, seed, res["seconds"]


def load(out):
    runs = [json.loads(f.read_text()) for f in sorted(Path(out).glob("*.json"))]
    return {(r["comms"], r["share"], r["seed"]): r for r in runs}


def paired(metal, a, b):
    """a - b on each mine both have: (differences, mean, 95% range of the mean from resampling whole mines)."""
    d = np.array([metal[k] - metal[(*b, k[2])] for k in sorted(metal) if k[:2] == a and (*b, k[2]) in metal])
    if len(d) < 2:
        return None
    draws = d[np.random.default_rng(0).integers(0, len(d), (4000, len(d)))].mean(1)
    return d, d.mean(), *np.percentile(draws, [2.5, 97.5])


def figure(out, path, repeat=None):
    sys.path.insert(0, str(ROOT))
    from viz import style as S
    S.apply()
    plt = S.plt
    R = load(out)
    metal, days = {k: r["metal_pct"] for k, r in R.items()}, next(iter(R.values()))["days"]
    mines = len({k[2] for k in metal})
    look = {"swarm": ("#c98500", "-", "o", "Swarm: nobody in charge"), "boss": ("#3987e5", "-", "s", "One controller"),
            "list": ("#9ec5f4", "--", "D", "Controller + list of 4 jobs")}
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(12.5, 4.9), dpi=130, gridspec_kw=dict(width_ratios=[1.25, 1], wspace=0.24))
    for side, (col, dash, mark, label) in look.items():
        pts = [(100 * q, np.mean([v for (c, x, _), v in metal.items() if (c, x) == (side, q)])) for q in SHARES
               if any((c, x) == (side, q) for c, x, _ in metal)]
        if pts:
            ax.plot(*zip(*pts), color=col, ls=dash, lw=2, marker=mark, ms=7, mec=S.SURFACE, mew=1.5, label=label)
    ax.set_ylim(0, None)
    ax.set_title(f"Metal dug out in {days:g} days, % of what's there", loc="left", fontsize=11, color=S.INK)
    ax.legend(frameon=False, loc="lower left", fontsize=9)
    for side, off in (("boss", -2.0), ("list", 2.0)):
        for q in SHARES:
            g = paired(metal, ("swarm", q), (side, q))
            if g:
                _, mean, lo, hi = g
                bx.plot([100 * q + off] * 2, [lo, hi], color=look[side][0], lw=2, solid_capstyle="round")
                bx.plot([100 * q + off], [mean], look[side][2], color=look[side][0], ms=7, mec=S.SURFACE, mew=1.5,
                        label=f"against {look[side][3][0].lower() + look[side][3][1:]}" if q == SHARES[-1] else None)
    again = load(repeat) if repeat else {}
    for q in SHARES:
        g = paired({k: r["metal_pct"] for k, r in again.items()}, ("swarm", q), ("boss", q))
        if g:
            d, mean, lo, hi = g
            bx.plot([100 * q + 6] * 2, [lo, hi], color=S.INK, lw=2, solid_capstyle="round")
            bx.plot([100 * q + 6], [mean], "^", color=S.INK, ms=8, mec=S.SURFACE, mew=1.5,
                    label=f"one controller, repeated on {len(d)} new mines" if q == SHARES[-1] else None)
    bx.axhline(0, color=S.INK_2, lw=1)
    bx.set_title("Swarm's lead, points (95% range)", loc="left", fontsize=11, color=S.INK)
    bx.set_ylim(None, 15.5)
    bx.legend(frameon=False, loc="upper left", fontsize=9)
    for a in (ax, bx):
        a.set_xticks([100 * q for q in SHARES], [f"{100 * q:.0f}%" for q in SHARES])
        a.set_xlabel("share of the time radio is jammed")
        a.grid(axis="y", color=S.GRID, lw=0.8)
        a.grid(axis="x", visible=False)
        a.spines[:].set_visible(False)
    fig.suptitle(f"32 robots, same {mines} mines, same jamming. Who decides?", x=0.125, ha="left", fontsize=13, color=S.INK)
    fig.text(0.125, -0.03, "Illustrative model. Jammed robots can only talk within 1 m. Cut off from the controller, a robot "
             "goes back to base for orders.", fontsize=8.5, color=S.MUTED)
    fig.subplots_adjust(top=0.84)
    fig.savefig(path, bbox_inches="tight", facecolor=S.PAGE)
    print("wrote", path)


def report(out):
    R = load(out)
    seeds = sorted({k[2] for k in R})
    metal = {k: r["metal_pct"] for k, r in R.items()}

    def gap(a, b):
        g = paired(metal, a, b)
        if g is None:
            return "-"
        d, mean, lo, hi = g
        return f"{mean:+5.1f} ({lo:+.1f} to {hi:+.1f}), ahead on {(d > 0).sum()} of {len(d)}"

    print("Share of the mine's metal dug out, mean over the mines\n")
    print(f"{'jammed':>7s}" + "".join(f"{c:>8s}" for c in SIDES) + f"   {'swarm minus boss, points':44s} swarm minus list, points")
    for q in SHARES:
        col = [np.mean([metal[c, q, s] for s in seeds if (c, q, s) in metal] or [np.nan]) for c in SIDES]
        print(f"{100 * q:6.0f}%" + "".join(f"{x:7.1f}%" for x in col)
              + f"   {gap(('swarm', q), ('boss', q)):44s} {gap(('swarm', q), ('list', q))}")
    for c in SIDES:
        print(f"\n{c}: full jamming minus none: {gap((c, 1.0), (c, 0.0))}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=5)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS)[:8])
    ap.add_argument("--shares", type=float, nargs="+", default=SHARES)
    ap.add_argument("--sides", nargs="+", default=list(SIDES), choices=SIDES)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "runs/step17"))
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--figure", action="store_true")
    ap.add_argument("--repeat", help="folder of a second batch on other mines, added to the figure")
    a = ap.parse_args()
    if a.figure:
        figure(a.out, ROOT / "media/step17.png", a.repeat)
        sys.exit()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    failed = 0
    if not a.report:
        # mine by mine, so an unfinished batch still compares like with like
        jobs = [(s, c, q, a.days, a.out) for s in a.seeds for q in a.shares for c in a.sides
                if not Path(a.out, f"{c}_{int(100 * q)}__{s}.json").exists()]
        print(f"{len(jobs)} runs on {a.workers} workers, started {time.strftime('%H:%M')}", flush=True)
        with ProcessPoolExecutor(a.workers) as ex:
            futs = {ex.submit(one, j): j for j in jobs}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    print(time.strftime("%H:%M"), f"{i}/{len(jobs)}", *f.result(), flush=True)
                except Exception as e:      # one bad mine must not sink the batch
                    failed += 1
                    print(f"FAILED {futs[f][:3]}: {e!r}", flush=True)
    report(a.out)
    if failed:
        sys.exit(f"{failed} runs failed: the table above is missing them")
