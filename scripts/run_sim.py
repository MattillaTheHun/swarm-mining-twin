"""Run one seeded mine and export the GIF, KPI dashboard, summary and replay log.

    venv/bin/python scripts/run_sim.py --seed 42             # realistic preset, honest world, 14 days (step 9)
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
    p.add_argument("--robots", type=int, default=None, help="classic only: fleet size (default 8)")
    p.add_argument("--bays", type=int, default=None, help="charging bays (default 1)")
    p.add_argument("--frame-every", type=int, default=None, help="minutes between GIF frames (default 15 classic, 120 realistic)")
    p.add_argument("--ticks", type=int, default=None, help="minutes to simulate (default: 14 days realistic, 48 h classic)")
    p.add_argument("--no-feedback", action="store_true", help="turn off the leach-column feedback loop")
    p.add_argument("--no-gif", action="store_true", help="skip the (slower) GIF render")
    p.add_argument("--classic", action="store_true", help="the original illustrative model (reproduces v1 results)")
    p.add_argument("--out", default=None, help="default media/ (classic) or media/realistic/")
    a = p.parse_args()

    make = SimConfig if a.classic else SimConfig.realistic
    ticks = a.ticks or (SimConfig.ticks if a.classic else 14 * 1440)   # rough mines take ~2 weeks
    fleet = {k: v for k, v in (("n_robots", a.robots), ("n_bays", a.bays)) if v is not None}
    cfg = make(seed=a.seed, ticks=ticks, feedback=not a.no_feedback,
               frame_every=a.frame_every or (SimConfig.frame_every if a.classic else 120), **fleet)
    out = Path(a.out or (ROOT / "media" if a.classic else ROOT / "media" / "realistic"))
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
