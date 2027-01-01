"""Step 18: what do the ants' crowd rules buy a 32-robot colony?

One thing added at a time, on 16 mines that none of the trial runs used (60 m x 40 m, 16 veins, 5 days, shared map).

- old     as in step 16, including the skipped-minute bug
- fixed   the bug fixed (keep_trying): robots in each other's way sort it out within the minute
- turns   + a hauler skips a pile of broken rock that another hauler is already heading for (max_at_pile=1)
- help    + a scout with no hole worth drilling carries rock instead of waiting (scouts_haul)

Where the rules come from: Aguilar et al. 2018 (Science 361:672, doi.org/10.1126/science.aan3891) found that fire ants
and robots digging narrow tunnels do best when some stay idle and others turn back from a crowd.

Prediction, written before this batch (after a 6-mine trial of the first three, and no trial of "help"): "fixed" digs
out more metal than "old"; "turns" cuts the time haulers are held up by a third or more, but the extra metal is too
small to be sure of; "help" cuts scouts' idle time by half and adds less than 2 points of metal.

Added after that batch, which used the shared map, so every robot heard who was going where. "turns" paid (+4.8 points,
better on 15 of 16). Two follow-ups, with predictions written before they ran:
- crowd   the same rule with nobody in charge and no network, where a hauler only knows what it has heard from robots in
          radio reach. Same 16 mines; the runs with the rule are step 17's. Prediction: it still pays, but less than half
          as much, and is better on at least 11 of 16.
- small   the same rule on the original mine with 8 robots (20 mines, 14 days; the runs without it are the step 16
          recheck's). Prediction: no measurable difference, because four haulers aren't a crowd.

    venv/bin/python scripts/step18.py
    venv/bin/python scripts/step18.py --report
    venv/bin/python scripts/step18.py --follow-up --out runs/step18_followup
                                        (needs the results of step 17's second run and the step 16 recheck)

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

DAY = 1440
MINES = range(101, 117)
COLONY = dict(width=120, height=80, n_veins=16, n_robots=32, n_diggers=8, n_bays=4,
              swap_relocating=True, ring_relocating=True)
ARMS = {"old": {}, "fixed": dict(keep_trying=True), "turns": dict(keep_trying=True, max_at_pile=1),
        "help": dict(keep_trying=True, max_at_pile=1, scouts_haul=True)}
CROWD = {"crowd": dict(comms="swarm", keep_trying=True)}        # step 17's swarm, without the rule
SMALL_MINES = [42] + list(range(1, 20))


def one(job):
    seed, arm, days, out = job
    from sim.config import SimConfig
    from sim.simulation import Simulation
    t0 = time.time()
    sim = Simulation(SimConfig.realistic(seed=seed, ticks=int(days * DAY), **COLONY, **{**ARMS, **CROWD}[arm]), record_frames=False)
    summary = sim.run()
    m = sim.mine
    ore, dug = m.ore_mask() & ~m.yard, m.dug_tick >= 0
    res = dict(seed=seed, arm=arm, days=days, seconds=round(time.time() - t0),
               metal_pct=float(100 * m.grade[ore & dug].sum() / m.grade[ore].sum()),
               ore_cells=int((ore & dug).sum()), waste_cells=int((dug & ~ore).sum()),
               oxide_by_half_day=[round(float(r["kg_treo"]), 2) for r in sim.kpi.rows[DAY // 2 - 1:: DAY // 2]],
               summary=summary)
    Path(out, f"{arm}__{seed}.json").write_text(json.dumps(res, default=float))
    return arm, seed, res["seconds"]


def small(job):
    """The original 8-robot mine with the rule, saved the way the step 16 recheck saves its runs."""
    import step16_recheck as rc
    seed, out = job
    rc.SETUPS["4 haulers, turns"] = {**rc.SETUPS["4 haulers, fixed"], "max_at_pile": 1}
    return rc.one((seed, "4 haulers, turns", 14 * DAY, out))


def compare(label, with_rule, without):
    d = np.array([with_rule[s] / without[s] - 1 for s in sorted(with_rule) if without.get(s)]) * 100
    diff = np.array([with_rule[s] - without[s] for s in sorted(with_rule) if s in without])
    total = 100 * (sum(with_rule[s] for s in with_rule if s in without) / sum(without[s] for s in with_rule if s in without) - 1)
    print(f"{label}: {np.mean(list(without.values())):.1f} -> {np.mean(list(with_rule.values())):.1f}, total {total:+.1f}%, "
          f"median mine {np.median(d):+.1f}%, better on {(diff > 0).sum()} of {len(diff)} (p = {wilcoxon(diff).pvalue:.4f})")


def follow_up(out, workers):
    runs = Path(out).parent
    jobs = [(one, (s, "crowd", 5, out)) for s in MINES if not Path(out, f"crowd__{s}.json").exists()]
    jobs += [(small, (s, out)) for s in SMALL_MINES if not Path(out, f"4 haulers, turns__{s}.json").exists()]
    print(f"{len(jobs)} runs on {workers} workers, started {time.strftime('%H:%M')}", flush=True)
    with ProcessPoolExecutor(workers) as ex:
        for i, f in enumerate(as_completed([ex.submit(fn, j) for fn, j in jobs]), 1):
            print(time.strftime("%H:%M"), f"{i}/{len(jobs)}", *f.result(), flush=True)
    read = lambda d, name, key: {int(f.stem.split("__")[1]): key(json.loads(f.read_text()))       # noqa: E731
                                 for f in Path(d).glob(f"{name}__*.json")}
    metal, kg = (lambda r: r["metal_pct"]), (lambda r: r["summary"]["kg_treo_recovered"])
    for what, key in (("metal %", metal), ("oxide kg", kg)):
        compare(f"nobody in charge, 32 robots, {what}", read(runs / "step17_confirm", "swarm_0", key), read(out, "crowd", key))
    compare("8 robots, shared map, oxide kg", read(out, "4 haulers, turns", kg), read(runs / "step16_recheck", "4 haulers, fixed", kg))


def report(out):
    R = {}
    for f in Path(out).glob("*.json"):
        r = json.loads(f.read_text())
        R[r["arm"], r["seed"]] = r
    role = lambda r, who, what: r["summary"]["role_time_split_pct"][who].get(what, 0.0)     # noqa: E731
    print(f"{'rules':7s}{'mines':>6s}{'metal':>8s}{'oxide kg':>10s}{'cells dug':>11s}   share of time, %: haulers blocked, "
          "diggers digging, scouts idle   metal against the row above")
    last = None
    for arm in ARMS:
        rs = {s: r for (a, s), r in R.items() if a == arm}
        if not rs:
            continue
        mean = lambda f: np.mean([f(r) for r in rs.values()])       # noqa: E731
        line = (f"{arm:7s}{len(rs):6d}{mean(lambda r: r['metal_pct']):7.1f}%{mean(lambda r: r['summary']['kg_treo_recovered']):10.0f}"
                f"{mean(lambda r: r['summary']['cells_dug']):11.0f}   {mean(lambda r: role(r, 'hauler', 'blocked')):16.0f}"
                f"{mean(lambda r: role(r, 'digger', 'dig')):17.0f}{mean(lambda r: role(r, 'scout', 'idle')):15.0f}   ")
        both = sorted(set(rs) & set(last or {}))
        if len(both) > 5:
            d = np.array([rs[s]["metal_pct"] - last[s]["metal_pct"] for s in both])
            line += f"{d.mean():+.1f} points, better on {(d > 0).sum()} of {len(d)} (p = {wilcoxon(d).pvalue:.3f})"
        print(line)
        last = rs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=5)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(MINES))
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "runs/step18"))
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--follow-up", action="store_true")
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    if a.follow_up:
        follow_up(a.out, a.workers)
        sys.exit()
    failed = 0
    if not a.report:
        jobs = [(s, arm, a.days, a.out) for s in a.seeds for arm in ARMS if not Path(a.out, f"{arm}__{s}.json").exists()]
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
        sys.exit(f"{failed} runs failed: the table above is missing them")
