"""Robot: battery, cargo and a small state machine. The 'ant rules' live here and in swarm.py.

Rules, in priority order, every tick:
1. Battery low -> go home to charge (queue if every bay is busy).
2. Bucket full -> haul to the portal, laying a to_ore pheromone trail on the way.
3. Otherwise pick a dig face (scored by SwarmManager) and go dig it.
4. Move one step; one robot per cell; wait / squeeze past / replan if blocked.
5. Sense the rock around you and add the readings to the map.
"""
from enum import Enum


class State(str, Enum):
    IDLE = "idle"
    TRAVEL = "travel"          # heading to a dig face
    DIG = "dig"
    HAUL = "haul"              # carrying rock to the portal
    TO_CHARGE = "to_charge"    # heading home because the battery is low
    QUEUE = "queue"            # waiting for a free charging bay
    CHARGE = "charge"
    STRANDED = "stranded"      # battery ran out away from the portal (should never happen)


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

    @property
    def full(self):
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
            if s == State.STRANDED:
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
                    continue
                self.activity = "dig"
                self.dug = True
                self.dig_progress += 1
                if self.dig_progress >= cfg.dig_ticks:
                    sim.excavate(self, face)
                    self.target_face = None
                    self.state = State.IDLE      # decide again next tick
                return
            if s in (State.TRAVEL, State.HAUL, State.TO_CHARGE):
                if s == State.TRAVEL and sim.battery_critical(self):
                    sim.swarm.send_home(self, charge=True)
                    continue
                if not self.path:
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
                if self.state == State.IDLE:
                    return
                continue
        return

    def _arrive(self, sim):
        if self.state == State.TRAVEL:
            if self.target_face is not None and not sim.mine.tunnel[self.target_face]:
                self.state = State.DIG
                self.dig_progress = 0
            else:
                self.state = State.IDLE
                self.target_face = None
        elif self.state == State.HAUL:
            sim.unload(self)
            self.state = State.IDLE
        elif self.state == State.TO_CHARGE:
            sim.unload(self)
            sim.swarm.request_bay(self)
