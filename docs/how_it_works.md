# How it works: plain-English explainers

Each section answers "what is it, why is it here, and what would I say at a whiteboard?" All numbers in the simulation are **illustrative**: they were chosen to make the dynamics visible, not fitted to a real mine.

---

## 1. The niche: why a swarm, why rare earths, why narrow veins

- **Why rare earths matter.** Rare-earth elements (REEs) go into NdFeB permanent magnets, which sit inside EV motors, wind turbines, drones and missiles. The *heavy* REEs (dysprosium, terbium) keep those magnets working when they get hot. China dominates REE mining and especially separation and magnet-making, so domestic supply has become a national-security issue.
- **Why narrow veins are left unmined.** Many REE deposits are narrow veins, often under a metre wide. Crewed underground mines have a minimum mining width because the tunnel must fit people and machines. On a 0.5 m vein, a 3 m tunnel means hauling roughly 5 t of waste rock for every 1 t of ore. That waste (**dilution**) kills the economics, so these veins stay in the ground.
- **Why small robots fit.** Small robots can cut a tunnel barely wider than the vein. Other reasons they fit:
  - REE minerals such as monazite often carry thorium or uranium, so robots reduce worker radiation exposure.
  - Remote sites have high labour costs.
  - A small deposit can't carry the fixed cost of a full crewed mine.
- **Real examples:**
  - Lemhi Pass (Idaho/Montana): more than 200 thorium–rare earth veins (USGS Bulletin 1351).
  - The Dotson zone at Bokan Mountain (Alaska): a swarm of parallel veins, usually under 1 m wide. The company has reported an inferred resource of about 0.65% total rare-earth oxide (TREO).
  - The simulated mine is fictional, but its grades are the same order of magnitude.

## 2. The ant analogy: a leafcutter colony

| Leafcutter colony | Swarm mine (this repo) |
|---|---|
| Scouts wander; foragers wait in the nest until recruited | Scout robots explore unknown rock; forager robots wait at the portal until something is worth digging |
| Foragers lay pheromone trails to good leaves | Haulers carrying ore write "to_ore" pheromone onto beacons on their way home |
| Leaves go to a fungus garden that digests them (a living bioreactor) | Ore goes to a leach column that dissolves the rare earths |
| Colonies learn to stop cutting plants that harm the fungus, about 10 h after the damage, via cues from the garden (Herz, Hölldobler & Roces 2008, *Behavioral Ecology*) | Batches that leach poorly are reported back after a delay, and the swarm learns which rock to avoid |
| No ant has the whole map; the colony behaves intelligently anyway | No robot is in charge; every robot follows the same few local rules |

In mining language, the feedback row is **mine-to-mill** or **geometallurgy**: what the plant can recover steers what the mine digs.

**How the delayed feedback works in the sim:**
- **Tagging:** each bucket load is tagged with where it was dug.
- **Measuring and reporting:** the leach column measures what fraction dissolved (with assay noise) and reports it back `leach_delay_ticks` later, one hour by default. That stands in for a quick assay on a sample; a real plant could take a shift or more.
- **Learning:** results feed a second `GPBelief`, the same class as the grade map, which spreads each result to nearby rock.
- **Acting:** robots score faces by *grade × predicted recovery*, and haulers lay weaker trails for ore that leached poorly.
- **Accuracy:** in the seed-42 run, about 50 results give a learned map that correlates 0.89 with the hidden leachability where the map is confident (`media/feedback_loop.png`).

## 3. Gaussian fusion vs. Kalman filter vs. Gaussian process

All three use the same maths: Bayes' rule with bell curves. They differ in *what* they estimate.

- **Gaussian sensor fusion (one number).** Two thermometers read 20.0 °C (±0.5) and 21.0 °C (±1.0). Weight each by 1/variance, so the precise one counts 4×. The fused answer is 20.2 °C (±0.45), more certain than either reading alone. In this repo, every reading of the *same* rock cell is fused this way. That's step 1 in `sim/belief.py`.
- **Kalman filter (one number that changes over time).** The same fusion, repeated. First *predict* where the thing is now (your uncertainty grows), then *correct* with a new measurement (it shrinks). It's used for tracking: an aircraft, a drone, or a robot's own position without GPS. It isn't in this repo yet; it's on the backlog for GPS-denied localisation.
- **Gaussian process, GP (a whole map).** Fusion across *space*. The key assumption is that nearby rock has similar grade (the "kernel" and its length scale say how near counts as similar). So a reading informs its neighbours too, and you get a full map plus an uncertainty map. Far from any reading, the GP honestly says "I don't know" and falls back to the prior. That's step 2 in `sim/belief.py`.

One-liner: *fusion is for one value, Kalman is for one value over time, GP is for a whole field over space. A Kalman filter is essentially a GP over time.*

**Where "soft sensors" fit.** A soft sensor (or inferential sensor) is not another method. It's a *use* of these methods: estimate something slow or expensive to measure from cheap, fast signals, and keep the estimate honest with occasional lab results. Process plants do this all the time, for example inferring product moisture or purity online between lab samples, and correcting the model's offset each time a lab result comes back (a "bias update"). The realistic preset has three:
- **Rock strength from cutting time** (measurement-while-drilling). How long a cut or a probe hole takes is a reading of how hard the rock is, fused into its own GP map.
- **XRF calibrated by the lab.** Fast, rough XRF readings are corrected by slow, precise lab assays. Each lab result nudges that analyser's learned offset, by an amount set by how much evidence there is, and every past reading is then re-corrected. This is the bias update, done the Bayesian way.
- **Gamma as an REE proxy.** Thorium counts stand in for rare earths, but the ratio between them varies in patches. It is not calibrated yet; learning it from lab results is on the backlog.

In the GIF, the middle panel is the GP mean, faded by uncertainty ("fog"). The right panel is the GP uncertainty. Watching the fog lift is watching the GP learn.

## 4. Scouts and foragers = Bayesian optimisation's explore/exploit

Each robot scores rock with an **upper confidence bound (UCB)**:

    score = predicted grade + κ × uncertainty

- **Scouts** use a high κ (2.0). Uncertain rock looks exciting, so they explore.
- **Foragers** use a low κ (0.3). Only rock that is known to be good looks exciting, so they exploit.
- **Foragers stay home** unless a face clears a minimum score (cut-off grade). This is the "wait in the nest until recruited" rule. Without it, idle robots dig exploratory tunnels through waste everywhere.

Other terms in the score:
- **Look-ahead:** a face is worth the best rock just *behind* it.
- **Travel cost:** subtracted from the score.
- **Pheromone pull:** a bonus near strong trails.
- **Crowding:** a penalty for faces other robots are already heading to.
- **Widening:** a penalty for widening a tunnel through waste, which keeps exploration drifts narrow.

This is the same explore/exploit trade-off as Bayesian optimisation of an experiment. The difference: here the "experiment" is digging a cell, and the swarm runs many of them in parallel.

## 5. Digital pheromones on beacons: how coordination works without GPS or radio

Underground there's no GPS, and radio fades through rock and around corners. So the coordination state lives *in the tunnel*:
- **Dropping beacons:** as robots dig, they drop small BLE/UWB beacons (one if none is within 6 cells). DARPA's Subterranean Challenge teams dropped comms "breadcrumbs" the same way, and real mines already mount RFID tags in tunnels for vehicle tracking.
- **What a beacon stores:** one number, the "to_ore" strength, plus a timestamp.
- **How robots use them:** robots within a few cells read and write it.
- **Evaporation is just time decay at read time:** `strength × exp(−age/τ)`. The beacon doesn't compute anything.
- **Diffusion is gossip:** neighbouring beacons nudge toward each other's values.
- **Trail strength:** haulers carrying ore write a stronger mark closer to the face and for richer, better-leaching loads. That's how foragers get *recruited*.

Rejected alternatives:
- **Laser/optical links:** they need line of sight and fail in dust.
- **Long-range radio:** fades in rock.

**Radio follows the tunnels (realistic preset).** In robot-sized drifts, radio behaves like a leaky pipe: it carries about 17 m down a straight drift, dies at corners and barely crosses rock. The realistic preset judges every link with a decibel budget:
- start at 50 dB lost over the first metre;
- add 1.5 dB per further metre of tunnel;
- add 30 dB per metre of rock on the straight line;
- the link works if the total stays within 75 dB.

Corners need no special rule. The straight line between two radios around a bend cuts the rock at the inside corner, which is why measured corner losses behave like a cliff. Robots drop the next beacon while they can still hear the last one, the lesson SubT teams learned the hard way. Each beacon knows whether it has a route back to the portal, so when backfill cuts the chain, the next robot through repairs it.

In the current version every robot shares the GP map instantly (an "ideal comms" baseline). The realistic preset now measures how often each robot is really in radio contact with the portal. A degraded-comms mode, where maps only sync when robots meet or return to the portal and pheromones carry the coordination, is the first stretch item.

## 6. The leach column: kinetics and the mass and energy balance

- **Kinetics:** a well-mixed batch leach with first-order kinetics:
  - `fraction dissolved = 1 − exp(−k(T) · f(pH) · t)`
  - k(T) follows Arrhenius: hotter is faster.
  - f(pH) peaks at an optimum pH.
- **What caps recovery:** the rock's own **leachability** (its mineralogy). Carbonate-rich rock eats acid and leaches poorly. Recovery = leachability × kinetic fraction.
- **Sorting:** loads below the cut-off grade go to the waste pile. The rest goes to the column.
- **Mass balance:** tonnes dug = ore + waste + what's still in buckets (checked in the tests). Rare-earth oxide recovered ≤ oxide fed.
- **Energy balance:** robots draw battery energy for driving and digging. The column heats the slurry (ore + 2 t water per t) from 15 °C to 35 °C.
  - **Result:** heating is over 90% of the energy per kg of oxide.
  - **ChemE takeaway:** the lever is heat integration, or a lower-temperature (e.g. biological) leach, not more efficient robots.

## 7. Genetic algorithm = directed evolution in silico (stretch)

Frances Arnold's directed evolution works like this: mutate an enzyme, screen the variants, keep the best, repeat. A genetic algorithm does the same to the swarm's settings:
- **The genome:** κ, scout fraction, pheromone strength and evaporation, battery threshold, bucket size, fleet size, charging bays.
- **The screening assay:** the simulation.

Each 48-hour run takes about 15 s, and they run in parallel, so a few hundred variants is a coffee break. This isn't built yet; it's planned after the comms experiment.

## 8. What the experiments found (so far)

See the README for the charts. The honest headline:
- **Pheromone recruitment helps.** Same mines, same fleet, trails switched off: about 5–10% less oxide recovered and more dilution.
- **The leach feedback loop is a *quality* lever, not a throughput lever.**
  - It raises plant recovery (about +1 point in the default mine, about +4 points in a mine with stronger carbonate zones).
  - The swarm then leaves some rich but poorly leaching rock in the ground, so total oxide is flat to slightly down.
  - Whether that's worth it depends on acid cost, which isn't priced yet. The next modelling step is an economic objective (margin, not kilograms).
- **The charger is a bottleneck only past a certain fleet size.** See the what-if chart.
