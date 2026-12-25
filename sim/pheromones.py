"""Digital pheromones stored on beacons that robots drop in the tunnels.

Hardware story: small battery-powered BLE/UWB tags. Each tag stores one
"to_ore" strength and the time it was last written. Robots within radio range
read and write it; nothing needs a link back to the surface.

- Evaporation is just time decay, computed at read time: s * exp(-age / tau).
- Diffusion is gossip: neighbouring beacons nudge toward each other's values.

Radio (realism step 6, cfg.radio == "tunnel"): ranges are no longer straight lines through rock.
Every read, write and gossip needs a real radio link (sim/radio.py), and robots drop the next beacon
while they can still hear the last one, so the chain back to the portal stays unbroken around corners.
"""
import numpy as np

from .radio import Radio


class BeaconNetwork:
    def __init__(self, cfg, shape, mine=None):
        self.cfg = cfg
        self.shape = shape
        self.mine = mine
        self.radio = Radio(cfg, mine) if cfg.radio == "tunnel" else None
        self.dropped = 0
        self.buried = 0
        # step 6: does each beacon have a radio route back to the portal? Beacons advertise this
        # (like a mesh routing table), refreshed on every drop or loss and every few minutes
        self.route = np.zeros(0, dtype=bool)
        self.links = np.zeros((0, 2), dtype=np.int64)    # node pairs; node 0 is the portal radio
        self.islands = 0
        self.pos = np.zeros((0, 2), dtype=float)
        self.strength = np.zeros(0)
        self.t_written = np.zeros(0)
        rr, cc = np.indices(shape)
        self._cells = np.stack([rr.ravel(), cc.ravel()], axis=1).astype(float)
        self._map_cache = (None, None)
        R = int(np.floor(cfg.beacon_range))
        dr, dc = np.mgrid[-R:R + 1, -R:R + 1]
        near = np.hypot(dr, dc) <= cfg.beacon_range
        self._read_offsets = np.stack([dr[near], dc[near]], 1)     # cells a beacon can be read from

    def __len__(self):
        return len(self.strength)

    # --- placement -----------------------------------------------------------
    def maybe_drop(self, cell, tick, prev=None):
        routed = None
        if self.radio is None:
            if len(self) and np.min(np.hypot(*(self.pos - cell).T)) < self.cfg.beacon_spacing:
                return False
        else:
            cell = tuple(int(x) for x in cell)
            near = np.flatnonzero(np.hypot(*(self.pos - cell).T) < self.cfg.beacon_spacing) if len(self) \
                else np.zeros(0, dtype=int)
            heard = near[self.radio.linked(np.repeat([cell], near.size, 0), self.pos[near])] if near.size else near
            if self.route[heard].any():
                return False                            # a beacon with a route to the portal is close by
            # No routed beacon nearby. Drop one here if the chain still reaches this cell, to extend
            # or repair it. If it doesn't (the robot has just turned a corner), drop it one step back,
            # where it could still hear the chain: SubT teams learned to drop "before you lose it".
            pts = self.routed_points()
            if self.radio.hears_any(cell, pts):
                routed = True
            elif (prev is not None and not self.mine.is_yard(prev) and self.radio.hears_any(prev, pts)
                  and not (len(self) and np.all(self.pos == np.asarray(prev, dtype=float), axis=1).any())):
                cell, routed = tuple(int(x) for x in prev), True
            elif heard.size:
                return False                            # out of the network's reach; a drop here can't help
            else:
                routed = False                          # plain spacing rule
        self.pos = np.vstack([self.pos, np.array(cell, dtype=float)])
        self.strength = np.append(self.strength, 0.0)
        self.t_written = np.append(self.t_written, tick)
        self.dropped += 1
        if self.radio is not None:
            self.route = np.append(self.route, routed)
            self.update_routes()
            self._map_cache = (None, None)
        return True

    def routed_points(self):
        """The portal radio plus every beacon with a route to it."""
        return np.vstack([np.asarray(self.mine.entrance, dtype=float)[None, :], self.pos[self.route]])

    def update_routes(self):
        """Step 6: which beacons can reach the portal, hop by hop (connected components of the links)."""
        if self.radio is None:
            return
        nodes = np.vstack([np.asarray(self.mine.entrance, dtype=float)[None, :], self.pos])
        label, self.links = self.radio.components(nodes)
        ok = label == label[0]
        self.route = ok[1:]
        self.islands = len(set(label[1:][~self.route].tolist()))

    def bury(self, cell):
        """A beacon in a void that gets backfilled is lost with it."""
        if not len(self):
            return
        keep = ~np.all(self.pos == np.asarray(cell, dtype=float), axis=1)
        if keep.all():
            return
        self.buried += int((~keep).sum())
        self.pos, self.strength, self.t_written = self.pos[keep], self.strength[keep], self.t_written[keep]
        self._map_cache = (None, None)
        if self.radio is not None:
            self.route = self.route[keep]
            self.update_routes()

    # --- read / write ----------------------------------------------------------
    def current(self, tick):
        """Every beacon's strength after evaporation up to `tick`."""
        return self.strength * np.exp(-(tick - self.t_written) / self.cfg.pheromone_tau)

    def in_range(self, cell):
        if not len(self):
            return np.zeros(0, dtype=int)
        d = np.hypot(*(self.pos - np.asarray(cell, dtype=float)).T)
        idx = np.flatnonzero(d <= self.cfg.beacon_range)
        if self.radio is not None and idx.size:
            idx = idx[self.radio.linked(self.pos[idx], np.repeat([cell], idx.size, 0))]
        return idx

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
        if self.radio is not None:          # only neighbours it can actually hear
            pairs = self.radio.pair_links(self.pos, 1.5 * self.cfg.beacon_spacing)
            nbr = np.zeros((n, n), dtype=bool)
            nbr[pairs[:, 0], pairs[:, 1]] = nbr[pairs[:, 1], pairs[:, 0]] = True
        else:
            d = np.hypot(self.pos[:, None, 0] - self.pos[None, :, 0], self.pos[:, None, 1] - self.pos[None, :, 1])
            nbr = (d > 0) & (d <= 1.5 * self.cfg.beacon_spacing)
        counts = nbr.sum(1)
        nbr_mean = np.where(counts > 0, (nbr * s[None, :]).sum(1) / np.maximum(counts, 1), s)
        self.strength = s + self.cfg.gossip_rate * (nbr_mean - s) * (counts > 0)
        self.t_written[:] = tick
        self._map_cache = (None, None)

    def field_heard(self, tick, cell):
        """Step 11: the same, but only from beacons a robot standing at `cell` can hear itself."""
        if not len(self):
            return np.zeros(self.shape)
        near = np.hypot(*(self.pos - np.asarray(cell)).T) <= self.radio.max_cells
        near[near] = self.radio.linked(np.repeat([cell], int(near.sum()), 0), self.pos[near])
        return self._field_tunnel(tick, near)

    def field(self, tick):
        """Pheromone each cell would 'smell': the strongest beacon within radio range."""
        if self._map_cache[0] == tick:
            return self._map_cache[1]
        out = np.zeros(self.shape)
        if len(self) and self.radio is not None:
            out = self._field_tunnel(tick)
        elif len(self):
            s = self.current(tick)
            d = np.hypot(self._cells[:, None, 0] - self.pos[None, :, 0],
                         self._cells[:, None, 1] - self.pos[None, :, 1])
            vals = np.where(d <= self.cfg.beacon_range, s[None, :], 0.0)
            out = vals.max(1).reshape(self.shape)
        self._map_cache = (tick, out)
        return out

    def _field_tunnel(self, tick, only=None):
        """Step 6: a tunnel cell smells beacons it can hear within read range. A face is smelled from
        the tunnel beside it, where the robot would stand."""
        s = self.current(tick)
        if only is not None:
            s = np.where(only, s, 0.0)
        pos = self.pos.astype(np.int64)
        k = len(self._read_offsets)
        src = np.repeat(pos, k, 0)
        dst = src + np.tile(self._read_offsets, (len(pos), 1))
        val = np.repeat(s, k)
        h, w = self.shape
        ok = (dst[:, 0] >= 0) & (dst[:, 0] < h) & (dst[:, 1] >= 0) & (dst[:, 1] < w)
        src, dst, val = src[ok], dst[ok], val[ok]
        ok = self.mine.tunnel[dst[:, 0], dst[:, 1]]
        src, dst, val = src[ok], dst[ok], val[ok]
        ok = self.radio.linked(src, dst)
        out = np.zeros(self.shape)
        np.maximum.at(out, (dst[ok, 0], dst[ok, 1]), val[ok])
        side = np.zeros(self.shape)
        side[1:, :] = np.maximum(side[1:, :], out[:-1, :])
        side[:-1, :] = np.maximum(side[:-1, :], out[1:, :])
        side[:, 1:] = np.maximum(side[:, 1:], out[:, :-1])
        side[:, :-1] = np.maximum(side[:, :-1], out[:, 1:])
        return np.where(self.mine.tunnel, out, side)
