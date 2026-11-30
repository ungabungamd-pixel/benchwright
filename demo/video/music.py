"""Self-generated music for the Benchwright videos: no samples, no outside audio, so it is free to use anywhere.

    python demo/video/music.py OUT.wav SECONDS [--bpm 124] [--energy 1.0] [--seed 3] [--hits 4.0,9.5]

A 124 BPM track in A minor (Am, F, C, G) synthesized with numpy: an impact on beat one so the video opens on a hit,
four-on-the-floor kick, snare, hats, a sidechained bass, a pulsing arpeggio, a lead melody from bar 5, and a pad.
--hits adds a whoosh into each listed time (cuts and reveals). The last two seconds resolve and fade out.
"""
from __future__ import annotations

import argparse
import wave

import numpy as np

SR = 44100
CHORDS = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]     # Am F C G (MIDI)
LEAD = [76, 74, 72, 74, 76, 79, 76, 74, 72, 71, 72, 74, 72, 69, 67, 69]  # 16 eighth-note steps per two bars


def hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def env(n: int, a: float, d: float) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-t / max(d, 1e-4))


def saw(f: float, n: int) -> np.ndarray:
    ph = (np.arange(n) * f / SR) % 1.0
    return 2 * ph - 1


def lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):                      # one pole; short buffers only
        acc = (1 - a) * v + a * acc
        y[i] = acc
    return y


def add(buf: np.ndarray, start: float, x: np.ndarray, gain: float = 1.0) -> None:
    i = int(start * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(x))
    buf[i:j] += gain * x[: j - i]


def kick() -> np.ndarray:
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 45 + 110 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)


def snare(rng) -> np.ndarray:
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    return (rng.standard_normal(n) * 0.7 + np.sin(2 * np.pi * 190 * t) * 0.5) * np.exp(-t * 20)


def hat(rng) -> np.ndarray:
    n = int(0.05 * SR)
    x = rng.standard_normal(n)
    x = x - lowpass(x, 6000)                       # keep the top
    return x * np.exp(-np.arange(n) / SR * 90)


def impact(rng) -> np.ndarray:
    n = int(1.6 * SR)
    t = np.arange(n) / SR
    boom = np.sin(2 * np.pi * np.cumsum(38 + 90 * np.exp(-t * 6)) / SR) * np.exp(-t * 2.2)
    noise = rng.standard_normal(n) * np.exp(-t * 3.5)
    return boom * 0.9 + (noise - lowpass(noise, 2500)) * 0.35


def whoosh(rng, dur: float = 0.9) -> np.ndarray:
    n = int(dur * SR)
    x = rng.standard_normal(n)
    t = np.linspace(0, 1, n)
    hp = x - lowpass(x, 800)
    return hp * (t ** 2.5) * 0.5


def chord_stab(notes, dur: float) -> np.ndarray:
    n = int(dur * SR)
    x = sum(saw(hz(m), n) + saw(hz(m) * 1.006, n) for m in notes) / (2 * len(notes))
    return lowpass(x, 2200) * env(n, 0.005, dur * 0.6)


def track(seconds: float, bpm: float = 124, energy: float = 1.0, seed: int = 3, hits=()) -> np.ndarray:
    rng = np.random.default_rng(seed)
    beat = 60.0 / bpm
    bar = 4 * beat
    n = int(seconds * SR)
    out = np.zeros(n)
    side = np.ones(n)                               # sidechain: ducks bass and pad under every kick
    K, S, H = kick(), snare(rng), hat(rng)
    nb = int(np.ceil(seconds / bar))
    add(out, 0.0, impact(rng), 0.9)
    add(out, 0.0, chord_stab(CHORDS[0], 1.2), 0.5)
    for b in range(nb):
        t0 = b * bar
        ch = CHORDS[b % 4]
        # drums
        for k in range(4):
            tk = t0 + k * beat
            add(out, tk, K, 0.95)
            i = int(tk * SR)
            m = int(0.18 * SR)
            if i < n:
                j = min(n, i + m)
                side[i:j] = np.minimum(side[i:j], 0.35 + 0.65 * np.linspace(0, 1, j - i))
            if k in (1, 3) and b >= 1:
                add(out, tk, S, 0.45 * energy)
            for h in (0.5,):
                add(out, tk + h * beat, H, 0.22)
            if energy > 0.8 and b >= 2:
                add(out, tk + 0.25 * beat, H, 0.10)
                add(out, tk + 0.75 * beat, H, 0.10)
        # bass: root on eighths
        root = ch[0] - 24
        seg = lowpass(saw(hz(root), int(beat / 2 * SR)), 420) * env(int(beat / 2 * SR), 0.003, 0.18)
        for e in range(8):
            add(out, t0 + e * beat / 2, seg, 0.55)
        # arpeggio: 16ths through the chord, an octave up
        arp_n = int(beat / 4 * SR)
        for e in range(16):
            m = ch[e % 3] + 12 + (12 if e % 8 == 7 else 0)
            x = (np.sign(np.sin(2 * np.pi * hz(m) * np.arange(arp_n) / SR)) * 0.5 + saw(hz(m), arp_n) * 0.5)
            add(out, t0 + e * beat / 4, lowpass(x, 3000) * env(arp_n, 0.002, 0.07), 0.12 * energy)
        # pad
        pad_n = int(bar * SR)
        pad = sum(np.sin(2 * np.pi * hz(m) * np.arange(pad_n) / SR) for m in ch) / 3
        add(out, t0, pad * np.minimum(1, np.arange(pad_n) / (0.3 * SR)), 0.10)
        # lead from bar 5
        if b >= 4 and energy >= 0.6:
            step = beat / 2
            half = (b % 2) * 8
            for e in range(8):
                m = LEAD[half + e]
                ln = int(step * 0.95 * SR)
                x = saw(hz(m), ln) * 0.6 + np.sin(2 * np.pi * hz(m) * np.arange(ln) / SR) * 0.4
                add(out, t0 + e * step, lowpass(x, 2600) * env(ln, 0.01, 0.35), 0.16)
    # sidechain the whole bed, then put the kicks back on top
    out *= side
    for h in hits:
        if 0.5 < h < seconds:
            w = whoosh(rng)
            add(out, h - len(w) / SR, w, 0.6)
    # ending: last hit and fade
    end = max(0.0, seconds - 2.2)
    add(out, end, chord_stab(CHORDS[0], 2.0), 0.5)
    add(out, end, impact(rng), 0.6)
    fade = np.ones(n)
    k = int(2.0 * SR)
    fade[-k:] = np.linspace(1, 0, k) ** 1.5
    out *= fade
    out /= max(1e-9, np.max(np.abs(out))) / 0.89
    return out


def write(path: str, x: np.ndarray) -> None:
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    stereo = np.repeat(pcm[:, None], 2, axis=1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(stereo.tobytes())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("seconds", type=float)
    ap.add_argument("--bpm", type=float, default=124)
    ap.add_argument("--energy", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--hits", default="", help="comma-separated times for a whoosh into a cut")
    a = ap.parse_args()
    hits = [float(h) for h in a.hits.split(",") if h.strip()]
    write(a.out, track(a.seconds, a.bpm, a.energy, a.seed, hits))
    print(f"wrote {a.out} ({a.seconds:.1f} s, {a.bpm:g} BPM)")
