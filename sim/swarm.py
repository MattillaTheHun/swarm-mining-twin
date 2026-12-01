"""SwarmManager: the shared rules every robot follows. There is no central dispatcher.

Each robot scores the dig faces itself, using only:
  - the shared belief map (GP mean + uncertainty, and the learned recovery map),
  - pheromone it can smell on nearby beacons,
  - where other robots have said they're heading (to avoid crowding),
  - its own travel distance and battery.

This module also owns the physical bits every robot shares: cell reservations
(collision avoidance) and the charging bays + FIFO queue.
"""
from collections import deque

import numpy as np
from scipy.ndimage import maximum_filter

from .pathfinding import UNREACHABLE, bfs_distances, descend, path_from_parents
from .robot import State

PRIORITY = {State.TO_CHARGE: 0, State.HAUL: 1, State.TRAVEL: 2}


def _neighbor_min(field):
    """For every cell, the minimum of `field` over its four neighbours."""
    padded = np.pad(field, 1, constant_values=np.inf)
    return np.minimum.reduce([padded[:-2, 1:-1], padded[2:, 1:-1], padded[1:-1, :-2], padded[1:-1, 2:]])


class SwarmManager:
    def __init__(self, sim):
        self.sim = sim
        self.cfg = sim.cfg
        self.bays = [None] * self.cfg.n_bays
        self.queue = deque()
        self.queue_waits = []
        self.charges = 0
        self.value_maps = {}
        self.claims = {}            # realism: pile cell -> tonnes haulers are already coming for
        mine = sim.mine
        self.queue_slots = [(r, c) for c in (1, 2) for r in range(mine.mid - 3, mine.mid + 4)
                            if (r, c) not in (mine.entrance, mine.dump)]
        r = self.cfg.lookahead
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        self.footprint = (yy ** 2 + xx ** 2) <= r * r

    # ------------------------------------------------------------- value maps
    def update_value_maps(self):
        """UCB score per cell, then 'look ahead': a face is worth the best rock just behind it."""
        sim, cfg = self.sim, self.cfg
        mean, std = sim.belief.mean, sim.belief.std
        if cfg.feedback:
            rec_factor = np.clip(sim.recovery.mean, 0.05, 1.0) / cfg.recovery_prior
        else:
            rec_factor = np.ones_like(mean)
        rock = ~sim.mine.tunnel
        for role, kappa in (("scout", cfg.kappa_scout), ("forager", cfg.kappa_forager)):
            for key, factor in ((role, rec_factor), (role + "_grade", 1.0)):
                ucb = (mean + kappa * std) * factor
                ahead = maximum_filter(np.where(rock, ucb, -1.0), footprint=self.footprint, mode="constant", cval=-1.0)
                self.value_maps[key] = np.maximum(ucb, cfg.lookahead_discount * ahead)

    # ---------------------------------------------------------------- choosing
    def assign(self, robot):
        sim, cfg = self.sim, self.cfg
        if cfg.n_diggers and robot.role == "hauler":
            self._assign_hauler(robot)
            return
        in_yard = sim.mine.is_yard(robot.pos)
        if robot.full:
            self.send_home(robot, charge=False)
            return
        if sim.battery_critical(robot) or (in_yard and robot.battery < 40.0):
            self.send_home(robot, charge=True)
            return
        if cfg.payload_t and not cfg.n_diggers and robot.pile is not None:   # generalists: finish our pile first
            if robot.pile in sim.mine.muck:
                _, parent = bfs_distances(sim.mine.tunnel, robot.pos)
                path = path_from_parents(parent, robot.pos, robot.pile)
                if path is not None:
                    robot.fetch, robot.target_face = robot.pile, None
                    robot.go(State.TRAVEL, path)
                    return
            robot.pile = None
        choice = self.choose_face(robot)
        if choice is None:
            if robot.cargo or not in_yard:
                self.send_home(robot, charge=False)   # haul what you have / return to the nest
            return
        face, path = choice
        robot.target_face = face
        robot.go(State.TRAVEL, path)
        if robot.tethered and len(path) > cfg.tether_relocate_cells:
            robot.relocate = cfg.tether_relocate_ticks       # re-route the cable first

    # ------------------------------------------------------------- hauling (realism roles)
    def _assign_hauler(self, robot):
        sim, cfg = self.sim, self.cfg
        in_yard = sim.mine.is_yard(robot.pos)
        if robot.full:
            self.send_home(robot, charge=False)
            return
        if sim.battery_critical(robot) or (in_yard and robot.battery < 40.0):
            self.send_home(robot, charge=True)
            return
        target = self._choose_pile(robot)
        if target is None:
            if robot.cargo or not in_yard:
                self.send_home(robot, charge=False)          # haul a part load / wait at the nest
            return
        cell, path = target
        amount = min(sum(lot[3] for lot in sim.mine.muck[cell]) - self.claims.get(cell, 0.0),
                     cfg.payload_t - robot.load_t)
        self.claims[cell] = self.claims.get(cell, 0.0) + amount
        robot.claim = (cell, amount)
        robot.fetch, robot.target_face = cell, None
        robot.go(State.TRAVEL, path)

    def _choose_pile(self, robot):
        """Nearest worthwhile pile, with priority for piles that are holding a digger up."""
        sim, cfg, mine = self.sim, self.cfg, self.sim.mine
        if not mine.muck:
            return None
        dist, parent = bfs_distances(mine.tunnel, robot.pos)
        working = {r.pos for r in sim.robots if r is not robot and r.state == State.DIG}
        best = None
        for cell, lots in mine.muck.items():             # insertion order: deterministic
            left = sum(lot[3] for lot in lots) - self.claims.get(cell, 0.0)
            if left <= 1e-6:
                continue
            spots = [cell] + [n for n in mine.neighbors(cell) if mine.tunnel[n]]
            spots = [s for s in spots if s not in working and dist[s] < UNREACHABLE]
            if not spots:
                continue
            spot = min(spots, key=lambda s: (dist[s], s))
            blocking = cell in working and left >= cfg.face_muck_cap_t - 1e-9
            score = min(left, cfg.payload_t) / (dist[spot] + 20.0) * (2.0 if blocking else 1.0)
            if best is None or score > best[0]:
                best = (score, cell, spot)
        if best is None:
            return None
        _, cell, spot = best
        path = path_from_parents(parent, robot.pos, spot)
        return (cell, path) if path is not None else None

    def release_claim(self, robot):
        if robot.claim:
            cell, amount = robot.claim
            left = self.claims.get(cell, 0.0) - amount
            if left > 1e-9:
                self.claims[cell] = left
            else:
                self.claims.pop(cell, None)
            robot.claim = None

    def choose_face(self, robot):
        sim, cfg, mine = self.sim, self.cfg, self.sim.mine
        faces = sim.faces_mask
        dist, parent = bfs_distances(mine.tunnel, robot.pos)
        d = np.where(dist >= UNREACHABLE, np.inf, dist.astype(float))
        travel = _neighbor_min(d)
        home_from_face = _neighbor_min(sim.dist_home_f)
        if robot.tethered:      # cable power: no battery limit, but limited cable and no tangles
            need = None
        elif cfg.payload_t:     # realism: dig at least a minute (+ haul it out, for generalists)
            dig_need = (100.0 * cfg.tool_kw / 60.0 / cfg.battery_kwh if cfg.rock_field
                        else cfg.dig_ticks * cfg.dig_cost)
            haul = 0.0 if cfg.n_diggers else cfg.portal_leg_cost
            need = (travel + home_from_face) * cfg.move_cost + dig_need + haul + cfg.battery_margin
        else:
            cells_left = cfg.bucket_cells - len(robot.cargo)
            need = (travel + home_from_face) * cfg.move_cost + cells_left * cfg.dig_ticks * cfg.dig_cost + cfg.battery_margin
        if need is None:
            cand = faces & np.isfinite(travel) & (home_from_face <= cfg.tether_len_m / 0.5)
            for o in sim.robots:
                if o is robot or not o.tethered:
                    continue
                for spot in (o.pos, o.target_face):
                    if spot is None or sim.mine.is_yard(spot):
                        continue
                    rr, cc = np.ogrid[:mine.h, :mine.w]
                    cand &= np.hypot(rr - spot[0], cc - spot[1]) > cfg.tether_exclusion_cells
        else:
            cand = faces & np.isfinite(travel) & (robot.battery >= need)
        others = [r.target_face for r in sim.robots if r is not robot and r.target_face is not None]
        for f in others:
            cand[f] = False
        if not cand.any():
            return None
        key = "scout" if robot.role == "scout" else "forager"     # diggers choose faces like foragers
        score = self.value_maps[key] - cfg.travel_weight * np.where(np.isfinite(travel), travel, 0)
        score = score + cfg.pheromone_weight * sim.beacons.field(sim.tick)
        score = score - cfg.widen_penalty * sim.widen
        if cfg.rock_field:      # prefer rock the swarm believes is quicker to break (minus work already done)
            score = score - cfg.dig_time_weight * np.maximum(sim.expected_dig_ticks - mine.dig_work, 1.0)
        if others:
            o = np.array(others, dtype=float)
            rr, cc = np.nonzero(cand)
            dd = np.hypot(rr[:, None] - o[None, :, 0], cc[:, None] - o[None, :, 1])
            crowd = (dd <= cfg.crowd_radius).sum(1)
            score[rr, cc] -= cfg.crowd_penalty * crowd
        if key == "forager":
            # leave the nest only for faces worth it on grade (+ pheromone) alone;
            # the learned recovery map then decides WHICH of those faces to dig
            gate = score - self.value_maps["forager"] + self.value_maps["forager_grade"]
            cand &= gate >= cfg.forager_min_score
            if not cand.any():
                return None      # nothing worth digging yet: wait in the nest to be recruited
        score = np.where(cand, score, -np.inf)
        face = np.unravel_index(int(np.argmax(score)), score.shape)   # ties -> lowest index (deterministic)
        r, c = face
        best, best_d = None, np.inf
        for nb in mine.neighbors(face):
            if mine.tunnel[nb] and d[nb] < best_d:
                best, best_d = nb, d[nb]
        path = path_from_parents(parent, robot.pos, best)
        if path is None:
            return None
        return (int(r), int(c)), path

    def send_home(self, robot, charge):
        path = descend(self.sim.dist_home, robot.pos) or []
        robot.target_face = None
        robot.fetch = None
        self.release_claim(robot)
        robot.go(State.TO_CHARGE if charge else State.HAUL, path)

    # ---------------------------------------------------------------- movement
    def move_all(self):
        """Move robots one cell, highest priority first. One robot per tunnel cell; the yard is open."""
        sim, cfg, mine = self.sim, self.cfg, self.sim.mine
        movers = [r for r in sim.robots if r.wants_move and r.path]
        movers.sort(key=lambda r: (PRIORITY.get(r.state, 9), r.id))
        occupied = {r.pos: r for r in sim.robots if not mine.is_yard(r.pos)}
        for r in movers:
            if r.moved:
                continue
            nxt = r.path[0]
            other = occupied.get(nxt)
            if other is None or mine.is_yard(nxt):
                self._step(r, nxt, occupied)
                continue
            r.blocked += 1
            r.activity = "blocked"
            head_on = other.wants_move and other.path and other.path[0] == r.pos
            if head_on and r.blocked >= cfg.swap_after and other.blocked >= cfg.swap_after - 1:
                # squeeze past each other (slowly) instead of deadlocking forever
                a, b = r.pos, other.pos
                del occupied[a]
                del occupied[b]
                r.pos, other.pos = b, a
                occupied[b], occupied[a] = r, other
                for x in (r, other):
                    x.path.pop(0)
                    x.moved, x.blocked = True, 0
                    x.activity = {"travel": "travel", "haul": "haul", "to_charge": "charging"}.get(x.state.value, "travel")
                sim.kpi.swaps += 1
            elif r.blocked >= cfg.replan_after:
                self._replan(r, occupied)

    def _step(self, r, nxt, occupied):
        mine = self.sim.mine
        if not mine.is_yard(r.pos):
            occupied.pop(r.pos, None)
        r.pos = nxt
        r.path.pop(0)
        if not mine.is_yard(nxt):
            occupied[nxt] = r
        r.moved, r.blocked = True, 0

    def _replan(self, r, occupied):
        goal = r.path[-1]
        blocked = {c for c, o in occupied.items() if o is not r and c != goal}
        _, parent = bfs_distances(self.sim.mine.tunnel, r.pos, blocked=blocked)
        path = path_from_parents(parent, r.pos, goal)
        if path:
            r.path = path
        elif r.state == State.TRAVEL:     # give up on this face (or pile); pick another next tick
            r.state, r.path, r.target_face = State.IDLE, [], None
            r.fetch = None
            self.release_claim(r)
        r.blocked = 0

    # ---------------------------------------------------------------- charging
    def request_bay(self, robot):
        for i, occ in enumerate(self.bays):
            if occ is None:
                self._dock(robot, i)
                return
        robot.state = State.QUEUE
        robot.queue_since = self.sim.tick
        self.queue.append(robot)
        self._place_queue()

    def _dock(self, robot, i):
        self.bays[i] = robot
        robot.state = State.CHARGE
        robot.pos = self.sim.mine.bays[i]
        robot.path = []
        self.charges += 1

    def release_bay(self, robot):
        i = self.bays.index(robot)
        self.bays[i] = None
        robot.pos = self.sim.mine.entrance

    def serve_queue(self):
        for i, occ in enumerate(self.bays):
            if occ is None and self.queue:
                r = self.queue.popleft()
                self.queue_waits.append(self.sim.tick - r.queue_since)
                r.queue_since = None
                self._dock(r, i)
        self._place_queue()

    def _place_queue(self):
        """Lay out waiting robots on the yard (cosmetic: the yard has no collisions)."""
        k = 0
        for r in self.queue:
            r.pos = self.queue_slots[k % len(self.queue_slots)]
            k += 1
        for r in self.sim.robots:
            if r.state == State.IDLE and self.sim.mine.is_yard(r.pos):
                r.pos = self.queue_slots[k % len(self.queue_slots)]
                k += 1
