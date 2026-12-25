"""The Kalman filter in one picture: one robot, one real drive from the simulation, with and without beacons.

Both lines use the same drive and the same wheel slip. The only difference is that one robot measures its
distance to the beacons it can see.   venv/bin/python scripts/kalman_figure.py  ->  runs/kalman.png
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.config import SimConfig  # noqa: E402
from sim.localization import Localizer  # noqa: E402
from sim.simulation import Simulation  # noqa: E402


class Watched(Localizer):
    """Also keeps what the same robot's error would have been if it had ignored every beacon."""

    def __init__(self, sim):
        super().__init__(sim)
        self.alone = np.zeros_like(self.err)
        self.alone_var = np.zeros(len(self.err))
        self.metres = np.zeros(len(self.err))
        self.rows = []

    def drive(self, r):
        super().drive(r)
        self.metres[r.id] += self.cfg.cell_m

    def predict(self, i):
        before, d = self.err[i].copy(), self.pending_m[i]
        super().predict(i)
        self.alone[i] += self.err[i] - before
        self.alone_var[i] += 2 * self.q ** 2 * d

    def update(self, r, skip=None):
        if self.sim.mine.is_yard(r.pos):
            self.alone[r.id], self.alone_var[r.id] = 0.0, 0.0
        super().update(r, skip)
        self.rows.append((r.id, self.metres[r.id], np.hypot(*self.err[r.id]), np.sqrt(np.trace(self.P[r.id])),
                          np.hypot(*self.alone[r.id]), np.sqrt(self.alone_var[r.id])))


def main(seed=5, ticks=2000, drift=10.0):
    sim = Simulation(SimConfig.realistic(seed=seed, ticks=ticks, localization="beacons", drift_pct=drift), record_frames=False)
    loc = Watched(sim)
    loc.beacon_err = sim.loc.beacon_err
    sim.loc = loc
    sim.run()
    rows = np.array(loc.rows)
    scouts = [r.id for r in sim.robots if r.role == "scout"]
    pick = max(scouts, key=lambda i: loc.metres[i])
    a = rows[rows[:, 0] == pick]
    # one long outing: between two visits to the yard, where the error is zero
    zero = np.flatnonzero(a[:, 5] == 0)
    s, e = max(zip(zero[:-1], zero[1:]), key=lambda p: a[p[1], 1] - a[p[0], 1])
    a = a[s:e]
    x = a[:, 1] - a[0, 1]
    bg, ink, dim, warm, cool = "#111418", "#E8EAED", "#9AA3AD", "#F2A33A", "#4FB3D9"
    plt.rcParams.update({"font.family": "Menlo", "font.size": 10, "text.color": ink, "axes.labelcolor": dim,
                         "xtick.color": dim, "ytick.color": dim})
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.6), sharex=True, sharey=True, facecolor=bg)
    for ax, err, doubt, color, title in (
            (axes[0], a[:, 4], a[:, 5], warm, "Wheels and gyro only: doubt only ever grows"),
            (axes[1], a[:, 2], a[:, 3], cool, "Same drive, plus distances to beacons: every fix pulls the doubt back down")):
        ax.set_facecolor(bg)
        ax.fill_between(x, 0, doubt, color=color, alpha=0.22, lw=0, label="robot's own doubt (typical miss)")
        ax.plot(x, err, color=color, lw=1.8, label="actual error (only the simulator knows)")
        ax.set_title(title, loc="left", color=ink, fontsize=11)
        ax.set_ylabel("metres")
        ax.grid(axis="y", color="#2A3038", lw=0.7)
        ax.spines[:].set_visible(False)
        ax.legend(frameon=False, loc="upper left", fontsize=9)
    axes[1].set_xlabel("metres driven since leaving the yard")
    axes[0].set_ylim(0, 1.25 * max(a[:, 4].max(), a[:, 5].max()))
    fig.text(0.01, 0.01, f"Simulation, mine {seed}, one scout, {drift:.0f}% drift (rough ground). One rock cell is 0.5 m. Illustrative model.",
             color=dim, fontsize=8.5)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    out = ROOT / "runs/kalman.png"
    out.parent.mkdir(exist_ok=True)
    fig.savefig(out, dpi=140, facecolor=bg)
    print(out, f"outing {x[-1]:.0f} m; error at end {a[-1, 4]:.2f} vs {a[-1, 2]:.2f} m; mean {a[:, 4].mean():.2f} vs {a[:, 2].mean():.2f}")


if __name__ == "__main__":
    main()
