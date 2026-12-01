"""Digital pheromones stored on beacons that robots drop in the tunnels.

Hardware story: small battery-powered BLE/UWB tags. Each tag stores one
"to_ore" strength and the time it was last written. Robots within radio range
read and write it; nothing needs a link back to the surface.

- Evaporation is just time decay, computed at read time: s * exp(-age / tau).
- Diffusion is gossip: neighbouring beacons nudge toward each other's values.
"""
import numpy as np


class BeaconNetwork:
    def __init__(self, cfg, shape):
        self.cfg = cfg
        self.shape = shape
        self.pos = np.zeros((0, 2), dtype=float)
        self.strength = np.zeros(0)
        self.t_written = np.zeros(0)
        rr, cc = np.indices(shape)
        self._cells = np.stack([rr.ravel(), cc.ravel()], axis=1).astype(float)
        self._map_cache = (None, None)

    def __len__(self):
        return len(self.strength)

    # --- placement -----------------------------------------------------------
    def maybe_drop(self, cell, tick):
        if len(self) and np.min(np.hypot(*(self.pos - cell).T)) < self.cfg.beacon_spacing:
            return False
        self.pos = np.vstack([self.pos, np.array(cell, dtype=float)])
        self.strength = np.append(self.strength, 0.0)
        self.t_written = np.append(self.t_written, tick)
        return True

    def bury(self, cell):
        """A beacon in a void that gets backfilled is lost with it."""
        if not len(self):
            return
        keep = ~np.all(self.pos == np.asarray(cell, dtype=float), axis=1)
        if keep.all():
            return
        self.pos, self.strength, self.t_written = self.pos[keep], self.strength[keep], self.t_written[keep]
        self._map_cache = (None, None)

    # --- read / write ----------------------------------------------------------
    def current(self, tick):
        """Every beacon's strength after evaporation up to `tick`."""
        return self.strength * np.exp(-(tick - self.t_written) / self.cfg.pheromone_tau)

    def in_range(self, cell):
        if not len(self):
            return np.zeros(0, dtype=int)
        d = np.hypot(*(self.pos - np.asarray(cell, dtype=float)).T)
        return np.flatnonzero(d <= self.cfg.beacon_range)

    def read(self, cell, tick):
        idx = self.in_range(cell)
        return float(self.current(tick)[idx].max()) if idx.size else 0.0

    def deposit(self, cell, amount, tick):
        idx = self.in_range(cell)
        if idx.size == 0 or amount <= 0:
            return
        now = self.current(tick)[idx]
        self.strength[idx] = np.minimum(now + amount, 5.0)
        self.t_written[idx] = tick
        self._map_cache = (None, None)

    def gossip(self, tick):
        """Neighbouring beacons (within 1.5x spacing) share a little of their difference."""
        n = len(self)
        if n < 2:
            return
        s = self.current(tick)
        d = np.hypot(self.pos[:, None, 0] - self.pos[None, :, 0], self.pos[:, None, 1] - self.pos[None, :, 1])
        nbr = (d > 0) & (d <= 1.5 * self.cfg.beacon_spacing)
        counts = nbr.sum(1)
        nbr_mean = np.where(counts > 0, (nbr * s[None, :]).sum(1) / np.maximum(counts, 1), s)
        self.strength = s + self.cfg.gossip_rate * (nbr_mean - s) * (counts > 0)
        self.t_written[:] = tick
        self._map_cache = (None, None)

    def field(self, tick):
        """Pheromone each cell would 'smell': the strongest beacon within radio range."""
        if self._map_cache[0] == tick:
            return self._map_cache[1]
        out = np.zeros(self.shape)
        if len(self):
            s = self.current(tick)
            d = np.hypot(self._cells[:, None, 0] - self.pos[None, :, 0],
                         self._cells[:, None, 1] - self.pos[None, :, 1])
            vals = np.where(d <= self.cfg.beacon_range, s[None, :], 0.0)
            out = vals.max(1).reshape(self.shape)
        self._map_cache = (tick, out)
        return out
