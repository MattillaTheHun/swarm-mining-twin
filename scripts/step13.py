"""Step 13: a crewed mine on the same rock, with the same knowledge. Does being small save waste?

Until now the crewed mine was a formula, and it already knew where the vein was while the swarm had to search.
Here a planned mine digs the very same grid cells as the swarm, from the same starting drift:

- it knows the true map, like the swarm's "perfect" runs in step 12
- every opening must be at least W wide: 1.5 m or 2.5 m for a crew (the grid's nearest to 1.5 and 2.4 m)
- W = 0.5 m, one cell, is not a crew: it is the least waste robots this size could break with a good plan
- it uses the swarm's own rule for giving up: skip ore that costs more than 6 t of waste per tonne

The plan is a greedy one (cheapest ore first, by shortest path), so a cleverer planner could do a bit better.

    venv/bin/python scripts/step13.py --step12 runs/step12     # about a minute
"""
import argparse
import heapq
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from step7 import SEEDS  # noqa: E402
from step12 import WIDTHS  # noqa: E402

OPENINGS = {1: "0.5 m", 3: "1.5 m", 5: "2.5 m"}      # cells: width


def box(a, k):
    """Sum of a over the k x k square whose top-left corner is each cell."""
    s = np.pad(np.cumsum(np.cumsum(a.astype(float), 0), 1), ((1, 0), (1, 0)))
    return s[k:, k:] - s[:-k, k:] - s[k:, :-k] + s[:-k, :-k]


def plan(ore, start, k, price=6.0):
    """Cells a planned mine breaks. A k x k machine starts in the open drift and sweeps to ore, best value first."""
    opened = start.copy()
    h, w = ore.shape[0] - k + 1, ore.shape[1] - k + 1
    # the machine may start wherever it touches the old drift
    start_at = box(start, k) > 0
    been = np.zeros((h, w), bool)
    while True:
        new_ore = box(ore & ~opened, k)
        if not new_ore.any():
            break
        new_waste = box(~ore & ~opened, k)
        # drive cost: a k-wide machine moving one cell sweeps k new cells, so a square's waste counts 1/k per step
        dist = np.full((h, w), np.inf)
        prev = {}
        heap = []
        for y, x in np.argwhere(been | start_at):
            dist[y, x] = 0.0 if been[y, x] else new_waste[y, x]
            heap.append((dist[y, x], int(y), int(x)))
        heapq.heapify(heap)
        while heap:
            d, y, x = heapq.heappop(heap)
            if d > dist[y, x]:
                continue
            for b, a in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= b < h and 0 <= a < w and d + new_waste[b, a] / k < dist[b, a]:
                    dist[b, a] = d + new_waste[b, a] / k
                    prev[b, a] = (y, x)
                    heapq.heappush(heap, (dist[b, a], b, a))
        # what really gets broken on the way to each candidate square; take the cheapest per tonne of ore
        best = None
        cand = np.argwhere(new_ore > 0)
        rough = dist[tuple(cand.T)] / new_ore[tuple(cand.T)]
        for y, x in cand[np.argsort(rough, kind="stable")[:40]]:
            path, c = [(int(y), int(x))], (int(y), int(x))
            while c in prev:
                c = prev[c]
                path.append(c)
            swept = np.zeros_like(opened)
            for b, a in path:
                swept[b:b + k, a:a + k] = True
            swept &= ~opened
            n = int((swept & ore).sum())
            cost = int((swept & ~ore).sum()) / n
            if best is None or cost < best[0]:
                best = (cost, path, swept)
        if best[0] > price:
            best = _pays_as_a_group(ore, opened, dist, k, price, prev)
            if best is None:
                break
        opened |= best[2]
        for c in best[1]:
            been[c] = True
    return opened & ~start


def _pays_as_a_group(ore, opened, dist, k, price, prev):
    """A long drive can pay for a whole patch of ore even if no single square there does."""
    from scipy.ndimage import label
    patches, n = label(ore & ~opened, structure=np.ones((3, 3)))
    best = None
    for i in range(1, n + 1):
        patch = patches == i
        touch = np.where(box(patch, k) > 0, dist, np.inf)
        y, x = np.unravel_index(np.argmin(touch), touch.shape)
        if not np.isfinite(touch[y, x]):
            continue
        path, c = [(int(y), int(x))], (int(y), int(x))
        while c in prev:
            c = prev[c]
            path.append(c)
        swept = np.zeros_like(opened)
        for b, a in path:
            swept[b:b + k, a:a + k] = True
        swept &= ~opened
        # widening the patch itself to k cells: at least the waste of covering it with k-wide squares
        cover = np.zeros_like(opened)
        for b, a in np.argwhere(box(patch, k) >= max(1, box(patch, k).max() * 0.5)):
            cover[b:b + k, a:a + k] = True
        both = (swept | (cover & ~opened))
        cost = (both & ~ore).sum() / max(1, (both & ore).sum())
        if cost <= price and (best is None or cost < best[0]):
            best = (cost, path, swept)
    return best


def compare(step12):
    from scipy.stats import wilcoxon
    from sim.config import SimConfig
    from sim.mine_map import MineMap
    out = {}
    for name, over in WIDTHS.items():
        rows = {k: [] for k in ("search", "swarm", *OPENINGS)}
        for s in SEEDS:
            cfg = SimConfig.realistic(seed=s, **over)
            m = MineMap(cfg, np.random.default_rng(s))
            ore, start = m.ore_mask() & ~m.yard, m.tunnel.copy()
            total = m.grade[ore].sum()
            for k in OPENINGS:
                dug = plan(ore, start, k)
                n = int((dug & ore).sum())
                rows[k].append(((dug.sum() - n) / n if n else np.inf, m.grade[(dug | start) & ore].sum() / total * 100))
            for key, rule in (("search", "bet_wait"), ("swarm", "perfect")):
                r = json.loads(Path(step12, f"{name}__{rule}__{s}.json").read_text())
                rows[key].append((r["waste_cells"] / r["ore_cells"], r["metal_pct"]))
        rows = {k: np.array(v) for k, v in rows.items()}
        print(f"\n{name} veins, {len(SEEDS)} mines: waste per t of ore (median, range), ore metal mined")
        labels = {"search": "swarm, own search", "swarm": "swarm, true map", 1: "planned, 0.5 m", 3: "crew, 1.5 m", 5: "crew, 2.5 m"}
        out[name] = {}
        for k, v in rows.items():
            vs = ""
            if k in ("search", "swarm"):
                for c in (3, 5):
                    vs += (f"  less than {OPENINGS[c]} crew on {int((v[:, 0] < rows[c][:, 0]).sum())}/{len(v)}"
                           f" (p={wilcoxon(v[:, 0], rows[c][:, 0]).pvalue:.4f})")
            print(f"  {labels[k]:18s} {np.median(v[:, 0]):5.2f}  ({v[:, 0].min():.2f}-{v[:, 0].max():.2f})  {np.median(v[:, 1]):4.0f}%{vs}")
            out[name][labels[k]] = dict(waste_per_ore=float(np.median(v[:, 0])), metal_pct=float(np.median(v[:, 1])),
                                        each=[[round(float(z), 3) for z in row] for row in v])
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--step12", default=str(ROOT / "runs/step12"), help="folder with step 12's finished runs")
    ap.add_argument("--out", default=str(ROOT / "runs/step13.json"))
    a = ap.parse_args()
    res = compare(a.step12)
    Path(a.out).parent.mkdir(exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1))
