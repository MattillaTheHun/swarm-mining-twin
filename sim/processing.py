"""LeachColumn: the 'fungus garden'. Ore goes in; dissolved rare-earth oxide comes out.

A well-mixed batch leach with first-order kinetics:
    dC_solid/dt = -k(T) * f(pH) * C_solid
    =>  fraction leached after t hours = 1 - exp(-k(T) * f(pH) * t)
    k(T) follows Arrhenius; f(pH) peaks at an optimum pH.
The rock's own leachability (mineralogy, acid-eating carbonate) caps what can
dissolve at all:  recovery = leachability * kinetic fraction.

Kinetic constants are ILLUSTRATIVE, not fitted to a real ore.
Every batch result is reported back after a delay; that is the feedback signal
the swarm learns from.
"""
import numpy as np

R_GAS = 8.314            # J/mol/K
K_REF_PER_H = 0.12       # 1/h at the reference temperature
T_REF_C = 35.0
EA_J_MOL = 40_000.0      # activation energy
PH_OPT, PH_WIDTH = 1.8, 0.8
CP_ORE, CP_WATER = 0.8, 4.18   # kJ/kg/K


def kinetic_fraction(temp_c, ph, hours):
    t_k, t_ref = temp_c + 273.15, T_REF_C + 273.15
    k = K_REF_PER_H * np.exp(-EA_J_MOL / R_GAS * (1 / t_k - 1 / t_ref))
    f_ph = np.exp(-((ph - PH_OPT) / PH_WIDTH) ** 2)
    return 1.0 - np.exp(-k * f_ph * hours)


class LeachColumn:
    def __init__(self, cfg, rng):
        self.cfg = cfg
        self.rng = rng
        self.frac = kinetic_fraction(cfg.leach_temp_c, cfg.leach_ph, cfg.leach_hours)
        self.pending = []           # (ready_tick, cell, measured leachability)
        self.ore_t = 0.0
        self.waste_t = 0.0
        self.metal_fed_kg = 0.0     # TREO contained in ore fed to the column
        self.recovered_kg = 0.0
        self.heat_kwh = 0.0
        self.feed_waste_grade_t = 0.0   # truly sub-cut-off tonnes that ended up in plant feed (dilution)
        self.ore_lost_t = 0.0           # truly ore-grade tonnes sent to the waste pile (ore loss)
        self.batches = []           # (tick, true recovery, measured recovery)

    def heating_kwh_per_t(self):
        cfg = self.cfg
        dt = max(cfg.leach_temp_c - cfg.ambient_c, 0.0)
        kj_per_t = 1000.0 * (CP_ORE + cfg.slurry_water_ratio * CP_WATER) * dt
        return kj_per_t / 3600.0 * (1.0 - cfg.heat_recovery)

    def receive(self, cargo, tick, measured=None):
        """Sort a load: above cut-off -> leach column, below -> waste pile.

        Classic sorts on the load's true grade. Realistic sensing passes the grade the swarm measured,
        so some ore goes to waste and some waste to the plant, as in any real mine."""
        if not cargo:
            return
        cfg = self.cfg
        if len(cargo[0]) >= 4:      # realism: partial loads carry their own tonnage (+ measured grade)
            t_each = np.array([c[3] for c in cargo])
            grades = np.array([c[1] for c in cargo])
            leach = np.array([c[2] for c in cargo])
            tonnes = float(t_each.sum())
            load_grade = float((t_each * grades).sum() / tonnes)
        else:
            t_each = cfg.cell_tonnes
            grades = np.array([g for _, g, _ in cargo])
            leach = np.array([lv for _, _, lv in cargo])
            tonnes = t_each * len(cargo)
            load_grade = grades.mean()
        below = grades < cfg.cutoff_grade
        if (load_grade if measured is None else measured) < cfg.cutoff_grade:
            self.waste_t += tonnes
            self.ore_lost_t += float((t_each * ~below).sum()) if np.ndim(t_each) else t_each * float((~below).sum())
            return
        self.feed_waste_grade_t += float((t_each * below).sum()) if np.ndim(t_each) else t_each * float(below.sum())
        metal = (t_each * grades * 10.0)            # kg TREO per cell (grade % -> kg/t = 10x)
        recovered = metal * leach * self.frac
        self.ore_t += tonnes
        self.metal_fed_kg += metal.sum()
        self.recovered_kg += recovered.sum()
        self.heat_kwh += tonnes * self.heating_kwh_per_t()
        true_rec = recovered.sum() / metal.sum()
        measured = true_rec + self.rng.normal(0, cfg.leach_noise)
        self.batches.append((tick, true_rec, measured))
        cells = np.array([c[0] for c in cargo], dtype=float)
        centroid = tuple(np.round(cells.mean(0)).astype(int))
        self.pending.append((tick + cfg.leach_delay_ticks, centroid, measured / self.frac))

    def results_ready(self, tick):
        ready = [p for p in self.pending if p[0] <= tick]
        self.pending = [p for p in self.pending if p[0] > tick]
        return ready
