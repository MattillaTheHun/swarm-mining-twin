"""Render a finished Simulation: the animated GIF and the KPI dashboard PNG."""
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import PowerNorm
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from sim.mine_map import FILL_CEMENT, FILL_PENDING, FILL_WASTE

from . import style as S

S.apply()

GRADE_NORM = PowerNorm(gamma=0.55, vmin=0.0, vmax=1.5)
LEACH_CMAP = plt.matplotlib.colors.LinearSegmentedColormap.from_list("leach", [S.ROCK, "#104281", "#3987e5", "#cde2fb"])


# ---------------------------------------------------------------- map layers
def _rgba(cmap, data, norm):
    return cmap(norm(np.clip(data, norm.vmin, norm.vmax)))


def _paint_open(img, mine, tunnel, fill=None):
    """Open drifts, backfilled drifts (realism step 4) and the portal yard over a map layer."""
    img[tunnel] = S.hex_rgb(S.TUNNEL)
    if fill is not None:
        img[fill == FILL_WASTE] = S.hex_rgb(S.FILL_WASTE)
        img[(fill == FILL_CEMENT) | (fill == FILL_PENDING)] = S.hex_rgb(S.FILL_PASTE)
    img[mine.yard] = S.hex_rgb("#5c5c57")
    return img


def truth_rgb(mine, tunnel, fill=None):
    img = _rgba(S.ORE_CMAP, mine.grade, GRADE_NORM)[..., :3]
    img = img * 0.55 + S.hex_rgb(S.ROCK) * 0.45          # dimmed: the robots can't see this
    return _paint_open(img, mine, tunnel, fill)


def belief_rgb(mine, tunnel, mean, std, prior_std, fill=None):
    """GP mean in ore colors, fading into fog where the swarm is still unsure."""
    known = np.clip(1.0 - std / prior_std, 0, 1) ** 0.8
    img = _rgba(S.ORE_CMAP, mean, GRADE_NORM)[..., :3]
    img = img * known[..., None] + S.hex_rgb(S.FOG) * (1 - known[..., None])
    return _paint_open(img, mine, tunnel, fill)


def uncertainty_rgb(mine, tunnel, std, prior_std, fill=None):
    img = S.UNC_CMAP(np.clip(std / prior_std, 0, 1))[..., :3]
    return _paint_open(img, mine, tunnel, fill)


def _map_axes(ax, title, subtitle):
    ax.set_xticks([])
    ax.set_yticks([])
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title(title, fontsize=10, loc="left", pad=16)
    ax.text(0, 1.012, subtitle, transform=ax.transAxes, fontsize=7.5, color=S.MUTED, va="bottom")


def _robot_arrays(robots):
    xy = np.array([[c, r] for (r, c), *_ in robots], dtype=float)
    cols = [S.STATE_COLORS[S.STATE_TO_ACTIVITY[st]] for _, st, *_ in robots]
    roles = np.array([role for _, _, role, *_ in robots])
    return xy, cols, roles


# role -> (marker, size, legend label); classic robots are scouts and foragers
ROLE_MARKERS = {"scout": ("^", 50, "Scout (probes, curious)"), "forager": ("o", 34, "Forager (greedy)"),
                "digger": ("D", 30, "Digger (tethered)"), "hauler": ("o", 30, "Hauler (battery)")}


def _clock(t, cfg):
    if cfg.ticks > 2 * 1440:      # week-long realistic runs: day + time of day (the last frame is "day 7 24:00")
        day = t // 1440 if t == cfg.ticks and t % 1440 == 0 else t // 1440 + 1
        m = t - (day - 1) * 1440
        return f"DAY {day} {m // 60:02d}:{m % 60:02d}"
    return f"SHIFT {t // 60:02d}:{t % 60:02d}"


def _fleet_text(sim):
    cfg = sim.cfg
    roles = [r.role for r in sim.robots]
    if cfg.n_diggers:
        fleet = " · ".join(f"{roles.count(k)} {k}{'s' if roles.count(k) != 1 else ''}"
                           for k in ("scout", "digger", "hauler"))
    else:
        fleet = f"{cfg.n_robots} robots"
    return f"{fleet} · {cfg.n_bays} charging bay{'s' if cfg.n_bays > 1 else ''}"


# ---------------------------------------------------------------- the GIF
def _build(sim, dpi):
    """Build the 3-panel figure; returns (fig, update_fn, n_frames)."""
    cfg, mine = sim.cfg, sim.mine
    frames = sim.frames
    prior_std = cfg.gp_signal_std
    fig = plt.figure(figsize=(13.2, 4.75), dpi=dpi)
    gs = fig.add_gridspec(2, 3, height_ratios=[1, 0.17], left=0.015, right=0.985, top=0.83, bottom=0.02,
                          wspace=0.04, hspace=0.10)
    axes = [fig.add_subplot(gs[0, i]) for i in range(3)]
    strip = fig.add_subplot(gs[1, :])
    strip.axis("off")
    real = bool(cfg.n_diggers)       # realistic preset: roles, backfill, radio
    fig.text(0.015, 0.945, "SWARM MINING TWIN", fontsize=13, weight="bold", color=S.INK)
    fig.text(0.18, 0.947, f"decentralized robot swarm · hidden rare-earth vein · "
             f"{'realistic model · ' if real else ''}seed {cfg.seed} · {_fleet_text(sim)}",
             fontsize=8.5, color=S.MUTED)
    _map_axes(axes[0], "WHAT'S REALLY THERE", "hidden % TREO, unseen by robots · lines = probe holes" if real
              else "hidden grade (% TREO) · robots can't see this")
    _map_axes(axes[1], "WHAT THE SWARM BELIEVES",
              "GP map · fog = unknown · lines = beacon radio" if real else "GP map from noisy sensors · fog = unknown")
    _map_axes(axes[2], "UNCERTAINTY", "GP standard deviation · bright = unsure")

    f0 = frames[0]
    mean0, std0, _ = sim.belief_snaps[f0["snap"]]
    ims = [
        axes[0].imshow(truth_rgb(mine, f0["tunnel"], f0["fill"]), interpolation="nearest"),
        axes[1].imshow(belief_rgb(mine, f0["tunnel"], mean0, std0, prior_std, f0["fill"]), interpolation="nearest"),
        axes[2].imshow(uncertainty_rgb(mine, f0["tunnel"], std0, prior_std, f0["fill"]), interpolation="nearest"),
    ]
    links = LineCollection([], linewidths=1.0, zorder=3.6)
    axes[1].add_collection(links)
    glow = axes[1].scatter(np.empty(0), np.empty(0), marker="o", linewidths=0, zorder=3)
    beac = axes[1].scatter([], [], s=9, marker="s", c=S.INK, linewidths=0, zorder=4)
    role_names = ("scout", "digger", "hauler") if real else ("scout", "forager")
    marks = {k: [] for k in role_names}
    for ax in axes[:2]:
        for k in role_names:
            m, size, _ = ROLE_MARKERS[k]
            marks[k].append(ax.scatter([], [], s=size, marker=m, edgecolors=S.SURFACE, linewidths=1.2, zorder=5))
    for ax in axes:
        ax.scatter([mine.entrance[1]], [mine.entrance[0]], marker="s", s=60, facecolors="none",
                   edgecolors=S.INK_2, linewidths=1.0, zorder=2)
    ore = mine.ore_mask() & ~mine.yard
    # step 5 probe holes: one hairline per hole on the "really there" panel (the holes are real, and you can
    # see whether they hit the vein); bright for a day after drilling, then faint. Step 8 surface holes: "+".
    probes = LineCollection([], linewidths=0.9, zorder=2.5)
    axes[0].add_collection(probes)
    all_holes = np.array(sim.sensing.holes, dtype=float) if getattr(sim, "sensing", None) and sim.sensing.holes \
        else np.empty((0, 5))
    if len(all_holes):      # extend each line half a cell past its end cells, so it spans the drilled rock
        a0, a1 = all_holes[:, 1:3], all_holes[:, 3:5]
        d = np.sign(a1 - a0)
        hole_segs = np.stack([(a0 - 0.5 * d)[:, ::-1], (a1 + 0.5 * d)[:, ::-1]], axis=1)
    holes = getattr(sim, "surface_holes", [])
    if holes:
        hh = np.array(holes, dtype=float)
        for ax in axes[:2]:
            ax.scatter(hh[:, 1], hh[:, 0], s=26, marker="+", color=S.INK, linewidths=1.2, zorder=4.5)

    kpi_text = strip.text(0.0, 0.62, "", fontsize=10 if not real else 9.5, color=S.INK, va="center",
                          transform=strip.transAxes)
    # legend: colored marks beside ink text
    handles = [Line2D([], [], marker="o", ls="", color=S.STATE_COLORS[a], markersize=6, label=S.STATE_LABELS[a])
               for a in ("travel", "dig", "haul", "charging", "queue", "blocked")]
    handles += [Line2D([], [], marker=ROLE_MARKERS[k][0], ls="", color=S.MUTED, markersize=6 if k != "digger" else 5,
                       label=ROLE_MARKERS[k][2]) for k in role_names]
    handles += [Line2D([], [], marker="s", ls="", color=S.INK, markersize=4, label="Pheromone beacon")]
    if real:
        handles += [Line2D([], [], color=S.RADIO, lw=1.2, label="Radio link"),
                    Patch(color=S.FILL_WASTE, label="Waste fill"), Patch(color=S.FILL_PASTE, label="Paste fill"),
                    Line2D([], [], color=S.PROBE, lw=1.2, label="Probe hole (faint after a day)")]
        if holes:
            handles += [Line2D([], [], marker="+", ls="", color=S.INK, markersize=6, label="Surface drill hole")]
    strip.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.0, -0.35), ncol=len(handles) if not real else 8,
                 fontsize=7.5 if not real else 7, handletextpad=0.3, columnspacing=1.2 if not real else 0.9)

    def update(i):
        fr = frames[i]
        mean, std, _ = sim.belief_snaps[fr["snap"]]
        tun, fill = fr["tunnel"], fr["fill"]
        n_h = fr.get("n_holes", 0)
        if n_h:
            recent = all_holes[:n_h, 0] >= fr["tick"] - 1440
            probes.set_segments(hole_segs[:n_h])
            probes.set_colors([(*S.hex_rgb(S.PROBE), 0.9 if x else 0.3) for x in recent])
        ims[0].set_data(truth_rgb(mine, tun, fill))
        ims[1].set_data(belief_rgb(mine, tun, mean, std, prior_std, fill))
        ims[2].set_data(uncertainty_rgb(mine, tun, std, prior_std, fill))
        bpos, bstr = fr["beacons"]
        if len(bpos):
            beac.set_offsets(bpos[:, ::-1])
            a = np.clip(bstr / 0.8, 0, 1)
            glow.set_offsets(bpos[:, ::-1])
            glow.set_sizes(30 + 420 * a)
            glow.set_facecolors(np.column_stack([np.tile(S.PHER_RGB, (len(a), 1)), np.where(a > 0.03, 0.25 + 0.5 * a, 0)]))
        if "links" in fr and len(fr["links"]):
            nodes = np.vstack([np.asarray(mine.entrance, dtype=float)[None, :], bpos])
            ok = np.concatenate([[True], fr["route"]])
            ij = fr["links"]
            links.set_segments([[(nodes[i, 1], nodes[i, 0]), (nodes[j, 1], nodes[j, 0])] for i, j in ij])
            links.set_colors([S.RADIO if ok[i] else S.RADIO_CUT for i, _ in ij])
            links.set_alpha(0.7)
        xy, cols, roles = _robot_arrays(fr["robots"])
        for k, scs in marks.items():
            sel = roles == k
            for sc in scs:
                sc.set_offsets(xy[sel] if sel.any() else np.empty((0, 2)))
                sc.set_facecolors([c for c, s in zip(cols, sel) if s])
        row = sim.kpi.rows[fr["row"]]
        t = fr["tick"]
        rec = 100 * row["kg_treo"] / row["metal_fed_kg"] if row["metal_fed_kg"] else 0.0
        if real:
            opened = tun | (fill > 0) if fill is not None else tun
            mined = 100.0 * (ore & opened).sum() / max(ore.sum(), 1)
            kpi_text.set_text(
                f"{_clock(t, cfg)}   OXIDE {row['kg_treo']:5.0f} kg   ORE MINED {mined:3.0f}%   "
                f"PLANT RECOVERY {rec:3.0f}%   MAP KNOWN {row['map_confident_pct']:3.0f}%   "
                f"IN RADIO CONTACT {fr.get('contact', cfg.n_robots)}/{cfg.n_robots}   "
                f"BEACONS {len(bpos)}   CHARGER QUEUE {row['queue_len']}")
        else:
            kpi_text.set_text(
                f"{_clock(t, cfg)}   TREO RECOVERED {row['kg_treo']:6.1f} kg   "
                f"PLANT RECOVERY {rec:4.0f}%   MAP KNOWN {row['map_confident_pct']:4.0f}%   "
                f"ORE FOUND {row['ore_found_pct']:4.0f}%   CHARGER QUEUE {row['queue_len']}   "
                f"CELLS DUG {row['cells_dug']}")
        return []

    return fig, update, len(frames)


def _shared_palette(sample):
    """One 256-color palette for every frame, forced to contain the exact UI and robot-state colors."""
    from PIL import Image
    fixed = [S.PAGE, S.SURFACE, S.INK, S.INK_2, S.MUTED, S.ROCK, S.FOG, S.TUNNEL, "#5c5c57",
             *S.STATE_COLORS.values()]
    fixed_rgb = [tuple(int(round(v * 255)) for v in S.hex_rgb(c)) for c in fixed]
    learned = sample.quantize(colors=256 - len(fixed_rgb), method=Image.Quantize.MEDIANCUT)
    pal = learned.getpalette()[: 3 * (256 - len(fixed_rgb))]
    for rgb in fixed_rgb:
        pal.extend(rgb)
    img = Image.new("P", (1, 1))
    img.putpalette(pal)
    return img


def render_gif(sim, path, fps=12, dpi=80):
    from PIL import Image
    fig, update, n = _build(sim, dpi)
    rgb_frames = []
    for i in range(n):
        update(i)
        fig.canvas.draw()
        rgb_frames.append(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[..., :3].copy()))
    plt.close(fig)
    # learn the palette from a few frames spread over the run (early fog, late ore)
    picks = [rgb_frames[j] for j in np.linspace(0, n - 1, 4).astype(int)]
    w, h = picks[0].size
    sheet = Image.new("RGB", (w, h * len(picks)))
    for k, im in enumerate(picks):
        sheet.paste(im, (0, h * k))
    pal = _shared_palette(sheet)
    frames = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in rgb_frames]
    hold = [1000 // fps] * (n - 1) + [2500]          # pause on the last frame
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=hold, loop=0, optimize=False)


def render_final_frame(sim, path, dpi=110):
    """Same three panels as the GIF, last frame only, as a full-color PNG."""
    fig, update, n = _build(sim, dpi)
    update(n - 1)
    fig.savefig(path, dpi=dpi)
    plt.close(fig)


# ---------------------------------------------------------------- KPI dashboard
def _hours(sim):
    return sim.kpi.series("tick") / 60.0


def _rolling(x, w=15):
    k = np.ones(w) / w
    return np.convolve(np.pad(x, (w - 1, 0), mode="edge"), k, mode="valid")


def render_kpis(sim, path, summary):
    cfg = sim.cfg
    k = sim.kpi
    h = _hours(sim)
    fig, axs = plt.subplots(2, 3, figsize=(14, 7.6), dpi=110)
    fig.subplots_adjust(left=0.05, right=0.98, top=0.86, bottom=0.08, wspace=0.28, hspace=0.5)
    fig.text(0.05, 0.955, "OPERATIONS KPIs", fontsize=14, weight="bold")
    week = cfg.ticks > 2 * 1440           # realistic week-long runs: time axis in days
    if week:
        h = h / 24.0
    xlab = "day" if week else "shift hour"
    span = f"first {cfg.ticks // 1440} days" if week else f"first {cfg.ticks // 60} hours ({cfg.ticks // 720} × 12-h shifts)"
    fig.text(0.05, 0.92, f"seed {cfg.seed} · {_fleet_text(sim)} · {span} · illustrative parameters",
             fontsize=9, color=S.MUTED)

    # 1. throughput
    ax = axs[0, 0]
    y = k.series("kg_treo")
    ax.plot(h, y, color=S.STATE_COLORS["travel"])
    ax.scatter([h[-1]], [y[-1]], s=40, color=S.STATE_COLORS["travel"], edgecolors=S.SURFACE, linewidths=2, zorder=3)
    ax.annotate(f"{y[-1]:.0f} kg", (h[-1], y[-1]), xytext=(-8, 0), textcoords="offset points",
                ha="right", va="center", fontsize=8.5, color=S.INK)
    ax.set_ylim(0, y[-1] * 1.12 + 1)
    ax.set_title("Rare-earth oxide recovered (kg, cumulative)")
    ax.set_xlabel(xlab)

    # 2. fleet time split
    ax = axs[0, 1]
    acts = ["travel", "dig", "haul", "charging", "queue", "blocked", "idle"]
    win = 360 if week else 60
    stack = np.array([_rolling(k.series(f"n_{a}").astype(float), win) for a in acts]) / cfg.n_robots * 100
    ax.stackplot(h, stack, colors=[S.STATE_COLORS[a] for a in acts], labels=[S.STATE_LABELS[a] for a in acts],
                 edgecolor=S.SURFACE, linewidth=0.4)
    ax.set_ylim(0, 100)
    ax.set_xlim(h[0], h[-1])
    ax.set_title(f"Fleet time split (% of robots, {win // 60}-h avg)")
    ax.set_xlabel(xlab)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=4, fontsize=7, handlelength=1)

    # 3. charger queue
    ax = axs[0, 2]
    q = k.series("queue_len")
    ax.step(h, q, where="post", color=S.STATE_COLORS["queue"], linewidth=1.6)
    ax.fill_between(h, q, step="post", color=S.STATE_COLORS["queue"], alpha=0.10, linewidth=0)
    ax.set_title("Charger queue (robots waiting)")
    ax.yaxis.set_major_locator(plt.MaxNLocator(integer=True))
    ax.set_ylim(0, max(q.max(), 1) + 1)
    ax.set_xlabel(xlab)
    ax.text(0.98, 0.95, f"avg wait {summary['avg_queue_wait_min']:.0f} min\nqueue share "
            f"{summary['fleet_time_split_pct']['queue']:.0f}% of fleet time",
            transform=ax.transAxes, ha="right", va="top", fontsize=8, color=S.INK_2)

    # 4. map confidence
    ax = axs[1, 0]
    known = k.series("map_confident_pct")
    found = k.series("ore_found_pct")
    ax.plot(h, known, color=S.STATE_COLORS["travel"], label="Mine area known (std < 0.2% TREO)")
    ax.plot(h, found, color=S.STATE_COLORS["dig"], label="Ore cells correctly flagged")
    # end labels: the higher line's label above it (below if there is no room), the lower one beneath
    top, bot = sorted(((known, "area known"), (found, "ore found")), key=lambda p: -p[0][-1])
    room = top[0][-1] <= 95
    close = top[0][-1] - bot[0][-1] < 8
    for (y_, lab), dy in ((top, 6 if room else -12), (bot, -24 if close and not room else -12)):
        ax.annotate(f"{lab} {y_[-1]:.0f}%", (h[-1], y_[-1]), xytext=(-4, dy),
                    textcoords="offset points", ha="right", fontsize=8, color=S.INK)
    ax.set_ylim(0, 105)
    ax.set_title("The fog lifting: map confidence (%)")
    ax.set_xlabel(xlab)
    ax.legend(loc="lower right", bbox_to_anchor=(1.0, 0.08), fontsize=7)

    # 5. grade selectivity
    ax = axs[1, 1]
    labels = ["Everything dug\n(run-of-mine)", "Plant feed\n(after sorting)", "Deposit ore\n(true average)"]
    vals = [summary["run_of_mine_grade_pct"], summary["plant_feed_grade_pct"], summary["deposit_ore_grade_pct"]]
    yy = np.arange(3)[::-1]
    ax.barh(yy, vals, height=0.32, color=S.STATE_COLORS["haul"])
    for yi, v in zip(yy, vals):
        ax.text(v + 0.01, yi, f"{v:.2f}%", va="center", fontsize=8.5, color=S.INK)
    ax.set_yticks(yy, labels, fontsize=7.5)
    ax.set_xlim(0, max(vals) * 1.3)
    ax.grid(axis="y", visible=False)
    ax.set_title(f"Grade (% TREO) · dilution {summary['dilution_pct']:.0f}% waste")

    # 6. energy
    ax = axs[1, 2]
    kg = max(summary["kg_treo_recovered"], 1e-9)
    e_vals = [summary["robot_kwh"] / kg, summary["heat_kwh"] / kg]
    e_labels = ["Robots\n(drive + dig)", "Leach column\n(slurry heating)"]
    if summary.get("tether_kwh"):        # realism step 3: tethered diggers cut on mains power
        e_vals.insert(1, summary["tether_kwh"] / kg)
        e_labels = ["Battery robots\n(drive, haul, probe)", "Tethered diggers\n(cutting rock)", e_labels[1]]
    ey = np.arange(len(e_vals))[::-1]
    ax.barh(ey, e_vals, height=0.32, color=S.STATE_COLORS["charging"])
    for yi, v in zip(ey, e_vals):
        ax.text(v + max(e_vals) * 0.02, yi, f"{v:.1f}", va="center", fontsize=8.5, color=S.INK)
    ax.set_yticks(ey, e_labels, fontsize=7.5)
    ax.set_xlim(0, max(e_vals) * 1.25)
    ax.grid(axis="y", visible=False)
    ax.set_title(f"Energy (kWh per kg TREO) · total {summary['kwh_per_kg_treo']}")
    fig.savefig(path)
    plt.close(fig)


def render_map_preview(sim, path):
    """Static look at the hidden mine before any digging: grade, leachability, starting drift."""
    mine = sim.mine
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.4), dpi=110)
    fig.subplots_adjust(left=0.02, right=0.93, top=0.84, bottom=0.04, wspace=0.18)
    im = axs[0].imshow(mine.grade, cmap=S.ORE_CMAP, norm=GRADE_NORM, interpolation="nearest")
    _map_axes(axs[0], "HIDDEN ORE GRADE", f"% TREO · {len(mine.veins)} narrow veins · seed {sim.cfg.seed}")
    cb = fig.colorbar(im, ax=axs[0], fraction=0.03, pad=0.01)
    cb.ax.tick_params(colors=S.MUTED, labelsize=7)
    im2 = axs[1].imshow(mine.leachability, cmap=LEACH_CMAP, vmin=0, vmax=1, interpolation="nearest")
    _map_axes(axs[1], "HIDDEN LEACHABILITY", "share of metal that will dissolve · dark = carbonate-rich, leaches poorly")
    cb2 = fig.colorbar(im2, ax=axs[1], fraction=0.03, pad=0.01)
    cb2.ax.tick_params(colors=S.MUTED, labelsize=7)
    for ax in axs:
        t = np.where(mine.tunnel, 1.0, np.nan)
        ax.imshow(t, cmap=plt.matplotlib.colors.ListedColormap([S.TUNNEL]), interpolation="nearest")
        ax.annotate("portal + charger", (mine.entrance[1], mine.entrance[0]), xytext=(4, mine.mid + 9),
                    fontsize=7.5, color=S.INK_2, arrowprops=dict(arrowstyle="-", color=S.MUTED, lw=0.8))
    fig.savefig(path)
    plt.close(fig)


def render_feedback(sim, path, confident_std=0.15):
    """The leafcutter loop: hidden leachability vs. what the plant's delayed batch results taught the swarm."""
    cfg, mine, rec = sim.cfg, sim.mine, sim.recovery
    n_results = len(sim.leach.batches) - len(sim.leach.pending)
    fig = plt.figure(figsize=(14, 4.9), dpi=110)
    gs = fig.add_gridspec(1, 5, width_ratios=[1, 1, 0.03, 0.13, 0.70], left=0.015, right=0.975, top=0.80,
                          bottom=0.12, wspace=0.08)
    axs = [fig.add_subplot(gs[0, i]) for i in (0, 1, 2, 4)]
    vmin, vmax = 0.2, 1.0
    fig.text(0.015, 0.94, "THE PLANT TEACHES THE SWARM", fontsize=13, weight="bold", color=S.INK)
    fig.text(0.015, 0.895, f"seed {cfg.seed} · {n_results} batch results, each reported "
             f"{cfg.leach_delay_ticks / 60:.0f} h after the ore reached the leach column · "
             f"the robots' sensors can see grade, never leachability · illustrative parameters",
             fontsize=8.5, color=S.MUTED)

    tun = np.where(mine.tunnel & ~mine.yard, 1.0, np.nan)
    tun_cmap = plt.matplotlib.colors.ListedColormap([S.TUNNEL])

    _map_axes(axs[0], "HIDDEN LEACHABILITY", "share of metal that dissolves · dark = leaches poorly")
    im = axs[0].imshow(mine.leachability, cmap=LEACH_CMAP, vmin=vmin, vmax=vmax, interpolation="nearest")

    _map_axes(axs[1], "WHAT THE PLANT TAUGHT THE SWARM", "second GP, trained only on batch results · fog = no data")
    known = np.clip(1.0 - rec.std / cfg.recovery_signal_std, 0, 1) ** 0.8
    learned = LEACH_CMAP(np.clip((rec.mean - vmin) / (vmax - vmin), 0, 1))[..., :3]
    learned = learned * known[..., None] + S.hex_rgb(S.FOG) * (1 - known[..., None])
    axs[1].imshow(learned, interpolation="nearest")
    rr, cc = np.nonzero(rec.sum_w > 0)
    axs[1].scatter(cc, rr, s=10, c=S.INK, linewidths=0, zorder=4)
    for ax in axs[:2]:
        ax.imshow(tun, cmap=tun_cmap, alpha=0.35, interpolation="nearest", zorder=2)
    axs[1].legend(handles=[Line2D([], [], marker="o", ls="", color=S.INK, markersize=4,
                                  label="where a batch came from"),
                           Line2D([], [], marker="s", ls="", color=S.TUNNEL, alpha=0.6, markersize=6,
                                  label="tunnels dug")],
                  loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=2, fontsize=7.5, handletextpad=0.3)
    cb = fig.colorbar(im, cax=axs[2])
    cb.ax.tick_params(colors=S.MUTED, labelsize=7)

    ax = axs[3]
    mask = (rec.std < confident_std) & ~mine.yard
    x, y = mine.leachability[mask], rec.mean[mask]
    ax.plot([0, 1], [0, 1], color=S.MUTED, lw=1, ls="--", zorder=1)
    ax.scatter(x, y, s=9, color=S.STATE_COLORS["travel"], alpha=0.45, linewidths=0, zorder=2)
    if mask.sum() > 5:
        r = np.corrcoef(x, y)[0, 1]
        mae = np.abs(x - y).mean()
        ax.text(0.04, 0.96, f"correlation r = {r:.2f}\nmean error ±{mae:.2f}\n"
                f"{mask.sum()} cells where the\nlearned map is confident (σ < {confident_std})\n"
                f"dashed line = perfect learning",
                transform=ax.transAxes, va="top", fontsize=8, color=S.INK)
    ax.set_xlim(0.1, 1.0)
    ax.set_ylim(0.1, 1.0)
    ax.set_aspect("equal")
    ax.set_xlabel("hidden leachability (truth)")
    ax.set_ylabel("learned from plant results")
    ax.set_title("Learned vs. hidden leachability", fontsize=10, loc="left")
    fig.savefig(path)
    plt.close(fig)


# ---------------------------------------------------------------- experiment charts
def _mean_range(rows, key, sub=None):
    vals = np.array([(r[key][sub] if sub else r[key]) for r in rows], dtype=float)
    return vals.mean(), vals.min(), vals.max()


def render_what_if(results, path, fleets, bays, seeds):
    fig, axs = plt.subplots(1, 2, figsize=(13, 4.8), dpi=110)
    fig.subplots_adjust(left=0.06, right=0.97, top=0.78, bottom=0.13, wspace=0.22)
    fig.text(0.06, 0.94, "WHAT-IF: FLEET SIZE × CHARGING BAYS", fontsize=14, weight="bold")
    fig.text(0.06, 0.885, f"48-hour runs · line = mean of {len(seeds)} mines (seeds) · band = range across mines",
             fontsize=9, color=S.MUTED)
    series = {1: (S.STATE_COLORS["travel"], "1 charging bay"), 2: (S.STATE_COLORS["dig"], "2 charging bays")}
    # index throughput to the same mine's 8-robot / 1-bay run, so mine-to-mine geology doesn't swamp the comparison
    base = {r["seed"]: r["kg_treo_recovered"] for r in results if r["n_robots"] == 8 and r["n_bays"] == 1}
    for r in results:
        r["throughput_index"] = 100.0 * r["kg_treo_recovered"] / base[r["seed"]]
    for ax, (key, sub, title) in zip(axs, [("throughput_index", None,
                                            "Oxide recovered, indexed (same mine, 8 robots + 1 bay = 100)"),
                                           ("fleet_time_split_pct", "queue", "Fleet time spent queuing at the charger (%)")]):
        if key == "throughput_index":
            ax.axhline(100, color=S.AXIS, linewidth=1)
        for b in bays:
            color, label = series[b]
            stats = [_mean_range([r for r in results if r["n_bays"] == b and r["n_robots"] == n], key, sub)
                     for n in fleets]
            mean = np.array([s[0] for s in stats])
            lo = np.array([s[1] for s in stats])
            hi = np.array([s[2] for s in stats])
            ax.fill_between(fleets, lo, hi, color=color, alpha=0.10, linewidth=0)
            ax.plot(fleets, mean, color=color, label=label)
            ax.scatter(fleets, mean, s=36, color=color, edgecolors=S.SURFACE, linewidths=2, zorder=3)
            ax.annotate(label, (fleets[-1], mean[-1]), xytext=(6, 0), textcoords="offset points",
                        va="center", fontsize=8, color=S.INK)
        ax.set_title(title)
        ax.set_xlabel("robots in the fleet")
        ax.set_xticks(fleets)
        ax.set_xlim(fleets[0] - 0.5, fleets[-1] + 3.2)
        ax.set_ylim(bottom=0)
        ax.legend(loc="upper left", fontsize=7.5)
    fig.savefig(path)
    plt.close(fig)


def render_ablation(results, path, variants, seeds):
    metrics = [("kg_treo_recovered", "Rare-earth oxide recovered (kg / 48 h)", "{:.0f}"),
               ("plant_recovery_pct", "Plant recovery (%)", "{:.0f}%"),
               ("dilution_pct", "Dilution (% of rock dug that is waste)", "{:.0f}%")]
    fig, axs = plt.subplots(1, 3, figsize=(14, 4.4), dpi=110)
    fig.subplots_adjust(left=0.12, right=0.98, top=0.76, bottom=0.1, wspace=0.12)
    fig.text(0.02, 0.94, "WHAT EACH RULE IS WORTH", fontsize=14, weight="bold")
    fig.text(0.02, 0.885, f"same {len(seeds)} mines, same 8-robot fleet, 48 h · bar = mean · dots = individual mines",
             fontsize=9, color=S.MUTED)
    yy = np.arange(len(variants))[::-1]
    for j, (ax, (key, title, fmt)) in enumerate(zip(axs, metrics)):
        means = []
        for y, v in zip(yy, variants):
            vals = np.array([r[key] for r in results if r["variant"] == v], dtype=float)
            means.append(vals.mean())
            ax.barh(y, vals.mean(), height=0.36, color=S.STATE_COLORS["haul"], zorder=2)
            ax.scatter(vals, np.full(vals.size, y), s=12, color=S.INK_2, alpha=0.7, linewidths=0, zorder=3)
        xmax = max(max(r[key] for r in results), 1) * 1.22
        for y, m in zip(yy, means):
            ax.text(xmax * 0.995, y, fmt.format(m), va="center", ha="right", fontsize=8.5, color=S.INK)
        ax.set_xlim(0, xmax)
        ax.set_yticks(yy, variants if j == 0 else [""] * len(variants), fontsize=8.5)
        ax.grid(axis="y", visible=False)
        ax.set_title(title, fontsize=9.5)
    fig.savefig(path)
    plt.close(fig)
