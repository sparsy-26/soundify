"""Soundify Originals : effets procéduraux maison, publiés en CC0 par le projet.

Tout est synthétisé à partir de zéro (oscillateurs, bruit, enveloppes), déterministe par graine :
la « preuve de licence » d'un son est le nom du générateur, ses paramètres et la version du code.
Aucune voix réelle imitée, aucune mélodie protégée recopiée.
"""
from __future__ import annotations

import hashlib
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

SR = 44100


# ---------------------------------------------------------------- primitives
def t_axis(dur: float) -> np.ndarray:
    return np.arange(int(SR * dur)) / SR


def osc(freq, dur: float, shape: str = "sine", rng: np.random.Generator | None = None) -> np.ndarray:
    """Oscillateur à fréquence variable (freq = scalaire ou tableau de même longueur)."""
    n = int(SR * dur)
    f = np.broadcast_to(np.asarray(freq, dtype=np.float64), (n,))
    phase = np.cumsum(f) / SR
    frac = phase % 1.0
    if shape == "sine":
        return np.sin(2 * np.pi * phase)
    if shape == "square":
        return np.where(frac < 0.5, 1.0, -1.0)
    if shape == "pulse25":
        return np.where(frac < 0.25, 1.0, -1.0)
    if shape == "saw":
        return 2 * frac - 1
    if shape == "tri":
        return 2 * np.abs(2 * frac - 1) - 1
    if shape == "noise":
        rng = rng or np.random.default_rng(0)
        return rng.uniform(-1, 1, n)
    raise ValueError(shape)


def env(n: int, a: float = 0.005, d: float = 0.1, s: float = 0.7, r: float = 0.1) -> np.ndarray:
    a_n, d_n, r_n = int(a * SR), int(d * SR), int(r * SR)
    s_n = max(0, n - a_n - d_n - r_n)
    e = np.concatenate([np.linspace(0, 1, a_n, endpoint=False), np.linspace(1, s, d_n, endpoint=False),
                        np.full(s_n, s), np.linspace(s, 0, r_n)])
    return np.pad(e, (0, max(0, n - e.size)))[:n]


def decay(n: int, tau: float) -> np.ndarray:
    return np.exp(-np.arange(n) / (SR * tau))


def lowpass(x: np.ndarray, cutoff) -> np.ndarray:
    """Passe-bas à un pôle (cutoff scalaire ou tableau)."""
    c = np.broadcast_to(np.asarray(cutoff, dtype=np.float64), x.shape)
    alpha = 1 - np.exp(-2 * np.pi * c / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(x.size):
        acc += alpha[i] * (x[i] - acc)
        y[i] = acc
    return y


def highpass(x: np.ndarray, cutoff) -> np.ndarray:
    return x - lowpass(x, cutoff)


def glide(f0: float, f1: float, dur: float, curve: float = 1.0) -> np.ndarray:
    u = np.linspace(0, 1, int(SR * dur)) ** curve
    return f0 * (f1 / f0) ** u


def silence(dur: float) -> np.ndarray:
    return np.zeros(int(SR * dur))


def cat(*parts) -> np.ndarray:
    return np.concatenate(parts)


def mix(*parts) -> np.ndarray:
    n = max(p.size for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[:p.size] += p
    return out


def note(freq: float, dur: float, shape="square", a=0.005, d=0.05, s=0.6, r=0.05, vib=0.0, vib_rate=6.0):
    t = t_axis(dur)
    f = freq * (1 + vib * np.sin(2 * np.pi * vib_rate * t))
    return osc(f, dur, shape) * env(t.size, a, d, s, r)


def midi(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


# ---------------------------------------------------------------- générateurs
def g_coin(rng):
    base = rng.uniform(900, 1400)
    jump = rng.choice([4 / 3, 3 / 2, 2.0])
    shape = rng.choice(["square", "pulse25"])
    return cat(note(base, 0.06, shape, s=0.8, r=0.01), note(base * jump, rng.uniform(0.18, 0.3), shape, d=0.15, s=0.3, r=0.1))


def g_jump(rng):
    d = rng.uniform(0.18, 0.32)
    f = glide(rng.uniform(180, 300), rng.uniform(600, 1000), d, 0.6)
    return osc(f, d, rng.choice(["square", "pulse25"])) * env(f.size, 0.002, 0.05, 0.6, 0.08)


def g_powerup(rng):
    steps = int(rng.integers(5, 9))
    root = rng.uniform(55, 64)
    seq = [note(midi(root + i * rng.choice([2, 3, 4])), 0.055, "square", s=0.8, r=0.01) for i in range(steps)]
    return cat(*seq, note(midi(root + steps * 3), 0.2, "square", d=0.1, s=0.4, r=0.1, vib=0.01))


def g_laser(rng):
    d = rng.uniform(0.15, 0.35)
    f = glide(rng.uniform(1500, 2600), rng.uniform(120, 300), d, 0.5)
    return osc(f, d, rng.choice(["saw", "square"])) * env(f.size, 0.001, 0.05, 0.5, 0.1)


def g_explosion(rng):
    d = rng.uniform(0.7, 1.4)
    n = osc(0, d, "noise", rng)
    cut = glide(rng.uniform(2500, 5000), 80, d, 0.4)
    boom = osc(glide(90, 30, d, 0.5), d, "sine") * decay(int(SR * d), 0.25)
    return (lowpass(n, cut) * 1.8 + boom) * decay(int(SR * d), d / 3.5)


def g_hurt(rng):
    d = rng.uniform(0.15, 0.3)
    f = glide(rng.uniform(400, 700), rng.uniform(80, 150), d)
    x = osc(f, d, "square") * 0.6 + osc(0, d, "noise", rng) * 0.4
    return x * env(f.size, 0.001, 0.05, 0.5, 0.08)


def g_blip(rng):
    return note(rng.uniform(500, 1600), max(0.06, rng.uniform(0.04, 0.09)), rng.choice(["square", "sine", "tri"]), s=0.7, r=0.02)


def g_select(rng):
    f = rng.uniform(700, 1200)
    return cat(note(f, 0.05, "pulse25"), silence(0.02), note(f * 1.5, 0.08, "pulse25", r=0.04))


def g_sad_trombone(rng):
    root = rng.uniform(56, 60)
    shape_d = 0.32
    notes = [root, root - 1, root - 2]
    parts = [lowpass(note(midi(m), shape_d, "saw", a=0.03, d=0.05, s=0.8, r=0.06, vib=0.004), 1800) for m in notes]
    last = lowpass(note(midi(root - 3), 1.2, "saw", a=0.03, d=0.1, s=0.8, r=0.3, vib=0.018, vib_rate=5.5), 1600)
    return cat(*parts, last)


def g_airhorn(rng):
    base = rng.uniform(420, 500)
    blast = lambda d: sum(osc(base * k * (1 + rng.uniform(-0.004, 0.004)), d, "saw") for k in (1, 1.25, 1.5)) \
        * env(int(SR * d), 0.01, 0.05, 0.9, 0.05)
    patterns = [[0.18, 0.18, 0.7], [0.12, 0.12, 0.12, 0.6], [0.9]]
    pattern = patterns[int(rng.integers(len(patterns)))]
    parts = []
    for d in pattern:
        parts += [lowpass(blast(d), 4000), silence(0.06)]
    return cat(*parts)


def _tom(f0, d=0.18, rng=None):
    n = int(SR * d)
    return osc(glide(f0, f0 * 0.6, d), d, "sine") * decay(n, 0.06)


def _cymbal(d, rng):
    n = osc(0, d, "noise", rng)
    return highpass(n, 6000) * decay(int(SR * d), d / 4) * 0.9


def g_rimshot(rng):
    f = rng.uniform(160, 220)
    return cat(_tom(f), silence(0.05), _tom(f * 0.8), silence(0.04), mix(_cymbal(1.2, rng), _tom(f * 0.7, 0.12)))


def g_crickets(rng):
    out = []
    for _ in range(int(rng.integers(3, 6))):
        chirp = []
        for _ in range(int(rng.integers(3, 5))):
            chirp += [note(rng.uniform(4200, 4800), 0.025, "sine", a=0.003, d=0.01, s=0.7, r=0.008), silence(0.015)]
        out += chirp + [silence(rng.uniform(0.25, 0.5))]
    return cat(*out) * 0.7


def g_boing(rng):
    d = rng.uniform(0.6, 1.0)
    t = t_axis(d)
    f = glide(rng.uniform(250, 400), rng.uniform(80, 130), d, 0.7) * (1 + 0.25 * np.sin(2 * np.pi * rng.uniform(9, 14) * t) * np.exp(-t * 3))
    return osc(f, d, "sine") * decay(t.size, d / 3)


def g_ding(rng):
    f = rng.uniform(880, 1500)
    d = 1.4
    partials = [(1, 1), (2.76, 0.5), (5.4, 0.25), (8.9, 0.12)]
    return sum(osc(f * p, d, "sine") * a * decay(int(SR * d), 0.6 / p ** 0.5) for p, a in partials)


def g_buzzer(rng):
    d = rng.uniform(0.6, 1.0)
    f = rng.uniform(100, 150)
    x = osc(f, d, "saw") + osc(f * 1.01, d, "square")
    return lowpass(x, 2200) * env(int(SR * d), 0.01, 0.05, 0.9, 0.05)


def g_correct(rng):
    f = rng.uniform(700, 1000)
    return cat(note(f, 0.12, "sine", d=0.1, s=0.5, r=0.05), note(f * 1.26, 0.12, "sine", d=0.1, s=0.5, r=0.05),
               note(f * 1.5, 0.35, "sine", d=0.2, s=0.4, r=0.15))


def g_tada(rng):
    root = rng.uniform(60, 67)
    brass = lambda m, d: lowpass(note(midi(m), d, "saw", a=0.02, d=0.05, s=0.8, r=0.05), 3000)
    chord = mix(*(note(midi(root + k), 0.9, "saw", a=0.02, d=0.2, s=0.6, r=0.4, vib=0.006) for k in (0, 4, 7, 12)))
    return cat(brass(root + 7, 0.12), silence(0.03), brass(root + 7, 0.12), silence(0.03), lowpass(chord, 3200))


def g_slide_up(rng):
    d = rng.uniform(0.7, 1.1)
    t = t_axis(d)
    f = glide(rng.uniform(400, 600), rng.uniform(1600, 2400), d, 1.3) * (1 + 0.01 * np.sin(2 * np.pi * 6 * t))
    return osc(f, d, "sine") * env(t.size, 0.05, 0.1, 0.8, 0.1)


def g_slide_down(rng):
    return g_slide_up(rng)[::-1].copy()


def g_whoosh(rng):
    d = rng.uniform(0.5, 0.9)
    n = osc(0, d, "noise", rng)
    t = np.linspace(0, 1, n.size)
    cut = 300 + 3500 * np.sin(np.pi * t) ** 2
    return lowpass(n, cut) * np.sin(np.pi * t) ** 1.5 * 2.5


def g_countdown(rng):
    f = rng.uniform(800, 1000)
    parts = []
    for _ in range(3):
        parts += [note(f, 0.15, "sine", s=0.9, r=0.02), silence(0.85)]
    return cat(*parts, note(f * 2, 0.8, "sine", s=0.9, r=0.1))


def g_alarm(rng):
    d = 1.6
    t = t_axis(d)
    f = rng.uniform(600, 800) + 250 * np.sign(np.sin(2 * np.pi * rng.uniform(3, 5) * t))
    return lowpass(osc(f, d, "square"), 3500) * env(t.size, 0.01, 0.1, 0.8, 0.1)


def g_glitch(rng):
    parts = []
    for _ in range(int(rng.integers(6, 14))):
        d = rng.uniform(0.02, 0.07)
        parts.append(note(rng.uniform(100, 3000), d, rng.choice(["square", "saw", "noise"]), s=0.9, r=0.005)
                     if rng.random() > 0.2 else silence(d))
    return cat(*parts)


def g_teleport(rng):
    d = rng.uniform(0.6, 1.0)
    t = t_axis(d)
    f = glide(200, 2000, d, 0.8) * (1 + 0.3 * np.sin(2 * np.pi * 30 * t))
    return osc(f, d, "tri") * env(t.size, 0.02, 0.2, 0.6, 0.2)


def g_fail8(rng):
    root = rng.uniform(62, 70)
    seq = [note(midi(root - k * 2), 0.14, "square", s=0.7, r=0.03) for k in range(3)]
    return cat(*seq, note(midi(root - 8), 0.6, "square", s=0.7, r=0.2, vib=0.03, vib_rate=8))


def g_levelup(rng):
    root = rng.uniform(64, 70)
    seq = [note(midi(root + k), 0.07, "pulse25", s=0.8, r=0.01) for k in (0, 4, 7, 12, 7, 12, 16)]
    return cat(*seq, note(midi(root + 19), 0.3, "pulse25", d=0.1, s=0.5, r=0.15))


def g_heartbeat(rng):
    thump = lambda: osc(glide(70, 40, 0.15), 0.15, "sine") * decay(int(SR * 0.15), 0.05)
    beat = cat(thump(), silence(0.12), thump() * 0.7, silence(rng.uniform(0.45, 0.65)))
    return cat(beat, beat, beat)


def g_ticktock(rng):
    click = lambda f: highpass(osc(0, 0.03, "noise", rng), f) * decay(int(SR * 0.03), 0.006) * 2
    parts = []
    for i in range(6):
        parts += [click(3000 if i % 2 == 0 else 1800), silence(0.47)]
    return cat(*parts)


def g_pop(rng):
    d = 0.09
    return osc(glide(rng.uniform(400, 700), rng.uniform(1200, 2000), d, 0.3), d, "sine") * decay(int(SR * d), 0.02)


def g_drumroll(rng):
    d = rng.uniform(1.4, 2.2)
    n = int(SR * d)
    rate = rng.uniform(18, 26)
    t = t_axis(d)
    snare = lowpass(osc(0, d, "noise", rng), 5000) * (0.5 + 0.5 * np.abs(np.sin(np.pi * rate * t))) * np.linspace(0.3, 1, n)
    return cat(snare * 0.7, mix(_cymbal(1.3, rng), _tom(120, 0.25)))


def g_dramatic(rng):
    root = rng.uniform(40, 46)
    hit = lambda m, d: lowpass(mix(note(midi(m), d, "saw", a=0.01, d=0.1, s=0.7, r=0.1),
                                    note(midi(m - 12), d, "square", a=0.01, d=0.1, s=0.5, r=0.1)), 1400)
    return cat(hit(root + 7, 0.25), silence(0.08), hit(root + 5, 0.25), silence(0.08), hit(root + 1, 1.4))


def g_robot_beeps(rng):
    parts = []
    for _ in range(int(rng.integers(5, 9))):
        parts += [note(rng.choice([440, 660, 880, 990, 1320]) * rng.uniform(0.98, 1.02), 0.06, "square", s=0.8, r=0.01), silence(0.03)]
    return cat(*parts)


def g_magic(rng):
    seq = []
    for _ in range(14):
        seq.append(note(rng.uniform(1500, 4000), 0.05, "sine", a=0.002, d=0.04, s=0.2, r=0.02))
    return cat(*seq) * 0.8


def g_bubble(rng):
    parts = []
    for _ in range(int(rng.integers(4, 8))):
        d = rng.uniform(0.04, 0.08)
        parts += [osc(glide(rng.uniform(300, 600), rng.uniform(900, 1500), d), d, "sine") * decay(int(SR * d), d / 2),
                  silence(rng.uniform(0.03, 0.12))]
    return cat(*parts)


def g_door_knock(rng):
    knock = lambda: lowpass(osc(0, 0.06, "noise", rng), 900) * decay(int(SR * 0.06), 0.012) * 3 \
        + osc(150, 0.06, "sine") * decay(int(SR * 0.06), 0.015)
    return cat(knock(), silence(0.18), knock(), silence(0.18), knock())


# ---------------------------------------------------------------- générateurs « memes » (vague 1.1)
# Recréations génériques de sons populaires non protégés, sans voix et sans échantillon externe :
# on reproduit l'idée (un boum grave, un disque rayé, une barre de métal qui tombe), jamais un enregistrement.
def reverb(x: np.ndarray, rng, length: float = 1.2, tau: float = 0.35, wet: float = 0.35) -> np.ndarray:
    """Réverbération par convolution avec une queue de bruit décroissante (FFT)."""
    n = int(SR * length)
    ir = rng.uniform(-1, 1, n) * decay(n, tau)
    ir = lowpass(ir, 5000)
    ir /= np.sqrt(np.sum(ir ** 2)) or 1.0
    size = x.size + n - 1
    nfft = 1 << (size - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[:size]
    return np.concatenate([x, np.zeros(n - 1)]) * (1 - wet) + y * wet * 4


def fade_out(x: np.ndarray, dur: float = 0.3) -> np.ndarray:
    n = min(int(SR * dur), x.size)
    x = x.copy()
    x[-n:] *= np.linspace(1, 0, n) ** 2
    return x


def g_bass_boom(rng):
    d = 1.6
    t = t_axis(d)
    f = 45 + (rng.uniform(95, 130) - 45) * np.exp(-t / 0.06)
    body = osc(f, d, "sine") * decay(t.size, 0.45)
    sub = osc(f / 2, d, "sine") * decay(t.size, 0.6) * 0.5
    click = lowpass(osc(0, 0.01, "noise", rng), 3000) * decay(int(SR * 0.01), 0.002)
    x = fade_out(mix(np.tanh((body + sub) * 1.8), click * 0.6), 0.5)
    return reverb(x, rng, 1.4, 0.4, 0.25)


def g_record_scratch(rng):
    d = rng.uniform(0.55, 0.8)
    t = t_axis(d)
    speed = np.sin(2 * np.pi * rng.uniform(5, 7) * t) * np.linspace(1, 0.4, t.size)
    f = 220 + 900 * np.abs(speed)
    tone = osc(f, d, "saw") * 0.4
    hiss = highpass(osc(0, d, "noise", rng), 1500) * (0.3 + 0.7 * np.abs(speed))
    x = lowpass(tone + hiss, 2500 + 3000 * np.abs(speed)) * env(t.size, 0.005, 0.05, 0.9, 0.08)
    return x


def g_metal_clang(rng):
    base = rng.uniform(420, 620)
    ratios = [1.0, 2.756, 5.404, 8.933, 13.34]
    def hit(dur, amp):
        n = int(SR * dur)
        tone = sum(osc(base * r * rng.uniform(0.995, 1.005), dur, "sine") * decay(n, 0.9 / (1 + i)) / (1 + i * 0.6)
                   for i, r in enumerate(ratios))
        clank = highpass(osc(0, dur, "noise", rng), 2000) * decay(n, 0.01)
        return fade_out((tone + clank * 1.5) * amp, 0.4)
    gaps = [0.0, rng.uniform(0.22, 0.3), rng.uniform(0.14, 0.2), rng.uniform(0.08, 0.12), 0.06]
    out = np.zeros(int(SR * 2.4))
    pos, amp = 0, 1.0
    for g in gaps:
        pos += int(SR * g)
        h = hit(min(1.8, 2.4 - pos / SR), amp)
        out[pos:pos + h.size] += h[:out.size - pos]
        amp *= 0.55
    return reverb(out, rng, 0.9, 0.25, 0.2)


def g_punch(rng):
    d = 0.35
    t = t_axis(d)
    thump = osc(55 + 90 * np.exp(-t / 0.03), d, "sine") * decay(t.size, 0.08)
    smack = lowpass(osc(0, d, "noise", rng), rng.uniform(1800, 2600)) * decay(t.size, 0.025)
    return np.tanh((thump * 1.4 + smack * 1.2) * 2)


def g_bone_crack(rng):
    out = np.zeros(int(SR * 0.6))
    pos = 0
    for i in range(rng.integers(5, 9)):
        dur = rng.uniform(0.004, 0.012)
        b = highpass(osc(0, dur, "noise", rng), 2500) * decay(int(SR * dur), dur / 3) * rng.uniform(0.4, 1.0)
        out[pos:pos + b.size] += b
        pos += int(SR * rng.uniform(0.008, 0.035))
    snap = lowpass(osc(0, 0.05, "noise", rng), 4000) * decay(int(SR * 0.05), 0.008)
    snap += osc(180, 0.05, "sine") * decay(int(SR * 0.05), 0.015) * 0.6
    out[pos:pos + snap.size] += snap * 1.3
    return out[:pos + snap.size + int(SR * 0.05)]


def g_fart(rng):
    d = rng.uniform(0.6, 1.1)
    t = t_axis(d)
    f = rng.uniform(70, 110) * (1 + 0.25 * np.sin(2 * np.pi * rng.uniform(2, 5) * t)) \
        * (1 + 0.08 * lowpass(rng.normal(0, 1, t.size), 30) * 10)
    buzz = osc(f, d, "pulse25") + 0.3 * osc(0, d, "noise", rng)
    flutter = 0.6 + 0.4 * np.sin(2 * np.pi * rng.uniform(18, 28) * t)
    return lowpass(buzz * flutter, 700) * env(t.size, 0.02, 0.1, 0.8, 0.15)


def g_slap(rng):
    d = 0.25
    t = t_axis(d)
    crack = highpass(osc(0, d, "noise", rng), 1200) * decay(t.size, 0.012)
    body = osc(rng.uniform(220, 320), d, "sine") * decay(t.size, 0.03) * 0.5
    return reverb(crack + body, rng, 0.4, 0.08, 0.2)


def g_bonk(rng):
    d = 0.5
    t = t_axis(d)
    f0 = rng.uniform(260, 360)
    f = f0 * (1 - 0.15 * (1 - np.exp(-t / 0.05)))
    x = osc(f, d, "sine") * decay(t.size, 0.12) + 0.4 * osc(f * 2.3, d, "sine") * decay(t.size, 0.05)
    x += lowpass(osc(0, d, "noise", rng), 2500) * decay(t.size, 0.006) * 0.8
    return x


def g_cash_register(rng):
    clicks = cat(*[cat(highpass(osc(0, 0.008, "noise", rng), 3000) * decay(int(SR * 0.008), 0.002),
                       silence(rng.uniform(0.03, 0.06))) for _ in range(3)])
    d = 1.2
    n = int(SR * d)
    bell = sum(osc(f, d, "sine") * decay(n, tau) * a for f, tau, a in
               [(2093, 0.5, 1.0), (2637, 0.4, 0.6), (4186, 0.25, 0.4), (5274, 0.15, 0.25)])
    drawer = lowpass(osc(0, 0.25, "noise", rng), 800) * env(int(SR * 0.25), 0.02, 0.1, 0.5, 0.1) * 0.5
    return cat(clicks, mix(bell, drawer))


def g_whip(rng):
    d = 0.35
    t = t_axis(d)
    swish = highpass(osc(0, d, "noise", rng), 800 + 6000 * (t / d) ** 2) * (t / d) ** 2
    crack = highpass(osc(0, 0.02, "noise", rng), 3000) * decay(int(SR * 0.02), 0.003) * 3
    return reverb(cat(swish, crack), rng, 0.5, 0.1, 0.2)


def g_splat(rng):
    d = 0.45
    t = t_axis(d)
    wet = lowpass(osc(0, d, "noise", rng), 400 + 1600 * np.abs(np.sin(2 * np.pi * rng.uniform(9, 14) * t)))
    thud = osc(70 + 60 * np.exp(-t / 0.02), d, "sine") * decay(t.size, 0.05)
    return (wet * 1.5 * decay(t.size, 0.12) + thud) * env(t.size, 0.002, 0.05, 0.9, 0.1)


def g_clown_horn(rng):
    def honk(f, dur):
        t = t_axis(dur)
        x = osc(f * (1 + 0.01 * np.sin(2 * np.pi * 30 * t)), dur, "square")
        return lowpass(x, 1800) * env(t.size, 0.01, 0.05, 0.8, 0.05)
    f = rng.uniform(300, 380)
    n = rng.integers(1, 3)
    return cat(*[cat(honk(f, 0.22), silence(0.07)) for _ in range(n)], honk(f * 1.12, 0.3))


def g_bass_drop(rng):
    d = 2.0
    t = t_axis(d)
    f = glide(rng.uniform(160, 220), 38, d, 0.6)
    wob = 0.55 + 0.45 * np.sin(2 * np.pi * np.linspace(2, 6, t.size) * t)
    x = np.tanh(osc(f, d, "saw") * 2.5) * wob
    return lowpass(x, 300 + 900 * wob) * env(t.size, 0.01, 0.1, 0.9, 0.3)


def g_camera(rng):
    def clk(fc):
        return highpass(osc(0, 0.015, "noise", rng), fc) * decay(int(SR * 0.015), 0.003)
    return cat(clk(2000), silence(rng.uniform(0.04, 0.07)), clk(1200) * 0.8,
               lowpass(osc(0, 0.06, "noise", rng), 1500) * decay(int(SR * 0.06), 0.015) * 0.4)


def g_sword(rng):
    d = 1.2
    n = int(SR * d)
    t = t_axis(d)
    scrape = highpass(osc(0, 0.35, "noise", rng), glide(1500, 5000, 0.35)) * env(int(SR * 0.35), 0.05, 0.1, 0.8, 0.05)
    base = rng.uniform(1800, 2400)
    ring = sum(osc(base * r, d, "sine") * decay(n, 0.6 / (1 + i)) / (1 + i) for i, r in enumerate([1, 1.51, 2.27, 3.1]))
    ring *= 1 + 0.1 * np.sin(2 * np.pi * 7 * t)
    return cat(scrape * 0.7, ring * 0.6)


@dataclass
class Spec:
    key: str
    gen: Callable
    variants: int
    title_fr: str
    title_en: str
    description: str
    tags: list[str]


SPECS: list[Spec] = [
    Spec("coin", g_coin, 4, "Pièce 8-bit", "8-bit coin", "Deux notes carrées aiguës et rapides, comme une pièce ramassée dans un jeu rétro.", ["coin", "piece", "8bit", "retro", "jeu", "game"]),
    Spec("jump", g_jump, 3, "Saut 8-bit", "8-bit jump", "Note carrée qui monte rapidement, saut de personnage de jeu rétro.", ["jump", "saut", "8bit", "retro", "game"]),
    Spec("powerup", g_powerup, 3, "Power-up", "Power-up", "Arpège carré ascendant qui finit sur une note tenue : bonus obtenu.", ["powerup", "bonus", "8bit", "retro", "game"]),
    Spec("laser", g_laser, 3, "Laser", "Laser zap", "Tir laser : son aigu qui plonge vers le grave en un éclair.", ["laser", "zap", "pew", "scifi", "8bit"]),
    Spec("explosion", g_explosion, 3, "Explosion 8-bit", "8-bit explosion", "Souffle de bruit grave qui s'éteint, explosion façon jeu rétro.", ["explosion", "boom", "8bit", "retro"]),
    Spec("hurt", g_hurt, 2, "Dégât", "Hurt", "Bref son grinçant qui descend : le personnage prend un coup.", ["hurt", "hit", "degat", "8bit", "game"]),
    Spec("blip", g_blip, 3, "Blip", "Blip", "Bip très court, idéal pour une interface ou un dialogue de jeu.", ["blip", "bip", "ui", "8bit"]),
    Spec("select", g_select, 2, "Sélection de menu", "Menu select", "Deux petits bips montants de menu de jeu.", ["select", "menu", "ui", "8bit"]),
    Spec("sad-trombone", g_sad_trombone, 3, "Trombone triste (wah wah wah)", "Sad trombone (wah wah)", "Quatre notes cuivrées qui descendent, la dernière qui tremble : l'échec comique.", ["sad trombone", "wah wah", "fail", "echec", "triste", "comique"]),
    Spec("airhorn", g_airhorn, 3, "Corne de brume", "Air horn", "Accord de cuivres stridents en plusieurs coups, corne de supporter.", ["airhorn", "air horn", "corne", "klaxon", "hype"]),
    Spec("rimshot", g_rimshot, 3, "Ba-dum-tss", "Rimshot (ba dum tss)", "Deux coups de tom puis une cymbale : la chute d'une blague.", ["rimshot", "ba dum tss", "badumtss", "blague", "joke", "batterie"]),
    Spec("crickets", g_crickets, 2, "Criquets (silence gênant)", "Crickets (awkward silence)", "Petits chants de criquets synthétiques : le silence gêné après une blague ratée.", ["crickets", "criquets", "silence", "awkward", "gene"]),
    Spec("boing", g_boing, 3, "Boing", "Boing", "Ressort qui vibre et redescend, effet cartoon.", ["boing", "ressort", "cartoon", "spring"]),
    Spec("ding", g_ding, 3, "Ding", "Ding", "Cloche claire qui résonne, notification ou bonne réponse.", ["ding", "cloche", "bell", "notification"]),
    Spec("buzzer", g_buzzer, 2, "Buzzer mauvaise réponse", "Wrong answer buzzer", "Bourdonnement grave et râpeux : mauvaise réponse au quiz.", ["buzzer", "wrong", "faux", "erreur", "quiz"]),
    Spec("correct", g_correct, 2, "Bonne réponse", "Correct answer", "Trois tintements qui montent : bonne réponse.", ["correct", "bonne reponse", "win", "quiz"]),
    Spec("tada", g_tada, 3, "Ta-da !", "Ta-da fanfare", "Deux coups de cuivres puis un accord majeur triomphant.", ["tada", "fanfare", "victoire", "win", "reveal"]),
    Spec("slide-up", g_slide_up, 2, "Sifflet à coulisse montant", "Slide whistle up", "Sifflement qui glisse vers l'aigu, effet cartoon.", ["slide whistle", "sifflet", "cartoon", "monte"]),
    Spec("slide-down", g_slide_down, 2, "Sifflet à coulisse descendant", "Slide whistle down", "Sifflement qui glisse vers le grave : chute cartoon.", ["slide whistle", "sifflet", "cartoon", "chute", "fall"]),
    Spec("whoosh", g_whoosh, 3, "Whoosh", "Whoosh", "Souffle qui passe d'un côté à l'autre, transition rapide.", ["whoosh", "swoosh", "transition", "souffle"]),
    Spec("countdown", g_countdown, 2, "Compte à rebours (bips)", "Countdown beeps", "Trois bips espacés d'une seconde puis un bip long plus aigu.", ["countdown", "compte a rebours", "bip", "depart", "start"]),
    Spec("alarm", g_alarm, 2, "Alarme", "Alarm", "Sirène électronique à deux tons qui alterne vite.", ["alarm", "alarme", "sirene", "alerte"]),
    Spec("glitch", g_glitch, 3, "Glitch", "Glitch", "Fragments numériques hachés, bug informatique.", ["glitch", "bug", "erreur", "digital"]),
    Spec("teleport", g_teleport, 2, "Téléportation", "Teleport", "Montée vibrante et scintillante, téléportation de science-fiction.", ["teleport", "scifi", "magie", "warp"]),
    Spec("fail-8bit", g_fail8, 3, "Échec 8-bit", "8-bit fail", "Petite mélodie carrée qui descend et finit en vibrato : partie perdue.", ["fail", "echec", "game over", "8bit", "perdu"]),
    Spec("levelup", g_levelup, 2, "Niveau supérieur", "Level up", "Arpège rapide et joyeux qui monte, passage au niveau suivant.", ["level up", "niveau", "8bit", "win"]),
    Spec("heartbeat", g_heartbeat, 2, "Battements de cœur", "Heartbeat", "Trois doubles battements graves, suspense.", ["heartbeat", "coeur", "suspense", "tension"]),
    Spec("ticktock", g_ticktock, 1, "Tic-tac", "Tick tock", "Horloge qui fait tic-tac pendant trois secondes, attente.", ["tick tock", "tic tac", "horloge", "attente", "clock"]),
    Spec("pop", g_pop, 3, "Pop", "Pop", "Petit pop bref et rond, bulle ou bouchon.", ["pop", "bulle", "ui", "cartoon"]),
    Spec("drumroll", g_drumroll, 2, "Roulement de tambour", "Drum roll", "Roulement de caisse claire qui monte, puis coup de cymbale.", ["drumroll", "roulement", "tambour", "suspense", "reveal"]),
    Spec("dramatic", g_dramatic, 2, "Révélation dramatique (dun dun dunnn)", "Dramatic sting", "Trois accords graves de cuivres, le dernier tenu : révélation choc.", ["dramatic", "dun dun dun", "suspense", "choc", "drama"]),
    Spec("robot", g_robot_beeps, 2, "Bips de robot", "Robot beeps", "Suite de bips électroniques aléatoires, robot qui parle.", ["robot", "bip", "scifi", "droid"]),
    Spec("magic", g_magic, 2, "Scintillement magique", "Magic sparkle", "Pluie de petites notes aiguës cristallines, magie.", ["magic", "magie", "sparkle", "fee"]),
    Spec("bubble", g_bubble, 2, "Bulles", "Bubbles", "Petites bulles qui éclatent l'une après l'autre.", ["bubble", "bulles", "eau", "cartoon"]),
    Spec("knock", g_door_knock, 2, "Toc toc toc", "Door knock", "Trois coups secs à une porte en bois.", ["knock", "toc toc", "porte", "door"]),
    Spec("bass-boom", g_bass_boom, 3, "Boom grave (effet meme)", "Bass boom (meme hit)", "Gros boum grave et rond qui résonne, pour souligner une réplique ou un regard caméra. Recréation générique, aucun échantillon repris.", ["boom", "bass boom", "meme", "impact", "grave", "reaction"]),
    Spec("record-scratch", g_record_scratch, 3, "Disque rayé", "Record scratch", "Le disque qui crisse et s'arrête net : « attendez, rembobinons ».", ["record scratch", "disque raye", "scratch", "vinyle", "stop", "meme"]),
    Spec("metal-clang", g_metal_clang, 3, "Barre de métal qui tombe", "Falling metal pipe", "Une barre de métal qui tombe au sol et rebondit en résonnant. Recréation synthétique générique.", ["metal pipe", "metal", "clang", "barre", "chute", "meme"]),
    Spec("punch", g_punch, 3, "Coup de poing", "Punch", "Impact sourd et claquant d'un coup de poing de film.", ["punch", "coup de poing", "hit", "impact", "baston"]),
    Spec("bone-crack", g_bone_crack, 3, "Craquement d'os", "Bone crack", "Série de petits craquements secs suivis d'un claquement : os ou articulation qui craque.", ["bone crack", "craquement", "os", "crack", "aie"]),
    Spec("fart", g_fart, 4, "Pet (cartoon)", "Fart (cartoon)", "Pet de dessin animé, vibrant et ridicule. Entièrement synthétique.", ["fart", "pet", "prout", "cartoon", "blague", "drole"]),
    Spec("slap", g_slap, 3, "Gifle", "Slap", "Claque sèche et nette.", ["slap", "gifle", "claque", "impact"]),
    Spec("bonk", g_bonk, 3, "Bonk", "Bonk", "Coup creux sur la tête, façon dessin animé.", ["bonk", "coup", "tete", "cartoon", "boink"]),
    Spec("cash-register", g_cash_register, 2, "Caisse enregistreuse (ka-ching)", "Cash register (ka-ching)", "Cliquetis mécaniques puis tintement de caisse : argent gagné.", ["ka-ching", "cash", "caisse", "argent", "money", "vente"]),
    Spec("whip", g_whip, 3, "Coup de fouet", "Whip crack", "Le fouet siffle puis claque.", ["whip", "fouet", "crack", "claquement"]),
    Spec("splat", g_splat, 3, "Splat", "Splat", "Écrasement mouillé : tarte à la crème ou chute dans la boue.", ["splat", "ecrase", "tarte", "cartoon", "gluant"]),
    Spec("clown-horn", g_clown_horn, 3, "Klaxon de clown (pouet pouet)", "Clown horn (honk honk)", "Petite trompe à poire qui fait pouet, pour une blague.", ["clown horn", "pouet", "honk", "klaxon", "clown", "blague"]),
    Spec("bass-drop", g_bass_drop, 2, "Drop de basse", "Bass drop", "Basse saturée qui plonge en ondulant, façon drop électro.", ["bass drop", "drop", "basse", "wub", "dubstep", "electro"]),
    Spec("camera", g_camera, 2, "Déclencheur d'appareil photo", "Camera shutter", "Double clic mécanique d'un obturateur.", ["camera", "photo", "shutter", "declencheur", "clic"]),
    Spec("sword", g_sword, 2, "Épée dégainée", "Sword unsheathe", "Lame qui frotte puis résonne en sortant du fourreau.", ["sword", "epee", "degainer", "lame", "metal"]),
]

GENERATOR_VERSION = "synth-1"


def seed_for(key: str, variant: int) -> int:
    """Graine stable (indépendante de PYTHONHASHSEED) : le son est reproductible à l'identique."""
    return int(hashlib.sha256(f"{key}:{variant}:{GENERATOR_VERSION}".encode()).hexdigest()[:12], 16)


def render(spec: Spec, variant: int) -> np.ndarray:
    seed = seed_for(spec.key, variant)
    rng = np.random.default_rng(seed)
    x = np.asarray(spec.gen(rng), dtype=np.float64)
    x = x - x.mean()
    peak = np.max(np.abs(x)) or 1.0
    x = x / peak * 0.9
    fade = min(int(0.005 * SR), x.size // 4)
    if fade:
        x[-fade:] *= np.linspace(1, 0, fade)
    return x


def write_wav(x: np.ndarray, path: Path) -> None:
    data = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data)
