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

## Steps still to come

- **Step 3:** power modes (tethered diggers, battery haulers and scouts; battery-only, 2030 battery and tether-only as switches).
- **Step 4:** drift-and-fill ground control (open-span limit, backfill modes, extraction vs. benchmarks).
- **Step 5:** surface-only XRF, gamma for scouts, sorting on measured grade, misclassification measures.
- **Step 6:** beacons that link along tunnels, fade at corners and don't pass through rock.
