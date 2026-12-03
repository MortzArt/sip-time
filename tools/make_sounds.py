#!/usr/bin/env python3
"""
Synthesizes the Sip Time sounds. Nothing is read from disk, so two runs give identical files.

    src/sounds/sip_ready.snd   a warm rising chime: the drink has cooled down enough to enjoy
    src/sounds/sip_hurry.snd   a brighter ding-ding-ding, twice: drink it now, it's about to go cold
    tools/sounds/*.wav         the same sounds as WAV files, to listen to on a computer (not committed)

A .snd file is what the BUSY Bar plays: raw 16-bit little-endian mono PCM at 44.1 kHz, no header (the firmware's
scripts/audio.py makes the same from an mp3). The level matches the bar's own sounds: peaks near full scale.

    python3 tools/make_sounds.py    (from the app folder; no packages needed)
"""

import math
import random
import struct
import wave
from pathlib import Path

RATE = 44100
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "sounds"
PREVIEW = ROOT / "tools" / "sounds"


def silence(seconds):
    return [0.0] * int(seconds * RATE)


def add(buf, at, part, gain=1.0):
    """Mixes part into buf from `at` seconds on, growing buf if needed."""
    start = int(at * RATE)
    if len(buf) < start + len(part):
        buf.extend([0.0] * (start + len(part) - len(buf)))
    for i, v in enumerate(part):
        buf[start + i] += v * gain
    return buf


def ring(partials, seconds, tremolo=None):
    """Decaying sine partials: (frequency Hz, amplitude, decay time constant s). tremolo: (start Hz, end Hz, depth)."""
    n = int(seconds * RATE)
    out = []
    phase_t = 0.0
    for i in range(n):
        t = i / RATE
        v = sum(a * math.exp(-t / tau) * math.sin(2 * math.pi * f * t) for f, a, tau in partials)
        if tremolo:
            f0, f1, depth = tremolo
            phase_t += 2 * math.pi * (f0 + (f1 - f0) * t / seconds) / RATE
            v *= 1 - depth * (0.5 + 0.5 * math.sin(phase_t))
        # A 2 ms fade-in keeps the start from clicking.
        out.append(v * min(1.0, t / 0.002))
    return out


def click(rng, seconds=0.004, tone=None, tau=0.0015):
    """A short noise burst, optionally tinted by a resonance (Hz)."""
    n = int(seconds * RATE)
    out = []
    for i in range(n):
        t = i / RATE
        v = rng.uniform(-1, 1)
        if tone:
            v = 0.5 * v + math.sin(2 * math.pi * tone * t)
        out.append(v * math.exp(-t / tau))
    return out


def lowpass(buf, amount):
    """One-pole low-pass: amount 0..1, higher keeps more highs."""
    out, y = [], 0.0
    for v in buf:
        y += amount * (v - y)
        out.append(y)
    return out


def finish(buf, peak=0.92, tail=0.01):
    """Normalizes to `peak` of full scale and fades the last `tail` seconds."""
    top = max(abs(v) for v in buf) or 1.0
    n = len(buf)
    fade = int(tail * RATE)
    return [v / top * peak * (min(1.0, (n - 1 - i) / fade) if fade else 1.0) for i, v in enumerate(buf)]


# ------------------------------------------------------------------------------------------------- the sounds

def bell(freq, seconds, tau=0.35):
    """A soft glassy bell: the note, an octave and a twelfth above, fading at different rates."""
    return ring([(freq, 0.7, tau), (freq * 2, 0.25, tau * 0.5), (freq * 3, 0.1, tau * 0.3), (freq * 4.2, 0.04, tau * 0.15)], seconds)


def sip_ready():
    buf = silence(1.2)
    # E5 then A5: a rising fourth, friendly and unhurried.
    add(buf, 0.0, bell(659.3, 0.6), 0.8)
    add(buf, 0.18, bell(880.0, 1.0, tau=0.4), 1.0)
    return finish(buf, peak=0.75, tail=0.08)


def sip_hurry():
    buf = silence(1.3)
    # Ding-ding-ding on E6, twice, the second time a step higher: hard to miss, still pleasant.
    for group, base in ((0.0, 1318.5), (0.62, 1480.0)):
        for i in range(3):
            add(buf, group + i * 0.12, bell(base, 0.4, tau=0.12), 1.0 - i * 0.1)
    return finish(buf, peak=0.9, tail=0.05)


SOUNDS = {"sip_ready": sip_ready, "sip_hurry": sip_hurry}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    PREVIEW.mkdir(parents=True, exist_ok=True)
    for name, make in SOUNDS.items():
        samples = make()
        pcm = b"".join(struct.pack("<h", max(-32767, min(32767, int(v * 32767)))) for v in samples)
        (OUT / f"{name}.snd").write_bytes(pcm)
        with wave.open(str(PREVIEW / f"{name}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm)
        print(f"{name}.snd  {len(samples) / RATE:.2f} s  {len(pcm) // 1024} KiB")


if __name__ == "__main__":
    main()
