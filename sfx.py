"""Little synthesized sounds (no sound files needed). Everything fails quietly without audio."""
import array
import math
import random

import pygame

RATE = 22050
SOUNDS = {}
STATE = {"ok": False, "stereo": False, "muted": False}


def _env(i, n, attack=0.005, release=None):
    t = i / RATE
    a = min(1.0, t / attack) if attack > 0 else 1.0
    if release is None:
        return a * (1 - i / n)
    return a * math.exp(-t / release)


def _make(dur, fn):
    n = int(RATE * dur)
    return [max(-1.0, min(1.0, fn(i, n))) for i in range(n)]


def _thump(freq=52, dur=0.16):
    return lambda i, n: math.sin(2 * math.pi * freq * (i / RATE) * (1 - 0.4 * i / n)) * _env(i, n, 0.004, dur / 3)


def _build():
    rnd = random.Random(7)
    s = {}
    # heartbeat: lub-dub
    lub, dub = _thump(55, 0.18), _thump(48, 0.18)
    s["heart"] = _make(0.5, lambda i, n: 0.9 * lub(i, n) + (0.7 * dub(i - 4000, n) if i > 4000 else 0))
    # wooden creak: a wobbling rasp
    def creak(i, n):
        t = i / RATE
        f = 190 + 70 * math.sin(t * 9) + 40 * t
        saw = ((t * f) % 1.0) * 2 - 1
        return 0.35 * saw * (0.6 + 0.4 * math.sin(t * 140)) * math.sin(math.pi * i / n)
    s["creak"] = _make(0.42, creak)
    # a hunter's footstep: a dull thud
    noise = [rnd.uniform(-1, 1) for _ in range(4000)]
    low = [0.0] * 4000
    acc = 0.0
    for k, v in enumerate(noise):
        acc += (v - acc) * 0.08
        low[k] = acc
    s["step"] = _make(0.12, lambda i, n: 3.2 * low[i] * _env(i, n, 0.002, 0.03) + 0.5 * _thump(70, 0.1)(i, n))
    # door: thunk
    s["door"] = _make(0.25, lambda i, n: 0.8 * _thump(90, 0.2)(i, n) + 2.0 * low[i % 4000] * _env(i, n, 0.001, 0.04))
    # vase: glassy crash
    s["crash"] = _make(0.6, lambda i, n: (0.6 * rnd.uniform(-1, 1) + 0.3 * math.sin(i * 0.9) * math.sin(i * 0.13))
                       * _env(i, n, 0.001, 0.12))
    # the scare sting: a harsh cluster that hits hard and fades
    def sting(i, n):
        t = i / RATE
        v = 0.0
        for f in (233.1, 246.9, 349.2, 466.2, 493.9):
            v += ((t * f * (1 + 0.003 * math.sin(t * 30))) % 1.0) * 2 - 1
        return 0.22 * v * _env(i, n, 0.003, 0.45) + 0.6 * _thump(45, 0.4)(i, n)
    s["sting"] = _make(1.3, sting)
    # pick up: two soft notes
    def chime(i, n):
        t = i / RATE
        f = 660 if t < 0.09 else 990
        return 0.3 * math.sin(2 * math.pi * f * t) * _env(i, n, 0.004, 0.12)
    s["pickup"] = _make(0.35, chime)
    # unlock: a metal clack
    s["unlock"] = _make(0.3, lambda i, n: (0.5 * math.sin(2 * math.pi * 1250 * i / RATE) * math.sin(2 * math.pi * 340 * i / RATE)
                                          + 0.4 * rnd.uniform(-1, 1)) * _env(i, n, 0.001, 0.05))
    # free! a little rising arpeggio
    def free(i, n):
        t = i / RATE
        f = (523, 659, 784, 1047)[min(3, int(t / 0.12))]
        return 0.28 * math.sin(2 * math.pi * f * t) * _env(i, n, 0.004, 0.5)
    s["free"] = _make(0.8, free)
    # whoosh (secret passage / wardrobe)
    def whoosh(i, n):
        return 0.4 * rnd.uniform(-1, 1) * math.sin(math.pi * i / n) ** 2
    s["whoosh"] = _make(0.3, whoosh)
    return s


def init():
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init(RATE, -16, 2, 512)
        freq, size, channels = pygame.mixer.get_init()
        STATE["stereo"] = channels >= 2
        for name, data in _build().items():
            if freq != RATE:                       # resample the cheap way
                k = RATE / freq
                data = [data[min(len(data) - 1, int(j * k))] for j in range(int(len(data) / k))]
            pcm = array.array("h", (int(v * 30000) for v in data))
            if channels >= 2:
                st = array.array("h", [0]) * (len(pcm) * channels)
                for c in range(channels):
                    st[c::channels] = pcm
                pcm = st
            SOUNDS[name] = pygame.mixer.Sound(buffer=pcm.tobytes())
        pygame.mixer.set_num_channels(16)
        STATE["ok"] = True
    except Exception:
        STATE["ok"] = False
    return STATE["ok"]


def play(name, volume=1.0, pan=0.0):
    """pan: -1 (left) .. 1 (right)."""
    if not STATE["ok"] or STATE["muted"] or name not in SOUNDS or volume <= 0.01:
        return
    try:
        ch = SOUNDS[name].play()
        if ch is not None:
            v = max(0.0, min(1.0, volume))
            if STATE["stereo"]:
                p = max(-1.0, min(1.0, pan))
                ch.set_volume(v * min(1.0, 1 - p), v * min(1.0, 1 + p))
            else:
                ch.set_volume(v)
    except Exception:
        pass
