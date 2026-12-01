"""KPIRecorder: one row per tick, written the way an operations review would read it."""
import numpy as np

from .robot import ACTIVITIES


class KPIRecorder:
    def __init__(self):
        self.rows = []
        self.swaps = 0
        self.map_metrics = {"map_confident_pct": 0.0, "ore_found_pct": 0.0, "map_rmse": np.nan}

    def update_map_metrics(self, mine, belief, cfg):
        area = ~mine.yard
        ore = mine.ore_mask() & area
        self.map_metrics = {
            "map_confident_pct": 100.0 * float((belief.std[area] < cfg.confident_std).mean()),
            "ore_found_pct": 100.0 * float((belief.mean[ore] >= cfg.cutoff_grade).mean()) if ore.any() else 0.0,
            "map_rmse": float(np.sqrt(((belief.mean - mine.grade)[area] ** 2).mean())),
        }

    def record(self, sim):
        cfg, leach = sim.cfg, sim.leach
        acts = {a: 0 for a in ACTIVITIES}
        for r in sim.robots:
            acts[r.activity] += 1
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
        if cfg.n_diggers:
            out["power_mode"] = cfg.power_mode
            out["tether_kwh"] = round(sim.tether_kwh, 1)
            out["role_time_split_pct"] = {
                role: {a: round(100.0 * n / sum(acts.values()), 1) for a, n in sorted(acts.items())}
                for role, acts in sim.role_ticks.items()}
        return out
