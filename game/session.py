"""Session: one shift of the real Simulation, driven tick by tick from the game.

The game never changes the model. It builds a normal SimConfig, calls the public
Simulation.step(), and only *reads* state afterwards (robot positions, the GP
maps, the beacons, the KPI rows). So a game shift with a given seed and fleet
is the same run that scripts/run_sim.py would produce with those settings.
"""
import numpy as np

from sim.config import SimConfig
from sim.simulation import Simulation

MIN_ROBOTS, MAX_ROBOTS = 2, 16
MAX_BAYS = 3            # the portal yard has room for up to 4; 3 keeps the choice simple


def make_config(seed, robots, bays, pheromones, ticks=SimConfig.ticks):
    """Same convention as scripts/ablation.py: 'pheromones off' = robots ignore the trails."""
    overrides = dict(seed=int(seed), n_robots=int(robots), n_bays=int(bays), ticks=int(ticks))
    if not pheromones:
        overrides["pheromone_weight"] = 0.0
    return SimConfig(**overrides)


class Session:
    def __init__(self, seed, robots, bays, pheromones, ticks=SimConfig.ticks):
        self.seed, self.robots, self.bays, self.pheromones = seed, robots, bays, pheromones
        self.cfg = make_config(seed, robots, bays, pheromones, ticks)
        self.sim = Simulation(self.cfg, record_frames=False)
        self.prev_pos = self.positions()

    # ------------------------------------------------------------ driving
    @property
    def done(self):
        return self.sim.tick >= self.cfg.ticks

    def step(self):
        """Advance one tick (= 1 simulated minute). Returns False once the shift is over."""
        if self.done:
            return False
        self.prev_pos = self.positions()
        self.sim.step()
        return True

    # ------------------------------------------------------------ reading
    def positions(self):
        return np.array([r.pos for r in self.sim.robots], dtype=float)

    @property
    def hours(self):
        return self.sim.tick / 60.0

    def queue_len(self):
        return len(self.sim.swarm.queue)

    def scoreboard(self):
        sim = self.sim
        row = sim.kpi.rows[-1] if sim.kpi.rows else {}
        leach = sim.leach
        return {
            "hours": self.hours,
            "kg": leach.recovered_kg,
            "waste_t": leach.waste_t,
            "ore_t": leach.ore_t,
            "queue": self.queue_len(),
            "recovery_pct": 100.0 * leach.recovered_kg / leach.metal_fed_kg if leach.metal_fed_kg else 0.0,
            "map_known_pct": row.get("map_confident_pct", 0.0),
        }

    def summary(self):
        """The same end-of-run summary that run_sim.py writes to summary.json."""
        return self.sim.kpi.summary(self.sim)

    def label(self):
        bays = f"{self.bays} bay{'s' if self.bays > 1 else ''}"
        return f"{self.robots} robots · {bays} · trails {'on' if self.pheromones else 'off'}"
