"""Local high-score list for challenge mode: a small JSON file, never uploaded anywhere."""
import json
import os
import time
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent / "highscores.json"   # git-ignored
TOP_N = 10


def load(path=DEFAULT_PATH):
    try:
        data = json.loads(Path(path).read_text())
        return [e for e in data if isinstance(e, dict) and "kg" in e]
    except (OSError, ValueError):
        return []


def board(entries, seed, top=TOP_N):
    """Best scores on one challenge mine, highest oxide first (earlier entry wins a tie)."""
    rows = [e for e in entries if e.get("seed") == seed]
    rows.sort(key=lambda e: (-e["kg"], e.get("time", 0)))
    return rows[:top]


def rank_of(entries, seed, kg, top=TOP_N):
    """1-based rank a new score would take on this mine's board, or None if it misses the top N."""
    better = sum(1 for e in board(entries, seed, top) if e["kg"] >= kg)
    return better + 1 if better < top else None


def add(entries, name, seed, kg, waste_t, robots, bays, pheromones, path=DEFAULT_PATH):
    entry = {"name": (name or "???")[:3].upper(), "seed": seed, "kg": round(float(kg), 1),
             "waste_t": round(float(waste_t), 1), "robots": robots, "bays": bays,
             "pheromones": bool(pheromones), "time": time.time()}
    entries = entries + [entry]
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(entries, indent=1) + "\n")
    os.replace(tmp, path)
    return entries, entry
