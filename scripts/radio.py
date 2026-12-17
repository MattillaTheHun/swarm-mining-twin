"""Step 6 of the realism pass: beacons as a radio network that follows the tunnels.

Compares four setups on several mines, in parallel:
- classic:  the old rule (straight-line ranges, straight through rock)
- tunnel:   link budget along drifts, beacons dropped "before you lose it" (the realistic default)
- degraded: 10 dB less budget and wetter rock (twice the loss per metre)
- sparse:   beacons only every 10 m (the spacing radio alone would need) instead of every 3 m
- tunnel_old_smell: tunnel radio, but pheromone smell computed the old way (a test of what drives
  any change in output)

classic, tunnel and tunnel_old_smell run on 20 mines; degraded and sparse on the first 9.

    venv/bin/python scripts/radio.py                       # 7 days, ~25 min on 10 cores
    venv/bin/python scripts/radio.py --days 2 --seeds 42 1
    venv/bin/python scripts/radio.py --replot

Writes runs/radio.png and runs/radio.json (git-ignored). Illustrative model.
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

SETUPS = {   # name: (label, overrides of the realistic preset)
    "classic": ("Old rule: straight-line ranges through rock", dict(radio="classic")),
    "tunnel": ("Radio along the tunnels (default)", dict()),
    "degraded": ("Weaker radio: -10 dB budget, wet rock", dict(radio_budget_db=65.0, radio_rock_db_m=60.0)),
    "sparse": ("Beacons every 10 m instead of 3 m", dict(beacon_spacing=20.0)),
    "tunnel_old_smell": ("Radio along the tunnels, old smell rule", dict()),
}
SEEDS = [42, 1, 2, 3, 4, 5, 6, 7, 8] + list(range(9, 20))
FEW = {"degraded", "sparse"}       # these run on the first 9 mines only


def _old_smell(self, tick):
    """The classic smell: any beacon within read range in a straight line, through rock."""
    s = self.current(tick)
    d = np.hypot(self._cells[:, None, 0] - self.pos[None, :, 0], self._cells[:, None, 1] - self.pos[None, :, 1])
    return np.where(d <= self.cfg.beacon_range, s[None, :], 0.0).max(1).reshape(self.shape)
EVERY = 360        # ticks between time-series samples (6 h)
SNAP_TICK = 2880   # seed-42 network snapshot (48 h)


def _physical_check(sim):
    """For the old rule: which of its links would a real radio carry? (judged with the default budget)"""
    from sim.config import SimConfig
    from sim.radio import Radio
    radio = Radio(SimConfig.realistic(), sim.mine)
    b = sim.beacons
    pos = b.pos.astype(np.int64)
    if len(pos) < 2:
        return dict(old_links=0, old_links_dead=0, route_pct=100.0, contact_pct=100.0), None
    d = np.hypot(pos[:, None, 0] - pos[None, :, 0], pos[:, None, 1] - pos[None, :, 1])
    i, j = np.nonzero(np.triu((d > 0) & (d <= 1.5 * sim.cfg.beacon_spacing), 1))
    alive = radio.linked(pos[i], pos[j]) if len(i) else np.zeros(0, dtype=bool)
    nodes = np.vstack([np.asarray(sim.mine.entrance)[None, :], pos])
    label, links = radio.components(nodes)
    ok = label == label[0]
    contact = [sim.mine.is_yard(r.pos) or radio.hears_any(r.pos, nodes[ok]) for r in sim.robots]
    return (dict(old_links=int(len(i)), old_links_dead=int((~alive).sum()),
                 route_pct=100.0 * ok[1:].mean(), contact_pct=100.0 * np.mean(contact)),
            dict(pairs=np.stack([i, j], 1), alive=alive))


def one(args):
    seed, name, ticks = args
    from sim.config import KIND_WORLD, SimConfig
    from sim.simulation import Simulation
    sim = Simulation(SimConfig.realistic(seed=seed, ticks=ticks, **{**KIND_WORLD, **SETUPS[name][1]}),
                     record_frames=False)
    if name == "tunnel_old_smell":
        import types
        sim.beacons._field_tunnel = types.MethodType(_old_smell, sim.beacons)
    series = {"hours": [], "contact_pct": [], "beacons": []}
    phys = []
    snap = None
    while sim.tick < ticks:
        sim.step()
        if sim.mesh is None and sim.tick % sim.cfg.radio_mesh_every == 0:
            phys.append(_physical_check(sim)[0])
        if sim.tick % EVERY == 0:
            series["hours"].append(sim.tick / 60)
            series["beacons"].append(len(sim.beacons))
            if sim.mesh is not None:
                m = sim.mesh
                series["contact_pct"].append(100.0 * m.robot_connected / max(m.robot_samples, 1))
            else:
                series["contact_pct"].append(float(np.mean([p["contact_pct"] for p in phys])) if phys else 100.0)
        if seed == 42 and name in ("tunnel", "classic") and sim.tick == min(SNAP_TICK, ticks):
            m = sim.mine
            snap = dict(tick=sim.tick, tunnel=m.tunnel.copy(), fill=m.fill_state.copy(), yard=m.yard.copy(),
                        beacons=sim.beacons.pos.copy(), robots=np.array([r.pos for r in sim.robots]))
            if sim.mesh is not None:
                sim.beacons.update_routes()
                snap.update(route=sim.beacons.route.copy(), links=sim.beacons.links.copy(),
                            entrance=np.array(m.entrance))
            else:
                _, extra = _physical_check(sim)
                snap.update(old_pairs=extra["pairs"] if extra else np.zeros((0, 2), int),
                            old_alive=extra["alive"] if extra else np.zeros(0, bool))
    summary = sim.kpi.summary(sim)
    if phys:   # what the old rule's network would really have delivered
        summary["comms_if_physical"] = {
            "beacons_now": len(sim.beacons),
            "old_links_through_rock_pct": round(100.0 * sum(p["old_links_dead"] for p in phys)
                                                / max(sum(p["old_links"] for p in phys), 1), 1),
            "beacons_with_route_pct": round(float(np.mean([p["route_pct"] for p in phys])), 1),
            "robot_time_in_contact_pct": round(float(np.mean([p["contact_pct"] for p in phys])), 1),
        }
    return dict(seed=seed, name=name, summary=summary, series=series, snap=snap)


def _comms(r):
    s = r["summary"]
    return s.get("comms") or s.get("comms_if_physical")


def figure(res, path, days):
    from viz import style as S
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.colors import ListedColormap
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    S.apply()
    by = {(r["seed"], r["name"]): r for r in res}
    seeds = sorted({r["seed"] for r in res})
    BLUE, ORANGE, RED, GREY = "#3987e5", "#d95926", "#e5484d", "#898781"
    fig = plt.figure(figsize=(13.2, 8.6), dpi=110)
    fig.text(0.015, 0.965, "BEACONS AS A RADIO NETWORK: RADIO FOLLOWS THE TUNNELS, NOT THE MAP", fontsize=13,
             weight="bold", color=S.INK)
    fig.text(0.015, 0.937, f"realistic preset, step 6 · {len(seeds)} mines · {days:g} days · BLE link budget "
             "75 dB: 1.5 dB per metre of drift, 30 dB per metre of rock · illustrative estimates",
             fontsize=8.5, color=S.MUTED)
    gs = fig.add_gridspec(2, 3, left=0.085, right=0.975, top=0.86, bottom=0.08, hspace=0.45, wspace=0.42)
    cmap = ListedColormap([S.ROCK, "#34342f", "#6e6e68"])     # rock, fill, open tunnel
    snaps = [r["snap"] for r in res if r.get("snap") is not None]
    opened = np.any([sn["tunnel"] | (sn["fill"] > 0) for sn in snaps], 0) if snaps else None

    def base(ax, sn, title, sub):
        img = np.where(sn["fill"] > 0, 1, 0)
        img = np.where(sn["tunnel"], 2, img)
        ax.imshow(img, cmap=cmap, vmin=0, vmax=2, interpolation="nearest")
        ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.set_title(title, loc="left", fontsize=10, pad=20)
        ax.text(0, 1.03, sub, transform=ax.transAxes, fontsize=7.5, color=S.MUTED)
        cols = np.flatnonzero(opened.any(0))
        rows = np.flatnonzero(opened.any(1))
        ax.set_xlim(-0.5, cols.max() + 3.5)
        ax.set_ylim(min(rows.max() + 3.5, opened.shape[0] - 0.5), max(rows.min() - 3.5, -0.5))

    # --- the tunnel network, seed 42
    rt = by.get((42, "tunnel"))
    if rt and rt["snap"] is not None:
        sn = rt["snap"]
        ax = fig.add_subplot(gs[0, 0])
        base(ax, sn, "RADIO ALONG THE TUNNELS", f"seed 42 after {sn['tick'] // 60} h · lines = working radio links")
        nodes = np.vstack([sn["entrance"][None, :], sn["beacons"]])
        segs = [[(nodes[i, 1], nodes[i, 0]), (nodes[j, 1], nodes[j, 0])] for i, j in sn["links"]]
        ax.add_collection(LineCollection(segs, colors=BLUE, linewidths=0.8, alpha=0.75))
        ok = sn["route"]
        ax.scatter(sn["beacons"][ok, 1], sn["beacons"][ok, 0], s=22, color=BLUE, edgecolor=S.SURFACE, zorder=3)
        ax.scatter(sn["beacons"][~ok, 1], sn["beacons"][~ok, 0], s=22, color=ORANGE, edgecolor=S.SURFACE, zorder=3)
        ax.scatter([sn["entrance"][1]], [sn["entrance"][0]], marker="s", s=40, color=S.INK, zorder=4)
        ax.scatter(sn["robots"][:, 1], sn["robots"][:, 0], marker="^", s=18, color="#fab219", zorder=4)
        ax.legend(handles=[Line2D([], [], marker="o", ls="", color=BLUE, label="beacon, route to portal"),
                           Line2D([], [], marker="o", ls="", color=ORANGE, label="beacon, cut off"),
                           Line2D([], [], marker="s", ls="", color=S.INK, label="portal radio"),
                           Line2D([], [], marker="^", ls="", color="#fab219", label="robot"),
                           Patch(color="#6e6e68", label="open drift"), Patch(color="#34342f", label="backfill")],
                  loc="upper left", fontsize=6.5, framealpha=0.85)
    # --- the old rule's links, judged physically, seed 42
    rc = by.get((42, "classic"))
    if rc and rc["snap"] is not None:
        sn = rc["snap"]
        ax = fig.add_subplot(gs[0, 1])
        base(ax, sn, "THE OLD RULE, JUDGED BY RADIO", f"seed 42 after {sn['tick'] // 60} h · its gossip links (≤ 4.5 m)")
        b = sn["beacons"]
        for alive, col, lw in ((True, GREY, 0.8), (False, RED, 1.3)):
            sel = sn["old_pairs"][sn["old_alive"] == alive]
            segs = [[(b[i, 1], b[i, 0]), (b[j, 1], b[j, 0])] for i, j in sel]
            ax.add_collection(LineCollection(segs, colors=col, linewidths=lw, alpha=0.9))
        ax.scatter(b[:, 1], b[:, 0], s=22, color=GREY, edgecolor=S.SURFACE, zorder=3)
        ax.scatter(sn["robots"][:, 1], sn["robots"][:, 0], marker="^", s=18, color="#fab219", zorder=4)
        ax.legend(handles=[Line2D([], [], color=GREY, label="radio would carry it"),
                           Line2D([], [], color=RED, lw=1.5, label="goes through rock: no signal")],
                  loc="lower right", fontsize=6.5, framealpha=0.85)
    # --- link budget explainer
    ax = fig.add_subplot(gs[0, 2])
    x = np.linspace(0, 20, 200)
    base_loss = 50 + 1.5 * np.maximum(x - 1, 0)
    for off, lab, col in ((0, "clear drift", BLUE), (15, "0.5 m of rock in the way", ORANGE),
                          (30, "1 m of rock in the way", RED)):
        ax.plot(x, base_loss + off, color=col, linewidth=2, label=lab)
    ax.axhline(75, color=S.INK, linewidth=1)
    ax.text(19.8, 75.8, "budget 75 dB", ha="right", fontsize=7, color=S.INK)
    ax.axhline(65, color=S.MUTED, linewidth=1, linestyle=(0, (3, 3)))
    ax.text(19.8, 62.6, "weaker radio 65 dB", ha="right", fontsize=7, color=S.MUTED)
    ax.set_xlim(0, 20); ax.set_ylim(45, 100)
    ax.set_xlabel("distance between radios, m"); ax.set_ylabel("path loss, dB")
    ax.set_title("THE LINK BUDGET", loc="left", fontsize=10, pad=20)
    ax.text(0, 1.035, "a link works below the budget line",
            transform=ax.transAxes, fontsize=7.5, color=S.MUTED)
    ax.legend(loc="lower right", fontsize=7)

    rows = [("classic", "Old rule,\njudged by radio", GREY), ("tunnel", "Along tunnels\n(default)", BLUE),
            ("degraded", "Weaker radio,\nwet rock", ORANGE), ("sparse", "Beacons every\n10 m", "#199e70")]
    rows = [r for r in rows if any((s, r[0]) in by for s in seeds)]
    rng = np.random.default_rng(0)

    def dots(ax, f, xmax, fmt, xticks, xlabels):
        for i, (n, lab, col) in enumerate(rows):
            vals = np.array([f(by[(s, n)]) for s in seeds if (s, n) in by], dtype=float)
            ax.scatter(vals, i + rng.uniform(-0.13, 0.13, len(vals)), s=36, color=col, edgecolor=S.SURFACE,
                       linewidth=1.5, zorder=3)
            med = np.median(vals)
            ax.plot([med, med], [i - 0.28, i + 0.28], color=S.INK, linewidth=2, zorder=4)
            ax.text(xmax * 1.02, i, fmt(med), fontsize=7.5, color=S.INK_2, va="center")
        ax.set_yticks(range(len(rows))); ax.set_yticklabels([lab for _, lab, _ in rows], fontsize=7.5, color=S.INK_2)
        ax.set_ylim(len(rows) - 0.45, -0.55); ax.set_xlim(0, xmax * 1.2); ax.grid(axis="y", visible=False)
        ax.set_xticks(xticks); ax.set_xticklabels(xlabels)

    ax = fig.add_subplot(gs[1, 0])
    dots(ax, lambda r: _comms(r)["robot_time_in_contact_pct"], 100, lambda v: f"{v:.0f}%",
         [0, 25, 50, 75, 100], ["0", "25", "50", "75", "100%"])
    ax.set_title("ROBOTS IN CONTACT WITH THE PORTAL", loc="left", fontsize=10, pad=20)
    ax.text(0, 1.035, "share of time, via beacons · dot = a mine, bar = median", transform=ax.transAxes,
            fontsize=7.5, color=S.MUTED)
    ax = fig.add_subplot(gs[1, 1])
    bmax = float(np.ceil(max(_comms(r)["beacons_now"] for r in res) / 20) * 20)
    dots(ax, lambda r: _comms(r)["beacons_now"], bmax, lambda v: f"{v:.0f}",
         np.linspace(0, bmax, 5), [f"{v:.0f}" for v in np.linspace(0, bmax, 5)])
    ax.set_title("BEACONS IN THE MINE", loc="left", fontsize=10, pad=20)
    ax.text(0, 1.035, f"after {days:g} days · each is a small BLE tag (months-to-years battery)",
            transform=ax.transAxes, fontsize=7.5, color=S.MUTED)
    # --- does the radio rule change the mining? paired: each mine against itself under the old rule
    ax = fig.add_subplot(gs[1, 2])
    kg = {(r["seed"], r["name"]): r["summary"]["kg_treo_recovered"] for r in res}
    prows = [("tunnel", "Along tunnels\n(default)", BLUE), ("tunnel_old_smell", "Along tunnels,\nold smell rule", "#9ec5f4"),
             ("degraded", "Weaker radio,\nwet rock", ORANGE), ("sparse", "Beacons every\n10 m", "#199e70")]
    prows = [p for p in prows if any(n == p[0] for _, n in kg)]
    for i, (n, lab, col) in enumerate(prows):
        ss = sorted(sd for sd, nn in kg if nn == n and (sd, "classic") in kg and kg[(sd, "classic")] > 0)
        ch = np.array([100.0 * (kg[(sd, n)] / kg[(sd, "classic")] - 1) for sd in ss])
        ax.scatter(np.clip(ch, -60, 60), i + rng.uniform(-0.13, 0.13, len(ch)), s=30, color=col,
                   edgecolor=S.SURFACE, linewidth=1.2, zorder=3)
        med = np.median(ch)
        ax.plot([med, med], [i - 0.28, i + 0.28], color=S.INK, linewidth=2, zorder=4)
        tot = 100.0 * (sum(kg[(sd, n)] for sd in ss) / sum(kg[(sd, "classic")] for sd in ss) - 1)
        pct = lambda v: "0%" if abs(v) < 0.5 else f"{v:+.0f}%"  # noqa: E731
        ax.text(63, i, f"median {pct(med)}\ntotal {pct(tot)}\n{len(ss)} mines", fontsize=6.5, color=S.INK_2, va="center")
    ax.axvline(0, color=S.MUTED, linewidth=1)
    ax.set_yticks(range(len(prows))); ax.set_yticklabels([lab for _, lab, _ in prows], fontsize=7.5, color=S.INK_2)
    ax.set_ylim(len(prows) - 0.45, -0.55); ax.set_xlim(-62, 92); ax.grid(axis="y", visible=False)
    ax.set_xticks([-50, -25, 0, 25, 50]); ax.set_xticklabels(["-50", "-25", "0", "+25", "+50%"])
    ax.set_title("OXIDE VS THE OLD RULE", loc="left", fontsize=10, pad=20)
    ax.text(0, 1.035, "% change at 7 days · dot = a mine (axis cut at ±60%)", transform=ax.transAxes,
            fontsize=7.5, color=S.MUTED)
    fig.savefig(path, facecolor=S.PAGE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=7.0)
    ap.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    ap.add_argument("--setups", nargs="+", default=list(SETUPS))
    ap.add_argument("--replot", action="store_true", help="redraw from runs/radio.json (reruns only the snapshots)")
    a = ap.parse_args()
    out = ROOT / "runs"
    if a.replot:
        res = json.loads((out / "radio.json").read_text())
        days = res[0]["summary"]["run_hours"] / 24
        for r in res:
            r["snap"] = None
            if r["seed"] == 42 and r["name"] in ("tunnel", "classic"):
                r["snap"] = one((42, r["name"], SNAP_TICK))["snap"]
        figure(res, out / "radio.png", days)
        return
    ticks = int(a.days * 1440)
    jobs = [(s, n, ticks) for s in a.seeds for n in a.setups if not (n in FEW and s not in a.seeds[:9])]
    with ProcessPoolExecutor(max_workers=10) as ex:
        res = list(ex.map(one, jobs))
    out.mkdir(exist_ok=True)
    (out / "radio.json").write_text(json.dumps(
        [{k: r[k] for k in ("seed", "name", "summary", "series")} for r in res], indent=1, default=float))
    figure(res, out / "radio.png", a.days)
    for n in a.setups:
        rs = [r for r in res if r["name"] == n]
        med = lambda f: float(np.median([f(r) for r in rs]))  # noqa: E731
        c = lambda r: _comms(r)  # noqa: E731
        line = (f"{n:9s} oxide {med(lambda r: r['summary']['kg_treo_recovered']):6.0f} kg  "
                f"ore mined {med(lambda r: r['summary']['ore_cells_mined_pct']):5.1f}%  "
                f"contact {med(lambda r: c(r)['robot_time_in_contact_pct']):5.1f}%  "
                f"routed {med(lambda r: c(r)['beacons_with_route_pct']):5.1f}%  "
                f"beacons {med(lambda r: c(r)['beacons_now']):4.0f}")
        if "longest_blackout_min" in c(rs[0]):
            line += (f"  longest blackout {med(lambda r: c(r)['longest_blackout_min']):4.0f} min"
                     f"  (worst {max(c(r)['longest_blackout_min'] for r in rs)})"
                     f"  lost to fill {med(lambda r: c(r)['beacons_lost_to_fill']):3.0f}")
        else:
            line += f"  old links through rock {med(lambda r: c(r)['old_links_through_rock_pct']):4.1f}%"
        print(line)


if __name__ == "__main__":
    main()
