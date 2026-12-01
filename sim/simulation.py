"""Simulation: owns the world and runs the shift, one tick (= 1 minute) at a time."""
import json

import numpy as np

from .belief import GPBelief
from .kpis import KPIRecorder
from .mine_map import MineMap
from .pathfinding import UNREACHABLE, bfs_distances
from .pheromones import BeaconNetwork
from .processing import LeachColumn
from .robot import STATE_CODES, Robot, State
from .sensors import GradeSensor
from .swarm import SwarmManager


class Simulation:
    def __init__(self, cfg, record_frames=True):
        self.cfg = cfg
        self.rng = np.random.default_rng(cfg.seed)
        self.mine = MineMap(cfg, self.rng)
        shape = self.mine.grade.shape
        self.belief = GPBelief(shape, cfg.gp_prior_mean, cfg.gp_signal_std, cfg.gp_length_scale,
                               floor_std=cfg.sensor_bias_std / 2, max_points=cfg.gp_max_points)
        self.recovery = GPBelief(shape, cfg.recovery_prior, cfg.recovery_signal_std, cfg.recovery_length_scale,
                                 max_points=cfg.gp_max_points)
        if cfg.rock_field:      # what the swarm has learned about rock strength (log-minutes per cell)
            self.hardness = GPBelief(shape, np.log(cfg.hardness_prior_ticks), cfg.hardness_signal_std,
                                     cfg.hardness_length_scale, max_points=cfg.gp_max_points)
            self.expected_dig_ticks = np.full(shape, cfg.hardness_prior_ticks)
        self.sensor = GradeSensor(cfg, self.rng)
        self.beacons = BeaconNetwork(cfg, shape)
        self.leach = LeachColumn(cfg, self.rng)
        self.kpi = KPIRecorder()
        n_scouts = int(round(cfg.n_robots * cfg.scout_fraction))
        self.robots = []
        for i in range(cfg.n_robots):
            scout = i % max(1, round(cfg.n_robots / max(n_scouts, 1))) == 0 and n_scouts > 0
            role = "scout" if scout and sum(r.role == "scout" for r in self.robots) < n_scouts else "forager"
            kappa = cfg.kappa_scout if role == "scout" else cfg.kappa_forager
            bias = float(self.rng.normal(0, cfg.sensor_bias_std))
            self.robots.append(Robot(i, role, kappa, bias, self.mine.entrance, cfg))
        if cfg.n_diggers:           # realism: specialised roles (scouts stay scouts)
            others = [r for r in self.robots if r.role != "scout"]
            for k, r in enumerate(others):
                r.role = "digger" if k < cfg.n_diggers else "hauler"
                r.tethered = r.role == "digger" and cfg.power_mode == "hybrid"
        self.swarm = SwarmManager(self)
        self.tick = 0
        self.cells_dug = 0
        self.dig_kwh_total = 0.0
        self.uncuttable_found = 0
        self.tether_kwh = 0.0
        self.role_ticks = {}
        self.record_frames = record_frames
        self.frames = []            # snapshots for the GIF
        self.belief_snaps = []      # (mean, std, recovery_mean) per refit
        self.log_ticks = []         # per-tick robot states for Godot replay
        self._dug_this_tick = []
        self.beacons.maybe_drop(self.mine.drift_start, 0)
        self._refresh_paths()
        self._refit()

    # ------------------------------------------------------------- helpers
    def _refresh_paths(self):
        self.dist_home, _ = bfs_distances(self.mine.tunnel, self.mine.entrance)
        self.dist_home_f = np.where(self.dist_home >= UNREACHABLE, np.inf, self.dist_home.astype(float))
        self.faces_mask = self.mine.faces()
        if self.cfg.rock_field:
            self.faces_mask &= ~self.mine.known_uncuttable
        self.widen = np.maximum(self.mine.tunnel_neighbors8() - 1, 0)

    def _refit(self):
        self.belief.refit()
        if self.cfg.feedback:
            self.recovery.refit()
        if self.cfg.rock_field:
            self.hardness.refit()
            self.expected_dig_ticks = np.exp(self.hardness.mean)
        self.swarm.update_value_maps()
        self.kpi.update_map_metrics(self.mine, self.belief, self.cfg)
        if self.record_frames:
            self.belief_snaps.append((self.belief.mean.copy(), self.belief.std.copy(), self.recovery.mean.copy()))

    def battery_critical(self, robot):
        if robot.tethered:
            return False
        home = self.dist_home_f[robot.pos]
        return robot.battery < home * self.cfg.move_cost + 0.5 * self.cfg.battery_margin

    # ------------------------------------------------------------- events
    def excavate(self, robot, face):
        grade, leach = self.mine.excavate(face, self.tick)
        if self.cfg.payload_t:
            lot = [face, float(grade), float(leach), self.cfg.cell_tonnes]   # where it came from, and how much
            if self.cfg.n_diggers:
                # roles: broken rock is pushed back to where the breaker stands; haulers take it from there
                self.mine.muck.setdefault(robot.pos, []).append(lot)
            else:
                # generalist (step 1): the cell becomes a pile the robot hauls itself, a load at a time
                self.mine.muck[face] = [lot]
                robot.pile = face
                self._load(robot, face)
        else:
            robot.cargo.append((face, float(grade), float(leach)))
        robot.steps_since_face = 0
        if self.cfg.rock_field:     # measure-while-digging: how long the cut took tells us how hard it was
            need = self.mine.dig_need[face]
            self.hardness.add(face[0], face[1], np.log(need) + self.rng.normal(0, self.cfg.hardness_noise),
                              self.cfg.hardness_noise)
            self.dig_kwh_total += self.mine.dig_kwh[face]
        self.cells_dug += 1
        self._dug_this_tick.append(face)
        # the dug rock is assayed precisely: a high-confidence reading for the map
        self.belief.add(face[0], face[1], grade + self.rng.normal(0, self.cfg.assay_noise), self.cfg.assay_noise)
        self._refresh_paths()

    def dig_drain_pct(self, face):
        """% of battery drawn by one minute of breaking this cell."""
        kwh_per_min = self.mine.dig_kwh[face] / self.mine.dig_need[face]
        return 100.0 * kwh_per_min / self.cfg.battery_kwh

    def learn_uncuttable(self, face):
        self.mine.known_uncuttable[face] = True
        self.hardness.add(face[0], face[1], np.log(self.cfg.uncuttable_ticks_cap), self.cfg.hardness_noise)
        self.uncuttable_found += 1
        self._refresh_paths()

    def muck_at(self, cell):
        return sum(lot[3] for lot in self.mine.muck.get(cell, ()))

    def _load(self, robot, cell):
        lots = self.mine.muck[cell]
        while lots and robot.load_t < self.cfg.payload_t - 1e-9:
            lot = lots[0]
            take = min(self.cfg.payload_t - robot.load_t, lot[3])
            robot.cargo.append((lot[0], lot[1], lot[2], take))
            lot[3] -= take
            if lot[3] <= 1e-9:
                lots.pop(0)
        if not lots:
            del self.mine.muck[cell]
            if robot.pile == cell:
                robot.pile = None

    def load_from_pile(self, robot):
        cell, robot.fetch = robot.fetch, None
        self.swarm.release_claim(robot)
        near = abs(robot.pos[0] - cell[0]) + abs(robot.pos[1] - cell[1]) <= 1
        if cell in self.mine.muck and near:
            self._load(robot, cell)
        else:
            robot.pile = None
        robot.steps_since_face = 0
        robot.state = State.IDLE        # next tick: haul home if full, else keep loading or dig

    def unload(self, robot):
        if robot.cargo:
            self.leach.receive(robot.cargo, self.tick)
            robot.cargo = []

    def _lay_trail(self, robot):
        """Haulers carrying ore mark the way back to it, stronger for richer, better-leaching loads."""
        cfg = self.cfg
        grade = np.mean([c[1] for c in robot.cargo])
        if cfg.feedback:
            r, c = robot.cargo[-1][0]
            grade *= np.clip(self.recovery.mean[r, c], 0.05, 1.0) / cfg.recovery_prior
        amount = cfg.pheromone_deposit * grade * np.exp(-robot.steps_since_face / cfg.pheromone_trail_len)
        self.beacons.deposit(robot.pos, amount, self.tick)

    # ------------------------------------------------------------- main loop
    def step(self):
        cfg = self.cfg
        self.tick += 1
        self._dug_this_tick = []
        if self.tick % cfg.gp_refit_every == 0:
            self._refit()
        if cfg.feedback:
            for _, cell, measured in self.leach.results_ready(self.tick):
                self.recovery.add(cell[0], cell[1], measured, cfg.leach_noise / self.leach.frac)

        for r in self.robots:                       # 1. decide (fixed id order -> deterministic)
            r.think(self)
            if r.dug:
                if r.tethered:
                    self.tether_kwh += r.dig_kwh_now
                else:
                    r.battery -= r.dig_drain if cfg.rock_field else cfg.dig_cost
        fast = cfg.cells_per_tick > 1
        if fast:                                    # 2. move, highest priority first
            self._move_fast()
        else:
            self.swarm.move_all()

        for r in self.robots:                       # 3. energy, sensing, pheromones
            if r.state in (State.CHARGE, State.STRANDED):
                pass
            elif r.tethered:                        # cable power: nothing comes out of the battery
                self.tether_kwh += cfg.move_cost * r.cells_moved * cfg.battery_kwh / 100.0
            elif r.moved:
                r.battery -= cfg.move_cost * r.cells_moved if fast else cfg.move_cost
            elif not r.dug:
                r.battery -= cfg.idle_cost
            if r.battery <= 0 and not self.mine.is_yard(r.pos):
                r.battery, r.state, r.path = 0.0, State.STRANDED, []
            r.battery = max(r.battery, 0.0)
            in_yard = self.mine.is_yard(r.pos)
            if not in_yard:
                rows, cols, vals = self.sensor.read(self.mine, r.pos, r.bias)
                if rows.size:
                    self.belief.add(rows, cols, vals, cfg.sensor_noise)
                if r.moved and not fast:            # (fast travel handles these cell by cell)
                    self.beacons.maybe_drop(r.pos, self.tick)
                    if r.cargo:
                        r.steps_since_face += 1
                        self._lay_trail(r)
        self.swarm.serve_queue()
        if self.tick % 5 == 0:
            self.beacons.gossip(self.tick)
        self._account_energy()
        self.kpi.record(self)
        if cfg.n_diggers:
            for r in self.robots:
                d = self.role_ticks.setdefault(r.role, {})
                d[r.activity] = d.get(r.activity, 0) + 1
        self._log()

    def _move_fast(self):
        """Realism: robots travel at a real speed, several cells per 1-minute tick.
        Each sub-step is one cell for every mover, with the same collision rules."""
        for r in self.robots:
            r.cells_moved = 0
        for _ in range(self.cfg.cells_per_tick):
            for r in self.robots:
                r.moved = False
            self.swarm.move_all()
            moving = False
            for r in self.robots:
                if not r.moved:
                    continue
                moving = True
                r.cells_moved += 1
                if not self.mine.is_yard(r.pos):
                    self.beacons.maybe_drop(r.pos, self.tick)
                    if r.cargo:
                        r.steps_since_face += 1
                        self._lay_trail(r)
            if not moving:
                break
        for r in self.robots:
            r.moved = r.cells_moved > 0

    def _account_energy(self):
        cfg = self.cfg
        for r in self.robots:
            if r.state == State.CHARGE:
                r.energy_used += cfg.charge_rate    # energy drawn from the grid

    def _log(self):
        robots = [[r.id, int(r.pos[0]), int(r.pos[1]), STATE_CODES[r.state.value], round(r.battery, 1)]
                  for r in self.robots]
        self.log_ticks.append({"t": self.tick, "robots": robots,
                               "dug": [[int(a), int(b)] for a, b in self._dug_this_tick]})
        if self.record_frames and self.tick % self.cfg.frame_every == 0:
            self.frames.append({
                "tick": self.tick,
                "robots": [(r.pos, r.state.value, r.role, r.battery, bool(r.cargo)) for r in self.robots],
                "tunnel": self.mine.tunnel.copy(),
                "snap": len(self.belief_snaps) - 1,
                "beacons": (self.beacons.pos.copy(), self.beacons.current(self.tick)),
                "row": len(self.kpi.rows) - 1,
            })

    def run(self, progress=False):
        while self.tick < self.cfg.ticks:
            self.step()
            if progress and self.tick % 120 == 0:
                print(f"  t={self.tick:4d}  kg TREO={self.leach.recovered_kg:7.1f}  "
                      f"queue={len(self.swarm.queue)}  dug={self.cells_dug}")
        return self.kpi.summary(self)

    def write_log(self, path):
        """Per-tick replay log (for the Godot 3D view)."""
        m = self.mine
        data = {
            "config": self.cfg.to_dict(),
            "width": m.w, "height": m.h,
            "state_codes": STATE_CODES,
            "portal": {"entrance": m.entrance, "dump": m.dump, "bays": m.bays},
            "grade": np.round(m.grade, 3).tolist(),
            "initial_tunnel": np.argwhere(m.tunnel & (m.dug_tick < 0)).tolist(),
            "ticks": self.log_ticks,
        }
        with open(path, "w") as f:
            json.dump(data, f, separators=(",", ":"))
