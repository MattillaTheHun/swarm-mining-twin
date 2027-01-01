"""KPIRecorder: one row per tick, written the way an operations review would read it."""
import numpy as np
from scipy.ndimage import maximum_filter

from .mine_map import FILL_CEMENT, FILL_NONE, FILL_PENDING, FILL_WASTE, dilate4
from .robot import ACTIVITIES

# Published extraction bands (docs/scale_sheet.md, step 4)
EXTRACTION_BENCHMARKS = {"cut_and_fill": (90, 95), "shrinkage": (85, 85), "room_and_pillar": (60, 75)}


class KPIRecorder:
    def __init__(self):
        self.rows = []
        self.swaps = 0
        self.held_up = 0.0          # robot-minutes spent wanting to move and not being able to
        self.map_metrics = {"map_confident_pct": 0.0, "ore_found_pct": 0.0, "map_rmse": np.nan}

    def update_map_metrics(self, mine, mean, std, cfg):
        area = ~mine.yard
        ore = mine.ore_mask() & area
        self.map_metrics = {
            "map_confident_pct": 100.0 * float((std[area] < cfg.confident_std).mean()),
            "ore_found_pct": 100.0 * float((mean[ore] >= cfg.cutoff_grade).mean()) if ore.any() else 0.0,
            "map_rmse": float(np.sqrt(((mean - mine.grade)[area] ** 2).mean())),
        }

    def record(self, sim):
        cfg, leach = sim.cfg, sim.leach
        acts = {a: 0 for a in ACTIVITIES}
        for r in sim.robots:
            acts["dig" if r.activity == "probe" else r.activity] += 1     # probe drilling books as digging
        robot_kwh = sum(r.energy_used for r in sim.robots) / 100.0 * cfg.battery_kwh / 0.9
        row = {
            "tick": sim.tick,
            "kg_treo": leach.recovered_kg,
            "metal_fed_kg": leach.metal_fed_kg,
            "ore_t": leach.ore_t,
            "waste_t": leach.waste_t,
            "cells_dug": sim.cells_dug,
            "queue_len": len(sim.swarm.queue),
            "beacons": len(sim.beacons),
            "robot_kwh": robot_kwh,
            "heat_kwh": leach.heat_kwh,
            "stranded": sum(r.state.value == "stranded" for r in sim.robots),
            **{f"n_{a}": n for a, n in acts.items()},
            **self.map_metrics,
        }
        self.rows.append(row)

    def series(self, key):
        return np.array([r[key] for r in self.rows])

    def summary(self, sim):
        cfg, leach, mine = sim.cfg, sim.leach, sim.mine
        last = self.rows[-1]
        robot_ticks = len(self.rows) * cfg.n_robots
        split = {a: round(100.0 * self.series(f"n_{a}").sum() / robot_ticks, 1) for a in ACTIVITIES}
        dug = mine.dug_tick >= 0
        ore = mine.ore_mask()
        total_kwh = last["robot_kwh"] + last["heat_kwh"]
        if cfg.n_diggers:
            total_kwh += sim.tether_kwh
        waits = sim.swarm.queue_waits
        hours = len(self.rows) / 60.0
        out = {
            "seed": cfg.seed,
            "robots": cfg.n_robots,
            "bays": cfg.n_bays,
            "feedback": cfg.feedback,
            "run_hours": round(hours, 1),
            "kg_treo_recovered": round(leach.recovered_kg, 2),
            "kg_treo_per_hour": round(leach.recovered_kg / hours, 2),
            "plant_recovery_pct": round(100.0 * leach.recovered_kg / leach.metal_fed_kg, 1) if leach.metal_fed_kg else 0.0,
            "cells_dug": int(dug.sum()),
            "ore_t": round(leach.ore_t, 2),
            "waste_t": round(leach.waste_t, 2),
            "dilution_pct": round(100.0 * leach.waste_t / max(leach.ore_t + leach.waste_t, 1e-9), 1),
            "deposit_ore_grade_pct": round(float(mine.grade[ore].mean()), 3),
            "run_of_mine_grade_pct": round(float(mine.grade[dug].mean()), 3) if dug.any() else 0.0,
            "plant_feed_grade_pct": round(leach.metal_fed_kg / 10.0 / leach.ore_t, 3) if leach.ore_t else 0.0,
            "ore_cells_mined_pct": round(100.0 * float((dug & ore).sum() / ore.sum()), 1),
            "fleet_time_split_pct": split,
            "charges": sim.swarm.charges,
            "avg_queue_wait_min": round(float(np.mean(waits)), 1) if waits else 0.0,
            "max_queue_len": int(self.series("queue_len").max()),
            "squeeze_pasts": self.swaps,
            "robot_kwh": round(last["robot_kwh"], 1),
            "heat_kwh": round(last["heat_kwh"], 1),
            "kwh_per_kg_treo": round(total_kwh / leach.recovered_kg, 2) if leach.recovered_kg else None,
            "beacons_dropped": last["beacons"],
            "map_confident_pct": round(last["map_confident_pct"], 1),
            "ore_found_pct": round(last["ore_found_pct"], 1),
            "map_rmse_pct_treo": round(last["map_rmse"], 3),
            "stranded_robots": last["stranded"],
        }
        if cfg.rock_field:          # realism-only keys (classic summary.json stays identical)
            out.update({
                "rock_breaking_kwh": round(sim.dig_kwh_total, 1),
                "avg_break_min_per_cell": round(float(mine.dig_need[dug & ~mine.yard].mean()), 1) if dug.any() else 0.0,
                "uncuttable_cells_found": sim.uncuttable_found,
            })
        if sim.ground:
            out["ground_control"] = ground_control_summary(sim)
        if sim.sensing:
            out["sensing"] = sensing_summary(sim)
        if sim.mesh is not None:
            out["comms"] = comms_summary(sim)
        if sim.knowledge is not None:
            out["swarm_knowledge"] = sim.knowledge.summary()
        if sim.loc is not None:
            out["localization"] = sim.loc.summary()
        if cfg.cells_per_tick > 1:
            # share of robot time really spent standing still behind another robot, counted in fractions of a minute
            out["held_up_pct"] = round(100.0 * self.held_up / robot_ticks, 2)
        if cfg.n_diggers:
            out["power_mode"] = cfg.power_mode
            out["tether_kwh"] = round(sim.tether_kwh, 1)
            out["role_time_split_pct"] = {
                role: {a: round(100.0 * n / sum(acts.values()), 1) for a, n in sorted(acts.items())}
                for role, acts in sim.role_ticks.items()}
        return out


def ground_control_summary(sim):
    """Step 4: how much of the ore the workings got, what was left in the walls, and where the waste went.

    - extraction_pct: ore-grade cells mined / ore-grade cells in place (whole slice; limited by run length).
    - extraction_worked_area_pct: the same, counting only ore within 1 m of the workings. This is the
      number to set against the published bands (cut-and-fill 90-95%, room-and-pillar 60-75%).
    - ore_in_walls: ore still in the rock beside the workings, split by why it hasn't been mined.
    """
    cfg, mine, leach = sim.cfg, sim.mine, sim.leach
    area = ~mine.yard
    dug = (mine.dug_tick >= 0) & area
    ore = mine.ore_mask() & area
    worked = maximum_filter(dug, size=5)                    # within 2 cells (1 m) of anything mined
    ore_worked = ore & worked
    fill = mine.fill_state
    solid = mine.solid & area
    opening = mine.open_roof()
    beside_open = solid & dilate4(opening)
    beside_fill_only = solid & dilate4((fill == FILL_WASTE) | (fill == FILL_CEMENT)) & ~beside_open
    walls = ore & (beside_open | beside_fill_only)
    blocked = mine.span_blocked(beside_open & mine.faces()) if cfg.span_rule else np.zeros_like(dug)
    curing = dilate4((fill == FILL_CEMENT) & (mine.cure_until > sim.tick)) & ~blocked
    loose = dilate4(fill == FILL_WASTE) & ~blocked & ~curing
    plant = leach.ore_t
    return {
        "span_rule": cfg.span_rule,
        "backfill": cfg.backfill,
        "extraction_pct": round(100.0 * float((dug & ore).sum() / max(ore.sum(), 1)), 1),
        "extraction_worked_area_pct": round(100.0 * float((dug & ore).sum() / max(ore_worked.sum(), 1)), 1),
        "ore_in_walls_cells": {
            "span_limited": int((walls & blocked).sum()),            # wider roof than the rock holds
            "beside_curing_fill": int((walls & curing).sum()),       # wait for the paste to cure
            "beside_waste_fill": int((walls & loose).sum()),         # loose fill can't be exposed: lost
            "sealed_behind_fill": int((walls & beside_fill_only & ~curing & ~loose).sum()),
            "open_to_mine": int((walls & beside_open & ~blocked & ~curing & ~loose).sum()),
        },
        "max_open_span_m": round(mine.max_open_square() * cfg.cell_m, 2),
        "plant_feed_dilution_pct": round(100.0 * leach.feed_waste_grade_t / plant, 1) if plant else 0.0,
        "ore_lost_to_waste_t": round(leach.ore_lost_t + float(sim.ore_to_fill_t), 2),   # surface dump + fill
        "waste_to_surface_t": round(leach.waste_t, 2),
        "waste_backfilled_t": round(float(sim.waste_fill_t), 2),
        "paste_fill_t": round(float(sim.paste_fill_t), 2),
        "binder_t": round(float(sim.paste_fill_t) * cfg.binder_frac, 3),
        "fill_dilution_t": round(float(sim.fill_dilution_t), 2),
        "cells_filled": {"waste": int((fill == FILL_WASTE).sum()), "cemented": int((fill == FILL_CEMENT).sum()),
                         "waiting": int((fill == FILL_PENDING).sum())},
        "open_void_cells": int((dug & mine.tunnel).sum()),
    }


def sensing_summary(sim):
    """Step 5: what the swarm measured, how well it sorted ore from waste, and how well it calibrated.

    - loads_misrouted_pct: loads sent the wrong way (ore to waste/fill, or waste to the plant), judged
      on each load's true grade. Real grade control misroutes ~5-15%.
    - ore_loss_pct: truly ore-grade tonnes that went to waste or fill / all truly ore-grade tonnes routed.
    - misclassification_dilution_pct: truly sub-cut-off tonnes in plant feed / plant feed.
    """
    s, leach = sim.sensing, sim.leach
    ore_to_plant = leach.ore_t - leach.feed_waste_grade_t
    lost = leach.ore_lost_t + sim.ore_to_fill_t
    from .sensing import KIND_NAMES
    return {
        "readings": {k: n for k, n in zip(KIND_NAMES, s.counts)},
        "probe_m_drilled": round(s.probe_cells * sim.cfg.cell_m, 1),
        "probe_kwh": round(s.probe_kwh, 1),
        "lab_results_back": len(s.lab_value),
        "lab_results_waiting": len(s.lab_queue),
        "loads_routed": s.loads_classified,
        "loads_misrouted_pct": round(100.0 * s.loads_misrouted / s.loads_classified, 1) if s.loads_classified else 0.0,
        "ore_loss_pct": round(100.0 * lost / (ore_to_plant + lost), 1) if ore_to_plant + lost > 0 else 0.0,
        "misclassification_dilution_pct": round(100.0 * leach.feed_waste_grade_t / leach.ore_t, 1) if leach.ore_t else 0.0,
        "calibration_error": s.calibration_error(sim.robots),
    }


def comms_summary(sim):
    """Step 6: the beacon chain as a radio network back to the portal.

    The shared map still assumes every reading reaches every robot at once (ideal comms). These numbers
    measure how close that is to what the beacons could actually carry:
    - robot_time_in_contact_pct: share of mesh checks (every few minutes) in which a robot could reach
      the portal, directly or hop by hop through beacons.
    - longest_blackout_min: the longest a robot went without that contact.
    """
    m, b, cfg = sim.mesh, sim.beacons, sim.cfg
    every = cfg.radio_mesh_every
    return {
        "longest_straight_link_m": round(b.radio.max_m, 1),
        "beacons_dropped": b.dropped,
        "beacons_lost_to_fill": b.buried,
        "beacons_now": len(b),
        "beacons_with_route_pct": round(100.0 * m.beacon_connected / m.beacon_samples, 1) if m.beacon_samples else 0.0,
        "robot_time_in_contact_pct": round(100.0 * m.robot_connected / m.robot_samples, 1) if m.robot_samples else 0.0,
        "blackouts": len(m.blackouts) + int((m.run > 0).sum()),
        "longest_blackout_min": int(m.longest.max()) * every if len(m.longest) else 0,
        "most_islands": m.islands_max,
        "comms": cfg.comms,
        "readings_held_in_blackouts": sim.readings_held,
        "longest_hold_min": int(max(sim.hold_ticks)) if sim.hold_ticks else 0,
        "decisions_on_an_old_map": sim.stale_decisions,
    }
