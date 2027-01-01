# 3D replay (Godot 4)

A 3D replay of the Python simulation: one week of the realistic model (seed 42), carved out of a 30 m × 20 m slice of rock as the swarm digs it.

![3D replay: overview, a digger cutting the face, a hauler loading, the swarm's belief map, the hidden vein](../media/godot/swarm_3d.webp)

**Python is the source of truth.** The 3D view doesn't simulate anything. It reads the replay file the Python run writes and shows what the log says happened, minute by minute:
- which rock was dug and when;
- where every robot was and what it was doing;
- muck piles, beacons and pheromone strengths;
- radio links, probe holes and the swarm's belief maps;
- the operations KPIs.

The physics you see is cosmetic and feeds nothing back into the numbers:
- the wall retreating as a digger cuts it (the pace is real: the log says when cutting started and when the block broke);
- the last slab cracking into pieces that fit together, then collapsing: a few big blocks in hard rock, many small ones in weak rock. It only shows when the camera is close;
- sparks and dust;
- chunks flying into a hauler's bucket;
- the bucket tipping at the portal.

## Run it

1. Install [Godot 4](https://godotengine.org/download) (built and tested with 4.8 on an M4 MacBook Pro, Forward+ renderer).
2. Open `godot/project.godot` in Godot and press **Play** (F5), or from a terminal:

```bash
/Applications/Godot.app/Contents/MacOS/Godot --path godot
```

Four replay files are committed (about 0.5 to 1.2 MB each), so it runs out of the box. Three are the same mine: exact positions and a shared map; no GPS and no network, with beacons only; and the same with lidar. The fourth is a colony: 32 robots for three days on a mine four times the size, with no GPS and no network. Press **R** to switch.

## Controls

| Key / mouse | Does |
|---|---|
| Space | play / pause |
| ← / → | back / forward one hour |
| [ / ] (or − / =) | slower / faster, from 0.5 min/s up to 1 day/s |
| F or Tab | inspect the next robot (chase camera) |
| Click a robot | inspect it, in the mine or in the fleet list: why it chose its rock, where it thinks it is, who it can hear, and the map it works from |
| R | switch between the four runs |
| Esc | back to the overview |
| Right-drag · Shift/middle-drag · wheel | orbit · pan · zoom |
| 1–0 | map layers (below) |
| C | slow cinematic orbit |
| M / N | music on/off / all sound on/off |
| H | hide the HUD |

## Map layers

| Key | Layer | What it shows |
|---|---|---|
| 1 | True veins | The real ore, glowing amber. The robots never see this. |
| 2 | Swarm belief | The shared Gaussian-process grade map, painted on the rock (dark = barren, amber = believed ore, 0.1–1.2 % TREO). |
| 3 | Uncertainty | Pale fog where the map is still unsure. It lifts as scouts probe and diggers cut. |
| 4 | Beacons + pheromones | Dropped beacons. The amber ring around a beacon is the strength of the "this way to ore" trail. |
| 5 | Radio links | The beacon mesh back to the portal radio. A red X marks a beacon cut off from the portal. |
| 6 | Probe holes | The scouts' drill holes, gold where they crossed ore. |
| 7 | Tether cables | The diggers run on cable power. Each cable follows the drifts back to the portal, the same path length the simulation limits. |
| 8 | X-ray rock | Sinks barren rock so the ore stands up in 3D. |
| 9 | Backfill | Mined-out drifts refilled: loose waste rock (most of it), or cemented paste held by a hazard-striped bulkhead. Fill sits lower than the rock so a filled drift reads at a glance. |
| 0 | Robot tags | Id and battery for each robot. |
| L | Lidar | Click a robot in a lidar run: dots where its laser lands. The bright ring is the one flat plane the simulation uses; the dimmer rings show what a real multi-ring scanner would also see. |
| O | Lights out | Turns the studio lighting off. The robots need no tunnel lights. |

## What's on screen

![The full view: clock and speed, map layers, operations KPIs, fleet list and the timeline](../media/godot/overview.png)

- **Rock.** One block per 0.5 m cell, carved as the log says.
  - **Colour shows rock strength,** from the simulation's hidden strength field: crumbly brown vein margins, jointed vein rock, blue-grey granite, and darker granite too strong to cut. Boundaries between rock types blend naturally instead of following the 0.5 m grid.
  - **Surface detail is procedural:** mineral grain, fractures (dense in weak rock, sparse in strong rock), horizontal grooves left by the cutter drum, and damp walls near the floor.
  - **From above, the slab reads as fractured bedrock:** an irregular crack network at three scales (long master fractures, main blocks, small breaks in weak rock). Cracks wander, branch and stop instead of crossing in a grid, and blocks are slightly elongated along the vein trend. Blocks differ slightly in tone and tilt, and thin pale veinlets cross the slab.
  - **Walls break back into the rock, never into the drift,** so every drift keeps the simulation's full 0.5 m width. Corners are rounded off instead of stepping in 0.5 m squares.
  - **Grade stays hidden** unless a layer shows it. The one exception is honey-brown glints of ore mineral on walls the swarm has already exposed, which is what the robots' face XRF reads.
- **Backfill.** Mined-out drifts are refilled, as in drift-and-fill mining.
  - **Waste rock** (210 of the 220 filled cells): loose, angular broken rock with fines and loose stones on top, slumping into a rubble face where it meets an open drift.
  - **Cemented paste** (10 cells): flat poured fill held by a shotcrete bulkhead with a hazard band.
  - The fill meets the broken rock walls exactly (both shaders share one wall function) and sits at 60% of drift height.
- **Broken rock.**
  - Loose gravel lies along the walls of every drift, more of it in crumbly rock.
  - Muck piles are heaps of stones sized by the tonnes in the log, and they shrink as haulers load them.
  - When a cell breaks, crumbly rock comes off in many small pieces with a spill of gravel, while strong rock breaks into a few blocks and throws more sparks.
- **Robots.** Original industrial designs, sized to the simulation: gunmetal armour, blackened-steel plates, hazard-striped trim, brass hubs and rams, light bars and status strips.

  ![Meet the fleet: hauler, digger and scout](../media/godot/fleet.jpg)

  | Robot | Size (W × L × H) | Design |
  |---|---|---|
  | Scout | 0.31 × 0.42 × 0.42 m | Four wheels, a gamma-sensor mast, and a probe drill on a side rail |
  | Digger | 0.37 × 0.74 × 0.37 m | Tracks under armoured skirts, a cutter drum on a boom, a face-XRF sensor turret, and the reel for its power cable |
  | Hauler | 0.35 × 0.56 × 0.41 m | Six wheels on a battery chassis, and a tipping ore hold (~0.035 m³ level, ~0.085 t heaped; the simulation's haul is 0.1 t) |

  The drifts are 0.5 m wide and 0.7 m tall, so each machine has a few centimetres of clearance each side and about 0.3 m of headroom. The glowing strips on the hull show each robot's state, in the same colours as the 2D GIF. Between logged minutes, robots move along the open drifts (A* on the tunnel grid).
- **Portal.** The yard with painted safety lines, its charging bays (the charger strip turns green while a robot charges) and a hatched no-go zone under the dump hopper. The decline climbs to the surface between hazard-striped curbs under steel arch sets with lamps, with a yellow ventilation duct, to a concrete portal headwall. On the surface pad stands the leach column (the "fungus garden"); its liquid level rises with oxide recovered.
- **HUD.**
  - Clock and speed.
  - The operations KPIs: oxide, ore and waste with dilution, plant recovery, map known, ore found, charger queue, beacons.
  - The fleet list.
  - The layer toggles and the timeline.

## Rebuild the pieces

Everything is generated by scripts in this repo. Nothing is downloaded, so there are no third-party assets or licences to track.

```bash
venv/bin/python scripts/export_replay.py --seed 42 --days 7                 # the replay file (~2 min)
venv/bin/python godot/tools/make_audio.py                                   # sound effects + music loop (numpy synthesis)
/Applications/Blender.app/Contents/MacOS/Blender -b -P godot/tools/make_robots.py   # robot models (.glb)
godot/tools/shot.sh /abs/path/out.png --tick=2655 --cam=follow:1 --layers=+veins   # one screenshot
godot/tools/shot.sh /abs/path/fleet.png --showroom --nohud --cam=orbit:-168,-18,2.0,99.5,19.0   # "meet the fleet" still
/Applications/Godot.app/Contents/MacOS/Godot --path godot -- --smoke --mute       # click through 150 random seeks, speeds, layers and follows, then quit
```

**Demo video.** `--reel` plays a scripted 49-second tour with captions, `--reel=story` a 62-second one about robots with no GPS and no network, and `--reel=colony` a 36-second one with 32 robots. Godot's Movie Maker records it, and a small AVFoundation script turns the frames and the soundtrack into an MP4, so no ffmpeg is needed:

```bash
cd godot
/Applications/Godot.app/Contents/MacOS/Godot --path . --write-movie render/frames/f.png --fixed-fps 30 -- --reel
swiftc -O -o render/encode_mp4 tools/encode_mp4.swift
render/encode_mp4 render/frames 30 render/out/swarm_3d_demo.mp4 render/frames/f.wav 0 99999 4.5 h264
```

## Code map

| File | Does |
|---|---|
| [scripts/replay.gd](scripts/replay.gd) | Loads the replay; answers "what was true at minute t?" |
| [scripts/world.gd](scripts/world.gd) | Rock and backfill blocks carved as the log says, the pedestal, the portal and decline |
| [shaders/rock.gdshader](shaders/rock.gdshader) | Rock: walls broken back from open drifts, strength colours, grain, fractures, ore glints, and the vein, belief and fog layers |
| [shaders/mine_common.gdshaderinc](shaders/mine_common.gdshaderinc) | Shared by rock and fill: noise, and where a drift wall ends up (rounded corners, broken back into the rock) |
| [shaders/drift_floor.gdshader](shaders/drift_floor.gdshader), [shaders/fill.gdshader](shaders/fill.gdshader) | Wet drift floor; backfill (loose waste rock, or cemented paste behind a bulkhead) |
| [scripts/robots.gd](scripts/robots.gd) | Robot models, motion along the drifts, status lamps, moving parts |
| [scripts/overlays.gd](scripts/overlays.gd) | Beacons and pheromone rings, radio links, probe holes, tether cables, the belief texture |
| [scripts/effects.gd](scripts/effects.gd) | Cosmetic physics: rock chunks, gravel spills, stone heaps, sparks, dust, loading, dumping, the leach column |
| [scripts/showroom.gd](scripts/showroom.gd) | `--showroom`: the three robot models on a lit pad |
| [scripts/audio.gd](scripts/audio.gd) | Music, room tone, cutter and drill loops on the machines, impacts |
| [scripts/hud.gd](scripts/hud.gd) | Clock, KPIs, fleet list, layer toggles, timeline, captions |
| [scripts/main.gd](scripts/main.gd) | Wires it together; keys, command-line options, the demo reel |

## Honest notes

- **This is a Godot proof of concept for speed, not Unreal.** Unreal Engine is the planned next step for a photoreal version.
- **Same model, same limits.** The numbers are the realistic model's, so its [honest limits](../docs/results.md#honest-limits) apply: illustrative values, a 2D slice shown as a diorama, perfect positioning.
- **Diorama view.** The drift roof is cut away so you can see into the 0.5 m × 0.7 m drifts, and the robot models are sized to fit them (table above).
- **The robot designs are concepts.** No machine this small exists yet (see the [scale sheet](../docs/scale_sheet.md)). The models show what each role needs (tracks and a cutter, a cable reel, an ore hold, sensors), not an engineered design.
- **Hauler moves are realistic and therefore fast.** At about 45 m a minute a hauler crosses the slice in under a minute of mine time, so slow the replay down (`[`) and follow one (`F`) to watch a trip.
