#!/usr/bin/env python3
"""Optional procedural micro-SFX (numpy + stdlib wave, no samples). 48 kHz 16-bit mono WAV.

synth_sfx.py --shot shot.json [--captions captions.json] --out clip.wav
Cues: shot["sfx"] = [{"t": 0.3, "type": "pop"}]  or  {"caption": 2, "type": "swipe"} (captions[2].startMs).
Types: pop, paper, swipe, spark. Peak is kept near -12 dBFS to leave room for the voice.
"""
import argparse, json, wave
import numpy as np

SR = 48000


def env(n, attack, decay):
    t = np.arange(n) / SR
    return np.minimum(t / attack, 1.0) * np.exp(-t / decay)


def voice(kind, rng):
    if kind == "pop":
        n = int(.12 * SR); f = np.linspace(520, 180, n)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, .004, .03)
    if kind in ("paper", "swipe"):
        n = int((.30 if kind == "paper" else .22) * SR)
        x = rng.standard_normal(n)
        x = np.diff(x, prepend=0) if kind == "paper" else np.convolve(x, np.ones(12) / 12, "same")
        return x / (np.abs(x).max() or 1) * np.sin(np.pi * np.arange(n) / n) ** 2
    if kind == "spark":
        n = int(.35 * SR); t = np.arange(n) / SR
        return sum(np.sin(2 * np.pi * f * t) for f in (1568, 2093, 2637)) / 3 * env(n, .003, .08)
    raise SystemExit(f"unknown sfx type: {kind}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shot", required=True); ap.add_argument("--captions"); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    shot = json.load(open(a.shot, encoding="utf-8"))
    caps = []
    if a.captions:
        c = json.load(open(a.captions, encoding="utf-8"))
        caps = c if isinstance(c, list) else c.get("captions", [])
    mix = np.zeros(int(round(shot["duration"] * SR)))
    rng = np.random.default_rng(int(shot.get("seed", 53)))
    for n, cue in enumerate(shot.get("sfx", [])):
        if "t" in cue:
            t = cue["t"]
        elif isinstance(cue.get("caption"), int) and 0 <= cue["caption"] < len(caps):
            t = caps[cue["caption"]]["startMs"] / 1000
        else:
            raise SystemExit(f"sfx cue {n}: needs 't', or 'caption' with an index inside --captions ({len(caps)} cues)")
        if not 0 <= t < shot["duration"]:
            raise SystemExit(f"sfx cue {n}: time {t}s is outside the {shot['duration']}s shot")
        v = voice(cue["type"], rng) * float(cue.get("gain", 1.0))
        i = int(round(t * SR))
        mix[i:i + len(v)] += v[:len(mix) - i]
    peak = np.abs(mix).max()
    if peak > 0:
        mix *= min(1.0, 1 / peak) * 10 ** (-12 / 20) * float(shot.get("sfx_volume", 1.0))
    with wave.open(a.out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype("<i2").tobytes())
    print(a.out)


if __name__ == "__main__":
    main()
