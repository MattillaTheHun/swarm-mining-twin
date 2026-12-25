# Swarm Mining Twin

**A decentralized robot swarm maps and mines a hidden rare-earth vein, and learns from the processing plant which rock is worth digging.**

![A swarm of robots maps and mines a hidden rare-earth vein](media/realistic/swarm.gif)

*A week underground compressed into 14 seconds (realistic model, honest geology, seed 42). The full two-week run is [further down](#honest-limits).*
- **Left:** the hidden ore body. Light grey is tunnel the robots dug; dark squares are backfill.
- **Middle:** what the swarm believes, built only from noisy sensor readings. Fog means "we don't know yet". Amber halos are pheromone trails; thin blue lines are the beacons' radio links back to the portal.
- **Right:** how unsure the swarm still is.
- **Robots:** triangles are scouts that drill probe holes, diamonds are tethered diggers, circles are battery haulers. Color shows what each one is doing.

## At a glance

- **The problem.** Many rare-earth deposits are narrow veins that conventional mines can't work profitably. Underground there's no GPS and almost no radio, so a central dispatcher can't run the fleet.
- **The approach.** Small robots coordinate the way a leafcutter ant colony does: simple local rules, no robot in charge. Three ideas work together:
  1. **Sensor fusion into a shared map.** Readings from face XRF, gamma counters, probe holes, bucket XRF and delayed lab assays become one Gaussian-process grade map plus an uncertainty map. That's the fog lifting in the GIF. Lab results also recalibrate the robots' sensors as the mine is dug.
  2. **Digital pheromones on beacons.** Robots drop small beacons in the tunnels. The beacons carry "this way to ore" marks and form a radio mesh that relays the map to and from the portal.
  3. **The plant teaches the swarm, after a delay.** The robots can't sense whether rock will actually dissolve. The leach column reports each batch's recovery, and the swarm learns a map of which rock leaches well. [More below.](#the-distinctive-part-the-plant-teaches-the-swarm-after-a-delay)
- **Made realistic, one sourced step at a time.** Robot scale, rock strength, tethered vs. battery power, span limits and backfill, real sensors, radio that follows the tunnels, a map that lives at the portal, and erratic, faulted veins that have to be found. Every number traces to a source in the [scale sheet](docs/scale_sheet.md). The original model is kept as a "classic" preset, so every earlier result still reproduces.
- **The operations view.** The default fleet is 2 scouts, 2 tethered diggers, 4 battery haulers and 1 charger. On honest geology it delivers 80% of a 30 m × 20 m slice's ore (40–145 t, depending on the mine) to the plant in a median of about 6.4 days. The bottleneck moved as the model got more real: from the charger, to haulage, to finding the vein. Now probe holes are worth almost 3 days per slice, while a fifth and sixth hauler no longer clearly help, and a second charger changes nothing.
- **What realism overturned.** Two favourite results from the first version didn't survive. Pheromone trails stopped paying once the shared map was good, and hurt until the rule was fixed the way real ants do it. The plant feedback loop stopped mattering once the fleet could mine everything. [The realism pass](#the-realism-pass-from-toy-model-to-sourced-model) has the details.
- **Built like real software.** Runs are seeded and reproducible. 42 tests cover collisions, battery limits, mass balance, radio physics and a fingerprint of the classic model's output. Rules are judged on the same 20 mines with paired statistics, not on one showcase run.

*All parameters are illustrative. The realistic values are sourced estimates for comparing designs, not forecasts for a real mine.*

## The 3D replay (Godot)

![3D replay: a digger cutting the face, a hauler loading, the swarm's belief map and the hidden vein](media/godot/swarm_3d.webp)

*The same one-week run in 3D. Python is the source of truth: the Godot view replays the run's log minute by minute. The rock chunks, sparks and dust are cosmetic effects on top of it.*

- **What you see.** The mine is carved out of a 30 m × 20 m slab exactly as the swarm dug it.
  - **Rock:** colour, fractures and how the rock breaks follow the simulation's hidden rock-strength field. Crumbly vein margins shed gravel; hard granite throws sparks.
  - **Robots:** original industrial designs sized to the simulation's 0.5 m drifts. Scouts drill probe holes, tethered diggers trail their power cables back to the portal, and battery haulers carry the broken rock to the leach column.
  - **Effects:** rock breaks off the face with sparks and dust, gravel spills onto the floor, and haulers load the muck heaps into their ore holds.
- **Game-style map layers.** Toggle the true veins (hidden from the robots), the swarm's belief map, uncertainty fog, beacons and pheromone glow, the radio mesh, probe holes, tether cables, x-ray rock and backfill.
- **Controls.** A timeline, playback speed and a chase camera that follows any robot. The operations KPIs update live. Sound and music are synthesized.

| | |
|---|---|
| ![A tethered digger cuts the face while a hauler waits at the muck pile](media/godot/closeup.jpg) | ![Map layers: swarm belief, uncertainty fog, beacon radio mesh, and the hidden vein](media/godot/layers.jpg) |

![Meet the fleet: a battery hauler, a tethered digger and a scout](media/godot/fleet.jpg)

Prototyped in Python, visualized in Godot 4 for speed; Unreal Engine is the next step for a photoreal version. How to run it, the controls and how each piece is built: [godot/README.md](godot/README.md).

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

**On the realistic model the loop has nothing to steer.** The fleet mines the whole slice in about 5 days, so knowing which rock leaches well doesn't change what gets dug (20 mines: no measurable effect). Geometallurgy pays when there's more ore than capacity and the mine must choose what to dig first: a bigger deposit, a smaller fleet, or a plant that limits throughput. That's where the loop goes next.

## How it works, in one minute

1. **Sense.** Scouts drill 4 m probe holes and count natural gamma; every robot reads exposed faces with XRF; haulers scan each bucket; every dug cell goes to the lab, with results back 36 hours later.
2. **Fuse.** All readings go into one map built with a **Gaussian process**, each weighted by its own noise. The GP turns scattered, noisy points into a best-guess grade map *and* an uncertainty map. Lab results also teach each robot's XRF its own offset.
3. **Decide.** Each robot scores the rock faces it could dig. The score is *predicted grade + curiosity × uncertainty*, the explore/exploit trade-off from Bayesian optimisation.
   - Scouts are curious: uncertain rock looks exciting, so that's where they drill.
   - Diggers are greedy: they only cut faces the map rates as worth it, minus how long the rock will take to break.
   - Pheromone trails, travel distance and crowding also count.
4. **Dig, haul, fill, recharge.** Tethered diggers break rock; battery haulers carry it out, sorted on measured grade into ore for the plant and waste for backfill. Span limits decide how wide a drift can open. Robots recharge when their battery runs low, and may queue at the charger.
5. **Stay in touch.** Readings hop over the beacon mesh to the portal, which fuses the map and sends it back. A robot out of radio contact holds its readings and works from its last copy of the map.
6. **Learn from the plant.** Ore above cut-off grade goes to the leach column (kinetics: Arrhenius temperature and pH). Its batch results train a second Gaussian process, as described above.

Each idea has a plain-English explainer in [docs/how_it_works.md](docs/how_it_works.md), including *"Gaussian fusion vs. Kalman filter vs. Gaussian process"* and *"How a robot knows where it is"*.

## The realism pass: from toy model to sourced model

The first version (below) made the swarm's logic visible but cut physical corners: robots carried 1.9 t, sensors saw through rock, and radio passed through solid granite. The realism pass replaced each shortcut with a sourced estimate, one step at a time, and re-checked the results after every step. The full story, including predictions that turned out wrong, is in the [build log](docs/build_log.md).

| Step | What changed | What it taught |
|---|---|---|
| 1. Real scale | 0.5 m robots carrying 0.1 t, a 100 m haul to the surface, realistic charging | Travel inside the slice is almost free; hauling and charging are the real work |
| 2. Rock strength | A hidden strength field: a few minutes per cell in weak vein margins, about 2 hours in host rock | Robots learn hardness from how long each cut takes (a soft sensor) and follow the soft margins |
| 3. Roles and power | Scouts, tethered diggers and battery haulers | Tethered diggers produce 2–5× more than all-battery; the bottleneck moves to haulage |
| 4. Ground control | Span limits from case histories; drift-and-fill with paste and waste backfill | Extraction rises from 92% to 97%; keeping waste underground saves haulage (+20% oxide) |
| 5. Sensing | Face XRF, gamma, 4 m probe holes, bucket XRF, 36 h lab assays, grade control on measured grade | Probe holes solve exploration on hard mines; lab results calibrate XRF from 25% error to 2% |
| 6. Radio | A decibel link budget from mine-tunnel measurements; beacons dropped before contact is lost | The old rule's links went through rock half the time; the new mesh keeps robots in contact 99.7% of the time |
| 7. Fleet and rules | The map lives at the portal; the fleet mix is sized on 20 mines; every rule is re-checked | Haulers are the lever, not chargers or diggers; pheromones and plant feedback stop paying (below) |
| 8. Honest exploration | Erratic veins with barren stretches and faults, noisy pXRF on probe chips, optional surface drill holes | Finding the vein becomes the bottleneck; probe holes save 2.6 days per slice, surface holes another 0.9 |
| 9. Re-baseline | Step 8's honest world becomes the default, with the map-bias fix; the main lessons re-checked | Exploration lessons get stronger, fleet lessons get weaker; tethers and the fixed smell rule still hold |

![Step 7: sizing the fleet and re-checking the rules](media/step7.png)

**What step 7 found** (20 mines × 7 days per setup, each mine compared with itself):
- **Haulers are the lever.** With 2 haulers, oxide drops by a fifth and the slice never gets 80% mined within the week. Each hauler up to 6 makes the slice faster; 6 reach 80% in 3.9 days instead of 4.9, for the same robot-days. Beyond that, traffic in the narrow drifts takes over.
- **Chargers and diggers aren't the limit any more.** A second charging bay changes nothing, and neither does a third digger. The classic model's charger queue disappeared once the diggers were tethered.
- **One scout is enough in the model.** It matched two on the median mine, on smooth and rough geology alike, for 11–17% fewer robot-days. The default keeps two for now: the model has no breakdowns, and a lone scout is a single point of failure.
- **Pheromones turned harmful, and the ants showed the fix.** A trail's smell reaches every face along the haul drift, waste faces included. Under the old rule, smell alone could make a digger cut a waste face beside a busy haul route. In the classic model that cost a minute; in hard rock it costs hours, and on the worst mine the diggers mined only a quarter of the ore. Real ants follow a trail *to* the food; they don't harvest the trail's edges. So now smell only ranks faces the map already rates worth digging. That recovered about 8% of the oxide in total over 20 mines.
- **With a good shared map, trails add little.** The fixed rule and "pheromones off" are statistically level. Probe holes and lab assays already tell the swarm where the ore is. We expected pheromones to earn their keep when the map *can't* be shared. Step 11 tested that, and they didn't ([results](docs/scale_sheet.md#step-11-no-gps-no-network-what-each-one-costs)).
- **Sharing the map via the portal cost nothing.** Results were identical to instant sharing on 12 of 20 mines and level overall (p = 0.67), because the beacon mesh keeps robots in contact over 99% of the time.
- **Tethers stay.** An all-battery fleet produces 78% less, and even 2030 battery packs produce 64% less, worse on every one of the 20 mines.
- **About 1 mine in 7 is fragile.** The swarm stalls for days because it hasn't found part of the vein, and which mines stall shifts with small rule changes. That's the next robustness problem to solve.

![Step 8: what exploration really costs](media/step8.png)

**What step 8 found** (20 mines × 14 days per setup):
- **Honest geology is the biggest cost.** Real narrow veins have barren stretches, pinch and swell, and faults that shift them sideways. With that, a slice holds 28% less ore, the swarm needs about twice as long to deliver its first 10%, and 80% takes 6.5 days instead of 4.9. Each tonne of ore costs about 4 t of waste instead of 2.4, because the swarm drives more tunnel to find and follow a broken vein.
- **Probe holes buy time, not metal.** Without them, 80% takes 9.1 days instead of 6.5; by day 14 the swarm has found the vein anyway by digging for it. Surface drill holes every 15 m bring 80% forward by another 0.9 days. It's the usual exploration trade: spend early, produce sooner.
- **Fast, noisy assays beat slow, accurate ones for decisions.** Field pXRF on probe chips costs under 1% of oxide against perfect readings. Sending chips to the lab instead (36 h) delays the start by three-quarters of a day and makes the swarm drill 25% more while it waits, though it catches up by day 14. Real mines split the work the same way: field instruments for decisions, the lab for reconciliation.
- **4 m probe holes stay.** 2 m holes, closer to what a small robot drill has reached so far, cost about half a day per slice.
- **The map was biased low, and fixing it helps.** A low reading looked more precise than it was. Putting a floor under every reading's error finds more of the vein (93% vs 90%) and gives more oxide on 15 of 20 mines (p = 0.02). It became the default in step 9.

![Step 9: the honest world becomes the default](media/step9.png)

**What step 9 found** (20 mines × 14 days per setup, on the new default; each mine compared with itself, and "p" is a paired test on days to 80%):
- **The honest world is slower and leaner.** A slice holds a median 98 t of ore instead of 136. The first 10% reaches the plant after 2.25 days instead of 1.1, and 80% after 6.4 days instead of 4.9. Each tonne of ore costs 3.9 t of waste instead of 2.4.
- **Exploration lessons got stronger.** Without probe holes, 80% takes 2.75 days longer, slower on 18 of 20 mines (p < 0.001). Sending probe chips to the lab instead of reading them on the spot costs a day (17 of 20 mines, p = 0.001). 2 m probe holes cost 0.4 days (14 of 20, p = 0.009). Fast, noisy field readings beat slow, accurate ones for steering the swarm.
- **Fleet lessons got weaker.** Dropping to 3 haulers still costs 0.6 days (17 of 20 mines, p = 0.001), but 6 haulers are no longer clearly faster (p = 0.34). A third digger, a third scout, one scout fewer and a second charger all made no clear difference. When finding the vein is the limit, extra hands mostly wait.
- **Tethers and the ant-style smell rule still hold.** All-battery fleets produce 67% less oxide in two weeks and 19 of 20 mines never reach 80%; even 2030 packs leave 13 of 20 short. The old smell rule is 1.75 days slower, slower on 19 of 20 mines (p < 0.001).
- **Still no payoff from pheromones, plant feedback or instant comms.** Each is level with the default (p = 0.62, 0.08 and 0.32). The map does the steering.
- **The map-bias fix stays.** Without it the swarm gets less oxide on 15 of 20 mines (p = 0.017 on oxide).
- **Robot-days per slice:** 51 for the default fleet (8 robots × 6.4 days), the lowest of the fleets tested apart from one scout fewer (50). The default keeps two scouts as insurance against a breakdown, which the model doesn't simulate yet.

## The first version (classic model)

The original model made the swarm's logic easy to see: eight identical robots that dig and haul their own rock, sensors that see 1 m into the rock, and a 48-hour shift. It is kept as the "classic" preset (`--classic`), and a test checks that it still produces exactly the same output. Its results are below; the realism pass above shows which of them held up.

![The classic model: 48 hours compressed into 16 seconds](media/swarm.gif)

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
| Sensors, lab assays, XRF calibration and grade control | [sim/sensing.py](sim/sensing.py) |
| Radio link budget and the self-healing beacon mesh | [sim/radio.py](sim/radio.py) |
| Every realistic parameter, with its source | [sim/config.py](sim/config.py) (`SimConfig.realistic`), [docs/scale_sheet.md](docs/scale_sheet.md) |
| Ant rules: face scoring, nest rule, collisions, charger queue | [sim/swarm.py](sim/swarm.py), [sim/robot.py](sim/robot.py) |
| Beacon pheromones: evaporation by time decay, diffusion by gossip | [sim/pheromones.py](sim/pheromones.py) |
| Leach kinetics, mass and energy balance, delayed batch results | [sim/processing.py](sim/processing.py) |
| The tick loop that ties it together, including the feedback step | [sim/simulation.py](sim/simulation.py) |
| Procedural mine: veins, carbonate zones, rock strength, span limits, backfill | [sim/mine_map.py](sim/mine_map.py) |
| Invariants: determinism, one robot per cell, battery limits, mass balance, GP, radio, the classic fingerprint | [tests/test_sim.py](tests/test_sim.py) |
| The run as a replay file for the 3D view | [scripts/export_replay.py](scripts/export_replay.py) |
| The 3D replay: carved rock, robots, map layers, cosmetic physics, HUD | [godot/](godot/README.md) |

The code is plain Python classes (`MineMap`, `Robot`, `SwarmManager`, `GPBelief`, `BeaconNetwork`, `LeachColumn`, `Simulation`) on numpy and scipy. `scripts/export_replay.py` turns a run into a compact replay file that the Godot project plays back.

## Run it yourself

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python scripts/run_sim.py --seed 42             # realistic model, two weeks: GIF + charts into media/realistic/ (~6 min)
venv/bin/python scripts/run_sim.py --seed 42 --ticks 10080 --frame-every 60   # the one-week GIF at the top of this page
venv/bin/python scripts/run_sim.py --seed 42 --classic   # the first version: GIF + charts into media/ (~30 s)
venv/bin/python scripts/step7.py --report                # re-draw the step 7 comparison from saved runs
venv/bin/python -m pytest tests/                         # invariants (~1 min)
```

Every run is **seeded and deterministic**: the same seed gives byte-identical results. Try `--bays 2` or `--no-feedback`. The realism comparisons (`scripts/step7.py`, `step8.py`, `step9.py`, `sensing.py`, `ground_control.py`, `radio.py`) run hundreds of one- to two-week mines and take one to six hours each on a laptop; `scripts/overnight.sh` runs them all. Steps 5–8 keep the kinder world they were published in (`KIND_WORLD` in `sim/config.py`), so their numbers still reproduce.

**3D replay:** install [Godot 4](https://godotengine.org/download), then open `godot/project.godot` and press Play, or run `/Applications/Godot.app/Contents/MacOS/Godot --path godot`. See [godot/README.md](godot/README.md).

**Playable demo (prototype, classic model):** `venv/bin/pip install -r requirements-game.txt`, then `venv/bin/python -m game`. You change the fleet live and watch the charger bottleneck appear. See [game/README.md](game/README.md).

## Honest limits

- **Illustrative, not calibrated.** The realistic values are sourced estimates (see the [scale sheet](docs/scale_sheet.md)), but nothing is fitted to a real mine. Use the model to compare designs on the same mines, not to forecast tonnes or costs.
  - The mine is a fictional 30 m × 20 m horizontal slice of a vein system.
  - Grades are the same order of magnitude as real narrow-vein REE deposits (about 0.6% TREO at [Bokan–Dotson Ridge, Alaska](https://investornews.com/member_news/ucore-updates-mineral-resource-estimate-and-technical-report-for-bokan-dotson-ridge-rare-earth-property/?print=pdf)).
  - The simulated veins are wider than the ones this idea is for: 1.6 m on the median, with only 17% of their length under a metre. A crewed mine could work veins that wide with less waste than this swarm moves. We expected the swarm to come out ahead on thinner veins, so we tested it on 20 mines per width. **It doesn't, yet:** on veins of about 1.1, 0.7 and 0.5 m it still breaks more waste per tonne of ore than a crewed mine would, and the gap grows as veins get thinner ([scale sheet, step 10](docs/scale_sheet.md#thinner-veins-tested)). A newer digging rule, still optional, shows where the gap comes from: given a map of the vein, the swarm breaks less waste than a 1.5 m wide crewed mine on 19 of 20 thin-vein mines; finding the vein itself, it still breaks more on all of them ([step 13](docs/scale_sheet.md#step-13-a-crewed-mine-on-the-same-rock)).
  - The robot is a research concept: no commercial machine narrower than about 1.1 m hauls rock today. It is scaled down from the smallest real machines, in the line of EU research robots such as ROBOMINERS.
- **Optimistic plant.** Real vein minerals such as monazite and bastnäsite usually need much harsher processing than this 35 °C dilute-acid leach (e.g. concentrated acid at a few hundred °C). The leach column stands in for "the plant" so the feedback loop can be studied.
- **Fast plant feedback.** Leach batch results come back after one hour. Real turnaround is usually longer. (Lab assays of the rock already take a realistic 36 hours.)
- **Perfect positioning by default.** In the main results every robot knows exactly which 0.5 m cell it's in. Optional modes take that away: robots drift, and a Kalman filter corrects them from beacons, lidar or both (simplified: no dust, known heading). Over 20 mines, robots fusing lidar and beacons recovered about 2% less oxide than robots with exact positions; with beacons alone the loss was 12–34% ([results](docs/scale_sheet.md#step-11-no-gps-no-network-what-each-one-costs)).
- **The map still has a home by default.** The realistic model fuses the map at the portal and relays it over the beacons. An optional mode removes it: each robot knows only what it saw or was told by a robot it met. That cost nothing measurable over 20 mines, though a few things, such as the tunnel layout, are still shared.
- **A 2D slice.** One horizontal level, one robot per tunnel cell, span limits instead of rock mechanics, and no ventilation or water.
- **Some mines are fragile, and part of the reason is a known bug.** In step 9, three runs out of 360 froze for good, none of them on the default fleet. In the one traced tick by tick, two tethered diggers met head-on in a one-lane drift, and the squeeze-past rule never fired because both kept re-choosing their route. The haulers queued behind them for the rest of the run. The other two show the same signature. Results are reported over 20 mines, with paired statistics and the worst case, never a single run, and the fix is next on the roadmap.
- **No stopping rule.** The swarm keeps exploring after the vein is mined out. On the GIF's mine, oxide stops rising around day 5, but the swarm digs barren drifts for the rest of the fortnight, so 73% of all the rock it breaks is waste. A real mine would stop when more exploration no longer pays. The full two-week run shows it:

  ![The same mine over two weeks: output flattens by day 5 while the swarm keeps digging](media/realistic_14d/swarm.gif)

  *The same mine over the full two weeks (frame every 2 hours). Its KPI chart: [media/realistic_14d/kpis.png](media/realistic_14d/kpis.png).*

## Roadmap

- [x] Python 2D twin: GP mapping, ant-rule swarm, beacons, plant feedback, KPIs, what-if, ablation
- [x] Playable game demo (pygame prototype): live fleet controls, scoreboard, challenge mode
- [x] **Realism pass** (9 steps): robot scale, rock strength, tethered vs. battery power, drift-and-fill with span limits, realistic sensing and lab assays, radio along the tunnels, the map at the portal, fleet sizing on 20 mines, honest geology and exploration, then a re-baseline on the honest world
- [x] **Godot 4 3D replay**: the run carved in 3D, with map layers, a chase camera, cosmetic physics and sound ([godot/README.md](godot/README.md))
- [x] No GPS: a Kalman filter fusing drifting wheels, beacon ranging and lidar ([20-mine comparison](docs/scale_sheet.md#step-11-no-gps-no-network-what-each-one-costs))
- [x] Swarm-only comms: no central map, robots merge what they know when they meet (no measurable loss over 20 mines; pheromones still don't pay)
- [ ] Fragile mines: fix the head-on deadlock between tethered diggers, and judge the fix on the worst case
- [ ] A stopping rule: when is a slice "done"? Frame it like the newsvendor problem, with the cost of stopping too early (ore left in the ground) against the cost of mining too long (waste broken, robot-days), and run the trade-off as scenarios
- [ ] Playable demo on the realistic model
- [ ] Economic objective (price oxide, acid and energy), so the feedback loop is judged on margin
- [x] Bayesian optimisation vs. classic DOE on leach conditions (pH, temperature, time): on three smooth factors, a well-planned DOE wins ([how_it_works](docs/how_it_works.md#bayesian-optimisation-vs-a-designed-experiment-on-the-leach-plant))
- [ ] Bioreactor version of the plant, with slower kinetics and longer feedback delays
- [ ] Genetic algorithm to evolve the swarm's settings ("directed evolution in silico")
- [ ] Unreal Engine photoreal version

More ideas are in [docs/ideas_backlog.md](docs/ideas_backlog.md).

---

*Built for fun by [Matt Janas](https://www.linkedin.com/in/mattjanas), a chemical engineer and Michigan Ross MBA candidate who optimized the natural gas–fired drying operation at a Wyoming bentonite mine.*

**More projects:** [github.com/MattillaTheHun](https://github.com/MattillaTheHun), including [f1-lattice-twin](https://github.com/MattillaTheHun/f1-lattice-twin), which finds the optimal F1 pit window from real race data.
