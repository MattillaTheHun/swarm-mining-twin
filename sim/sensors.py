"""Noisy grade sensor carried by every robot.

Loosely modeled on a handheld XRF or gamma probe pointed at the tunnel walls:
reading = true grade + this robot's calibration bias + random noise.
Random noise averages away with repeated readings; the bias does not.
"""
import numpy as np


class GradeSensor:
    def __init__(self, cfg, rng):
        self.cfg = cfg
        self.rng = rng
        r = int(np.ceil(cfg.sensor_range))
        offs = [(dr, dc) for dr in range(-r, r + 1) for dc in range(-r, r + 1)
                if dr * dr + dc * dc <= cfg.sensor_range ** 2]
        self.offsets = np.array(offs, dtype=int)

    def read(self, mine, cell, bias):
        """Return rows, cols, readings for all unexcavated rock within range."""
        rows = cell[0] + self.offsets[:, 0]
        cols = cell[1] + self.offsets[:, 1]
        ok = (rows >= 0) & (rows < mine.h) & (cols >= 0) & (cols < mine.w)
        rows, cols = rows[ok], cols[ok]
        rock = ~mine.tunnel[rows, cols] & (mine.fill_state[rows, cols] == 0)   # not drifts, not backfill
        rows, cols = rows[rock], cols[rock]
        values = mine.grade[rows, cols] + bias + self.rng.normal(0, self.cfg.sensor_noise, rows.size)
        return rows, cols, values
