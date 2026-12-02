# Swarm Mining Twin

**A decentralized robot swarm maps and mines a hidden rare-earth vein, and learns from the processing plant which rock is worth digging.**

![A swarm of robots maps and mines a hidden rare-earth vein](media/swarm.gif)

*48 hours compressed into 16 seconds.*
- **Left:** the hidden ore body.
- **Middle:** what the swarm believes, built only from noisy sensor readings. Fog means "we don't know yet". Amber halos are pheromone trails.
- **Right:** how unsure the swarm still is.
- **Robots:** triangles are scouts, circles are foragers. Color shows what each one is doing.

## At a glance

- **The problem.** Many rare-earth deposits are narrow veins that conventional mines can't work profitably. Underground there's no GPS and almost no radio, so a central dispatcher can't run the fleet.
- **The approach.** Small robots coordinate the way a leafcutter ant colony does: simple local rules, no robot in charge. Three ideas work together:
  1. **Sensor fusion into a shared map.** Noisy readings become a Gaussian-process grade map plus an uncertainty map. That's the fog lifting in the GIF.
  2. **Digital pheromones.** Robots write "this way to ore" on beacons they drop in the tunnels. The result is about 5% more oxide *and* less waste rock.
  3. **The plant teaches the swarm, after a delay.** The robots can't sense whether rock will actually dissolve. The leach column reports each batch's recovery after a delay, and the swarm learns a map of which rock leaches well. [More below.](#the-distinctive-part-the-plant-teaches-the-swarm-after-a-delay)
- **The operations view.** It tracks throughput, fleet time split, charger queue, dilution and energy per kg.
  - The single charger becomes the bottleneck past about 10 robots.
  - Heating the leach slurry is over 90% of the energy.
- **Built like real software.** Runs are seeded and reproducible, with tests for collisions, battery limits and mass balance.

*All parameters are illustrative, not calibrated to a real mine.*

## What is this?

It's a **digital twin of a robot swarm mining a narrow rare-earth vein underground.** "Digital twin" means it's a simulation you can rewind, rerun and stress-test before building anything.

Rare earths go into the magnets inside EV motors, wind turbines and drones, and supply is concentrated in one country. Many rare-earth deposits are **narrow veins**, often under a metre wide. Conventional mines can't work them profitably, because a tunnel big enough for people and trucks hauls mostly waste rock. Small robots can follow a narrow vein closely, but they have to coordinate without GPS or a reliable radio link.

So the robots coordinate the way a **leafcutter ant colony** does:

| Leafcutter colony | This swarm |
|---|---|
| Scouts explore; foragers wait in the nest until recruited | Scout robots dig toward the unknown; foragers wait at the portal until something is worth digging |
| Foragers lay pheromone trails to good leaves | Robots carrying ore write "this way to ore" onto small beacons they drop in the tunnels |
| Leaves feed a fungus garden that digests them | Ore feeds a leach column that dissolves out the rare earths |
| The colony learns, hours later, to stop cutting plants that harm the fungus | The plant reports which rock leached badly, and the swarm learns to avoid it |

No robot is in charge. Each one follows the same few simple rules, and the tunnel network that emerges follows the hidden veins.

## The distinctive part: the plant teaches the swarm, after a delay

**The biology.** Leafcutter ants feed leaves to a fungus garden. When researchers gave colonies leaves treated with something harmful to the fungus (but harmless to the ants), the ants kept harvesting that plant at first. About **10 hours later** they stopped. The signal came from the garden, not from the leaf (Herz, Hölldobler & Roces 2008, *Behavioral Ecology*).

**The mining version.** It's the same blind spot:
- The robots' sensors read **grade** (how much rare earth is in the rock). They can't read **leachability** (how much of it will actually dissolve). Carbonate-rich rock eats acid and leaches poorly, and only the plant finds out.

```mermaid
flowchart LR
    A["Robots dig<br/>(sensors see grade only)"] --> B["Sort at the portal<br/>ore or waste"]
    B --> C["Leach column<br/>dissolves the rare earths"]
    C -- "batch recovery,<br/>reported later" --> D["Recovery map<br/>(second Gaussian process)"]
    D -- "dig score = grade × predicted recovery<br/>weaker trails to poor feed" --> A
```

**The loop step by step:**
1. Every batch is tagged with where it was dug.
2. The column measures how much of it dissolved and reports the result back after a delay.
   - The delay is one hour in these runs; think of a quick assay on a sample.
   - A real plant could take a shift or more. Longer delays are on the roadmap.
3. A second Gaussian process turns those sparse, delayed results into a **leachability map**.
4. Robots then score rock by *grade × predicted recovery*. Haulers lay weaker pheromone trails to ore that leached poorly.

![The plant teaches the swarm](media/feedback_loop.png)

**What it found:**
- **The learning works.** From about 50 batch results, the learned map tracks the hidden truth with a correlation of **0.89** in this run. Across 8 test mines, 6 were in the 0.86–0.93 range (median 0.88, lowest 0.46).
- **Acting on it is a quality lever, not a throughput lever.** Plant recovery rises about 1 point, or about 4 points in a test mine with stronger carbonate zones. Total oxide drops about 2.5%, because the swarm leaves some rich but poorly leaching rock in the ground.
- **What decides whether that's worth it:** acid cost, which isn't priced yet. That's the next modelling step.

In mining language this is **mine-to-mill**, or **geometallurgy**. Mines normally do it with drill-core testwork before mining and reconcile against the plant later. Here the loop runs live, while the mine is being dug.

## How it works, in one minute

1. **Sense.** Every robot reads the rock around it with a noisy sensor (think handheld XRF).
2. **Fuse.** All readings go into one shared map built with a **Gaussian process**. The GP turns scattered, noisy points into a best-guess grade map *and* an uncertainty map.
3. **Decide.** Each robot scores the rock faces it could dig. The score is *predicted grade + curiosity × uncertainty*, which is the explore/exploit trade-off from Bayesian optimisation.
   - Scouts are curious: uncertain rock looks exciting.
   - Foragers are greedy: they only leave the nest for faces that are worth it.
   - Pheromone trails, travel distance, crowding and "keep tunnels narrow" also count.
4. **Dig, haul, recharge.** Robots dig, haul full buckets to the portal, and recharge when their battery runs low. Charging bays are shared, so robots may queue.
5. **Learn from the plant.** Ore above cut-off grade goes to the leach column (kinetics: Arrhenius temperature and pH). Its batch results train the second Gaussian process, as described above.

Each idea has a plain-English explainer in [docs/how_it_works.md](docs/how_it_works.md), including *"Gaussian fusion vs. Kalman filter vs. Gaussian process"*.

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

### What is each rule worth? (ablation)

![Ablation](media/ablation.png)

An **ablation** switches off one part at a time and measures what's lost. Here it's a 2 × 2 design (pheromones on/off × plant feedback on/off), run on the same 8 mines so every variant faces identical rock.

| Variant | Oxide recovered | Plant recovery | Waste in rock dug |
|---|---|---|---|
| Full swarm | 435 kg | 60.2% | 61% |
| Pheromones off | 413 kg | 60.9% | 65% |
| Plant feedback off | 446 kg | 59.1% | 58% |
| Both off | 407 kg | 60.4% | 63% |

- **Pheromones win on both counts.** They give 5–10% more oxide *and* less waste, because trails pull idle foragers straight to proven ore instead of digging test tunnels.
- **Plant feedback is a trade-off.** It gives higher plant recovery for slightly less oxide (see [above](#the-distinctive-part-the-plant-teaches-the-swarm-after-a-delay)).

## For reviewers: where to look in the code

| Idea | File |
|---|---|
| Gaussian-process sensor fusion (grade map and leachability map) | [sim/belief.py](sim/belief.py) |
| Ant rules: face scoring, nest rule, collisions, charger queue | [sim/swarm.py](sim/swarm.py), [sim/robot.py](sim/robot.py) |
| Beacon pheromones: evaporation by time decay, diffusion by gossip | [sim/pheromones.py](sim/pheromones.py) |
| Leach kinetics, mass and energy balance, delayed batch results | [sim/processing.py](sim/processing.py) |
| The tick loop that ties it together, including the feedback step | [sim/simulation.py](sim/simulation.py) |
| Procedural mine: veins, carbonate zones | [sim/mine_map.py](sim/mine_map.py) |
| Invariants: determinism, one robot per cell, battery limits, mass balance, GP | [tests/test_sim.py](tests/test_sim.py) |

The code is plain Python classes (`MineMap`, `Robot`, `SwarmManager`, `GPBelief`, `BeaconNetwork`, `LeachColumn`, `Simulation`) on numpy and scipy. Each run also writes a per-tick replay log for a 3D viewer.

## Run it yourself

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python scripts/run_sim.py --seed 42 --classic   # the published GIF + charts into media/ (~30 s)
venv/bin/python scripts/what_if.py               # fleet x charger sweep (~3 min, parallel)
venv/bin/python scripts/ablation.py              # rule ablation (~2 min, parallel)
venv/bin/python -m pytest tests/                 # invariants
```

Every run is **seeded and deterministic**: the same seed gives byte-identical results. Try `--robots 12 --bays 2`, or `--no-feedback`.

**Playable demo (prototype):** `venv/bin/pip install -r requirements-game.txt`, then `venv/bin/python -m game`. You change the fleet live and watch the charger bottleneck appear. See [game/README.md](game/README.md).

## Honest limits

- **Illustrative, not calibrated.** Grades, kinetics, battery and speeds are chosen to make the dynamics visible. They aren't fitted to a real mine.
  - The mine is a fictional 30 m × 20 m slice of a vein system.
  - Grades are the same order of magnitude as real narrow-vein REE deposits (e.g. about 0.65% TREO reported at Bokan Mountain, Alaska).
- **Optimistic plant.** Real vein minerals such as monazite and bastnäsite usually need much harsher processing than this 35 °C dilute-acid leach (e.g. concentrated acid at a few hundred °C). The leach column stands in for "the plant" so the feedback loop can be studied.
- **Fast feedback.** Batch results come back after one hour. Real assay turnaround is usually longer.
- **Ideal comms (for now).** Every robot shares the map instantly. A degraded-comms mode, where maps sync only when robots meet or return to the portal and the beacons carry coordination, is next.
- **Simplified physics.** It's a 2D grid with one robot per tunnel cell. Robots stuck head-on in a single-lane drift eventually squeeze past each other, counted as congestion. There's no rock mechanics, ventilation or water.
- **Scale and energy aren't physically consistent yet.**
  - The robots work in 0.5 m × 0.7 m drifts, yet each one carries about 1.9 t per trip. Real loaders carry about 1 t and are at least 1.1 m wide.
  - Breaking rock costs about 0.7 kWh per m³. Our own estimate for robot-scale hard-rock breaking is tens of kWh per m³.
  - Robots travel only 0.5 m per minute.
  - So the absolute kg and kWh figures aren't physically meaningful. What the model supports is comparisons between variants on the same mines.
- **Sensing and beacons pass through rock.**
  - Robots read grade up to 1 m into solid rock. Real XRF reads only the exposed surface; natural gamma reaches roughly the outer 15 cm.
  - Beacons link through rock. Real short-range radio follows the tunnel and fades at corners.
- **No grade-control error or ground support.**
  - Loads are sorted on their true grade, so ore is never misclassified.
  - There are no span limits, pillars or backfill.
  - The "keep tunnels narrow" rule also leaves some known ore in the tunnel walls.
- **A realism pass is in progress.** It works from a sourced scale sheet and adds:
  - drift-and-fill with span limits and backfill;
  - a hidden rock-strength field;
  - tethered diggers with battery haulers and scouts;
  - surface-only sensing;
  - beacons that link along tunnels.

  The current model will stay available as a "classic" setting, so these results can still be reproduced.

## Roadmap

- [x] Python 2D twin: GP mapping, ant-rule swarm, beacons, plant feedback, KPIs, what-if, ablation
- [x] Playable game demo (pygame prototype): live fleet controls, scoreboard, challenge mode
- [ ] **Realism pass** (in progress): realistic robot scale and rock-breaking energy, tethered vs. battery power, drift-and-fill with span limits and backfill, surface-only sensing, grade-control error, beacons limited to line of sight
- [ ] **Godot 4 3D view**: replay the run log as a minimalist "digital factory" scene
- [ ] Degraded-comms experiment (ideal vs. degraded vs. degraded + pheromones)
- [ ] Economic objective (price oxide, acid and energy), so the feedback loop is judged on margin
- [ ] Bayesian optimisation vs. classic DOE on leach conditions (pH, temperature, particle size)
- [ ] Bioreactor version of the plant, with slower kinetics and longer feedback delays
- [ ] Genetic algorithm to evolve the swarm's settings ("directed evolution in silico")
- [ ] Unreal Engine photoreal version

More ideas are in [docs/ideas_backlog.md](docs/ideas_backlog.md).

---

*Built for fun by [Matt Janas](https://www.linkedin.com/in/mattjanas), a chemical engineer and Michigan Ross MBA candidate who optimized the natural gas–fired drying operation at a Wyoming bentonite mine.*

**More projects:** [github.com/MattillaTheHun](https://github.com/MattillaTheHun), including [f1-lattice-twin](https://github.com/MattillaTheHun/f1-lattice-twin), which finds the optimal F1 pit window from real race data.
