"""Bayesian optimisation vs. a classic designed experiment (DOE): who finds good leach settings in fewer runs?

    venv/bin/python scripts/bo_leach.py            # under a minute -> media/bo_vs_doe.png, runs/bo_leach.json

The job: choose temperature, pH and leach time to earn the most per tonne of ore, when every trial costs a
batch and every result is noisy. The ways to spend the trials:
- DOE: a Box-Behnken design (15 runs: edge midpoints and 3 centre repeats) over the middle 60% of each range,
  fit a quadratic, go to its peak. Then a second, half-size design around that peak (30 runs).
- DOE after a poor first guess: the same, but the first design sits in a random corner of the range.
- BO: 6 spread-out runs, then a Gaussian process proposes each next run by expected improvement.
- One factor at a time: 5 levels of temperature, then pH, then time, keeping the best so far.
- Random settings, as the floor.

Each method faces the same 120 made-up plants (kinetics, best pH, prices all vary), so no single lucky optimum
decides it. Both main methods were tuned first on 60 other plants (48 DOE and 9 BO variants), because an early
version of this script beat a badly set up DOE and called it a win. EVERYTHING HERE IS ILLUSTRATIVE: the kinetics are the simulation's, the costs are round numbers.
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.stats import norm, qmc, wilcoxon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sim.processing import CP_ORE, CP_WATER, R_GAS, T_REF_C  # noqa: E402

LOW, HIGH = np.array([25.0, 0.8, 4.0]), np.array([85.0, 3.0, 48.0])      # temperature C, pH, hours
N_MAX = 30
NOISE = 4.0                       # $/t: one batch result, give or take (sampling and assay)


class Plant:
    """One made-up plant: margin per tonne of ore = metal sold - heat - acid - tank time."""

    def __init__(self, seed):
        r = np.random.default_rng([seed, 77])
        self.k_ref = r.uniform(0.04, 0.12)          # 1/h at 35 C
        self.ea = r.uniform(30e3, 55e3)             # J/mol
        self.ph_opt, self.ph_width = r.uniform(1.3, 2.1), r.uniform(0.6, 1.0)
        self.value = r.uniform(80, 160)             # $/t of ore if everything dissolved
        self.tank = r.uniform(0.3, 0.9)             # $/t per hour of tank time
        self.power = r.uniform(0.06, 0.14)          # $/kWh of heat
        self.acid = r.uniform(4.0, 10.0)            # $/t: acid eaten by waste minerals at pH 1.8, 35 C, 24 h
        grid = np.stack(np.meshgrid(*[np.linspace(0, 1, 41)] * 3, indexing="ij"), -1).reshape(-1, 3)
        m = self.margin(grid)
        self.best, self.floor = float(m.max()), float(np.mean(m))

    def margin(self, u):
        t, ph, h = (LOW + np.atleast_2d(u) * (HIGH - LOW)).T
        warm = np.exp(-self.ea / R_GAS * (1 / (t + 273.15) - 1 / (T_REF_C + 273.15)))
        dissolved = 1 - np.exp(-self.k_ref * warm * np.exp(-((ph - self.ph_opt) / self.ph_width) ** 2) * h)
        heat = self.power * 0.4 * 1000 * (CP_ORE + 2 * CP_WATER) * np.maximum(t - 15, 0) / 3600    # 60% recovered
        gangue = self.acid * 10 ** (0.6 * (1.8 - ph)) * (h / 24) ** 0.5 * np.exp((t - 35) / 22)
        return self.value * dissolved - heat - gangue - self.tank * h

    def score(self, u):
        """0 = an average setting, 100 = the best there is."""
        return 100 * (float(self.margin(u)[0]) - self.floor) / (self.best - self.floor)


class GP:
    """A small Gaussian process: how alike two settings are falls off with distance, separately per factor."""

    def __init__(self, x, y, rng):
        self.x, self.mu, self.sd = x, y.mean(), max(y.std(), 1e-6)
        z = (y - self.mu) / self.sd
        noise = max((NOISE / self.sd) ** 2, 1e-4)
        best = None
        for ell in np.exp(rng.uniform(np.log(0.2), np.log(2.5), (60, 3))):      # keep the likeliest length scales
            c = cho_factor(self.k(x, x, ell) + noise * np.eye(len(x)), lower=True)
            a = cho_solve(c, z)
            ll = -0.5 * z @ a - np.log(np.diag(c[0])).sum()
            if best is None or ll > best[0]:
                best = (ll, ell, c, a)
        _, self.ell, self.c, self.a = best

    @staticmethod
    def k(a, b, ell):
        d = (a[:, None] - b[None]) / ell
        return np.exp(-0.5 * (d ** 2).sum(-1))

    def predict(self, q):
        kq = self.k(q, self.x, self.ell)
        var = 1 - (kq * cho_solve(self.c, kq.T).T).sum(1)
        return self.mu + self.sd * kq @ self.a, self.sd * np.sqrt(np.maximum(var, 1e-9))


def bo(run, rng, plant):
    x = qmc.scale(qmc.LatinHypercube(3, seed=rng).random(6), 0, 1)
    y = run(x)
    out = {}
    while True:
        gp = GP(x, y, rng)
        cand = np.vstack([rng.random((1500, 3)), np.clip(x[y.argmax()] + rng.normal(0, 0.08, (300, 3)), 0, 1)])
        mean, sd = gp.predict(cand)
        out[len(x)] = plant.score(cand[mean.argmax()])          # what you'd set the plant to if you stopped now
        if len(x) >= N_MAX:
            return out
        best = gp.predict(x)[0].max()
        z = (mean - best) / sd
        ei = (mean - best) * norm.cdf(z) + sd * norm.pdf(z)     # expected improvement: explore + exploit
        nxt = cand[[ei.argmax()]]
        x, y = np.vstack([x, nxt]), np.append(y, run(nxt))


def quad(u):
    a, b, c = np.atleast_2d(u).T
    return np.stack([np.ones_like(a), a, b, c, a * a, b * b, c * c, a * b, a * c, b * c], 1)


BOX_BEHNKEN = np.array([p for p in product([-1, 0, 1], repeat=3) if np.abs(p).sum() == 2] + [(0, 0, 0)] * 3, float)


def doe(run, rng, plant, mid=(0.5, 0.5, 0.5)):
    fine = rng.random((20000, 3))
    out, mid, half, n = {}, np.array(mid), 0.3, 0
    for _ in range(2):
        lo = np.clip(mid - half, 0, 1 - 2 * half)
        x = lo + half * (BOX_BEHNKEN + 1)
        coef = np.linalg.lstsq(quad(x), run(x), rcond=None)[0]
        cand = lo + 2 * half * fine
        mid = cand[(quad(cand) @ coef).argmax()]                 # the peak of the fitted surface, inside the design
        n += len(x)
        out[n] = plant.score(mid)
        half /= 2
    return out


def doe_poor_guess(run, rng, plant):
    return doe(run, rng, plant, mid=rng.choice([0.3, 0.7], 3))


def one_at_a_time(run, rng, plant):
    now, out, n = np.full(3, 0.5), {}, 0
    for _ in range(2):
        for k in range(3):
            x = np.repeat(now[None], 5, 0)
            x[:, k] = np.linspace(0.05, 0.95, 5)
            now = x[run(x).argmax()]
            n += 5
            out[n] = plant.score(now)
    return out


def random_runs(run, rng, plant):
    x = rng.random((N_MAX, 3))
    y = run(x)
    return {n: plant.score(x[y[:n].argmax()]) for n in range(6, N_MAX + 1)}


METHODS = {"bo": bo, "doe": doe, "doe_poor": doe_poor_guess, "ofat": one_at_a_time, "random": random_runs}


def trial(seed):
    plant, out = Plant(seed), {}
    for k, (name, f) in enumerate(METHODS.items()):
        rng = np.random.default_rng([seed, k])
        out[name] = f(lambda x, r=rng: plant.margin(x) + r.normal(0, NOISE, len(x)), rng, plant)
    return out


def figure(curves, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 5.2), facecolor="#101114")
    ax.set_facecolor("#101114")
    style = {"bo": ("Bayesian optimisation", "#fab219", "-"), "doe": ("DOE, good first guess", "#59b0ff", "o"),
             "doe_poor": ("DOE, poor first guess", "#7fd6c2", "^"),
             "ofat": ("One factor at a time", "#d98bb0", "s"), "random": ("Random settings", "#8c8d90", "--")}
    for name, (label, col, st) in style.items():
        n = np.array(sorted(curves[name]))
        q = np.array([np.percentile(curves[name][k], [25, 50, 75]) for k in n])
        if st in "os^":
            n = n + {"o": -0.25, "^": 0.25}.get(st, 0.0)
            ax.errorbar(n, q[:, 1], yerr=[q[:, 1] - q[:, 0], q[:, 2] - q[:, 1]], fmt=st, color=col, ms=8, capsize=4, label=label)
        else:
            ax.plot(n, q[:, 1], st, color=col, lw=2.2, label=label)
            ax.fill_between(n, q[:, 0], q[:, 2], color=col, alpha=0.15, lw=0)
    ax.set_xlabel("batches run", color="#dcdcd6")
    ax.set_ylabel("how good the chosen settings are (100 = best possible)", color="#dcdcd6")
    ax.set_title("Finding good leach settings: 120 made-up plants, median and middle half", color="#dcdcd6", loc="left", fontsize=12)
    ax.set_ylim(55, 101)
    ax.grid(color="white", alpha=0.07)
    ax.tick_params(colors="#a5a6a8")
    for s in ax.spines.values():
        s.set_visible(False)
    ax.legend(frameon=False, labelcolor="#dcdcd6", loc="lower right")
    fig.tight_layout()
    fig.savefig(path, dpi=130)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--plants", type=int, default=120)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    with ProcessPoolExecutor(a.workers) as ex:
        res = list(ex.map(trial, range(a.plants)))
    curves = {m: {n: [r[m][n] for r in res] for n in res[0][m]} for m in METHODS}
    for m, c in curves.items():
        print(f"{m:7s}", "  ".join(f"n={n}: {np.median(c[n]):5.1f} (worst tenth {np.percentile(c[n], 10):5.1f})"
                                   for n in c if n in (10, 15, 30)))
    for n, kind in product((15, 30), ("doe", "doe_poor")):
        b, d = np.array(curves["bo"][n]), np.array(curves[kind][n])
        print(f"at {n} runs BO beats {kind} on {int((b > d).sum())} of {len(b)} plants, p = {wilcoxon(b, d).pvalue:.2g}")
    need = {t: next((n for n in sorted(curves["bo"]) if np.median(curves["bo"][n]) >= t), None) for t in (90, 95)}
    print("BO's median reaches 90/95 after", need)
    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "runs/bo_leach.json").write_text(json.dumps(curves))
    figure(curves, ROOT / "media/bo_vs_doe.png")
