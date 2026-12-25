"""Realistic sensing (realism step 5): what a small robot can actually measure underground, and how
the swarm fuses it all into one grade map.

Five kinds of reading, from fast-and-rough to slow-and-precise:
- XRF (diggers, scouts): the exposed rock face right beside the robot. Only the surface, so it never
  sees into the rock. Error is relative (~22%), and every analyser has its own calibration offset.
- Gamma (scouts): natural thorium radiation from the walls within ~1.25 m. Wide but shallow, and only
  a proxy: the thorium-to-REE ratio drifts in patches the robots can't see.
- Probe hole (scouts): a 4 m drill hole into the rock ahead. The only reading that looks past the face.
- Bucket XRF (haulers): the load in the bucket, used to decide ore or waste.
- Lab assay: precise (~7%), but the result comes back 36 hours after the cell was dug.

Every reading goes into the same Gaussian-process map with its own uncertainty, so a lab assay
outweighs many XRF shots. That is Gaussian fusion: for rock that doesn't change, the GP does in one
step what a Kalman filter would do reading by reading. When lab results come back, the swarm also
compares them with the XRF readings of the same cells and learns each instrument's offset
(calibration), then re-corrects every reading that instrument has taken.
"""
import numpy as np

from .mine_map import dilate4

XRF, BUCKET, GAMMA, PROBE, LAB = range(5)
KIND_NAMES = ("xrf", "bucket_xrf", "gamma", "probe", "lab")


class Calibration:
    """Each instrument's offset (log of measured / true), learned from pairs with lab assays.

    Bayesian shrinkage: the prior (offset 0, spread prior_sd) counts as k pairs, so a few noisy pairs
    move the estimate a little and many pairs pin it down.
    """

    def __init__(self, prior_sd, pair_sd):
        self.pair_var = pair_sd ** 2
        self.k = self.pair_var / prior_sd ** 2
        self.n = {}
        self.sum = {}

    def add(self, key, e):
        self.n[key] = self.n.get(key, 0) + 1
        self.sum[key] = self.sum.get(key, 0.0) + e

    def offset(self, key):
        return self.sum.get(key, 0.0) / (self.n.get(key, 0) + self.k)

    def sd(self, key):
        return float(np.sqrt(self.pair_var / (self.n.get(key, 0) + self.k)))


class Sensing:
    """All realistic instruments, the store of raw readings, the lab queue and calibration."""

    def __init__(self, sim):
        self.sim = sim
        cfg = self.cfg = sim.cfg
        self.rng = sim.rng
        shape = sim.mine.grade.shape
        # raw readings, kept so the map can be rebuilt whenever calibration improves
        self.rows, self.cols, self.raw, self.kind, self.who, self.rel = [], [], [], [], [], []
        self.counts = [0] * len(KIND_NAMES)
        self.read_by = set()                                  # (robot id, cell): XRF reads a face once
        self.gamma_done = np.zeros(shape, dtype=bool)         # gamma informs a wall cell once
        self.probed = np.zeros(shape, dtype=bool)
        self.holes = []         # each probe hole, for drawing: [start tick, r0, c0, r1, c1] (first to deepest cell)
        self._hole_of = {}      # robot id -> index of the hole it is drilling
        self.probe_cells = 0
        self.probe_kwh = 0.0
        self.xrf_at = {}                                      # cell -> [(robot id, raw reading)] for calibration
        self.label_doubt = {}                                 # step 11: dug cell (as labelled) -> position doubt
        self.lab_queue = []                                   # (ready tick, cell, value), in time order
        self.lab_value = {}
        self.bucket_pending = []                              # (robot id, raw, [(cell, tonnes)]) awaiting labs
        surf_sd = 0.05
        self.cal_xrf = Calibration(np.hypot(cfg.xrf_robot_bias_sd, surf_sd), np.hypot(cfg.xrf_logsd, cfg.lab_rel_sd))
        self.cal_bucket = Calibration(np.hypot(cfg.xrf_robot_bias_sd, surf_sd),
                                      np.hypot(cfg.bucket_xrf_logsd, cfg.lab_rel_sd))
        # each robot's true analyser offset: reuse its classic bias draw (no extra random numbers)
        self.true_offset = {r.id: cfg.xrf_surface_bias + r.bias / cfg.sensor_bias_std * cfg.xrf_robot_bias_sd
                            for r in sim.robots}
        self.loads_classified = 0
        self.loads_misrouted = 0
        # step 8, probe_assay="pxrf": each scout's chip reading is off by its own factor. Chips are never
        # lab-assayed, so nothing calibrates it. Own random stream: other modes draw nothing extra.
        if cfg.probe_assay == "pxrf":
            g = np.random.default_rng([cfg.seed, 11])
            self.chip_offset = {r.id: g.normal(0, cfg.probe_pxrf_bias_sd) for r in sim.robots}

    # ------------------------------------------------------------------ recording
    def _record(self, r, c, raw, kind, who, rel, src=None, pair=False, labelled=False):
        """A reading taken by robot `src` reaches the map only when that robot is in contact with the
        portal (step 7, comms="portal"); until then the robot holds it.

        Step 11: the robot files it under the cell where it thinks it is, and owns up to its position doubt
        (`labelled`: the cell was already written down by whoever dug it)."""
        loc = self.sim.loc
        if loc is not None and src is not None and not labelled:
            r, c = loc.label(src, (r, c))
            rel = float(np.hypot(rel, loc.grade_doubt(src)))
        if src is not None:
            self.sim.report(src, self._store, r, c, raw, kind, who, rel, pair)
        elif self.sim.knowledge is not None:            # lab results land on the nest's notice board
            self.sim.report(None, self._store, r, c, raw, kind, who, rel, pair)
        else:
            self._store(r, c, raw, kind, who, rel, pair)

    def _store(self, r, c, raw, kind, who, rel, pair=False):
        if pair:                                          # an XRF reading a lab result can calibrate later
            self.xrf_at.setdefault((int(r), int(c)), []).append((who, raw))
        self.rows.append(int(r))
        self.cols.append(int(c))
        self.raw.append(float(raw))
        self.kind.append(kind)
        self.who.append(who)
        self.rel.append(float(rel))
        self.counts[kind] += 1

    def _xrf_value(self, grade, robot_id, logsd):
        """A relative-error reading with this analyser's offset; below detection reports half the limit."""
        raw = grade * np.exp(self.true_offset[robot_id] + self.rng.normal(0, logsd))
        return raw, raw >= self.cfg.xrf_lod

    # ------------------------------------------------------------------ per tick
    def sense(self, robot, exposed):
        """Readings a robot takes where it stands this tick (it isn't in the yard)."""
        cfg, mine = self.cfg, self.sim.mine
        if robot.role in ("digger", "scout"):
            for n in mine.neighbors(robot.pos):          # XRF: the rock faces right beside it
                if exposed[n] and (robot.id, n) not in self.read_by:
                    self.read_by.add((robot.id, n))
                    raw, ok = self._xrf_value(mine.grade[n], robot.id, cfg.xrf_logsd)
                    if ok:
                        self._record(n[0], n[1], raw, XRF, robot.id, cfg.xrf_logsd, src=robot, pair=True)
                    else:
                        self._record(n[0], n[1], cfg.xrf_lod / 2, XRF, -1, 1.0, src=robot)
        if robot.role == "scout":
            self._gamma(robot, exposed)

    def _gamma(self, robot, exposed):
        cfg, mine = self.cfg, self.sim.mine
        r0, c0 = robot.pos
        rad = cfg.gamma_radius_cells
        k = int(np.ceil(rad))
        r1, r2 = max(r0 - k, 0), min(r0 + k + 1, mine.h)
        c1, c2 = max(c0 - k, 0), min(c0 + k + 1, mine.w)
        rr, cc = np.mgrid[r1:r2, c1:c2]
        foot = exposed[r1:r2, c1:c2] & ((rr - r0) ** 2 + (cc - c0) ** 2 <= rad * rad)
        if not foot.any():
            return
        new = foot & ~self.gamma_done[r1:r2, c1:c2]
        if not new.any():
            return
        g = mine.grade[r1:r2, c1:c2][foot] * mine.th_ratio[r1:r2, c1:c2][foot]
        reading = (g.mean() + cfg.gamma_background) * (1 + self.rng.normal(0, cfg.gamma_count_rel))
        reading = max(reading - cfg.gamma_background, cfg.xrf_lod / 2)      # background subtracted
        rel = np.hypot(cfg.gamma_ratio_logsd, cfg.gamma_spread_rel)
        for r, c in zip(rr[new], cc[new]):
            self._record(r, c, reading, GAMMA, -1, rel, src=robot)
        self.gamma_done[r1:r2, c1:c2] |= new

    # ------------------------------------------------------------------ probe holes (scouts)
    def probe_reading(self, cells, i, robot=None):
        """Cuttings from interval i of a probe hole: smeared with the intervals either side."""
        cfg, mine = self.cfg, self.sim.mine
        w = np.array(cfg.probe_smear)
        idx = [max(i - 1, 0), i, min(i + 1, len(cells) - 1)]
        g = sum(wj * mine.grade[cells[j]] for wj, j in zip(w, idx))
        r, c = cells[i]
        if cfg.probe_assay == "lab":        # step 8: bagged and sent up; the result reaches the map later
            raw = g * np.exp(self.rng.normal(0, cfg.lab_rel_sd))
            at, rel = (r, c), cfg.probe_rel_sd
            if self.sim.loc is not None and robot is not None:
                at = self.sim.loc.label(robot, at)
                rel = float(np.hypot(rel, self.sim.loc.grade_doubt(robot)))
            self.lab_queue.append((self.sim.tick + cfg.lab_delay_ticks, at, max(raw, cfg.xrf_lod / 2), rel, PROBE))
        elif cfg.probe_assay == "pxrf":     # step 8: unprepared chips read on the spot
            off = self.chip_offset[robot.id] if robot is not None else 0.0
            raw = g * np.exp(off + self.rng.normal(0, cfg.probe_pxrf_logsd))
            rel = float(np.hypot(cfg.probe_pxrf_logsd, cfg.probe_rel_sd))     # the map knows it's noisier
            self._record(r, c, max(raw, cfg.xrf_lod / 2), PROBE, -1, rel, src=robot)
        else:
            raw = g * np.exp(self.rng.normal(0, cfg.probe_logsd))
            self._record(r, c, max(raw, cfg.xrf_lod / 2), PROBE, -1, cfg.probe_rel_sd, src=robot)
        self.probed[r, c] = True
        key = robot.id if robot is not None else -1
        if i == 0 or key not in self._hole_of:          # a new hole starts at its first rock cell
            self._hole_of[key] = len(self.holes)
            self.holes.append([int(self.sim.tick), int(cells[0][0]), int(cells[0][1]), int(r), int(c)])
        else:                                           # drilled one interval deeper
            self.holes[self._hole_of[key]][3:] = [int(r), int(c)]
        self.probe_cells += 1
        if cfg.rock_field:      # drilling rate is also a measure of rock strength (measure-while-drilling)
            need = min(mine.dig_need[r, c], cfg.uncuttable_ticks_cap)
            noise = doubt = cfg.probe_hardness_noise
            if self.sim.loc is not None and robot is not None:
                r, c = self.sim.loc.label(robot, (r, c))
                doubt = float(np.hypot(noise, self.sim.loc.hardness_doubt(robot)))
            self.sim.report(robot, self.sim.hardness.add, r, c, np.log(need) + self.rng.normal(0, noise), doubt)

    # ------------------------------------------------------------------ step 8: surface drilling
    def surface_holes(self):
        """Before any robot goes underground, holes drilled from surface pierce the slice every
        `surface_hole_spacing_m` along each vein's mapped trace. They are aimed at where the geologist
        expects the vein (its trace before any fault offsets), so they land off-target by the aiming error,
        and past a fault they can miss it entirely. Each gives a core assay of the cell it crosses, in the
        map from day 1. Own random stream."""
        cfg, mine = self.cfg, self.sim.mine
        g = np.random.default_rng([cfg.seed, 12])
        step = max(1, int(round(cfg.surface_hole_spacing_m / cfg.cell_m)))
        holes = []
        for v in mine.veins:
            pts = v.get("mapped", v["points"])
            for k in range(int(g.integers(0, step)), len(pts), step):
                r, c = np.round(pts[k] + g.normal(0, cfg.surface_hole_aim_sd_cells, 2)).astype(int)
                if 0 <= r < mine.h and 0 <= c < mine.w and not mine.yard[r, c]:
                    value = mine.grade[r, c] * np.exp(g.normal(0, cfg.lab_rel_sd))
                    self._store(r, c, max(value, cfg.xrf_lod / 2), LAB, -1, cfg.lab_rel_sd)
                    holes.append((int(r), int(c)))
        return holes

    # ------------------------------------------------------------------ lab assays
    def send_to_lab(self, cell, grade, tick, position_doubt=0.0):
        if position_doubt:
            self.label_doubt[cell] = position_doubt
        value = grade * np.exp(self.rng.normal(0, self.cfg.lab_rel_sd))
        self.lab_queue.append((tick + self.cfg.lab_delay_ticks, cell, max(value, self.cfg.xrf_lod / 2)))

    def labs_ready(self, tick):
        """Lab results that came back this tick: into the map, and paired with XRF for calibration."""
        cfg = self.cfg
        n = 0
        while self.lab_queue and self.lab_queue[0][0] <= tick:
            entry = self.lab_queue.pop(0)
            if len(entry) == 5:     # step 8: probe-hole cuttings assayed in the lab (not a dug cell)
                _, (r, c), value, rel, kind = entry
                self._record(r, c, value, kind, -1, rel)
                continue
            _, cell, value = entry
            self.lab_value[cell] = value
            n += 1
            if cfg.lab_fusion == "off":
                continue
            self._record(cell[0], cell[1], value, LAB, -1, self._with_doubt(cfg.lab_rel_sd, cell))
            if cfg.lab_fusion == "full":
                for rid, raw in self.xrf_at.get(cell, ()):
                    self.cal_xrf.add(rid, np.log(raw) - np.log(value))
        if n and cfg.lab_fusion == "full":
            keep = []
            for rid, raw, parts in self.bucket_pending:
                if all(c in self.lab_value for c, _ in parts):
                    t = sum(w for _, w in parts)
                    lab = sum(self.lab_value[c] * w for c, w in parts) / t
                    self.cal_bucket.add(rid, np.log(raw) - np.log(lab))
                else:
                    keep.append((rid, raw, parts))
            self.bucket_pending = keep
        return n

    def _with_doubt(self, rel, cell):
        """Step 11: a reading of dug rock carries the digger's doubt about where that rock came from."""
        extra = self.label_doubt.get(cell)
        return rel if extra is None else float(np.hypot(rel, extra))

    # ------------------------------------------------------------------ hauler's bucket XRF + routing
    def classify_load(self, robot):
        """Ore or waste? Fuse what the map already said about where this rock came from with a
        bucket-XRF reading of the load itself. Cached until the bucket's contents change."""
        if robot.load_est is not None:
            return robot.load_est
        cfg = self.cfg
        t = np.array([c[3] for c in robot.cargo])
        tonnes = t.sum()
        true_g = float((t * np.array([c[1] for c in robot.cargo])).sum() / tonnes)
        prior_m = float((t * np.array([c[4] for c in robot.cargo])).sum() / tonnes)
        prior_s = float((t * np.array([c[5] for c in robot.cargo])).sum() / tonnes)
        raw, ok = self._xrf_value(true_g, robot.id, cfg.bucket_xrf_logsd)
        if ok:
            corr = raw * np.exp(-self.cal_bucket.offset(robot.id))
            sd_b = np.hypot(cfg.bucket_xrf_logsd, self.cal_bucket.sd(robot.id)) * corr
            est = (prior_m / prior_s ** 2 + corr / sd_b ** 2) / (1 / prior_s ** 2 + 1 / sd_b ** 2)
            parts = {}
            for c in robot.cargo:
                parts[c[0]] = parts.get(c[0], 0.0) + c[3]
            if len(parts) == 1:                      # a single-cell load also tells the map about that cell
                (cell, _), = parts.items()
                self._record(cell[0], cell[1], raw, BUCKET, robot.id, self._with_doubt(cfg.bucket_xrf_logsd, cell),
                             src=robot, labelled=True)
            self.bucket_pending.append((robot.id, raw, list(parts.items())))
        else:
            est = min(prior_m, cfg.xrf_lod)
        self.loads_classified += 1
        self.loads_misrouted += (true_g >= cfg.cutoff_grade) != (est >= cfg.cutoff_grade)
        robot.load_est = float(est)
        return robot.load_est

    # ------------------------------------------------------------------ rebuilding the map
    def rebuild(self, belief, known=None):
        """Re-enter every reading with the current calibration (offset and its remaining doubt).
        `known` (step 11): only the readings one robot has heard about."""
        if not self.raw:
            return
        cfg = self.cfg
        kind = np.array(self.kind)
        who = np.array(self.who)
        raw = np.array(self.raw)
        rel = np.array(self.rel)
        rows, cols = np.array(self.rows), np.array(self.cols)
        if known is not None:
            kind, who, raw, rel, rows, cols = (a[known] for a in (kind, who, raw, rel, rows, cols))
        value = raw.copy()
        for k, cal in ((XRF, self.cal_xrf), (BUCKET, self.cal_bucket)):
            for rid in np.unique(who[(kind == k) & (who >= 0)]):
                m = (kind == k) & (who == rid)
                value[m] = raw[m] * np.exp(-cal.offset(int(rid)))
                rel[m] = np.hypot(rel[m], cal.sd(int(rid)))
        noise = rel * np.maximum(value, max(cfg.xrf_lod, cfg.noise_floor_grade))
        belief.reset()
        belief.add(rows, cols, value, noise)

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def exposed_rock(mine):
        """Unmined rock that borders an open drift: the only rock a surface sensor can see."""
        return mine.solid & dilate4(mine.tunnel) & ~mine.yard

    def calibration_error(self, robots):
        """Mean absolute error of each analyser's learned offset, now and before any lab results."""
        xr = [r.id for r in robots if r.role in ("digger", "scout")]
        bk = [r.id for r in robots if r.role == "hauler"]
        now = [abs(self.cal_xrf.offset(i) - self.true_offset[i]) for i in xr]
        now += [abs(self.cal_bucket.offset(i) - self.true_offset[i]) for i in bk]
        before = [abs(self.true_offset[i]) for i in xr + bk]
        pct = lambda v: round(100.0 * (np.exp(float(np.mean(v))) - 1), 1) if v else 0.0  # noqa: E731
        return {"before_lab_pct": pct(before), "now_pct": pct(now),
                "lab_pairs": int(sum(self.cal_xrf.n.values()) + sum(self.cal_bucket.n.values()))}
