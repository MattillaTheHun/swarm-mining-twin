# How it works: plain-English explainers

Each section answers "what is it, why is it here, and what would I say at a whiteboard?" All numbers in the simulation are **illustrative**: they were chosen to make the dynamics visible, not fitted to a real mine.

---

## 1. The niche: why a swarm, why rare earths, why narrow veins

- **Why rare earths matter.** Rare-earth elements (REEs) go into NdFeB permanent magnets, which sit inside EV motors, wind turbines, drones and missiles. The *heavy* REEs (dysprosium, terbium) keep those magnets working when they get hot. China dominates REE mining and especially separation and magnet-making, so domestic supply has become a national-security issue. About 90% of separation and metal-making happens in China, according to a 2022 US Commerce Department report cited by [C&EN](https://doi.org/10.47287/cen.511094.newsarticle). So mining alone doesn't fix the supply chain: a small mine also needs a plant that will take its ore or concentrate. In June 2026 the Pentagon offered conditional loans to two US processing projects, and both plan to use mined material.
- **Why narrow veins are left unmined.** Many REE deposits are narrow veins, often under a metre wide. Crewed underground mines have a minimum mining width because the tunnel must fit people and machines. On a 0.5 m vein, a 3 m tunnel means hauling roughly 5 t of waste rock for every 1 t of ore. That waste (**dilution**) kills the economics, so these veins stay in the ground.
- **Why small robots might fit.** Small robots can cut a tunnel barely wider than the vein. That alone isn't enough: in our tests the swarm still breaks more waste than a crewed mine, even on thin veins, mostly because it searches by tunnelling ([scale sheet, step 10](scale_sheet.md#thinner-veins-tested)). Other reasons they fit:
  - REE minerals such as monazite often carry thorium or uranium, so robots reduce worker radiation exposure.
  - Remote sites have high labour costs.
  - A small deposit can't carry the fixed cost of a full crewed mine.
- **Real examples:**
  - Lemhi Pass (Idaho/Montana): more than 200 thorium–rare earth veins (USGS Bulletin 1351).
  - The Dotson zone at Bokan Mountain (Alaska): a swarm of parallel veins, usually under 1 m wide. The company's [April 2026 estimate](https://investornews.com/member_news/ucore-updates-mineral-resource-estimate-and-technical-report-for-bokan-dotson-ridge-rare-earth-property/?print=pdf) puts it at about 0.6% total rare-earth oxide (TREO).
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
- **Kalman filter (one number that changes over time).** The same fusion, repeated. First *predict* where the thing is now (your uncertainty grows), then *correct* with a new measurement (it shrinks). It's used for tracking: an aircraft, a drone, or a robot's own position without GPS. Here it keeps each robot's position honest underground (`sim/localization.py`, optional; worked by hand in section 9).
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
- **Pheromone pull:** a bonus near strong trails. In the realistic model, smell can only *rank* faces the map already rates worth digging; it can't open one on its own (section 8 explains why).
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

**Is the map really shared instantly?** In the classic model, yes: every reading goes straight into one shared GP map, refit every 10 minutes, and every robot sees it. Positions and the faces robots are heading for are shared the same way. Physically, that only works if the data travels over the beacons:
- **The realistic architecture.** Readings hop over the beacon mesh to a computer at the portal, which fuses the map and sends it back down the mesh. That's how DARPA SubT teams and real mine fleet systems work: a base station merges the maps, and robots keep working on their own when they drop out of contact.
- **Speed isn't the problem.** A reading is a few bytes, and the whole 60 × 40 map is under about 10 kB, a fraction of a second over BLE even across many hops. The 10-minute map refit is slower than the radio.
- **Connection is the problem.** With realistic radio, robots can reach the portal 99.7% of the time.
- **What the realistic model does (step 7).** The map lives at the portal. A robot out of radio contact holds its readings until it reconnects and keeps deciding from the last copy of the map it received. Sensor noise is drawn when the reading is taken, so only the delivery time changes.
- **What that cost.** Nothing measurable: on 16 of 20 mines the result was identical to instant sharing, because blackouts are rare and short: a median of 11 a week across the fleet, the longest typically an hour (2.5 hours at worst), and a robot decided from an old map only once or twice a week.
- **How swarm-like is that?** It's central knowledge with decentralised decisions: each robot still chooses for itself, but from a shared map. Real ants have no shared map at all. Step 11 builds the other end of the ladder, below.

**No network at all (`comms="swarm"`, optional, step 11).** Take the shared map away, and a robot knows only two things: what it saw itself, and what another robot told it while the two could hear each other directly.
- **Beacons** carry only a scent strength and a position. They pass no messages.
- **Meeting is how news travels.** Two robots within direct radio reach swap everything: readings, plans, where broken rock is waiting. News moves as fast as the robots carrying it. Engineers call that store-and-forward, or "data mules".
- **Each scout and digger builds its own map** from the readings it has heard about, so two robots can disagree.
- **The nest is a notice board.** Lab and plant results are posted there, and robots pick them up when they're in reach. It gives no orders.
- **Haulers have to find work.** One that knows of no broken rock first checks where it last heard a digger was. Then it goes beacon to beacon toward the strongest scent, and goes home if the trail runs out.
- **Still shared, to keep the code readable:** the layout used for route finding, the lab calibration of the analysers, marks on rock too strong to cut, which rock already has a probe hole, and the list of voids waiting for backfill. So this is much closer to a real swarm, but not a perfect one.
- **What it cost:** nothing measurable over 20 mines. The pheromone trails didn't pay here either, which we had expected them to ([results](scale_sheet.md#step-11-no-gps-no-network-what-each-one-costs)).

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

### Bayesian optimisation vs. a designed experiment, on the leach plant

`scripts/bo_leach.py` asks a question any process engineer has faced: you can afford 15 to 30 batches, each result is noisy, and you want the temperature, pH and leach time that earn the most per tonne. How do you spend them?
- **Designed experiment (DOE).** Decide all 15 runs up front (a Box-Behnken design), fit a curved surface, go to its peak, then repeat with a smaller design around it.
- **Bayesian optimisation (BO).** Run 6 spread-out batches, fit a Gaussian process, and let it pick each next batch where the expected improvement is largest. It's the same explore-or-exploit trade as the scouts and foragers, over plant settings instead of rock.

![BO against DOE on 120 made-up plants](../media/bo_vs_doe.png)

| Median score (100 = best possible) | 15 batches | 30 batches |
|---|---|---|
| DOE, first design centred sensibly | **95** | **96** |
| DOE, first design in the wrong corner | 89 | 96 |
| Bayesian optimisation | 91 | 94 |
| One factor at a time | 89 | 90 |
| Random settings | 88 | 90 |

**The DOE wins here,** and that's worth saying plainly. Three smooth factors and a sensible starting range are exactly what it was built for. A DOE's 15 batches can also run side by side, while basic BO waits for each result. BO tied it only when the DOE's first guess was poor, and the DOE caught up on the second round. BO's usual selling points (many factors, odd-shaped surfaces, no idea where to start) were not tested here. A pilot-plant study of wood pulping, also with three factors, found much the same: the two reached a similar optimum, and BO did not need fewer runs ([Rummukainen et al. 2024](https://doi.org/10.1016/j.heliyon.2024.e24484)).

**The lesson behind the lesson.** The first version of this script had BO winning on 104 of 120 plants. The DOE was badly set up: it stretched one curved surface across the whole range. Tuning both methods fairly on separate practice plants reversed the result. If a new method crushes the old one, check how the old one was run.

*Illustrative:* the plants, prices and costs are made up, and the kinetics are the simulation's, not a real ore's.

## 7. Genetic algorithm = directed evolution in silico (stretch)

Frances Arnold's directed evolution works like this: mutate an enzyme, screen the variants, keep the best, repeat. A genetic algorithm does the same to the swarm's settings:
- **The genome:** κ, scout fraction, pheromone strength and evaporation, battery threshold, bucket size, fleet size, charging bays.
- **The screening assay:** the simulation.

Each 48-hour run takes about 15 s, and they run in parallel, so a few hundred variants is a coffee break. This isn't built yet; it's planned after the comms experiment.

## 8. What the experiments found (so far)

See the README for the charts. The honest headline, first for the classic model:
- **Pheromone recruitment helps.** Same mines, same fleet, trails switched off: about 5–10% less oxide recovered and more dilution.
- **The leach feedback loop is a *quality* lever, not a throughput lever.**
  - It raises plant recovery (about +1 point in the default mine, about +4 points in a mine with stronger carbonate zones).
  - The swarm then leaves some rich but poorly leaching rock in the ground, so total oxide is flat to slightly down.
  - Whether that's worth it depends on acid cost, which isn't priced yet. The next modelling step is an economic objective (margin, not kilograms).
- **The charger is a bottleneck only past a certain fleet size.** See the what-if chart.

And on the realistic model (step 7, 20 mines × 7 days, each mine compared with itself):
- **Pheromones stopped paying, and at first they hurt.** A trail's smell reaches every face along the haul drift, waste faces included. Under the classic rule, smell alone could lift a waste face over the forager's bar. In the classic model that cost a minute; in hard rock it costs hours. On the worst mine the diggers averaged 45 minutes per cell instead of 27 and mined a quarter of the ore.
  - **The fix comes from the ants.** Ants follow a trail *to* the food; they don't harvest the trail's edges. So smell may now rank faces the map already rates worth digging, but can't open one on its own. That recovered most of the loss (about +8% oxide in total over 20 mines).
  - **With a good shared map, trails add little.** Pheromones off and the new rule are statistically level. Probe holes, lab assays and the map at the portal already tell the swarm where the ore is. Pheromones should earn their keep when the map *can't* be shared: the swarm-only comms experiment is the real test.
- **The plant feedback loop stopped mattering.** A fleet that mines the whole slice in a week has nothing to choose between, so a leachability map changes nothing. Geometallurgy pays when there's more ore than capacity and the mine has to choose what to dig first.
- **A few mines are fragile.** On about 1 mine in 7 the swarm stalls for days. Which mines stall shifts with small rule changes. Self-organising systems are like that: judge rules on many mines and on the worst cases, not one showcase run. Step 9 traced one cause to a bug: two tethered diggers meeting head-on in a one-lane drift each kept re-choosing their route, so the squeeze-past rule never fired and the whole fleet froze behind them.

And on honest geology (steps 8 and 9, 20 mines × 14 days): veins with barren stretches and faults, probe chips read by a noisy field analyser, and since step 9 that's the default world.
- **Finding the vein becomes the bottleneck.** 80% of a slice's ore metal reaches the plant after 6.4 days instead of 4.9, and each tonne of ore costs 3.9 t of waste instead of 2.4.
- **Exploration is where the time goes, so exploration choices matter most.** Probe holes save almost 3 days per slice. Fast, noisy field readings beat 36-hour lab results by a day, because the swarm steers on whatever it knows *now*. This is the explore/exploit trade from §4 with a real price on information that arrives late.
- **Extra hands mostly wait.** Beyond 4 haulers, a third digger or scout, or a second charger: no clear gain. Removing a hauler still costs 0.6 days.

## 9. How a robot knows where it is, and where to go

**What the simulation assumes by default.** Every robot knows exactly which 0.5 m cell it's in. That is an assumption, not something the model earns (step 11, below, takes it away). The rest follows from it:
- **The tunnel map is known by construction.** The swarm dug every tunnel itself, so each dug cell goes into a shared map of the mine.
- **Route finding** is a shortest-path search (breadth-first) over that tunnel map.
- **Where the ore is** comes from the shared GP grade map, built from the sensors (section 3).
- **Where the others are:** robots share their positions and the faces they're heading for, so no two robots go for the same face or step into the same cell. Head-on meetings squeeze past slowly; rings of waiting robots rotate together.
- **Beacons are not used for positioning** by default. They carry pheromones and relay radio (section 5).

**What a real micro-miner would use.** No single sensor does it. Real systems fuse several, the same way the GP fuses grade readings:
1. **Dead reckoning.** Wheel odometry plus a gyroscope give a running estimate of position that slowly drifts. Desert ants do exactly this, which biologists call *path integration*: they count strides and keep a compass heading, so they always know the way home.
2. **Lidar matched against the map.** A laser scanner sees the tunnel walls in the dark, and matching each scan to the known tunnel shape pins the position down (SLAM: simultaneous localisation and mapping). A 265 g, 6.5 W unit is small enough for a 0.5 m robot. Commercial autonomous loaders (Sandvik AutoMine) navigate underground without GPS using lasers, sensors and gyroscopes. The best underground lidar systems drift about 0.1–0.5% of the distance travelled. A haul trip here is under 100 m underground, so that's under about 0.5 m of drift before any correction.
3. **Landmarks.** Each beacon's position is recorded when it's dropped. UWB radio ranging to a beacon in line of sight is accurate to roughly a decimetre, so beacons can double as landmarks, like the landmarks ants learn along a familiar route.
4. **Re-zeroing at the portal.** Every trip ends at a surveyed point (the charger or the dump), which resets the drift.

To know which cell it's in, a robot needs about ±0.25 m. Lidar matching plus beacon landmarks should get there; dead reckoning alone would not, beyond a few tens of metres.

**Cameras?** They play a supporting role. Mines are dark and dusty, so cameras need their own lights and struggle in dust. Lidar is the workhorse for navigation; cameras help with inspecting the face, and radar can see through heavy dust.

**Knowing where the others are:** robots broadcast position and intent over the beacon mesh, which reaches the portal over 99% of the time in the realistic preset. Short-range lidar or UWB ranging handles near-misses. Real mines manage traffic of autonomous machines in zones, much like railway block signalling.

**Step 11: robots that have to work it out** (`localization="dead_reckoning"` or `"beacons"`, both optional). Each robot now carries a position error that grows with every metre it drives, and a running estimate of how wrong it might be. With `"beacons"`, a Kalman filter corrects it from distances to beacons in clear line of sight.

*The filter by hand, in one dimension.* A robot believes it is 12.0 m from a beacon, give or take 0.5 m. It pings the beacon and measures 11.4 m, give or take 0.2 m. Where is it?
1. Square the doubts: P = 0.5² = 0.25 (mine), R = 0.2² = 0.04 (the measurement's).
2. How far to trust the measurement: K = P / (P + R) = 0.25 / 0.29 = **0.86**.
3. Move that share of the way: 12.0 + 0.86 × (11.4 − 12.0) = **11.5 m**.
4. Shrink the doubt: (1 − 0.86) × 0.25 = 0.034, and its square root is **0.19 m**.

The new doubt (0.19 m) is smaller than either one we started with. Then the robot drives on, P grows again, and the next beacon pulls it back: a saw-tooth. A lost robot (big P) gets K near 1 and trusts the beacon; a confident one gets K near 0 and mostly ignores it. The code does the same with a 2 × 2 table, because a distance only corrects the error *along* the line to the beacon, not across it.

*The beacons are the map.* A robot drops a beacon where it *thinks* it is, so the beacon inherits its error. The swarm's map can end up slightly bent compared with the real mine while the robots still agree with each other, and agreeing is what they need. Survey pegs in old mines work the same way: each is measured from the last. The model reports both numbers, the error against the real mine and the error against the swarm's own map.

*What an error costs.* Robots don't get lost here, because they follow the tunnels. They mislabel rock: a reading taken in one cell is filed under its neighbour, and the map smears. Each robot owns up to this by adding its position doubt to every reading.

*Simplifications.*
- The error grows like a random walk, sized to miss by 3% of the distance over 50 m. Published figures run from 0.6–2.3% for wheels plus an inertial sensor on a ground vehicle to 10% or worse for wheels alone on rough ground, so the experiment also runs 10%.
- The filter is a little overconfident: the truth falls inside its own 95% ellipse about 88% of the time. It reuses the same beacons and treats their errors as fresh each time, a known weakness of simple filters.

**Adding lidar** (`localization="lidar"`, or `"fusion"` for lidar and beacons together, both optional). A laser scanner measures the distance to the walls all round, and the robot slides its map until the walls line up. In the code, 72 beams are cast through the real tunnels from where the robot really is; every patch of wall it recognises gives the same Kalman step as a beacon.

*Lidar has a blind spot, and beacons cover it.* In a long straight drift the side walls say exactly how far away they are, but the drift looks the same one metre further on. So lidar knows where you are *across* the tunnel and not *along* it, unless it can see a corner, a side opening or a dead end. Researchers call this degeneracy. A beacon straight ahead is the opposite: sharp along the tunnel, vague across it. The filter mixes the two without being told, because each sensor only shrinks the doubt it can see. Field teams pair lidar with UWB radio in mine tunnels for this reason ([sources](sources.md#localisation-and-navigation-explainer-how_it_works-9)).

*What the first check showed.* Three mines, 15 hours each, rough ground (10% drift): the error against the swarm's own map was about 0.10 m with lidar, and about 1 m with beacons alone (two of those mines). Adding beacons to lidar made no clear difference here, because these drifts are short and twisty, so there is nearly always a corner in view. Long straight haulage drifts would be another story.

*What 20 mines showed.* Over 14 days, robots with no GPS and rough-ground drift recovered 2% less oxide than robots with exact positions when they fused lidar and beacons, and 34% less with beacons alone. Beacons cut the error to about 1.2 m, but a cell is 0.5 m, so readings still land in the wrong place. With no network either (at 3% drift), the lidar-and-beacon swarm also lost about 2% ([full table](scale_sheet.md#step-11-no-gps-no-network-what-each-one-costs)).

*Two bugs worth telling.* The first version was too sure of itself: only 75% of true positions fell inside its 95% ellipse. A test caught it. One cause was in the filter's logic: scanning the same wall twice is not new evidence, so a robot is now never allowed to be surer than its map is accurate. The other was in the yardstick: a robot matches all the walls around it, but was being compared with a single wall cell. Now it is about 92%.

*Simplifications.* The walls are flat faces on a 0.5 m grid, dust never blocks the laser, other robots don't get in the way, and heading is assumed known. The 10 m reach and 10 cm wall match are estimates.

**Is it still an ant swarm?** Partly, and honestly a hybrid:
- **Ant-like:**
  - Pheromone recruitment.
  - Decisions made by each robot from local rules.
  - Beacons dropped along the trail.
  - With realistic radio, pheromones are *more* ant-like than before: like a real trail, they can only be sensed close by, and only along the tunnels, never through rock.
  - A trail recruits robots *to* proven ore; it doesn't make the rock beside it look like ore (step 7).
- **Not ant-like:** ants have no shared map. Our swarm shares a GP grade map and a tunnel map, which is closer to a colony with a perfect memory than to real ants. That's also why pheromones add little in the realistic model: the shared map already does their job. The swarm-only comms experiment (backlog) tests how much survives on local information alone, and whether the trails then matter.

## 10. The 3D replay: how the Godot view stays honest

**What it is.** A 3D replay of one Python run, built in Godot 4 (a free, lightweight game engine). It turns the week underground into something you can fly around, follow a robot through, and peel apart layer by layer.

**Why a replay and not a second simulation.** There's one source of truth. `scripts/export_replay.py` runs the simulation and writes what happened as a compact file. The file holds:
- each robot's cell and activity every minute;
- the moment every cell was dug or backfilled;
- every change to a muck pile, and every beacon dropped or buried;
- pheromone strengths and radio links;
- the swarm's belief map every hour;
- the KPIs.

- the sum behind every choice of rock, and in the no-GPS runs each robot's position estimate, who it could hear, and its own map.

**Click a robot** and the view shows why it chose its rock: what its map promises, plus the scent trail, minus the distance, minus slow hard rock, minus crowding. The number is the one the simulation used, and the next-best faces are marked with theirs. In the no-GPS runs it also draws where the robot *thinks* it is, with an ellipse for its doubt (it should contain the robot about 95% of the time), its laser scan and its radio links. Three runs of the same mine can be compared: exact positions, beacons only, and lidar with beacons.

The 3D view only answers "what was true at minute *t*?" That means the numbers on screen are exactly the Python numbers, the same seed gives the same replay, and the 3D work can never quietly change a result.

**What's real and what's decoration.**
- **From the log:**
  - where the tunnels are;
  - where each robot is and what it's doing (the status lamp colours match the 2D GIF);
  - how much broken rock sits in each muck pile and how full each bucket is;
  - which beacons exist and how strong their trails are;
  - the radio mesh, the probe holes;
  - the belief and uncertainty maps, and every KPI;
  - the robot inspector. The laser scan is redrawn from the log's tunnels. The bright ring of dots is the simulation's: 72 beams in one flat plane. The dimmer rings above and below show what a real multi-ring scanner would also see, and the simulation doesn't use them;
  - the wheel ruts, which deepen with every recorded crossing.
- **Decoration:**
  - the rock chunks that tumble off the face;
  - the sparks and dust;
  - chunks flying into a hauler's bucket;
  - the bucket tipping at the portal, and the leach plant's tanks, pipes and pump;
  - the studio lighting. The robots need no tunnel lights: press **O** to see the mine as it would be.

  They're triggered by events in the log (a cell dug, a muck pile shrinking, a bucket emptied), so they happen at the right place and time, but they're physics-engine eye candy, not part of the model.
- **Interpolated:** robot motion between logged minutes. A robot follows the shortest open route between its two logged cells. That's a fair guess, because it's how the simulation routes robots too.

**What the look encodes.** The visuals carry data where they can, not just decoration:
- **Rock strength** (the simulation's hidden strength field) sets the rock's colour, how densely it is fractured, how it breaks (many small pieces and a spill of gravel in crumbly rock, a few blocks and more sparks in hard rock) and how much loose gravel lines the drift.
- **Ore stays hidden,** except as glints of ore mineral on walls the swarm has already exposed. That is what the robots' face XRF reads, so the view never shows the swarm something it couldn't know.
- **Backfill is what the simulation filled, and what with:** loose waste rock in most drifts, cemented paste in a few, as the log records. Fill sits lower than the rock so a filled drift is easy to tell from rock and from open drift.
- **Sizes match the simulation.** Drifts are 0.5 m wide and 0.7 m tall; the robots are 0.31–0.37 m wide and about 0.4 m tall. The hauler's ore hold holds about 0.085 t heaped, close to the simulation's 0.1 t per haul. The first models had a bucket a sixth that size, which is the kind of mismatch a 3D model makes obvious.

**What each layer means.**
- **True veins** is the hidden answer key: the robots never see it.
- **Swarm belief** is the Gaussian-process map from section 3: what the swarm *thinks* is there, from noisy readings.
- **Uncertainty fog** is that map's standard deviation, the part the swarm knows it doesn't know.

Toggling between belief and truth is the quickest way to see sensor fusion working: the amber the swarm believes in should sit on top of the amber that's really there, and the fog should lift first where the robots have been.

**Why Godot, and what about Unreal?** Godot scenes and scripts are plain text, it runs well on a laptop, and it was the fastest way to a working 3D proof of concept. Unreal Engine is the planned next step for a photoreal, "digital factory" version. It hasn't been built yet.

## 11. Is it worth digging any further?

**The question.** A digger has no ore in reach. Should it drive a tunnel to look for more, and when should it give up? The swarm used to search for ever, and that is where most of its waste came from.

**The bet** (`weigh_the_bet`, optional, off by default). For every spot it could drive to, the digger works out:

> worth = 6 × (ore the map shows there + ore the unexplored rock there probably holds) − waste to break on the way

It drives toward the spot worth most. If nothing is worth more than zero, it stops. This is a net-present-value test with rock in place of dollars: the 6 says one tonne of ore pays for breaking six tonnes of waste. The time value of money is left out, because a slice lasts days.

**What does unexplored rock "probably hold"?** The digger starts with a geologist's guess (5% of it is ore) and corrects it with what the swarm finds. Barren ground makes it gloomier, and a strike makes it hopeful.

*An example.* Unexplored ground with 100 cells of rock in reach should hold about 5 cells of ore, worth 30 cells of waste. A 12-cell drive to get there is a good bet: +18. After much barren ground the guess falls to 1%, the same spot is worth 6, and the digger stays put.

**Nobody decides for the swarm.** Each digger does this sum from the map it has. Without a network, two diggers can disagree.

**Ant or honeybee?** Drilling first and mining second is close to what [Tan, Melkoumian & Harvey](https://doi.org/10.1002/ntls.70049) call a honeybee strategy: survey the whole area, remember where the ore is, then collect it. Ours is a hybrid: scouts survey, trails recruit, and the bet decides whether to go.

**What it's missing.** The 6, the 5% and the 4 m of reach are guesses. In a mine with no ore, the bet halves the digging but doesn't end it, because untouched ground keeps some promise. The sum ignores the price of energy and robot time, and it treats all ore as equal whatever its grade. Over 20 mines the bet cut waste by about a quarter for the same metal, but the swarm still digs on to the last day ([results](scale_sheet.md#step-12-is-it-worth-digging-any-further)).

**Lean digging** (`lookahead_discount=0` and `aim_at_ore`, step 13, optional). The older look-ahead rule scores a face by the best rock behind it, which helped robots start toward a vein. Once the bet does that job, look-ahead only makes diggers shave the barren rock beside the vein. Switching it off cut waste by about a quarter with the swarm's own map, and by about three-quarters with the true map ([results](scale_sheet.md#step-13-a-crewed-mine-on-the-same-rock)).

*A lesson in finding causes.* Two sensible guesses came first: rock just under the cut-off grade, and drives aimed near ore instead of at it. The grades ruled out the first, and a trial ruled out the second. What settled it was writing down who cut each wasted cell and why.

## 12. When robots break down

**Set it and forget it** only means something if the swarm copes when things go wrong. In step 15 some robots die on day 3, with the mine in full swing (`robot_losses`), and nobody repairs, replaces or re-plans anything.

- **The wreck stays where it died and blocks its drift.** Others drive round it if there's another way. In a one-lane drift, a robot shoves it one cell back, which takes 5 minutes (our estimate; we have no source for it).
- **What only it knew is lost.** With no network, readings it hadn't passed on die with it, and the others keep avoiding its last target until that news is 4 hours old.
- **Nobody tells the others.** They carry on with the same rules. If the swarm adapts, that comes from the rules and not from a plan.

**What we expected before running it.** Losing half the robots should cost less than half the oxide over the fortnight, because the full fleet has slack near the end, but the job should take clearly longer. The weak point should be the diggers: there are only two, and no other robot can do their job. Ant colonies cope better because workers switch jobs. Ours can't, so losing both diggers would simply stop the mine.

**What the first batch showed about our own rules.** Most mines barely noticed the loss, but a few stalled for days. We traced those run by run and found two causes, and neither was the missing robots themselves:

- **The same wreck was shoved back and forth.** "One cell back" leaves it in the road, so the next robot meets it again. In one mine a single wreck was shoved 1,068 times in 5 days, and the haulers in the stalled mines spent a third to 60% of their time shoving.
- **A dead digger's cable kept the living one away.** Working diggers stay 3 m apart so their cables don't tangle. With a network, that zone stayed closed around the wreck for the rest of the run, sometimes over most of the ore faces in reach. This one was a mistake in the test, and it's fixed: a dead cable doesn't move, so it closes nothing off.

**So the swarm now carries off its dead, as ants do** (`clear_wrecks`). Removing dead nestmates from the nest is one of the most conspicuous things ants do, often within an hour of death ([Choe, Millar & Rust 2009](https://doi.org/10.1073/pnas.0901270106)). In an experiment where ants couldn't take them all outside, they moved the rest away from the brood, typically to the nest corners ([Diez, Lejeune & Detrain 2014](https://doi.org/10.1098/rsbl.2014.0306)). (Both read as abstracts, via PubMed.) Here, the first robot to meet a wreck in a one-lane drift tows it once to the nearest spot where it cuts nothing off: a cut-out, a dead end or the yard. That takes the same 5 minutes to hook up, plus the drive there and back at about a fifth of normal speed (both our estimates). It needs no network and no plan, just one more rule for whoever gets there first.

The test: the same 20 mines for 14 days, each compared with the same swarm on the same mine with nobody lost, with both ways of handling wrecks (`scripts/step15.py`).

**What happened** ([numbers](scale_sheet.md#step-15-half-the-robots-die-and-nobody-comes)):

- **The first prediction held, for the typical mine.** Losing half the robots cost about 1% of the oxide by day 14, with or without GPS and a network. The swarm fell behind for a few days and then caught up.
- **Diggers weren't the weak point.** With one digger left, the typical mine still kept 99%. In the bad runs we traced after that, the trouble was finding ore: with nobody scouting, a digger just cuts barren rock.
- **Carrying off the dead made no measurable difference** over 20 mines, although it had looked promising on a few. Ants do it for their health, not for traffic: in the 2014 experiment above, workers survived better in colonies that could remove their dead normally. Robots don't catch anything, so the borrowed rule lost its reason.
- **About 1 half-fleet run in 15 still lost over a quarter,** and most of those were on the same two mines out of 20.
- **Our first explanation was wrong.** In the worst runs the last scout sat at the base with a half-empty battery, so we made waiting scouts keep it full. That brought back three bad runs. On all 20 mines it made no measurable difference, and the fully charged scouts still stayed home.
- **Scouts stayed home because of an old price.** A scout weighs what a hole would teach against the walk, and each cell of walking costs a fixed amount. We set that amount when robots covered 1 cell a minute, and never changed it when they sped up to 90. So a one-minute walk looked like an hour and a half, and far holes never seemed worth it. The fix charges by the minute (`toll_by_time`, an option for now). With it, the last scout's idle time fell from 60% to about a third on the median mine, and it drilled twice as many holes. Ants point the same way, with caveats: harvester ants offered three sizes of seed took the ones that paid most energy per unit of *time*, although distance didn't change their choice as the theory predicts ([Holder & Polis 1987](https://doi.org/10.1007/BF00377577)). Leafcutters clear trails that make the trip to a known good tree 4 to 10 times quicker, which helps explain why they walk past nearer ones ([Rockwood & Hubbell 1987](https://doi.org/10.1007/BF00377345)). (Both read as abstracts, via PubMed.)
- **What the new price bought is time, not metal.** When every robot pays by the minute, an intact swarm reaches 80% of the metal sooner on 15 of 20 mines, typically by about 10 hours. By day 14 the output is the same. Bad runs were rarer (1 in 60, against 2 in 60 with the old price and the same rules), but that's too few to say the fix prevents them.

## 13. One controller, or nobody in charge?

Most robot fleets have a controller: one computer that sees everything and hands out jobs. That's a good design as long as everyone can hear it. Step 17 asks how good the radio has to be before nobody in charge is the better design.

The same 32 robots work the same mines three ways (`scripts/step17.py`). Their sensors, batteries and rules for scoring a rock face are identical. Only who decides, and from which map, is different:

- **One controller** (`comms="boss"`). Every reading goes to one map at the portal, over the beacons. The controller gives each robot its next job. A robot that can't hear it finishes the job it has, then drives back to the entrance for orders.
- **The same controller, with a job list** (`boss_jobs_ahead=4`). Every robot also carries its next four jobs, chosen from the last map it was sent. This is the fairer opponent: a sensible engineer would expect the radio to fail sometimes.
- **The swarm** (`comms="swarm"`). Nobody is in charge. Each robot decides from its own map and swaps news with whoever it can hear directly.

**Jamming** (`jam_share`). The radio is switched off for everyone at once, in two-hour spells picked at random, for 0, 25, 50, 75 or 100% of the time. While it's off, two robots can only talk within a metre of each other, and only a robot at the entrance can hear the controller. All three setups get the same spells on the same mine.

**What's simplified, for all three:**
- Every robot knows exactly where it is, so this tests who decides and not navigation.
- Robots can still see and read a beacon down a clear tunnel while the radio is jammed, and they share the tunnel layout for route finding.
- The controller scores jobs the way a robot would. It doesn't work out the best plan for the whole fleet, and a cleverer one could do better than ours.

The results are in the [scale sheet](scale_sheet.md#step-17-one-controller-or-nobody-in-charge).

## 14. Ants in a narrow tunnel: when to turn back

A robot-wide tunnel can hold a crowd, but it can't use one. With 32 robots, up to ten haulers set off for the same small pile of broken rock, and most of them only got in the way.

Fire ants have the same problem when they dig a nest. Researchers watched them in narrow tunnels and then copied them with digging robots: work went best when the load was shared unequally, so some stayed idle, and when individuals turned back from a crowd ([Aguilar et al. 2018, *Science*](https://doi.org/10.1126/science.aan3891); read as an abstract, via PubMed). The abstract says this takes no sophisticated sensing, planning or global control.

Two rules come from that, both optional:

- **Leave it if someone's on it** (`max_at_pile=1`). A hauler skips a pile that, as far as it has heard, another hauler is already going to. An ant turns back when it runs into the crowd; our hauler turns back when it hears about one, so it needs news from the others. That turned out to matter: with no network, the rule stopped paying.
- **Lend a hand** (`scouts_haul`). A scout with no hole worth drilling carries rock instead of waiting. Ant workers can switch jobs; until now our robots couldn't.

A third change is a correction, not a rule (`keep_trying`): the simulator used to skip the rest of a minute when nobody could move for an instant ([step 16](scale_sheet.md#step-16-a-real-colony-8-to-32-robots-on-a-bigger-mine)).

The results are in the [scale sheet](scale_sheet.md#step-18-what-the-ants-crowd-rules-are-worth).
