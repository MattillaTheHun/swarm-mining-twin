"""Ablation: what do the pheromones and the leach feedback loop each contribute?

    venv/bin/python scripts/ablation.py
Same mines (seeds), same fleet; switch one rule off at a time.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sim.experiments import run_many  # noqa: E402
from viz.render import render_ablation  # noqa: E402

SEEDS = [42, 7, 3, 11, 19, 23, 31, 57]
VARIANTS = {
    "Full swarm": {},
    "No leach feedback": {"feedback": False},
    "No pheromones": {"pheromone_weight": 0.0},
    "Neither": {"feedback": False, "pheromone_weight": 0.0},
}


def main():
    t0 = time.time()
    jobs, labels = [], []
    for name, kw in VARIANTS.items():
        for s in SEEDS:
            jobs.append(dict(seed=s, **kw))
            labels.append(name)
    results = run_many(jobs)
    for r, lab in zip(results, labels):
        r["variant"] = lab
    print(f"{len(jobs)} runs in {time.time() - t0:.0f}s")
    (ROOT / "media" / "ablation.json").write_text(json.dumps(results, indent=1, default=float) + "\n")
    render_ablation(results, str(ROOT / "media" / "ablation.png"), list(VARIANTS), SEEDS)
    for name in VARIANTS:
        rows = [r for r in results if r["variant"] == name]
        m = lambda k: sum(r[k] for r in rows) / len(rows)  # noqa: E731
        print(f"{name:22s} kg={m('kg_treo_recovered'):6.1f}  recovery={m('plant_recovery_pct'):4.1f}%  "
              f"dilution={m('dilution_pct'):4.1f}%  idle={sum(r['fleet_time_split_pct']['idle'] for r in rows)/len(rows):4.1f}%")


if __name__ == "__main__":
    main()
