"""Efectos de sonido de videojuego retro (8 bits), sintetizados por código: ondas cuadradas, triangulares y ruido
como los de las consolas clásicas. Sin archivos ni licencias: cada sonido se genera al vuelo.

Las escenas pixel-art (pixel.py) dejan junto a cada plano un «.sfx.json» con [segundo, sonido]. Al montar la sección,
`section_track` coloca cada sonido en su instante exacto (teniendo en cuenta las transiciones) y crea una pista WAV
que el montaje mezcla bajo la voz."""
from __future__ import annotations

import json
import math
import random
import wave
from array import array
from functools import lru_cache
from pathlib import Path

SR = 22050

NOTE = {n: 440 * 2 ** ((i - 9) / 12) for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}


def hz(name: str) -> float:
    """«C5», «A#4» -> frecuencia."""
    return NOTE[name[:-1]] * 2 ** (int(name[-1]) - 4)


def _osc(kind: str, ph: float, duty: float = 0.5) -> float:
    ph -= math.floor(ph)
    if kind == "square":
        return 1.0 if ph < duty else -1.0
    if kind == "tri":
        return 4 * ph - 1 if ph < 0.5 else 3 - 4 * ph
    if kind == "saw":
        return 2 * ph - 1
    return math.sin(ph * 2 * math.pi)


def tone(f0: float, f1: float | None, dur: float, kind: str = "square", vol: float = 0.5, duty: float = 0.5,
         decay: float = 0.0, vib: float = 0.0, attack: float = 0.004) -> list[float]:
    """Nota (o barrido de f0 a f1) con envolvente simple. decay>0 = se apaga exponencialmente."""
    n = int(dur * SR)
    out = [0.0] * n
    ph = 0.0
    f1 = f0 if f1 is None else f1
    for i in range(n):
        t = i / SR
        k = i / max(1, n - 1)
        f = f0 + (f1 - f0) * k
        if vib:
            f *= 1 + vib * math.sin(t * 2 * math.pi * 7)
        ph += f / SR
        env = min(1.0, t / attack) if attack else 1.0
        env *= math.exp(-decay * t) if decay else 1.0
        env *= min(1.0, (n - i) / (SR * 0.006))  # sin chasquido al final
        out[i] = _osc(kind, ph, duty) * vol * env
    return out


def noise(dur: float, rate: float = 8000, rate1: float | None = None, vol: float = 0.5, decay: float = 6.0,
          seed: int = 1) -> list[float]:
    """Ruido «sample and hold» como el canal de ruido de una consola: rate baja = más grave."""
    rnd = random.Random(seed)
    n = int(dur * SR)
    out = [0.0] * n
    hold, v = 0.0, 0.0
    rate1 = rate if rate1 is None else rate1
    for i in range(n):
        k = i / max(1, n - 1)
        r = rate + (rate1 - rate) * k
        hold += r / SR
        if hold >= 1:
            hold -= 1
            v = rnd.uniform(-1, 1)
        env = math.exp(-decay * i / SR) * min(1.0, (n - i) / (SR * 0.01))
        out[i] = v * vol * env
    return out


def seq(*parts: list[float], gap: float = 0.0) -> list[float]:
    out: list[float] = []
    for p in parts:
        out += p + [0.0] * int(gap * SR)
    return out


def mix(*parts: list[float]) -> list[float]:
    n = max(len(p) for p in parts)
    out = [0.0] * n
    for p in parts:
        for i, v in enumerate(p):
            out[i] += v
    return out


def arp(notes: list[str], step: float, kind: str = "square", vol: float = 0.4, duty: float = 0.5, last: float = 0.0,
        decay: float = 0.0) -> list[float]:
    out: list[float] = []
    for i, n in enumerate(notes):
        d = last if (last and i == len(notes) - 1) else step
        out += tone(hz(n), None, d, kind, vol, duty, decay=(decay if i == len(notes) - 1 else 0))
    return out


@lru_cache(maxsize=64)
def sound(name: str) -> tuple[float, ...]:
    """Catálogo de efectos. Todos originales, hechos con osciladores básicos."""
    s: list[float]
    if name == "coin":
        s = seq(tone(988, None, 0.06, "square", 0.35, 0.5), tone(1319, None, 0.32, "square", 0.35, 0.5, decay=9))
    elif name == "jump":
        s = tone(260, 820, 0.17, "square", 0.32, 0.25)
    elif name == "hit":
        s = mix(noise(0.12, 9000, 2000, 0.6, 22), tone(150, 70, 0.1, "square", 0.3))
    elif name == "damage":
        s = tone(700, 140, 0.32, "square", 0.32, 0.5, vib=0.08)
    elif name == "heal":
        s = arp(["C5", "E5", "G5", "C6", "E6"], 0.055, "tri", 0.5, last=0.25, decay=8)
    elif name == "powerup":
        s = []
        for k in range(10):
            base = 330 * 2 ** (k / 10)
            s += tone(base, base * 1.5, 0.045, "square", 0.28, 0.25)
    elif name == "levelup":
        s = mix(arp(["G4", "C5", "E5", "G5", "C6"], 0.085, "square", 0.3, 0.5, last=0.45, decay=4),
                arp(["C3", "C3", "G3", "G3", "C4"], 0.085, "tri", 0.45, last=0.45, decay=4))
    elif name == "victory":
        s = mix(arp(["E5", "E5", "E5", "C5", "G5"], 0.11, "square", 0.28, 0.5, last=0.5, decay=4),
                arp(["C4", "C4", "C4", "A3", "C4"], 0.11, "tri", 0.4, last=0.5, decay=4))
    elif name == "gameover":
        s = mix(arp(["C5", "G4", "E4", "A4", "B4", "A4", "G#4", "A#4", "G#4", "G4"], 0.16, "square", 0.25, 0.5, last=0.6, decay=3),
                arp(["C3", "C3", "C3", "F3", "F3", "F3", "E3", "E3", "E3", "C3"], 0.16, "tri", 0.4, last=0.6, decay=3))
    elif name == "blip":
        s = tone(880, None, 0.022, "tri", 0.1)
    elif name == "select":
        s = seq(tone(1046, None, 0.05, "square", 0.28, 0.5), tone(1568, None, 0.1, "square", 0.28, 0.5, decay=14))
    elif name == "itemget":
        s = mix(arp(["A4", "C#5", "E5", "A5", "C#6"], 0.07, "square", 0.28, 0.5, last=0.42, decay=5),
                arp(["A3", "A3", "E3", "E3", "A3"], 0.07, "tri", 0.4, last=0.42, decay=5))
    elif name == "magic":
        rnd = random.Random(4)
        s = []
        for k in range(14):
            f = 900 + rnd.random() * 1400
            s += tone(f, f * 1.1, 0.03, "tri", 0.35 * (1 - k / 16))
    elif name == "slash":
        s = mix(noise(0.14, 14000, 5000, 0.45, 20), tone(1400, 380, 0.09, "square", 0.18, 0.25))
    elif name == "alert":
        s = seq(tone(1318, None, 0.07, "square", 0.3), tone(1760, None, 0.12, "square", 0.3, decay=10), gap=0.03)
    elif name == "roar":
        s = mix(noise(0.9, 900, 400, 0.55, 2.5, seed=3), tone(90, 60, 0.9, "saw", 0.25, vib=0.2, decay=2.5))
    elif name == "fire":
        s = noise(0.6, 3000, 1200, 0.4, 3.5, seed=8)
    elif name == "chomp":
        s = seq(tone(180, 120, 0.06, "square", 0.35, 0.25), tone(170, 110, 0.07, "square", 0.35, 0.25), gap=0.05)
    elif name == "boing":
        s = seq(tone(200, 520, 0.08, "tri", 0.5), tone(520, 240, 0.12, "tri", 0.5))
    elif name == "pop":
        s = tone(420, 1300, 0.06, "square", 0.25, 0.25)
    elif name == "drop":
        s = tone(900, 300, 0.1, "tri", 0.45)
    elif name == "thud":
        s = mix(noise(0.14, 1400, 400, 0.5, 18), tone(90, 50, 0.12, "tri", 0.5))
    elif name == "boss":
        s = mix(arp(["A2", "A#2", "A2", "A#2", "E3"], 0.18, "square", 0.22, 0.5, last=0.7, decay=2),
                noise(1.2, 300, 200, 0.15, 1.5))
    elif name == "idea":
        s = seq(tone(1568, None, 0.06, "tri", 0.45), tone(2093, None, 0.35, "tri", 0.45, decay=8))
    elif name == "explosion":
        s = noise(1.1, 2600, 300, 0.7, 3.2, seed=5)
    elif name == "whoosh":
        s = noise(0.25, 2000, 9000, 0.3, 6)
    elif name == "error":
        s = seq(tone(140, None, 0.12, "square", 0.3), tone(110, None, 0.2, "square", 0.3), gap=0.03)
    elif name == "door":
        s = mix(tone(200, 150, 0.25, "saw", 0.12, vib=0.05), noise(0.08, 1200, 600, 0.3, 20))
    elif name == "cash":
        s = seq(tone(2093, None, 0.05, "square", 0.25), tone(2637, None, 0.4, "tri", 0.4, decay=7))
    elif name == "spooky":
        s = tone(440, 330, 0.9, "tri", 0.3, vib=0.04, decay=1.5)
    elif name == "flap":
        s = seq(noise(0.05, 2500, 800, 0.3, 30), noise(0.05, 2500, 800, 0.3, 30), gap=0.08)
    elif name == "step":
        s = noise(0.04, 1800, 900, 0.18, 40)
    elif name == "zap":
        s = tone(2000, 200, 0.18, "saw", 0.22)
    elif name == "shield":
        s = mix(tone(660, None, 0.25, "square", 0.2, 0.125, decay=10), tone(990, None, 0.25, "tri", 0.3, decay=10))
    elif name == "snore":
        s = noise(0.6, 300, 200, 0.18, 1.5)
    else:
        s = tone(880, None, 0.05, "square", 0.2)
    return tuple(s)


SOUNDS = ["coin", "jump", "hit", "damage", "heal", "powerup", "levelup", "victory", "gameover", "blip", "select", "itemget",
          "magic", "slash", "alert", "roar", "fire", "chomp", "boing", "pop", "drop", "thud", "boss", "idea", "explosion",
          "whoosh", "error", "door", "cash", "spooky", "flap", "step", "zap", "shield", "snore"]


def write_wav(samples, out: Path, gain: float = 1.0) -> Path:
    data = array("h", (max(-32767, min(32767, int(v * gain * 32767))) for v in samples))
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return out


def render_events(events: list, seconds: float, out: Path, gain: float = 0.35) -> Path:
    """Pista de `seconds` segundos con cada [instante, sonido] colocado en su sitio."""
    n = max(1, int(seconds * SR))
    buf = [0.0] * n
    for t, name in sorted(events):
        s = sound(name)
        i0 = int(t * SR)
        if i0 >= n or i0 < 0:
            continue
        for j, v in enumerate(s[: n - i0]):
            buf[i0 + j] += v
    return write_wav(buf, out, gain)


def sidecar(clip: Path) -> Path:
    return clip.with_suffix(".sfx.json")


def section_track(clips: list[Path], durations: list[float], T: float, out: Path, gain: float = 0.35) -> Path:
    """Pista de efectos de una sección: cada plano empieza donde lo pone el montaje (las transiciones se solapan T/2)."""
    events = []
    start = 0.0
    for i, c in enumerate(clips):
        f = sidecar(Path(c))
        begin = start - (T / 2 if i > 0 else 0)
        own_end = start + durations[i] + (T / 2 if i < len(clips) - 1 else 0)
        if f.exists():
            try:
                for t, name in json.loads(f.read_text(encoding="utf-8")):
                    at = begin + float(t)
                    if at < own_end - 0.05:
                        events.append((at, str(name)))
            except (ValueError, TypeError):
                pass
        start += durations[i]
    # mezcla limpia también con planos antiguos: sin pasos, sin dos efectos encima, la mitad de «bips»
    clean, last, blips = [], -9.0, 0
    for at, name in sorted(events):
        if name == "step":
            continue
        if name == "blip":
            blips += 1
            if blips % 2:
                clean.append((at, name))
            continue
        if at - last >= 0.45:
            clean.append((at, name))
            last = at
    return render_events(clean, sum(durations), out, gain)
