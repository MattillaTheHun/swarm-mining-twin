# Ideas backlog (technical)

These ideas are parked for later and are not built. They're roughly ordered by how soon they'd add value.

## Next (stretch, before January)
1. **Comms realism: who knows what, and when.** Three levels to compare (how_it_works §5):
   - **Ideal:** the classic model; every reading reaches one shared map at once.
   - ~~**Via the portal**~~ (built in realism step 7, now the realistic default): readings travel over the beacon mesh to the portal, which fuses the map and sends it back. A robot in a blackout keeps its last copy and holds its readings until it reconnects. Result: identical to ideal on 16 of 20 mines, because the mesh reaches the portal over 99% of the time.
   - **Swarm only** (built in step 11 as `comms="swarm"`; 20-mine test running): no portal brain. This is the rung where pheromones should earn their keep: on the realistic mine with a shared map they add nothing measurable (step 7).
     - Each robot keeps its own map.
     - Beacons store the readings made near them, so the tunnel itself holds the memory, like pheromones.
     - Robots merge what they know when they meet.
     - Every reading has an ID, so merging is a set union and nothing is double-counted.
     - Merging is the same Gaussian fusion maths as the GP (in "information form", the Kalman filter's twin).
   - The question: how much does the shared map matter vs. pheromones, *ideal* vs. *swarm only, no pheromones* vs. *swarm only + pheromones*?
2. **Fragile mines: why the swarm stalls on about 1 mine in 7.** On those mines it hasn't found part of the vein, diggers sit idle 12–25% of the time, and which mines stall shifts with small rule changes (step 7). Step 9 found one cause: two tethered diggers head-on in a one-lane drift, whose "blocked" counts keep resetting as they replan, so the squeeze-past rule never fires and the fleet freezes behind them. Fix: one digger backs out to the nearest side drift (tethered machines can't pass each other anyway), then re-run the stalled mines.
   - **A stopping rule.** On honest geology the swarm keeps driving barren drifts after the vein is mined out (seed 42: oxide flat from day 5 to day 14). Stop exploring when the expected ore behind the next face no longer pays for breaking it. This is an optimal-stopping / value-of-information question, and a good ops talking point.
     - **Matt's framing (Dec 17): the newsvendor model.** Call a slice "done" when ore recovered per day falls below a threshold. Pick the threshold like a newsvendor order quantity: the cost of *under-mining* (stopping early: metal left in the ground, the slice's development cost spread over less ore) against the cost of *over-mining* (running on: waste broken, energy, robot-days that could open the next slice). The critical ratio sets the threshold. Run it as scenarios over the 20 mines, e.g. with the oxide price and robot-day cost as the two levers.
   - Find the mechanism: development rule, haulage backlog pausing development, scouts' probe choice, or traffic.
   - Candidate fixes: a scout rule that probes toward the largest unexplored area, or development that keeps going while the map has big unknown zones.
   - Judge any fix on 20+ mines and the worst-mine outcome, not the median.
3. **GPS-denied localisation with a Kalman filter** (a hands-on Kalman filter build). **Built in step 11** (how_it_works §9), with lidar and beacons; the 20-mine test is running. Left to do: dust, heading error, and long straight drifts.
   - Give each robot drifting dead reckoning (odometry and gyroscope).
   - Correct it with lidar scan-matching against the tunnel map, UWB ranging to beacons, and a reset at the portal, in a Kalman filter.
   - Measure when position error starts costing ore: overbreak, or digging the wrong cell.
4. **Learn the gamma proxy (a calibrated soft sensor).** Pairs of gamma readings and lab assays at the same cells teach the swarm the local thorium-to-REE ratio, as a second GP map (regression kriging / co-kriging). Gamma then goes from a biased proxy to a calibrated soft sensor, the same move the lab already makes for XRF. The ratio map is useful on its own: it separates monazite-rich from bastnäsite-rich zones, which matters to the plant (thorium handling, leach behaviour).
5. **Process track: the leach column as a ChemE/biotech plant** (highlight).
   - **Leach soft sensor:** estimate dissolved REE in real time from pH, ORP and conductivity, corrected by delayed solution assays (the process-plant "bias update", the same idea as the lab-calibrated XRF).
   - **Then optimise the column:** BO vs. DOE (next item), and a bioleach option (Monod growth, organic-acid production) with its longer feedback delay.
   - Together these bring classic process optimisation into the twin.
6. **BO vs. DOE on the leach column.** Find the best pH, temperature and particle size with Bayesian optimisation, and compare it with a full-factorial DOE on how many experiments each needs.
7. **Genetic algorithm ("directed evolution of the swarm").** Evolve κ, the scout fraction, pheromone deposit and evaporation, battery threshold, bucket size, fleet size and number of bays. Fitness is a weighted score of mission success, map quality, energy and failures.
8. **Economic objective.** Price the oxide ($/kg), acid consumption (rising with carbonate content), heating energy and robot capex. Then the feedback loop and the fleet sizing are judged on margin, not kilograms.

## Later
- **3D "factory game" view (Godot, then Unreal).** The full art direction is in [game_vision.md](game_vision.md): hidden fields as visuals, three distinct robots, beacons and radio links, dust, sparks, the bubbling leach column. Effects are cosmetic only.
- ~~**Multi-fidelity sensing**~~ (built in realism step 5: XRF, gamma, probe holes, bucket XRF and 36 h lab assays fused in one GP, each with its own noise).
- **More soft sensors.** A soft (inferential) sensor estimates something slow or expensive to measure from cheap, fast signals, and is kept honest by occasional lab results. The twin already has two: dig and drilling rate as a reading of rock strength (measurement-while-drilling), and lab-calibrated XRF. Candidates:
  - **Leach column:** see the process track above.
  - **Hauler payload** from motor current and hydraulic pressure, as real loaders weigh their buckets.
  - **Battery health** from charge curves, to schedule pack replacement.
  - **Cutter wear** from rising energy per cell in rock of known strength.
- **Version 2: a real colony (Matt's idea, Dec 25): started.** A mine four times the area (60 m × 40 m) with up to 32 robots now runs ([step 16](scale_sheet.md#step-16-a-real-colony-8-to-32-robots-on-a-bigger-mine)), and so does a test of one controller against nobody in charge ([step 17](scale_sheet.md#step-17-one-controller-or-nobody-in-charge)) and two of the ants' crowd rules ([step 18](scale_sheet.md#step-18-what-the-ants-crowd-rules-are-worth)).
  - **Still to try:** 64 robots (the first runs crashed, now fixed); a second way in; whether trails start to pay with a crowd; losing half of 32 robots.
  - **Turn back on sight:** our crowd rule depends on the radio, and it stops paying without one. A hauler that turns around when it *meets* another one in the tunnel, as the ants do, needs no network at all.
  - **A stronger controller:** ours scores jobs the way a robot would. One that plans the whole fleet ahead would be a harder opponent for the swarm.
- **Many levels: from one slice to a whole mine (Matt's idea, Dec 20; aimed at the Unreal phase).**
  - **Where we are:** the sim mines one horizontal slice of a steep vein. That's roughly one level, or one cut of a cut-and-fill stope (in overhand cut-and-fill, the fill you place becomes the floor for the next cut up). Real steep-vein mines stack many levels, typically tens of metres apart. A ramp or shaft joins them, and the mine keeps going down for as long as the ore pays.
  - **Depth makes each kilogram cost more:** longer hauls and travel time, hotter rock (roughly 25–30 °C more per km), higher rock stress (slower digging, more support, rockbursts), more water to pump and more air to move. So the cut-off grade rises with depth and the margin per kg falls. The question is at what depth the next level stops paying for itself, which is the stopping rule (Next, item 2) asked one level at a time.
  - **Keep it honest:** the energy needed to lift the ore is small. Lifting a tonne by 1 km takes about 2.7 kWh in theory, which is roughly 0.3 kWh per kg of oxide at 1% TREO. Most of what depth costs comes from building the access, cooling, ground support, and robots spending their shifts travelling. In our sim, with a ~100 m haul to the portal, haulers are already the bottleneck.
  - **Ore passes:** in many real mines, ore drops down ore passes under gravity to a main haulage level and is then hoisted or trucked out. Gravity is free; lifting is not. That's a good game mechanic.
  - **The surface:** the portal leads up to the plant (the leach column or bioreactor), power and a workshop, all simulated up top.
  - **A tech tree by depth:** deeper levels need better machines, such as heat-tolerant robots, stronger cutters and relay beacons. Specialised variants per level tie in with the GA item ("directed evolution of the swarm").
  - **Other settings later:**
    - an asteroid: microgravity, so there's no "down" and ore passes don't work;
    - Mars: a light delay of up to ~20 minutes each way makes local autonomy a requirement, not a nice-to-have;
    - the seafloor: a different mining style, with nodules and muds on the seabed rather than tunnels.
  - **A cheap first test in Python:** a second level joined by a ramp, with haul distance and rock temperature rising with depth. To source in the library: the SME Mining Engineering Handbook on level spacing, mine access and cost vs. depth.
- **Interactive viewer (Pygame or Godot):** place ore and hazards, and toggle the truth, belief, uncertainty and pheromone layers.
- **Leach kinetics:** a shrinking-core model with mass-transfer limits. States: [C_REE_liquid, C_REE_solid, biomass, pH]. Arrhenius kinetics and Langmuir uptake.
- **Bioreactor instead of an acid leach (the "fungus garden" made literal).** Organic-acid-producing microbes (e.g. *Gluconobacter oxydans*) leach the ore, and lanmodulin-style proteins could capture REE selectively. Model Monod growth, acid production and leach kinetics. Compare acid leach vs. bioleach on kWh/kg, reagent per kg, residence time and recovery. Bioleaching is slower, so batch results come back later: test how a longer feedback delay slows the swarm's learning.
  - **Where the biology could fit: after the leach, not instead of it.** Published bioleaching recovers under 10% of the rare earths in monazite, and the one bastnäsite study recovered 0.08% ([review, 2023](https://www.mdpi.com/2075-163X/13/9/1186)). The same review reports 60–70% from phosphogypsum, over 80% from red mud and 70–98% from pretreated coal ash. So microbes suit low-grade waste, not hard vein ore. Capturing and separating what the acid has already dissolved is a better match.
  - **The design limit is pH.** Lanmodulin fixed in a column holds neodymium well down to pH 2.4, loses half its grip at pH 2.2, and holds almost nothing at pH 1.7 or below ([Dong et al. 2021](https://par.nsf.gov/servlets/purl/10356925)). Our leach runs at pH 1.8, and a realistic hot-acid leach is far stronger. So the flowsheet needs a step in between: leach, raise the pH to about 3, capture on the column, then strip with acid at pH 1.5–1.7.
  - **Rough size:** the paper's column holds 5.8 µmol of rare earth per mL, about 1 g of oxide per litre of resin per cycle. At the default swarm's ~74 kg of oxide a day, that's about 76 m³ of resin at one cycle a day, or about 6 m³ at twelve. Cycle time and resin life decide whether it works. The paper tested 10 cycles, with no loss.
  - **The authors' own caveat:** they don't see it as a direct competitor to solvent extraction on concentrated solutions from high-grade ore. Its strength is dilute, low-grade leachate, so it suits waste rock and tailings better than rich vein ore. Uranium wasn't concentrated in their test; the main text doesn't mention thorium, which matters for monazite.
- **Microbes as an assay.** At least one company is developing microorganisms that report how much of a target mineral is in a soil sample ([C&EN, Oct 2026](https://doi.org/10.47287/cen.648862.newsarticle)). It would slot into the sensing model as another reading with its own noise and delay. The story gives no accuracy or turnaround time and doesn't mention rare earths, so there are no numbers to model yet.
- **Other feedstocks:** copper mine waste, tailings, coal ash.
- **Heterogeneous swarm (castes):** scouts, diggers and haulers are separate roles since realism step 3. Still open: evolving their designs per mine, and bigger mines where haul distance grows.
- **"Replete" robots:** honeypot ants have repletes, workers that store food in their own bodies for the colony. The robot version is a mobile battery and ore buffer parked at a tunnel junction. It tops up passing robots, so the charger comes to the swarm. It's a direct attack on the charger bottleneck.
- **Colony growth and scale-up:** reinvest output into new robots and new leach capacity (e.g. containerised fabrication at the mine). Find when growth pays back. Extend the mass and energy balance to a full-size mine to test feasibility.
- **Central dispatcher comparison:** a central auction-based dispatcher vs. the decentralised ant rules, under good and bad comms.
- **Unreal Engine:** a photoreal digital-factory version.

## Open questions
- Which real sensor can tell economically useful REE mineralisation apart in a dusty tunnel, rather than just picking up indirect proxies?
- Should mining and hauling be separate robot types?
- Do pheromone rules still earn their place once the sim gets more serious, or do task allocation, model-predictive control (MPC) or reinforcement learning (RL) take over? Step 7's partial answer: with a shared map, trails add little; the test that matters is swarm-only comms.
