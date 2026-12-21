# Game vision: the 3D swarm mine

A good-looking 3D "factory game" view of the twin, where every hidden variable becomes something you can see. It will be built in Godot 4 first; Unreal is a later step toward a photoreal version.

## Ground rules
- **The simulation is the source of truth.** The 3D view replays the sim's per-tick log.
- **Effects are cosmetic only.** Dust, sparks, falling rock and debris physics never feed back into the numbers, so every result stays deterministic and defensible.
- **Every visual means something.** Colour, texture and glow come from the hidden fields, not decoration.
- **Mood:** minimalist industrial, with the calm of cozy procedural building games and the throughput overlays of factory-logistics games. Borrow the feel, not anyone's assets.

## Palette (shared with the 2D renderer, `viz/style.py`)
| Use | Colours |
|---|---|
| Background, rock, open tunnel | near-black `#0d0d0d`, rock `#20201e`, tunnel grey `#9a9a94` |
| Ore, low to high grade | amber ramp `#5a3d0a` → `#c98500` → `#fab219` → `#ffe9b0` |
| Uncertainty ("fog") | blue ramp `#104281` → `#3987e5` → `#9ec5f4` |
| Robot states | to face blue `#3987e5`, digging orange `#d95926`, hauling green `#199e70`, charging amber `#c98500`, queued pink `#d55181` |
| Robot bodies | safety yellow `#fab219` |

## Hidden fields made visible
| Hidden field | How it looks |
|---|---|
| Ore grade (% TREO) | Glowing amber veins in the rock: the richer, the brighter. Toggle between *what's really there* and *what the swarm believes*. |
| Uncertainty (GP std) | A cool blue fog that lifts as the swarm's map firms up. Watching the fog lift is watching the GP learn. |
| Rock strength | Texture and colour: weak altered margins are crumbly ochre with cracks, vein rock is jointed, massive host rock is dense blue-grey granite, uncuttable rock is near-black with glints. |
| Leachability | A tint on the ore: clean green-gold leaches well; rusty or chalky (carbonate) leaches poorly. |
| Thorium-to-REE ratio | A faint shimmer when a scout's gamma counter is running. |
| Backfill | Waste fill is grey rubble. Cemented paste is smooth and pale, and darkens as it cures over 3 days. |
| Muck piles | Heaps of broken rock, coloured by grade. |

## The robots
- **Scout:** small and nimble, with a drill mast and a sensor head. Its gamma counter blinks as it counts. Probe holes leave small bores that light up on the map as their cuttings are read.
- **Digger:** heavy and low, with a cutter drum and an orange tether cable trailing back toward the portal. Sparks and dust at the face.
- **Hauler:** a bucket that shows what it carries (amber for ore, grey for waste), with a scan flash when the bucket XRF reads the load.
- **All robots:** a state light in the state colours, a battery bar, headlamp cones in the dark drifts, and a soft glow while charging.

## Beacons and the radio network
- Small pucks with pulsing lights. A warm amber glow shows pheromone strength.
- Radio links as faint lines that drop out at corners: blue for a beacon with a route to the portal, orange for one cut off. Links visibly break when backfill seals a drift, then re-form when a robot repairs the chain.
- Data packets: readings flowing to the portal, and lab results flowing back 36 hours later.

## The portal and the plant
- **Charging bays** with a visible queue.
- **The leach column (the "fungus garden"):** a bubbling tank whose colour shifts as rare earths dissolve. Batch results ping back to the swarm.
- **The lab:** cells light up on the map as assay results come back.
- **The paste plant:** a paste line that pours into barricaded voids.

## Effects (cosmetic only)
- Dust plumes at cutters and dump points
- Sparks at the cutter
- Rock chunks falling as a cell breaks (rigid-body debris)
- Paste pouring and curing
- The bubbling leach column
- Blinking beacons and pulsing pheromone glow

## World and procedural generation
- Extrude the 2D grid into a 3D mine: 0.5 m cells and 0.7 m tall drifts, with the vein as a steep sheet.
- Procedural rock meshes (smoothed voxels or marching cubes) for organic tunnel walls.
- Later, several mining levels stacked down the vein and joined by a ramp, with the surface plant on top and harder rock and better machines deeper down (ideas backlog, "Many levels").

## Camera and interface
- Orbit and fly cameras, plus a follow-a-robot camera.
- An X-ray toggle for the hidden fields, and overlays for truth, belief, uncertainty, pheromone, radio and probe holes (the replay log carries every probe hole and surface drill hole). The GIF can't toggle, so it spreads overlays across panels instead.
- A heads-up display in the factory-game style: oxide recovered, fleet time split, charger queue, time in radio contact.
- A timeline scrubber for replay speed.

## What the replay needs from the sim log
Today the log has each tick's robot positions and states, dug and filled cells, and the grade field. The 3D view also needs:
- rock strength, leachability and the thorium ratio;
- beacons, links and routes;
- belief and uncertainty snapshots;
- muck piles;
- lab results and leach batches.

## Build order
1. Realism step 7: make realistic the default and regenerate the runs.
2. Godot replay: mine mesh, veins, the three robot types, beacons, and the heads-up display.
3. Polish: fog, overlays and effects.
4. Later: interactive controls, then Unreal.
