# Build log: how the twin evolved

This log records what changed at each stage, why, and what each change taught us, including the predictions that turned out wrong. Numbers are medians across mines from the comparison script named in each entry. The model is illustrative throughout: it supports comparisons between variants on the same mines, not forecasts for a real deposit.

Sources for every realistic value are in [scale_sheet.md](scale_sheet.md) and, collected in one place, [sources.md](sources.md).

## Nov 28, 2026: the first version (now the "classic" preset)

**Built:**
- a procedural mine with hidden rare-earth veins and a hidden leachability field;
- eight robots following ant-style rules: dig faces scored by UCB (mean + κ × uncertainty), with explorers (high κ) and foragers (low κ);
- a Gaussian-process map fusing every noisy reading;
- "digital pheromones" on beacons dropped in the tunnels;
- a charger queue;
- a leach column whose delayed batch results teach the swarm, through a second GP, which rock leaches well.

**Results** (seed 42, 48 h unless noted):
- **The fog lifts.** The swarm flagged 99% of the ore cells and knew 72% of the slice to within ±0.2% grade.
- **Pheromones pay twice:** 5–10% more oxide *and* less waste rock, because trails pull idle foragers straight to proven ore.
- **Plant feedback is a quality lever, not a throughput lever:** about 1 point more recovery, about 2.5% less oxide.
- **Charger queueing** goes from 4% of fleet time at 8 robots to 30% at 14. A second bay keeps it under 2%.
- **Energy:** heating the leach slurry is more than 90% of the energy per kg of oxide.

**Known shortcuts, fixed later by the realism pass:**
- robots moved one cell a minute and carried 1.9 t;
- sensors saw 1 m into solid rock, and assays were perfect and instant;
- radio passed straight through rock;
- there was no ground support.

## Nov 28–29: a playable demo
A pygame front end (`python -m game`) drives the same simulation. A test checks that it never changes the sim's results.

## Nov 30: why a realism pass
Showing the demo raised three questions: why ore was left behind, why the chargers were so busy, and why foragers sat idle. Answering them honestly needed real-world scale.

So we did three things:
- researched a sourced scale sheet;
- changed the model one step at a time, behind a second preset, `SimConfig.realistic()`;
- kept the classic preset byte-identical (a test checks a fingerprint of its output), so every earlier result can still be reproduced and every step compares like with like.

## Step 1 (Nov 30): real scale
**Changed:**
- cells weigh 0.47 t; a robot carries 0.1 t per trip;
- travel at 0.75 m/s and 0.2 Wh/m;
- a 100 m haul leg to the surface;
- charging at 0.75C, stopping at 90%.

**Learned:** travel inside a 30 m slice became almost free. The real work is hauling (about five trips per cell, each with the surface leg) and charging.

## Step 2 (Nov 30): rock strength
**Changed:**
- a hidden rock-strength field tied to the veins:
  - weak altered margins: ~3 min per cell;
  - vein: ~20 min;
  - host rock: ~2 h;
  - above ~200 MPa, uncuttable.
- Robots learn hardness from how long each cut takes, in a third GP map. This is measurement-while-drilling, and it was the twin's first *soft sensor*.

**Learned:**
- A 4 kWh battery can't break even one cell of vein rock (~5 kWh). That forced step 3.
- Robots learned to follow the soft vein margins.

## Step 3 (Dec 1): roles and power
**Changed:** 2 scouts, 2 tethered diggers and 4 battery haulers. All-battery and "battery 2030" remain as comparisons.

**Learned:**
- **The hybrid produces 2–5× what all-battery does.**
- **The bottleneck moved to haulage.**
  - In weak rock a tethered digger out-breaks four haulers about 6×.
  - Uncapped, 70–90 t of broken rock sat in piles after a week.
  - A pull-system cap (development pauses above 3 t waiting, like a kanban limit) fixed it.
- **Two behaviour bugs surfaced when we ran more mines:**
  - Diggers idled 85–100% on mines whose vein isn't near the portal. Fix: a development rule that drives toward the best prospect.
  - A ring of four robots, each waiting on the next, locked one mine up for good. Fix: rings rotate together.

## Step 4 (Dec 1): ground control
**Changed:**
- a maximum unsupported span from mine case histories (1.75 m in weak rock, 3 m in vein, 5 m in host);
- drift-and-fill: cemented paste in primary drifts, waste rock in captive secondary drifts, with haul-out as the comparison.

**Learned** (9 mines × 7 days):
- Fill lifts extraction where the swarm worked from 92% to 97%.
- **A wrong prediction.** We expected no-fill to fall toward room-and-pillar's 60–75%. It lost only about 5%, because a 2 m vein mostly fits inside the span limit.
- **Fill's bigger payoff was haulage.** Waste kept underground skips the 200 m round trip to the surface: about 20% more oxide with waste fill.
- **Whole-slice extraction (20–99%) was limited by exploration, not ground control.** Veins behind metres of hard rock were never found.

## Step 5 (Dec 1): sensing and grade control
**Changed:**
- XRF reads only exposed faces.
- Scouts carry a gamma counter (thorium as a proxy for REE) and drill 4 m probe holes.
- Haulers carry bucket XRF.
- Every dug cell gets a lab assay, returned 36 h later.
- All of it is fused in one GP, each reading weighted by its own noise.
- Lab results calibrate each robot's XRF.
- Ore and waste are routed on *measured* grade and scored against the truth.

**Learned** (9 mines × 7 days):
- **Probe holes solved exploration.** The slice's ore mined:
  - 97% with probes;
  - 76% with the old idealised sensing;
  - 69% without probes.
- **Calibration with lab results** (a soft-sensor bias update):
  - takes out-of-the-box XRF from 25% error to 7% by day 1.5 and 2% by day 7;
  - cuts ore lost to waste from 10% to 7%.
- **Lab results arrive too late to route the rock they came from.** Their value is calibration and the map for the rock next door. Real mines work the same way: route on fast sensors, calibrate and reconcile with the lab.
- **Grade control:**
  - 2–3% of loads misrouted, about 7% ore loss, 4–5% waste in plant feed;
  - misrouting is below the real 5–15% because a 0.5 m cell is far more selective than a truck.

## Step 6 (Dec 1): radio along the tunnels
**Changed:**
- Every beacon link (read, write, gossip, relay) now passes a decibel link budget built from NIOSH mine-tunnel measurements: about 17 m down a clear drift, round a corner only near the bend, never through 1 m of rock.
- Robots drop the next beacon while they can still hear the chain, as DARPA SubT teams learned to.
- Each beacon knows whether it has a route to the portal, so backfill that cuts the chain gets repaired by the next robot through.
- New KPIs: time in contact with the portal, blackouts, beacons used.

**Learned** (20 mines × 7 days):
- **The old beacon rule was physically wrong about half the time.** 54% of its links went through rock. Judged by real radio, robots would have been out of contact about 30% of the time.
- **With the new rule, robots stay in contact 99.7% of the time,** for about 50% more beacons (36 vs 23 after a week).
- **Weaker radio costs beacons, not contact.** The network repaired itself into 80 beacons and kept 99% contact.
- **A false alarm, caught by a control.**
  - At first, output looked 7% lower with realistic radio (worse on 7 of 9 mines).
  - On 20 mines the median mine was unchanged. A control run that changed only the pheromone rule showed the same kind of big swings, on different mines.
  - The real finding: a few mines are fragile. Small changes in early coordination can delay reaching the ore by days. That's a robustness question for step 7, not a radio effect.

## Step 7 (Dec 2–10): the map at the portal, the fleet mix, every rule re-checked
**Changed:**
- The fused map lives at the portal. Readings travel over the beacon mesh, and the map travels back. A robot out of contact keeps its readings and works from the last map it received.
- Trail smell only ranks faces the map already rates worth digging. It can no longer open a face on its own.
- New method: every setup runs on the same 20 mines for 7 days and is compared mine by mine (Wilcoxon signed-rank). New KPI: days until 80% of the slice's ore metal reaches the plant.

**Learned** (20 mines × 7 days, 18 setups):
- **Haulers are the lever.**
  - With 2 haulers, oxide falls by a fifth and the slice never gets 80% mined within the week.
  - Each hauler up to 6 makes the slice faster; 6 are 0.75 days faster than 4 for the same robot-days.
  - Past 6 the gain is small. (We first wrote that traffic takes over. [Step 16](scale_sheet.md#did-the-clock-bug-change-what-we-had-published) found that much of the waiting was a simulator bug.)
- **The charger stopped being the bottleneck.** A second bay changed nothing. In the classic model the charger queue was the headline; tethered diggers removed it.
- **A rule that worked on soft rock broke on hard rock.** Under the old smell rule, trails could pull a digger onto a waste face beside a busy haul drift. That cost a minute in the classic model and hours on the realistic one. Fixing it the way ants do it (follow the trail *to* the food) recovered 8% of the oxide and brought 80% forward by 1.25 days.
- **Two favourite results stopped paying.**
  - Pheromones off scored the same as the fixed rule (p = 0.73): with probe holes, lab assays and the map at the portal, trails add little.
  - Plant feedback off scored the same too (p = 0.12), because the fleet mines nearly everything within the week, so the feedback only changes the order.
  - We expected both to matter. Writing the prediction down first is what made this visible.
- **Sharing via the portal cost nothing** against instant sharing (identical on 12 of 20 mines).
- **Power:** all-battery diggers produce 78% less, and 2030 packs 64% less. The tethers stay.
- **About 1 mine in 7 is fragile.** The swarm stalls for days because it hasn't found part of the vein, and which mines stall shifts with small rule changes.

## Step 8 (Dec 2–10): honest exploration
**Changed** (all off by default, so the step 7 world is unchanged):
- Rough geology:
  - barren stretches (25% of each vein);
  - pinch and swell;
  - cell-to-cell grade scatter (nugget);
  - two faults per slice that shift the veins 1–3 m;
  - no vein guaranteed near the portal.
- Probe chips read by pXRF, with each scout's analyser off by its own factor and never corrected. Or chips sent to the lab, 36 h.
- Optional surface drill holes every 15 m along the veins' mapped (pre-fault) trace.
- New KPIs: probe metres and waste tonnes per tonne of ore, and days until the first 10% of the metal arrives (how long the swarm searches).

**Learned** (20 mines × 14 days, 12 setups):
- **Honest geology is the biggest cost.**
  - A slice holds 28% less ore.
  - The first 10% takes about twice as long.
  - 80% arrives at 6.5 days instead of 4.9.
  - Waste per tonne of ore rises from 2.4 t to about 4 t.
  - The bottleneck moved again, to finding the vein.
- **Probe holes buy time, not metal.** Without them, 80% takes 9.1 days, but by day 14 the swarm has dug its way to the vein anyway. Surface holes every 15 m save another 0.9 days.
- **Noisy field assays are fine; slow ones cost time.** pXRF costs under 1% against perfect readings. Lab-only assays delay the start by 0.75 days and make the swarm drill 25% more while it waits.
- **4 m probe holes stay the default.** 2 m holes cost about half a day per slice. That is a design trade for a smaller robot drill, not a deal-breaker.
- **Scouting capacity isn't the constraint.** One scout matched two on both worlds, and a third added nothing. The default keeps two for redundancy, because the model has no breakdowns.
- **A bias in the map, found by asking why it read low.**
  - With error proportional to the reading, a low reading looked precise and outvoted a high one.
  - Giving every reading's error a floor finds more of the vein (93% vs 90%) and more oxide on 15 of 20 mines (p = 0.017).
  - It's the one step 8 change that clearly pays, and the candidate default for the next re-baseline.

## Step 9 (Dec 16–17): the re-baseline
**Changed:**
- Step 8's honest world became the realistic default: rough geology with no vein placed at the portal, probe chips read by pXRF, and the map-bias fix. Matt chose rough geology as the default; I had suggested keeping it as a stress test.
- The default run went from 7 to 14 days, because rough slices take about twice as long.
- The kind world is kept as `KIND_WORLD`. The scripts for steps 5–8 pin it, so their published numbers still reproduce.
- The new default is exactly step 8's "rough + pXRF + map fix" setup, and its 20 runs came out byte-identical. A free determinism check.
- New method: final oxide saturates in two weeks, so the main paired test is now on days to 80%.

**Learned** (20 mines × 14 days, 18 setups):
- **Exploration lessons got stronger.** Probe holes are worth 2.75 days per slice, and field pXRF beats lab assays by a day. Both are clear on 17–18 of 20 mines. In step 8 they only showed on medians.
- **Fleet lessons got weaker.** A sixth hauler was 0.75 days faster on the kind world and is not clearly faster now. When finding the vein is the limit, extra hands wait. Haulers now only matter on the way down (3 haulers: +0.6 days).
- **Tethers and the smell-rule fix held**, and the fix matters more on rough geology (+1.75 days without it, on 19 of 20 mines).
- **A bug behind the "fragile mines".** Three runs froze for good. Tracing one tick by tick: two tethered diggers met head-on in a one-lane drift, and each one's "blocked" count kept resetting as it replanned, so the squeeze-past rule never fired. Step 7 had blamed fragile mines on undiscovered ore. At least some stalls are this bug instead.
- **The GIF exposed a missing rule.** On seed 42, oxide stops rising by day 5, and the swarm then digs barren drifts for 9 more days. Nothing tells it when exploring stops paying.

## The 3D replay (Dec 19): the run in Godot
**Built:**
- `scripts/export_replay.py` writes one run as a 0.3 MB replay file: robot rows every minute, dig, fill, muck and beacon events, pheromones, radio links, belief maps every hour, and the KPIs.
- A Godot 4 project plays it back:
  - faceted rock carved as the log says;
  - scouts, tethered diggers and haulers modelled in Blender by script;
  - tether cables, beacons with pheromone glow, the radio mesh and probe holes;
  - the belief map and uncertainty fog painted onto the rock;
  - a HUD with timeline, KPIs and fleet list;
  - a chase camera;
  - cosmetic physics: rock chunks, sparks, dust, loading, dumping;
  - synthesized sound and music.
- A scripted 49-second tour (`--reel`) is recorded with Godot's Movie Maker and encoded to MP4 by a small AVFoundation script, so no ffmpeg is needed.

**Learned:**
- **Keep one source of truth.** Because the 3D view only replays the log, its numbers match the Python run exactly (333.17 kg of oxide on seed 42), and none of the visual work can change a result.
- **The data shapes the shots.** Haulers move about 45 m a minute (realistic), so a whole trip takes about a minute of mine time. Watching one needs slow playback and a chase camera.
- **The 3D view shows what charts hide.** Flying over the replay makes the drift-and-fill pattern, the narrow one-lane drifts behind the deadlock bug, and the late barren digging visible at a glance.

**Visual pass (Dec 19, Matt's review: "the rocks all look the same... like Play-Doh", "the robots feel a little big in the tunnels"):**
- **Rock.** Rock-type colours now blend naturally instead of in 0.5 m squares. Grain, fractures (denser in weak rock), cutter grooves, damp walls, a wet drift floor, packed-stone backfill, loose gravel along the walls, and muck piles built from stones.
- **Rock physics tied to rock strength.** Crumbly rock breaks into many small pieces with a gravel spill; hard rock breaks into a few blocks and throws more sparks.
- **Robots.** New original designs in an industrial sci-fi style (armoured plates, gunmetal with safety yellow, hazard chevrons, light bars, status strips), plus a `--showroom` "meet the fleet" still.
- **Why the robots looked big.** They were already about right (0.31–0.37 m wide in a 0.5 m drift). The rock shader was pushing each wall up to 8 cm into the drift, narrowing it to about 0.34 m, and the slab was 0.85 m tall instead of the 0.7 m drift height. Walls now only break back into the rock, and the slab matches the drift.
- **A mismatch only the 3D model showed.** The hauler's bucket held about 0.016 t of broken rock, a sixth of the simulation's 0.1 t haul. The new ore hold takes about 0.085 t heaped.

**Second visual pass (Dec 19, Matt's review: the backfill "sticks out", rubble "floats" toward the entrance, rock "looks so flat from above", sharp rectangular edges, a plain entrance):**
- **Floating rubble was a bug.** When a hauler loaded, each rock chunk was steered toward the hauler's bucket, and the code re-read the bucket's position every frame. A hauler covers about 45 m per mine-minute, so at normal replay speed the chunks chased it down the drift toward the portal. Chunks now arc to a fixed point beside the pile, and only if the hauler is actually there. A second, similar bug showed when the replay sped up: dumping at the portal threw stones from wherever the hauler was drawn, which at 75 min/s could be metres up the drift, so stones flew down the drift into the hopper. Stones now tip from the bucket only when it is beside the hopper; otherwise they drop straight into it. The hopper now also swallows dumped stones on a short real-time clock (about 1.3 s) and keeps at most 30. The old 2.5 s timer let hundreds of stones heap up in the hopper at 60 min/s, which cut the frame rate to about 40 fps.
- **Backfill rebuilt.** The fill now shares the rock's mesh and wall function, so it meets the broken walls exactly (the old boxes left dark slits). It sits at 60% of drift height. Waste rock is loose angular rubble with stones on top that slumps toward open drifts; paste is flat fill behind a hazard-striped bulkhead. Rock walls next to filled drifts also stay broken back now, instead of snapping straight when a drift is filled.
- **Rock.** Corners are rounded, from a smooth "openness" field between cells instead of the 0.5 m grid. The top has a soft lip, an irregular three-scale crack network (it replaced straight joint sets, which looked like cross-hatching from above), veinlets and block-to-block tone. Two patterns were drawing contour-like rings because their scale varied with rock strength; both now use a constant scale.
- **Entrance and robots.** The entrance got hazard curbs, steel arch sets, lamps, a vent duct, a portal headwall and painted yard lines. The robots moved to a gunmetal, hazard-trim and brass palette.

## Step 11: take away the GPS and the network

**Built:**
- Robots that drift and correct themselves with a Kalman filter, from beacons, from lidar or from both (`sim/localization.py`).
- Robots with no network: each has its own map and hears only who is in radio reach (`sim/knowledge.py`).
- A robot inspector in the 3D view: why this rock, where it thinks it is, who it can hear, and its own map.

**Learned** (20 mines, 14 days; [full table](scale_sheet.md#step-11-no-gps-no-network-what-each-one-costs)):
- **No GPS and no network cost about 2% of the oxide,** if the robots fuse lidar with beacons. With beacons alone the loss is 10–34%.
- **A smaller error isn't always a useful one.** On rough ground beacons cut the position error to a quarter and the oxide didn't improve, because 1.2 m is still two cells out.
- **Pheromones didn't pay even without a network.** We had expected that to be their moment.

From single mines and short checks along the way:
- **Lidar beats beacons here,** by about ten to one on rough ground, and beacons add little on top. We expected the pair to beat either alone. In short, twisty drifts there is nearly always a corner in view, so lidar's blind spot rarely bites.
- **Check the confidence, not just the error.** The first lidar filter was accurate and still wrong about itself: 75% of true positions fell inside its 95% ellipse.
- **Looking at the robots finds things.** The inspector showed both diggers idle on day 4. The cause was haulage: after a digging burst all four haulers ran flat out for a day while the muck backed up.

**Third visual pass (Dec 25, Matt's review: the slab "just kind of appears", the block looks "like a marble countertop", the robots "a little cartoony"):** pieces of a broken slab now wear exactly the wall's surface, so nothing changes at the moment of the break; the mine is a thick torn block of jointed rock instead of a neat tray; robots carry chipped paint, rust and dust; headlamps cast beams and shadows.

## Steps 12 to 14: stop digging what doesn't pay

- **The bet** (step 12) weighs expected ore against the waste on the way before every search drive: about a quarter less waste for the same metal, on all 20 mines ([results](scale_sheet.md#step-12-is-it-worth-digging-any-further)).
- **A crew on the same rock** (step 13) replaced a formula, and showed that a 0.5 m opening could need about a fifth of a crew's waste. The swarm was nowhere near it even with a perfect map, which exposed an old look-ahead rule shaving barren rock along the vein ([results](scale_sheet.md#step-13-a-crewed-mine-on-the-same-rock)).
- **Longer probe holes** (step 14) cut waste by about another fifth, and exposed a swarm that gave up too easily: three runs quit after one barren patch. Counting neighbouring barren cells as repeats, not fresh evidence, fixed all three at almost no cost ([results](scale_sheet.md#step-14-find-the-vein-with-drills-not-tunnels)).
- **Half the robots die on day 3 and nobody comes** (step 15). The typical mine still got 99% of its oxide by day 14, with or without GPS and a network; about 1 run in 15 lost over a quarter. Towing wrecks aside like ants, and keeping scouts charged, each looked promising on a few mines and made no measurable difference on 20. The traces then turned up a price on walking left over from robots 90 times slower. Charging by the minute cut the last scout's idle time from 60% to about a third and typically saved about 10 hours, for the same output by day 14 ([results](scale_sheet.md#step-15-half-the-robots-die-and-nobody-comes)).
- **A small pilot pointed the wrong way.** On three mines over 5 days, waiting for drill holes looked harmful. On 20 mines over 14 days it helped.

## Steps 16 to 18 (Jan 1): a real colony, and who should be in charge

**Built:** a mine four times the area for up to 32 robots, a central controller to compare the swarm with, radio jamming, and two crowd rules borrowed from ants.

- **A bigger colony digs more, but each robot does less** (step 16). Going from 8 to 32 robots on the same mine raised the oxide from 488 kg to 804 kg in 7 days, and cut it from 61 kg to 25 kg per robot ([results](scale_sheet.md#step-16-a-real-colony-8-to-32-robots-on-a-bigger-mine)).
- **One controller against nobody in charge** (step 17). With a working radio there's no clear winner. With the radio jammed throughout, the swarm digs out 29% more metal, because the controller's robots keep driving back for orders. Eight mines only hinted at that, so we wrote down a prediction and ran 16 new ones: the swarm led on 13 ([results](scale_sheet.md#step-17-one-controller-or-nobody-in-charge)).
- **An ant rule that pays** (step 18). Haulers that leave a pile alone when another is already on its way dig out 16% more metal between them, on 15 of 16 mines. We had predicted a gain too small to notice. It only pays when every robot can hear the others: with no network it clears the traffic but digs out no more metal, and with 8 robots there is no crowd to avoid ([results](scale_sheet.md#step-18-what-the-ants-crowd-rules-are-worth)).
- **An old bug, and an explanation that fell with it.** When every robot was stuck for an instant, the simulator skipped the rest of that minute. Fixing it changed none of the published comparisons on 20 mines. It did show that traffic isn't what stops a seventh and eighth hauler from helping, as we had claimed.

## Lessons that held across steps
- **The bottleneck keeps moving.** It went from the charger (classic), to haulage (steps 3–4 and 7), to exploration (step 4), which probe holes then fixed (step 5), and back to exploration once the geology got honest (step 8). On the honest default (step 9), adding haulers no longer clearly helps. Each fix exposes the next constraint, as in any plant.
- **Write the prediction down first.** Backfill, power mode and the value of lab assays all came out differently from what we expected. The model is useful because it can say "no".
- **Realism mostly changed where the time goes, not the swarm's logic.** The ant rules, GP map and UCB scoring survived every step. What changed was what they had to work with.
- **Check a surprising difference with more mines and a control before believing it.** Mine-to-mine variation is large, and a few mines are fragile. Step 6's apparent 7% loss disappeared on closer inspection.
- **A favourite mechanism can stop paying as the model gets real.** Pheromones and plant feedback both mattered in the toy model and not in the realistic one. Saying so is part of the result.
- **One fixed baseline.** Because the classic preset never changes, every step is a clean before/after.
- **When the baseline changes, re-check the lessons.** Step 9 kept some (tethers, the smell rule), strengthened some (probes, fast assays) and weakened one (more haulers).
- **A stall that never ends is a bug until proven otherwise.** "Fragile mines" read as a geology story for a week; one tick-by-tick trace showed a deadlock.
