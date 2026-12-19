"""Synthesize the 3D replay's sound effects and music loop with numpy (all original, no samples).

    venv/bin/python godot/tools/make_audio.py

Writes 16-bit mono WAVs to godot/assets/audio/. Deterministic (fixed seed).
"""
import wave
from pathlib import Path

import numpy as np

SR = 22050
OUT = Path(__file__).resolve().parents[1] / "assets" / "audio"
rng = np.random.default_rng(7)


def write(name, x, peak=0.9):
    x = np.asarray(x, dtype=float)
    x = x / (np.max(np.abs(x)) + 1e-9) * peak
    data = (x * 32767).astype("<i2").tobytes()
    OUT.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data)
    print(f"{name}.wav  {len(x) / SR:.2f} s")


def t_axis(sec):
    return np.arange(int(sec * SR)) / SR


def onepole_lp(x, fc):
    from scipy.signal import lfilter
    a = np.exp(-2 * np.pi * fc / SR)
    return lfilter([1 - a], [1, -a], x)


def fft_band(x, lo, hi):
    """Band-limit noise in the frequency domain (fast, loop-safe for periodic signals)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(X, len(x))


def loop_safe(x, fade=0.05):
    """Crossfade the tail into the head so the loop has no click."""
    n = int(fade * SR)
    head, tail = x[:n].copy(), x[-n:].copy()
    w = np.linspace(0, 1, n)
    x = x[:-n].copy()
    x[:n] = head * w + tail * (1 - w)
    return x


# --- cutter: grinding drum (band noise, amplitude-modulated by the picks) + motor tone, 2 s loop
t = t_axis(2.0 + 0.05)
grind = fft_band(rng.standard_normal(len(t)), 300, 3800)
picks = 0.55 + 0.45 * np.abs(np.sin(2 * np.pi * 9.0 * t)) ** 3
motor = sum(np.sin(2 * np.pi * f * t) / (k + 1) for k, f in enumerate([95, 190, 285, 570]))
write("cutter_loop", loop_safe(grind * picks * 0.8 + motor * 0.35))

# --- probe drill: thinner, higher whine with chatter
t = t_axis(1.5 + 0.05)
whine = np.sin(2 * np.pi * 640 * t + 0.6 * np.sin(2 * np.pi * 7 * t)) * 0.4
chatter = fft_band(rng.standard_normal(len(t)), 1500, 6000) * (0.5 + 0.5 * np.sin(2 * np.pi * 31 * t) ** 2)
write("drill_loop", loop_safe(whine + chatter * 0.6), 0.6)

# --- mine room tone: deep rumble + faint air, 8 s loop
t = t_axis(8.0 + 0.1)
rumble = fft_band(rng.standard_normal(len(t)), 25, 140)
air = fft_band(rng.standard_normal(len(t)), 400, 1800) * 0.08
hum = 0.12 * np.sin(2 * np.pi * 60 * t) + 0.05 * np.sin(2 * np.pi * 120 * t)
write("room_loop", loop_safe(rumble + air + hum, 0.1), 0.7)

# --- rock impacts: short resonant clacks, four variants
for k in range(4):
    t = t_axis(0.22)
    env = np.exp(-t * rng.uniform(28, 45))
    body = sum(np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * rng.uniform(0.3, 1.0)
               for f in rng.uniform(700, 2600, 4))
    click = fft_band(rng.standard_normal(len(t)), 1500, 9000) * np.exp(-t * 120)
    write(f"clack_{k}", (body * 0.6 + click) * env, 0.8)

# --- rock break: crack + low thump + rubble trickle
t = t_axis(1.1)
crack = fft_band(rng.standard_normal(len(t)), 800, 8000) * np.exp(-t * 35)
thump = np.sin(2 * np.pi * (70 - 30 * t) * t) * np.exp(-t * 9)
trickle = np.zeros_like(t)
for _ in range(26):
    i0 = int(rng.uniform(0.05, 0.9) * SR)
    n = int(0.04 * SR)
    seg = fft_band(rng.standard_normal(n), 900, 4000) * np.exp(-np.arange(n) / SR * 90) * rng.uniform(0.1, 0.45)
    trickle[i0:i0 + n] += seg[: len(trickle[i0:i0 + n])]
write("break", crack * 0.9 + thump * 1.0 + trickle)

# --- load: a bucketful of rubble pouring onto steel
t = t_axis(0.9)
pour = fft_band(rng.standard_normal(len(t)), 500, 5000) * np.minimum(1, t * 12) * np.exp(-t * 4)
ring = np.sin(2 * np.pi * 410 * t) * np.exp(-t * 6) * 0.3
write("load", pour + ring, 0.7)

# --- dump: a heavier pour into the hopper
t = t_axis(1.4)
pour = fft_band(rng.standard_normal(len(t)), 250, 3500) * np.minimum(1, t * 6) * np.exp(-t * 2.4)
boom = np.sin(2 * np.pi * 85 * t) * np.exp(-t * 5) * 0.5
write("dump", pour + boom, 0.8)

# --- UI click
t = t_axis(0.06)
write("click", np.sin(2 * np.pi * 1500 * t) * np.exp(-t * 90), 0.5)

# --- leach column bubbling, 4 s loop
t = t_axis(4.0 + 0.05)
x = np.zeros_like(t)
for _ in range(70):
    i0 = int(rng.uniform(0, 3.95) * SR)
    f0 = rng.uniform(300, 900)
    n = int(0.06 * SR)
    tt = np.arange(n) / SR
    seg = np.sin(2 * np.pi * (f0 + 2500 * tt) * tt) * np.exp(-tt * 70) * rng.uniform(0.2, 1.0)
    x[i0:i0 + n] += seg[: len(x[i0:i0 + n])]
write("bubbles_loop", loop_safe(x), 0.5)


# --- music: slow ambient "control room" loop. A minor - F - C - G (vi-IV-I-V in C), pads + pluck arpeggio
def note(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


BPM = 84
beat = 60 / BPM
bars = 16                      # 4 chords x 4 bars ~= 45.7 s
dur = bars * 4 * beat
t = t_axis(dur)
mix = np.zeros_like(t)
chords = [[57, 60, 64, 69], [53, 57, 60, 65], [48, 55, 60, 64], [55, 59, 62, 67]]   # Am F C G (voiced)
bass = [45, 41, 48, 43]
bar_len = 4 * beat
for ci in range(bars):
    ch = chords[(ci // 4) % 4]
    t0 = ci * bar_len
    i0, i1 = int(t0 * SR), int((t0 + bar_len) * SR)
    tt = np.arange(i1 - i0) / SR
    # soft detuned saw pad, slow attack/release inside each bar (overlaps smooth the joins)
    env = np.minimum(1, tt / 1.2) * np.minimum(1, (bar_len - tt) / 0.9 + 0.25)
    pad = np.zeros_like(tt)
    for m in ch:
        for det in (-0.12, 0.0, 0.11):
            f = note(m + det)
            ph = rng.uniform(0, 1)
            saw = 2 * ((f * tt + ph) % 1) - 1
            pad += saw
    mix[i0:i1] += pad * env * 0.05
    # sub bass pulse on beats 1 and 3
    b = note(bass[(ci // 4) % 4] - 12)
    for k in (0, 2):
        j0 = i0 + int(k * beat * SR)
        n = int(1.4 * beat * SR)
        tb = np.arange(min(n, len(mix) - j0)) / SR
        mix[j0:j0 + len(tb)] += np.sin(2 * np.pi * b * tb) * np.exp(-tb * 2.2) * 0.35
    # pluck arpeggio in eighths (a little sequence, like a status display ticking)
    pattern = [0, 2, 1, 3, 2, 1, 3, 2]
    for k, p in enumerate(pattern):
        j0 = i0 + int(k * beat / 2 * SR)
        n = int(0.7 * SR)
        tp = np.arange(min(n, len(mix) - j0)) / SR
        f = note(ch[p] + 12)
        pl = (np.sin(2 * np.pi * f * tp) + 0.3 * np.sin(2 * np.pi * 2 * f * tp)) * np.exp(-tp * 6)
        mix[j0:j0 + len(tp)] += pl * 0.09 * (0.7 + 0.3 * (k % 2 == 0))
# gentle hi-hat-ish air on off-beats
for k in range(int(dur / (beat / 2))):
    if k % 2 == 1:
        j0 = int(k * beat / 2 * SR)
        n = int(0.05 * SR)
        hh = fft_band(rng.standard_normal(n), 6000, 10000) * np.exp(-np.arange(n) / SR * 80)
        mix[j0:j0 + n] += hh[: len(mix[j0:j0 + n])] * 0.05
mix = onepole_lp(mix, 5200)
write("music_loop", mix, 0.8)
