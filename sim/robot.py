"""Robot: battery, cargo and a small state machine. The 'ant rules' live here and in swarm.py.

Rules, in priority order, every tick:
1. Battery low -> go home to charge (queue if every bay is busy).
2. Bucket full -> haul to the portal, laying a to_ore pheromone trail on the way.
3. Otherwise pick a dig face (scored by SwarmManager) and go dig it.
4. Move one step; one robot per cell; wait / squeeze past / replan if blocked.
5. Sense the rock around you and add the readings to the map.
"""
from enum import Enum

import numpy as np


class State(str, Enum):
    IDLE = "idle"
    TRAVEL = "travel"          # heading to a dig face
    DIG = "dig"
    HAUL = "haul"              # carrying rock to the portal
    TO_CHARGE = "to_charge"    # heading home because the battery is low
    QUEUE = "queue"            # waiting for a free charging bay
    CHARGE = "charge"
    STRANDED = "stranded"      # battery ran out away from the portal (should never happen)
    BROKEN = "broken"          # step 15: broke down; stays where it is until something shoves it aside


STATE_CODES = {s.value: i for i, s in enumerate(State)}

# How each tick is booked in the fleet time split
ACTIVITIES = ["travel", "dig", "haul", "charging", "queue", "blocked", "idle"]


class Robot:
    def __init__(self, rid, role, kappa, bias, pos, cfg):
        self.id = rid
        self.role = role            # "scout" (curious) or "forager" (greedy)
        self.kappa = kappa          # weight on uncertainty in the UCB dig score
        self.bias = bias            # this robot's sensor calibration bias (% TREO)
        self.pos = pos
        self.cfg = cfg
        self.battery = 100.0
        self.state = State.IDLE
        self.path = []
        self.target_face = None
        self.dig_progress = 0
        self.cargo = []             # list of (cell, grade, leachability)
        self.blocked = 0
        self.steps_since_face = 0
        self.wants_move = False
        self.moved = False
        self.dug = False
        self.activity = "idle"
        self.queue_since = None
        self.energy_used = 0.0      # % of battery, summed over the run
        # realism pass (unused by the classic preset)
        self.pile = None            # the muck pile this robot is clearing
        self.fetch = None           # pile it is travelling to
        self.dwell = 0              # ticks left on the off-map leg to the surface dump
        self.after_dwell = None     # what to do after that leg: "idle" or "charge"
        self.cells_moved = 0        # cells travelled this tick
        self.jobs_left = 0          # comms="boss": jobs still on the list it was last given
        self.held = 0               # sub-steps of this tick it wanted to move but couldn't
        self.dig_drain = 0.0        # % battery drawn by breaking rock this tick
        self.dig_kwh_now = 0.0      # kWh drawn by breaking rock this tick
        self.tethered = False       # powered by cable: never charges, can't roam freely
        self.relocate = 0           # ticks left re-routing a tether before a long move
        self.claim = None           # (pile cell, tonnes) a hauler has reserved
        self.fill_to = None         # void a hauler is taking waste rock to (backfill)
        self.fill_claim = None      # (void cell, tonnes) reserved there
        self.load_est = None        # measured grade of the load in the bucket (realistic sensing)
        self.probe = None           # scouts: the probe hole being drilled (cells along it)
        self.in_contact = True      # comms="portal": can it reach the portal through the beacons?
        self.wait_until = 0         # ... nothing new to decide before this tick
        self.outbox = []            # readings held while out of contact: (tick taken, function, args)
        self.view = None            # the map it last received, used while out of contact
        self.probe_progress = 0
        self.shoving = None         # step 15: id of the wreck it is moving out of its way
        self.tow_to = None          # ... and the resting place it is towing it to (clear_wrecks), with the distance
        self.home_tick = None       # comms="swarm": when an idle hauler got back to the nest with no work

    @property
    def load_t(self):
        if self.cfg.payload_t:
            return sum(c[3] for c in self.cargo)
        return len(self.cargo) * self.cfg.cell_tonnes

    @property
    def full(self):
        if self.cfg.payload_t:
            return self.load_t >= self.cfg.payload_t - 1e-9
        return len(self.cargo) >= self.cfg.bucket_cells

    def go(self, state, path):
        self.state = state
        self.path = list(path)
        self.blocked = 0

    def think(self, sim):
        """Advance the state machine for this tick (everything except the actual move)."""
        cfg = self.cfg
        self.wants_move = self.moved = self.dug = False
        for _ in range(4):          # allow a few instant transitions in one tick
            s = self.state
            if s in (State.STRANDED, State.BROKEN):
                self.activity = "idle"
                return
            if s == State.CHARGE:
                self.activity = "charging"
                self.battery = min(100.0, self.battery + cfg.charge_rate)
                if self.battery >= cfg.charge_target:
                    sim.swarm.release_bay(self)
                    self.state = State.IDLE
                return
            if s == State.QUEUE:
                self.activity = "queue"
                return
            if s == State.DIG:
                face = self.target_face
                if face is None or sim.mine.tunnel[face]:      # someone else dug it
                    self.state = State.IDLE
                    self.target_face = None
                    self.probe = None
                    continue
                if self.probe is not None:                     # scouts drill a probe hole instead
                    if self._drill_probe(sim):
                        continue
                    return
                if sim.ground and not sim.faces_mask[face]:
                    # ground control: since we chose it, other digs widened the roof or fill went in beside it
                    self.state = State.IDLE
                    self.target_face = None
                    continue
                if cfg.rock_field:
                    if self._break_rock(sim, face):
                        continue
                    return
                self.activity = "dig"
                self.dug = True
                self.dig_progress += 1
                if self.dig_progress >= cfg.dig_ticks:
                    sim.excavate(self, face)
                    self.target_face = None
                    self.state = State.IDLE      # decide again next tick
                return
            if s in (State.TRAVEL, State.HAUL, State.TO_CHARGE):
                if self.relocate > 0:              # realism: re-routing the tether before a long move
                    self.relocate -= 1
                    self.activity = "travel"
                    return
                if self.dwell > 0:                 # realism: on the off-map leg to the surface dump
                    self.activity = "haul"
                    self.dwell -= 1
                    if self.dwell == 0:
                        sim.unload(self)
                        if self.after_dwell == "charge":
                            sim.swarm.request_bay(self)
                        else:
                            self.state = State.IDLE
                    return
                if s == State.TRAVEL and sim.battery_critical(self):
                    sim.swarm.send_home(self, charge=True)
                    continue
                if not self.path:
                    if self.activity == "blocked":      # that was last minute; this one goes on loading or unloading
                        self.activity = "haul" if self.cargo else "travel"
                    self._arrive(sim)
                    if self.state in (State.TRAVEL, State.HAUL, State.TO_CHARGE) and self.path:
                        continue
                    if self.state == State.DIG:
                        continue
                    return
                self.wants_move = True
                self.activity = {"travel": "travel", "haul": "haul" if self.cargo else "travel",
                                 "to_charge": "charging"}[s.value]
                return
            if s == State.IDLE:
                self.activity = "idle"
                sim.swarm.assign(self)
                if sim.knowledge is not None:
                    sim.knowledge.announce(self)
                if self.state == State.IDLE:
                    return
                continue
        return

    def _drill_probe(self, sim):
        """Realism: one minute of probe drilling; each interval's cuttings are read as it's finished.
        Returns True if the state changed and think() should continue."""
        cfg = self.cfg
        self.activity = "probe"
        drain = sim.probe_drain_pct()
        if not self.tethered:
            reserve = sim.dist_home_f[self.pos] * cfg.move_cost + 0.5 * cfg.battery_margin
            if self.battery - drain < reserve:             # what's drilled so far is already read
                sim.swarm.send_home(self, charge=True)
                return True
        self.dug, self.dig_drain = True, drain
        self.dig_kwh_now = cfg.probe_kwh_per_cell / cfg.probe_ticks_per_cell
        sim.sensing.probe_kwh += self.dig_kwh_now
        self.probe_progress += 1
        if self.probe_progress % cfg.probe_ticks_per_cell == 0:
            i = self.probe_progress // cfg.probe_ticks_per_cell - 1
            sim.sensing.probe_reading(self.probe, i, self)
            if i + 1 >= len(self.probe):
                self.probe, self.target_face, self.state = None, None, State.IDLE
        return False

    def _break_rock(self, sim, face):
        """Realism: one minute of breaking. Progress stays in the rock if the robot has to leave.
        Returns True if the state changed and think() should continue."""
        cfg, mine = self.cfg, sim.mine
        self.activity = "dig"
        if not np.isfinite(mine.dig_need[face]):       # tool makes no progress: too strong to cut
            sim.learn_uncuttable(face, self)
            self.target_face, self.state = None, State.IDLE
            return False
        if cfg.n_diggers and sim.muck_at(self.pos) >= cfg.face_muck_cap_t - 1e-9:
            self.activity = "blocked"                  # no room for more broken rock: waiting for haulage
            return False
        drain = sim.dig_drain_pct(face)
        if not self.tethered:
            reserve = sim.dist_home_f[self.pos] * cfg.move_cost + 0.5 * cfg.battery_margin
            if self.battery - drain < reserve:         # leave the cut part-done and go charge
                sim.swarm.send_home(self, charge=True)
                return True
        self.dug, self.dig_drain = True, drain
        self.dig_kwh_now = mine.dig_kwh[face] / mine.dig_need[face]
        mine.dig_work[face] += 1
        if mine.dig_work[face] >= mine.dig_need[face]:
            sim.excavate(self, face)
            self.target_face, self.state = None, State.IDLE
        return False

    def _arrive(self, sim):
        if self.state == State.TRAVEL:
            if self.fetch is not None:            # realism: back at our muck pile
                sim.load_from_pile(self)
                return
            if self.fill_to is not None:          # realism: tip waste rock into a void being backfilled
                sim.place_fill(self)
                return
            if self.target_face is not None and not sim.mine.tunnel[self.target_face]:
                self.state = State.DIG
                self.dig_progress = 0
            else:
                self.state = State.IDLE
                self.target_face = None
        elif self.state == State.HAUL:
            if self.cfg.portal_haul_ticks and self.cargo:
                self._start_surface_leg("idle")
                return
            sim.unload(self)
            self.state = State.IDLE
        elif self.state == State.TO_CHARGE:
            if self.cfg.portal_haul_ticks and self.cargo:
                self._start_surface_leg("charge")
                return
            sim.unload(self)
            sim.swarm.request_bay(self)

    def _start_surface_leg(self, after):
        """Realism: the dump is at the surface, an off-map haul leg away from the slice."""
        self.dwell = self.cfg.portal_haul_ticks
        self.after_dwell = after
        self.battery = max(0.0, self.battery - self.cfg.portal_leg_cost)
        self.activity = "haul"
