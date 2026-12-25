"""Work out where the wheels have been, so the 3D view can draw ruts in the dust.

    python scripts/add_tracks.py godot/data/seed42_7d.json.gz ...     # adds "tracks" to existing replay files

Nothing is simulated here: it only counts how often the robots in a replay crossed each side of each cell.
For every cell it stores four counts (east, west, south, north), as the minutes when that side had been crossed
1, 4, 16 and 64 times. The viewer can then show the right ruts at any minute, forwards or backwards.
Between two recorded cells it assumes the shortest way along the open drifts, as the viewer does.
"""
import gzip
import json
import sys
from collections import deque
from pathlib import Path

LEVELS = (1, 4, 16, 64)
SIDES = ((0, 1), (0, -1), (1, 0), (-1, 0))      # (row, col) steps: east, west, south, north


def route(a, b, is_open):
    """Shortest way from a to b through open cells (both ends included), or None."""
    if abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1:
        return [a, b]
    came, todo = {a: None}, deque([a])
    while todo:
        c = todo.popleft()
        if c == b:
            way = []
            while c is not None:
                way.append(c)
                c = came[c]
            return way[::-1]
        for dr, dc in SIDES:
            n = (c[0] + dr, c[1] + dc)
            if n not in came and is_open(n):
                came[n] = c
                todo.append(n)
    return None


def tracks(d):
    """{cell index: [[minutes at each level] for each side]} for one replay."""
    h, w = d["height"], d["width"]
    start = {tuple(c) for c in d["initial_tunnel"]} | {tuple(c) for c in d["portal"]["yard"]}
    dug, fill = d["dug_tick"], d["fill_tick"]
    count, out = {}, {}
    prev = None
    for t, e in enumerate(d["ticks_data"], start=1):
        now = [None if r[7] else (r[0], r[1]) for r in e["r"]]        # off the map while hauling to surface

        def is_open(c, t=t):
            r, k = c
            if not (0 <= r < h and 0 <= k < w) or 0 <= fill[r][k] <= t:
                return False
            return c in start or 0 <= dug[r][k] <= t

        for a, b in zip(prev or [], now):
            if a is None or b is None or a == b:
                continue
            way = route(a, b, is_open)
            for p, q in zip(way or [], (way or [])[1:]):
                step = (q[0] - p[0], q[1] - p[1])
                for cell, side in ((p, SIDES.index(step)), (q, SIDES.index((-step[0], -step[1])))):
                    key = (cell[0] * w + cell[1], side)
                    count[key] = count.get(key, 0) + 1
                    if count[key] in LEVELS:
                        out.setdefault(str(key[0]), [[], [], [], []])[side].append(t)
        prev = now
    return out


if __name__ == "__main__":
    for f in map(Path, sys.argv[1:]):
        data = json.loads(gzip.decompress(f.read_bytes()))
        data["tracks"] = tracks(data)
        f.write_bytes(gzip.compress(json.dumps(data, separators=(",", ":")).encode(), 6))
        print(f"{f.name}: {len(data['tracks'])} cells with wheel marks, {f.stat().st_size / 1e6:.1f} MB")
