"""Minimalist industrial look: near-black surfaces, amber ore, thin lines, monospace labels.

Robot-state colors are the first six slots of the reference categorical palette
(dark-mode steps, validated order), with neutral gray for idle and red for stranded.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

PAGE = "#0d0d0d"
SURFACE = "#1a1a19"
INK = "#f0efec"
INK_2 = "#c3c2b7"
MUTED = "#898781"
GRID = "#2c2c2a"
AXIS = "#383835"
ROCK = "#20201e"
FOG = "#3a3a37"
TUNNEL = "#9a9a94"
FILL_WASTE = "#45443f"     # waste-rock backfill (grey rubble)
FILL_PASTE = "#625f57"     # cemented paste fill (smooth, pale)
RADIO = "#3987e5"          # beacon radio link with a route to the portal
RADIO_CUT = "#d95926"      # link in an island cut off from the portal
PROBE = "#9ec5f4"          # probe-hole hairlines (step 5), drawn on the "really there" panel
FONT = "DejaVu Sans Mono"

STATE_COLORS = {
    "travel": "#3987e5",
    "dig": "#d95926",
    "haul": "#199e70",
    "charging": "#c98500",
    "queue": "#d55181",
    "blocked": "#0ca30c",
    "idle": "#898781",
}
STATE_LABELS = {
    "travel": "To face", "dig": "Digging", "haul": "Hauling", "charging": "Charging",
    "queue": "Queued at charger", "blocked": "Blocked", "idle": "Idle",
}
# robot state -> display activity
STATE_TO_ACTIVITY = {
    "idle": "idle", "travel": "travel", "dig": "dig", "haul": "haul",
    "to_charge": "charging", "charge": "charging", "queue": "queue", "stranded": "idle",
}

ORE_CMAP = LinearSegmentedColormap.from_list("ore", [ROCK, "#5a3d0a", "#c98500", "#fab219", "#ffe9b0"])
UNC_CMAP = LinearSegmentedColormap.from_list("unc", [ROCK, "#104281", "#3987e5", "#9ec5f4"])
PHER_RGB = np.array([0.98, 0.70, 0.10])


def apply():
    plt.rcParams.update({
        "figure.facecolor": PAGE,
        "axes.facecolor": SURFACE,
        "savefig.facecolor": PAGE,
        "text.color": INK,
        "axes.labelcolor": INK_2,
        "axes.edgecolor": AXIS,
        "axes.titlecolor": INK,
        "axes.titlesize": 10,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.labelsize": 8.5,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.family": FONT,
        "legend.frameon": False,
        "legend.fontsize": 7.5,
        "legend.labelcolor": INK_2,
        "lines.linewidth": 2,
        "lines.solid_capstyle": "round",
    })


def hex_rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])
