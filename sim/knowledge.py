"""Who knows what? Robots with no network at all (step 11, comms="swarm").

Steps 7-10 kept one shared map at the portal, reached through the beacon chain. That is already
infrastructure-light, but every robot in contact could still use everything the swarm knew. Here that is
taken away. A robot knows only:
- what it measured or saw itself, and
- what another robot (or the nest's notice board) told it while the two could hear each other directly.
Beacons carry pheromone and a position, nothing else: they don't relay messages.

When two robots meet they swap everything they know, like ants touching antennae. News therefore travels
at the speed of the robots carrying it (engineers call this store-and-forward, or "data mules"). The nest
is a notice board: robots post to it and read from it in the yard. It gives no orders.

Each scout and digger builds its own map from the readings it has heard about, and keeps:
- notes:  the last it heard of every other robot (where it was, what it was heading for or fetching),
- piles:  the broken rock it knows about,
- tunnel: the drifts it has walked or been told about.

Still shared by everyone, to keep this readable (stated in docs/how_it_works.md): the lab calibration of
the analysers, the marks on rock that can't be cut, which rock already has a probe hole in it, and the list
of voids waiting for backfill.
"""
import copy
from bisect import bisect_left

import numpy as np

from .belief import GPBelief
from .mine_map import dilate4

LOGS = ("grade", "hard", "rec")


class RobotMap:
    """One robot's own maps, rebuilt from what it knows when it next has to decide something."""

    def __init__(self, sim):
        cfg, shape = sim.cfg, sim.mine.grade.shape
        self.grade = GPBelief(shape, cfg.gp_prior_mean, cfg.gp_signal_std, cfg.gp_length_scale,
                              floor_std=cfg.sensor_bias_std / 2, max_points=cfg.gp_max_points)
        self.rec = GPBelief(shape, cfg.recovery_prior, cfg.recovery_signal_std, cfg.recovery_length_scale,
                            max_points=cfg.gp_max_points)
        self.hard = GPBelief(shape, np.log(cfg.hardness_prior_ticks), cfg.hardness_signal_std,
                             cfg.hardness_length_scale, max_points=cfg.gp_max_points)
        self.dig = np.full(shape, cfg.hardness_prior_ticks)
        self.value_maps = None
        self.fitted, self.size = -10 ** 9, -1

    def snapshot(self):
        """This map as it is now. Refitting replaces the arrays and never changes them, so nothing needs copying."""
        c = copy.copy(self)
        c.grade, c.rec, c.hard = copy.copy(self.grade), copy.copy(self.rec), copy.copy(self.hard)
        return c


class Knowledge:
    def __init__(self, sim):
        self.sim, self.cfg = sim, sim.cfg
        n = len(sim.robots)
        self.nest = n                                       # the notice board is one more "agent"
        self.known = {k: np.zeros((n + 1, 4096), dtype=bool) for k in LOGS}
        self.hard, self.rec = [], []                        # readings as (row, col, value, noise)
        self.known["grade"][:, : len(sim.sensing.raw)] = True   # surface holes: loaded before anyone went in
        self.notes = [{} for _ in range(n + 1)]             # robot id -> (tick, pos, digging, target, claim, fill claim)
        self.piles = [{} for _ in range(n + 1)]             # cell -> (tick seen, tonnes)
        self.tunnel = np.repeat(sim.mine.tunnel[None], n + 1, 0)
        self.boss = self.cfg.comms == "boss"                     # step 17: one controller, one map, and it gives the orders
        self.live = RobotMap(sim) if self.boss else None        # the controller's map
        self.memo = {log: {} for log in LOGS}                   # robots with the same news needn't work it out twice
        self.maps = {r.id: self.live or RobotMap(sim) for r in sim.robots if r.role != "hauler"}
        self.groups = [[i] for i in range(n + 1)]           # who could hear whom at the last check
        self.checked = [{} for _ in sim.robots]             # hauler -> {digger: tick it last went to look}
        self.patrolled = [set() for _ in sim.robots]        # beacons tried on this patrol
        self.patrols = self.meetings = 0
        self.ticks_nest = self.ticks_someone = self.ticks_out = 0
        self.taken = [-10 ** 9] * len(sim.sensing.raw)      # tick each grade reading was made (or came back)
        self.fresh_share = []                               # at each decision: share of the last day's readings known

    # ------------------------------------------------------------- recording
    def _size(self, log):
        return len(self.sim.sensing.raw) if log == "grade" else len(getattr(self, log))

    def _mark(self, log, agent):
        i = self._size(log) - 1
        if i >= self.known[log].shape[1]:
            self.known[log] = np.hstack([self.known[log], np.zeros_like(self.known[log])])
        self.known[log][agent, i] = True

    def take(self, robot, fn, args):
        """A new reading: known to whoever took it (lab and plant results: to the nest), and no one else yet."""
        agent = self.nest if robot is None else robot.id
        if fn == self.sim.hardness.add:
            self.hard.append(tuple(float(a) for a in args))
            self._mark("hard", agent)
        else:
            fn(*args)
            self.taken.append(self.sim.tick)
            self._mark("grade", agent)

    def plant_result(self, cell, value, noise):
        self.rec.append((float(cell[0]), float(cell[1]), float(value), float(noise)))
        self._mark("rec", self.nest)

    def saw_pile(self, agent, cell):
        self.piles[agent][cell] = (self.sim.tick, self.sim.muck_at(cell))

    def walked(self, r):
        self.tunnel[r.id][r.pos] = True

    # ------------------------------------------------------------- meeting and telling
    def _note(self, r):
        return (self.sim.tick, r.pos, r.state.value == "dig", r.target_face, r.claim, r.fill_claim)

    def announce(self, r):
        """Say what I've just decided to whoever can hear me right now."""
        note = self._note(r)
        for g in self.groups:
            if r.id in g:
                for a in g:
                    self.notes[a][r.id] = note

    def _who_hears_whom(self, pts):
        """A group number for each of these places (the last one is the nest)."""
        sim, radio = self.sim, self.sim.beacons.radio
        reach = self.cfg.jam_range_cells if sim.jammed else None
        if self.boss:                                       # everyone reports to the portal, over the beacons
            hub = pts[-1:] if sim.jammed else sim.beacons.routed_points()
            near = [p == pts[-1] or (radio.hears_any(p, hub) and (reach is None or np.hypot(
                p[0] - pts[-1][0], p[1] - pts[-1][1]) <= reach)) for p in pts]
            return [0 if ok else i + 1 for i, ok in enumerate(near)]
        return radio.components(pts, reach)[0].tolist()     # robot to robot, in a chain

    def exchange(self, end_of_tick=False):
        """Everyone within radio reach of each other (see _who_hears_whom) swaps what they know."""
        sim, mine = self.sim, self.sim.mine
        awake = [r for r in sim.robots if r.state.value not in ("stranded", "broken")]
        ids = [r.id for r in awake] + [self.nest]
        pts = [mine.entrance if mine.is_yard(r.pos) else r.pos for r in awake] + [mine.entrance]
        label = self._who_hears_whom(pts)
        groups = {}
        for i, g in zip(ids, label):
            groups.setdefault(g, []).append(i)
        groups = list(groups.values())
        if not end_of_tick and groups == self.groups:
            return                                          # same company as a moment ago
        self.groups = groups
        self._look_around(awake)
        for r in awake:
            self.notes[r.id][r.id] = self._note(r)
        for g in groups:
            if len(g) > 1:
                self._merge(g)
        if end_of_tick:
            for g in groups:
                for i in g:
                    if i == self.nest:
                        continue
                    r = sim.robots[i]
                    r.in_contact = self.nest in g
                    if self.boss:
                        if r.in_contact:
                            r.jobs_left = self.cfg.boss_jobs_ahead      # the controller keeps its job list topped up
                        if r.id in self.maps:
                            if r.in_contact:
                                self.maps[r.id] = self.live
                            elif self.maps[r.id] is self.live:
                                self.maps[r.id] = self.live.snapshot()  # cut off: all it has is the last map it was sent
                    if self.boss and r.in_contact and r.state.value == "haul" and not r.cargo and r.dwell == 0:
                        r.state, r.path = type(r.state).IDLE, []        # it was on its way back for orders: here they are
                    if not mine.is_yard(r.pos):
                        self.ticks_out += 1
                        self.ticks_nest += r.in_contact
                        self.ticks_someone += len(g) > 1

    def _merge(self, g):
        self.meetings += 1
        for log in LOGS:
            k = self.known[log]
            n = self._size(log)
            if n:
                k[g, :n] = k[g, :n].any(0)
        self.tunnel[g] = self.tunnel[g].any(0)
        for book in (self.notes, self.piles):
            best = {}
            for a in g:
                for key, v in book[a].items():
                    if key not in best or v[0] > best[key][0]:       # the latest news wins
                        best[key] = v
            for a in g:
                book[a] = dict(best)

    def _look_around(self, robots):
        """Robots see broken rock (or that it has gone) a few metres along a clear drift."""
        mine, radio = self.sim.mine, self.sim.beacons.radio
        out = [r for r in robots if not mine.is_yard(r.pos)]
        src, dst, who = [], [], []
        for r in out:
            for cell in set(mine.muck) | {c for c, v in self.piles[r.id].items() if v[1] > 0}:
                if np.hypot(cell[0] - r.pos[0], cell[1] - r.pos[1]) <= self.cfg.sight_cells:
                    src.append(r.pos), dst.append(cell), who.append(r.id)
        if src:
            for ok, a, cell in sorted(zip(radio.clear(src, dst).tolist(), who, dst)):
                if ok:
                    self.saw_pile(a, cell)

    # ------------------------------------------------------------- using what you know
    def _fit(self, m, agent):
        """Rebuild an agent's grade, recovery and hardness maps from the readings it has heard about."""
        sim, cfg = self.sim, self.cfg
        n = self._size("grade")
        sim.sensing.rebuild(m.grade, self.known["grade"][agent, :n])
        m.grade.refit(self.memo["grade"])
        for log, gp in (("hard", m.hard), ("rec", m.rec)):
            data = getattr(self, log)
            mask = self.known[log][agent, : len(data)]
            if not mask.any() or (log == "rec" and not cfg.feedback):
                continue
            a = np.array(data)[mask]
            gp.reset()
            gp.add(a[:, 0].astype(int), a[:, 1].astype(int), a[:, 2], a[:, 3])
            gp.refit(self.memo[log])
        m.dig = np.exp(m.hard.mean)

    def map_of(self, r):
        """This robot's own maps, brought up to date if it has heard anything new lately."""
        m = self.maps[r.id]
        first = bisect_left(self.taken, self.sim.tick - 1440)       # the last 24 hours' readings
        if first < len(self.taken):
            self.fresh_share.append(float(self.known["grade"][r.id, first: len(self.taken)].mean()))
        size = sum(int(self.known[k][r.id, : self._size(k)].sum()) for k in LOGS)
        sent = self.boss and m is not self.live                # a copy of the controller's map: nothing to work out
        if m.value_maps is None or (not sent and size != m.size and self.sim.tick - m.fitted >= self.cfg.swarm_refit_every):
            self._fit(m, self.nest if self.boss else r.id)
            m.value_maps = self.sim.swarm.value_maps_from(m.grade.mean, m.grade.std, m.rec.mean)
            m.fitted, m.size = self.sim.tick, size
        return m

    def fit_nest(self):
        """The notice board's own map: used for backfill planning and the KPIs, never sent out as orders."""
        sim = self.sim
        view = RobotMap.__new__(RobotMap)
        view.grade, view.rec, view.hard = sim.belief, sim.recovery, sim.hardness
        self._fit(view, self.nest)
        sim.expected_dig_ticks = view.dig

    def heard(self, robot):
        """The latest news of every other robot, if it isn't too old to act on: [(id, note), ...]"""
        now = self.sim.tick
        return [(i, n) for i, n in sorted(self.notes[robot.id].items())
                if i != robot.id and now - n[0] <= self.cfg.news_ttl_ticks]

    def claimed(self, robot, cell, fill=False):
        """Tonnes other haulers are, as far as this robot has heard, already coming for (or bringing)."""
        k = 5 if fill else 4
        return sum(n[k][1] for _, n in self.heard(robot) if n[k] is not None and n[k][0] == cell)

    def known_piles(self, robot):
        return {c: v[1] for c, v in self.piles[robot.id].items() if v[1] > 1e-9}

    def known_faces(self, robot):
        return dilate4(self.tunnel[robot.id] & self.sim.mine.tunnel)

    def summary(self):
        out = max(self.ticks_out, 1)
        return {
            "time_in_touch_with_nest_pct": round(100.0 * self.ticks_nest / out, 1),
            "time_in_touch_with_anyone_pct": round(100.0 * self.ticks_someone / out, 1),
            "last_days_readings_known_pct": round(100.0 * float(np.mean(self.fresh_share)), 1) if self.fresh_share else 0.0,
            "hauler_patrols": self.patrols,
        }
