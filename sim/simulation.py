"""Simulation: owns the world and runs the shift, one tick (= 1 minute) at a time."""
import json

import numpy as np

from .belief import GPBelief
from .kpis import KPIRecorder
from .knowledge import Knowledge
from .localization import Localizer
from .mine_map import FILL_CEMENT, FILL_NONE, FILL_PENDING, FILL_WASTE, MineMap, dilate4
from .pathfinding import UNREACHABLE, bfs_distances, descend, path_from_parents
from .pheromones import BeaconNetwork
from .radio import MeshMonitor
from .processing import LeachColumn
from .robot import STATE_CODES, Robot, State
from .sensing import Sensing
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
        self.beacons = BeaconNetwork(cfg, shape, self.mine)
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
        self.sensing = Sensing(self) if cfg.sensing == "realistic" else None   # step 5
        self.surface_holes = []     # step 8: core holes drilled from surface before any robot goes in
        if self.sensing is not None and cfg.surface_hole_spacing_m > 0:
            self.surface_holes = self.sensing.surface_holes()
        self.mesh = MeshMonitor(len(self.robots)) if self.beacons.radio is not None else None   # step 6
        # step 7: readings reach the portal's map over the beacons; out of contact, a robot holds them
        self.portal_comms = cfg.comms == "portal" and self.beacons.radio is not None
        self.readings_held = 0
        self.hold_ticks = []        # how long each held reading waited before reaching the map
        self.why = None             # set to {} to record what went into each robot's last choice (3D view)
        self.stale_decisions = 0    # faces and probe holes chosen from an old copy of the map
        self.record_frames = record_frames
        self.loc = None             # step 11: robots that have to work out where they are
        if cfg.localization != "perfect":
            if self.sensing is None or self.beacons.radio is None:
                raise ValueError("localization needs the realistic preset (sensing and radio)")
            self.loc = Localizer(self)
        # step 17: radio is jammed in whole spells, picked at random (own stream: the mine is untouched).
        # A higher share adds spells to the ones a lower share already had
        spells = int(np.ceil(cfg.ticks / cfg.jam_block_ticks))
        order = np.random.default_rng([cfg.seed, 17]).permutation(spells)
        self.jammed_spells = set(order[:int(round(cfg.jam_share * spells))].tolist())
        self.jammed = self.jammed_at(1)
        self.knowledge = None       # step 11: each robot knows only what it saw or was told
        if cfg.comms in ("swarm", "boss"):
            if self.sensing is None or self.beacons.radio is None:
                raise ValueError(f'comms="{cfg.comms}" needs the realistic preset (sensing and radio)')
            self.knowledge = Knowledge(self)
        elif cfg.jam_share:
            raise ValueError('jamming is modelled for comms="swarm" and comms="boss" only')
        self.swarm = SwarmManager(self)
        self.tick = 0
        self.cells_dug = 0
        self.dig_kwh_total = 0.0
        self.uncuttable_found = 0
        self.tether_kwh = 0.0
        self.role_ticks = {}
        # ground control (step 4)
        self.ground = cfg.span_rule or cfg.backfill != "none"
        self.waste_fill_t = 0.0     # waste rock dumped back underground as fill
        self.paste_fill_t = 0.0     # cemented paste poured
        self.fill_dilution_t = 0.0  # cemented fill that sloughed into the muck when mined beside
        self.ore_to_fill_t = 0.0    # truly ore-grade rock tipped into fill (ore loss)
        self.paste_queue = []       # voids waiting for the paste line, first come first served
        self._cures = []            # (tick cured, cell) in time order
        self._fill_events = []
        self.frames = []            # snapshots for the GIF
        self.belief_snaps = []      # (mean, std, recovery_mean) per refit
        self.log_ticks = []         # per-tick robot states for Godot replay
        self._dug_this_tick = []
        self.beacons.maybe_drop(self.mine.drift_start, 0)
        self._refresh_paths()
        self._refit()

    # ------------------------------------------------------------- helpers
    def jammed_at(self, tick):
        return (tick - 1) // self.cfg.jam_block_ticks in self.jammed_spells

    def report(self, robot, fn, *args):
        """Deliver a reading to the shared map now, or hold it until `robot` is back in contact."""
        if self.knowledge is not None:
            self.knowledge.take(robot, fn, args)
        elif self.portal_comms and robot is not None and not robot.in_contact:
            robot.outbox.append((self.tick, fn, args))
            self.readings_held += 1
        else:
            fn(*args)

    def _update_contact(self):
        """Step 7: who can reach the portal this tick? On reconnecting, a robot uploads what it held
        and gets the current map; on losing contact, it keeps working from its last copy."""
        pts = self.beacons.routed_points()
        for r in self.robots:
            if r.state == State.BROKEN:
                continue
            ok = self.mine.is_yard(r.pos) or self.beacons.radio.hears_any(r.pos, pts)
            if ok and not r.in_contact:
                for t, fn, args in r.outbox:
                    fn(*args)
                    self.hold_ticks.append(self.tick - t)
                r.outbox, r.view = [], None
            elif not ok and r.in_contact:
                r.view = {"value_maps": dict(self.swarm.value_maps), "mean": self.belief.mean,
                          "std": self.belief.std,
                          "dig": self.expected_dig_ticks if self.cfg.rock_field else None}
            r.in_contact = ok

    def _refresh_paths(self):
        self.dist_home, _ = bfs_distances(self.mine.tunnel, self.mine.entrance)
        self.dist_home_f = np.where(self.dist_home >= UNREACHABLE, np.inf, self.dist_home.astype(float))
        self.faces_mask = self.mine.faces()
        if self.cfg.rock_field:
            self.faces_mask &= ~self.mine.known_uncuttable
        if self.cfg.span_rule:      # ground control: no dig may open a roof wider than the rock holds
            self.faces_mask &= ~self.mine.span_blocked(self.faces_mask)
        if self.cfg.backfill != "none":
            # loose waste fill can never be a free wall, and cemented fill only once it has cured
            m = self.mine
            self.faces_mask &= ~dilate4((m.fill_state == FILL_WASTE)
                                        | ((m.fill_state == FILL_CEMENT) & (m.cure_until > self.tick)))
        self.widen = np.maximum(self.mine.tunnel_neighbors8() - 1, 0)

    def _refit(self):
        if self.knowledge is not None:          # step 11: this is only the nest's own map
            if self.tick % (3 * self.cfg.swarm_refit_every) == 0:
                self.knowledge.fit_nest()
                self.swarm.update_value_maps()
                self.kpi.update_map_metrics(self.mine, *self._map_as_used(self.belief.mean, self.belief.std), self.cfg)
                if self.record_frames:
                    self.belief_snaps.append((self.belief.mean.copy(), self.belief.std.copy(), self.recovery.mean.copy()))
            return
        if self.sensing:            # re-enter every reading with the latest calibration
            self.sensing.rebuild(self.belief)
        self.belief.refit()
        if self.cfg.perfect_map:
            self.belief.mean, self.belief.std = self.mine.grade.copy(), np.full(self.mine.grade.shape, 0.02)
        if self.cfg.feedback:
            self.recovery.refit()
        if self.cfg.rock_field:
            self.hardness.refit()
            self.expected_dig_ticks = np.exp(self.hardness.mean)
        self.swarm.update_value_maps()
        self.kpi.update_map_metrics(self.mine, *self._map_as_used(self.belief.mean, self.belief.std), self.cfg)
        if self.record_frames:
            self.belief_snaps.append((self.belief.mean.copy(), self.belief.std.copy(), self.recovery.mean.copy()))

    def _map_as_used(self, *maps):
        """What the swarm's map says about each real spot (the same thing unless positions are uncertain)."""
        return self.loc.at_true(*maps) if self.loc is not None else maps

    def battery_critical(self, robot):
        if robot.tethered:
            return False
        home = self.dist_home_f[robot.pos]
        return robot.battery < home * self.cfg.move_cost + 0.5 * self.cfg.battery_margin

    # ------------------------------------------------------------- events
    def break_down(self, robot):
        """Step 15: this robot is dead. It stays where it is, with its load and anything only it knew."""
        if robot.state == State.CHARGE:
            self.swarm.release_bay(robot)
        elif robot.state == State.QUEUE:
            self.swarm.queue.remove(robot)
        self.swarm.release_claim(robot)
        robot.go(State.BROKEN, [])
        robot.target_face = robot.probe = robot.pile = robot.fetch = robot.fill_to = robot.queue_since = None
        robot.relocate = robot.dwell = robot.cells_moved = 0
        robot.wants_move = robot.moved = robot.dug = robot.in_contact = False
        robot.outbox = []

    def excavate(self, robot, face):
        grade, leach = self.mine.excavate(face, self.tick)
        lot = None
        at = face if self.loc is None else self.loc.label(robot, face)     # the cell the robot writes down
        if self.loc is not None:
            self.loc.broke(robot, face)
        if self.cfg.payload_t:
            # where it came from (as labelled), true grade, leachability, tonnes, measured grade (set below)
            lot = [at, float(grade), float(leach), self.cfg.cell_tonnes, float(grade)]
            if self.cfg.n_diggers:
                # roles: broken rock is pushed back to where the breaker stands; haulers take it from there
                self.mine.muck.setdefault(robot.pos, []).append(lot)
                if self.ground:
                    self._fill_slough(robot.pos, face)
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
            noise = self.cfg.hardness_noise
            doubt = noise if self.loc is None else float(np.hypot(noise, self.loc.hardness_doubt(robot)))
            self.report(robot, self.hardness.add, at[0], at[1], np.log(need) + self.rng.normal(0, noise), doubt)
            self.dig_kwh_total += self.mine.dig_kwh[face]
        self.cells_dug += 1
        self._dug_this_tick.append(face)
        if self.knowledge is not None:
            self.knowledge.saw_pile(robot.id, robot.pos)
            self.knowledge.tunnel[robot.id][face] = True
        if self.sensing:
            # realistic: what the map believed about this rock goes with the muck; a sample goes to
            # the lab, and the precise result comes back 36 h later
            if lot is not None:
                b = self.belief if self.knowledge is None else self.knowledge.map_of(robot).grade
                lot[4] = float(b.mean[at])
                lot.append(float(b.std[at]))
            self.sensing.send_to_lab(at, grade, self.tick, 0.0 if self.loc is None else self.loc.grade_doubt(robot))
        else:
            # the dug rock is assayed precisely: a high-confidence reading for the map
            assay = grade + self.rng.normal(0, self.cfg.assay_noise)
            if lot is not None:
                lot[4] = float(assay)
            self.belief.add(face[0], face[1], assay, self.cfg.assay_noise)
        if self.ground:
            self.mine.last_use[face] = self.tick
        self._refresh_paths()

    def _fill_slough(self, pile, face):
        """Mining beside cemented fill: a little of the exposed wall comes away with the muck (dilution)."""
        m, cfg = self.mine, self.cfg
        for n in m.neighbors(face):
            if m.fill_state[n] == FILL_CEMENT:
                t = cfg.fill_dilution * cfg.cell_tonnes
                g = cfg.background_grade
                m.muck[pile].append([n, g, float(m.leachability[n]), t, g, 0.05])   # (+ measured, its doubt)
                self.fill_dilution_t += t
                return

    def dig_drain_pct(self, face):
        """% of battery drawn by one minute of breaking this cell."""
        kwh_per_min = self.mine.dig_kwh[face] / self.mine.dig_need[face]
        return 100.0 * kwh_per_min / self.cfg.battery_kwh

    def learn_uncuttable(self, face, robot=None):
        self.mine.known_uncuttable[face] = True
        at = face if self.loc is None else self.loc.label(robot, face)
        args = (at[0], at[1], np.log(self.cfg.uncuttable_ticks_cap), self.cfg.hardness_noise)
        if self.knowledge is not None:
            self.report(robot, self.hardness.add, *args)
        else:
            self.hardness.add(*args)
        self.uncuttable_found += 1
        self._refresh_paths()

    def muck_at(self, cell):
        return sum(lot[3] for lot in self.mine.muck.get(cell, ()))

    def _load(self, robot, cell, limit=np.inf):
        """Fill the bucket from a pile, first in first out, taking at most `limit` tonnes."""
        lots = self.mine.muck[cell]
        while lots and robot.load_t < self.cfg.payload_t - 1e-9 and limit > 1e-9:
            lot = lots[0]
            take = min(self.cfg.payload_t - robot.load_t, lot[3], limit)
            limit -= take
            robot.cargo.append((lot[0], lot[1], lot[2], take) + tuple(lot[4:]))
            robot.load_est = None           # a new load: the bucket needs measuring again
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
            # leave what other haulers have already reserved on this pile
            self._load(robot, cell, limit=self.muck_at(cell) - self.swarm.claimed(robot, cell))
        else:
            robot.pile = None
        if self.knowledge is not None and near:
            self.knowledge.saw_pile(robot.id, cell)
        robot.steps_since_face = 0
        robot.state = State.IDLE        # next tick: haul home if full, else keep loading or dig

    # ------------------------------------------------------------- backfill (realism step 4)
    @property
    def fill_cap_t(self):
        """Tonnes of placed fill one void takes (looser than the rock that came out)."""
        return self.cfg.cell_tonnes * self.cfg.fill_density_ratio

    def place_fill(self, robot):
        """A hauler tips waste rock into a barricaded void instead of hauling it to the surface."""
        m = self.mine
        cell, robot.fill_to = robot.fill_to, None
        self.swarm.release_claim(robot)
        near = abs(robot.pos[0] - cell[0]) + abs(robot.pos[1] - cell[1]) <= 1
        if near and m.fill_state[cell] == FILL_PENDING and m.fill_kind[cell] == FILL_WASTE:
            room = self.fill_cap_t - m.fill_t[cell] - self.swarm.claimed(robot, cell, fill=True)   # others' bookings
            kept, placed = [], 0.0
            for c in robot.cargo:                       # first in, first out
                take = max(0.0, min(c[3], room - placed))
                if take > 1e-12:
                    placed += take
                    if c[1] >= self.cfg.cutoff_grade:
                        self.ore_to_fill_t += take
                if c[3] - take > 1e-12:
                    kept.append((c[0], c[1], c[2], c[3] - take) + tuple(c[4:]))
            robot.cargo = kept
            m.fill_t[cell] += placed
            self.waste_fill_t += placed
            if m.fill_t[cell] >= self.fill_cap_t - 1e-9:
                self._complete_fill(cell, FILL_WASTE)
        robot.state = State.IDLE

    def _complete_fill(self, cell, kind):
        m = self.mine
        m.fill_state[cell] = kind
        m.filled_tick[cell] = self.tick
        if kind == FILL_CEMENT:
            m.cure_until[cell] = self.tick + self.cfg.fill_cure_ticks
            self._cures.append((m.cure_until[cell], cell))
        self.beacons.bury(cell)
        self._fill_events.append([int(cell[0]), int(cell[1]), int(kind)])
        self._refresh_paths()

    def _pour_paste(self):
        """One paste line from the surface plant: pours the oldest barricaded primary void."""
        if not self.paste_queue:
            return
        cell = self.paste_queue[0]
        self.mine.fill_t[cell] += self.fill_cap_t / self.cfg.paste_pour_ticks
        if self.mine.fill_t[cell] >= self.fill_cap_t - 1e-9:
            self.paste_queue.pop(0)
            self.paste_fill_t += self.fill_cap_t
            self._complete_fill(cell, FILL_CEMENT)

    def _plan_fill(self):
        """Barricade worked-out voids for fill. A void qualifies when nobody has used it for a while,
        nothing worth digging now borders it, and sealing it can't cut the tunnel network in two.
        Primary voids (believed ore still beside them, to be mined later) get cemented paste; the rest
        are captive secondaries and take waste rock. With waste-only fill, primaries are left open:
        loose fill can't stand as a wall, so filling them would bury the ore beside them."""
        cfg, m = self.cfg, self.mine
        pend = m.fill_state == FILL_PENDING
        room = {FILL_WASTE: cfg.fill_max_pending_waste - int((pend & (m.fill_kind == FILL_WASTE)).sum()),
                FILL_CEMENT: (cfg.fill_max_pending_cemented - len(self.paste_queue)
                              if cfg.backfill == "cemented_waste" else 0)}
        if room[FILL_WASTE] <= 0 and room[FILL_CEMENT] <= 0:
            return
        cand = m.tunnel & ~m.yard & (m.dug_tick >= 0) & (self.tick - m.last_use >= cfg.fill_idle_ticks)
        for r in self.robots:               # keep clear of robots, where they're going and what they'll dig
            cand[r.pos] = False
            if r.path:
                cand[r.path[-1]] = False
            if r.target_face is not None:
                for n in m.neighbors(r.target_face):
                    cand[n] = False
        for cell in m.muck:
            cand[cell] = False
        cand &= ~dilate4(pend & (m.fill_kind == FILL_WASTE))    # keep access to voids awaiting waste
        if not cand.any():
            return
        vm = self.swarm.value_maps
        # a face someone still wants keeps its drift open: ore worth mining now (miners' score), or a
        # prospect still worth developing toward (explorers' score) - never bury a half-driven drift
        now, later = self._map_as_used(vm["forager_grade"], vm["scout_grade"])
        wanted = (now >= cfg.cutoff_grade) | (later >= cfg.cutoff_grade)
        cand &= ~dilate4(wanted & self.faces_mask)
        ucb, = self._map_as_used(self.belief.mean + cfg.kappa_forager * self.belief.std)
        ore_rock = (ucb >= cfg.cutoff_grade) & m.solid
        if cfg.rock_field:
            ore_rock &= ~m.known_uncuttable
        primary = dilate4(ore_rock)
        rows, cols = np.nonzero(cand)
        order = sorted(zip(m.last_use[rows, cols].tolist(), rows.tolist(), cols.tolist()))
        sealed = []
        for _, r, c in order:
            cell = (r, c)
            if primary[cell] and cfg.backfill != "cemented_waste":
                continue
            kind = FILL_CEMENT if primary[cell] else FILL_WASTE
            if room[kind] <= 0 or not cand[cell] or not m.closing_keeps_connected(cell):
                continue
            m.tunnel[cell] = False
            m.fill_state[cell], m.fill_kind[cell], m.fill_t[cell] = FILL_PENDING, kind, 0.0
            if self.beacons.radio is not None:
                self.beacons.bury(cell)         # a beacon behind the barricade is lost to the network
            room[kind] -= 1
            sealed.append(cell)
            if kind == FILL_CEMENT:
                self.paste_queue.append(cell)
            else:
                for n in m.neighbors(cell):     # its neighbours stay open so haulers can reach it
                    cand[n] = False
        if sealed:
            self._refresh_paths()
            self._reroute(set(sealed))

    def _reroute(self, sealed):
        """Robots whose planned route crosses a newly sealed cell find another way."""
        for r in self.robots:
            if not r.path or not sealed.intersection(r.path):
                continue
            if r.state in (State.HAUL, State.TO_CHARGE):
                r.path = descend(self.dist_home, r.pos) or []
                continue
            _, parent = bfs_distances(self.mine.tunnel, r.pos)
            path = path_from_parents(parent, r.pos, r.path[-1])
            if path is not None:
                r.path = path
            else:
                r.state, r.path, r.target_face, r.fetch, r.fill_to = State.IDLE, [], None, None, None
                self.swarm.release_claim(r)

    def _ground_tick(self):
        cfg = self.cfg
        for r in self.robots:
            if not self.mine.is_yard(r.pos):
                self.mine.last_use[r.pos] = self.tick
        if cfg.backfill == "none":
            return
        self._pour_paste()
        cured = False
        while self._cures and self._cures[0][0] <= self.tick:
            self._cures.pop(0)
            cured = True
        if cured:
            self._refresh_paths()
        if self.tick % cfg.gp_refit_every == 0:
            self._plan_fill()

    def unload(self, robot):
        if robot.cargo:
            # realistic: the load goes to the plant or the waste dump on its *measured* grade
            measured = self.sensing.classify_load(robot) if self.sensing else None
            self.leach.receive(robot.cargo, self.tick, measured)
            robot.cargo = []
        robot.load_est = None

    def probe_drain_pct(self):
        """% of battery drawn by one minute of probe drilling."""
        return 100.0 * self.cfg.probe_kwh_per_cell / self.cfg.probe_ticks_per_cell / self.cfg.battery_kwh

    def _lay_trail(self, robot):
        """Haulers carrying ore mark the way back to it, stronger for richer, better-leaching loads."""
        cfg = self.cfg
        if self.knowledge is not None:      # step 11: what was measured, not the true grade
            grade = np.mean([c[4] for c in robot.cargo])
        else:
            grade = np.mean([c[1] for c in robot.cargo])
        if cfg.feedback and self.knowledge is None:
            r, c = robot.cargo[-1][0]
            grade *= np.clip(self.recovery.mean[r, c], 0.05, 1.0) / cfg.recovery_prior
        amount = cfg.pheromone_deposit * grade * np.exp(-robot.steps_since_face / cfg.pheromone_trail_len)
        self.beacons.deposit(robot.pos, amount, self.tick)

    # ------------------------------------------------------------- main loop
    def step(self):
        cfg = self.cfg
        self.tick += 1
        self._dug_this_tick = []
        self.jammed = self.jammed_at(self.tick)
        for when, i in cfg.robot_losses:
            if when == self.tick:
                self.break_down(self.robots[i])
        if self.tick % cfg.gp_refit_every == 0:
            self._refit()
        if cfg.feedback:
            for _, cell, measured in self.leach.results_ready(self.tick):
                noise = cfg.leach_noise / self.leach.frac
                if self.knowledge is not None:
                    self.knowledge.plant_result(cell, measured, noise)
                else:
                    self.recovery.add(cell[0], cell[1], measured, noise)
        if self.sensing:
            self.sensing.labs_ready(self.tick)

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

        if self.loc is not None:
            self.loc.end_tick()
        if self.knowledge is not None:
            self.knowledge.exchange(end_of_tick=True)
        if self.portal_comms:
            self._update_contact()
        exposed = Sensing.exposed_rock(self.mine) if self.sensing else None
        for r in self.robots:                       # 3. energy, sensing, pheromones
            if r.state == State.BROKEN:
                continue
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
                if self.sensing:                    # realistic: only what's exposed beside the robot
                    self.sensing.sense(r, exposed)
                else:
                    rows, cols, vals = self.sensor.read(self.mine, r.pos, r.bias)
                    if rows.size:
                        self.belief.add(rows, cols, vals, cfg.sensor_noise)
                if r.moved and not fast:            # (fast travel handles these cell by cell)
                    self.beacons.maybe_drop(r.pos, self.tick)
                    if r.cargo:
                        r.steps_since_face += 1
                        self._lay_trail(r)
        self.swarm.serve_queue()
        if self.ground:
            self._ground_tick()
        if self.tick % 5 == 0 and not self.jammed:
            self.beacons.gossip(self.tick)
        if self.mesh is not None and self.tick % cfg.radio_mesh_every == 0:
            self.mesh.record(self.beacons.radio, self.beacons, self.robots)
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
        doing = [r.activity for r in self.robots]
        for r in self.robots:
            r.cells_moved = r.held = 0
        per_tick, stuck = self.cfg.cells_per_tick, 0
        for sub in range(per_tick):
            for r in self.robots:
                r.moved = False
                r.prev_pos = r.pos
            self.swarm.move_all()
            moving = False
            for r in self.robots:
                if not r.moved:
                    continue
                moving = True
                r.cells_moved += 1
                if self.knowledge is not None:
                    self.knowledge.walked(r)
                if self.loc is not None:
                    self.loc.drive(r)
                    if self.mine.is_yard(r.pos) or self.loc.passed_beacon(r.pos):
                        self.loc.update(r)
                if not self.mine.is_yard(r.pos):
                    if self.ground:
                        self.mine.last_use[r.pos] = self.tick
                    if self.beacons.maybe_drop(r.pos, self.tick, r.prev_pos) and self.loc is not None:
                        self.loc.dropped(r)
                    if r.cargo:
                        r.steps_since_face += 1
                        self._lay_trail(r)
            stuck = 0 if moving else stuck + 1
            if stuck > (self.cfg.replan_after if self.cfg.keep_trying else 0) or not any(
                    r.wants_move and r.path for r in self.robots):
                for r in self.robots:               # nothing more will change this minute
                    if r.wants_move and r.path:
                        r.held += per_tick - sub - 1
                break
            if self.knowledge is not None and sub % 10 == 9:    # robots passing each other swap news
                self.knowledge.exchange()
        for r, was in zip(self.robots, doing):
            r.moved = r.cells_moved > 0
            if r.activity == "blocked" and 0 < r.cells_moved >= r.held:
                r.activity = was        # held up for only part of the minute: book it as what it was doing
        self.kpi.held_up += sum(r.held for r in self.robots) / per_tick

    def _account_energy(self):
        cfg = self.cfg
        for r in self.robots:
            if r.state == State.CHARGE:
                r.energy_used += cfg.charge_rate    # energy drawn from the grid

    def _log(self):
        robots = [[r.id, int(r.pos[0]), int(r.pos[1]), STATE_CODES[r.state.value], round(r.battery, 1)]
                  for r in self.robots]
        entry = {"t": self.tick, "robots": robots, "dug": [[int(a), int(b)] for a, b in self._dug_this_tick]}
        if self._fill_events:           # realism: cells filled this tick [row, col, 2=waste | 3=cemented]
            entry["filled"] = self._fill_events
            self._fill_events = []
        self.log_ticks.append(entry)
        if self.record_frames and self.tick % self.cfg.frame_every == 0:
            self.frames.append({
                "tick": self.tick,
                "robots": [(r.pos, r.state.value, r.role, r.battery, bool(r.cargo)) for r in self.robots],
                "tunnel": self.mine.tunnel.copy(),
                "fill": self.mine.fill_state.copy() if self.ground else None,
                "snap": len(self.belief_snaps) - 1,
                "beacons": (self.beacons.pos.copy(), self.beacons.current(self.tick)),
                "row": len(self.kpi.rows) - 1,
            })
            if self.sensing is not None:    # step 5 probe holes drilled so far (geometry in sensing.holes)
                self.frames[-1]["n_holes"] = len(self.sensing.holes)
            if self.mesh is not None:   # step 6 radio: which beacons reach the portal, and the working links
                self.frames[-1].update(route=self.beacons.route.copy(), links=self.beacons.links.copy(),
                                       contact=sum(bool(r.in_contact) for r in self.robots))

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
            "probe_holes": self.sensing.holes if self.sensing is not None else [],   # [tick, r0, c0, r1, c1]
            "surface_holes": self.surface_holes,
            "ticks": self.log_ticks,
        }
        with open(path, "w") as f:
            json.dump(data, f, separators=(",", ":"))
