# Results in full

The [front page](../README.md) gives the short version. This page keeps the longer results: what the plant feedback does, what each step of the realism pass changed, the first (classic) model, and every known limit. Sources and settings are in the [scale sheet](scale_sheet.md), and the story, including predictions that turned out wrong, is in the [build log](build_log.md).

**Newer results live in the scale sheet:** [no GPS and no network](scale_sheet.md#step-11-no-gps-no-network-what-each-one-costs) (step 11), [when to stop digging](scale_sheet.md#step-12-is-it-worth-digging-any-further) (12), [a crewed mine on the same rock](scale_sheet.md#step-13-a-crewed-mine-on-the-same-rock) (13), [longer probe holes](scale_sheet.md#step-14-find-the-vein-with-drills-not-tunnels) (14), [robots that break down](scale_sheet.md#step-15-half-the-robots-die-and-nobody-comes) (15), [a colony of up to 32 robots](scale_sheet.md#step-16-a-real-colony-8-to-32-robots-on-a-bigger-mine) (16), [one controller against nobody in charge](scale_sheet.md#step-17-one-controller-or-nobody-in-charge) (17) and [what the ants' crowd rules are worth](scale_sheet.md#step-18-what-the-ants-crowd-rules-are-worth) (18).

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

![The plant teaches the swarm](../media/feedback_loop.png)

**What it found:**
- **The learning works.** From about 50 batch results, the learned map tracks the hidden truth with a correlation of **0.89** in this run. Across 8 test mines, 6 were in the 0.86–0.93 range (median 0.88, lowest 0.46).
- **Acting on it is a quality lever, not a throughput lever.** Plant recovery rises about 1 point, or about 4 points in a test mine with stronger carbonate zones. Total oxide drops about 2.5%, because the swarm leaves some rich but poorly leaching rock in the ground.
- **What decides whether that's worth it:** acid cost, which isn't priced yet. That's the next modelling step.

In mining language this is **mine-to-mill**, or **geometallurgy**. Mines normally do it with drill-core testwork before mining and reconcile against the plant later. Here the loop runs live, while the mine is being dug.

**On the realistic model the loop has nothing to steer.** The fleet mines the whole slice in about 5 days, so knowing which rock leaches well doesn't change what gets dug (20 mines: no measurable effect). Geometallurgy pays when there's more ore than capacity and the mine must choose what to dig first: a bigger deposit, a smaller fleet, or a plant that limits throughput. That's where the loop goes next.

## The realism pass: from toy model to sourced model

The first version (below) made the swarm's logic visible but cut physical corners: robots carried 1.9 t, sensors saw through rock, and radio passed through solid granite. The realism pass replaced each shortcut with a sourced estimate, one step at a time, and re-checked the results after every step. The full story, including predictions that turned out wrong, is in the [build log](build_log.md).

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

![Step 7: sizing the fleet and re-checking the rules](../media/step7.png)

**What step 7 found** (20 mines × 7 days per setup, each mine compared with itself):
- **Haulers are the lever.** With 2 haulers, oxide drops by a fifth and the slice never gets 80% mined within the week. Each hauler up to 6 makes the slice faster; 6 reach 80% in 3.9 days instead of 4.9, for the same robot-days. Beyond that, the gain is small. We first blamed traffic in the narrow drifts; [step 16](scale_sheet.md#did-the-clock-bug-change-what-we-had-published) found that much of it was a bug in the simulator's clock.
- **Chargers and diggers aren't the limit any more.** A second charging bay changes nothing, and neither does a third digger. The classic model's charger queue disappeared once the diggers were tethered.
- **One scout is enough in the model.** It matched two on the median mine, on smooth and rough geology alike, for 11–17% fewer robot-days. The default keeps two for now: a lone scout is a single point of failure. (Step 15 has since added breakdowns.)
- **Pheromones turned harmful, and the ants showed the fix.** A trail's smell reaches every face along the haul drift, waste faces included. Under the old rule, smell alone could make a digger cut a waste face beside a busy haul route. In the classic model that cost a minute; in hard rock it costs hours, and on the worst mine the diggers mined only a quarter of the ore. Real ants follow a trail *to* the food; they don't harvest the trail's edges. So now smell only ranks faces the map already rates worth digging. That recovered about 8% of the oxide in total over 20 mines.
- **With a good shared map, trails add little.** The fixed rule and "pheromones off" are statistically level. Probe holes and lab assays already tell the swarm where the ore is. We expected pheromones to earn their keep when the map *can't* be shared. Step 11 tested that, and they didn't ([results](scale_sheet.md#step-11-no-gps-no-network-what-each-one-costs)).
- **Sharing the map via the portal cost nothing.** Results were identical to instant sharing on 12 of 20 mines and level overall (p = 0.67), because the beacon mesh keeps robots in contact over 99% of the time.
- **Tethers stay.** An all-battery fleet produces 78% less, and even 2030 battery packs produce 64% less, worse on every one of the 20 mines.
- **About 1 mine in 7 is fragile.** The swarm stalls for days because it hasn't found part of the vein, and which mines stall shifts with small rule changes. That's the next robustness problem to solve.

![Step 8: what exploration really costs](../media/step8.png)

**What step 8 found** (20 mines × 14 days per setup):
- **Honest geology is the biggest cost.** Real narrow veins have barren stretches, pinch and swell, and faults that shift them sideways. With that, a slice holds 28% less ore, the swarm needs about twice as long to deliver its first 10%, and 80% takes 6.5 days instead of 4.9. Each tonne of ore costs about 4 t of waste instead of 2.4, because the swarm drives more tunnel to find and follow a broken vein.
- **Probe holes buy time, not metal.** Without them, 80% takes 9.1 days instead of 6.5; by day 14 the swarm has found the vein anyway by digging for it. Surface drill holes every 15 m bring 80% forward by another 0.9 days. It's the usual exploration trade: spend early, produce sooner.
- **Fast, noisy assays beat slow, accurate ones for decisions.** Field pXRF on probe chips costs under 1% of oxide against perfect readings. Sending chips to the lab instead (36 h) delays the start by three-quarters of a day and makes the swarm drill 25% more while it waits, though it catches up by day 14. Real mines split the work the same way: field instruments for decisions, the lab for reconciliation.
- **4 m probe holes stay.** 2 m holes, closer to what a small robot drill has reached so far, cost about half a day per slice.
- **The map was biased low, and fixing it helps.** A low reading looked more precise than it was. Putting a floor under every reading's error finds more of the vein (93% vs 90%) and gives more oxide on 15 of 20 mines (p = 0.02). It became the default in step 9.

![Step 9: the honest world becomes the default](../media/step9.png)

**What step 9 found** (20 mines × 14 days per setup, on the new default; each mine compared with itself, and "p" is a paired test on days to 80%):
- **The honest world is slower and leaner.** A slice holds a median 98 t of ore instead of 136. The first 10% reaches the plant after 2.25 days instead of 1.1, and 80% after 6.4 days instead of 4.9. Each tonne of ore costs 3.9 t of waste instead of 2.4.
- **Exploration lessons got stronger.** Without probe holes, 80% takes 2.75 days longer, slower on 18 of 20 mines (p < 0.001). Sending probe chips to the lab instead of reading them on the spot costs a day (17 of 20 mines, p = 0.001). 2 m probe holes cost 0.4 days (14 of 20, p = 0.009). Fast, noisy field readings beat slow, accurate ones for steering the swarm.
- **Fleet lessons got weaker.** Dropping to 3 haulers still costs 0.6 days (17 of 20 mines, p = 0.001), but 6 haulers are no longer clearly faster (p = 0.34). A third digger, a third scout, one scout fewer and a second charger all made no clear difference. When finding the vein is the limit, extra hands mostly wait.
- **Tethers and the ant-style smell rule still hold.** All-battery fleets produce 67% less oxide in two weeks and 19 of 20 mines never reach 80%; even 2030 packs leave 13 of 20 short. The old smell rule is 1.75 days slower, slower on 19 of 20 mines (p < 0.001).
- **Still no payoff from pheromones, plant feedback or instant comms.** Each is level with the default (p = 0.62, 0.08 and 0.32). The map does the steering.
- **The map-bias fix stays.** Without it the swarm gets less oxide on 15 of 20 mines (p = 0.017 on oxide).
- **Robot-days per slice:** 51 for the default fleet (8 robots × 6.4 days), the lowest of the fleets tested apart from one scout fewer (50). The default keeps two scouts as insurance against a breakdown, which [step 15](scale_sheet.md#step-15-half-the-robots-die-and-nobody-comes) has since tested.

## The first version (classic model)

The original model made the swarm's logic easy to see: eight identical robots that dig and haul their own rock, sensors that see 1 m into the rock, and a 48-hour shift. It is kept as the "classic" preset (`--classic`), and a test checks that it still produces exactly the same output. Its results are below; the realism pass above shows which of them held up.

![The classic model: 48 hours compressed into 16 seconds](../media/swarm.gif)

### One run, by the numbers (seed 42, 8 robots, 1 charging bay, 48 hours)

![Operations KPIs](../media/kpis.png)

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

![What-if sweep](../media/what_if.png)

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

![Ablation](../media/ablation.png)

An **ablation** switches off one part at a time and measures what's lost. Here it's a 2 × 2 design (pheromones on/off × plant feedback on/off), run on the same 8 mines so every variant faces identical rock.

| Variant | Oxide recovered | Plant recovery | Waste in rock dug |
|---|---|---|---|
| Full swarm | 435 kg | 60.2% | 61% |
| Pheromones off | 413 kg | 60.9% | 65% |
| Plant feedback off | 446 kg | 59.1% | 58% |
| Both off | 407 kg | 60.4% | 63% |

- **Pheromones win on both counts, in this model only.** On the realistic model the gain disappears, with or without a network ([above](#the-realism-pass-from-toy-model-to-sourced-model)). Here they give 5–10% more oxide *and* less waste, because trails pull idle foragers straight to proven ore instead of digging test tunnels.
- **Plant feedback is a trade-off.** It gives higher plant recovery for slightly less oxide (see [above](#the-distinctive-part-the-plant-teaches-the-swarm-after-a-delay)).

## Honest limits

- **Illustrative, not calibrated.** The realistic values are sourced estimates (see the [scale sheet](scale_sheet.md)), but nothing is fitted to a real mine. Use the model to compare designs on the same mines, not to forecast tonnes or costs.
  - The mine is a fictional 30 m × 20 m horizontal slice of a vein system.
  - Grades are the same order of magnitude as real narrow-vein REE deposits (about 0.6% TREO at [Bokan–Dotson Ridge, Alaska](https://investornews.com/member_news/ucore-updates-mineral-resource-estimate-and-technical-report-for-bokan-dotson-ridge-rare-earth-property/?print=pdf)).
  - The simulated veins are wider than the ones this idea is for: 1.6 m on the median, with only 17% of their length under a metre. A crewed mine could work veins that wide with less waste than this swarm moves. We expected the swarm to come out ahead on thinner veins, so we tested it on 20 mines per width. **It doesn't, yet:** on veins of about 1.1, 0.7 and 0.5 m it still breaks more waste per tonne of ore than a crewed mine would, and the gap grows as veins get thinner ([scale sheet, step 10](scale_sheet.md#thinner-veins-tested)). A newer digging rule, still optional, shows where the gap comes from: given a map of the vein, the swarm breaks less waste than a 1.5 m wide crewed mine on 19 of 20 thin-vein mines; finding the vein itself, it still breaks more on all of them ([step 13](scale_sheet.md#step-13-a-crewed-mine-on-the-same-rock)).
  - The robot is a research concept: no commercial machine narrower than about 1.1 m hauls rock today. It is scaled down from the smallest real machines, in the line of EU research robots such as ROBOMINERS.
- **Optimistic plant.** Real vein minerals such as monazite and bastnäsite usually need much harsher processing than this 35 °C dilute-acid leach (e.g. concentrated acid at a few hundred °C). The leach column stands in for "the plant" so the feedback loop can be studied.
- **Fast plant feedback.** Leach batch results come back after one hour. Real turnaround is usually longer. (Lab assays of the rock already take a realistic 36 hours.)
- **Perfect positioning by default.** In the main results every robot knows exactly which 0.5 m cell it's in. Optional modes take that away: robots drift, and a Kalman filter corrects them from beacons, lidar or both (simplified: no dust, known heading). Over 20 mines, robots fusing lidar and beacons recovered about 2% less oxide than robots with exact positions; with beacons alone the loss was 12–34% ([results](scale_sheet.md#step-11-no-gps-no-network-what-each-one-costs)).
- **The map still has a home by default.** The realistic model fuses the map at the portal and relays it over the beacons. An optional mode removes it: each robot knows only what it saw or was told by a robot it met. That cost nothing measurable over 20 mines, though a few things, such as the tunnel layout, are still shared.
- **A 2D slice.** One horizontal level, one robot per tunnel cell, span limits instead of rock mechanics, and no ventilation or water.
- **Some mines are fragile, and part of the reason is a known bug.** In step 9, three runs out of 360 froze for good, none of them on the default fleet. In the one traced tick by tick, two tethered diggers met head-on in a one-lane drift, and the squeeze-past rule never fired because both kept re-choosing their route. The haulers queued behind them for the rest of the run. The other two show the same signature. A fix came with step 11 and is on in every later comparison (`swap_relocating`, `ring_relocating`), but it isn't the default yet. Results are reported over 20 mines, with paired statistics and the worst case, never a single run.
- **No stopping rule by default.** Steps 12 to 14 tested several, and they cut the waste by more than half ([results](scale_sheet.md#step-14-find-the-vein-with-drills-not-tunnels)), but they are still options. By default the swarm keeps exploring after the vein is mined out. On the GIF's mine, oxide stops rising around day 5, but the swarm digs barren drifts for the rest of the fortnight, so 73% of all the rock it breaks is waste. A real mine would stop when more exploration no longer pays. The full two-week run shows it:

  ![The same mine over two weeks: output flattens by day 5 while the swarm keeps digging](../media/realistic_14d/swarm.gif)

  *The same mine over the full two weeks (frame every 2 hours). Its KPI chart: [media/realistic_14d/kpis.png](../media/realistic_14d/kpis.png).*
