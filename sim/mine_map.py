"""MineMap: the hidden truth (grade + leachability) and the physical tunnels.

Grid convention: arrays are indexed [row, col] = [y, x]; a cell is a (row, col)
tuple. The portal yard sits on the left edge; the hidden veins sit to the right.
"""
import numpy as np
from scipy.ndimage import gaussian_filter, minimum_filter

NEIGHBORS4 = ((-1, 0), (1, 0), (0, -1), (0, 1))
RING8 = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))   # clockwise from north

# backfill states of an excavated cell (realism step 4)
FILL_NONE, FILL_PENDING, FILL_WASTE, FILL_CEMENT = 0, 1, 2, 3


def dilate4(mask):
    """Cells that are in `mask` or share an edge with a cell in it."""
    out = mask.copy()
    out[1:, :] |= mask[:-1, :]
    out[:-1, :] |= mask[1:, :]
    out[:, 1:] |= mask[:, :-1]
    out[:, :-1] |= mask[:, 1:]
    return out


def _box_sums(a, k):
    """Sum of `a` over every k x k window, indexed by the window's top-left cell."""
    s = np.zeros((a.shape[0] + 1, a.shape[1] + 1), dtype=np.int64)
    s[1:, 1:] = a.cumsum(0).cumsum(1)
    return s[k:, k:] - s[:-k, k:] - s[k:, :-k] + s[:-k, :-k]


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
        self.fill_state = np.zeros((self.h, self.w), dtype=np.int8)   # FILL_* (all zero in classic)
        if cfg.rock_field:
            self.ucs = self._make_rock()                          # MPa, hidden from robots
            self.dig_need, self.dig_kwh = self._dig_curves(self.ucs)
            self.dig_work = np.zeros((self.h, self.w))            # minutes of breaking already done
            self.known_uncuttable = np.zeros((self.h, self.w), dtype=bool)
        if cfg.span_rule:
            self.span_cells = self._span_limits(self.ucs)         # widest safe roof, in cells
        if cfg.sensing == "realistic":
            self.th_ratio = self._make_th_ratio()                 # gamma per unit REE, hidden
        if cfg.span_rule or cfg.backfill != "none":
            self.last_use = np.full((self.h, self.w), -1, dtype=int)   # last tick a robot dug or stood here
            self.fill_kind = np.zeros((self.h, self.w), dtype=np.int8)  # what a pending void is waiting for
            self.fill_t = np.zeros((self.h, self.w))                    # tonnes placed so far
            self.cure_until = np.zeros((self.h, self.w), dtype=int)     # cemented fill: tick it may be exposed
            self.filled_tick = np.full((self.h, self.w), -1, dtype=int) # tick the fill was completed

    # ------------------------------------------------------------------ layout
    def _build_portal(self):
        self.mid = self.h // 2
        self.yard = np.zeros((self.h, self.w), dtype=bool)
        half = max(3, self.cfg.n_bays - 1)                     # the yard grows if more than 4 bays need room
        self.yard[self.mid - half:self.mid + half + 1, 0:3] = True       # 7 x 3 surface yard
        self.entrance = (self.mid, 2)                          # where robots "arrive home"
        self.dump = (self.mid, 1)
        self.bays = [(self.mid - half + 2 * i, 0) for i in range(self.cfg.n_bays)]
        self.drift_start = (self.mid, 3)

    def _make_veins(self, rng):
        """Each vein is a wandering polyline with grade that varies along its length (pods)."""
        cfg = self.cfg
        veins = []
        for i in range(cfg.n_veins):
            if i == 0 and cfg.vein_near_portal:   # make sure one vein passes reasonably near the access drift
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
            veins.append({"points": pts, "grade_along": along, "peak": peak,
                          "sigma_along": np.full(n, cfg.vein_sigma)})
        if cfg.geology == "rough":
            self._roughen(veins)
        return veins

    def _roughen(self, veins):
        """Step 8: real narrow veins are erratic. Barren stretches along strike, width that pinches and
        swells, and faults that shift every vein beyond them. Own random stream: the smooth geology for
        the same seed is untouched."""
        cfg = self.cfg
        rng = np.random.default_rng([cfg.seed, 8])
        for v in veins:
            v["mapped"] = v["points"].copy()      # where a geologist would project it, unaware of the faults
            n = len(v["points"])
            s = gaussian_filter(rng.normal(0, 1, n), sigma=8, mode="nearest")      # ~4 m correlation
            barren = s < np.quantile(s, cfg.barren_share)
            v["grade_along"] = np.where(barren, cfg.background_grade * 2.0, v["grade_along"])
            w = gaussian_filter(rng.normal(0, 1, n), sigma=6, mode="nearest")
            w = w / (w.std() + 1e-9)
            v["sigma_along"] = cfg.vein_sigma * np.clip(np.exp(cfg.pinch_swell_logsd * w), 0.4, 1.6)
        for _ in range(cfg.n_faults):
            p0 = np.array([rng.uniform(4, self.h - 5), rng.uniform(12, self.w - 6)])
            ang = rng.uniform(0, np.pi)
            along = np.array([np.sin(ang), np.cos(ang)])
            normal = np.array([-along[1], along[0]])
            shift = rng.uniform(*cfg.fault_offset_cells) * rng.choice([-1.0, 1.0])
            for v in veins:
                side = (v["points"] - p0) @ normal > 0
                v["points"] = np.where(side[:, None], v["points"] + shift * along, v["points"])
            self.faults = getattr(self, "faults", []) + [(p0, along)]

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
            sig = v["sigma_along"][nearest]
            contrib = v["grade_along"][nearest] * np.exp(-dmin2 / (2 * sig ** 2))
            grade = np.maximum(grade, contrib.reshape(self.h, self.w))
        if cfg.geology == "rough" and cfg.nugget_logsd > 0:   # cell-scale scatter inside the veins
            nug = np.random.default_rng([cfg.seed, 9]).normal(0, cfg.nugget_logsd, grade.shape)
            vein = grade > 2 * cfg.background_grade
            grade = np.where(vein, grade * np.exp(nug - cfg.nugget_logsd ** 2 / 2), grade)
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

    def _make_th_ratio(self):
        """Thorium per unit of rare earths, relative to the average: drifts in patches along the veins
        (monazite carries ~10x the thorium of bastnaesite). Own random stream, so the mine is unchanged."""
        cfg = self.cfg
        rng = np.random.default_rng([cfg.seed, 3])
        noise = gaussian_filter(rng.normal(0, 1, (self.h, self.w)), sigma=cfg.gamma_ratio_corr_cells / 2)
        noise /= noise.std() + 1e-9
        return np.exp(cfg.gamma_ratio_logsd * noise)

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
        mask = adj & ~t & (self.fill_state == FILL_NONE)     # (fill is never re-mined)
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

    # ------------------------------------------------------------- ground control (realism step 4)
    @property
    def solid(self):
        """Unmined rock (not tunnel, not fill)."""
        return ~self.tunnel & (self.fill_state == FILL_NONE)

    def open_roof(self):
        """Underground openings whose roof is unsupported: drifts, plus voids barricaded but not yet filled."""
        return (self.tunnel | (self.fill_state == FILL_PENDING)) & ~self.yard

    def _span_limits(self, ucs):
        """Maximum unsupported span per cell, in whole cells, log-linear in rock strength between the
        scale-sheet anchors (weak 1.75 m, vein 3 m, host 5 m) and held flat beyond them."""
        cfg = self.cfg
        span_m = np.exp(np.interp(np.log(ucs), np.log(cfg.span_curve_ucs), np.log(cfg.span_curve_m)))
        return np.maximum(np.floor(span_m / cfg.cell_m + 1e-9), 1).astype(int)

    def span_blocked(self, faces):
        """Faces whose excavation would open a roof wider than the rock can hold.

        UBC/NIOSH measure span as the largest circle that fits in the exposed roof. On a grid we use the
        largest open square: exact for straight drifts and rooms, a little generous for diagonal ones.
        Digging face c is refused if, with c open, some all-open k x k square containing c would be
        wider than the weakest rock in it allows (k > its limit). Fill counts as wall.
        """
        closed = (~self.open_roof()).astype(np.int64)
        rr, cc = np.indices(closed.shape)
        blocked = np.zeros(closed.shape, dtype=bool)
        lim = self.span_cells
        for k in range(2, int(lim.max()) + 2):
            if k > min(self.h, self.w):
                break
            n_closed = _box_sums(closed, k)
            one = n_closed == 1                       # exactly one closed cell: digging it opens the square
            if not one.any():
                continue
            wmin = minimum_filter(lim, size=k, mode="nearest")[k // 2:k // 2 + one.shape[0], k // 2:k // 2 + one.shape[1]]
            hit = one & (k > wmin)
            if not hit.any():
                continue
            r = _box_sums(closed * rr, k)[hit]
            c = _box_sums(closed * cc, k)[hit]
            ok = faces[r, c]
            blocked[r[ok], c[ok]] = True
        return blocked

    def max_open_square(self):
        """Side (cells) of the largest open square of roof anywhere underground."""
        o = self.open_roof()
        best = np.zeros((self.h + 1, self.w + 1), dtype=int)
        for r in range(self.h):
            for c in range(self.w):
                if o[r, c]:
                    best[r + 1, c + 1] = 1 + min(best[r, c + 1], best[r + 1, c], best[r, c])
        return int(best.max())

    def closing_keeps_connected(self, cell):
        """True if sealing this open cell can't cut the tunnel network in two: all of its open
        edge-neighbours stay linked around it (a 'simple point' test on its 8-cell ring)."""
        r0, c0 = cell
        ring = []
        for dr, dc in RING8:
            r, c = r0 + dr, c0 + dc
            ring.append(0 <= r < self.h and 0 <= c < self.w and bool(self.tunnel[r, c]))
        if not any(ring[0::2]):
            return True
        arcs = 0
        for i in range(8):            # count runs of open ring cells that contain an edge-neighbour
            if ring[i] and not ring[i - 1]:
                j, has_edge = i, False
                while ring[j % 8] and j < i + 8:
                    has_edge |= (j % 8) % 2 == 0
                    j += 1
                arcs += has_edge
        if all(ring):
            return True
        return arcs <= 1
