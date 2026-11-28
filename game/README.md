# Game demo (prototype)

A playable, video-game-style front end for the swarm mining twin, made for a booth or a TV. You watch the swarm map and mine a hidden rare-earth vein live, change the fleet with the keyboard or a game controller, and try to set a high score.

> **It's a game on an illustrative model.** The game drives the same simulation as the rest of this repo, and that model's grades, kinetics and costs are not calibrated to a real mine. Treat the scores as a way to explore trade-offs, not as forecasts.

## Run it

```bash
venv/bin/pip install -r requirements-game.txt   # adds pygame (optional dependency)
venv/bin/python -m game                         # windowed
venv/bin/python -m game --fullscreen            # booth / TV
```

Options:
- `--robots 12 --bays 1` sets the starting fleet.
- `--seed 7` sets the first free-play mine.
- `--challenge-seed 42` sets the mine everyone plays in challenge mode.
- `--scores PATH` sets where high scores are saved. The default is `game/highscores.json`, which is git-ignored.

## Two modes

- **Free play** (the attract mode) runs a 48-hour shift on a mine.
  - Changing the fleet restarts the shift on the same mine, so you can compare.
  - When a shift ends, a summary shows and the next mine starts by itself.
- **Challenge**: the most oxide in 48 simulated hours.
  - Everyone digs the same hidden deposit.
  - Pick a fleet (robots, charging bays, trails on or off) and press Start. The fleet is locked once the shift starts.
  - Top 10 scores per mine are saved locally with 3-letter initials.
  - Each board entry shows the fleet that earned it, so players learn from each other.

## Controls

| Action | Keyboard | Game controller |
|---|---|---|
| Robots + / − | ↑ ↓ (or + −) | D-pad up / down |
| Charging bays 1 → 2 → 3 | B | X |
| Pheromone trails on / off | P | B |
| Speed slower / faster (10 min/s … MAX) | ← → | LB / RB, or d-pad left / right |
| Pause | Space | A |
| Switch big map: belief / truth / uncertainty | V | Y |
| Restart this mine / new mine | R / N | — / Back |
| Challenge: open, start, play again | C, then Enter | Start, then A |
| Back out of the challenge | Esc | Back |
| Quit / fullscreen | Esc (in free play) / F | (the pad never quits) |

Any controller SDL recognises (Xbox, PlayStation, Switch Pro, many others) uses the Xbox labels above. Other joysticks fall back to raw button numbers. The pad mapping hasn't been tried on real hardware yet. Run `venv/bin/python -m game --pad-debug` to print what each press sends, and edit `PAD_BUTTONS` in [`app.py`](app.py) if needed.

## What to show (about 90 seconds)

1. **Fog lifting.** The big map is what the swarm *believes*: a Gaussian-process map built from noisy sensor readings, and grey fog means "unknown". The small map is the hidden truth that the robots can't see. Triangles are curious scouts and circles are greedy foragers.
2. **Pheromones.** Amber halos are "to ore" trails written on beacons the robots drop in the tunnels. That's how they recruit each other without GPS or a radio link to the surface.
3. **The charger bottleneck.** Press ↑ until you have 13–14 robots.
   - The charger-queue sparkline climbs, the pink "queued" share of the fleet bar grows, and a callout appears.
   - Press **B** for a second bay and watch the queue drain.
   - This is the same effect as the what-if chart in the main README.
4. **Hand over the controller.** Press **C** for the challenge, pick a fleet, set the speed to MAX and race the leaderboard.

## How it stays faithful to the model

- `sim/` is untouched.
  - [`session.py`](session.py) builds a normal `SimConfig` and calls the public `Simulation.step()`.
  - "Trails off" uses the same convention as `scripts/ablation.py` (`pheromone_weight = 0`).
- `tests/test_game.py` checks that a game-driven shift produces **exactly** the summary that `Simulation.run()` produces for the same settings.
- [`runner.py`](runner.py) steps the sim on a background thread, so the window stays smooth while the GP maps refit. Only that one thread ever steps the sim, in order, so runs stay deterministic: same seed and same fleet always give the same score. The window only draws read-only snapshots.

## Files

| File | What it does |
|---|---|
| `app.py` | window, input (keyboard + joystick), modes, overlays |
| `draw.py` | drawing; colors and map layers reused from `viz/style.py` and `viz/render.py` |
| `session.py` | one shift of the real `Simulation`, driven tick by tick |
| `runner.py` | background stepping + immutable frames for drawing |
| `scores.py` | local high-score JSON |

## Not built yet (follow-ups)

- **Sound:** dig clicks, a charger hum, a chime when a batch result arrives.
- **3D:** the Godot replay (already on the roadmap) could become the booth view.
- **Browser version:** so people can play from a link without installing anything.
- **Live fleet changes mid-shift.** Today a change restarts the shift. Adding robots mid-run would need a small, behavior-preserving hook in `sim/`.
- **A fleet budget for the challenge.** For example, robots cost points and bays cost more, which would make the charger trade-off the core decision. It needs checking across several mines first, because results on a single mine are noisy from one fleet size to the next.
- **A leach-feedback toggle** and an on-screen view of the learned leachability map.
