"""Where am I? Robots without GPS (step 11).

Underground there is no GPS. A robot counts its wheel turns and watches its gyro ("dead reckoning"), and
every metre adds a little error. Beacons are the cure: the robot measures its distance to beacons it can
see by timing a radio pulse (UWB ranging) and nudges its position guess to fit. How big a nudge? That is
the Kalman filter's one idea:

    K = P / (P + R)        P = my doubt squared, R = the measurement's doubt squared
    new guess = old guess + K x (what I measured - what I expected)
    new doubt P = (1 - K) x P

Lost robot (P large): K near 1, trust the beacon. Confident robot (P small): K near 0, mostly ignore it.
Below, P is a 2x2 table (north-south and east-west doubt), but the idea is the same.

The beacons ARE the map. A robot drops a beacon where it *thinks* it is, so the beacon inherits its
error, and everyone who ranges to that beacon shares it. The swarm's map can be slightly bent compared
with the real mine while every robot still agrees with every other one, and agreeing is what the swarm
needs. Old mines work the same way: survey pegs carried in from the portal, each measured from the last.

What position error costs here: robots don't get lost (they follow the tunnels), they mislabel rock. A
reading taken at one cell is filed under another, and the map smears.

Lidar is the other cure. A spinning laser measures the distance to the walls all round, and the robot
slides its map until the walls line up. In a tunnel that has a blind spot: the side walls say exactly how
far you are from them, but a straight drift looks the same one metre further on, so nothing says how far
ALONG you are (only a corner, a side opening or a dead end does). Beacon ranging is the opposite: it is
sharp along the drift and says little across it. Together they cover both directions, and the Kalman
filter does the mixing by itself, because each sensor only shrinks the doubt it can see.

Modes (cfg.localization): "perfect" (steps 1-10), "dead_reckoning" (no fixes underground), "beacons" and
"lidar" (dead reckoning corrected by one of them), "fusion" (both). The yard is surveyed: error is zero.
Error here is `e` = believed - true position in metres [row, col]. Only the simulator knows it.
"""
import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter
from scipy.stats import norm


def expected_correlation(sd_cells, length_scale):
    """How alike (0-1) is the rock where I think I am and where I really am, on average, given my position
    doubt? The error is rounded to whole cells, because readings are filed by cell."""
    k = np.arange(-60, 61)
    p = norm.cdf((k + 0.5) / max(sd_cells, 1e-6)) - norm.cdf((k - 0.5) / max(sd_cells, 1e-6))
    return float((p * np.exp(-0.5 * (k / length_scale) ** 2)).sum())


class Localizer:
    def __init__(self, sim):
        self.sim, self.cfg = sim, sim.cfg
        cfg = self.cfg
        n = len(sim.robots)
        self.fixes_on = cfg.localization in ("beacons", "fusion")
        self.lidar = cfg.localization in ("lidar", "fusion")
        self.rng = np.random.default_rng([cfg.seed, 21])        # own stream: other modes draw nothing extra
        # error grows like a random walk, sized so the typical miss after drift_ref_m is drift_pct of it
        self.q = cfg.drift_pct / 100.0 * np.sqrt(cfg.drift_ref_m) / np.sqrt(2.0)     # m per sqrt(m), per axis
        self.err = np.zeros((n, 2))
        self.P = np.zeros((n, 2, 2))
        self.pending_m = np.zeros(n)            # metres driven since the last update
        self.beacon_err = {}                    # beacon cell -> error of the robot that dropped it
        self._frame = (None, None)
        self._corr = {}
        self.fixes = 0
        self.filed = self.filed_right = 0
        self.history = []                       # one row per tick: per-robot [abs error, map error, own doubt]
        self.trace = [] if sim.record_frames else None
        self.scans = 0
        if self.lidar:
            # the wall map: each open cell keeps the position error of the robot that mapped it (NaN = unmapped)
            m = sim.mine
            self.wall_err = np.full((m.h, m.w, 2), np.nan)
            self.wall_err[m.tunnel] = 0.0       # the old access drift and yard are surveyed
            a = np.radians(np.arange(2.5, 360.0, 5.0))[:, None]                     # 72 beams
            s = np.arange(0.0, cfg.lidar_range_m / cfg.cell_m, 0.2)[None, :]        # steps along each, in cells
            self.beams = np.rint(np.stack([s * np.sin(a), s * np.cos(a)], -1)).astype(int)

    # ------------------------------------------------------------- the filter
    def drive(self, r):
        """One more cell driven (error is worked out later, all at once)."""
        self.pending_m[r.id] += self.cfg.cell_m

    def predict(self, i):
        """Dead reckoning: the distance driven since last time adds error, and the robot's doubt grows."""
        d = self.pending_m[i]
        if d > 0:
            self.err[i] += self.q * np.sqrt(d) * self.rng.normal(0, 1, 2)
            self.P[i] += self.q ** 2 * d * np.eye(2)
            self.pending_m[i] = 0.0

    def anchors(self, skip=None):
        """Beacons (and the portal radio) a robot can range to: cells, and the error in where each is mapped."""
        cells = [tuple(int(x) for x in p) for p in self.sim.beacons.pos]
        cells = [c for c in cells if c != skip]
        pts = [tuple(self.sim.mine.entrance)] + cells
        return np.array(pts, dtype=np.int64), np.array([np.zeros(2)] + [self.beacon_err.get(c, np.zeros(2)) for c in cells])

    def correct(self, r, skip=None):
        """Kalman update against up to `max_anchors` beacons in clear line of sight."""
        cfg, i = self.cfg, r.id
        pts, off = self.anchors(skip)
        pos = np.asarray(r.pos)
        d = np.hypot(*(pts - pos).T)
        near = np.argsort(d, kind="stable")[: 3 * cfg.max_anchors]
        near = near[d[near] <= self.sim.beacons.radio.max_cells]
        if near.size:
            clear = self.sim.beacons.radio.clear(np.repeat([pos], near.size, 0), pts[near])
            near = near[clear][: cfg.max_anchors]
        for j in near:
            rho = d[j] * cfg.cell_m
            b = off[j]
            if rho < 1e-9:                      # parked on the beacon: a direct position fix
                R = cfg.proximity_sd_m ** 2 * np.eye(2)
                z = b + cfg.proximity_sd_m * self.rng.normal(0, 1, 2)      # where the map says this is, + noise
                K = self.P[i] @ np.linalg.inv(self.P[i] + R)
                self.err[i] += K @ (z - self.err[i])
                self.P[i] = (np.eye(2) - K) @ self.P[i]
            else:                               # a range: corrects the error along the line to the beacon only
                true_vec = (pos - pts[j]) * cfg.cell_m
                believed = true_vec + self.err[i] - b
                expect = np.hypot(*believed)
                H = believed / max(expect, 1e-9)
                measured = rho + cfg.range_sd_m * self.rng.normal()
                # the map itself may be stretched between here and that beacon, so distant fixes count less
                R = cfg.range_sd_m ** 2 + self.q ** 2 * rho
                K = self.P[i] @ H / (H @ self.P[i] @ H + R)
                self.err[i] += K * (measured - expect)
                self.P[i] = self.P[i] - np.outer(K, H @ self.P[i])
            self.P[i] = 0.5 * (self.P[i] + self.P[i].T)
            self.fixes += 1

    def see_walls(self, pos):
        """Cast the beams from a cell. Returns, for each axis (north-south, east-west), the open cells whose
        wall facing that way was hit. Each patch of wall counts once, however many beams land on it."""
        m = self.sim.mine
        rr = np.clip(self.beams[..., 0] + pos[0], 0, m.h - 1)
        cc = np.clip(self.beams[..., 1] + pos[1], 0, m.w - 1)
        solid = ~m.tunnel[rr, cc]
        hit = solid.argmax(1)
        b = np.nonzero(solid.any(1) & (hit > 0))[0]
        front = np.stack([rr[b, hit[b] - 1], cc[b, hit[b] - 1]], 1)         # the open cell before the wall
        step = np.stack([rr[b, hit[b]], cc[b, hit[b]]], 1) - front
        # a beam that slips in diagonally past a corner tells neither axis cleanly: ignore it
        return [np.unique(front[(step[:, ax] != 0) & (step[:, 1 - ax] == 0)], axis=0) for ax in (0, 1)]

    def scan(self, r):
        """Match a lidar scan to the walls this robot has on its map: one Kalman step per direction seen."""
        cfg, i = self.cfg, r.id
        knows = self.sim.knowledge.tunnel[i] if self.sim.knowledge is not None else self.sim.mine.tunnel
        for ax, cells in enumerate(self.see_walls(r.pos)):
            cells = cells[knows[cells[:, 0], cells[:, 1]] & np.isfinite(self.wall_err[cells[:, 0], cells[:, 1], 0])]
            if not len(cells):
                continue                        # no mapped wall faces this way: this direction stays unknown
            drawn_at = self.wall_err[cells[:, 0], cells[:, 1], ax].mean()       # how far off the map has them
            sd = cfg.lidar_wall_sd_m / np.sqrt(len(cells))
            R = sd ** 2 + cfg.lidar_map_sd_m ** 2
            K = self.P[i][:, ax] / (self.P[i][ax, ax] + R)
            measured = drawn_at + sd * self.rng.normal() + cfg.lidar_map_sd_m * self.rng.normal()
            self.err[i] += K * (measured - self.err[i][ax])
            self.P[i] = self.P[i] - np.outer(K, self.P[i][ax])
            self.P[i] = 0.5 * (self.P[i] + self.P[i].T)
            # scanning the same wall again is not new evidence: a robot can't be surer than its map is true
            self.P[i][ax, ax] = max(self.P[i][ax, ax], cfg.lidar_map_sd_m ** 2)
            self.scans += 1

    def broke(self, r, face):
        """New walls: they go on the map where the robot that cut them thinks they are."""
        if self.lidar:
            self.wall_err[face] = self.err[r.id]
            self._frame = (None, None)

    def update(self, r, skip=None):
        if self.sim.mine.is_yard(r.pos):        # the yard is surveyed
            self.err[r.id], self.P[r.id], self.pending_m[r.id] = 0.0, 0.0, 0.0
            return
        if self.pending_m[r.id] <= 0:
            return
        self.predict(r.id)
        if self.lidar:
            self.scan(r)
        if self.fixes_on:
            self.correct(r, skip)

    def dropped(self, r):
        """The robot just dropped the newest beacon: it goes on the map where the robot thinks it is."""
        cell = tuple(int(x) for x in self.sim.beacons.pos[-1])
        self.update(r, skip=cell)
        self.beacon_err[cell] = self.err[r.id].copy()
        self._frame = (None, None)

    def passed_beacon(self, cell):
        return self.fixes_on and bool((self.sim.beacons.pos == cell).all(1).any())

    # ------------------------------------------------------------- filing readings, looking things up
    def label(self, r, cell):
        """The cell this robot writes down for what it sees at `cell`."""
        s = np.rint(self.err[r.id] / self.cfg.cell_m).astype(int)
        m = self.sim.mine
        out = (int(np.clip(cell[0] + s[0], 0, m.h - 1)), int(np.clip(cell[1] + s[1], 0, m.w - 1)))
        self.filed += 1
        self.filed_right += out == (int(cell[0]), int(cell[1]))
        return out

    def _decorrelation(self, r, length_scale):
        """sqrt(2(1 - correlation)): the spread between rock here and rock at the label, in units of rock sd."""
        sd = np.sqrt(np.diag(self.P[r.id])) / self.cfg.cell_m
        c = 1.0
        for s in sd:
            key = (round(float(s), 2), length_scale)
            if key not in self._corr:
                self._corr[key] = expected_correlation(*key)
            c *= self._corr[key]
        return float(np.sqrt(max(2.0 * (1.0 - c), 0.0)))

    def grade_doubt(self, r):
        """Extra relative error on a grade reading because it may be filed under the wrong cell."""
        return self.cfg.position_grade_logsd * self._decorrelation(r, self.cfg.gp_length_scale)

    def hardness_doubt(self, r):
        return self.cfg.hardness_signal_std * self._decorrelation(r, self.cfg.hardness_length_scale)

    def frame(self):
        """Per cell: how far the shared map is bent there, in metres: the error of the nearest beacon, or with
        lidar the error of the mapped walls around it."""
        b = self.sim.beacons
        key = (b.dropped, b.buried)
        if self._frame[0] != key:
            m = self.sim.mine
            out = np.zeros((m.h, m.w, 2))
            if self.lidar:
                # a scan matches all the walls around, so the map's local error is their average (about 1.5 m round)
                known = np.isfinite(self.wall_err[..., 0])
                near = distance_transform_edt(~known, return_distances=False, return_indices=True)
                w = gaussian_filter(known.astype(float), 3.0)
                smooth = np.stack([gaussian_filter(np.where(known, self.wall_err[..., k], 0.0), 3.0) / np.maximum(w, 1e-12)
                                   for k in (0, 1)], -1)
                out = smooth[near[0], near[1]]
            elif self.fixes_on:
                pts, off = self.anchors()
                rr, cc = np.indices((m.h, m.w))
                d2 = (rr[..., None] - pts[:, 0]) ** 2 + (cc[..., None] - pts[:, 1]) ** 2
                out = off[d2.argmin(-1)]
            self._frame = (key, out)
        return self._frame[1]

    def at_true(self, *maps, robot=None):
        """Read maps (stored under believed cells) for the real cells: what the swarm's map says about each
        real spot. With `robot`, add that robot's own disagreement with the shared map."""
        shift = self.frame()
        if robot is not None:
            shift = shift + (self.err[robot.id] - shift[robot.pos])
        m = self.sim.mine
        rr, cc = np.indices((m.h, m.w))
        s = np.rint(shift / self.cfg.cell_m).astype(int)
        r, c = np.clip(rr + s[..., 0], 0, m.h - 1), np.clip(cc + s[..., 1], 0, m.w - 1)
        return [None if a is None else a[r, c] for a in maps]

    # ------------------------------------------------------------- measuring how well it works
    def end_tick(self):
        frame, mine = self.frame(), self.sim.mine
        for r in self.sim.robots:
            self.update(r)
            if not mine.is_yard(r.pos):
                rel = self.err[r.id] - frame[r.pos]
                sd = np.sqrt(np.trace(self.P[r.id]))
                m2 = float(rel @ np.linalg.solve(self.P[r.id] + 1e-6 * np.eye(2), rel))
                self.history.append((self.sim.tick, r.id, float(np.hypot(*self.err[r.id])), float(np.hypot(*rel)), sd, m2))
            if self.trace is not None:
                self.trace.append((self.sim.tick, r.id, *self.err[r.id].tolist(), float(np.sqrt(np.trace(self.P[r.id])))))

    def summary(self):
        if not self.history:
            return {"mode": self.cfg.localization}
        h = np.array(self.history)
        be = np.array(list(self.beacon_err.values())) if self.beacon_err else np.zeros((1, 2))
        rms = lambda v: round(float(np.sqrt((v ** 2).mean())), 2)  # noqa: E731
        return {
            "mode": self.cfg.localization,
            "error_vs_real_mine_m": rms(h[:, 2]), "error_vs_real_mine_p95_m": round(float(np.percentile(h[:, 2], 95)), 2),
            "error_vs_swarm_map_m": rms(h[:, 3]), "error_vs_swarm_map_p95_m": round(float(np.percentile(h[:, 3], 95)), 2),
            "robots_own_doubt_m": rms(h[:, 4]),
            "within_95pct_ellipse_pct": round(100.0 * float((h[:, 5] <= 5.991).mean()), 1),   # should be ~95
            "readings_filed_in_right_cell_pct": round(100.0 * self.filed_right / max(self.filed, 1), 1),
            "worst_beacon_error_m": round(float(np.hypot(*be.T).max()), 2),
            "beacon_fixes": self.fixes, **({"lidar_fixes": self.scans} if self.lidar else {}),
        }
