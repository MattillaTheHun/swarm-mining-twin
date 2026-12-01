"""GPBelief: turn scattered, noisy point readings into a map + an uncertainty map.

Two steps, both "Gaussian fusion":
1. Per cell: many readings of the same cell are combined by inverse-variance
   weighting (precise readings count more). That gives one value + variance per cell.
2. Across space: a Gaussian process with an RBF kernel spreads that information
   to nearby cells, because rock grade is spatially correlated. Far from any
   reading the GP falls back to the prior (mean = prior, std = signal std).

The same class is used twice: for ore grade (% TREO) and for leach recovery.
"""
import numpy as np
from scipy.linalg import cho_factor, cho_solve, solve_triangular


class GPBelief:
    def __init__(self, shape, prior_mean, signal_std, length_scale,
                 floor_std=0.0, max_points=1600):
        self.shape = shape
        self.prior_mean = prior_mean
        self.signal_var = signal_std ** 2
        self.length_scale = length_scale
        self.floor_var = floor_std ** 2      # error that never averages away (e.g. calibration bias)
        self.max_points = max_points
        self.sum_w = np.zeros(shape)         # sum of 1/variance per cell
        self.sum_wx = np.zeros(shape)        # sum of value/variance per cell
        self.mean = np.full(shape, float(prior_mean))
        self.std = np.full(shape, float(signal_std))
        self.n_readings = 0
        rr, cc = np.indices(shape)
        self._all_xy = np.stack([rr.ravel(), cc.ravel()], axis=1).astype(float)

    # --- step 1: fuse readings per cell -------------------------------------
    def reset(self):
        """Forget all readings (realistic sensing re-enters them whenever calibration improves)."""
        self.sum_w[:] = 0.0
        self.sum_wx[:] = 0.0
        self.n_readings = 0

    def add(self, rows, cols, values, noise_std):
        rows = np.atleast_1d(rows)
        cols = np.atleast_1d(cols)
        values = np.atleast_1d(np.asarray(values, dtype=float))
        w = 1.0 / noise_std ** 2
        np.add.at(self.sum_w, (rows, cols), w)
        np.add.at(self.sum_wx, (rows, cols), w * values)
        self.n_readings += len(values)

    def fused(self):
        """Per-cell fused value and variance (only where there is data)."""
        mask = self.sum_w > 0
        value = np.where(mask, self.sum_wx / np.where(mask, self.sum_w, 1), np.nan)
        var = np.where(mask, 1.0 / np.where(mask, self.sum_w, 1) + self.floor_var, np.nan)
        return mask, value, var

    # --- step 2: GP regression across space ---------------------------------
    def _kernel(self, a, b):
        d2 = ((a[:, None, :] - b[None, :, :]) ** 2).sum(-1)
        return self.signal_var * np.exp(-0.5 * d2 / self.length_scale ** 2)

    def refit(self):
        mask, value, var = self.fused()
        idx = np.flatnonzero(mask.ravel())
        if idx.size == 0:
            return
        if idx.size > self.max_points:      # keep the most precise cells
            keep = np.argsort(-self.sum_w.ravel()[idx], kind="stable")[: self.max_points]
            idx = np.sort(idx[keep])
        x_obs = self._all_xy[idx]
        y = value.ravel()[idx] - self.prior_mean
        noise = var.ravel()[idx]
        k_oo = self._kernel(x_obs, x_obs) + np.diag(noise + 1e-9)
        chol = cho_factor(k_oo, lower=True)
        alpha = cho_solve(chol, y)
        k_ao = self._kernel(self._all_xy, x_obs)
        mean = self.prior_mean + k_ao @ alpha
        v = solve_triangular(chol[0], k_ao.T, lower=True)
        var_post = np.maximum(self.signal_var - (v ** 2).sum(0), 1e-8)
        self.mean = mean.reshape(self.shape)
        self.std = np.sqrt(var_post).reshape(self.shape)
