# Swarm Mining Twin

**A simulated robot swarm finds and mines a hidden rare-earth vein with no GPS, no network and nobody in charge.**

![Robots dig toward a hidden vein, each choosing its own rock, while the map of the ore fills in](media/godot/no_gps.webp)

*A 3D replay of one simulated week. Every scout and digger chooses its own rock (gold is its pick, white came close) from its own map, haulers fetch what's been dug, and all of them find their way by lidar. The last scene shows the real vein, which the robots never see.*

## What happens when you take things away

The same 20 made-up mines, 14 days each, always compared with the same mine when nothing goes wrong:

| Take away | What it costs |
|---|---|
| The network | Nothing we could measure. Robots pass on news when they meet |
| GPS and the network | About 2% of the output |
| Half the robots on day 3, on top of that | About 1% more for the typical mine, a few days later. But 1 run in 15 lost over a quarter |

Nobody re-plans, repairs or steps in. Each robot carries on with the same few rules. Full numbers, worst cases included: [scale sheet, steps 11 and 15](docs/scale_sheet.md#step-11-no-gps-no-network-what-each-one-costs).

## Why a swarm, and why ants

Rare earths go into the magnets in EV motors, wind turbines and drones, and supply is concentrated in one country. Many deposits are **narrow veins**, often under a metre wide. A tunnel big enough for people and trucks is mostly waste rock. Small robots could follow the vein, but underground there is no GPS and radio fades around the first corner, so nobody can steer them.

Leafcutter ants already solve a problem like this. No ant is in charge, and the colony still finds food, clears trails and feeds a garden:

| Leafcutter colony | This swarm |
|---|---|
| Scouts explore; foragers wait until there's something worth fetching | Scouts drill where the map is least sure; diggers cut where it looks rich |
| Ants share news when they meet | Robots swap maps when they come within radio range |
| Leaves feed a fungus garden, a living reactor | Ore feeds a leach column that dissolves out the rare earths |
| The colony learns, hours later, to avoid plants that harm the garden | The plant reports which rock leached badly, and the swarm marks it down |

## How one robot decides

1. **Where am I?** It counts wheel turns, which drift, and corrects itself with lidar on the tunnel walls and small beacons it drops. A **Kalman filter** decides how far to trust each one.
2. **Where is the ore?** Noisy readings from several sensors become a best-guess ore map, plus a map of how unsure that guess is (a **Gaussian process**).
3. **What next?** Every rock face gets a score: likely ore, plus curiosity, minus the trip and the hard rock. That's the explore-or-exploit trade behind **Bayesian optimisation**. Scouts are curious; diggers are greedy.
4. **Who else needs to know?** When two robots meet, they merge what they've seen.

Each idea has a plain-English explainer in [how it works](docs/how_it_works.md).

## What the model talked me out of

A simulation is useful when it can say no. These were ideas I liked:

- **Scent trails.** Ant-style pheromone trails were the original idea. Once the robots had a decent map, trails added nothing measurable, even with no network.
- **The plant teaching the swarm.** The robots do learn which rock leaches badly. But on the realistic model the fleet mines nearly all the ore anyway, so knowing it doesn't change much ([details](docs/results.md#the-distinctive-part-the-plant-teaches-the-swarm-after-a-delay)).
- **Bayesian optimisation for the leach plant.** Against a well-planned set of experiments, the classic design won: 95 against 91 out of 100 after 15 batches ([details](docs/how_it_works.md#bayesian-optimisation-vs-a-designed-experiment-on-the-leach-plant)).
- **Carrying off dead robots, as ants do.** It looked right in the first few mines. Over 20, it made no measurable difference.
- **Less waste than a normal mine.** Not yet. The swarm breaks more waste rock than a crew that already knows where the vein is ([details](docs/scale_sheet.md#step-13-a-crewed-mine-on-the-same-rock)).

## Honest limits

- **It's a simulation, not a live twin of a real mine.** It's built the way you'd build a digital twin, but there's no real mine behind it and nothing is fitted to one.
- **The numbers are illustrative.** Realistic values come from published sources or are marked as estimates ([scale sheet](docs/scale_sheet.md)). Use them to compare designs, not to forecast tonnes or costs.
- **The robot is a concept.** No commercial machine this small hauls rock today.
- **It's one flat slice,** 30 m × 20 m, with no ventilation, water or dust. The plant is kinder than real rare-earth processing.
- **"No network" still shares the tunnel layout,** to keep route-finding simple.

The full list is in [results in full](docs/results.md#honest-limits).

## A closer look

![Meet the fleet: a battery hauler, a tethered digger and a scout](media/godot/fleet.jpg)

The fleet is 2 scouts, 2 diggers on power cables and 4 battery haulers. Python runs the simulation. The 3D view, built in Godot 4 for speed, replays its log minute by minute, and the flying rock is only for show. Unreal Engine is the next step for a photoreal version.

## Run it yourself

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python scripts/run_sim.py --seed 42   # two weeks underground (~6 min)
venv/bin/python -m pytest tests/               # the checks (a few minutes)
```

The same seed always gives the same result. For the 3D replay, install [Godot 4](https://godotengine.org/download), open `godot/project.godot` and press Play ([controls](godot/README.md)).

## Read more

| | |
|---|---|
| [How it works](docs/how_it_works.md) | Every technique in plain English |
| [Scale sheet](docs/scale_sheet.md) | Every number, its source, and each experiment |
| [Results in full](docs/results.md) | The step-by-step results, the first version, and all known limits |
| [Build log](docs/build_log.md) | How it was built, including predictions that turned out wrong |
| [Ideas backlog](docs/ideas_backlog.md) | What could come next |

**In the code:** the ant rules are in [sim/swarm.py](sim/swarm.py) and [sim/robot.py](sim/robot.py), the ore map in [sim/belief.py](sim/belief.py), positioning in [sim/localization.py](sim/localization.py), what each robot knows in [sim/knowledge.py](sim/knowledge.py), and the checks in [tests/](tests/).

**Next:** robots that can switch jobs when others break down, a living bioreactor for the plant, a bigger colony, and a photoreal version in Unreal.

---

*Built by [Matt Janas](https://www.linkedin.com/in/mattjanas), a chemical engineer and Michigan Ross MBA candidate who optimized the natural gas–fired drying operation at a Wyoming bentonite mine.*

**More projects:** [github.com/MattillaTheHun](https://github.com/MattillaTheHun), including [f1-lattice-twin](https://github.com/MattillaTheHun/f1-lattice-twin), which finds the optimal F1 pit window from real race data.
