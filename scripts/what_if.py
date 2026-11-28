"""What-if sweep: fleet size x charging bays -> throughput and charger queueing.

    venv/bin/python scripts/what_if.py            (add --replot to redraw from media/what_if.json)
Averages several seeds so the answer isn't one lucky mine.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sim.experiments import run_many  # noqa: E402
from viz.render import render_what_if  # noqa: E402

FLEETS = [4, 6, 8, 10, 12, 14]
BAYS = [1, 2]
SEEDS = [42, 7, 3, 11, 19]


def main():
    t0 = time.time()
    out_json = ROOT / "media" / "what_if.json"
    if "--replot" in sys.argv and out_json.exists():
        results = json.loads(out_json.read_text())
    else:
        jobs = [dict(seed=s, n_robots=n, n_bays=b) for b in BAYS for n in FLEETS for s in SEEDS]
        results = run_many(jobs)
        print(f"{len(jobs)} runs in {time.time() - t0:.0f}s")
        out_json.write_text(json.dumps(results, indent=1, default=float) + "\n")
    render_what_if(results, str(ROOT / "media" / "what_if.png"), FLEETS, BAYS, SEEDS)
    for b in BAYS:
        for n in FLEETS:
            rows = [r for r in results if r["n_bays"] == b and r["n_robots"] == n]
            kg = sum(r["kg_treo_recovered"] for r in rows) / len(rows)
            q = sum(r["fleet_time_split_pct"]["queue"] for r in rows) / len(rows)
            print(f"bays={b} robots={n:2d}  kg TREO={kg:6.1f}  queue share={q:4.1f}%")


if __name__ == "__main__":
    main()
