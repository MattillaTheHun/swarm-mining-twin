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

Rock breaking is still the classic placeholder: 2 minutes and 0.12 kWh per cell. It becomes realistic in step 2.

## Steps still to come

- **Step 2:** rock-strength field; breaking energy and rate by rock class.
- **Step 3:** power modes (tethered diggers, battery haulers and scouts; battery-only, 2030 battery and tether-only as switches).
- **Step 4:** drift-and-fill ground control (open-span limit, backfill modes, extraction vs. benchmarks).
- **Step 5:** surface-only XRF, gamma for scouts, sorting on measured grade, misclassification measures.
- **Step 6:** beacons that link along tunnels, fade at corners and don't pass through rock.
