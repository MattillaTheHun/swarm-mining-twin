"""Step 15: set it and forget it. What happens when robots die on the job and nobody comes to help?

The same 20 mines for 14 days. On day 3, with the mine in full swing, some robots break down. They stay where
they died and block their drift. Nobody re-plans, repairs or replaces anything. Three swarms, from the most
help to the least:

- net     robots know their position and share one map over the beacons
- alone   no network: each robot knows only what it saw or was told, so a dead robot takes its news with it
- blind   no network and no GPS (3% drift, lidar and beacons)

Two ways to deal with a wreck in a one-lane drift. The plain swarms shove it one cell back, so it is in the road
again for the next robot; the "_tow" swarms carry it off once, the way ants carry off their dead, to the nearest
spot where it blocks nobody.

The "_ready" swarms tow, and their scouts also keep their battery full while they wait at the base. In the first
batches the worst mines stalled with the last scout parked there, holding too little charge for the next hole
(sim/config.py: scout_tops_up). Their intact runs get the same rule, so the comparison stays fair.

The "_timed" swarms add the fix for why those scouts really stayed home: their walk was priced per cell, a price
left over from robots 90 times slower. Scouts now pay by the minute (toll_by_time="scouts"); in the "_timedall"
swarms the diggers do too.

    venv/bin/python scripts/step15.py               # 720 runs, about 12 h on 10 cores
    venv/bin/python scripts/step15.py --report

Every run is compared with the same swarm on the same mine with nobody lost. Finished runs are kept, so an
interrupted batch resumes. Traffic fixes are on in every setup. Illustrative model.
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
LOSS_DAY = 3
FIXES = dict(swap_relocating=True, ring_relocating=True)
SWARMS = {"alone": dict(comms="swarm"), "net": {}, "blind": dict(comms="swarm", localization="fusion")}
SWARMS.update({k + "_tow": dict(v, clear_wrecks=True) for k, v in list(SWARMS.items())})
SWARMS.update({k + "_ready": dict(SWARMS[k + "_tow"], scout_tops_up=True) for k in ("alone", "net", "blind")})
SWARMS.update({k + "_timed" + x: dict(SWARMS[k + "_ready"], toll_by_time=who)
               for x, who in (("", "scouts"), ("all", "all")) for k in ("alone", "net", "blind")})
# the fleet: scouts 0 and 4, tethered diggers 1 and 2, haulers 3, 5, 6 and 7
LOST = {"none": (), "digger": (1,), "haulers": (3, 5), "scouts": (0, 4), "half": (0, 1, 3, 5)}
SETUPS = [("alone", k) for k in LOST] + [("net", "none"), ("net", "half"), ("blind", "none"), ("blind", "half")]
SETUPS += [("alone_tow", k) for k in LOST if k != "none"] + [("net_tow", "half"), ("blind_tow", "half")]
SETUPS += [("alone_ready", k) for k in LOST] + [(k, n) for k in ("net_ready", "blind_ready") for n in ("none", "half")]
SETUPS += [(k + x, n) for x in ("_timed", "_timedall") for k in ("alone", "net", "blind") for n in ("half", "none")]


def intact(swarm):
    """The run to compare with. With nobody lost there is no wreck to tow, so the first two rules share it."""
    return swarm.removesuffix("_tow"), "none"


def one(job):
    seed, swarm, lost, days, out = job
    from sim.config import SimConfig
    from sim.simulation import Simulation
    t0 = time.time()
    losses = tuple((int(min(LOSS_DAY, days / 2) * DAY), i) for i in LOST[lost])
    cfg = SimConfig.realistic(seed=seed, ticks=int(days * DAY), robot_losses=losses, **FIXES, **SWARMS[swarm])
    sim = Simulation(cfg, record_frames=False)
    sim.run()
    m = sim.mine
    ore = m.ore_mask() & ~m.yard
    dug = np.argwhere(m.dug_tick >= 0)
    dug = dug[np.argsort(m.dug_tick[tuple(dug.T)], kind="stable")]
    metal = np.cumsum(m.grade[tuple(dug.T)] * ore[tuple(dug.T)]) / m.grade[ore].sum() * 100

    def day_at(pct):
        i = int(np.searchsorted(metal, pct))
        return float(m.dug_tick[tuple(dug[i])] / DAY) if i < len(metal) else None

    n_ore = int(ore[tuple(dug.T)].sum())
    res = dict(seed=seed, swarm=swarm, lost=lost, seconds=round(time.time() - t0),
               roles=[r.role for r in sim.robots], states=[r.state.value for r in sim.robots],
               metal_pct=float(metal[-1]) if len(metal) else 0.0, day_50=day_at(50), day_80=day_at(80),
               last_dig_day=float(m.dug_tick.max() / DAY), ore_cells=n_ore, waste_cells=len(dug) - n_ore,
               oxide_by_half_day=[round(float(r["kg_treo"]), 2) for r in sim.kpi.rows[DAY // 2 - 1:: DAY // 2]],
               wrecks_out=sum(r.state.value == "broken" and not m.is_yard(r.pos) for r in sim.robots))
    Path(out, f"{swarm}__{lost}__{seed}.json").write_text(json.dumps(res))
    return swarm, lost, seed, res["seconds"]


def report(out):
    from scipy.stats import wilcoxon
    R = {}
    for f in Path(out).glob("*.json"):
        r = json.loads(f.read_text())
        R[r["swarm"], r["lost"], r["seed"]] = r
    never = 99.0                                            # "never got there": counts as the latest
    print(f"{'swarm':14s} {'lost':8s} {'mines':>5s} {'metal':>6s} {'worst':>6s} {'day@80%':>8s} {'<80%':>5s} "
          f"{'oxide kept, day 7':>18s} {'day 14':>7s} {'worst':>6s} {'less than intact':>17s}")
    for sw, lost in SETUPS:
        seeds = [s for s in SEEDS if (sw, lost, s) in R and (*intact(sw), s) in R]
        if not seeds:
            continue
        a, b = [R[sw, lost, s] for s in seeds], [R[(*intact(sw), s)] for s in seeds]
        end = min(13, len(a[0]["oxide_by_half_day"]) // 2)
        kept = [np.array([x["oxide_by_half_day"][k] / y["oxide_by_half_day"][k] for x, y in zip(a, b)
                          if y["oxide_by_half_day"][k] > 0] or [np.nan]) for k in (end, -1)]
        diff = np.array([x["oxide_by_half_day"][-1] - y["oxide_by_half_day"][-1] for x, y in zip(a, b)])
        p = wilcoxon(diff).pvalue if len(seeds) > 5 and np.any(diff) else 1.0
        d80 = [x["day_80"] if x["day_80"] is not None else never for x in a]
        print(f"{sw:14s} {lost:8s} {len(a):5d} {np.median([x['metal_pct'] for x in a]):5.0f}% {min(x['metal_pct'] for x in a):5.0f}% "
              f"{np.median(d80):8.1f} {sum(d == never for d in d80):5d} {100 * np.median(kept[0]):17.0f}% "
              f"{100 * np.median(kept[1]):6.0f}% {100 * kept[1].min():5.0f}% {int((diff < 0).sum()):5d} of {len(a)}, p={p:.3f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "runs/step15"))
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    if not a.report:
        jobs = [(s, sw, k, a.days, a.out) for sw, k in SETUPS for s in a.seeds
                if not Path(a.out, f"{sw}__{k}__{s}.json").exists()]
        print(f"{len(jobs)} runs on {a.workers} workers, started {time.strftime('%H:%M')}", flush=True)
        with ProcessPoolExecutor(a.workers) as ex:
            futs = {ex.submit(one, j): j for j in jobs}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    print(time.strftime("%H:%M"), f"{i}/{len(jobs)}", *f.result(), flush=True)
                except Exception as e:      # one bad mine must not sink the batch
                    print(f"FAILED {futs[f][:3]}: {e!r}", flush=True)
    report(a.out)
