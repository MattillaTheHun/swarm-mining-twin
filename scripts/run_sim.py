"""Run one seeded mine and export the GIF, KPI dashboard, summary and replay log.

    venv/bin/python scripts/run_sim.py --seed 42             # realistic preset (the default since step 7)
    venv/bin/python scripts/run_sim.py --seed 42 --classic   # the original model, as first published
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sim.config import SimConfig  # noqa: E402
from sim.simulation import Simulation  # noqa: E402
from viz.render import render_feedback, render_final_frame, render_gif, render_kpis, render_map_preview  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--robots", type=int, default=SimConfig.n_robots)
    p.add_argument("--bays", type=int, default=SimConfig.n_bays)
    p.add_argument("--ticks", type=int, default=None, help="minutes to simulate (default: 7 days realistic, 48 h classic)")
    p.add_argument("--no-feedback", action="store_true", help="turn off the leach-column feedback loop")
    p.add_argument("--no-gif", action="store_true", help="skip the (slower) GIF render")
    p.add_argument("--classic", action="store_true", help="the original illustrative model (reproduces v1 results)")
    p.add_argument("--out", default=str(ROOT / "media"))
    a = p.parse_args()

    make = SimConfig if a.classic else SimConfig.realistic
    ticks = a.ticks or (SimConfig.ticks if a.classic else 7 * 1440)
    cfg = make(seed=a.seed, n_robots=a.robots, n_bays=a.bays, ticks=ticks, feedback=not a.no_feedback)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    runs = ROOT / "runs"
    runs.mkdir(exist_ok=True)

    t0 = time.time()
    sim = Simulation(cfg)
    render_map_preview(sim, str(out / "map_preview.png"))      # the mine before any digging
    summary = sim.run(progress=True)
    print(f"simulated {cfg.ticks} ticks in {time.time() - t0:.1f}s")

    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    sim.write_log(runs / f"seed{cfg.seed}.json")
    render_kpis(sim, str(out / "kpis.png"), summary)
    render_final_frame(sim, str(out / "final_frame.png"))
    if cfg.feedback:
        render_feedback(sim, str(out / "feedback_loop.png"))
    if not a.no_gif:
        t1 = time.time()
        render_gif(sim, str(out / "swarm.gif"))
        size = (out / "swarm.gif").stat().st_size / 1e6
        print(f"GIF: {size:.1f} MB in {time.time() - t1:.0f}s")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
