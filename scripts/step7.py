"""Step 7 of the realism pass: tune the fleet and re-check every rule on the realistic preset.

Every setup runs on the same 20 mines for 7 days. Each finished run is saved on its own, in
runs/step7/<setup>__<seed>.json, so an interrupted batch picks up where it stopped when re-run.

    venv/bin/python scripts/step7.py                        # ~340 runs, ~2 h on 10 cores
    venv/bin/python scripts/step7.py --days 0.05 --seeds 42 --out runs/step7_smoke   # quick check

Setups:
- fleet mix: scouts / diggers / haulers / charging bays around the default 2 / 2 / 4 / 1
- rules: pheromones off, plant feedback off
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
    "no_feedback": ("Plant feedback off", dict(feedback=False)),
    "battery": ("All battery (no tethers)", dict(power_mode="battery")),
    "battery_2030": ("All battery, 2030 packs", dict(power_mode="battery_2030")),
    "ideal_comms": ("Ideal comms (map shared instantly)", dict(comms="ideal")),
}


def one(args):
    seed, name, ticks, out = args
    from sim.config import SimConfig
    from sim.simulation import Simulation
    t0 = time.time()
    sim = Simulation(SimConfig.realistic(seed=seed, ticks=ticks, **SETUPS[name][1]), record_frames=False)
    summary = sim.run()
    res = dict(seed=seed, name=name, label=SETUPS[name][0], seconds=round(time.time() - t0, 1), summary=summary)
    Path(out, f"{name}__{seed}.json").write_text(json.dumps(res, default=float))
    return name, seed, res["seconds"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=7.0)
    ap.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    ap.add_argument("--setups", nargs="+", default=list(SETUPS))
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out", default=str(ROOT / "runs" / "step7"))
    a = ap.parse_args()
    out = Path(a.out)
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
