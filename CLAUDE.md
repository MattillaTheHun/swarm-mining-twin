# Swarm Mining Twin

A digital twin of a decentralized robot swarm that maps and mines a hidden, narrow rare-earth (REE) vein underground. It's built in two layers:

1. **Python 2D simulation (core logic).** A top-down grid mine with a hidden grade field (% TREO) and a hidden leachability field. Robots dig their own tunnels. They read nearby rock with noisy sensors, and the readings are fused into a Gaussian-process (GP) grade map with an uncertainty map. Each robot picks dig faces with a UCB score (mean + κ·uncertainty): scouts use a high κ, foragers a low κ. They coordinate like ants through "digital pheromones" stored on beacons dropped in the tunnels, which works without GPS or a radio link to the surface. Ore goes to a leach column (the "fungus garden" in the leafcutter-ant analogy), and batch recovery results feed a second GP so the swarm learns which rock leaches well. That feedback loop is mine-to-mill / geometallurgy. Robots return to charge when the battery is low, and charging bays are a natural bottleneck. Outputs are an animated GIF plus KPI charts.
2. **Godot 4 3D proof of concept (visual).** It replays the Python run's per-tick JSON log as a simple 3D mine with a minimalist industrial look. Godot is chosen because its scenes (`.tscn`) and GDScript are plain text that Claude can write directly, it's light, and it runs well on Apple Silicon. Unreal Engine is the later photoreal step (possibly on Matt's Windows desktop).

## Design principles
- Simple-first and readable. Use clean classes (MineMap, Robot, BeaconNetwork, GPBelief, SwarmManager, LeachColumn, Simulation).
- Deterministic: one seeded `numpy.random.default_rng` is passed everywhere, and robots iterate in a fixed id order.
- Frame things the way an operations person would: throughput, utilization, bottlenecks, dilution, recovery and energy per kg.
- The sim writes a per-tick log, and every viewer reads that log (matplotlib GIF now, Godot later).
- Every technique gets a plain-English explainer in `docs/how_it_works.md`. Kinetics and grades are illustrative, not fitted to real data. Say so.
- Write a plain-English README for non-technical readers, with the GIF at the top.

## Structure
```
sim/        Python simulation package
scripts/    run, render, what-if and comparison scripts
tests/      pytest invariants (determinism, collisions, battery, mass balance, GP)
godot/      Godot 4 project (later)
docs/       explainers, ideas backlog, Matt's sketches (PDFs from reMarkable)
media/      exported GIFs/PNGs used in README
runs/       per-tick JSON logs (generated, git-ignored)
```

## Tooling
- Python venv in `venv/` (git-ignored): numpy, scipy, matplotlib, pillow, pytest.
- Run: `venv/bin/python scripts/run_sim.py --seed 42` (realistic preset, 7 days; `--classic` for the original model). Tests: `venv/bin/python -m pytest tests/`.
- Godot 4.x (Matt will install). Git LFS is not installed yet. It's only needed if large binary assets appear; prefer small or procedural assets.
- GitHub: https://github.com/MattillaTheHun/swarm-mining-twin (public, created Nov 28, 2026). Remote `origin` uses SSH, and Matt's SSH key is already authorised. This repo's git config uses Matt's GitHub noreply email; keep it that way so his personal email never lands in public history. The `gh` CLI isn't installed.
