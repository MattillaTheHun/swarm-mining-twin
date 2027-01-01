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

from . import search
from .mine_map import FILL_PENDING, FILL_WASTE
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
        self.fill_claims = {}       # realism: void cell -> tonnes of waste already on the way
        mine = sim.mine
        self.queue_slots = [(r, c) for c in (1, 2) for r in range(mine.mid - 3, mine.mid + 4)
                            if (r, c) not in (mine.entrance, mine.dump)]
        r = self.cfg.lookahead
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        self.footprint = (yy ** 2 + xx ** 2) <= r * r

    # ------------------------------------------------------------- value maps
    def update_value_maps(self):
        """UCB score per cell, then 'look ahead': a face is worth the best rock just behind it."""
        sim = self.sim
        self.value_maps.update(self.value_maps_from(sim.belief.mean, sim.belief.std, sim.recovery.mean))

    def value_maps_from(self, mean, std, recovery):
        sim, cfg, out = self.sim, self.cfg, {}
        if cfg.feedback:
            rec_factor = np.clip(recovery, 0.05, 1.0) / cfg.recovery_prior
        else:
            rec_factor = np.ones_like(mean)
        rock = sim.mine.solid           # unmined rock (backfill is never re-mined)
        for role, kappa in (("scout", cfg.kappa_scout), ("forager", cfg.kappa_forager)):
            for key, factor in ((role, rec_factor), (role + "_grade", 1.0)):
                ucb = (mean + kappa * std) * factor
                ahead = maximum_filter(np.where(rock, ucb, -1.0), footprint=self.footprint, mode="constant", cval=-1.0)
                out[key] = np.maximum(ucb, cfg.lookahead_discount * ahead)
        return out

    def claimed(self, robot, cell, fill=False):
        """Tonnes other haulers have booked at a pile (or void). `robot` must have released its own booking."""
        if self.sim.knowledge is not None:
            return self.sim.knowledge.claimed(robot, cell, fill)
        return (self.fill_claims if fill else self.claims).get(cell, 0.0)

    def _coming_for(self, robot, cell):
        """Step 18: how many others are on their way to this pile, as far as this robot knows?"""
        if self.sim.knowledge is not None:
            return sum(n[4] is not None and n[4][0] == cell for _, n in self.sim.knowledge.heard(robot))
        return sum(r.claim is not None and r.claim[0] == cell for r in self.sim.robots if r is not robot)

    def _targets_of_others(self, robot):
        """Faces other robots are working on or heading for, as far as this one knows."""
        if self.sim.knowledge is not None:
            return [n[3] for _, n in self.sim.knowledge.heard(robot) if n[3] is not None]
        return [r.target_face for r in self.sim.robots if r is not robot and r.target_face is not None]

    # ---------------------------------------------------------------- choosing
    def assign(self, robot):
        sim, cfg = self.sim, self.cfg
        if cfg.comms == "boss" and not robot.in_contact:
            if robot.jobs_left > 0:
                robot.jobs_left -= 1
            else:                       # step 17: cut off, and nothing left on its list. Go back and ask for a job
                self.send_home(robot, charge=sim.battery_critical(robot))
                return
        if cfg.n_diggers and (robot.role == "hauler" or (cfg.scouts_haul and robot.role == "scout" and robot.cargo)):
            self._assign_hauler(robot)
            return
        in_yard = sim.mine.is_yard(robot.pos)
        if robot.full:
            self.send_home(robot, charge=False)
            return
        if sim.battery_critical(robot) or (in_yard and robot.battery < 40.0):
            self.send_home(robot, charge=True)
            return
        if sim.sensing and cfg.scout_probes and robot.role == "scout":   # realistic: scouts drill probes
            choice = self.choose_probe(robot)
            robot.probe = None
            if choice is None:
                if cfg.scouts_haul:             # step 18: no hole worth drilling, so lend a hand
                    self._assign_hauler(robot)
                elif not in_yard:
                    self.send_home(robot, charge=False)
                elif cfg.scout_tops_up and robot.battery < 95.0:
                    self.send_home(robot, charge=True)
                return
            face, path, cells = choice
            robot.target_face, robot.probe, robot.probe_progress = face, cells, 0
            robot.go(State.TRAVEL, path)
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
            if not self._take_to_fill(robot):
                self.send_home(robot, charge=False)
            return
        if sim.battery_critical(robot) or (in_yard and robot.battery < 40.0):
            self.send_home(robot, charge=True)
            return
        target = self._choose_pile(robot)
        if target is None:
            if robot.cargo and self._take_to_fill(robot):
                return
            if cfg.comms == "swarm" and not robot.cargo and robot.role == "hauler":
                self._patrol(robot)
            elif robot.cargo or not in_yard:
                self.send_home(robot, charge=False)          # haul a part load / wait at the nest
            return
        cell, path = target
        there = sim.muck_at(cell) if sim.knowledge is None else sim.knowledge.known_piles(robot)[cell]
        amount = min(there - self.claimed(robot, cell), cfg.payload_t - robot.load_t)
        self.claims[cell] = self.claims.get(cell, 0.0) + amount
        robot.claim = (cell, amount)
        if sim.why is not None:
            sim.why[robot.id] = dict(kind="haul", cell=cell, tonnes=float(there), take=float(amount), cells=len(path))
        robot.fetch, robot.target_face = cell, None
        robot.go(State.TRAVEL, path)

    def _patrol(self, robot):
        """Step 11: an empty hauler that knows of no broken rock goes looking, the way ants do. First where it
        last heard a digger was; then beacon to beacon, always toward the strongest scent it can pick up;
        and home again when there is nothing left to follow."""
        sim, cfg, k = self.sim, self.cfg, self.sim.knowledge
        i, now = robot.id, sim.tick
        if sim.mine.is_yard(robot.pos):
            if robot.home_tick is None:
                robot.home_tick = now
                k.patrolled[i] = set()
            if now - robot.home_tick < cfg.patrol_wait_ticks:
                return
        dist, parent = bfs_distances(sim.mine.tunnel, robot.pos)
        goal = None
        leads = [(d, n[1]) for d, n in sorted(k.notes[i].items()) if sim.robots[d].role == "digger"
                 and now - k.checked[i].get(d, -10 ** 9) >= 3 * cfg.patrol_wait_ticks
                 and not sim.mine.is_yard(n[1]) and 0 < dist[n[1]] < UNREACHABLE]
        if leads:
            d, goal = leads[i % len(leads)]
            k.checked[i][d] = now
        else:
            b = sim.beacons
            cells = [tuple(int(x) for x in p) for p in b.pos]
            here = [j for j, c in enumerate(cells) if c not in k.patrolled[i] and 0 < dist[c] < UNREACHABLE]
            here = [j for j, ok in zip(here, b.radio.linked([robot.pos] * len(here), [cells[j] for j in here])) if ok]
            if here:
                scent = b.current(now) * (cfg.pheromone_weight > 0)
                j = max(here, key=lambda j: (round(float(scent[j]), 3), int(sim.dist_home[cells[j]]), -j))
                goal = cells[j]
                k.patrolled[i].add(goal)
        path = path_from_parents(parent, robot.pos, goal) if goal is not None else None
        if not path:
            if not sim.mine.is_yard(robot.pos):
                self.send_home(robot, charge=False)
            else:
                robot.home_tick = now               # nothing to follow yet: wait and try again
                k.patrolled[i] = set()
            return
        if robot.home_tick is not None:
            k.patrols += 1
        robot.home_tick = None
        robot.fetch = robot.target_face = None
        robot.go(State.TRAVEL, path[:-1] if leads and len(path) > 1 else path)

    def _choose_pile(self, robot):
        """Nearest worthwhile pile, with priority for piles that are holding a digger up."""
        sim, cfg, mine = self.sim, self.cfg, self.sim.mine
        if sim.knowledge is not None:
            piles = sim.knowledge.known_piles(robot)
            working = {n[1] for _, n in sim.knowledge.heard(robot) if n[2]}
        else:
            piles = {c: sum(lot[3] for lot in lots) for c, lots in mine.muck.items()}
            working = {r.pos for r in sim.robots if r is not robot and r.state == State.DIG}
        if not piles:
            return None
        dist, parent = bfs_distances(mine.tunnel, robot.pos)
        best = None
        for cell, tonnes in piles.items():               # insertion order: deterministic
            left = tonnes - self.claimed(robot, cell)
            if left <= 1e-6 or (cfg.max_at_pile and self._coming_for(robot, cell) >= cfg.max_at_pile):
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

    def _take_to_fill(self, robot):
        """Backfill: a load the assay says is waste goes into the nearest void awaiting waste rock,
        not up the 100 m haul to the surface. Returns True if the hauler is now on its way."""
        sim, cfg, mine = self.sim, self.cfg, self.sim.mine
        if cfg.backfill == "none" or not robot.cargo:
            return False
        tonnes = sum(c[3] for c in robot.cargo)
        if sim.sensing:     # realistic: bucket XRF fused with what the map said about the rock
            measured = sim.sensing.classify_load(robot)
        else:
            measured = sum(c[3] * c[4] for c in robot.cargo) / tonnes
        if measured >= cfg.cutoff_grade:
            return False                                 # ore goes to the plant
        waiting = (mine.fill_state == FILL_PENDING) & (mine.fill_kind == FILL_WASTE)
        if not waiting.any():
            return False
        dist, parent = bfs_distances(mine.tunnel, robot.pos)
        best = None
        for r, c in zip(*np.nonzero(waiting)):
            cell = (int(r), int(c))
            room = sim.fill_cap_t - mine.fill_t[cell] - self.claimed(robot, cell, fill=True)
            if room <= 1e-6:
                continue
            for spot in mine.neighbors(cell):
                if mine.tunnel[spot] and dist[spot] < UNREACHABLE:
                    key = (dist[spot], cell, spot)
                    if best is None or key < best[0]:
                        best = (key, cell, spot, room)
        if best is None:
            return False
        _, cell, spot, room = best
        path = path_from_parents(parent, robot.pos, spot)
        if path is None:
            return False
        amount = min(tonnes, room)
        self.fill_claims[cell] = self.fill_claims.get(cell, 0.0) + amount
        robot.fill_claim = (cell, amount)
        robot.fill_to, robot.target_face = cell, None
        robot.go(State.TRAVEL, path)
        return True

    def release_claim(self, robot):
        for attr, book in (("claim", self.claims), ("fill_claim", self.fill_claims)):
            held = getattr(robot, attr)
            if not held:
                continue
            cell, amount = held
            left = book.get(cell, 0.0) - amount
            if left > 1e-9:
                book[cell] = left
            else:
                book.pop(cell, None)
            setattr(robot, attr, None)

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
            if sim.knowledge is not None:
                cables = [(n[1], n[3]) for i, n in sim.knowledge.heard(robot) if sim.robots[i].tethered]
            else:
                cables = [(o.pos, o.target_face) for o in sim.robots     # a dead digger's cable no longer moves
                          if o is not robot and o.tethered and o.state != State.BROKEN]
            for spots in cables:
                for spot in spots:
                    if spot is None or sim.mine.is_yard(spot):
                        continue
                    rr, cc = np.ogrid[:mine.h, :mine.w]
                    cand &= np.hypot(rr - spot[0], cc - spot[1]) > cfg.tether_exclusion_cells
        else:
            cand = faces & np.isfinite(travel) & (robot.battery >= need)
        if sim.knowledge is not None:
            cand &= sim.knowledge.known_faces(robot)
        others = self._targets_of_others(robot)
        for f in others:
            cand[f] = False
        if not cand.any():
            return None
        key = "scout" if robot.role == "scout" else "forager"     # diggers choose faces like foragers
        vm, dig_ticks = self.value_maps, getattr(sim, "expected_dig_ticks", None)
        if robot.view is not None:      # step 7: out of contact, it decides from the map it last received
            vm, dig_ticks = robot.view["value_maps"], robot.view["dig"]
            sim.stale_decisions += 1
        if sim.knowledge is not None:   # step 11: its own map
            own = sim.knowledge.map_of(robot)
            vm, dig_ticks = own.value_maps, own.dig
        if sim.loc is not None:         # step 11: it reads the map where it thinks each face is
            keys = (key, key + "_grade", "scout")
            *maps, dig_ticks = sim.loc.at_true(*(vm[k] for k in keys), dig_ticks, robot=robot)
            vm = dict(zip(keys, maps))
        score = vm[key] - self.toll(robot) * np.where(np.isfinite(travel), travel, 0)
        smell = cfg.pheromone_weight * (sim.beacons.field(sim.tick) if sim.knowledge is None
                                        else sim.beacons.field_heard(sim.tick, robot.pos))
        score = score + smell
        score = score - cfg.widen_penalty * sim.widen
        if cfg.rock_field:      # prefer rock the swarm believes is quicker to break (minus work already done)
            score = score - cfg.dig_time_weight * np.maximum(dig_ticks - mine.dig_work, 1.0)
        if others:
            o = np.array(others, dtype=float)
            rr, cc = np.nonzero(cand)
            dd = np.hypot(rr[:, None] - o[None, :, 0], cc[:, None] - o[None, :, 1])
            crowd = (dd <= cfg.crowd_radius).sum(1)
            score[rr, cc] -= cfg.crowd_penalty * crowd
        if key == "forager":
            # leave the nest only for faces worth it on grade (+ pheromone) alone;
            # the learned recovery map then decides WHICH of those faces to dig
            gate = score - vm["forager"] + vm["forager_grade"]
            if not cfg.pheromone_opens_faces:
                # step 7: a trail's smell spreads to every face along the haul drift, waste faces
                # included. Ants follow a trail to the food; they don't harvest its edges. So smell
                # can't open a face on its own: it only ranks faces the map already rates worth it
                gate = gate - smell
            worth = cand & (gate >= cfg.forager_min_score)
            if worth.any():
                cand = worth
            elif cfg.weigh_the_bet and robot.role == "digger":
                target = self._weigh_the_bet(robot, cand)
                if target is None:
                    return None
                cand = np.zeros_like(cand)
                cand[target] = True
            elif robot.role == "digger" and not self._haulage_backlogged(robot):
                # development: a digger with no ore to mine doesn't wait to be recruited. It drives a
                # drift toward the best prospect (the explorers' score), as a mine develops toward a target
                score = score - vm["forager"] + vm["scout"]
            else:
                return None      # nothing worth digging yet: wait in the nest to be recruited
        score = np.where(cand, score, -np.inf)
        face = np.unravel_index(int(np.argmax(score)), score.shape)   # ties -> lowest index (deterministic)
        r, c = face
        if sim.why is not None:
            self._explain_face(robot, score, face, travel, smell, dig_ticks, others)
        best, best_d = None, np.inf
        for nb in mine.neighbors(face):
            if mine.tunnel[nb] and d[nb] < best_d:
                best, best_d = nb, d[nb]
        path = path_from_parents(parent, robot.pos, best)
        if path is None:
            return None
        return (int(r), int(c)), path

    def toll(self, robot):
        """What each cell of travel takes off a score.

        The price dates from the classic model, where a cell took a minute. Realistic robots cover 90 cells a
        minute, so the same price makes a one-minute walk look like an hour and a half. toll_by_time charges
        by the minute instead."""
        cfg = self.cfg
        timed = cfg.toll_by_time == "all" or (cfg.toll_by_time == "scouts" and robot.role == "scout")
        return cfg.travel_weight / (cfg.cells_per_tick if timed else 1)

    def _weigh_the_bet(self, robot, faces):
        """Step 12: no ore in reach. The face to cut toward the best bet, or None to wait or stop (sim/search.py)."""
        sim, cfg = self.sim, self.cfg
        if self._haulage_backlogged(robot) or sim.tick < robot.wait_until:
            return None
        target = None
        if not (cfg.survey_first and self._hole_worth_waiting_for(robot)):
            target, _, _ = search.best_drive(cfg, sim.mine, *self._believed(robot), faces)
        if target is None:
            robot.wait_until = sim.tick + cfg.gp_refit_every        # nothing changes until the map does
        return target

    def _hole_worth_waiting_for(self, robot):
        if any(r.role == "scout" and r.probe is not None for r in self.sim.robots) and self.sim.knowledge is None:
            return True             # a hole is being drilled right now
        best, _ = self._rank_holes(robot)
        return best is not None and best[0] >= self.cfg.hole_min_score

    def _explain_face(self, robot, score, face, travel, smell, dig_ticks, others):
        """Record the sum behind a choice of face, for the viewer. Changes nothing."""
        sim, cfg = self.sim, self.cfg
        at = lambda a: float(np.broadcast_to(a, score.shape)[face])  # noqa: E731
        near = sum(np.hypot(face[0] - o[0], face[1] - o[1]) <= cfg.crowd_radius for o in others)
        terms = dict(scent=at(smell), travel=-self.toll(robot) * at(travel), crowd=-cfg.crowd_penalty * near,
                     widen=-cfg.widen_penalty * at(sim.widen),
                     digging=-cfg.dig_time_weight * max(at(dig_ticks) - at(sim.mine.dig_work), 1.0) if cfg.rock_field else 0.0)
        mean, std = self._believed(robot)
        ranked = np.argsort(-score, axis=None, kind="stable")[1:4]
        sim.why[robot.id] = dict(
            kind="dig", cell=(int(face[0]), int(face[1])), score=float(score[face]),
            rock=float(score[face]) - sum(terms.values()), **terms,      # rock = what is left: the map's verdict
            mean=float(mean[face]), std=float(std[face]), cells=float(at(travel)), minutes=float(at(dig_ticks)),
            others=[[int(k // score.shape[1]), int(k % score.shape[1]), float(score.flat[k])]
                    for k in ranked if np.isfinite(score.flat[k])])

    def _believed(self, robot):
        """The grade map and its uncertainty as this robot sees them right now."""
        sim = self.sim
        mean, std = sim.belief.mean, sim.belief.std
        if robot.view is not None:
            mean, std = robot.view["mean"], robot.view["std"]
        if sim.knowledge is not None and sim.knowledge.maps[robot.id].value_maps is not None:
            own = sim.knowledge.maps[robot.id].grade
            mean, std = own.mean, own.std
        return (mean, std) if sim.loc is None else sim.loc.at_true(mean, std, robot=robot)

    def _haulage_backlogged(self, robot):
        """Pull system: development (waste) digging pauses while too much broken rock awaits haulage."""
        cap = self.cfg.muck_wip_cap_t
        if self.sim.knowledge is not None:
            return bool(cap) and sum(self.sim.knowledge.known_piles(robot).values()) >= cap
        return bool(cap) and sum(lot[3] for lots in self.sim.mine.muck.values() for lot in lots) >= cap

    def choose_probe(self, robot):
        """Where should this scout drill its next probe hole?

        A hole runs straight into the rock from an exposed face, away from the drift the scout stands in.
        It is worth most where rock could plausibly be ore (optimistic estimate above cut-off) but the
        swarm is still unsure (high uncertainty): drilling into rock already known to be ore or waste
        teaches little. Minus the cost of getting there; and the scout must have the battery to drill
        it and get home."""
        sim, cfg = self.sim, self.cfg
        sim.stale_decisions += robot.view is not None       # step 7: decided from an old copy of the map
        best, ranked = self._rank_holes(robot)
        if best is None or best[0] <= 0:
            return None
        _, face, acc, cells, d_acc, mean, std, parent = best
        if sim.why is not None:
            ranked.sort(key=lambda s: -s[0])
            sim.why[robot.id] = dict(
                kind="probe", cell=face, score=float(best[0]), learn=float(best[0] + self.toll(robot) * d_acc),
                travel=float(-self.toll(robot) * d_acc), cells=float(d_acc), holes=len(cells),
                mean=float(np.mean([mean[x] for x in cells])), std=float(np.mean([std[x] for x in cells])),
                others=[[f[0], f[1], float(s)] for s, f in ranked[1:4]])
        path = path_from_parents(parent, robot.pos, acc)
        return (face, path, cells) if path is not None else None

    def _rank_holes(self, robot):
        """Every hole this robot could name, scored. Returns the best one and the (score, face) list."""
        sim, cfg, mine = self.sim, self.cfg, self.sim.mine
        dist, parent = bfs_distances(mine.tunnel, robot.pos)
        d = np.where(dist >= UNREACHABLE, np.inf, dist.astype(float))
        faces = mine.faces() & ~sim.sensing.probed
        mean, std = sim.belief.mean, sim.belief.std
        if robot.view is not None:      # step 7: out of contact, it decides from the map it last received
            mean, std = robot.view["mean"], robot.view["std"]
        if sim.knowledge is not None:
            own = sim.knowledge.map_of(robot).grade
            mean, std = own.mean, own.std
        if sim.loc is not None:
            mean, std = sim.loc.at_true(mean, std, robot=robot)
        worth = np.where(mean + cfg.kappa_scout * std >= cfg.cutoff_grade, std, 0.0)
        worth[sim.sensing.probed] = 0.0
        drill_pct = cfg.probe_len_cells * cfg.probe_kwh_per_cell * 100.0 / cfg.battery_kwh
        others = set(self._targets_of_others(robot))
        if sim.knowledge is not None:
            faces &= sim.knowledge.known_faces(robot)
        solid, toll = mine.solid & ~mine.yard, self.toll(robot)
        best, ranked = None, []
        for fr, fc in zip(*np.nonzero(faces)):
            face = (int(fr), int(fc))
            if face in others:
                continue
            acc = None
            for n in mine.neighbors(face):
                if mine.tunnel[n] and np.isfinite(d[n]) and (acc is None or d[n] < d[acc]):
                    acc = n
            if acc is None:
                continue
            if not robot.tethered:
                need = (d[acc] + sim.dist_home_f[acc]) * cfg.move_cost + drill_pct + cfg.battery_margin
                if robot.battery < need:
                    continue
            dr, dc = face[0] - acc[0], face[1] - acc[1]
            cells, r, c = [], face[0], face[1]
            while len(cells) < cfg.probe_len_cells and 0 < r < mine.h - 1 and 0 < c < mine.w - 1 and solid[r, c]:
                cells.append((r, c))
                r, c = r + dr, c + dc
            if len(cells) < 2:
                continue
            score = sum(worth[x] for x in cells) / cfg.probe_len_cells - toll * d[acc]
            ranked.append((score, face))
            if best is None or score > best[0]:
                best = (score, face, acc, cells, d[acc], mean, std, parent)
        return best, ranked

    def send_home(self, robot, charge):
        path = descend(self.sim.dist_home, robot.pos) or []
        robot.target_face = None
        robot.fetch = robot.fill_to = robot.probe = None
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
            if other.state == State.BROKEN:
                self._pass_wreck(r, other, occupied)
                continue
            r.blocked += 1
            r.held += 1
            r.activity = "blocked"
            head_on = other.wants_move and other.path and other.path[0] == r.pos
            waiting = other.blocked >= cfg.swap_after - 1
            if cfg.swap_relocating and other.relocate > 0:
                # it isn't trying to move while it re-routes its cable, so its blocked count never rises:
                # without this, two diggers meeting in a one-lane drift take turns waiting forever
                head_on = bool(other.path) and other.path[0] == r.pos and not mine.is_yard(r.pos)
                waiting = True
            if head_on and waiting and r.blocked >= cfg.swap_after:
                # squeeze past each other (slowly) instead of deadlocking forever
                a, b = r.pos, other.pos
                del occupied[a]
                del occupied[b]
                r.pos, other.pos = b, a
                occupied[b], occupied[a] = r, other
                for x in (r, other):
                    x.path.pop(0)
                    x.moved, x.blocked, x.shoving = True, 0, None
                    x.activity = {"travel": "travel", "haul": "haul", "to_charge": "charging"}.get(x.state.value, "travel")
                sim.kpi.swaps += 1
            elif r.blocked >= cfg.replan_after:
                self._replan(r, occupied)
        if cfg.resolve_cycles:
            if cfg.ring_relocating:         # a digger re-routing its cable can still shuffle round with the rest
                movers = movers + [r for r in sim.robots if r.relocate > 0 and r.path and not r.moved and r not in movers]
            self._rotate_cycles(movers, occupied)

    def _pass_wreck(self, r, wreck, occupied):
        """Step 15: a dead robot is in the way. Drive round it if there is another way. In a one-lane drift, either
        shove it one cell back the way you came, which takes a few minutes and leaves it in the road for the next
        robot, or (clear_wrecks) tow it once to the nearest spot where it is in nobody's way."""
        mine, goal = self.sim.mine, r.path[-1]
        if r.shoving != wreck.id:
            wrecks = {x.pos for x in self.sim.robots if x.state == State.BROKEN and x.pos != goal}
            _, parent = bfs_distances(mine.tunnel, r.pos, blocked=wrecks)
            path = path_from_parents(parent, r.pos, goal)
            if path and path[0] != wreck.pos:
                r.path = path
                return
            r.shoving, r.relocate, r.wants_move = wreck.id, self.cfg.shove_ticks, False
            r.tow_to = self._resting_place(wreck, occupied) if self.cfg.clear_wrecks else None
            if r.tow_to is not None:
                r.relocate += int(np.ceil(2 * r.tow_to[1] / self.cfg.tow_cells_per_min))
            r.activity = "blocked"
            return
        here, there = r.pos, wreck.pos
        if r.tow_to is not None:
            (spot, far), r.tow_to = r.tow_to, None
            if spot in occupied:                        # taken since: look again
                r.shoving = None
                return
            del occupied[there]
            wreck.pos, r.shoving = spot, None
            if not mine.is_yard(spot):
                occupied[spot] = wreck
            r.cells_moved += 2 * far                    # the driving still costs energy
            return
        wreck.pos = here
        self._step(r, there, occupied)
        if not mine.is_yard(here):
            occupied[here] = wreck
        self.sim.kpi.swaps += 1

    def _resting_place(self, wreck, occupied):
        """The nearest free spot where a dead robot cuts nothing off: a cut-out, a dead end or the yard.
        Returns (cell, cells to tow it), or None."""
        mine = self.sim.mine
        dead = {x.pos for x in self.sim.robots if x.state == State.BROKEN and x is not wreck and not mine.is_yard(x.pos)}

        def open_cells(shut):
            return int((bfs_distances(mine.tunnel, mine.entrance, blocked=shut)[0] < UNREACHABLE).sum())

        dist, _ = bfs_distances(mine.tunnel, wreck.pos)
        everywhere = open_cells(dead)
        for d, cell in sorted((int(dist[c]), c) for c in map(tuple, np.argwhere(dist < UNREACHABLE).tolist())):
            if d and mine.is_yard(cell):
                return cell, d
            if d and cell not in occupied and cell not in mine.muck and open_cells(dead | {cell}) == everywhere - 1:
                return cell, d
        return None

    def _rotate_cycles(self, movers, occupied):
        """A ring of 3+ robots, each waiting for the cell the next one holds, can never clear by
        waiting or squeezing past. Physically they can all step at once, so they do."""
        mine = self.sim.mine
        waiting = {r.pos: r for r in movers if not r.moved and r.path and not mine.is_yard(r.pos)}
        for start in movers:
            if start.moved or start.pos not in waiting:
                continue
            chain, cur = [start], start
            while True:
                nxt = waiting.get(cur.path[0])
                if nxt is None or nxt.moved or nxt in chain[1:]:
                    break
                if nxt is start:
                    if len(chain) >= 3:
                        moves = [(r, r.path[0]) for r in chain]
                        for r, cell in moves:
                            r.pos = cell
                            r.path.pop(0)
                            occupied[cell] = r
                            r.moved, r.blocked = True, 0
                            r.activity = {"travel": "travel", "haul": "haul",
                                          "to_charge": "charging"}.get(r.state.value, "travel")
                        self.sim.kpi.swaps += 1
                    break
                chain.append(nxt)
                cur = nxt

    def _step(self, r, nxt, occupied):
        mine = self.sim.mine
        if not mine.is_yard(r.pos):
            occupied.pop(r.pos, None)
        r.pos, r.shoving = nxt, None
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
            r.fetch = r.fill_to = None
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
