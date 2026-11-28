"""Breadth-first search over tunnel cells (4-connected, every step costs 1)."""
from collections import deque

import numpy as np

from .mine_map import NEIGHBORS4

UNREACHABLE = 10 ** 6


def bfs_distances(passable, source, blocked=None):
    """Distance (in steps) from `source` to every passable cell, plus parent pointers."""
    h, w = passable.shape
    dist = np.full((h, w), UNREACHABLE, dtype=int)
    parent = {}
    dist[source] = 0
    q = deque([source])
    while q:
        r, c = q.popleft()
        d = dist[r, c] + 1
        for dr, dc in NEIGHBORS4:
            nr, nc = r + dr, c + dc
            if 0 <= nr < h and 0 <= nc < w and passable[nr, nc] and dist[nr, nc] == UNREACHABLE:
                if blocked is not None and (nr, nc) in blocked:
                    continue
                dist[nr, nc] = d
                parent[(nr, nc)] = (r, c)
                q.append((nr, nc))
    return dist, parent


def path_from_parents(parent, source, goal):
    """Cells to step through from source to goal (excluding source)."""
    if goal == source:
        return []
    if goal not in parent:
        return None
    path = [goal]
    while path[-1] != source:
        path.append(parent[path[-1]])
    path.pop()            # drop the source itself
    path.reverse()
    return path


def descend(dist, start):
    """Follow a distance field downhill to its source (used for 'go home')."""
    path, cur = [], start
    h, w = dist.shape
    while dist[cur] > 0:
        best = None
        for dr, dc in NEIGHBORS4:
            n = (cur[0] + dr, cur[1] + dc)
            if 0 <= n[0] < h and 0 <= n[1] < w and dist[n] < dist[cur]:
                best = n
                break
        if best is None:
            return None
        path.append(best)
        cur = best
    return path
