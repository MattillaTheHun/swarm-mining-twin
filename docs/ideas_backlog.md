# Ideas backlog (technical)

These ideas are parked for later and are not built. They're roughly ordered by how soon they'd add value.

## Next (stretch, before January)
1. **Degraded-comms experiment.** Robots keep their own GP map and sync only when within radio range of another robot or the portal ("data mules", store-and-forward). The comparison: *ideal* vs. *degraded, no pheromones* vs. *degraded + pheromones*.
2. **BO vs. DOE on the leach column.** Find the best pH, temperature and particle size with Bayesian optimisation, and compare it with a full-factorial DOE on how many experiments each needs.
3. **Genetic algorithm ("directed evolution of the swarm").** Evolve κ, the scout fraction, pheromone deposit and evaporation, battery threshold, bucket size, fleet size and number of bays. Fitness is a weighted score of mission success, map quality, energy and failures.
4. **Economic objective.** Price the oxide ($/kg), acid consumption (rising with carbonate content), heating energy and robot capex. Then the feedback loop and the fleet sizing are judged on margin, not kilograms.

## Later
- **GPS-denied localisation:** a Kalman filter fusing wheel odometry (which drifts) with UWB ranging to beacons.
- **Multi-fidelity sensing:** a fast, noisy gamma probe (thorium as a proxy for REE) plus a slow, accurate XRF spot reading. The GP would use a different noise level per sensor.
- **Interactive viewer (Pygame or Godot):** place ore and hazards, and toggle the truth, belief, uncertainty and pheromone layers.
- **Leach kinetics:** a shrinking-core model with mass-transfer limits. States: [C_REE_liquid, C_REE_solid, biomass, pH]. Arrhenius kinetics and Langmuir uptake.
- **Bioreactor instead of an acid leach (the "fungus garden" made literal).** Organic-acid-producing microbes (e.g. *Gluconobacter oxydans*) leach the ore, and lanmodulin-style proteins could capture REE selectively. Model Monod growth, acid production and leach kinetics. Compare acid leach vs. bioleach on kWh/kg, reagent per kg, residence time and recovery. Bioleaching is slower, so batch results come back later: test how a longer feedback delay slows the swarm's learning.
- **Other feedstocks:** copper mine waste, tailings, coal ash.
- **Heterogeneous swarm (castes):** separate scout, digger and hauler morphologies, possibly evolved per mine. In bigger mines, haul distance grows, so a dedicated hauler caste (no cutter, bigger bucket) should pay off.
- **"Replete" robots:** honeypot ants have repletes, workers that store food in their own bodies for the colony. The robot version is a mobile battery and ore buffer parked at a tunnel junction. It tops up passing robots, so the charger comes to the swarm. It's a direct attack on the charger bottleneck.
- **Colony growth and scale-up:** reinvest output into new robots and new leach capacity (e.g. containerised fabrication at the mine). Find when growth pays back. Extend the mass and energy balance to a full-size mine to test feasibility.
- **Central dispatcher comparison:** a central auction-based dispatcher vs. the decentralised ant rules, under good and bad comms.
- **Unreal Engine:** a photoreal digital-factory version.

## Open questions
- Which real sensor can tell economically useful REE mineralisation apart in a dusty tunnel, rather than just picking up indirect proxies?
- Should mining and hauling be separate robot types?
- Do pheromone rules still earn their place once the sim gets more serious, or do task allocation, model-predictive control (MPC) or reinforcement learning (RL) take over?
