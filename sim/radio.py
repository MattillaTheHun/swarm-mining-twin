"""Radio links in robot-sized tunnels (realism step 6).

Underground, radio follows the tunnels, not the map. Each link is judged with a small decibel budget,
built from NIOSH's mine-tunnel measurements and scaled down to 0.5 m drifts (values: docs/scale_sheet.md):

    loss = L0 + tunnel_loss x (metres beyond the first) + rock_loss x (metres of rock on the straight line)

A link works if the loss fits within the budget. With the default numbers:
- along a straight drift, about 17 m (34 cells);
- through 0.5 m of rock (one cell), only over a few metres; through 1 m of rock, never;
- around a corner, only if both ends are within about 1 m of it. Corners need no rule of their own:
  the straight line between the ends cuts the rock at the inside of the bend, which is why measured
  corner losses (27-58 dB at 2.4 GHz) behave like a cliff.

Everything here works on cell centres, so the cells a straight line crosses depend only on the offset
between its ends. Those are worked out once (a "ray stencil") and reused for every link.
"""
from functools import lru_cache

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


@lru_cache(maxsize=8)
def ray_stencil(radius):
    """For every grid offset within `radius` cells: the cells a straight line between the two cell
    centres passes through (end cells excluded) and the length of line inside each, in cells."""
    R = int(np.floor(radius))
    index = np.full((2 * R + 1, 2 * R + 1), -1, dtype=np.int64)
    starts, dists, cdr, cdc, clen = [0], [], [], [], []
    for dr in range(-R, R + 1):
        for dc in range(-R, R + 1):
            d = float(np.hypot(dr, dc))
            if d > radius:
                continue
            index[dr + R, dc + R] = len(dists)
            dists.append(d)
            if d > 0:
                n = 16 * int(np.ceil(d))                            # 16 samples per cell of length
                t = (np.arange(n) + 0.5) / n + 1e-7 * np.pi          # never exactly on a cell edge
                rr = np.floor(t * dr + 0.5).astype(int)
                cc = np.floor(t * dc + 0.5).astype(int)
                keep = ~(((rr == 0) & (cc == 0)) | ((rr == dr) & (cc == dc)))
                if keep.any():
                    cells, counts = np.unique(np.stack([rr[keep], cc[keep]], 1), axis=0, return_counts=True)
                    cdr += cells[:, 0].tolist()
                    cdc += cells[:, 1].tolist()
                    clen += (counts * d / n).tolist()
            starts.append(len(cdr))
    return {"R": R, "index": index, "starts": np.array(starts), "dist": np.array(dists),
            "dr": np.array(cdr, dtype=np.int64), "dc": np.array(cdc, dtype=np.int64), "len": np.array(clen)}


class Radio:
    """Link budget between points in the mine. Anything that isn't open tunnel blocks like rock
    (solid rock, backfill, barricaded voids)."""

    def __init__(self, cfg, mine):
        self.cfg = cfg
        self.mine = mine
        spare = cfg.radio_budget_db - cfg.radio_l0_db
        self.max_m = 1.0 + spare / cfg.radio_tunnel_db_m       # longest link, straight down a clear drift
        self.max_cells = self.max_m / cfg.cell_m
        self.st = ray_stencil(float(np.floor(self.max_cells)))

    def loss(self, src, dst):
        """Path loss in dB for each pair of cells (np.inf beyond the longest possible link)."""
        cfg, st = self.cfg, self.st
        src = np.asarray(src, dtype=np.int64).reshape(-1, 2)
        dst = np.asarray(dst, dtype=np.int64).reshape(-1, 2)
        out = np.full(len(src), np.inf)
        if not len(src):
            return out
        d = dst - src
        R = st["R"]
        inside = (np.abs(d) <= R).all(1)
        k = np.full(len(src), -1)
        k[inside] = st["index"][d[inside, 0] + R, d[inside, 1] + R]
        ok = k >= 0
        if not ok.any():
            return out
        kk, s = k[ok], src[ok]
        a = st["starts"][kk]
        n = st["starts"][kk + 1] - a
        pid = np.repeat(np.arange(len(kk)), n)
        ent = np.repeat(a, n) + np.arange(int(n.sum())) - np.repeat(np.cumsum(n) - n, n)
        blocked = ~self.mine.tunnel
        rock = np.bincount(pid, weights=blocked[s[pid, 0] + st["dr"][ent], s[pid, 1] + st["dc"][ent]]
                           * st["len"][ent], minlength=len(kk))
        dist_m = st["dist"][kk] * cfg.cell_m
        out[ok] = (cfg.radio_l0_db + cfg.radio_tunnel_db_m * np.maximum(dist_m - 1.0, 0.0)
                   + cfg.radio_rock_db_m * rock * cfg.cell_m)
        return out

    def linked(self, src, dst):
        return self.loss(src, dst) <= self.cfg.radio_budget_db

    def clear(self, src, dst):
        """Clear line of sight: the path loss is the open-tunnel loss, with no rock on the straight line."""
        cfg = self.cfg
        d_m = np.hypot(*(np.asarray(dst) - np.asarray(src)).T) * cfg.cell_m
        open_loss = cfg.radio_l0_db + cfg.radio_tunnel_db_m * np.maximum(d_m - 1.0, 0.0)
        return self.loss(src, dst) <= open_loss + 1e-6

    def hears_any(self, cell, points):
        """Can a radio at `cell` reach at least one of `points`?"""
        if not len(points):
            return False
        pts = np.asarray(points, dtype=np.int64).reshape(-1, 2)
        near = np.hypot(*(pts - np.asarray(cell)).T) <= self.max_cells
        if not near.any():
            return False
        return bool(self.linked(np.repeat([cell], near.sum(), 0), pts[near]).any())

    def pair_links(self, points, max_cells=None):
        """All linked pairs (i < j) among `points` within `max_cells` of each other."""
        pts = np.asarray(points, dtype=np.int64).reshape(-1, 2)
        if len(pts) < 2:
            return np.zeros((0, 2), dtype=np.int64)
        lim = self.max_cells if max_cells is None else max_cells
        d = np.hypot(pts[:, None, 0] - pts[None, :, 0], pts[:, None, 1] - pts[None, :, 1])
        i, j = np.nonzero(np.triu(d <= lim, 1))
        keep = self.linked(pts[i], pts[j])
        return np.stack([i[keep], j[keep]], 1)

    def components(self, points, max_cells=None):
        """Connected groups of radios. Returns (label per point, linked pairs)."""
        pts = np.asarray(points, dtype=np.int64).reshape(-1, 2)
        links = self.pair_links(pts, max_cells)
        n = len(pts)
        g = coo_matrix((np.ones(len(links)), (links[:, 0], links[:, 1])), shape=(n, n)) if len(links) \
            else coo_matrix((n, n))
        return connected_components(g, directed=False)[1], links


class MeshMonitor:
    """Samples the mesh every few ticks: is each robot in radio contact with the portal, and how long
    are the blackouts? (Step 6 keeps the shared map ideal; this measures what that assumes.)"""

    def __init__(self, n_robots):
        self.samples = 0
        self.robot_samples = 0
        self.robot_connected = 0
        self.beacon_samples = 0
        self.beacon_connected = 0
        self.islands_max = 0
        self.run = np.zeros(n_robots, dtype=int)        # current blackout, in samples
        self.longest = np.zeros(n_robots, dtype=int)
        self.blackouts = []                             # finished blackouts, in samples
        self.last = None

    def record(self, radio, beacons, robots):
        beacons.update_routes()
        b_ok = beacons.route
        routed = beacons.routed_points()
        r_ok = np.array([radio.mine.is_yard(r.pos) or radio.hears_any(r.pos, routed) for r in robots], dtype=bool)
        self.samples += 1
        self.robot_samples += len(robots)
        self.robot_connected += int(r_ok.sum())
        self.beacon_samples += len(b_ok)
        self.beacon_connected += int(b_ok.sum())
        self.islands_max = max(self.islands_max, beacons.islands)
        for i, ok in enumerate(r_ok):
            if ok:
                if self.run[i]:
                    self.blackouts.append(int(self.run[i]))
                self.run[i] = 0
            else:
                self.run[i] += 1
                self.longest[i] = max(self.longest[i], self.run[i])
        self.last = {"beacon_ok": b_ok.copy(), "robot_ok": r_ok, "links": beacons.links.copy()}
