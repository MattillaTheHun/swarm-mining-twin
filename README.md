# Swarm Mining Twin

![A swarm of robots maps and mines a hidden rare-earth vein](media/swarm.gif)

*48 hours compressed into 16 seconds.*
- **Left:** the hidden ore body.
- **Middle:** what the swarm believes, built only from noisy sensor readings. Fog means "we don't know yet". Amber halos are pheromone trails.
- **Right:** how unsure the swarm still is.
- **Robots:** triangles are scouts, circles are foragers. Color shows what each one is doing.

---

## What is this?

It's a **digital twin of a robot swarm mining a narrow rare-earth vein underground.** "Digital twin" means it's a simulation you can rewind, rerun and stress-test before building anything.

Rare earths go into the magnets inside EV motors, wind turbines and drones, and supply is concentrated in one country. Many rare-earth deposits are **narrow veins**, often under a metre wide. Conventional mines can't work them profitably, because a tunnel big enough for people and trucks hauls mostly waste rock. Small robots can follow a narrow vein closely. But underground there's **no GPS and almost no radio**, so the swarm can't wait for instructions from a central dispatcher.

So the robots coordinate the way a **leafcutter ant colony** does:

| Leafcutter colony | This swarm |
|---|---|
| Scouts explore; foragers wait in the nest until recruited | Scout robots dig toward the unknown; foragers wait at the portal until something is worth digging |
| Foragers lay pheromone trails to good leaves | Robots carrying ore write "this way to ore" onto small beacons they drop in the tunnels |
| Leaves feed a fungus garden that digests them | Ore feeds a leach column that dissolves out the rare earths |
| The colony learns to stop cutting plants that harm the fungus | The plant reports which rock leaches badly, and the swarm learns to avoid it |

No robot is in charge. Each one follows the same few simple rules, and the tunnel network that emerges follows the hidden veins.

## How it works, in one minute

1. **Sense.** Every robot reads the rock around it with a noisy sensor (think handheld XRF).
2. **Fuse.** All readings go into one shared map built with a **Gaussian process**. The GP turns scattered, noisy points into a best-guess grade map *and* an uncertainty map. That's the fog lifting in the GIF.
3. **Decide.** Each robot scores the rock faces it could dig. The score is *predicted grade + curiosity × uncertainty*, which is the explore/exploit trade-off from Bayesian optimisation.
   - Scouts are curious: uncertain rock looks exciting.
   - Foragers are greedy: they only leave the nest for faces that are worth it.
   - Pheromone trails, travel distance, crowding and "keep tunnels narrow" also count.
4. **Dig, haul, recharge.** Robots dig, haul full buckets to the portal, and recharge when their battery runs low. Charging bays are shared, so robots may queue.
5. **Learn from the plant.** Ore above cut-off grade goes to the leach column (kinetics: Arrhenius temperature and pH). Each batch's recovery comes back an hour later and trains a second GP. The swarm then prefers rock that actually dissolves.

There are plain-English explainers for each idea, including *"Gaussian fusion vs. Kalman filter vs. Gaussian process"*, in [docs/how_it_works.md](docs/how_it_works.md).

## What the twin shows

### One run, by the numbers (seed 42, 8 robots, 1 charging bay, 48 hours)

![Operations KPIs](media/kpis.png)

- **The fog lifts.** The swarm correctly flags **99% of the ore cells** and knows **72% of the whole area** to within ±0.2% grade (1σ). It started knowing nothing.
- **Throughput.** It recovered **323 kg of rare-earth oxide** at 62% plant recovery.
- **Where the robots' time goes.**

  | Activity | Share of fleet time |
  |---|---|
  | Driving to faces | 33% |
  | Hauling | 25% |
  | Waiting in the nest (foragers with nothing worth digging) | 21% |
  | Charging | 11% |
  | Queueing at the charger | 5% |
  | Digging | 5% |

  Like most mines, this is a **logistics problem more than a digging problem**.
- **Dilution.** About two-thirds of the rock dug is waste, mostly from tunnelling out to find the veins. Sorting at the portal lifts the plant feed to 0.56% oxide, against 0.25% for everything dug.
- **Energy.** Heating the leach slurry is more than 90% of the energy per kg of oxide. The robots are a rounding error. The lever is heat integration or a lower-temperature leach, not better batteries.

### What-if: how many robots, how many chargers?

![What-if sweep](media/what_if.png)

- **Queueing grows fast with one charging bay:**

  | Robots | Fleet time queueing |
  |---|---|
  | 8 | 4% |
  | 12 | 17% |
  | 14 | 30% |

  A second bay keeps queueing under 2% at every fleet size tested.
- **Throughput flattens past about 10 robots.** Robots 13 and 14 add nothing with a single bay.
- **Caveat:** results vary about ±25% from mine to mine. With 5 mines, the second bay's throughput gain (roughly 5–10% at 10–14 robots) is suggestive, not proven. More mines are needed before spending capex on it.

### What is each rule worth?

![Ablation](media/ablation.png)

Same 8 mines, same fleet, one rule switched off at a time:

- **Pheromone recruitment helps.** With trails off, the swarm recovers 5–10% less oxide and digs more waste. Trails pull idle foragers out of the nest to proven ore.
- **The plant feedback loop is a quality lever, not a throughput lever (yet).**
  - It raises plant recovery: about +1 point in these mines, about +4 points in a test mine with stronger carbonate zones.
  - The swarm then leaves some rich but poorly leaching rock behind, so total oxide is flat to slightly down.
  - Whether that's the right call depends on acid cost, which the model doesn't price yet. Adding an economic objective is the next modelling step.

## Run it yourself

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python scripts/run_sim.py --seed 42     # GIF + KPI charts into media/ (~30 s)
venv/bin/python scripts/what_if.py               # fleet x charger sweep (~3 min, parallel)
venv/bin/python scripts/ablation.py              # rule ablation (~2 min, parallel)
venv/bin/python -m pytest tests/                 # invariants: determinism, no collisions, mass balance, GP
```

Every run is **seeded and deterministic**: the same seed gives byte-identical results. Try `--robots 12 --bays 2`, or `--no-feedback`.

## What's in the box

```
sim/          the twin: mine generator, sensors, GP belief map, beacons, robots, swarm rules, leach column, KPIs
viz/          industrial-style renderer (GIF + charts)
scripts/      run, what-if and ablation entry points
tests/        invariants the sim must always satisfy
docs/         plain-English explainers and the ideas backlog
media/        the images on this page
```

The code is built around plain classes: `MineMap`, `Robot`, `SwarmManager`, `GPBelief`, `BeaconNetwork`, `LeachColumn` and `Simulation`. Each run also writes a per-tick replay log (`runs/seed42.json`) for a 3D viewer.

## Honest limits

- **Illustrative, not calibrated.** Grades, kinetics, battery and speeds are chosen to make the dynamics visible. They aren't fitted to a real mine.
  - The mine is a fictional 30 m × 20 m slice of a vein system.
  - Grades are the same order of magnitude as real narrow-vein REE deposits (e.g. about 0.65% TREO reported at Bokan Mountain, Alaska).
- **Ideal comms (for now).** Every robot shares the map instantly. A degraded-comms mode, where maps sync only when robots meet or return to the portal and the beacons carry coordination, is next.
- **Simplified physics.** It's a 2D grid with one robot per tunnel cell. Robots stuck head-on in a single-lane drift eventually squeeze past each other, counted as congestion. There's no rock mechanics, ventilation or water.

## Roadmap

- [x] Python 2D twin: GP mapping, ant-rule swarm, beacons, leach feedback, KPIs, what-if, ablation
- [ ] **Godot 4 3D view**: replay the run log as a minimalist "digital factory" scene
- [ ] Degraded-comms experiment (ideal vs. degraded vs. degraded + pheromones)
- [ ] Bayesian optimisation vs. classic DOE on leach conditions (pH, temperature, particle size)
- [ ] Genetic algorithm to evolve the swarm's settings ("directed evolution in silico")
- [ ] Unreal Engine photoreal version

More ideas are in [docs/ideas_backlog.md](docs/ideas_backlog.md).
