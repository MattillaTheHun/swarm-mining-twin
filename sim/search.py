"""Step 12: is it worth digging any further? One bet decides where to drive, and when to stop.

Until now a digger with no ore in reach always drove a search tunnel toward the least-known rock, for ever. That is
where most of the swarm's waste came from. With `weigh_the_bet`, it looks at every spot it could drive to and asks:

    worth = waste_per_ore x (ore the map shows there + ore the unexplored ground there probably holds)
            - waste rock to break on the way

It drives toward the best spot. If no spot is worth its drive, it stops; if the map changes, it asks again.
So going to known ore, searching, and stopping are the same sum. It is a net-present-value test with rock in place
of dollars: `waste_per_ore` is how many tonnes of waste one tonne of ore pays for.

"Probably holds" is the average ore share so far: a geologist's guess to begin with (`ore_share_prior`), corrected by
what the swarm finds. Barren ground makes it gloomier, a strike makes it hopeful. Each digger does this alone, from
its own copy of the map: nobody is in charge, and two diggers can disagree.
"""
from collections import deque

import numpy as np
from scipy.ndimage import convolve


def _disc(r):
    return (np.hypot(*np.indices((2 * r + 1, 2 * r + 1)) - r) <= r).astype(float)


NEAR, SEEN = _disc(4), _disc(8)      # ore within 2 m is one target; probe holes reach 4 m either side of a drift


def best_drive(cfg, mine, mean, std, faces):
    """(face to cut next, worth, waste cells on the way) for the best bet on the map; face is None when none pays."""
    rock = mine.solid & ~mine.yard
    if cfg.rock_field:
        rock = rock & ~mine.known_uncuttable
    ore = mean >= cfg.cutoff_grade
    unknown = std > cfg.unknown_std * cfg.gp_signal_std
    known = ~unknown & ~mine.yard
    share = ((cfg.ore_share_prior * cfg.ore_share_weight + float((ore & known).sum()))
             / (cfg.ore_share_weight + float(known.sum())))
    shown = convolve((ore & rock & known).astype(float), NEAR, mode="constant")
    hoped = share * convolve((unknown & rock).astype(float), SEEN, mode="constant")
    promise = shown + hoped
    if cfg.aim_at_ore:      # step 13: only ore, or rock nobody has looked at, is somewhere worth arriving
        promise = shown * (ore & rock & known) + hoped * (unknown & rock)
    # cheapest way in to every cell of rock, counting waste cells, and the face each way starts from
    waste, first, todo = np.full(rock.shape, np.inf), {}, deque()
    for f in zip(*np.nonzero(faces & rock)):
        f = (int(f[0]), int(f[1]))
        waste[f], first[f] = 0.0 if ore[f] and known[f] else 1.0, f
        todo.append(f)
    while todo:
        c = todo.popleft()
        for n in mine.neighbors(c):
            if rock[n]:
                w = waste[c] + (0.0 if ore[n] and known[n] else 1.0)
                if w < waste[n]:
                    waste[n], first[n] = w, first[c]
                    todo.append(n)
    if not first:
        return None, 0.0, 0.0
    worth = cfg.waste_per_ore * promise - waste
    if cfg.aim_at_ore:
        worth = np.where(promise > 0, worth, -np.inf)
    best = np.unravel_index(int(np.argmax(worth)), worth.shape)
    best = (int(best[0]), int(best[1]))
    return (first[best] if worth[best] > 0 else None), float(worth[best]), float(waste[best])
