"""Run many seeded simulations in parallel (used by the what-if and ablation scripts)."""
from concurrent.futures import ProcessPoolExecutor
import os

from .config import SimConfig
from .simulation import Simulation


def run_one(overrides):
    cfg = SimConfig(**overrides)
    summary = Simulation(cfg, record_frames=False).run()
    return {**overrides, **summary}


def run_many(override_list, processes=None):
    processes = processes or max(1, (os.cpu_count() or 2) - 1)
    with ProcessPoolExecutor(max_workers=processes) as pool:
        return list(pool.map(run_one, override_list))
