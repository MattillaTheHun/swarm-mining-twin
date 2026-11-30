"""MineMap: the hidden truth (grade + leachability) and the physical tunnels.

Grid convention: arrays are indexed [row, col] = [y, x]; a cell is a (row, col)
tuple. The portal yard sits on the left edge; the hidden veins sit to the right.
"""
import numpy as np
from scipy.ndimage import gaussian_filter

NEIGHBORS4 = ((-1, 0), (1, 0), (0, -1), (0, 1))


class MineMap:
    def __init__(self, cfg, rng):
        self.cfg = cfg
        self.h, self.w = cfg.height, cfg.width
        self._build_portal()
        self.veins = self._make_veins(rng)
        self.grade = self._make_grade(rng)               # % TREO, hidden from robots
        self.leachability = self._make_leachability(rng)  # 0..1, hidden from robots
        self.tunnel = np.zeros((self.h, self.w), dtype=bool)
        self.tunnel[self.yard] = True
        for c in range(self.drift_start[1], self.drift_start[1] + cfg.start_drift_len):
            self.tunnel[self.mid, c] = True          # old exploration drift: two lanes, so robots can pass
            self.tunnel[self.mid + 1, c] = True
        self.dug_tick = np.full((self.h, self.w), -1, dtype=int)  # when each cell was excavated
        self.muck = {}      # realism: broken rock waiting to be hauled, cell -> [tonnes, grade, leachability]
        if cfg.rock_field:
            self.ucs = self._make_rock()                          # MPa, hidden from robots
            self.dig_need, self.dig_kwh = self._dig_curves(self.ucs)
            self.dig_work = np.zeros((self.h, self.w))            # minutes of breaking already done
            self.known_uncuttable = np.zeros((self.h, self.w), dtype=bool)

    # ------------------------------------------------------------------ layout
    def _build_portal(self):
        self.mid = self.h // 2
        self.yard = np.zeros((self.h, self.w), dtype=bool)
        self.yard[self.mid - 3:self.mid + 4, 0:3] = True       # 7 x 3 surface yard
        self.entrance = (self.mid, 2)                          # where robots "arrive home"
        self.dump = (self.mid, 1)
        self.bays = [(self.mid - 3 + 2 * i, 0) for i in range(4)][: self.cfg.n_bays]
        self.drift_start = (self.mid, 3)

    def _make_veins(self, rng):
        """Each vein is a wandering polyline with grade that varies along its length (pods)."""
        cfg = self.cfg
        veins = []
        for i in range(cfg.n_veins):
            if i == 0:   # make sure one vein passes reasonably near the access drift
                r = self.mid + rng.uniform(-6, 6)
                c = cfg.start_drift_len + 3 + rng.uniform(4, 9)
            else:
                r = rng.uniform(4, self.h - 5)
                c = rng.uniform(14, self.w - 6)
            heading = rng.uniform(0, 2 * np.pi)
            length = rng.uniform(18, 34)
            n = int(length / 0.5)
            pts = []
            for _ in range(n):
                pts.append((r, c))
                heading += rng.normal(0, 0.10)
                r2, c2 = r + 0.5 * np.sin(heading), c + 0.5 * np.cos(heading)
                if not (3 <= r2 <= self.h - 4 and 10 <= c2 <= self.w - 4):
                    heading += np.pi            # bounce off the model boundary
                    r2, c2 = r + 0.5 * np.sin(heading), c + 0.5 * np.cos(heading)
                r, c = r2, c2
            pts = np.array(pts)
            peak = rng.uniform(cfg.vein_grade_min, cfg.vein_grade_max)
            pods = gaussian_filter(rng.normal(0, 1, n), sigma=6, mode="nearest")
            pods = pods / (np.abs(pods).max() + 1e-9)
            along = peak * np.clip(0.65 + 0.35 * pods, 0.3, 1.0)
            veins.append({"points": pts, "grade_along": along, "peak": peak})
        return veins

    def _make_grade(self, rng):
        cfg = self.cfg
        rr, cc = np.mgrid[0:self.h, 0:self.w]
        cells = np.stack([rr.ravel(), cc.ravel()], axis=1).astype(float)
        noise = gaussian_filter(rng.normal(0, 1, (self.h, self.w)), sigma=2)
        noise /= noise.std() + 1e-9
        grade = cfg.background_grade * np.exp(0.4 * noise)
        for v in self.veins:
            d2 = ((cells[:, None, :] - v["points"][None, :, :]) ** 2).sum(-1)
            nearest = d2.argmin(axis=1)
            dmin2 = d2[np.arange(len(cells)), nearest]
            contrib = v["grade_along"][nearest] * np.exp(-dmin2 / (2 * cfg.vein_sigma ** 2))
            grade = np.maximum(grade, contrib.reshape(self.h, self.w))
        grade[self.yard] = 0.0
        return grade

    def _make_leachability(self, rng):
        """Smooth 'mineralogy' field plus a couple of carbonate-rich zones that leach poorly."""
        base = gaussian_filter(rng.normal(0, 1, (self.h, self.w)), sigma=6)
        base = (base - base.min()) / (np.ptp(base) + 1e-9)
        leach = 0.60 + 0.32 * base
        rr, cc = np.mgrid[0:self.h, 0:self.w]
        for v in self.veins[: self.cfg.carbonate_zones]:   # poor zones sit on rich veins: a real trap
            r0, c0 = v["points"][len(v["points"]) // 2]
            leach -= self.cfg.carbonate_strength * np.exp(-((rr - r0) ** 2 + (cc - c0) ** 2) / (2 * 4.0 ** 2))
        return np.clip(leach, 0.15, 0.95)

    def _make_rock(self):
        """Rock strength tied to the veins: weak altered margin, jointed vein, massive host.

        Uses its own random stream, so the grade and leachability fields (and hence the
        mine) are identical to the classic preset for the same seed.
        """
        cfg = self.cfg
        rng = np.random.default_rng([cfg.seed, 2])
        rr, cc = np.mgrid[0:self.h, 0:self.w]
        cells = np.stack([rr.ravel(), cc.ravel()], axis=1).astype(float)
        pts = np.concatenate([v["points"] for v in self.veins])
        d = np.sqrt(((cells[:, None, :] - pts[None, :, :]) ** 2).sum(-1).min(axis=1)).reshape(self.h, self.w)
        sig = lambda x: 1.0 / (1.0 + np.exp(-x / 0.5))   # noqa: E731  (soft class boundaries)
        w_vein = sig(cfg.vein_core_cells - d)
        w_margin = sig(cfg.vein_margin_cells - d) - w_vein
        w_host = 1.0 - w_vein - w_margin
        log_ucs = (w_vein * np.log(cfg.ucs_vein_mpa) + w_margin * np.log(cfg.ucs_margin_mpa)
                   + w_host * np.log(cfg.ucs_host_mpa))
        noise = gaussian_filter(rng.normal(0, 1, (self.h, self.w)), sigma=cfg.ucs_corr_cells)
        noise /= noise.std() + 1e-9
        return np.exp(log_ucs + cfg.ucs_logsd * noise)

    def _dig_curves(self, ucs):
        """Minutes and kWh to break one cell, log-linear between the scale-sheet anchors."""
        cfg = self.cfg
        x = np.array(cfg.dig_curve_ucs)

        def loglin(y):
            ly = np.log(np.array(y))
            slope_lo = (ly[1] - ly[0]) / (x[1] - x[0])
            slope_hi = (ly[-1] - ly[-2]) / (x[-1] - x[-2])
            out = np.interp(ucs, x, ly)
            out = np.where(ucs < x[0], ly[0] + slope_lo * (ucs - x[0]), out)
            out = np.where(ucs > x[-1], ly[-1] + slope_hi * (ucs - x[-1]), out)
            return np.exp(out)

        ticks = np.maximum(np.round(loglin(cfg.dig_curve_ticks)), 1.0)
        kwh = loglin(cfg.dig_curve_kwh)
        ticks = np.where(ucs > cfg.ucs_max_cuttable, np.inf, ticks)
        return ticks, kwh

    # ------------------------------------------------------------------ queries
    def in_bounds(self, cell, margin=0):
        r, c = cell
        return margin <= r < self.h - margin and margin <= c < self.w - margin

    def is_tunnel(self, cell):
        return bool(self.tunnel[cell])

    def is_yard(self, cell):
        return bool(self.yard[cell])

    def neighbors(self, cell):
        r, c = cell
        for dr, dc in NEIGHBORS4:
            n = (r + dr, c + dc)
            if self.in_bounds(n):
                yield n

    def faces(self):
        """Rock cells next to a tunnel that a robot could dig (not on the outer edge or yard)."""
        t = self.tunnel
        adj = np.zeros_like(t)
        adj[1:, :] |= t[:-1, :]
        adj[:-1, :] |= t[1:, :]
        adj[:, 1:] |= t[:, :-1]
        adj[:, :-1] |= t[:, 1:]
        mask = adj & ~t
        mask[0, :] = mask[-1, :] = False
        mask[:, 0] = mask[:, -1] = False
        mask[:, :3] = False                             # keep the surface yard intact
        return mask

    def tunnel_neighbors8(self):
        """How many of each cell's 8 neighbours are tunnel (1 = a drift tip, more = widening)."""
        t = np.pad(self.tunnel.astype(int), 1)
        h, w = self.h, self.w
        return sum(t[1 + dr:1 + dr + h, 1 + dc:1 + dc + w]
                   for dr in (-1, 0, 1) for dc in (-1, 0, 1) if (dr, dc) != (0, 0))

    def excavate(self, cell, tick):
        self.tunnel[cell] = True
        self.dug_tick[cell] = tick
        return self.grade[cell], self.leachability[cell]

    def ore_mask(self):
        return self.grade >= self.cfg.cutoff_grade
