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
| Cemented fill cure before exposure | **3 days** (1–7) | Large stopes usually wait ≥ 28 days, with field cases from ~14 to > 28 days ([Veenstra 2015](https://papers.acg.uwa.edu.au/d/1504_25_Veenstra/25_Veenstra.pdf)). High-binder plugs cure 3–7 days ([Grabinsky 2023](https://papers.acg.uwa.edu.au/d/2355_19_Grabinsky/19_Grabinsky.pdf)). Required fill strength grows with exposed height ([Mitchell et al. 1982, via Li & Aubertin 2014](https://publications.polymtl.ca/5004/1/2014_Li_Improved_method_assess_required_strength.pdf)), and ours is only 0.7 m, so a short cure is plausible. [Lucky Friday](https://www.sec.gov/Archives/edgar/data/719413/000143774922004164/ex_338336.htm) cures one paste-filled cut for about 3 days before mucking the next, though it needs 1.38 MPa (typically 7 days) before anyone works *under* fill | Measured (practice, larger mine) |
| Binder in paste | **5%** (3–7%) | [Yowa 2020 (JCU)](https://researchonline.jcu.edu.au/68913/1/JCU_68913_Yowa_2020_thesis.pdf); [Sivakugan et al.](https://link.springer.com/content/pdf/10.1007/s40891-015-0020-8.pdf) give 3–6% | Measured |
| Fill cost context | 10–20% of mining cost; cement ≈ 75% of the fill bill | [Penn State MNG230](https://courses.ems.psu.edu/mng230/book/export/html/907); [ACG 2026](https://acg.uwa.edu.au/2026/05/01/paste-article-by-teresa-bellver-baca-and-ignacio-aguilar-sanchez-sika/) | Measured (reported only; no $ in the sim yet) |
| Placed fill per void | 0.7 t of fill per t of rock removed (0.33 t per cell) | Placed rockfill is looser than solid rock | Estimate |
| Paste line | one line from a surface plant; 30 min to barricade, pour and flush one cell | — | Estimate |
| Dilution from cemented fill beside a cut | 5% of that cell's tonnes | Fill dilution is 5–15% when fill is exposed; paste is at the low end. [Lucky Friday](https://www.sec.gov/Archives/edgar/data/719413/000143774922004164/ex_338336.htm) uses 5% for cut-and-fill, but that covers wall overbreak too, which we don't model | Estimate (anchored) |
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


## Step 7: the map at the portal, the fleet mix, and every rule re-checked

Step 6 showed the beacon mesh reaches the portal over 99% of the time, but the model still let every robot see a fresh map at every moment. Step 7 makes the data travel the way it would, then sizes the fleet and re-checks every rule on the realistic model.

| Parameter | Realistic | Basis | Flag |
|---|---|---|---|
| Where the map lives | **at the portal**; readings travel over the beacon mesh, the fused map travels back | DARPA SubT teams and mine fleet systems merge maps at a base station; robots carry on alone when they drop out ([CERBERUS](https://ar5iv.labs.arxiv.org/html/2201.07067)) | Measured (practice) |
| Out of contact | readings held on the robot and delivered on reconnect; decisions from the last map received | store-and-forward ("data mule") practice in delay-tolerant networks | Model rule |
| Contact check | every minute | a reading is a few bytes and the map about 10 kB, so bandwidth is never the limit | Estimate |
| Trail smell | ranks faces the map already rates worth digging; can't lift a face over the forager's bar on its own | ants follow a trail to the food rather than harvesting its edges; found by testing (below) | Model rule |
| Experiment design | 20 mines × 7 days per setup, the same mines for every setup; paired comparison per mine (Wilcoxon signed-rank) | step 6 showed ±20% swings on single mines | Method |
| Speed KPI | days until 80% of the slice's ore metal has reached the plant | the fleet mines out most slices within the week, so final output saturates | Method |

**What it showed** (from `venv/bin/python scripts/step7.py --report`; medians over 20 mines; each mine compared with itself under the default):

| Fleet (scouts · diggers · haulers · bays) | Robots | Oxide vs default, median mine | Mines better / worse | p | Days to 80% | Change in days, median mine | Mines < 80% mined | Robot-days per slice |
|---|---|---|---|---|---|---|---|---|
| **Default: 2 · 2 · 4 · 1** | 8 | — | — | — | **4.9** | — | 3 | **39** |
| 2 haulers | 6 | **−21%** | 1 / 19 | < 0.001 | not within the week | +2.5 | 4 | — |
| 3 haulers | 7 | +0.5% | 12 / 8 | 0.90 | 5.6 | +0.6 | 3 | 39 |
| 5 haulers | 9 | +0.3% | 11 / 9 | 0.62 | 4.5 | −0.25 | 1 | 41 |
| 6 haulers | 10 | −0.3% | 9 / 11 | 0.60 | 3.9 | **−0.75** | 2 | 39 |
| 8 haulers | 12 | +0.3% | 13 / 7 | 0.25 | 3.75 | −1.1 | 1 | 45 |
| 1 digger | 7 | −0.6% (−14% in total) | 8 / 12 | 0.18 | 5.1 | +0.1 | **7** | — |
| 3 diggers | 9 | −0.4% | 9 / 11 | 0.96 | 4.9 | 0 | 1 | 44 |
| 1 scout | 7 | 0.0% | 10 / 10 | 0.84 | 4.6 | 0 | 2 | **32** |
| 3 scouts | 9 | +0.1% | 11 / 9 | 0.84 | 5.0 | 0 | 2 | 45 |
| 2 charging bays | 8 | +0.2% | 11 / 9 | 0.99 | 4.6 | 0 | 2 | 37 |
| 6 haulers, 2 bays | 10 | +0.2% | 11 / 9 | 0.29 | 4.0 | −0.9 | 2 | 40 |

Robot-days per slice = robots × median days to 80%, a rough capital measure that prices every robot the same.

- **Haulers are the lever.**
  - With 2 haulers the fleet loses a fifth of its oxide (19 of 20 mines worse) and never mines 80% of the slice within the week.
  - Each hauler up to 6 makes the slice faster. Beyond 6 the gain is small (8 reach 80% a few hours sooner, for 15% more robot-days). We first blamed traffic, because haulers showed about a fifth of their time blocked. [Step 16](#did-the-clock-bug-change-what-we-had-published) found that much of that was a bug in the simulator's clock.
  - 4 and 6 haulers cost the same robot-days per slice (39). Six is the choice when time matters more than capital.
- **Digging isn't the limit.** A third digger adds nothing. With one digger, 7 of 20 mines are still under 80% mined after a week.
- **The charger is no longer the bottleneck.** A second bay changes nothing, with or without extra haulers. In the classic model the queue for the charger was the story. Tethered diggers removed it.
- **Scouts sit idle on this world.** Under the default, scouts are idle 59% of their time. One scout did as well as two (32 robot-days instead of 39), and a third added nothing. On rough geology (step 8) one scout held level too. **The default keeps 2 scouts for now:** the model has no breakdowns, and a lone scout is a single point of failure. Dropping to one is a question for the next re-baseline.

- **Sharing the map via the portal cost nothing.** Instant sharing gave identical oxide on 12 of 20 mines, and the rest split 3 better and 5 worse (p = 0.67). Days to 80% didn't change. The beacon mesh keeps robots in contact over 99% of the time, so the portal map is rarely more than a few minutes stale.
- **Pheromones turned harmful, until the smell rule changed.** Under the classic rule, a trail's smell reached every face along a haul drift and could make a waste face look worth cutting. On the realistic model that waste costs hours of hard-rock breaking: on the worst mine the diggers averaged 45 minutes per cell instead of 27 and mined a quarter of the ore. With smell only ranking faces, oxide rose +0.9% on the median mine and +8.2% in total (12 of 20 mines better, p = 0.048), and 80% of the slice arrived 1.25 days sooner. Pheromones off scored the same as the new rule (p = 0.73): with probe holes, lab assays and the map at the portal, trails add little.
- **Plant feedback had nothing to steer.** With the feedback loop off, oxide was level (+0.4% on the median mine, 15 of 20 better, p = 0.12) and so was speed. The fleet mines nearly the whole slice within the week, so knowing which rock leaches badly only changes the order it is dug in. Feedback should matter again when the fleet can't mine everything: a bigger area, a tighter time limit, or a plant with limited capacity.
- **Power.** An all-battery fleet (diggers on today's packs) produced 78% less oxide, worse on all 20 mines, and no mine reached 80% mined. 2030 packs (+25% energy, 1C charging) still produce 64% less. Breaking hard rock needs more energy than a 0.5 m robot can carry, so the diggers stay tethered.
- **Fragile mines.** Under the default, 3 of 20 mines have less than 80% of their ore cells mined after a week (the worst 57%). On each, the swarm hasn't found part of the vein ("ore found" 65–84%) and the diggers sit idle 12–25% of the time. Which mines stall shifts with small rule changes, so it isn't one bad mine; it's a robustness problem in how the swarm explores and develops (backlog).

**The step 4–6 comparisons, re-run on 20 mines with step 7's model** (from `scripts/overnight.sh`):
- **Ground control:** extraction where the swarm worked 93% without fill, 98% with fill; oxide +18% with waste fill. Step 4's result holds.
- **Sensing:** on the original 9 mines, ore mined was 95% with probe holes, 72% with the old idealised sensing and 67% without probes. On 20 mines the idealised sensing looks almost as good (97% vs 98%) because mines 9–19 are mostly easy: any sensing finds their vein. Without probes, 20 mines still only reach 78%. Step 5's result holds, and a 20-mine median alone would have hidden it.
- **Radio:** contact 99.7%, beacons 36 after a week; weaker radio needs 74 beacons and keeps 99% contact. Step 6's result holds.

## Step 8: honest exploration

Steps 1–7 gave the swarm a kind world. Its veins were smooth and continuous, one always started near the portal, and a probe hole's reading came back at once with no bias. Real narrow veins are erratic, and real probe cuttings are a poor sample. Step 8 removes both kindnesses and measures what exploration costs. Every new setting defaulted to off, so the step 7 world was unchanged. Since step 9, rough geology, pXRF probe chips and the map-bias fix are the realistic default; `KIND_WORLD` in `sim/config.py` restores the step 7 world.

| Parameter | Step 8 setting | Basis | Flag |
|---|---|---|---|
| Barren stretches along a vein | **25%** of each vein, in stretches of ~4 m | Vein systems hold barren and productive segments ([Dominy](https://www.researchgate.net/publication/289849942)) | Estimate |
| Pinch and swell | width × e^(0.35·z), kept within 0.4–1.6× | Narrow (< 3 m) veins are hard to predict ([Dominy et al. 2010](https://scielo.org.za/pdf/jsaimm/v110n6/03.pdf)); Bokan dikes are "rarely more than 2 m wide" ([USGS](https://www.usgs.gov/publications/geochemistry-and-mineralogy-dotson-zone-hree-deposit-bokan-mountain-peralkaline)) | Estimate |
| Nugget (cell-to-cell grade scatter in a vein) | log-sd **0.35** | High in-situ nugget effect in narrow veins ([Dominy et al. 2018](https://www.mdpi.com/2075-163X/8/6/232)); 26% of in-vein variance, against 26–37% at [Lucky Friday](https://www.sec.gov/Archives/edgar/data/719413/000143774922004164/ex_338336.htm) (silver-lead-zinc, step 10) | Estimate (anchored) |
| Faults | **2** per slice, each shifting every vein beyond it **1–3 m** | Size: shifts of 1–3 m fit faults roughly 45–150 m long ([Lathrop et al. 2022](https://www.frontiersin.org/articles/10.3389/feart.2022.907543/full), step 10). Number per slice: no source found | Estimate (size anchored) |
| Vein near the portal | not guaranteed | Design choice: the swarm must search | Model rule |
| pXRF on probe chips | per reading log-sd **0.25**; each scout's analyser off by its own factor (log-sd **0.15**), never corrected | Unprepared chips correlate 0.89 with the lab vs 0.996 prepared ([Thermo](https://assets.thermofisher.com/TFS-Assets/CAD/Application-Notes/IronOreGradeControl-AppSummary-2012Aug22.pdf), vendor); REE within 17% on reference materials ([pXRF study](https://katalog.lib.cas.cz/KNAV/EdsRecord/edsair,edsair.doi...........2959ecaf574a57c6d000fd15ae3cd4e8)); accuracy varies by instrument ([CAMIRO](https://www.scribd.com/document/539154587/Camiro-Pxrf-Phase-2-Report)) | Estimate (anchored) |
| Probe chips to the lab | back after **36 h**, ±7% | As step 5 | Measured (practice) |
| Surface drill holes | one every **15 m** along each vein's mapped trace (before the faults moved it), landing ~**1 m** off target; core assays in the map from day 1 | Typical drill spacing for narrow REE veins not found; a narrow gold vein was infilled at 20 × 20 m, then 10 × 10 m ([Dominy et al. 2018](https://www.mdpi.com/2075-163X/8/5/186)) | Estimate (anchored) |
| Map noise floor (test only) | a reading's error is at least 15% of 0.15% TREO | Fixes a bias: with error proportional to the reading, a low reading looks precise and outvotes a high one | Model rule |

**The experiment** (`venv/bin/python scripts/step8.py`, 20 mines × 14 days, 12 setups): the step 7 world; smooth veins with pXRF; rough geology with instant, pXRF, lab or no probes; then rough + pXRF with probes at half speed, 2 m probe holes instead of 4 m, surface holes, one more or one fewer scout, or the map-bias fix. The 2 m case tests whether the 4 m holes are too generous for a 0.5 m robot: a hand-held jackleg reaches ~6 m with extension rods, but the closest small-robot drill (ExoMars) reaches 2 m (step 5 sources). New KPIs: probe metres per tonne of ore delivered, waste tonnes per tonne of ore, and days until the first 10% of the ore metal reaches the plant (how long the swarm searches).

**What it showed** (from `venv/bin/python scripts/step8.py --report`; medians over 20 mines × 14 days; p compares each setup with rough + pXRF on the same mine):

| Setup | Ore in the slice (t) | Oxide (kg) | Days to 10% | Days to 80% | Probe m per t of ore | Waste t per t of ore | Ore found | p vs rough + pXRF |
|---|---|---|---|---|---|---|---|---|
| Smooth veins, instant probe results (step 7 world) | 136 | 613 | 1.1 | 4.9 | 3.4 | 2.4 | 98% | < 0.001 |
| Smooth veins, pXRF | 136 | 609 | 1.25 | 5.1 | 3.6 | 2.45 | 98% | < 0.001 |
| Rough geology, instant probe results | 98 | 416 | 2.0 | 6.5 | 5.2 | 3.8 | 92% | 0.004 |
| **Rough geology, pXRF (reference)** | **98** | **415** | **2.0** | **6.5** | **5.6** | **4.1** | **90%** | — |
| Rough, probe chips to the lab (36 h) | 98 | 410 | 2.75 | 7.0 | 7.0 | 4.2 | 85% | 0.81 |
| Rough, no probe holes | 98 | 407 | 2.9 | **9.1** | — | 4.4 | 92% | 0.26 |
| Rough, pXRF, probes drilled at half speed | 98 | 408 | 2.25 | 7.75 | 5.0 | 4.1 | 90% | 0.78 |
| Rough, pXRF, 2 m probe holes (vs 4 m) | 98 | 404 | 2.25 | 7.1 | 4.7 | 4.0 | 90% | 0.17 |
| Rough, pXRF, surface holes every 15 m | 98 | 413 | 2.0 | **5.6** | 5.4 | 3.95 | 91% | 0.37 |
| Rough, pXRF, one more scout | 98 | 410 | 2.25 | 7.25 | 6.1 | 3.9 | 87% | 0.60 |
| Rough, pXRF, one scout fewer | 98 | 419 | 2.0 | 6.6 | 3.6 | 4.0 | 90% | 0.90 |
| Rough, pXRF, map no longer biased low | 98 | 413 | 2.25 | 6.4 | 5.6 | 3.9 | **93%** | **0.017** |

- **Honest geology is the biggest cost.**
  - Rough veins hold 28% less ore per slice (98 t instead of 136).
  - The swarm takes almost twice as long to deliver its first 10% (2.0 days instead of 1.1), and 80% arrives at 6.5 days instead of 4.9.
  - Every tonne of ore now costs 3.8–4.1 t of waste instead of 2.4, because the swarm drives more development to find and follow a broken vein.
  - The bottleneck has moved again: on rough geology it is *finding* the vein.
- **pXRF's noise costs little.** Against perfect, instant probe results, oxide is lower on 15 of 20 mines (p = 0.004) but by under 1% on the median mine. The map ends up slightly worse (90% of the ore found instead of 92%) and waste slightly higher.
- **Lab assays only: a slower start, the same finish.** With probe chips sent to the lab (36 h), the first 10% arrives three-quarters of a day later. The swarm drills 25% more probe metres per tonne while it waits for results, and it finds less of the vein (85%). By day 14, oxide is level (p = 0.81). That is how real mines use the two: field pXRF for fast decisions, the lab for reconciliation.
- **Probe holes buy time, not metal.** Without them, 80% takes 9.1 days instead of 6.5, and 2 mines are still under 80% mined after two weeks. By day 14 the oxide is level (p = 0.26): the swarm finds the vein eventually by digging for it. Each slice saves about 2.6 days.
- **Surface drilling buys a head start.** One hole every 15 m along the mapped trace brings 80% forward to 5.6 days (−0.9), with the same oxide. It's the classic trade: exploration spending up front against time to production.
- **Probe rig: speed and reach both matter, a little.**
  - Drilling at half speed costs 1.25 days to 80%, and 3 mines don't reach 80% within two weeks.
  - 2 m holes instead of 4 m cost about 0.6 days and slightly less oxide: lower on 15 of 20 mines, −2.7% on the median, not significant (p = 0.17). One mine stays under 80% mined.
  - **4 m stays the default.** A 2 m drill is a real design option for a smaller robot, at a cost of about half a day per slice.
- **Scouting capacity isn't the constraint; the geology is.** A third scout added nothing (80% at 7.25 days, p = 0.60). Dropping to one held level: oxide on par (p = 0.90), 80% at 6.6 days instead of 6.5, and 36% fewer probe metres per tonne. One mine stayed under 80% mined, against none with two scouts, a hint that the second scout is insurance on fragile mines.
- **The map was biased low, and the fix helps.** With error proportional to the reading, a low reading looked precise and outvoted a high one. A floor of ±15% of 0.15% TREO on every reading's error fixes this. It finds more of the vein (93% vs 90%), lowers waste to 3.9 t/t, and gives more oxide on 15 of 20 mines (p = 0.017). It is the only step 8 change that pays off clearly. It became the default in step 9.

## Step 9: the re-baseline (the honest world becomes the default)

Step 8 showed that steps 1–7 ran in a kind world. Step 9 makes the honest one the default and re-checks the main lessons of steps 7 and 8 in it.

| Setting | Before (steps 1–8) | Default from step 9 | Why |
|---|---|---|---|
| Geology | smooth veins, one beside the portal | **rough**: barren stretches, pinch and swell, nugget scatter, 2 faults; no vein placed at the portal | step 8 sources; real narrow veins are erratic |
| Probe chip assay | instant, unbiased | **pXRF on the spot**, each scout's analyser off by its own factor | step 8 sources; how field crews read chips |
| Map error model | error proportional to the reading | **with a floor** (±15% of 0.15% TREO) | step 8: removes a low bias, +oxide on 15 of 20 mines |
| Fleet | 2 scouts · 2 diggers · 4 haulers · 1 bay | unchanged | one scout matched two, but two is insurance against a breakdown the model doesn't simulate |
| Default run | 7 days, GIF frame every hour | **14 days**, GIF frame every 2 hours | rough slices take about twice as long to mine out |

The new default is exactly step 8's "rough geology, pXRF, map no longer biased low" setup: its 20 runs came out byte-identical in both batches.

**The experiment** (`venv/bin/python scripts/step9.py`, 20 mines × 14 days, 18 setups): the default; 3 or 6 haulers, 3 diggers, 1 or 3 scouts, 2 charging bays; pheromones off, the old smell rule, plant feedback off, ideal comms; all-battery and 2030 battery packs; no probes, probe chips to the lab, 2 m probes, surface holes every 15 m, and the old error model. Final oxide saturates in two weeks, so the main test is now paired on **days to 80%**: a Wilcoxon signed-rank test per mine, with a mine that never reaches 80% counted as just past the end.

**What it showed** (from `venv/bin/python scripts/step9.py --report`; medians over 20 mines; each mine compared with itself under the default):

| Setup | Robots | Days to 10% | Days to 80% | Change in days, median mine | Slower / faster mines | p (days) | Oxide vs default | p (oxide) | Robot-days per slice |
|---|---|---|---|---|---|---|---|---|---|
| **Default (honest world)** | 8 | **2.25** | **6.4** | — | — | — | **413 kg** | — | **51** |
| 3 haulers | 7 | 2.25 | 7.6 | **+0.6** | 17 / 2 | **0.001** | +0.4% | 0.22 | 53 |
| 6 haulers | 10 | 2.0 | 5.6 | −0.25 | 6 / 12 | 0.34 | +0.9% | 0.08 | 56 |
| 3 diggers | 9 | 2.0 | 6.25 | 0 | 8 / 7 | 0.59 | +0.4% | 0.22 | 56 |
| 1 scout | 7 | 2.0 | 7.1 | 0 | 9 / 6 | 0.30 | +0.8% | 0.17 | 50 |
| 3 scouts | 9 | 1.9 | 6.1 | +0.1 | 10 / 6 | 0.29 | −0.5% | 0.60 | 55 |
| 2 charging bays | 8 | 2.0 | 6.6 | 0 | 9 / 8 | 0.23 | +0.8% | 0.25 | 53 |
| Pheromones off | 8 | 1.6 | 5.9 | 0 | 8 / 8 | 0.62 | +0.4% | 0.22 | — |
| Old smell rule | 8 | 2.75 | 7.25 | **+1.75** | 19 / 0 | **< 0.001** | −0.6% | 0.25 | — |
| Plant feedback off | 8 | 2.1 | 6.1 | +0.1 | 10 / 3 | 0.08 | +0.9% | 0.13 | — |
| Ideal comms | 8 | 2.25 | 6.4 | 0 | 0 / 1 | 0.32 | 0% | 0.35 | — |
| All battery | 8 | 8.5 | never (19 of 20) | — | 19 / 0 | **< 0.001** | **−67%** | **< 0.001** | — |
| All battery, 2030 packs | 8 | 5.9 | never (13 of 20) | — | 19 / 0 | **< 0.001** | **−17%** | **< 0.001** | — |
| No probe holes | 8 | 3.0 | 8.9 | **+2.75** | 18 / 1 | **< 0.001** | −0.2% | 0.43 | — |
| Probe chips to the lab (36 h) | 8 | 3.25 | 7.25 | **+1.0** | 17 / 2 | **0.001** | −0.1% | 0.99 | — |
| 2 m probe holes | 8 | 2.5 | 7.25 | **+0.4** | 14 / 2 | **0.009** | +0.1% | 0.62 | — |
| Surface holes every 15 m | 8 | 2.1 | 6.4 | 0 | 9 / 7 | 0.19 | +0.8% | **0.04** | — |
| Old error model (map biased low) | 8 | 2.0 | 6.5 | +0.1 | 10 / 7 | 0.14 | −1.7% | **0.017** | — |

Other default-world numbers: ore in the slice 98 t (median; 38–145 t), probe metres per tonne of ore 5.6, waste per tonne of ore 3.9 t, ore found 93%, ore mined 97% (worst mine 84%).

- **Exploration lessons got stronger.** Probe holes are worth 2.75 days per slice, field pXRF beats lab assays by a day, and 4 m holes beat 2 m holes by 0.4 days, each on most of the 20 mines. In step 8 these differences showed up on medians but not on the oxide test; the paired test on days makes them clear.
- **Fleet lessons got weaker.** Haulers still matter on the way down (3 haulers: +0.6 days on 17 of 20 mines), but extra haulers no longer clearly help: 6 haulers were 0.75 days faster on the kind world and are not significantly faster now. A third digger, a third scout, one scout fewer and a second bay all made no clear difference. The swarm is limited by finding the vein, not by moving rock.
- **The default fleet is still the right size.** At 51 robot-days per slice, only one scout fewer was cheaper (50, no slower on the median mine). Two scouts stay for redundancy against breakdowns, which the model doesn't simulate. (The one-scout run that stalled was the traffic bug below, not a scouting failure.)
- **Tethers still decide it.** All-battery fleets produce 67% less oxide in two weeks; with 2030 packs, 17% less, and 13 of 20 mines never reach 80%.
- **The smell-rule fix matters more than before.** The old rule is 1.75 days slower, on 19 of 20 mines. On honest geology, a waste face beside a busy haul route costs more.
- **Pheromones, plant feedback and instant comms: still no payoff.** All three are level with the default.
- **The map-bias fix holds.** The old error model gives less oxide on 15 of 20 mines (p = 0.017), as in step 8.
- **A traffic bug, found by chasing the stalls.** Three of the 360 runs froze for good (none on the default fleet): digging stopped within 3.5 days and never restarted, with haulers blocked 69–87% of the time. Traced tick by tick on one of them: two tethered diggers met head-on in a one-lane drift. Each one's "blocked" count kept resetting as it replanned or re-routed its cable, so the squeeze-past rule, which needs both counts high at once, never fired. The other two runs show the same signature. Physically, two tethered machines can't pass each other anyway, so the fix is for one to back out to a side drift.

## Step 10: checked against real mines

No setting changed in this step. It compares the default world with published figures from working or studied mines. The best source is the audited technical report for **Lucky Friday, Idaho** ([SLR for Hecla, 2022](https://www.sec.gov/Archives/edgar/data/719413/000143774922004164/ex_338336.htm)), a deep narrow-vein silver-lead-zinc mine. No rare-earth vein mine publishes this much detail, so most of the yardsticks are silver or gold.

Sim figures are medians over the 20 mines of step 9's default fleet unless noted.

**What holds up**

| What | Our model | Real figure | Verdict |
|---|---|---|---|
| Mining method | Drift-and-fill, cemented and waste fill | [Golden Chest, Idaho](https://www.sec.gov/Archives/edgar/data/1030192/000165495425003575/idr_10k.htm), a gold mine, uses underhand drift-and-fill with cemented rock fill as its main method; 41,140 t of ore in 2024 | Same family. They mine downward under fill; our slice is one level |
| Grade scatter within a vein | Nugget is 26% of in-vein variance (20–33%) | 26–37% at Lucky Friday; 53–66% at a [gold vein](https://www.mdpi.com/2075-163X/8/5/186) | In range, at the low end |
| Distance over which grade stays similar | About 5 m along the vein | First structure 3–9 m, second about 50–300 m (Lucky Friday) | Short range matches. The long range is bigger than our slice |
| Fault shift | 1–3 m | About 1.1 m expected on a 50 m fault, with wide scatter ([Lathrop et al. 2022](https://www.frontiersin.org/articles/10.3389/feart.2022.907543/full)) | Plausible |
| Fill cure | 3 days | About 3 days between paste-filled cuts; 7 days typical before working under fill | Matches for mining beside fill |
| Rock density | 2.7 t/m³ | 2.77, the mean of 309 readings at [Bokan–Dotson Ridge](https://investornews.com/member_news/ucore-updates-mineral-resource-estimate-and-technical-report-for-bokan-dotson-ridge-rare-earth-property/?print=pdf) | 3% low; left alone |
| Haulers per digger | 2 | A [simulated gold mine](https://www.mdpi.com/2071-1050/15/1/216) found 2 trucks per loader best: trucks 97% busy with two, under 80% with three | Same pattern |

**What doesn't**

| What | Our model | Real figure | What it means |
|---|---|---|---|
| **Vein width** | Median **1.6 m** above cut-off; only 17% of the productive length is under 1 m | Crews design to a minimum of 1.5 m at Bokan and 2.4–3.4 m at Lucky Friday | **The default veins are wide enough for a crew.** The case for small robots is veins under about a metre, and the default world barely tests it |
| **Waste moved** | **1.9 t** per tonne of ore by the time 80% of the ore metal is out; **3.9 t** after 14 days | Lucky Friday plans 0.38 t of development waste per tonne of ore, plus the waste taken by widening stopes | See the break-even below |
| Leaching | 35 °C, pH 1.8 (about 0.016 mol/L acid), 24 h; 61% recovered | [Bokan ore](https://scholarworks.alaska.edu/uaf_grad_engineering/38): 20% hydrochloric acid at 90 °C, two 2 h stages, for 90–92% of the light and 57–87% of the heavy rare earths. [Fen ore, Norway](https://doi.org/10.5937/vojtehg67-20103): 1 mol/L at 70 °C for 3 h gave 46–48%, and halving the acid cut that by about 78% | Our recovery is believable but our conditions are far too gentle to earn it. Heat and acid costs are understated |
| Field XRF | 25% error per reading, 15% per analyser | On prepared powders, average error was 24–65% for La, Ce, Nd and Pr *after* lab calibration and 54–993% before it ([Fajber & Simandl 2012](https://cmscontent.nrs.gov.bc.ca/geoscience/publicationcatalogue/Paper/BCGS_P2012-01-14_Fajber.pdf)). Those samples were far leaner than ore. That analyser could not measure the heavy rare earths, which are 35–40% of Bokan's | Our numbers assume a local lab calibration has already been done |
| Ore grade in the ground | 0.80% TREO above a 0.30% cut-off | Bokan: 0.57–0.60% above a 0.40% cut-off, with thin intercepts diluted to 1.5 m | We are on the rich side, though the two are not measured the same way |
| Ore left on the floor | Not modelled | Lucky Friday assumes 100% extraction because the next cut *down* recovers what was left. Mining upward doesn't get that second chance | Matters once slices are stacked |

**Break-even vein width.** For a crewed stope, waste per tonne of vein is the widening, (W − w) / w, plus 0.38 t of development for every tonne the stope produces. Our swarm moves 1.9 t at the 80% mark. Setting the two equal gives a vein about **0.7 m** wide against a 1.5 m stope, and **1.1 m** against a 2.4 m stope. On narrower veins the swarm should move less waste than a crew; on wider ones, more. This is a rough guide, for three reasons:
- it assumes our 1.9 t holds on narrower veins, and it would probably rise, because each metre explored finds less ore
- it borrows a silver mine's development ratio, which leaves out shafts already sunk
- it treats ore and waste as equally dense

### Thinner veins, tested

The break-even above assumed the swarm's 1.9 t of waste would hold on thinner veins. It doesn't. Same 20 mines and 14 days, with only the vein width changed (`scripts/step10.py`; medians):

| Median vein width | Waste per t of ore, at 80% of the metal | After 14 days | Crewed mine, 1.5 m stope | Crewed mine, 2.4 m stope | Mines that never reached 80% |
|---|---|---|---|---|---|
| 1.5 m (default) | 2.0 | 3.8 | 0.5 | 1.0 | 1 of 20 |
| 1.0 m | 3.5 | 6.5 | 0.9 | 1.9 | 2 of 20 |
| 0.7 m | not reached | 10.6 | 1.5 | 3.0 | 12 of 20 |
| 0.5 m | not reached | 24.2 | 2.9 | 5.3 | 20 of 20 |

**The swarm breaks more waste than a crewed mine at every width we tried.** It beat the 2.4 m stope on one mine in 20 at the two wider settings and on none at the thinner ones, and it never beat the 1.5 m stope. A narrower tunnel saves waste beside the vein, but a thinner vein also holds less ore per metre explored, and this swarm explores by digging. A check on three mines (`scripts/waste_by_distance.py`, 7 days) agrees. Tonnes of waste per tonne of ore, by where it was dug:

| Vein setting | Within 1.5 m of ore (mines 1, 2, 3) | Further from any ore (mines 1, 2, 3) |
|---|---|---|
| Default | 0.8, 1.1, 1.6 | 1.1, 6.3, 6.1 |
| 0.7 m | 1.5, 1.5, 2.1 | 3.4, 10.8, 8.0 |
| 0.5 m | 2.4, 2.0, 2.5 | 8.8, 21.4, 17.6 |

Most of the waste, and nearly all of the growth on thinner veins, is dug away from the ore. Between a third and a half of that comes after day 4.

Two things to keep in mind:
- The crewed figure assumes the crew already knows where the vein is, from drilling. It counts development tunnels, not the cost of finding the ore. The swarm's figure includes its search.
- The crewed figure is a formula built on one silver mine's plan, not a simulation of a crew.

So "less waste than a crewed mine" was not a claim the model supported at this point. [Step 13](#step-13-a-crewed-mine-on-the-same-rock) replaces the formula with a crew digging the same rock, and the answer becomes: yes on thin veins if the swarm knows where the vein is, no if it has to find it.

### Step 11: no GPS, no network: what each one costs

The same 20 mines, 14 days, taking one thing away at a time (`scripts/step11.py`; medians, each mine compared with itself). "Drift" is how far the wheels and gyro typically miss, as a share of the distance driven.

| Setup | Oxide vs exact positions | Better / worse mines | Mines short of 80% mined | Error vs the swarm's own map |
|---|---|---|---|---|
| Exact positions, shared map | – | – | 1 of 20 | – |
| No network: news travels robot to robot | +0.6% (p = 0.19) | 13 / 7 | 1 | – |
| No GPS, 3% drift, nothing to correct it | −21% | 1 / 19 | 16 | 1.5 m |
| No GPS, 3% drift, beacons + Kalman filter | −12% | 0 / 20 | 9 | 0.43 m |
| No GPS, 10% drift, nothing to correct it | −28% | 0 / 20 | 16 | 4.9 m |
| No GPS, 10% drift, beacons + Kalman filter | −34% | 0 / 20 | 20 | 1.2 m |
| **No GPS, 10% drift, lidar + beacons + Kalman filter** | **−2.1%** (p = 0.001) | 3 / 17 | 1 | 0.10 m |
| No GPS (3%, beacons) and no network | −10% | 0 / 20 | 7 | 0.40 m |
| The same, without pheromone trails | −8.5% | 0 / 20 | 9 | 0.40 m |
| **No GPS (3%, lidar + beacons) and no network** | **−2.0%** (p = 0.002) | 3 / 17 | 1 | 0.09 m |

- **With lidar and beacons fused, losing GPS and the network costs about 2% of the oxide.** The loss is small but real: 17 of 20 mines did a little worse.
- **Losing the network costs nothing measurable.** Our reading, not tested: in one small mine, robots meet often enough to pass the news on.
- **Lidar makes the difference.** On rough ground (10% drift), adding it to the beacons recovered 47% more oxide, and more on all 20 mines. A cell is 0.5 m wide: with lidar 76% of readings were filed in the right cell, against 3% with beacons alone.
- **On rough ground, beacons alone didn't help.** They cut the position error from 4.9 m to 1.2 m, but that is still two cells out, and the oxide was level with no correction at all (better on 9 of 20, p = 0.33). At 3% drift they did help (17 of 20).
- **Pheromone trails still don't pay, even with no network** (10 of 20 mines each way, p = 0.99). We expected this to be where they would.

What these runs leave out: dust (which shortens a real lidar's range), and drift in heading. Lidar without beacons wasn't run on the 20 mines. "No network" still shares a few things for simplicity, including the tunnel layout for route finding ([how_it_works §5](how_it_works.md#5-digital-pheromones-on-beacons-how-coordination-works-without-gps-or-radio)). The combined runs used 3% drift, not 10%.

### Step 12: is it worth digging any further?

Until now, a digger with no ore in reach always drove a search tunnel. With `weigh_the_bet` it compares the ore it can expect with the waste on the way, drives toward the best bet, and stops if none pays ([how_it_works §11](how_it_works.md#11-is-it-worth-digging-any-further)). The same 20 mines, 14 days (`scripts/step12.py`; medians):

| Vein | Rule | Ore metal mined | Waste per t of ore, at 80% of the metal | After 14 days |
|---|---|---|---|---|
| Default (1.5 m) | Always search (before) | 98% | 1.8 | 3.6 |
| | Weigh the bet | 97% | 1.4 | 2.7 |
| | Weigh the bet, wait for drill holes | 98% | 1.3 | **2.5** |
| | The bet with the true map (nobody has this) | 99% | 1.4 | 1.5 |
| Thin (0.7 m) | Always search (before) | 92% | 5.9 | 8.5 |
| | Weigh the bet | 90% | 3.7 | 6.1 |
| | Weigh the bet, wait for drill holes | 91% | 3.5 | **5.8** |
| | The bet with the true map | 99% | 2.8 | 3.1 |

- **Weighing the bet cuts waste by about a quarter, on all 20 mines at both widths** (p < 0.001), with no clear change in metal mined (p = 0.12 and 0.20).
- **Waiting for drill holes cuts about another tenth** (19 of 20 default mines, 17 of 20 thin ones; p < 0.01), again with no clear change in metal. The pilot below suggested the opposite. It was three mines, 5 days, and a different price for ore.
- **It still doesn't stop.** With its own map the swarm was digging until the last day on nearly every mine (the plain bet gave up early on 7 of the 20 thin ones). With the true map it stopped after about a week. It digs on because it can't be sure nothing is left.

#### The pilot that came first

A pilot on three mines at two vein widths, 5 days each. Each cell is the share of the ore metal mined, then tonnes of waste per tonne of ore:

| Mine | Always search (before) | Weigh the bet | Bet, but wait for drill holes first* |
|---|---|---|---|
| Default 1 | 60%, 2.0 | 69%, 1.8 | 53%, 1.8 |
| Default 2 | 76%, 5.3 | 68%, 4.1 | 16%, 8.0 |
| Default 3 | 16%, 6.1 | 85%, 1.5 | 67%, 1.5 |
| 0.7 m vein 1 | 53%, 5.8 | 76%, 3.8 | 56%, 3.6 |
| 0.7 m vein 2 | 71%, 9.4 | 71%, 6.0 | 13%, 17.7 |
| 0.7 m vein 3 | 12%, 16.7 | 82%, 3.9 | 58%, 3.4 |

\* Run with ore valued at 3 t of waste instead of 6. The plain bet at 3 t also did at least as well on waste as always searching in all six.

- **Weighing the bet broke less waste per tonne on all six.** Six runs are a hint, not a result, and the 6 t setting was picked on these same mines. The 20-mine comparison above is the real test.
- **Waiting for drill holes mined less metal than the plain bet on all six,** which did not hold up over 20 mines. Our reading at the time: holes start from open tunnels and reach 4 m, so a swarm that waits opens no new ground to drill from. An earlier version that waited longer and gave up sooner often mined nothing. Drilling first needs longer holes, or holes from surface.
- **A perfect map doesn't get to zero waste.** Given the true vein from the start (with that earlier rule), the swarm still broke 1.5–3.4 t of waste per tonne of ore on the default mines and 3.1–5.9 on thin veins. That part is access tunnels and corners, not blind searching.
- **It searches less, but doesn't quite stop.** The diggers were still finding bets worth taking on day 5. In a mine with no ore at all, the bet dug 160 cells in four days where always searching dug 316, and it was still digging slowly. Fresh ground keeps looking worth a peek until most of the slice has been surveyed.

### Step 13: a crewed mine on the same rock

The crewed figures above come from a formula that already knows where the vein is. Here a planned mine digs the same grid cells as the swarm, from the same starting drift, with the true map and an opening at least as wide as a crew needs (`scripts/step13.py`). It gives up on ore at the same price as the swarm, 6 t of waste per tonne. Same 20 mines; medians, with the range across mines. Swarm rows are 14-day runs with exact positions and a shared map.

| Who digs | What they know | Default vein (1.5 m): waste per t of ore | Ore metal | Thin vein (0.7 m): waste per t of ore | Ore metal |
|---|---|---|---|---|---|
| Swarm, step 12 rule | its own map | 2.5 (1.5–6.7) | 98% | 5.8 (3.7–10.8) | 91% |
| **Swarm, lean digging** | its own map | **1.8** (1.0–4.4) | 96% | **4.1** (2.4–10.4) | 89% |
| Swarm, step 12 rule | the true map | 1.5 (0.9–4.2) | 99% | 3.1 (2.1–7.3) | 99% |
| **Swarm, lean digging** | the true map | **0.38** (0.13–3.1) | 99% | **0.83** (0.4–4.3) | 100% |
| Crew, 1.5 m opening | the true map | 0.59 (0.2–3.0) | 100% | 1.8 (1.0–4.8) | 100% |
| Crew, 2.5 m opening | the true map | 1.2 (0.5–4.6) | 100% | 2.5 (1.7 and up) | 97% |
| Best plan found for a 0.5 m opening | the true map | 0.12 (0.04–0.8) | 100% | 0.39 (0.2–1.6) | 100% |

**What "lean digging" fixes.** Even with the true map, the step 12 swarm broke far more rock than its tunnels need, most of it within 1.5 m of the ore. Logging every cut on three mines showed why: about nine in ten wasted cells were cut by diggers whose own map said the rock was barren. An old rule scored each face by the best rock *behind* it (`lookahead_discount`), so every barren face along the vein looked worth cutting. Lean digging switches that off, so barren rock is broken only on a drive the bet has paid for, and it aims each drive at ore or unexplored rock rather than near it (`aim_at_ore`).

- **It cuts waste on all 20 mines at both widths** (p < 0.001): about a quarter with the swarm's own map, about three-quarters with the true map.
- **It costs a little metal when the swarm has to find the ore itself:** 96% against 98% on default veins (p = 0.001), 89% against 91% on thin ones (p = 0.006). Oxide recovered in the fortnight shows no clear change (p = 0.06 and 0.55). The worst thin mine got only a third of its metal out.
- **Knowing where the vein is, the swarm beats the 1.5 m crew on thin veins:** less waste on 19 of 20 mines (p < 0.001). On default veins it wins 14 of 20, which is not a clear difference (p = 0.26). It beats the 2.5 m crew at both widths (19 and 18 of 20).
- **Finding the vein itself, it still loses to the 1.5 m crew on all 40 mines.** So most of what's left is the cost of finding ore by tunnelling, not of digging it.

**Reading this fairly.** The planned crew has no passing bays, ventilation drives or overbreak, so a real one would break more. The swarm has real traffic but idealised robots. Drilling breaks almost no rock, so a crew that has drilled its vein well really does start with a good map. The fair next test gives the swarm better drilling too. Three of the 20 mines were used to find the fix; without them the medians and conclusions hold.

### Step 14: find the vein with drills, not tunnels

Finding ore by tunnelling was the biggest cost left in step 13, so here the swarm drills better first. All on top of lean digging, with its own map, on the same 20 mines for 14 days (`scripts/step12.py`; medians).

| Drilling | Default vein: waste per t of ore | Ore metal | Thin vein: waste per t of ore | Ore metal | Runs that found no ore |
|---|---|---|---|---|---|
| 4 m probe holes (step 13) | 1.8 | 96% | 4.1 | 89% | 0 of 40 |
| 4 m holes, scouts top up their battery | 1.8 | 94% | 3.8 | 87% | 0 of 40 |
| **8 m probe holes** (with top-up) | **1.5** | 95% | **2.9** | 85% | **3 of 40** |
| Surface holes every 15 m first | 1.9 | 94% | 3.9 | 88% | 0 of 40 |
| Surface holes every 5 m first | 1.9 | 94% | 3.9 | 85% | 0 of 40 |
| **8 m probe holes and surface holes every 5 m** | **1.5** | 95% | **2.9** | 90% | 0 of 40 |
| Crew, 1.5 m opening, true map | 0.6 | 100% | 1.8 | 100% | |
| Crew, 2.5 m opening, true map | 1.2 | 100% | 2.5 | 97% | |

- **Longer probe holes are what helps.** With surface holes as well, waste falls by about a fifth on default veins (15 of 20 mines, p = 0.001) and more than a quarter on thin ones (17 of 20, p < 0.001), with no clear change in metal or oxide.
- **Surface holes on their own don't cut waste.** At 15 m spacing the default mines broke slightly more (16 of 20, p = 0.009). They tell the swarm roughly where to go, not which face to cut.
- **8 m holes alone are risky.** On three runs (mine 2 at both widths, mine 7 on the thin vein) the swarm quit after about three days with no ore at all. Counting those as the worst result, the gain over topping up alone is clear on default veins (p = 0.006) and not on thin ones (p = 0.06).
- **It still loses to the 1.5 m crew on all 40 mines,** and the crew here is handed the true map. Against a 2.5 m crew the gap is narrow on thin veins (7 wins of 20, p = 0.12) and still clear on default ones (6 of 20, p = 0.04).
- **15 m holes don't fit a battery scout.** One would take 90% of its charge, against 24% for 4 m and 48% for 8 m, so it couldn't drill the hole and get home. That would need a tethered drill.

**Why it quit.** The bet's guess of how much ore is left falls with every barren cell surveyed, and it counted each cell as separate evidence. Neighbouring cells mostly repeat each other, so one barren patch near the portal talked it out of the whole slice. When it stopped, it had surveyed about half the rock, and 3.5–7.5% of the rest was ore.

**The fix: be slower to give up.** Counting four barren cells as one piece of evidence (`ore_share_weight=1600`) was tried on the three failed runs, then tested on all 20 mines:

| Drilling, with the patient bet | Default vein: waste per t of ore | Ore metal | Thin vein: waste per t of ore | Ore metal | Runs that found no ore |
|---|---|---|---|---|---|
| 8 m probe holes | 1.5 | 95% | 3.2 | 84% | **0 of 40** |
| 8 m probe holes and surface holes every 5 m | 1.4 | 95% | 3.0 | 89% | 0 of 40 |

- **All three failed runs now mine 81–91% of the ore metal.** The price is a long search: 4.0 and 8.8 t of waste per tonne of ore on mine 2, 3.9 t on mine 7.
- **Elsewhere it costs little.** Leaving mines 2 and 7 out, waste with 8 m holes shows no clear change (p = 0.83 and 0.23). With surface holes as well, thin veins broke slightly more (16 of 20 mines, p = 0.03).
- **With the fix, 8 m holes are clearly better than 4 m ones at both widths:** less waste than step 13 on 15 of 20 default mines (p = 0.008) and 17 of 20 thin ones (p < 0.001), with no clear change in metal.
- The 1.5 m crew with the true map still breaks less rock on all 40.

**Where this line of work stops.** A crew that starts with a perfect map isn't a real mine. It marks the best possible result, not the swarm's opponent. Real vein mines drill ahead from their own tunnels: Lucky Friday's technical report describes definition holes on a pattern of about 50 ft (15 m), then sampling as the stopes advance ([SLR 2022](https://www.sec.gov/Archives/edgar/data/719413/000143774922004164/ex_338336.htm)). What a swarm offers is doing that without a plan, a network or people underground, so the next steps test that.

Not counted: the cost of the surface holes, and drill cuttings. The 5 m spacing is dense, and the holes are aimed near the true veins, as if a geologist had already mapped the trace.

### Step 15: half the robots die and nobody comes

The same 20 mines for 14 days. On day 3 some robots break down where they stand, and nobody repairs, replaces or re-plans anything (`scripts/step15.py`; how it works: [how_it_works §12](how_it_works.md#12-when-robots-break-down)). Every run is compared with the same swarm on the same mine with nobody lost. "Half" is a scout, a digger and two haulers. All medians unless it says otherwise.

| Swarm | Lost | Oxide kept, day 7 | Day 14 | Worst mine | Mines under 75% | Less oxide than intact on |
|---|---|---|---|---|---|---|
| No network | 1 of 2 diggers | 99% | 99% | 84% | 0 | 15 of 20 (p = 0.02) |
| | 2 of 4 haulers | 94% | 100% | 97% | 0 | 11 of 20 (p = 0.96) |
| | both scouts | 101% | 99% | 13% | 1 | 11 of 20 (p = 0.23) |
| | **half the fleet** | 86% | **99%** | 66% | 2 | 13 of 20 (p = 0.06) |
| Shared map | half the fleet | 92% | 99% | 52% | 2 | 14 of 20 (p = 0.008) |
| No GPS (3% drift, lidar + beacons), no network | half the fleet | 94% | **99%** | 25% | 3 | 12 of 20 (p = 0.10) |

- **The typical mine hardly notices by day 14, but it is behind at first.** With no network, the swarm that lost half its robots mined a quarter less than the intact one between days 3 and 6, then caught up. The full fleet has slack near the end, so this partly measures the slack.
- **A few mines do badly.** One to three in 20 lose more than a quarter of their oxide.
- **Towing wrecks aside, as ants do, made no measurable difference.** Compared with shoving them one cell back, the swarm did better on 12 of 20 mines (no network, half lost, p = 0.50), 10 of 20 (shared map, p = 0.21) and 8 of 20 (no GPS, p = 0.96). It stops the endless shoving, but it doesn't rescue the worst case, which was still 44%, 71% and 12%.

**Why the worst mines stall: our first answer.** We traced the worst towing runs half a day at a time. It wasn't a traffic jam. The last digger was cutting barren rock on its own, while **the last scout sat at the base for days** with most of the ore still unfound. A waiting scout only charges when its battery falls below 40%, so we blamed the charge. Step 14 already had a rule for that (`scout_tops_up`: a scout that can't afford its next hole charges instead of waiting), but it's an option, and these runs didn't use it.

We changed only that rule on those mines:

| Mine and loss (wrecks towed) | Without it | With it | Nobody lost |
|---|---|---|---|
| 9, half, no network | 187 kg | 414 kg | 422 kg |
| 3, half, no GPS or network | 49 kg | 376 kg | 403 kg |
| 3, one digger, no network | 270 kg | 414 kg | 417 kg |
| 9, nobody lost | 422 kg | 425 kg | – |

**That wasn't proof.** These mines were picked because they were bad, and almost any change might have shaken them loose. So we repeated the whole comparison on all 20 mines with the rule on, for the intact swarms too. **Our prediction, written before that run:** the medians will barely move, the worst mines will improve, and no more than one mine in 20 will lose over a quarter of its oxide in each setup.

**What happened: the prediction was only partly right, and the charging rule isn't a cure.** Mines that lost over a quarter of their oxide, with the worst mine in brackets:

| Swarm | Lost | Wrecks shoved | Wrecks towed | Towed, and scouts top up |
|---|---|---|---|---|
| No network | half | 2 (66%) | 1 (44%) | 0 (75%) |
| Shared map | half | 2 (52%) | 1 (71%) | **2 (34%)** |
| No GPS, no network | half | 3 (25%) | 1 (12%) | 0 (82%) |
| No network | 1 digger | 0 (84%) | 1 (65%) | 1 (47%) |
| No network | 2 haulers | 0 (97%) | 0 (98%) | 0 (95%) |
| No network | both scouts | 1 (13%) | 0 (91%) | 1 (52%) |

- **The medians barely moved, as predicted** (99–100% in every setup with the rule on).
- **"No more than one mine in 20" held in five setups out of six.** With a shared map and half the fleet lost, it was two.
- **"The worst mines will improve" was wrong.** The worst mine got better in two setups and worse in the other four. Mine by mine, topping up made no measurable difference to the oxide in any setup (p between 0.15 and 0.73), and none for intact swarms.
- **Half the fleet lost, all 180 runs together: the median run kept 99%, and 12 runs (1 in 15) lost over a quarter.** Eight of those 12 were on the same two mines out of 20 (mines 2 and 3). So the mine matters more than any of the three rules.

**The real reason scouts stay home.** We then traced the bad runs with the rule on. The last scout's battery now stayed around 95%, and it still sat at the base 80–90% of the time. The charge was a symptom. Before each hole a scout weighs what the hole would teach against the walk, and **each cell of walking costs a fixed 0.006**. That price was set for the first model, where a cell took a minute. Realistic robots cover 90 cells a minute, and nobody updated it. On mine 9, a hole worth 0.47 lay 102 cells away: the toll was 0.61, so the scout stayed home. The real price of that walk is about a minute, for a half-hour hole. Meanwhile 117 of the 118 ore cells left were more than 4 m from any tunnel.

**The leftover price is in every realistic run up to here** (steps 1 to 15), for diggers' choices as well as scouts'. Comparisons between setups stay fair, because every setup paid it. The absolute results may shift.

The fix is an option for now (`toll_by_time`): travel is priced by the minute, for scouts only or for every robot. We tested it on the same 20 mines, intact and with half the fleet lost, in the same three setups (240 runs). **Our prediction, written before that run:** intact swarms will reach 80% of the metal sooner; fewer than 2 of the 60 half-fleet runs will lose over a quarter of their oxide; and mine 3 will still be slow, because a 4 m hole can't reach ore that is further than 4 m from every tunnel.

**What happened.** Everything here has the same rules (wrecks towed, scouts top up) except the price of walking:

| Price of walking | Intact: day at 80% of the metal (no network, shared map, no GPS or network) | Half lost: runs of 60 that lost over a quarter | Runs that lost over a tenth |
|---|---|---|---|
| Per cell (the old price) | 5.4, 5.2, 5.3 | 2 | 8 |
| Per minute, scouts only | 5.5, 4.9, 5.1 | 0 | 2 |
| Per minute, every robot | **4.2, 4.5, 4.4** | 1 | 3 |

- **"Sooner" was right only when every robot pays by the minute.** Averaging the three setups on each mine, the intact swarm got there sooner on 15 of 20 mines (p = 0.006). The typical gain is about 10 hours, smaller than the medians above suggest. The spread is wide: one mine finished 3.7 days sooner, another a day later. With half the fleet lost it was sooner on 13 of 20 (p = 0.007, typically 20 hours). The gain isn't clear in every setup: with no GPS and no network, intact, it was sooner on only 8 of 20. Pricing scouts alone made no measurable difference (p = 0.90).
- **"Fewer than 2 in 60" held, but it doesn't prove the fix.** The same rules with the old price had only 2, and 2 against 0 or 1 could easily be luck (p = 0.5 or more). Runs losing over a tenth fell from 8 to 2 and 3, which is a hint and no more (p = 0.09 and 0.20).
- **Mine 3 is still among the slowest**, as predicted: 17th to 20th of 20 in every setup. It also gave the one bad run left (68% kept).
- **The old price really was keeping scouts at home.** We measured the last scout on all 20 mines, not just the bad ones (shared map, half the fleet lost, days 3 to 7; `scripts/step15_idle.py`). On the median mine it sat idle 60% of the time with the old price, 37% with scouts paying by the minute and 34% with every robot doing so. It was idle less on 17 and 19 of the 20 mines, and drilled about twice as many holes a day (6.6, 12.8 and 14.2).
- **But more scouting alone didn't make the typical mine faster.** The time was saved only when diggers paid by the minute too. And on mine 3 the scout drilled half as many holes again and the swarm still had about 80% of the ore left on day 7, so an idle scout doesn't explain every bad run.
- **The end result doesn't move.** By day 14 the intact swarm has the same oxide with any of the three prices (within 0.3% over all mines, p > 0.6). So the old price cost time and not metal, and the 14-day totals in earlier steps should hold.

### Step 16: a real colony, 8 to 32 robots on a bigger mine

A mine four times the area (60 m × 40 m, 16 veins, about 4.5 times the ore), still with one way in. Every fleet keeps today's mix: a quarter scouts, a quarter diggers, half haulers, one charging bay per 8 robots. Eight mines, 7 days, shared map unless it says otherwise (`scripts/step16.py`). Medians:

| Robots | Oxide | Per robot | Metal dug out | Worst mine |
|---|---|---|---|---|
| 8 | 488 kg | 61 kg | 22% | 4% |
| 16 | 616 kg | 39 kg | 26% | 18% |
| 32 | 804 kg | 25 kg | 35% | 16% |
| 32, no network | 853 kg | 27 kg | 36% | 20% |

**Our prediction, written before the first run:** output per robot holds from 8 to 16, then falls, because every robot uses the same way in; at 64 robots, more than a third of robot time is spent blocked.

- **The first half was wrong.** Output per robot fell straight away, from 61 to 39 kg. Sixteen robots beat eight on all 8 mines (31% more oxide in total), but 32 beat 16 on only 6 of 8 (p = 0.15).
- **A bigger fleet makes the bad mines less bad.** With 8 robots the worst mine gave up 4% of its metal; with 16 or 32 it was 16–18%. Eight mines is too few to put a number on that.
- **No network still costs nothing we can measure,** now with 32 robots: ahead of the shared map on 4 of 8 mines (p = 0.55).
- **The 64-robot runs crashed,** so the second half of the prediction is untested. The yard only had room for four charging bays. That's fixed, and there is a test for it.

**A bug in our own clock.** These runs showed a third of robot time "blocked", so we went looking for the jam. Part of it was the simulator. Robots move 90 cells a minute, one cell at a time. If nobody could move at one instant, the simulator skipped the rest of that minute for everyone who was waiting, so squeezing past another robot, which takes seconds, could cost up to three minutes. Every realistic run up to here has this bug. The fix is an option (`keep_trying`), so the published runs still reproduce. "Blocked" also counted a whole minute for any short hold-up; the log now also counts the time actually lost (`held_up_pct`).

**What was left is a real crowd effect, and it isn't at the entrance.** Haulers pile up at dead ends: up to ten of them went for the same half-tonne of broken rock in a tunnel one robot wide, when each carries a tenth of a tonne.

#### Did the clock bug change what we had published?

No. The original 8-robot mine was run again on the same 20 mines for 14 days, with the bug and with the fix (`scripts/step16_recheck.py`). The 80 runs that repeat published ones (default fleet, no network, and both no-GPS setups) came out identical, so nothing else has changed since. Each mine compared with itself:

| Setup | Time lost waiting, bug → fixed | Oxide with the fix | Days to 80% with the fix |
|---|---|---|---|
| 4 haulers (default) | 13.5% → 5.8% | +0.5% (p = 0.31) | −0.04 (p = 0.74) |
| 6 haulers | 16.2% → 7.1% | −0.4% (p = 0.26) | +0.15 (p = 0.44) |
| 8 haulers | 17.1% → 7.5% | −0.5% (p = 0.47) | +0.06 (p = 0.55) |
| No network | 14.1% → 7.0% | +0.2% (p = 0.35) | −0.28 (p = 0.28) |
| No GPS (beacons only), no network | 13.7% → 6.6% | −1.2% (p = 0.67) | +0.36 (p = 0.80) |
| No GPS (lidar + beacons), no network | 13.9% → 6.7% | +1.0% (p = 0.08) | −0.15 (p = 0.52) |

- **More than half of the lost time was the bug, and getting it back bought nothing.** Output and speed didn't move. Our reading, not tested: on this geology finding the vein is the limit, so a robot that waits less in the tunnel waits somewhere else.
- **The front page's "about 2%" holds.** Losing GPS and the network, with lidar and beacons, costs the typical mine 2.0% of its oxide with the bug and 1.3% with the fix (worse on 17 and 13 of 20 mines).
- **One explanation was wrong.** We had written that past 6 haulers, traffic takes over. 8 haulers are no clearly faster than 6 (p = 0.45), and that stays true with the waiting more than halved, so traffic isn't what stops them. This was checked on today's default geology; step 7's own kinder mines weren't repeated.
- **Our predictions, written first, were half right.** Right: oxide would move by less than 3%, the no-network and no-GPS results would stand, and the lidar pair would lose 1–4%. Wrong: the fix would bring 80% of the metal forward by up to a day, and 8 haulers would stop being slower than 6. They never were slower.

### Step 17: one controller, or nobody in charge

The colony mine again, with 32 robots, for 5 days on 8 mines (`scripts/step17.py`; how the three setups work is in [how it works, section 13](how_it_works.md#13-one-controller-or-nobody-in-charge)). The radio is jammed for a share of the time. Share of the mine's metal dug out, mean of the 8 mines:

| Radio jammed | One controller | Controller + job list | Swarm | Swarm's lead over the controller, points (95% range) | Ahead on |
|---|---|---|---|---|---|
| Never | 32.9% | 30.2% | 33.1% | +0.2 (−2.5 to +3.3) | 4 of 8 |
| 25% | 29.4% | 29.5% | 30.5% | +1.1 (−1.8 to +3.7) | 6 of 8 |
| 50% | 30.8% | 30.2% | 32.9% | +2.2 (−0.4 to +5.1) | 6 of 8 |
| 75% | 27.7% | 27.1% | 30.6% | +2.9 (+1.0 to +4.6) | 7 of 8 |
| Always | 26.0% | 25.1% | 30.7% | +4.7 (+0.7 to +8.2) | 6 of 8 |

![Metal dug out against the share of time the radio is jammed, for a swarm and two kinds of controller](../media/step17.png)

- **With a working radio it's a tie.** Having nobody in charge costs nothing we can measure, and it gains nothing either.
- **With the radio jammed throughout, the controller digs out 21% less metal than it does with a working one. The swarm digs out 7% less.** Recovered oxide says the same (20% and 9%).
- **Why:** orders. Cut off for good, the controller's diggers spend 31% of their time travelling, up from 7%, because they go back to the entrance for each job. Its haulers wait 55% of the time, up from 26%. Both went up on all 8 mines. The swarm's diggers go from 8% to 9% and its haulers from 9% to 11%.
- **Eight mines didn't prove the lead.** The swarm was behind on two of them even when fully jammed (by 4 to 5 points), and the lead was borderline (p = 0.055). So we ran the two ends again.

**The repeat: 16 mines this comparison had never seen.** Swarm against the plain controller, radio never jammed or always jammed (`runs/step17_confirm`, white triangles in the chart):

| Radio jammed | One controller | Swarm | Swarm's lead, points (95% range) | Ahead on |
|---|---|---|---|---|
| Never | 33.0% | 32.0% | −1.1 (−2.3 to +0.2) | 5 of 16 (p = 0.21) |
| Always | 24.2% | 31.1% | **+7.0 (+4.0 to +9.8)** | **13 of 16 (p < 0.001)** |

- **The lead holds up.** With no radio at all, the swarm digs out 29% more metal than the controller and recovers 24% more oxide (737 kg against 594 kg).
- **With a working radio the controller may be slightly better.** It was ahead on 11 of 16 mines by about 1 point. That's too small to be sure of, and it isn't a win for the swarm.
- **Losing the radio costs the controller 27% of its metal, and the swarm 3%.**
- **Same reason as before, on all 16 mines:** the cut-off controller's diggers travel 28% of the time (up from 8%) and its haulers wait 58% of it (up from 25%).

**Our predictions, written before the first run:**

| Prediction | Result |
|---|---|
| With a working radio, the controller is level or slightly ahead | Right: level |
| By 50% jamming, the swarm is ahead | Leaning that way (+2.2 points), not settled |
| The swarm loses less than 10% between no jamming and full jamming | Right on average: 7% |
| A list of four jobs helps the controller when it's jammed | **Wrong.** It cut the walking (12% of digger time, not 31%) but dug out no more metal |
| The swarm still leads the controller with a job list at 75% and 100% | Ahead on average (+3.5 and +5.5), on 6 and 5 of 8 mines |
| *Repeat:* no jamming, the gap is under 3 points either way | Right: 1.1 points, in the controller's favour |
| *Repeat:* full jamming, the swarm is ahead on at least 12 of 16 | Right: 13 of 16 |

**What this doesn't show.** The repeat covers only the two ends and only the plain controller; the steps in between, and the controller with a job list, rest on 8 mines. The controller is a simple one that scores jobs the way a robot would, and a planner that looks ahead could do better. Every robot knows exactly where it is, and all three setups can still read beacons while jammed.

### Step 18: what the ants' crowd rules are worth

The colony mine, 32 robots, 5 days, shared map, on 16 mines that no earlier run used (`scripts/step18.py`; the rules are in [how it works, section 14](how_it_works.md#14-ants-in-a-narrow-tunnel-when-to-turn-back)). One change at a time, means of the 16 mines:

| Rules | Metal dug out | Oxide | Haulers' time blocked | Diggers' time digging | Scouts' time idle | Metal against the row above |
|---|---|---|---|---|---|---|
| As in step 16, bug included | 28.2% | 663 kg | 50% | 47% | 58% | – |
| Clock bug fixed | 29.5% | 697 kg | 45% | 49% | 56% | +1.3 points, better on 12 of 16 (p = 0.18) |
| **+ Leave a pile if another hauler is on it** | **34.4%** | **797 kg** | **24%** | **61%** | 53% | **+4.8 points, better on 15 of 16 (p < 0.001)** |
| + Scouts carry rock when they have nothing to drill | 32.8% | 757 kg | 25% | 63% | 14% | −1.6 points, better on 5 of 16 (p = 0.14) |

- **One ant-style rule pays, as long as everyone can hear each other: 16% more metal and 14% more oxide from the same robots.** In the realistic model it's the first rule borrowed from ants that clearly beats leaving it out. Trails and towing the dead didn't.
- **Why it works:** haulers spread out. Time blocked falls from 45% to 24%. Haulers clear more faces, so diggers wait less (idle 26% of the time, not 39%) and cut more.
- **It isn't cleaner mining.** The swarm digs more of everything: 26% more waste along with 18% more ore.
- **Scouts who lend a hand don't help.** They stop waiting, but they take loads the haulers would have carried, and the haulers wait instead.

**Two follow-ups: does leaving a busy pile still pay with no network, or with a small fleet?** Each mine compared with itself (`scripts/step18.py --follow-up`):

| Where | Without the rule | With it | Better on |
|---|---|---|---|
| 32 robots, shared map (the table above) | 29.5% of the metal | 34.4% | 15 of 16 (p < 0.001) |
| 32 robots, no network, nobody in charge | 31.6% of the metal | 32.0% | 10 of 16 (p = 0.43) |
| 8 robots, shared map, 14 days | 463 kg oxide | 461 kg | 10 of 20 (p = 0.45) |

- **With no network, it clears the traffic and gains nothing.** Haulers were blocked less on all 16 mines (35% of the time, down from 50%), and diggers dug more. But the extra rock was nearly all waste: 19% more waste, 2% more ore. We haven't traced why.
- **With 8 robots there's no crowd to avoid,** so the rule makes no difference.
- **With this rule on, a network may be worth having.** On the same 16 mines the shared map dug out 34.4% and the swarm with no network 32.0% (ahead on 4 of 16, p = 0.05). We didn't set out to test that, so treat it as a hint. Step 16 saw no difference, without the rule.

**Our predictions, written before the batch:**

| Prediction | Result |
|---|---|
| Fixing the bug digs out more metal | Leaning that way (+1.3 points), not settled |
| Leaving a busy pile cuts haulers' held-up time by a third or more | Right: 46% less time blocked |
| ...but the extra metal is too small to be sure of | **Wrong.** It's the clearest gain in the colony runs |
| Helping scouts halve their idle time and add less than 2 points | Right: idle falls from 53% to 14%, and nothing is gained |
| *Follow-up:* with no network the rule still pays, less than half as much, on at least 11 of 16 mines | **Wrong.** No gain we can measure, 10 of 16 |
| *Follow-up:* with 8 robots, no measurable difference | Right |

### Other figures from the step 10 check

**About half of our waste comes after the job is done.** On the median mine, 48% of the waste is dug after 80% of the ore metal has reached the plant. Stopping there would cut waste from 3.9 t to 1.9 t per tonne of ore, at the price of the last fifth of the metal. Among the step 9 setups with tethered diggers, the best only reached 3.6 t (3 haulers). All-battery fleets dug less waste, but mostly because they mined far less.

**Useful context, not modelled**
- **Cost.** Lucky Friday averages $188 per short ton over its remaining life (about $207 per tonne), of which mining and maintenance are two-thirds. Golden Chest's cut-off uses $170 per tonne ($95 mining with overheads, $22 fill, $15 haulage, $38 milling).
- **Real mines miss their models too.** In the first nine months of 2021, Lucky Friday's mill received 137% of the modelled tonnes at 75% of the modelled silver grade, for 103% of the silver. The auditors point to extra dilution and possibly to ore and waste being mixed up. Our swarm sends 12% of its ore to the waste pile by mistake.
- **Pace.** Lucky Friday mines downward about 30 m a year and drives 6.5 m of tunnel a day.
- **Productivity.** Our swarm delivers 1.8 t of ore per robot per day up to the 80% mark (0.45–3.7 across mines). Matching Golden Chest's tonnage at that rate would take about 60 robots.

**Still without a source:** the barren share of a vein (25%), the pinch-and-swell range, and the number of faults per slice.

**Which of those guesses matter?** Each was changed on its own over the same 20 mines for 14 days (`scripts/step10.py`; medians, each mine compared with itself):

| Guess | Changed to | Waste per t of ore, end (default 3.8) | More waste than default on |
|---|---|---|---|
| Barren share, 25% | 10% | 3.2 | 1 of 20 mines (p < 0.001) |
| | 40% | 4.9 | 19 of 20 (p = 0.001) |
| Faults, 2 per slice | 0 | 3.9 | 11 of 20 (no clear effect) |
| | 4 | 3.9 | 10 of 20 (no clear effect) |
| Field XRF, well calibrated | poorly calibrated | 3.9 | 15 of 20 (p = 0.07, small) |

So the barren share is the number to find a source for: how much of a real vein is too poor to mine. Fault count makes little difference here. The pinch-and-swell range hasn't been tested. These runs don't have the ring lock-up fix (step 11).

**Reading notes.** The Lucky Friday, Golden Chest and XRF figures were read in the documents themselves. The Bokan leaching figures come from the thesis abstract only. Lathrop et al. print two different coefficients (0.3 in the abstract, 0.03 in the results). We use 0.03, because it is the one that agrees with their own data for 50 m faults.

## Steps still to come

- **Fix the head-on deadlock** between tethered diggers (step 9), then re-run the fragile mines and judge the fix on the worst case.
- **A tethered drill.** 8 m holes help and a battery scout can't manage 15 m ([step 14](#step-14-find-the-vein-with-drills-not-tunnels)). A cable-fed drill could, at the price of mobility.
- **Stop on time.** With its own map the swarm still digs until about the last day ([step 12](#step-12-is-it-worth-digging-any-further)). One framing: a newsvendor trade-off between the cost of stopping too early (ore left behind) and of mining too long (waste broken, robot-days).
- **Decide the default.** Lean digging and the bet are options for now. Making them the default means re-running the headline results.
- **Dust.** Let digging shorten the lidar's range near the face, where beacons may earn their keep. Then repeat the no-GPS, no-network runs at 10% drift.
- **A harsher, honest plant:** hot acid leaching, with its heat and acid priced in (step 10).
- **Firm up what still has no source:** barren share, pinch and swell, faults per slice.
- **Playable demo on the realistic model.**
