"""Run a Session on a background thread so the window stays smooth.

Every 10th tick the sim refits its GP maps (~40-60 ms of numpy linear algebra,
which releases Python's GIL). Stepping on a worker thread lets the window keep
drawing at 60 fps meanwhile. Only the worker ever calls Simulation.step(), in
order, so a run is exactly as deterministic as before.

The window never reads the live sim objects. After each tick the worker
publishes an immutable Frame (copies of what the screen needs) by swapping
one reference, which is atomic in Python.
"""
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from sim.robot import State

QUEUE_HISTORY = 360          # ticks of charger-queue history kept for the sparkline (6 h)


@dataclass(frozen=True)
class Frame:
    key: tuple                      # (session id, tick): cache key for the painter
    tick: int
    done: bool
    pos: np.ndarray                 # robot (row, col) after this tick
    prev_pos: np.ndarray            # ... and before it, for smooth motion
    roles: tuple
    acts: tuple                     # display activity per robot (sets its color)
    tunnel: np.ndarray
    mean: np.ndarray                # GP grade map (replaced, never mutated, at each refit)
    std: np.ndarray
    beacon_pos: np.ndarray
    beacon_str: np.ndarray
    score: dict
    counts: dict
    queue_hist: tuple
    made_at: float = field(default_factory=time.perf_counter)


def snapshot(session):
    sim = session.sim
    acts = tuple(r.activity if r.state != State.STRANDED else "idle" for r in sim.robots)
    counts = {}
    for a in acts:
        counts[a] = counts.get(a, 0) + 1
    return Frame(
        key=(id(session), sim.tick), tick=sim.tick, done=session.done,
        pos=session.positions(), prev_pos=session.prev_pos.copy(),
        roles=tuple(r.role for r in sim.robots), acts=acts,
        tunnel=sim.mine.tunnel.copy(), mean=sim.belief.mean, std=sim.belief.std,
        beacon_pos=sim.beacons.pos.copy(), beacon_str=sim.beacons.current(sim.tick),
        score=session.scoreboard(), counts=counts,
        queue_hist=tuple(row["queue_len"] for row in sim.kpi.rows[-QUEUE_HISTORY:]),
    )


class Runner:
    """Owns one Session. The window asks for ticks; the worker steps and publishes frames."""

    def __init__(self, session):
        self.session = session
        self.frame = snapshot(session)
        self._target = session.sim.tick
        self._cv = threading.Condition()
        self._stop = False
        self._thread = threading.Thread(target=self._work, name="sim-runner", daemon=True)
        self._thread.start()

    # -- called from the window ---------------------------------------------
    def request(self, ticks, max_backlog):
        """Ask for `ticks` more ticks, but never let the backlog exceed `max_backlog`."""
        with self._cv:
            now = self.session.sim.tick
            self._target = min(self.session.cfg.ticks, max(self._target, now) + ticks, now + max_backlog)
            self._cv.notify()

    def hold(self):
        """Stop after the tick in progress (pause)."""
        with self._cv:
            self._target = self.session.sim.tick

    @property
    def backlog(self):
        return self._target - self.frame.tick

    def stop(self):
        with self._cv:
            self._stop = True
            self._cv.notify()
        self._thread.join(timeout=2.0)

    # -- worker thread --------------------------------------------------------
    def _work(self):
        while True:
            with self._cv:
                while not self._stop and self.session.sim.tick >= self._target:
                    self._cv.wait()
                if self._stop:
                    return
            if not self.session.step():
                continue
            self.frame = snapshot(self.session)
