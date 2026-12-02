# Scale sheet: where the realistic numbers come from

The simulation has two presets:
- **Classic**, `SimConfig()`: the original illustrative model. It reproduces every published result exactly.
- **Realistic**, `SimConfig.realistic()`: physical scale, energy, timing and sensing tied to real machines and practice.

Both presets are illustrative. The realistic one is just traceable: every value below cites a source or is flagged as an estimate.

**Flags:**
- **Measured:** field, lab, survey or handbook data.
- **Vendor:** a manufacturer specification or claim.
- **Estimate:** our own extrapolation or judgement (most robot-scale values are this).

**The robot is a research concept.** No commercial machine below about 1.1 m wide hauls rock. The realistic preset scales a ~0.5 m "micro-miner" down from the smallest real machines, in the line of EU research robots such as ROBOMINERS.

The realism pass is being built in steps. This sheet grows with each step.

## Step 1: robot scale, travel, payload, charging

| Parameter | Classic | Realistic | Basis | Flag |
|---|---|---|---|---|
| Cell (plan × drift height) | 0.5 m × 0.5 m × 0.7 m, 0.5 t | same size, **0.47 t** | 0.175 m³ at 2.7 t/m³ (density assumed) | Estimate |
| Payload per trip | 4 cells (~1.9 t) | **0.1 t** (0.05–0.15) | Payload is 27–34% of empty mass for small loaders. The smallest real loaders are 1.1 m wide and carry 1.0–1.3 t ([Aramine L140B](https://aramine.com/wp-content/uploads/2024/10/ARAMINE_L140B_102024_SPEC_EN.pdf), [Sandvik LH201](https://geotechpedia.com/Equipment/Show/603/LH-201-Underground-Loader-)). Scaled to a ~0.3 t robot. | Estimate (anchors Vendor) |
| Travel speed | 1 cell per minute (0.008 m/s) | **0.75 m/s** (90 cells per minute) | 0.5–1 m/s loaded. ANYmal is recommended at 0.5 m/s ([ANYbotics](https://www.anybotics.com/anymal-x-technical-specifications.pdf)); the L140B averages ~5 km/h on its duty cycle. | Estimate (anchors Vendor) |
| Travel energy | 32 Wh/m | **0.2 Wh/m** (0.1–0.3) | The traction floor is ~0.08 Wh per tonne-metre ([Freire et al. 2023](https://mdpi.com/1996-1073/16/11/4399)). The L140B's all-in cycle is ~4.6 Wh/m at 4.7 t. | Estimate |
| Haul to the surface dump | none (dump at the slice edge) | **100 m each way off-map** (~4 min round trip, 40 Wh) | Matches the L140B 100 m duty example. 50–300 m is plausible. | Estimate |
| Battery pack | 4 kWh | 4 kWh (2–5) | Suits a ~300 kg robot at ~90 Wh/kg whole-pack, battery ~15% of mass. Mining packs run 40–90 Wh/kg; a light robot pack ~170 Wh/kg ([Sandvik LH518iB](https://www.mining.sandvik/siteassets/product-documents/loaders/battery-electric-loaders/lh518ib-specification-sheet-english.pdf), [ANYbotics](https://www.anybotics.com/anymal-technical-specifications.pdf)) | Estimate (anchors Vendor) |
| Charge rate | 2.1C (8.4 kW, ~30 min) | **0.75C** (3 kW) | Mining manufacturers charge at 0.5–1C, 70–120 min for a full charge ([Sandvik LH518iB](https://www.mining.sandvik/siteassets/product-documents/loaders/battery-electric-loaders/lh518ib-specification-sheet-english.pdf)) | Vendor |
| Charge target | 98% | **90%** | The slow top-up above ~90% is usually skipped in fleet operation | Estimate |

**What this step changes in the model:**
- **Muck piles.** A dug cell becomes a pile of broken rock. A robot carries 0.1 t per trip, so it makes about five trips to clear one cell.
- **Travel and charging.** Travel inside the 30 m slice is now almost free. Hauling (including the surface leg) and charging dominate the fleet's time.

Rock breaking is still the classic placeholder in step 1: 2 minutes and 0.12 kWh per cell. Step 2 makes it realistic.

## Step 2: rock strength, a third hidden field

A small robot can't push hard against the rock, so breaking it is slow and energy-hungry. Industry uses the rate rule **rate = power × duty ÷ specific energy** ([Rostami form](https://dergipark.org.tr/en/download/article-file/408849)).

**Anchors for that rule:**
- Large hard-rock TBMs average ~13–18 kWh/m³ ([Aydin et al. 2025](https://cris.unibo.it/bitstream/11585/1030892/1/2025_Aydin_Tinti_Boldini.pdf); search-snippet figure).
- Percussive tools average ~111 kWh/m³ ([Zhang & Ouchterlony](https://link.springer.com/article/10.1007/s00603-021-02687-6)).
- The 30 kW ROBOMINERS research robot broke ~0.2 m³/h of 30 MPa concrete (~150 kWh/m³). It couldn't cut rock above ~40 MPa ([BHM 2024](https://link.springer.com/article/10.1007/s00501-024-01445-9)).
- Hydraulic hammers only work well below ~100 MPa ([Ozyurt 2025](https://www.mdpi.com/2076-3417/15/20/11257)).

**Rock classes.** The one REE deposit with published geomechanics, the Fen carbonatite, is competent overall. Its weak zones come from brecciation and alteration ([WMC proceedings](https://iimp.org.pe/WMC/actas/Track-6-Mining-Engineering-and-Mine-Planning/44/)).

| Rock class | Strength (UCS) | Minutes per cell (range) | kWh per cell (range) | Flag |
|---|---|---|---|---|
| Weak altered vein margin | <50 MPa (default 35) | 3 (1–5) | 0.75 (0.25–1.3) | Estimate |
| Jointed vein | 50–150 MPa (default 100) | 20 (10–50) | 5 (2.6–13) | Estimate |
| Massive host | 150–200+ MPa (default 165) | 120 (60–210) | 8.75 (5–17.5) | Estimate |
| Above ~200 MPa | — | can't be cut | — | Estimate |

**How it works in the model:**
- **The field.**
  - Strength is set by distance from each vein's centre line. Within 1.5 cells is vein rock, 1.5–3.5 cells is the weak altered margin, and beyond that is host rock.
  - Smooth log-normal variation is added (σ = 0.2, patches of about 3 cells).
  - With these defaults, about 16% of the seed-42 map is too strong to cut.
- **Separate random stream:** the field uses its own random stream, so a given seed gives the same veins and grades in both presets.
- **Dig time and energy:** these follow a log-linear curve through the anchors above.
- **Partial cuts:** if a robot has to leave mid-cut (to charge), the work done stays in the rock.
- **Learning hardness:**
  - Robots can't see strength ahead of time. They learn it from how long each cut took, as measurement-while-drilling does.
  - Each measurement feeds a third Gaussian-process map. Until measured, rock is assumed to be as hard as the host.
  - A cell that turns out to be uncuttable is marked and avoided.
- **Face choice:** each expected minute of breaking costs 0.003 (in % TREO units). Robots therefore follow the soft vein margins and avoid host rock unless the grade justifies it.

## Step 3: roles and power (tethered diggers vs battery)

**Why the hybrid is the default:**
- A 4 kWh pack can't break even one cell of vein rock (~5 kWh), so battery-only digging spends most of its time charging.
- Industry splits the work the same way:
  - The Resemin Troidon jumbo trams on battery and plugs into mine power to drill ([International Mining 2023](https://aramine.com/wp-content/uploads/2023/07/NARROW-VEIN-LOW-PROFILE-MINING2.pdf)).
  - Sandvik's LH514BE pairs a cable reel with a battery for relocation ([International Mining](https://im-mining.com/?p=80653)).

| Parameter | Realistic | Basis | Flag |
|---|---|---|---|
| Fleet (8 robots) | 2 scouts, 2 diggers, 4 haulers | ~1.5 haulers per digger in vein rock (scale-sheet estimate), plus scouts' muck | Estimate |
| Power mode | **hybrid**: tethered diggers; battery haulers and scouts | industry precedents above | Measured (practice) |
| Tether reach | 150 m of path from the portal | 280–330 m reels on large loaders ([Sandvik LH514iE](https://www.mining.sandvik/siteassets/product-documents/loaders/electric-loaders/lh514ie-specification-sheet-pdf.pdf)); 100–300 m for a small robot | Vendor / Estimate |
| Tethered machines per area | keep ≥ 3 m (6 cells) apart | In practice only one tethered machine works in an area, to avoid tangled or run-over cables ([Paraszczak et al. 2014](https://repqj.com/index.php/repqj/article/view/2302)) | Measured (practice) |
| Cable re-routing | 10 min for a move longer than 5 m | — | Estimate |
| Muck left at the face | ≤ 1 t (~2 cells); beyond that, the digger waits for haulage | — | Estimate |
| "Battery 2030" | +25% energy at the same mass, 1C charging | Best LFP cells: 230 → ~245 Wh/kg by 2030 ([BatteryDesign.net](https://www.batterydesign.net/cell-energy-density-roadmap-2035/)). Solid-state stays low-volume into the early 2030s ([IEA](https://www.iea.org/reports/global-ev-outlook-2025/electric-vehicle-batteries)) | Estimate (projection) |

**How the roles behave:**
- **Diggers** break rock and push the muck back behind them. They choose faces like foragers (low-κ UCB), avoiding rock the swarm believes is hard.
  - When nothing is known to be worth mining, a digger doesn't wait to be recruited. It drives a development drift toward the best prospect, using the scouts' exploration score, the way a mine develops toward a target.
  - Added in step 4. Without this, the diggers sat idle on any mine whose vein isn't right by the portal: 85–100% idle on seeds 1–4.
  - **Pull system:** development pauses while more than **3 t** of broken rock is waiting for haulage, and the digger parks at the portal, out of the haulers' way. Ore faces are always mined.
    - In weak rock a tethered digger breaks rock about 6× faster than four haulers can move it.
    - Uncapped, the diggers left 70–90 t in piles after 7 days, so most of what they broke never reached the plant.
    - This is a work-in-progress cap, the same idea as a kanban limit on a production line. Estimate.
- **Haulers** take muck from any pile, with priority for piles that are holding a digger up. They reserve what they're coming for, so two haulers don't chase the same load. Each trip includes the 100 m surface leg.
- **Scouts** are battery-powered light diggers. They explore (high-κ UCB) and leave their muck for the haulers.

**Traffic in the two-lane access drift.** Robots wait, squeeze past one robot coming the other way, or re-plan. A ring of three or more robots, each waiting on the next, never clears that way. So in the realistic preset they all step at once, each into the cell the next one is leaving. This was added in step 4, after seed 3 locked up for good at about tick 250.

**No all-tethered mode.** In practice only one tethered machine works per area, and coordinated multi-tether robots have only been shown with 3 machines in hardware ([Cao et al. 2023](https://arxiv.org/abs/2305.00271)). So an all-tethered swarm isn't credible. The switch compares hybrid, all-battery and all-battery-2030.

## Step 4: ground control (span limit and backfill)

**Why drift-and-fill:**
- Drift-and-fill is a real member of the cut-and-fill family, used when the ground is too weak for one full-width cut.
- Cluff Lake, a uranium vein mine, capped openings at 2.5 m and took wider ore by drift-and-fill ([Hall 1987](https://www.curlymike.com.au/wp-content/uploads/2021/10/Mining-of-Narrow-Steeply-Dipping-Veins.pdf)).
- The sequence: mine primary drifts, fill them with cemented fill, then mine secondary drifts beside the cured fill ([MDPI 2025](https://www.mdpi.com/2076-3417/15/8/4487)).
- Honest caveat: in strong rock a real mine would take a 2 m vein in one cut. The swarm's side-by-side drifts are justified by the weak altered margins and the span limit.

| Parameter | Realistic | Basis | Flag |
|---|---|---|---|
| Span measure | the widest **open square** of roof (an all-open k × k block of cells) | UBC/NIOSH define span as the largest circle that fits in the exposed roof ([Brady, Martin & Pakalnis](https://stacks.cdc.gov/view/cdc/8692/cdc_8692_DS1.pdf)). A square is exact for straight drifts and slightly generous for diagonal ones. | Estimate (method) |
| Max span, weak altered margin (35 MPa) | **1.75 m** (3 cells) | At RMR 30 a 1.8 m roof stood and a 3.0 m roof caved ([Brady, Martin & Pakalnis](https://stacks.cdc.gov/view/cdc/8692/cdc_8692_DS1.pdf)) | Measured (case histories) |
| Max span, jointed vein (100 MPa) | **3.0 m** (6 cells) | At RMR 50–55, spans of 3.0–3.8 m stood (same source) | Measured (case histories) |
| Max span, massive host (165 MPa) | **5.0 m** (10 cells) | Above the case-history range | Estimate |
| Which rock sets the limit | the weakest cell under the roof; strength is log-linear between anchors | Exposed rock is mapped as it is uncovered (standard face mapping) | Estimate |
| Backfill modes | **cemented_waste** (default), waste, none | Default = cemented paste in primary voids, waste rock in captive secondary voids. "None" hauls all waste out and leaves voids open | Measured (practice) |
| Loose waste fill as a wall | **never** exposed | Uncemented fill can't stand as a free face; practice confines it to enclosed secondary stopes ([Lee & Gu, ACG](https://papers.acg.uwa.edu.au/d/1752_37_Lee/37_Lee.pdf)) | Measured (practice) |
| Cemented fill cure before exposure | **3 days** (1–7) | Large stopes usually wait ≥ 28 days, with field cases from ~14 to > 28 days ([Veenstra 2015](https://papers.acg.uwa.edu.au/d/1504_25_Veenstra/25_Veenstra.pdf)). High-binder plugs cure 3–7 days ([Grabinsky 2023](https://papers.acg.uwa.edu.au/d/2355_19_Grabinsky/19_Grabinsky.pdf)). Required fill strength grows with exposed height ([Mitchell et al. 1982, via Li & Aubertin 2014](https://publications.polymtl.ca/5004/1/2014_Li_Improved_method_assess_required_strength.pdf)), and ours is only 0.7 m, so a short cure is plausible | Estimate (scaled) |
| Binder in paste | **5%** (3–7%) | [Yowa 2020 (JCU)](https://researchonline.jcu.edu.au/68913/1/JCU_68913_Yowa_2020_thesis.pdf); [Sivakugan et al.](https://link.springer.com/content/pdf/10.1007/s40891-015-0020-8.pdf) give 3–6% | Measured |
| Fill cost context | 10–20% of mining cost; cement ≈ 75% of the fill bill | [Penn State MNG230](https://courses.ems.psu.edu/mng230/book/export/html/907); [ACG 2026](https://acg.uwa.edu.au/2026/05/01/paste-article-by-teresa-bellver-baca-and-ignacio-aguilar-sanchez-sika/) | Measured (reported only; no $ in the sim yet) |
| Placed fill per void | 0.7 t of fill per t of rock removed (0.33 t per cell) | Placed rockfill is looser than solid rock | Estimate |
| Paste line | one line from a surface plant; 30 min to barricade, pour and flush one cell | — | Estimate |
| Dilution from cemented fill beside a cut | 5% of that cell's tonnes | Fill dilution is 5–15% when fill is exposed; paste is at the low end | Estimate |
| When a void is filled | unused for 2 h, no face beside it that anyone still wants (ore to mine now, or a prospect to develop toward), and sealing it can't cut the tunnel network in two | Without the "prospect" test, half-driven development drifts were buried (seed 7 stalled at 27% extraction) | Estimate (model rule) |

**Extraction benchmarks** ([Int. J. Mining review 2021](https://www.tandfonline.com/doi/full/10.1080/17480930.2021.1949878)):
- cut-and-fill (incl. drift-and-fill): 90–95%
- shrinkage: ~85%
- room-and-pillar (NIOSH): 60–75%

**How it works in the model:**
- **Span check.** Before any dig, the swarm checks whether that cell would complete an open square wider than the weakest rock in it can hold. If so, the face is off limits. A robot already on its way re-checks before cutting.
- **Filling a void, step by step:**
  1. A worked-out void is barricaded. Haulers stop driving through it, and the tunnel network is guaranteed to stay connected.
  2. If the swarm believes ore is still beside it, the void is a **primary**. It waits for the paste line, then cures for 3 days. After that, the ore beside it can be mined as a secondary drift.
  3. Otherwise the void is a **captive secondary**. Haulers carrying a load the assay calls waste tip it in, instead of making the 200 m round trip to the surface.
- **Mode differences:**
  - **Waste-only:** primaries are left open, because filling them with loose rock would bury the ore beside them.
  - **None:** every void stays open, so the span limit eventually leaves ore in pillars.
- **New outputs** (under `ground_control` in the summary):
  - extraction (whole slice, and within 1 m of the workings)
  - ore still in the walls, split by why: span-limited, beside curing fill, sealed behind fill, or simply not mined yet
  - widest open span
  - plant-feed dilution
  - waste hauled vs. backfilled
  - paste and binder tonnes
  - fill dilution

**What it showed** (9 mines × 3 modes × 7 days, from `venv/bin/python scripts/ground_control.py`, medians):

| | Haul out, no fill | Waste fill only | Cemented + waste fill |
|---|---|---|---|
| Ore mined where the swarm worked | 92% | 97% | 97% |
| Ore left in the walls by the span limit (cells, all 9 mines) | 129 | 13 | 2 (+24 waiting for paste to cure) |
| Oxide recovered | 466 kg | 558 kg | 478 kg |
| Waste hauled to the surface | 175 t | 128 t | 132 t |
| Waste kept underground as fill | 0 | 50 t | 48 t + 4 t paste |

- **Fill lifts extraction from about 92% to about 97%,** which is in or above the cut-and-fill band. Without fill the loss is only about 5%, not the room-and-pillar 60–75%. A ~2 m vein mostly fits inside the span limit, so ore is left behind only where it widens into the weak margin. Room-and-pillar's band comes from flat, wide orebodies, so it isn't the right comparison here.
- **Backfill's bigger effect is on haulage.** Waste that goes back underground skips the 200 m surface round trip, and haulers are the bottleneck. Oxide rises about 20% with waste fill, and both fill modes beat haul-out on 8 of 9 mines.
- **Cemented paste is a small, slow lever at this scale:** about 10–16 cells per mine. Its ore only becomes minable after the 3-day cure. Over 7 days it beat waste-only on just 3 of 9 mines. Mine-to-mine noise is large, mostly from exploration.
- **Whole-slice extraction (20–99%) is set by exploration, not ground control.** On 5 of 9 mines some veins are never reached in 7 days. They sit behind metres of hard host rock, and the swarm's sensing reaches only about 1 m. Step 5 (probe drilling, gamma) addresses this.
- **Dilution of plant feed is 1–3%,** below the 5–15% benchmark, because assays are still perfect. Step 5 adds real grade-control error.

## Step 5: sensing and grade control

No real sensor reads grade through a metre of rock. The classic model let every robot read 1 m (2 cells) into the rock and assayed each dug cell perfectly and instantly. The realistic preset replaces that with what small robots could actually carry. All of it is fused into the same Gaussian-process map, with each reading weighted by its own uncertainty.

| Instrument | Who carries it | What it sees | Error | Basis | Flag |
|---|---|---|---|---|---|
| XRF | diggers, scouts | only the exposed rock face beside the robot (micrometres deep); each robot reads a face once | **22%** relative; robot offset SD 0.08 (log); reads 7% low (moisture, dust); below 0.05% TREO = "not detected" | Surface-only ([RSC AMC](https://www.rsc.org/images/portable-x-ray-fluorescence-analysis-technical-brief-41_tcm18-214830.pdf)). Mineral patchiness dominates on unprepared rock ([Ross et al. 2014](https://inrs.ca/wp-content/uploads/2020/09/ross-et-al-GEEA-pXRF1-2014-web.pdf)). Factory calibration can be more than 50% off ([Gallhofer & Lottermoser 2018](https://doaj.org/article/33b205e6db554ad08086119267d0d190)) | Measured anchors; Estimate (values) |
| Natural gamma (thorium) | scouts | the first layer of wall within **1.25 m**, averaged | counting 5%; a hidden thorium-to-REE ratio field (log-SD 0.5, patches ~7 m) makes it a biased proxy | Th 2.61 MeV line as a monazite proxy ([USGS](https://www.usgs.gov/publications/rare-earth-mineral-potential-southeastern-us-coastal-plain-integrated-geophysical)). ~15 cm of rock gives 95% of the signal ([arXiv 1809.03413](https://arxiv.org/pdf/1809.03413)). Monazite carries ~10× the thorium of bastnäsite ([USGS MYB](https://pubs.usgs.gov/myb/vol1/2019/myb1-2019-thorium.pdf)) | Measured anchors; Estimate (model) |
| Probe hole | scouts (instead of breaking rock) | **4 m** straight into the rock from a face; each 0.5 m interval's cuttings are read, smeared 20/60/20 with its neighbours | 10% (log); drilling rate also reads rock strength | Cuttings smear ([US Patent 9201029](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9201029)). Length: a hand-held jackleg drills to ~6 m with extension rods ([RMT spec](https://www.rminingtools.com/mining-tools/slim-drill/rmt-330-jld-jackleg-drill)); ESA's ExoMars rover drill joins rods to reach 2 m in rock as hard as marble on < 100 W ([ESA](https://www.esa.int/Science_Exploration/Human_and_Robotic_Exploration/Exploration/ExoMars/First_deep_drilling_success_for_ExoMars)). A 0.5 m robot with an 8-rod magazine is the assumed technology step. ~30 min and ~1 kWh per hole, sized like a small rotary-percussive drill. Portable diamond rigs that reach much further are 11–130 kW machines ([Acker Diamond ACE](https://directindustry.com/prod/acker-drill-company/product-59011-1525725.html)) | Estimate (length anchored) |
| Bucket XRF | haulers | the broken rock in the bucket | 20% relative, own offset per hauler | Bucket XRF at Cadia reached R² 0.84 against belt samples ([Minerals 2023](https://www.mdpi.com/2075-163X/13/5/672)) | Estimate |
| Lab assay | every dug cell | the true grade | **7%** relative; result back **36 h** after digging | KGHM face results take 36 h+ ([International Mining](https://im-mining.com/?p=64692)). Grade-control labs aim for ≤ 24 h ([Minerals 2019, sampling in underground grade control](https://www.mdpi.com/2075-163X/9/4/238)) | Measured (turnaround); Estimate (precision) |

**Fusing fast-and-rough with slow-and-precise:**
- Every reading enters the map with its own uncertainty, so one lab result outweighs about ten XRF shots.
- **Calibration:**
  - When a lab result comes back, the swarm compares it with every XRF reading of the same cell and learns each analyser's offset. The hauler's bucket XRF is calibrated the same way, against the lab results for its loads.
  - The learned offsets are Bayesian: a few pairs move them a little, many pairs pin them down.
  - Every past reading is then re-corrected, so the whole map shifts when the swarm learns a robot reads 20% high.
- For rock that doesn't change, this is exactly what a Kalman filter would do one reading at a time. The GP does it in one go, and spreads it to nearby cells.

**Grade control (sorting on measured grade):**
- A hauler's load goes to the plant or to waste/fill on its *measured* grade, never its true grade.
- That measured grade combines what the map believed about the rock when it was dug with the bucket-XRF reading of the load itself.
- Misrouting is then scored against the hidden truth:
  - loads misrouted
  - ore lost to waste (tonnes)
  - waste in plant feed (tonnes)
- Benchmarks:
  - Block kriging misclassifies ~8.5% of blocks ([Queen's](https://geomet.engineering.queensu.ca/wp-content/uploads/2022-05-Ntiri-Grade-Control.pdf)).
  - Bucket XRF at nine copper mines rerouted 5.9% of trucks from ore to waste and 7.2% from waste to ore ([CIM Magazine](https://www.cim.org/industry-partners/spotlights-2024/minesense/), vendor-reported).
- **Caveat:** a 0.5 m cell is far more selective than any real truck or block, so the swarm's numbers flatter it.

**Scouts change job.** On battery, scouts spent most of their time charging and couldn't break hard rock. They now drill probe holes where rock could be ore but the swarm is unsure, which is the only way to see past the face. Comparison switches:
- `scout_probes=False`
- `lab_fusion="map"` (labs feed the map but don't calibrate) or `"off"`
- `xrf_robot_bias_sd=0.3` for out-of-the-box analysers

**What it showed** (9 mines × 7 days, from `venv/bin/python scripts/sensing.py`, medians):

| | Classic sensing | Realistic: probes + labs + calibration | Realistic, no probes |
|---|---|---|---|
| Share of the slice's ore mined | 76% | **97%** | 69% |
| Oxide recovered | 478 kg | **556 kg** | 329 kg |

- **Probe holes are the big win.**
  - A 4 m hole sees further than classic sensing's 1 m, so realistic sensing finds more of the veins than the idealised version did.
  - They fix most of step 4's exploration problem: on 5 mines where classic left a vein unmined, probes found it.
  - They also take the battery scouts out of the charger queue: classic scouts spent 47% of their time queued and 36% charging.
  - Seed 3 is still hard (37%), because its main vein sits behind a band of uncuttable rock.
- **Calibration by lab results** (the fusion idea):
  - With out-of-the-box analysers (offset SD 0.3), the median error is 25%.
  - It falls to 7% within half a day of the first lab results (day 1.5), and to 2% by day 7. Without calibration it stays at 25%.
  - Ore lost to waste falls from 10% to 7%, and the map near the workings is about a third more accurate.
- **Lab results are too late to route the rock they came from.** They arrive 36 h after it was hauled.
  - Their value is keeping the fast sensors honest (calibration) and improving the map for the rock next door.
  - With well-calibrated analysers, routing with or without labs differs only within noise.
  - That is why real mines route on fast sensors and use the lab to calibrate and reconcile.
- **Grade control:**
  - 2–3% of loads misrouted; ~7% of ore-grade tonnes lost to waste; ~4–5% of plant feed is waste.
  - Misrouting is below the real 5–15% because a 0.5 m cell is far more selective than a truck. Ore loss and dilution are closer to real-world levels.

## Step 6: radio along the tunnels

Underground, radio follows the tunnels, not the map. The classic model let a beacon reach anything within a few metres in a straight line, straight through solid rock. Real mine radio behaves like a lossy waveguide: it runs down a straight drift, dies at corners and barely crosses rock. The realistic preset judges every beacon link (read, write, gossip, relay) with a small decibel budget.

| Parameter | Realistic | Basis | Flag |
|---|---|---|---|
| Link budget | **75 dB** (65–85) | BLE: 0 dBm out, −95 dBm sensitivity, −10 dB for small antennas near the floor, ~10 dB fade margin ([Bluetooth SIG](https://www.bluetooth.com/learn-about-bluetooth/key-attributes/range/)) | Estimate (anchors Vendor) |
| Loss over the first metre | **50 dB** (45–55) | 40 dB free space at 2.4 GHz plus a near-zone drop, as NIOSH measured in mine tunnels ([Zhou et al. 2015](https://stacks.cdc.gov/view/cdc/228212)) | Estimate (anchored) |
| Loss along a 0.5 × 0.7 m drift | **1.5 dB/m** (0.7–6) | NIOSH measured 2–12 dB per 100 m in 2–6 m tunnels; the waveguide formula ([Emslie et al. 1973](https://stacks.cdc.gov/view/cdc/9343)) scales that to ~0.7–1.5 dB/m in a 0.5 m drift, more with rough walls | Estimate (scaled from Measured) |
| Loss through rock | **30 dB/m** (8 dry – 170 wet) | ITU-R P.2040 material losses at 2.4 GHz ([ITU-R P.2040-3](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.2040-3-202308-I!!PDF-E.pdf)); a damp hard-rock deposit sits between marble and concrete | Estimate (anchored) |
| What that gives | ~**17 m** down a clear drift; through 0.5 m of rock only over a few metres; through 1 m of rock never; round a 90° corner only within ~1 m of the bend | Measured corners cost 27–58 dB at 2.4 GHz ([Jacksha & Zhou 2016](https://pmc.ncbi.nlm.nih.gov/articles/PMC5472338/)). In the model a corner needs no rule of its own: the straight line between the radios cuts the rock at the inside of the bend | Estimate |
| Beacon spacing | a new beacon when no beacon **with a route to the portal** can be heard within 3 m | 3 m keeps pheromone "smell" continuous (read range 1.5 m, a design choice like a BLE proximity zone) | Estimate (model rule) |
| Drop rule at corners | drop one step back, where the robot could still hear the chain | SubT teams dropped relay radios "just before" losing contact; dropping too late broke their chains ([CERBERUS](https://ar5iv.labs.arxiv.org/html/2201.07067), [ACHORD](https://arxiv.org/pdf/2206.02245), [IEEE Spectrum](https://spectrum.ieee.org/how-teams-are-solving-the-biggest-challenge-at-darpa-subt)) | Measured (practice) |
| Beacon battery | not modelled (lasts the run) | Mine BLE tags last 1–4 years ([Epiroc](https://www.epiroc.com/en/digital-solutions/digital-transformation-zone/how-to-pick-tags-for-mining), vendor) | Vendor |

**How it works in the model:**
- **Links.** `loss = 50 dB + 1.5 dB per metre beyond the first + 30 dB per metre of rock on the straight line`. A link works if the loss is 75 dB or less. Backfill and barricaded voids block like rock.
- **Smell.** A robot smells a beacon only if it can hear it, within 1.5 m. A face is smelled from the tunnel beside it, where the robot would stand, so pheromones no longer leak into a parallel drift through the rock.
- **Gossip.** Beacons share pheromone only with neighbours they can actually hear.
- **Routes.** Each beacon knows whether it has a route to the portal, hop by hop, like a mesh routing table. It updates on every drop or loss, and every 30 minutes.
- **Self-healing.**
  - A robot drops a new beacon whenever no beacon with a route can be heard nearby.
  - So when backfill cuts the chain, the next robot through repairs it.
  - A beacon in a void that gets barricaded is lost with it.
- **The shared map is still ideal.** Every reading still reaches every robot at once. Step 6 measures what that assumes: how often each robot is really in radio contact with the portal, and how long its blackouts last. A robot keeping its own map and syncing only when in contact is the next experiment (backlog: degraded comms).

**What it showed** (7 days, from `venv/bin/python scripts/radio.py`; medians; 20 mines unless noted):

| | Old rule, judged by real radio | Radio along the tunnels | Weaker radio (−10 dB), wet rock (9 mines) | Beacons every 10 m (9 mines) |
|---|---|---|---|---|
| Robot time in contact with the portal | 72% (59–93%) | **99.7%** (worst mine 98.9%) | 99.3% | 99.6% |
| Beacons with a route to the portal | 46% | **99%** | 98% | 99% |
| Beacons in the mine after 7 days | 23 | **36** (42 dropped, 5 lost to fill) | 80 | 30 |
| Longest blackout, per mine | — | **60 min** (worst 120) | 90 min (worst 180) | 60 min (worst 90) |
| Oxide vs the old rule, same mine | — | median 0%, total −7% | median −4% | median −3% |

- **The old rule was wrong about half the time.**
  - 54% of its gossip links ran through rock that no radio could cross.
  - Judged by real radio, fewer than half its beacons could reach the portal, and robots would have been out of contact about 30% of the time.
  - Its pheromone smell also leaked into parallel drifts through the rock.
- **"Drop before you lose it", plus self-repair, keeps robots in contact over 99% of the time.**
  - The cost is about 50% more beacons: 36 instead of 23 after a week, at about 5 beacons per 100 cells dug.
  - Blackouts are short and local. Typically a digger works a face beyond a section that backfill has just cut off, until a passing robot repairs the chain.
  - Contact is checked every 30 minutes, so blackout lengths are coarse.
- **Weaker radio costs beacons, not contact.** With 10 dB less budget and twice the rock loss, the network repairs itself into 80 beacons instead of 36 and keeps 99% contact. Radio quality shows up as a consumables bill.
- **Spacing barely matters.** Allowing 10 m between beacons only cut the count from 36 to 30. In a twisting mine, corners decide where beacons go, not distance.
- **The radio rule doesn't change how much gets mined on a typical mine.**
  - The median mine produced the same oxide either way.
  - 4 of 20 mines reached their ore later and lost 18–45% of a week's oxide; none gained that much. The total is −7%, which is not statistically clear (paired test p ≈ 0.17).
  - A control run (tunnel radio, but pheromone smell computed the old way) also left the median unchanged. It too had big swings, on *different* mines (one lost 66%, another gained 25%).
  - So the swings aren't caused by radio. Some mines are fragile: a small change in early coordination sends development down a slower path.
  - Step 7 should treat ±20% on a single mine as noise, and compare setups on 20 or more mines.
- **The shared map still assumes perfect comms.** At over 99% contact, that is a fair approximation *with* this beacon chain, but not without one: with the old placement judged physically, robots would be out of touch for about 7 hours a day.


## Steps still to come

- **Step 7:** tune the fleet mix, bays and run length; run ~20 mines; regenerate the GIF, charts, README and game; make realistic the default.
