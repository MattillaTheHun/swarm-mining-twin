"""Step 15, a closer look: did the old price of walking really keep scouts at home?

Half the fleet dies on day 3 and one scout is left (shared map, wrecks towed, scouts keep their battery full).
From day 3 to day 7 this measures how much of its time that scout sits idle and how many holes it drills, on all
20 mines and with each price of walking: per cell (the old one), per minute for scouts, per minute for everyone.

    venv/bin/python scripts/step15_idle.py          # 60 runs, about 45 min on 10 cores

Illustrative model.
"""
import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from step7 import SEEDS  # noqa: E402
from step15 import DAY, FIXES, LOSS_DAY, LOST, SWARMS  # noqa: E402

PRICES = {"net_ready": "per cell", "net_timed": "per minute, scouts", "net_timedall": "per minute, all"}


def one(job):
    swarm, seed, days = job
    from sim.config import SimConfig
    from sim.simulation import Simulation
    losses = tuple((LOSS_DAY * DAY, i) for i in LOST["half"])
    sim = Simulation(SimConfig.realistic(seed=seed, ticks=14 * DAY, robot_losses=losses, **FIXES, **SWARMS[swarm]),
                     record_frames=False)
    scout = next(r for r in sim.robots if r.role == "scout" and r.id not in LOST["half"])
    idle = holes = 0
    for t in range(int(days * DAY)):
        drilling = scout.probe is not None
        sim.step()
        if t >= LOSS_DAY * DAY:
            idle += scout.activity == "idle"
            holes += scout.probe is not None and not drilling
    watched = days - LOSS_DAY
    return swarm, seed, 100 * idle / (watched * DAY), holes / watched


if __name__ == "__main__":
    from scipy.stats import wilcoxon
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=7)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    ap.add_argument("--workers", type=int, default=10)
    a = ap.parse_args()
    with ProcessPoolExecutor(a.workers) as ex:
        R = {(sw, s): (i, h) for sw, s, i, h in ex.map(one, [(sw, s, a.days) for s in a.seeds for sw in PRICES])}
    old = np.array([R["net_ready", s] for s in a.seeds])
    for swarm, price in PRICES.items():
        new = np.array([R[swarm, s] for s in a.seeds])
        diff = new[:, 0] - old[:, 0]
        p = wilcoxon(diff).pvalue if len(diff) > 5 and np.any(diff) else 1.0
        print(f"{price:20s} idle {np.median(new[:, 0]):3.0f}%  holes a day {np.median(new[:, 1]):4.1f}  "
              f"idle less than with the old price on {(diff < 0).sum()} of {len(diff)}, p={p:.4f}")
