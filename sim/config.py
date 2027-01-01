"""All simulation parameters in one place.

Two presets:
- SimConfig()            "classic": the original illustrative model. It reproduces
                         every published result exactly (the defaults below).
- SimConfig.realistic()  the realism pass: physical scale, energy, timing and
                         sensing taken from the sourced scale sheet
                         (docs/scale_sheet.md). Still illustrative, but each
                         number traces to a source or a flagged estimate.

Units are noted next to each field. Time: 1 tick = 1 minute. The default run is
48 hours (four 12-hour shifts).
"""
from dataclasses import dataclass, asdict


# The kinder world that steps 1-8 of the realism pass ran in: smooth veins with one beside the portal,
# probe results that came back instantly and unbiased, and the old error model that biased the map low.
# Scripts that reproduce those steps' published numbers pass it on top of the realistic preset.
KIND_WORLD = dict(geology="smooth", vein_near_portal=True, probe_assay="instant", noise_floor_grade=0.0)


@dataclass
class SimConfig:
    # --- run -------------------------------------------------------------
    seed: int = 42
    ticks: int = 2880                 # 48 hours = four 12-hour shifts
    frame_every: int = 15             # keep a render snapshot every N ticks

    # --- mine ------------------------------------------------------------
    width: int = 60                   # cells; 1 cell ~ 0.5 m square of robot-sized drift (~0.7 m tall)
    height: int = 40                  # so the model is a 30 m x 20 m slice of a vein system
    n_veins: int = 4
    background_grade: float = 0.04    # % TREO in host rock
    vein_grade_min: float = 0.9       # peak % TREO of a vein
    vein_grade_max: float = 2.4
    vein_sigma: float = 1.1           # vein half-width (cells, Gaussian sigma)
    cell_tonnes: float = 0.5          # tonnes per excavated cell (0.5 x 0.5 x 0.7 m x 2.7 t/m3)
    cutoff_grade: float = 0.30        # % TREO; loads below this go to waste
    carbonate_zones: int = 2          # poorly-leaching zones, each centred on a vein
    carbonate_strength: float = 0.45  # how much a zone cuts leachability at its centre
    start_drift_len: int = 9          # cells of pre-existing access drift (2 lanes wide)

    # --- fleet & energy (battery in % of capacity) -----------------------
    n_robots: int = 8
    scout_fraction: float = 0.25      # share of robots with the high-kappa "scout" role
    n_bays: int = 1                   # charging bays at the portal
    battery_kwh: float = 4.0          # usable pack size, for kWh accounting
    move_cost: float = 0.40           # % battery per cell moved
    dig_cost: float = 1.50            # % battery per tick of digging
    idle_cost: float = 0.03           # % battery per tick idle / waiting
    charge_rate: float = 3.5          # % battery per tick on a bay
    charge_target: float = 98.0       # leave the bay at this level
    battery_margin: float = 8.0       # safety reserve when deciding to go home
    dig_ticks: int = 2                # ticks to excavate one cell
    bucket_cells: int = 4             # cells of rock per haul trip

    # --- collisions ------------------------------------------------------
    replan_after: int = 4             # blocked ticks before choosing a new target
    swap_after: int = 3               # head-on blocked ticks before squeezing past
    resolve_cycles: bool = False      # realism: a ring of 3+ robots each waiting on the next all step at once
    swap_relocating: bool = False     # step 10 fix: a digger re-routing its cable still lets a head-on robot past.
                                      # Off reproduces steps 1-9, where two such diggers could block a drift for good
    keep_trying: bool = False         # step 16 fix: robots in each other's way sort it out within the minute. Off
                                      # reproduces steps 1-15, where everyone still waiting at a moment when nobody
                                      # could move lost the rest of that minute
    ring_relocating: bool = False     # step 11 fix: the same digger can also take part in clearing a ring of robots

    # --- sensing & GP belief --------------------------------------------
    sensor_range: float = 2.0         # cells
    sensor_noise: float = 0.18        # % TREO, std of one reading
    sensor_bias_std: float = 0.04     # % TREO, per-robot calibration bias
    assay_noise: float = 0.03         # % TREO, std of the assay on dug rock
    gp_prior_mean: float = 0.15       # % TREO, what we assume before any data
    gp_signal_std: float = 0.55       # % TREO, how far grades swing from the prior
    gp_length_scale: float = 1.8      # cells, how far one reading "informs" neighbours
    gp_refit_every: int = 10          # ticks between GP refits
    gp_max_points: int = 1600         # cap on observed cells used in a refit
    confident_std: float = 0.20       # % TREO; a cell is "known" below this std

    # --- decision rule (the ant rules) ----------------------------------
    kappa_scout: float = 2.0          # UCB weight on uncertainty for scouts
    kappa_forager: float = 0.3        # ... and for foragers
    lookahead: int = 4                # cells: faces are valued by the best rock behind them
    lookahead_discount: float = 0.8   # 0 = off: dig a barren face only as part of a drive the bet has paid for (step 13)
    travel_weight: float = 0.006      # % TREO-equivalent per cell of travel
    toll_by_time: str = ""            # step 15: whose travel is priced per minute, not per cell: "" | "scouts" | "all"
    crowd_radius: float = 4.0         # cells
    crowd_penalty: float = 0.25       # per other robot targeting a nearby face
    pheromone_weight: float = 0.80    # % TREO-equivalent per unit of pheromone (recruitment)
    widen_penalty: float = 0.15       # per extra neighbouring tunnel cell: keep drifts narrow in waste
    forager_min_score: float = 0.30   # foragers only leave the nest for faces scoring above this
    pheromone_opens_faces: bool = True  # smell alone can lift a face over that bar (classic). False: it
                                        # only ranks faces the map already rates worth digging (step 7)

    # --- step 8: honest exploration (defaults reproduce step 7) -------------
    geology: str = "smooth"           # "rough": fault offsets, barren gaps, pinch-and-swell, nugget scatter
    vein_near_portal: bool = True     # vein 0 is placed near the access drift (a step 1-7 convenience)
    n_faults: int = 2                 # straight faults crossing the slice; each shifts the veins beyond it
    fault_offset_cells: tuple = (2.0, 6.0)   # 1-3 m of offset per fault
    barren_share: float = 0.25        # share of each vein's strike that is barren (below cut-off)
    pinch_swell_logsd: float = 0.35   # vein width varies along strike
    nugget_logsd: float = 0.35        # cell-to-cell grade scatter inside a vein (short-range "nugget")
    probe_assay: str = "instant"      # "pxrf": noisy chips read on the spot with an uncalibrated offset;
                                      # "lab": cuttings bagged and assayed, back after lab_delay_ticks
    probe_pxrf_logsd: float = 0.25    # unprepared chips (vs 0.10 for "instant")
    probe_pxrf_bias_sd: float = 0.15  # each scout's chip reading is off by its own factor (log sd)
    surface_hole_spacing_m: float = 0.0   # > 0: surface drill holes, aimed at the veins, pierce the slice
    surface_hole_aim_sd_cells: float = 2.0  # how far a hole lands from the vein it was aimed at
    noise_floor_grade: float = 0.0    # a reading's error is rel x max(reading, this). 0 (old): a low reading
                                      # looks precise and outvotes a high one, biasing the map low

    # --- beacons ("digital pheromones") ---------------------------------
    beacon_spacing: float = 6.0       # drop a beacon if none is this close
    beacon_range: float = 3.0         # BLE/UWB read/write range (cells)
    pheromone_tau: float = 90.0       # ticks; evaporation time constant
    pheromone_trail_len: float = 15.0 # cells; deposit fades with distance from the face
    pheromone_deposit: float = 0.12   # share of the load grade written per step while hauling
    gossip_rate: float = 0.05         # share of difference exchanged with neighbour beacons

    # --- leach column & feedback loop ("fungus garden") -----------------
    feedback: bool = True             # learn recovery from batch results
    leach_temp_c: float = 35.0
    leach_ph: float = 1.8
    leach_hours: float = 24.0         # residence time
    leach_delay_ticks: int = 60       # batch result arrives this long after feeding
    leach_noise: float = 0.03         # std of a measured batch recovery
    recovery_prior: float = 0.70      # assumed recovery before any results
    recovery_signal_std: float = 0.20
    recovery_length_scale: float = 5.0
    slurry_water_ratio: float = 2.0   # t water per t ore
    ambient_c: float = 15.0
    heat_recovery: float = 0.0        # fraction of heating energy recovered

    # --- realism pass (defaults = classic behaviour) ----------------------
    preset: str = "classic"
    cells_per_tick: int = 1           # travel speed: cells moved per 1-min tick (classic 0.5 m/min)
    payload_t: float = 0.0            # tonnes per haul trip; 0 = classic whole-cell buckets
    portal_haul_ticks: int = 0        # round trip from the slice to the surface dump (off-map leg)
    portal_leg_cost: float = 0.0      # % battery for that off-map leg
    # rock strength: a third hidden field (UCS, MPa) that sets dig time and energy per cell
    rock_field: bool = False
    ucs_host_mpa: float = 165.0       # massive host rock (150-200+ MPa)
    ucs_vein_mpa: float = 100.0       # jointed vein (50-150 MPa)
    ucs_margin_mpa: float = 35.0      # weak altered vein margin (<50 MPa)
    vein_core_cells: float = 1.5      # distance from a vein's centre line counted as vein rock
    vein_margin_cells: float = 3.5    # ... and as the weak altered margin beyond it
    ucs_logsd: float = 0.20           # smooth natural variation (log-normal)
    ucs_corr_cells: float = 3.0       # how patchy that variation is
    ucs_max_cuttable: float = 200.0   # stronger rock can't be cut by a small robot
    dig_curve_ucs: tuple = (35.0, 100.0, 175.0)    # MPa anchors (class mid-points)
    dig_curve_ticks: tuple = (3.0, 20.0, 120.0)    # minutes to break one cell at each anchor
    dig_curve_kwh: tuple = (0.75, 5.0, 8.75)       # kWh to break one cell at each anchor
    tool_kw: float = 15.0             # peak draw of the breaking tool
    dig_time_weight: float = 0.003    # % TREO-equivalent per expected minute of breaking (face choice)
    hardness_prior_ticks: float = 120.0   # until measured, assume rock is as hard as the host
    hardness_signal_std: float = 1.0      # log-minutes
    hardness_length_scale: float = 2.0    # cells
    hardness_noise: float = 0.10          # log-minutes, measure-while-digging error
    uncuttable_ticks_cap: float = 600.0   # how an uncuttable cell enters the hardness map
    # power and roles (step 3): diggers break rock, haulers move muck, scouts explore
    power_mode: str = "battery"       # "battery" | "battery_2030" | "hybrid" (tethered diggers)
    n_diggers: int = 0                # 0 = classic generalists that dig and haul their own rock
    face_muck_cap_t: float = 1.0      # broken rock a digger can leave behind before it must wait (~2 cells)
    muck_wip_cap_t: float = 0.0       # pull system: no development digging while this much rock awaits haulage (0 = off)
    tether_len_m: float = 150.0       # cable on the reel; tethered work stays within this path length
    tether_exclusion_cells: float = 6.0   # tethered machines keep apart so cables don't tangle
    tether_relocate_cells: int = 10   # a move longer than this means re-routing the cable ...
    tether_relocate_ticks: int = 10   # ... which takes this long
    # ground control (step 4): a maximum open span tied to rock strength, and backfill
    cell_m: float = 0.5               # plan size of one cell
    span_rule: bool = False           # refuse digs that open a roof wider than the rock can hold
    span_curve_ucs: tuple = (35.0, 100.0, 165.0)   # MPa anchors (weak margin, vein, host)
    span_curve_m: tuple = (1.75, 3.0, 5.0)         # max unsupported span at each anchor (UBC/NIOSH cases)
    backfill: str = "none"            # "none" (haul all waste out) | "waste" | "cemented_waste"
    fill_density_ratio: float = 0.70  # placed fill is looser than rock: t of fill per t of void
    fill_idle_ticks: int = 120        # a drift unused this long, with nothing left to dig beside it, is filled
    fill_max_pending_waste: int = 4   # voids barricaded and waiting for waste rock at once
    fill_max_pending_cemented: int = 2    # ... and waiting for the paste line
    paste_pour_ticks: int = 30        # barricade + pour + flush, per cell, on the one paste line
    binder_frac: float = 0.05         # cement share of paste fill (3-7% typical)
    fill_cure_ticks: int = 4320       # cemented fill cures this long before mining beside it (3 days)
    fill_dilution: float = 0.05       # share of a cell's tonnes that sloughs in from cemented fill beside it
    # sensing and grade control (step 5): surface-only XRF, gamma, probe holes, delayed lab assays
    sensing: str = "classic"          # "classic" (reads 2 cells through rock) | "realistic"
    xrf_logsd: float = 0.22           # relative error of one face reading (mineral patchiness dominates)
    xrf_surface_bias: float = -0.07   # moisture and dust read low (log)
    xrf_robot_bias_sd: float = 0.08   # each analyser's own calibration offset (log)
    xrf_lod: float = 0.05             # % TREO; below this, "below detection"
    bucket_xrf_logsd: float = 0.20    # hauler's bucket analyser on broken rock
    gamma_radius_cells: float = 2.5   # natural gamma sees the first layer of wall within ~1.25 m
    gamma_ratio_logsd: float = 0.5    # hidden Th/REE ratio varies in patches (monazite vs bastnaesite)
    gamma_ratio_corr_cells: float = 15.0
    gamma_background: float = 0.03    # % TREO-equivalent counts from background
    gamma_count_rel: float = 0.05     # counting noise of a 1-minute count
    gamma_spread_rel: float = 0.30    # one cell vs the footprint average it shares
    probe_len_cells: int = 8          # 4 m probe hole
    scouts_haul: bool = False         # step 18: a scout with no hole worth drilling carries rock instead of waiting
    scout_tops_up: bool = False       # step 14: a scout at the base that can't afford its next hole charges, not waits
    probe_ticks_per_cell: int = 4     # ~30 min per hole
    probe_kwh_per_cell: float = 0.12  # ~1 kWh per hole
    probe_smear: tuple = (0.2, 0.6, 0.2)   # cuttings mix with the intervals either side
    probe_logsd: float = 0.10
    probe_rel_sd: float = 0.15        # what the map assumes: noise + smear
    probe_hardness_noise: float = 0.30    # log-minutes: drilling rate as a rock-strength reading
    lab_rel_sd: float = 0.07          # lab assay precision
    lab_delay_ticks: int = 2160       # results come back 36 h after the cell is dug
    lab_fusion: str = "full"          # "full": labs feed the map and calibrate the XRF | "map" | "off"
    scout_probes: bool = True         # scouts drill probe holes (False: they break rock as light diggers)
    # radio along the tunnels (step 6): a small decibel link budget instead of straight-line ranges
    radio: str = "classic"            # "classic" (ranges through rock) | "tunnel" (link budget along drifts)
    radio_budget_db: float = 75.0     # usable BLE path loss: 0 dBm out, -95 dBm sensitivity, antennas, fade margin
    radio_l0_db: float = 50.0         # loss over the first metre (free space plus near-zone and floor effects)
    radio_tunnel_db_m: float = 1.5    # loss per metre along a 0.5 x 0.7 m drift (2.4 GHz, rough walls)
    radio_rock_db_m: float = 30.0     # loss per metre of damp hard rock on the straight line
    radio_mesh_every: int = 30        # ticks between checks of who can reach the portal through the beacons
    # who knows what, and when (step 7)
    comms: str = "ideal"              # "ideal": every reading reaches the shared map at once |
                                      # "portal": readings travel over the beacon mesh to the portal's map;
                                      # a robot out of contact holds its readings and decides on its last copy
                                      # "swarm" (step 11): no network. A robot knows what it saw or was told
                                      # face to face; beacons carry only pheromone and a position
                                      # "boss" (step 17): one controller at the portal holds the only map and gives
                                      # every job. A robot it can't reach finishes its job and comes back for orders
    boss_jobs_ahead: int = 0          # ... after this many more jobs, chosen from the controller's last map (a job list)
    jam_share: float = 0.0            # step 17: share of the run during which radio is jammed ...
    jam_block_ticks: int = 120        # ... in spells this long
    jam_range_cells: float = 2.0      # while jammed, robots can only talk when this close (1 m)
    swarm_refit_every: int = 20       # ticks between rebuilds of one robot's own map
    news_ttl_ticks: int = 240         # news of another robot older than this is ignored
    sight_cells: float = 6.0          # a robot sees broken rock this far along a clear drift (3 m)
    max_at_pile: int = 0              # step 18: a hauler skips a pile this many others are already coming for (0 = off)
    patrol_wait_ticks: int = 20       # a hauler with no known work waits this long at the nest, then goes looking
    # knowing where you are (step 11): no GPS underground
    localization: str = "perfect"     # "perfect" | "dead_reckoning" | "beacons" (dead reckoning + Kalman fixes)
                                      # | "lidar" (fixes from the tunnel walls) | "fusion" (lidar + beacons)
    drift_pct: float = 3.0            # wheels + gyro: typical miss, % of distance driven (0.6-2.3% on firm ground,
    drift_ref_m: float = 50.0         # ... 10%+ for wheels alone on rough ground), at this distance
    range_sd_m: float = 0.15          # UWB ranging error, clear line of sight (estimate: cm in labs, dm in mines)
    proximity_sd_m: float = 0.20      # fix when passing right over a beacon (estimate)
    max_anchors: int = 4              # beacons ranged to per fix
    lidar_range_m: float = 10.0       # how far the laser scanner sees along a drift (estimate; dust shortens it)
    lidar_wall_sd_m: float = 0.10     # how well one patch of rough wall matches the map (estimate)
    lidar_map_sd_m: float = 0.05      # a scan can't be better than the map it is matched to (estimate)
    position_grade_logsd: float = 1.2     # how much log-grade varies near ore (measured on the generated mines)
    # is it worth digging any further? (step 12, sim/search.py)
    weigh_the_bet: bool = False       # True: a digger with no ore in reach drives where the bet is best, or stops
    waste_per_ore: float = 6.0        # t of waste one t of ore pays for (the break-even; illustrative, swept)
    ore_share_prior: float = 0.05     # the geologist's guess: this share of unexplored rock is ore ...
    ore_share_weight: float = 400.0   # ... held as firmly as if it came from 400 surveyed cells (100 m2)
    unknown_std: float = 0.7          # a cell counts as unexplored while its doubt is above 70% of knowing nothing
    aim_at_ore: bool = False          # the bet's target must be ore or unexplored rock itself, not barren rock near ore
    survey_first: bool = False        # True: also wait while the scouts still have a hole worth drilling
    hole_min_score: float = 0.30      # a hole teaching less than this (mean doubt along it) isn't worth waiting for
    # robots that break down (step 15)
    robot_losses: tuple = ()          # ((tick, robot id), ...): it stops there for good and blocks its drift
    shove_ticks: int = 5              # minutes to shove a wreck one cell back in a one-lane drift (estimate)
    clear_wrecks: bool = False        # True: like ants with their dead, tow it once to a spot in nobody's way
    tow_cells_per_min: int = 20       # towing speed, about a fifth of normal travel (estimate); there and back
    perfect_map: bool = False         # yardstick only: the swarm knows the true grades (what would a perfect survey save?)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def realistic(cls, **overrides):
        """Physically consistent scale for a ~0.5 m micro-miner (a research concept;
        no commercial machine this small exists). Values and their sources: docs/scale_sheet.md.

        Step 1: robot scale, travel, payload, charging, haul leg. Step 2: rock-strength field.
        Step 3: roles (diggers, haulers, scouts) and power modes (hybrid, battery, battery_2030).
        Step 4: ground control (span limit + backfill: "none", "waste" or "cemented_waste").
        Step 5: realistic sensing and grade control (sensing="realistic"; "classic" for comparison).
        Step 6: radio that follows the tunnels (radio="tunnel"; "classic" for comparison).
        Step 7: the map lives at the portal and reaches robots over the beacons (comms="portal"; "ideal"),
        and trail smell only ranks faces the map already rates worth digging (pheromone_opens_faces=False).
        Step 9 (the re-baseline): step 8's honest world is the default. Rough geology with no vein placed
        beside the portal, probe chips read by portable XRF, and the map no longer biased low. Steps 1-8
        ran in the kinder world; pass **KIND_WORLD to get it back.
        """
        cell_m = cls.cell_m
        speed_m_s = 0.75                  # loaded tramming speed; small loaders/robots 0.5-1.5 m/s (estimate)
        wh_per_m = 0.2                    # travel energy for a ~0.3 t robot; 0.1-0.3 Wh/m (estimate)
        haul_leg_m = 100.0                # slice -> surface dump, one way (estimate, 50-300 m)
        mode = overrides.get("power_mode", "hybrid")
        # "battery 2030": +25% energy at the same pack mass and 1C charging (flagged projection)
        battery_kwh = overrides.get("battery_kwh", cls.battery_kwh * (1.25 if mode == "battery_2030" else 1.0))
        charge_c = 1.0 if mode == "battery_2030" else 0.75
        pct_per_wh = 100.0 / (battery_kwh * 1000.0)
        values = dict(
            preset="realistic",
            cell_tonnes=0.47,             # 0.5 x 0.5 x 0.7 m at 2.7 t/m3 (density assumed)
            cells_per_tick=int(round(speed_m_s * 60 / cell_m)),          # 90 cells per minute
            move_cost=wh_per_m * cell_m * pct_per_wh,                    # % battery per cell
            payload_t=0.10,               # ~0.1 t per trip for a ~0.5 m robot (estimate; 0.05-0.15)
            portal_haul_ticks=int(round(2 * haul_leg_m / speed_m_s / 60)),  # ~4 min round trip
            portal_leg_cost=2 * haul_leg_m * wh_per_m * pct_per_wh,
            battery_kwh=battery_kwh,
            charge_rate=charge_c * 100 / 60,  # 0.75C charging, % per minute (mining practice 0.5-0.9C)
            charge_target=90.0,           # stop at 90%: the slow top-up is skipped (vendor practice)
            rock_field=True,              # step 2: hidden rock strength sets dig time and energy
            power_mode=mode,              # step 3: tethered diggers + battery haulers and scouts
            n_diggers=2,                  # 8 robots = 2 scouts, 2 diggers, 4 haulers
            muck_wip_cap_t=3.0,           # diggers can out-break 4 haulers ~6x in weak rock: cap the backlog
            span_rule=True,               # step 4: the span limit replaces the soft "keep it narrow" nudge
            widen_penalty=0.0,
            backfill="cemented_waste",    # cemented paste in primary drifts, waste rock in secondary ones
            resolve_cycles=True,          # traffic: break circular waits in the two-lane access drift
            sensing="realistic",          # step 5: surface XRF, gamma, probes, bucket XRF, 36 h lab assays
            radio="tunnel",               # step 6: beacons link along drifts, not through rock
            comms="portal",               # step 7: the map lives at the portal; blackouts delay readings
            pheromone_opens_faces=False,  # step 7: trail smell ranks faces but can't open a waste face alone
            geology="rough",              # step 9: faults, barren gaps, pinch-and-swell, nugget scatter
            vein_near_portal=False,       # step 9: no vein is placed beside the access drift
            probe_assay="pxrf",           # step 9: probe chips read on the spot by portable XRF (noisy, biased)
            noise_floor_grade=0.15,       # step 9: a low reading no longer counts as precise (map not biased low)
        )
        values.update(overrides)
        return cls(**values)
