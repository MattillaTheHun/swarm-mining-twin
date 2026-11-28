"""Drawing for the game window. Same visual language as media/swarm.gif.

Colors come from viz/style.py and the three map layers (truth, belief with fog,
uncertainty) come straight from viz/render.py, so the game and the GIF match.
"""
import numpy as np
import pygame
import pygame.gfxdraw

from sim.robot import ACTIVITIES
from viz import style as S
from viz.render import belief_rgb, truth_rgb, uncertainty_rgb

W, H = 1280, 720


def rgb(hex_color):
    return tuple(int(round(v * 255)) for v in S.hex_rgb(hex_color))


PAGE, SURFACE, INK, INK_2, MUTED = rgb(S.PAGE), rgb(S.SURFACE), rgb(S.INK), rgb(S.INK_2), rgb(S.MUTED)
GRID, AXIS, ROCK = rgb(S.GRID), rgb(S.AXIS), rgb(S.ROCK)
STATE = {k: rgb(v) for k, v in S.STATE_COLORS.items()}
PHER = tuple(int(round(v * 255)) for v in S.PHER_RGB)

VIEWS = ["belief", "truth", "uncertainty"]
VIEW_TITLES = {
    "belief": ("WHAT THE SWARM BELIEVES", "GP map from noisy sensors · fog = unknown"),
    "truth": ("WHAT'S REALLY THERE", "hidden grade (% TREO) · robots can't see this"),
    "uncertainty": ("UNCERTAINTY", "GP standard deviation · bright = unsure"),
}
SHORT = {"travel": "to face", "dig": "dig", "haul": "haul", "charging": "charge", "queue": "queue",
         "blocked": "blocked", "idle": "idle"}


class Fonts:
    def __init__(self):
        name = "menlo,dejavusansmono,consolas,couriernew,monospace"
        f = pygame.font.SysFont
        self.title = f(name, 22, bold=True)
        self.big = f(name, 40, bold=True)
        self.mid = f(name, 20, bold=True)
        self.head = f(name, 13, bold=True)
        self.body = f(name, 13)
        self.small = f(name, 11)


def text(surf, font, s, pos, color=INK, anchor="topleft"):
    img = font.render(s, True, color)
    rect = img.get_rect(**{anchor: pos})
    surf.blit(img, rect)
    return rect


class Layout:
    """Pixel geometry, worked out from the mine size (60 x 40 cells by default)."""
    def __init__(self, mine_w, mine_h):
        self.cell = max(4, min(720 // mine_w, 480 // mine_h))
        self.map = pygame.Rect(24, 96, mine_w * self.cell, mine_h * self.cell)
        self.right = pygame.Rect(self.map.right + 32, 74, W - self.map.right - 32 - 24, H - 74 - 16)
        self.inset_cell = max(2, min(240 // mine_w, 160 // mine_h))


# ------------------------------------------------------------------ map
class MapPainter:
    """Turns a frame's grids into scaled surfaces; caches so a paused game costs nothing.

    `mine` is only read for fields that never change during a run (grade, yard, size).
    """
    def __init__(self):
        self._cache = {}

    def surface(self, frame, mine, cfg, view, size):
        key = (frame.key, view, size)
        if key in self._cache:
            return self._cache[key]
        if view == "belief":
            img = belief_rgb(mine, frame.tunnel, frame.mean, frame.std, cfg.gp_signal_std)
        elif view == "truth":
            img = truth_rgb(mine, frame.tunnel)
        else:
            img = uncertainty_rgb(mine, frame.tunnel, frame.std, cfg.gp_signal_std)
        arr = (np.clip(img, 0, 1) * 255).astype(np.uint8)
        surf = pygame.transform.scale(pygame.surfarray.make_surface(arr.transpose(1, 0, 2)), size)
        if len(self._cache) > 8:
            self._cache.clear()
        self._cache[key] = surf
        return surf


def cell_center(rect, cell, r, c):
    return rect.x + (c + 0.5) * cell, rect.y + (r + 0.5) * cell


def draw_pheromones(screen, rect, cell, frame, halos=True):
    """Amber halos where beacons hold a strong to_ore trail; small ink squares are the beacons."""
    if not len(frame.beacon_pos):
        return
    a = np.clip(frame.beacon_str / 0.8, 0, 1)
    if halos:
        layer = pygame.Surface(rect.size, pygame.SRCALPHA)
        for (r, c), ai in zip(frame.beacon_pos, a):
            if ai <= 0.03:
                continue
            x, y = (c + 0.5) * cell, (r + 0.5) * cell
            rad = cell * (0.8 + 2.4 * ai)
            pygame.draw.circle(layer, (*PHER, int(36 + 80 * ai)), (x, y), rad)
            pygame.draw.circle(layer, (*PHER, int(50 + 110 * ai)), (x, y), rad * 0.5)
        screen.blit(layer, rect.topleft)
    for r, c in frame.beacon_pos:
        x, y = cell_center(rect, cell, r, c)
        pygame.draw.rect(screen, INK, (int(x) - 1, int(y) - 1, 3, 3))


def draw_portal(screen, rect, cell, mine):
    for r, c in mine.bays:
        x, y = cell_center(rect, cell, r, c)
        pygame.draw.rect(screen, STATE["charging"], (x - cell / 2 + 1, y - cell / 2 + 1, cell - 2, cell - 2), 2)
    x, y = cell_center(rect, cell, *mine.entrance)
    pygame.draw.rect(screen, INK_2, (x - cell / 2, y - cell / 2, cell, cell), 1)


def draw_robot(screen, x, y, size, role, color):
    """Scouts are triangles, foragers are circles (as in the GIF), with a dark ring for contrast."""
    if role == "scout":
        h = size * 1.05
        pts_out = [(x, y - h * 0.72), (x + h * 0.68, y + h * 0.5), (x - h * 0.68, y + h * 0.5)]
        k = 0.62
        pts_in = [(x + (px - x) * k, y + (py - y) * k + 0.5) for px, py in pts_out]
        pygame.gfxdraw.filled_polygon(screen, pts_out, SURFACE)
        pygame.gfxdraw.aapolygon(screen, pts_out, SURFACE)
        pygame.gfxdraw.filled_polygon(screen, pts_in, color)
        pygame.gfxdraw.aapolygon(screen, pts_in, color)
    else:
        r_out, r_in = int(round(size * 0.55)), int(round(size * 0.40))
        xi, yi = int(round(x)), int(round(y))
        pygame.gfxdraw.filled_circle(screen, xi, yi, r_out, SURFACE)
        pygame.gfxdraw.aacircle(screen, xi, yi, r_out, SURFACE)
        pygame.gfxdraw.filled_circle(screen, xi, yi, r_in, color)
        pygame.gfxdraw.aacircle(screen, xi, yi, r_in, color)


def draw_robots(screen, rect, cell, frame, alpha=1.0):
    cur, prev = frame.pos, frame.prev_pos
    if prev.shape != cur.shape:
        prev = cur
    jump = np.abs(cur - prev).max(axis=1) > 1.5          # docking / queue slots: don't slide
    pos = np.where(jump[:, None], cur, prev + (cur - prev) * alpha)
    for role, act, (r, c) in zip(frame.roles, frame.acts, pos):
        x, y = cell_center(rect, cell, r, c)
        draw_robot(screen, x, y, cell * 1.3, role, STATE.get(act, MUTED))


def draw_map(screen, fonts, layout, painter, frame, mine, cfg, view, halos, alpha):
    rect, cell = layout.map, layout.cell
    title, sub = VIEW_TITLES[view]
    text(screen, fonts.head, title, (rect.x, rect.y - 22), INK)
    text(screen, fonts.small, sub + "   [V] switch view", (rect.right, rect.y - 20), MUTED, "topright")
    screen.blit(painter.surface(frame, mine, cfg, view, rect.size), rect.topleft)
    draw_pheromones(screen, rect, cell, frame, halos=halos)
    draw_portal(screen, rect, cell, mine)
    draw_robots(screen, rect, cell, frame, alpha)


def draw_legend(screen, fonts, layout, halos):
    x, y = layout.map.x, layout.map.bottom + 12
    for act in ("travel", "dig", "haul", "charging", "queue", "blocked"):
        draw_robot(screen, x + 6, y + 7, 12, "forager", STATE[act])
        x = text(screen, fonts.small, S.STATE_LABELS[act], (x + 16, y + 1), INK_2).right + 16
    x, y = layout.map.x, y + 20
    draw_robot(screen, x + 6, y + 7, 13, "scout", MUTED)
    x = text(screen, fonts.small, "Scout (curious)", (x + 16, y + 1), INK_2).right + 16
    draw_robot(screen, x + 6, y + 7, 12, "forager", MUTED)
    x = text(screen, fonts.small, "Forager (greedy)", (x + 16, y + 1), INK_2).right + 16
    pygame.draw.rect(screen, INK, (x + 4, y + 6, 3, 3))
    x = text(screen, fonts.small, "Beacon", (x + 14, y + 1), INK_2).right + 16
    if halos:
        pygame.draw.circle(screen, (PHER[0] // 2, PHER[1] // 2, PHER[2] // 3), (x + 6, y + 7), 6)
        x = text(screen, fonts.small, "Pheromone trail", (x + 16, y + 1), INK_2).right + 16
    pygame.draw.rect(screen, STATE["charging"], (x, y + 1, 12, 12), 2)
    text(screen, fonts.small, "Charging bay", (x + 18, y + 1), INK_2)


def draw_inset(screen, fonts, layout, painter, frame, mine, cfg, main_view, pos):
    """Small second map: the hidden truth (or the belief, if the big map shows the truth)."""
    view = "belief" if main_view == "truth" else "truth"
    size = (mine.w * layout.inset_cell, mine.h * layout.inset_cell)
    text(screen, fonts.head, VIEW_TITLES[view][0], pos, INK)
    rect = pygame.Rect(pos[0], pos[1] + 20, *size)
    screen.blit(painter.surface(frame, mine, cfg, view, size), rect.topleft)
    for act, (r, c) in zip(frame.acts, frame.pos):
        x, y = cell_center(rect, layout.inset_cell, r, c)
        pygame.draw.circle(screen, STATE.get(act, MUTED), (x, y), 2)
    return rect


# ------------------------------------------------------------------ scoreboard
def stat(screen, fonts, label, value, pos, big=False):
    text(screen, fonts.small, label, pos, MUTED)
    return text(screen, fonts.big if big else fonts.mid, value, (pos[0], pos[1] + 15), INK)


def progress_bar(screen, rect, frac):
    pygame.draw.rect(screen, GRID, rect, border_radius=2)
    if frac > 0:
        pygame.draw.rect(screen, INK_2, (rect.x, rect.y, max(2, rect.w * min(frac, 1)), rect.h), border_radius=2)


def sparkline(screen, fonts, rect, values, color):
    pygame.draw.line(screen, AXIS, (rect.x, rect.bottom), (rect.right, rect.bottom), 1)
    if not values:
        return
    top = max(4, max(values))
    n = len(values)
    pts = [(rect.x + rect.w * i / max(n - 1, 1), rect.bottom - rect.h * v / top) for i, v in enumerate(values)]
    if n > 1:
        pygame.draw.polygon(screen, (color[0] // 3, color[1] // 3, color[2] // 3),
                            [(rect.x, rect.bottom), *pts, (pts[-1][0], rect.bottom)])
        pygame.draw.lines(screen, color, False, pts, 2)
    text(screen, fonts.small, str(top), (rect.x - 4, rect.y - 2), MUTED, "topright")
    text(screen, fonts.small, "0", (rect.x - 4, rect.bottom - 10), MUTED, "topright")


def fleet_bar(screen, fonts, rect, counts, total):
    """Where every robot is right now, as one stacked bar (the live fleet time split)."""
    x = rect.x
    gap = 2
    shown = [a for a in ACTIVITIES if counts.get(a)]
    avail = rect.w - gap * (len(shown) - 1)
    for a in shown:
        w = avail * counts[a] / max(total, 1)
        pygame.draw.rect(screen, STATE[a], (x, rect.y, max(w, 2), rect.h), border_radius=3)
        x += w + gap
    x, y = rect.x, rect.bottom + 8
    for a in ACTIVITIES:
        n = counts.get(a, 0)
        if not n:
            continue
        pygame.draw.circle(screen, STATE[a], (x + 4, y + 7), 4)
        x = text(screen, fonts.small, f"{n} {SHORT[a]}", (x + 12, y + 1), INK_2).right + 12


def draw_scoreboard(screen, fonts, layout, frame, end_hours):
    R = layout.right
    x, y = R.x, R.y
    sb = frame.score
    text(screen, fonts.head, "SCOREBOARD", (x, y), INK)
    pygame.draw.line(screen, AXIS, (x, y + 20), (R.right, y + 20), 1)
    y += 30
    h = sb["hours"]
    stat(screen, fonts, "SIM TIME", f"{int(h):02d}:{int(round((h % 1) * 60)) % 60:02d} h  of {end_hours:.0f} h", (x, y))
    progress_bar(screen, pygame.Rect(x, y + 42, R.w, 4), h / end_hours)
    y += 58
    stat(screen, fonts, "OXIDE RECOVERED (TREO)", f"{sb['kg']:.1f} kg", (x, y), big=True)
    y += 66
    col = R.w // 3
    stat(screen, fonts, "WASTE ROCK", f"{sb['waste_t']:.1f} t", (x, y))
    stat(screen, fonts, "PLANT RECOVERY", f"{sb['recovery_pct']:.0f}%", (x + col, y))
    stat(screen, fonts, "MAP KNOWN", f"{sb['map_known_pct']:.0f}%", (x + 2 * col, y))
    y += 50
    q = sb["queue"]
    text(screen, fonts.small, "CHARGER QUEUE", (x, y), MUTED)
    pygame.draw.circle(screen, STATE["queue"], (x + 6, y + 27), 5)
    text(screen, fonts.mid, f"{q} waiting", (x + 16, y + 15), INK)
    spark = pygame.Rect(x + col + 24, y + 4, R.w - col - 24, 36)
    sparkline(screen, fonts, spark, list(frame.queue_hist), STATE["queue"])
    text(screen, fonts.small, "robots queued · last 6 h", (spark.right, spark.bottom + 4), MUTED, "topright")
    y += 62
    text(screen, fonts.small, "FLEET RIGHT NOW", (x, y), MUTED)
    fleet_bar(screen, fonts, pygame.Rect(x, y + 16, R.w, 14), frame.counts, len(frame.acts))
    return y + 60


def draw_setup(screen, fonts, layout, y, rows, title="FLEET SETUP", note=None):
    """rows: list of (label, value, key hint)."""
    R = layout.right
    x = R.x
    text(screen, fonts.head, title, (x, y), INK)
    if note:
        text(screen, fonts.small, note, (R.right, y + 2), MUTED, "topright")
    pygame.draw.line(screen, AXIS, (x, y + 20), (R.right, y + 20), 1)
    y += 28
    for label, value, hint in rows:
        text(screen, fonts.body, label, (x, y), INK_2)
        text(screen, fonts.body, value, (x + 170, y), INK)
        text(screen, fonts.small, hint, (R.right, y + 1), MUTED, "topright")
        y += 20
    return y


def draw_controls(screen, fonts, layout, lines):
    y = H - 16 - 16 * len(lines)
    for line in lines:
        text(screen, fonts.small, line, (layout.map.x, y), MUTED)
        y += 16


def panel(screen, rect, alpha=235):
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    layer.fill((*PAGE, alpha))
    screen.blit(layer, rect.topleft)
    pygame.draw.rect(screen, AXIS, rect, 1)


def callout(screen, fonts, rect, lines, stripe):
    h = 14 + 18 * len(lines)
    box = pygame.Rect(rect.x + 12, rect.bottom - h - 12, rect.w - 24, h)
    panel(screen, box, 225)
    pygame.draw.rect(screen, stripe, (box.x, box.y, 4, box.h))
    yy = box.y + 8
    for i, line in enumerate(lines):
        text(screen, fonts.head if i == 0 else fonts.body, line, (box.x + 16, yy), INK if i == 0 else INK_2)
        yy += 18


def banner(screen, fonts, rect, msg):
    img = fonts.head.render(msg, True, INK)
    box = img.get_rect(midtop=(rect.centerx, rect.y + 12)).inflate(28, 14)
    panel(screen, box, 230)
    screen.blit(img, img.get_rect(center=box.center))


def leaderboard(screen, fonts, x, y, rows, highlight=None, width=440):
    text(screen, fonts.head, "HIGH SCORES (this mine)", (x, y), INK)
    pygame.draw.line(screen, AXIS, (x, y + 20), (x + width, y + 20), 1)
    y += 28
    if not rows:
        text(screen, fonts.body, "no scores yet: be the first", (x, y), MUTED)
        return y + 20
    for i, e in enumerate(rows):
        color = INK if e is highlight else INK_2
        fleet = f"{e['robots']} robots · {e['bays']} bay{'s' if e['bays'] > 1 else ''} · trails {'on' if e['pheromones'] else 'off'}"
        text(screen, fonts.body, f"{i + 1:2d}. {e['name']:<3s}", (x, y), color)
        text(screen, fonts.body, f"{e['kg']:6.1f} kg", (x + 80, y), color)
        text(screen, fonts.small, fleet, (x + width, y + 1), MUTED if e is not highlight else INK_2, "topright")
        y += 19
    return y
