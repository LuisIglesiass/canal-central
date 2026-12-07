"""Escenas pixel-art estilo videojuego retro (RPG de mazmorras), dibujadas por código: gratis, locales y siempre iguales.

Todo se dibuja en un lienzo diminuto (240x135 en horizontal, 108x192 en vertical) con una paleta limitada y sin
suavizado, y se amplía con «vecino más próximo» a 1920x1080 / 1080x1920: cada píxel del juego son 8x8 o 10x10
píxeles del vídeo. La luz de las antorchas se hornea con tramado ordenado (dithering), como en los 16 bits.

El guion marca cada escena con una línea [VISUAL: ...]:

    [VISUAL: point | happy | chest, 3 coins | "+500 GOLD" | treasury]
    [VISUAL: shocked | dragon | "INFLATION" | lava]
    [VISUAL: sad | worried | skeleton laugh | broken heart | dungeon]
    [VISUAL: cheer | king | crown | throne]

- Gesto (uno para el héroe; un segundo gesto se lo lleva el otro personaje): ver POSES.
- Cara (opcional; la segunda cara es la del otro personaje): ver FACES.
- Personaje (0-1): king, queen, knight, skeleton, goblin, wizard, thief, merchant, banker, dwarf, villager, guard, friend,
  y monstruos: slime, ghost, bat, rat, dragon (el jefe final), mimic. El héroe («you») sale siempre salvo con «no hero».
- Objetos (0-3): ver PROPS. Un número delante repite el objeto («3 coins»).
- Texto entre comillas: rótulo («$10,000»), números de combate («+500 GOLD», «-20%»), banner («LEVEL UP», «GAME OVER»)
  o, con caras tristes o preocupadas, el diálogo interior en una caja de RPG con máquina de escribir.
- Lugar (opcional): ver PLACES.
Lo que no se reconoce se ignora: la escena nunca falla, como mucho sale más sencilla."""
from __future__ import annotations

import math
import random
import re
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

try:
    from . import pixel_art as art
except ImportError:  # pruebas sueltas
    import pixel_art as art  # type: ignore

ENGINE_VERSION = 4  # súbelo al cambiar el dibujo: los planos ya renderizados de proyectos anteriores se rehacen
PAL = art.PAL
OUT = art.OUTLINE
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


# =========================================================================== utilidades de píxel
def _c(key_or_rgb):
    return PAL[key_or_rgb] if isinstance(key_or_rgb, str) else key_or_rgb


def outline(sp: Image.Image, col=None) -> Image.Image:
    """Añade el contorno de 1 px (4 vecinos) alrededor de lo opaco. Devuelve un sprite 2 px más grande.
    Sin `col`, contorno selectivo («sel-out»): cada borde toma el color de lo que rodea, muy oscurecido, como en el
    pixel-art profesional (el negro puro solo se usa en textos)."""
    w, h = sp.size
    big = Image.new("RGBA", (w + 2, h + 2), (0, 0, 0, 0))
    big.paste(sp, (1, 1))
    a = big.getchannel("A").point(lambda v: 255 if v > 0 else 0)
    grow = a
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        grow = ImageChops.lighter(grow, ImageChops.offset(a, dx, dy))
    ring = ImageChops.subtract(grow, a)
    if col is None:
        rgb = Image.new("RGB", big.size, (0, 0, 0))
        rgb.paste(big.convert("RGB"), (0, 0), a)
        near = rgb
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            near = ImageChops.lighter(near, ImageChops.offset(rgb, dx, dy))
        dk = art.DARK
        r_, g_, b_ = near.split()
        near = Image.merge("RGB", (r_.point(lambda v: int(v * 0.2 + dk[0] * 0.8)), g_.point(lambda v: int(v * 0.17 + dk[1] * 0.83)),
                                   b_.point(lambda v: int(v * 0.22 + dk[2] * 0.78))))
        res = near.convert("RGBA")
    else:
        res = Image.new("RGBA", big.size, (*col, 0))
    res.putalpha(ring)
    res.alpha_composite(big)
    return res


def rim_light(sp: Image.Image, side: int, col=(255, 214, 150), k: float = 0.5) -> Image.Image:
    """Luz de borde: los píxeles del lado que mira a la antorcha se aclaran con su color (antes del contorno)."""
    if not side:
        return sp
    a = sp.getchannel("A").point(lambda v: 255 if v > 0 else 0)
    edge = ImageChops.subtract(a, ImageChops.offset(a, -side, 0))
    top = ImageChops.subtract(a, ImageChops.offset(a, 0, 1))
    edge = ImageChops.lighter(edge, top.point(lambda v: v // 2))
    glow = Image.new("RGBA", sp.size, (*col, 255))
    lit = Image.blend(sp, glow, k)
    lit.putalpha(sp.getchannel("A"))
    out = sp.copy()
    out.paste(lit, (0, 0), edge.point(lambda v: 255 if v > 200 else (150 if v > 0 else 0)))
    return out


def from_art(rows: str, ramp: str | None = None, recolor: dict | None = None) -> Image.Image:
    lines = rows.split("\n")
    w = max(len(r) for r in lines)
    img = Image.new("RGBA", (w, len(lines)), (0, 0, 0, 0))
    px = img.load()
    rp = art.RAMPS.get(ramp or "gold")
    for y, r in enumerate(lines):
        for x, ch in enumerate(r):
            if ch in (".", " "):
                continue
            if recolor and ch in recolor:
                col = recolor[ch]
            elif ch in "1234":
                col = rp["1234".index(ch)] if ch != "4" else rp[3]
            else:
                col = PAL.get(ch)
            if col:
                px[x, y] = (*col, 255)
    return img


def tint(sp: Image.Image, f: float, warm: float = 0.0) -> Image.Image:
    """Oscurece (f<1) hacia el morado casi negro, o ilumina con un toque cálido (warm>0)."""
    if abs(f - 1) < 0.01 and warm <= 0:
        return sp
    r, g, b, a = sp.split()
    dk = art.DARK
    r = r.point(lambda v: min(255, int(v * f + dk[0] * (1 - f) + warm * 18)))
    g = g.point(lambda v: min(255, int(v * f + dk[1] * (1 - f) + warm * 8)))
    b = b.point(lambda v: min(255, int(v * f + dk[2] * (1 - f))))
    return Image.merge("RGBA", (r, g, b, a))


def silhouette(sp: Image.Image, col) -> Image.Image:
    s = Image.new("RGBA", sp.size, (*col, 255))
    s.putalpha(sp.getchannel("A"))
    return s


def paste(dst: Image.Image, sp: Image.Image | None, x: float, y: float, anchor: str = "c") -> None:
    """Pega con coordenadas enteras (los píxeles nunca quedan a medias). anchor: c centro, b pies (centro abajo)."""
    if sp is None:
        return
    if anchor == "b":
        x0, y0 = int(round(x - sp.width / 2)), int(round(y - sp.height))
    elif anchor == "tl":
        x0, y0 = int(round(x)), int(round(y))
    else:
        x0, y0 = int(round(x - sp.width / 2)), int(round(y - sp.height / 2))
    dst.alpha_composite(sp, (x0, y0)) if 0 <= x0 and 0 <= y0 and x0 + sp.width <= dst.width and y0 + sp.height <= dst.height \
        else dst.paste(sp, (x0, y0), sp)


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    s = 1.7
    t -= 1
    return 1 + t * t * ((s + 1) * t + s)


def ddir(a: float) -> tuple[float, float]:
    r = math.radians(a)
    return math.sin(r), math.cos(r)


# =========================================================================== texto en píxeles
def text_sprite(s: str, col=(255, 230, 120), scale: int = 1, outline_col=OUT, shadow=True, shade=None) -> Image.Image:
    """Texto con la fuente de píxeles. `shade`: color de la mitad inferior de cada letra (degradado de 2 tonos)."""
    w = art.text_width(s, scale)
    h = 9 * scale
    img = Image.new("RGBA", (max(1, w), h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x = 0
    for ch in s:
        g = art.FONT.get(ch) or art.FONT.get(ch.upper()) or art.FONT["?"]
        for gy, row in enumerate(g):
            for gx, v in enumerate(row):
                if v == "#":
                    c = shade if (shade and gy >= 4) else col
                    d.rectangle((x + gx * scale, gy * scale, x + gx * scale + scale - 1, gy * scale + scale - 1), fill=(*c, 255))
        x += (len(g[0]) + 1) * scale
    if outline_col:
        img = outline(img, outline_col)
        if scale >= 2:
            img = outline(img, outline_col)
    if shadow:
        sh = silhouette(img, art.DARK)
        out = Image.new("RGBA", (img.width + 1, img.height + 1), (0, 0, 0, 0))
        out.alpha_composite(sh, (1, 1))
        out.alpha_composite(img, (0, 0))
        img = out
    return img


def wrap(text: str, max_w: int, scale: int = 1) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if art.text_width(test, scale) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# =========================================================================== vocabulario
#  Ángulos: 0 = brazo hacia abajo, 90 = hacia delante (adonde mira), 180 = arriba, negativos = hacia atrás.
#  fa/ba = brazo delantero/trasero: (hombro, codo relativo). fl/bl = piernas. dy = salto/rebote. lean = inclinar
#  el cuerpo hacia delante. hx/hy = mover la cabeza. crouch = agacharse (acorta las piernas).
B = dict(fa=(8, 6), ba=(-8, -6), fl=3, bl=-3, dy=0, lean=0, hx=0, hy=0, crouch=0)


def K(t: float, **kw) -> tuple[float, dict]:
    return t, {**B, **kw}


POSES: dict[str, list] = {
    "stand": [K(1.4), K(1.4, fa=(12, 10), ba=(-12, -4))],
    "wave": [K(0.2, fa=(140, 25)), K(0.22, fa=(140, -20)), K(0.22, fa=(140, 25))],
    "think": [K(1.6, fa=(70, 120), ba=(-25, -70), hy=0), K(1.6, fa=(72, 116), ba=(-25, -70), hx=1)],
    "point": [K(0.3, fa=(95, 0), lean=1), K(1.2, fa=(98, -4), lean=1)],
    "present": [K(1.0, fa=(70, -45), ba=(-25, -30)), K(1.0, fa=(76, -40), ba=(-25, -30))],
    "shrug": [K(0.6, fa=(18, 72), ba=(-18, -72), dy=-1, hx=-1), K(0.6, fa=(14, 66), ba=(-14, -66), dy=0, hx=-1)],
    "cheer": [K(0.22, fa=(148, 6), ba=(-148, -6), dy=-3, fl=18, bl=-18), K(0.22, fa=(138, 14), ba=(-138, -14), dy=0)],
    "shocked": [K(0.5, fa=(118, 40), ba=(-118, -40), lean=-1, dy=-1), K(0.08, fa=(124, 44), ba=(-124, -44), lean=-1)],
    "sad": [K(2.0, fa=(2, 0), ba=(-2, 0), hy=1, lean=1, crouch=1), K(2.0, fa=(4, 0), ba=(-4, 0), hy=1, lean=1, crouch=1)],
    "facepalm": [K(1.4, fa=(150, 50), hy=1, lean=1), K(1.4, fa=(148, 54), hy=1, lean=1, hx=1)],
    "hold": [K(1.0, fa=(80, 40)), K(1.0, fa=(84, 34))],
    "walk": [K(0.16, fl=26, bl=-24, fa=(-24, -10), ba=(24, 10), dy=0), K(0.16, fl=4, bl=-2, fa=(-4, -4), ba=(4, 4), dy=-1),
             K(0.16, fl=-24, bl=26, fa=(24, 10), ba=(-24, -10), dy=0), K(0.16, fl=-2, bl=4, fa=(4, 4), ba=(-4, -4), dy=-1)],
    "run": [K(0.09, fl=46, bl=-42, fa=(-55, 95), ba=(60, 90), lean=2, dy=0), K(0.09, fl=10, bl=-8, fa=(0, 95), ba=(10, 90), lean=2, dy=-2),
            K(0.09, fl=-42, bl=46, fa=(60, 90), ba=(-55, 95), lean=2, dy=0), K(0.09, fl=-8, bl=10, fa=(10, 90), ba=(0, 95), lean=2, dy=-2)],
    "sit": [K(1.5, fl=88, bl=84, fa=(40, 50), ba=(30, 50), crouch=5), K(1.5, fl=88, bl=84, fa=(44, 46), ba=(30, 50), crouch=5)],
    "attack": [K(0.32, fa=(175, 10), lean=-1), K(0.07, fa=(70, 0), lean=2, fl=16, bl=-14), K(0.55, fa=(55, 0), lean=1, fl=16, bl=-14), K(0.45)],
    "block": [K(1.0, fa=(80, 70), ba=(40, 60), crouch=1, lean=-1), K(1.0, fa=(82, 66), ba=(40, 60), crouch=1, lean=-1)],
    "cast": [K(0.5, fa=(100, 0), ba=(85, 10), lean=1), K(0.5, fa=(104, -6), ba=(88, 6), lean=1, dy=-1)],
    "kneel": [K(2.0, fl=70, bl=-60, crouch=4, fa=(20, 20), hy=1), K(2.0, fl=70, bl=-60, crouch=4, fa=(22, 18), hy=1)],
    "bow": [K(0.4), K(1.4, lean=2, hy=2, hx=2, fa=(10, 0), ba=(-6, 0)), K(0.6)],
    "jump": [K(0.18, crouch=2, fa=(-20, 0), ba=(20, 0)), K(0.32, dy=-9, fl=30, bl=-30, fa=(150, 0), ba=(-150, 0)), K(0.3, dy=0)],
    "dance": [K(0.25, fa=(145, 0), ba=(-30, 0), dy=-1, lean=1, fl=12), K(0.25, fa=(30, 0), ba=(-145, 0), lean=-1, bl=-12)],
    "sneak": [K(0.35, crouch=2, lean=2, fa=(60, 70), ba=(35, 70), fl=14, bl=-6), K(0.35, crouch=2, lean=2, fa=(60, 70), ba=(35, 70), fl=-6, bl=14)],
    "lie": [K(2.0), K(2.0, fa=(10, 8))],
    "count": [K(0.4, fa=(70, 60)), K(0.4, fa=(74, 70))],
    "pray": [K(1.2, fa=(60, 110), ba=(50, 120), hy=1), K(1.2, fa=(62, 108), ba=(52, 118), hy=1, dy=0)],
    "rage": [K(0.08, fa=(140, 30), ba=(-140, -30), dy=-1), K(0.08, fa=(130, 44), ba=(-130, -44), dy=0, hx=1)],
    "flex": [K(0.5, fa=(90, 95), ba=(-90, -95)), K(0.5, fa=(95, 100), ba=(-95, -100), dy=-1)],
    "fist pump": [K(0.22, fa=(160, 10)), K(0.22, fa=(90, 100))],
    "look up": [K(1.6, hy=-1, hx=-1, fa=(4, 0), ba=(-4, 0)), K(1.6, hy=-1, hx=0, fa=(6, 0), ba=(-6, 0))],
    "look down": [K(1.6, hy=2, hx=1, lean=1), K(1.6, hy=2, hx=1, lean=1, fa=(10, 4))],
    "carry": [K(0.5, fa=(172, 0), ba=(-172, 0), crouch=1), K(0.5, fa=(170, 4), ba=(-170, -4), crouch=0, dy=0)],
    "throw": [K(0.35, fa=(-140, 0), lean=-1), K(0.08, fa=(110, 0), lean=2), K(0.9, fa=(70, 0), lean=1)],
    "dig": [K(0.32, fa=(170, 20), ba=(160, 20), lean=-1), K(0.12, fa=(40, 0), ba=(30, 0), lean=2, crouch=1)],
    "drink": [K(0.4, fa=(80, 40)), K(1.4, fa=(105, 140), hx=-1, hy=-1)],
    "read": [K(1.5, fa=(70, 60), ba=(60, 70), hy=1), K(1.5, fa=(72, 58), ba=(62, 68), hy=1, hx=1)],
    "push": [K(0.4, lean=3, fa=(90, 0), ba=(85, 0), fl=20, bl=-30), K(0.4, lean=3, fa=(88, 0), ba=(86, 0), fl=24, bl=-26, dy=0)],
    "pull": [K(0.4, lean=-2, fa=(80, 0), ba=(75, 0), fl=28, bl=-12), K(0.4, lean=-3, fa=(78, 0), ba=(74, 0), fl=30, bl=-10)],
    "salute": [K(0.3), K(1.6, fa=(140, 150))],
    "laugh": [K(0.12, fa=(20, 95), ba=(-10, 95), hy=-1, dy=-1), K(0.12, fa=(22, 92), ba=(-10, 92), hy=0, dy=0)],
    "sob": [K(0.3, fa=(150, 60), ba=(145, 64), crouch=1, hy=1), K(0.3, fa=(146, 64), ba=(142, 66), crouch=1, hy=1, dy=0)],
    "victory": [K(0.3, fa=(178, 0), ba=(-30, -50)), K(0.6, fa=(176, 2), ba=(-30, -50), dy=-1)],
    "offer": [K(0.5, fa=(60, 30)), K(1.2, fa=(85, -20), lean=1)],
    "shiver": [K(0.06, fa=(40, 100), ba=(30, 100), hx=1), K(0.06, fa=(40, 100), ba=(30, 100), hx=0, dy=0)],
    "stop": [K(1.0, fa=(90, 80), lean=-1), K(1.0, fa=(92, 78), lean=-1)],
    "hands up": [K(0.8, fa=(150, 10), ba=(-150, -10)), K(0.8, fa=(146, 14), ba=(-146, -14), dy=0)],
    "idea": [K(0.25, fa=(60, 60)), K(1.2, fa=(168, 0), dy=-1)],
    "listen": [K(1.5, fa=(130, 140), hx=-1), K(1.5, fa=(130, 142), hx=-1)],
    "stumble": [K(0.18, lean=3, fa=(120, 0), ba=(-120, 0), fl=30), K(0.18, lean=1, fa=(90, 30), ba=(-150, 0), bl=-30)],
    "toast": [K(0.4, fa=(80, 40)), K(1.2, fa=(140, 30))],
    "clap": [K(0.12, fa=(80, 40), ba=(70, 50)), K(0.12, fa=(62, 60), ba=(52, 70))],
    "kick": [K(0.4), K(0.1, fl=85, lean=-2), K(0.5, fl=12)],
    "punch": [K(0.18, fa=(60, 95)), K(0.07, fa=(92, 0), lean=2), K(0.45, fa=(80, 20), lean=1)],
    "proud": [K(1.5, fa=(35, -110), ba=(-35, 110), lean=-1, dy=0), K(1.5, fa=(35, -110), ba=(-35, 110), lean=-1, hx=-1)],
    "shy": [K(1.5, fa=(-30, -30), ba=(-20, -40), hy=1, hx=1), K(1.5, fa=(-28, -32), ba=(-20, -40), hy=1)],
    "scratch": [K(0.2, fa=(165, 120)), K(0.2, fa=(160, 128))],
    "reach": [K(0.6, fa=(115, 0), lean=2, dy=-1), K(0.6, fa=(118, 0), lean=2, dy=0)],
    "balance": [K(0.4, fa=(90, 0), ba=(-90, 0), lean=1), K(0.4, fa=(80, 10), ba=(-100, 0), lean=-1)],
    "swoon": [K(1.0, fa=(110, 120), ba=(100, 125), hx=-1), K(1.0, fa=(112, 118), ba=(102, 122), hx=0, dy=-1)],
    "refuse": [K(0.2, fa=(40, 100), ba=(30, 100), hx=-1), K(0.2, fa=(40, 100), ba=(30, 100), hx=1)],
    "wait": [K(0.3, fa=(40, 100), ba=(30, 100), fl=8), K(0.3, fa=(40, 100), ba=(30, 100), fl=2)],
    "yawn": [K(0.8, fa=(150, 20), ba=(-150, -20), hy=-1), K(0.8, fa=(145, 30), ba=(-145, -30), hy=-1)],
    "dead": [K(2.0), K(2.0)],
    # ---- gestos ampliados
    "nod": [K(0.25, hy=0), K(0.25, hy=1, hx=1), K(0.25, hy=0), K(0.25, hy=1, hx=1), K(1.0)],
    "shake head": [K(0.18, hx=-1), K(0.18, hx=1), K(0.18, hx=-1), K(0.18, hx=1), K(0.8, hx=0)],
    "shush": [K(1.5, fa=(140, 110), hx=0), K(1.5, fa=(138, 112), hx=1)],
    "whisper": [K(1.2, fa=(120, 120), lean=1, hx=1), K(1.2, fa=(122, 118), lean=1, hx=1, hy=1)],
    "cross arms": [K(1.6, fa=(40, 100), ba=(30, 100)), K(1.6, fa=(42, 98), ba=(32, 98), hx=-1)],
    "hands on hips": [K(1.6, fa=(35, -110), ba=(-35, 110)), K(1.6, fa=(35, -110), ba=(-35, 110), hx=1)],
    "point up": [K(0.3, fa=(175, 0), hy=-1), K(1.2, fa=(172, 4), hy=-1, dy=0)],
    "point down": [K(0.3, fa=(40, 0), hy=1, lean=1), K(1.2, fa=(38, 0), hy=1, lean=1)],
    "point back": [K(0.3, fa=(-80, -40), hx=-1), K(1.2, fa=(-84, -36), hx=-1)],
    "count fingers": [K(0.35, fa=(100, 60), ba=(70, 70)), K(0.35, fa=(104, 56), ba=(74, 66), hy=1)],
    "write": [K(0.15, fa=(70, 40), hy=1, lean=1), K(0.15, fa=(74, 34), hy=1, lean=1)],
    "type": [K(0.1, fa=(60, 40), ba=(50, 40), hy=1, lean=1), K(0.1, fa=(62, 36), ba=(48, 44), hy=1, lean=1)],
    "phone call": [K(1.5, fa=(130, 140), hx=-1), K(1.5, fa=(130, 142), hx=-1, hy=1)],
    "hug": [K(1.2, fa=(80, 60), ba=(70, 70), lean=1), K(1.2, fa=(82, 58), ba=(72, 68), lean=1, dy=-1)],
    "high five": [K(0.3, fa=(100, 0)), K(0.12, fa=(140, 10), lean=1), K(1.0, fa=(135, 10), lean=1)],
    "handshake": [K(0.25, fa=(70, 10), lean=1), K(0.25, fa=(78, 0), lean=1, dy=-1)],
    "beg": [K(0.6, fl=70, bl=-60, crouch=4, fa=(100, 60), ba=(90, 70), hy=-1), K(0.6, fl=70, bl=-60, crouch=4, fa=(104, 56), ba=(94, 66), hy=-1)],
    "curtsy": [K(0.5), K(1.2, crouch=2, fa=(30, -20), ba=(-30, 20), hy=1, lean=1), K(0.5)],
    "tip hat": [K(0.4, fa=(160, 140)), K(0.8, fa=(150, 120), hy=1, lean=1), K(0.6)],
    "peek": [K(1.0, lean=3, hx=2, crouch=1, fa=(60, 60)), K(1.0, lean=3, hx=3, crouch=1, fa=(60, 60))],
    "hide": [K(0.8, crouch=5, fl=60, bl=-40, fa=(170, 150), ba=(-170, -150), hy=2), K(0.8, crouch=5, fl=60, bl=-40, fa=(168, 152), ba=(-168, -152), hy=2, hx=1)],
    "faint": [K(0.5, lean=-2, fa=(120, 0), ba=(-120, 0)), K(2.0)],
    "stomp": [K(0.2, fl=40, dy=-1, fa=(20, 80), ba=(-20, -80)), K(0.1, fl=0, dy=0, fa=(20, 80), ba=(-20, -80)), K(0.3)],
    "march": [K(0.25, fl=40, bl=-10, fa=(70, 60), ba=(-40, 0), dy=-1), K(0.25, fl=-10, bl=40, fa=(-40, 0), ba=(70, 60))],
    "skip": [K(0.18, fl=50, bl=-20, dy=-4, fa=(120, 0), ba=(-40, 0)), K(0.18, fl=-20, bl=50, dy=0, fa=(-40, 0), ba=(120, 0))],
    "sway": [K(0.8, lean=1, hx=1, fa=(20, 10), ba=(-10, -5)), K(0.8, lean=-1, hx=-1, fa=(10, 5), ba=(-20, -10))],
    "wipe sweat": [K(0.3, fa=(160, 100)), K(0.4, fa=(165, 130), hx=1), K(0.8, fa=(10, 6))],
    "sigh": [K(0.6, dy=-1, fa=(10, 10), ba=(-10, -10)), K(1.2, dy=1, crouch=1, fa=(2, 0), ba=(-2, 0), hy=1)],
    "relax": [K(1.6, fa=(165, 160), ba=(-165, -160), lean=-1), K(1.6, fa=(165, 160), ba=(-165, -160), lean=-1, hx=-1)],
    "fan": [K(0.15, fa=(100, 120)), K(0.15, fa=(100, 90))],
    "power up": [K(0.3, crouch=2, fa=(30, 40), ba=(-30, -40)), K(0.15, crouch=1, fa=(20, 30), ba=(-20, -30), dy=-1)],
    "charge": [K(0.1, fl=44, bl=-40, fa=(95, 0), ba=(-60, 90), lean=3, dy=-1), K(0.1, fl=-40, bl=44, fa=(95, 0), ba=(-50, 90), lean=3)],
    "dodge": [K(0.2, lean=-3, hx=-2, fa=(60, 80), ba=(-60, -80), crouch=1), K(1.0, lean=-2, hx=-1, fa=(50, 80), ba=(-50, -80))],
    "climb": [K(0.25, fa=(170, 0), ba=(140, 20), fl=40, bl=-10, dy=-1), K(0.25, fa=(140, 20), ba=(170, 0), fl=-10, bl=40)],
    "swim": [K(0.3, fa=(160, 0), ba=(40, 0), lean=3), K(0.3, fa=(40, 0), ba=(160, 0), lean=3, dy=-1)],
    "float": [K(1.0, dy=-4, fa=(60, 20), ba=(-60, -20), fl=10, bl=-10), K(1.0, dy=-6, fa=(64, 16), ba=(-64, -16), fl=12, bl=-8)],
    "meditate": [K(2.0, fl=90, bl=88, crouch=5, fa=(30, 90), ba=(-30, -90)), K(2.0, fl=90, bl=88, crouch=5, fa=(30, 90), ba=(-30, -90), dy=-1)],
    "pick up": [K(0.6, lean=3, crouch=3, fa=(30, 0), hy=2), K(0.6, lean=0, crouch=0, fa=(80, 40))],
    "plant": [K(1.0, crouch=4, fl=70, bl=-60, fa=(40, 10), lean=2, hy=2), K(1.0, crouch=4, fl=70, bl=-60, fa=(36, 14), lean=2, hy=2)],
    "pull lever": [K(0.4, fa=(130, 0), lean=-1), K(0.2, fa=(60, 0), lean=1, crouch=1), K(0.8, fa=(60, 0))],
    "open chest": [K(0.6, crouch=3, fa=(70, 20), ba=(60, 20), lean=2), K(0.4, crouch=2, fa=(130, 10), ba=(120, 10), lean=0)],
    "juggle": [K(0.2, fa=(100, 40), ba=(80, 50)), K(0.2, fa=(80, 50), ba=(100, 40))],
    "hammer": [K(0.3, fa=(170, 20), lean=-1), K(0.1, fa=(60, 0), lean=2, crouch=1), K(0.4, fa=(60, 0), lean=1)],
    "search": [K(1.0, fa=(90, 30), lean=2, hy=1), K(1.0, fa=(80, 30), lean=2, hy=1, hx=1)],
    "look around": [K(0.6, hx=-2), K(0.4, hx=0), K(0.6, hx=2), K(0.4, hx=0)],
    "bounce": [K(0.2, dy=-3, crouch=0, fa=(30, 20), ba=(-30, -20)), K(0.2, dy=0, crouch=1, fa=(20, 10), ba=(-20, -10))],
    "spin": [K(0.25, fa=(90, 0), ba=(-90, 0)), K(0.25, fa=(80, 10), ba=(-80, -10), dy=-1)],
    "cower": [K(0.12, crouch=3, fa=(140, 140), ba=(-140, -140), hx=1, hy=1), K(0.12, crouch=3, fa=(140, 140), ba=(-140, -140), hx=0, hy=1)],
    "flee": [K(0.11, fl=44, bl=-40, fa=(130, 20), ba=(-140, -20), lean=2, dy=-1), K(0.11, fl=-40, bl=44, fa=(140, 10), ba=(-130, -30), lean=2)],
}
POSE_WORDS = {
    "standing": "stand", "idle": "stand", "hello": "wave", "waving": "wave", "hi": "wave", "goodbye": "wave", "wave both": "wave",
    "thinking": "think", "wonder": "think", "wondering": "think", "pointing": "point", "explain": "present", "explaining": "present",
    "show": "present", "showing": "present", "confused": "shrug", "dunno": "shrug", "celebrate": "cheer", "celebrating": "cheer",
    "win": "cheer", "surprised": "shocked", "scared": "shocked", "panic": "shocked", "crying": "sob", "cry": "sob", "depressed": "sad",
    "regret": "facepalm", "holding": "hold", "walking": "walk", "running": "run", "rush": "run", "sitting": "sit", "sit sad": "sit",
    "sit cheer": "sit", "sit phone": "sit", "fight": "attack", "slash": "attack", "strike": "attack", "swing": "attack",
    "battle": "attack", "defend": "block", "guard up": "block", "shield up": "block", "magic": "cast",
    "spell": "cast", "casting": "cast", "kneeling": "kneel", "crouch": "kneel", "crouching": "kneel", "hug knees": "kneel",
    "lonely": "kneel", "jumping": "jump", "hop": "jump", "dancing": "dance", "sneaking": "sneak", "steal": "sneak", "stealing": "sneak",
    "sleep": "lie", "sleeping": "lie", "lying": "lie", "tired": "lie", "rest": "lie", "counting": "count", "begging": "pray",
    "hope": "pray", "praying": "pray", "tantrum": "rage", "angry dance": "rage", "strong": "flex", "fist": "fist pump",
    "staring up": "look up", "ashamed": "look down", "lift": "carry", "carrying": "carry", "toss": "throw", "throwing": "throw",
    "mining": "dig", "digging": "dig", "drinking": "drink", "potion drink": "drink", "reading": "read",
    "study": "read", "pushing": "push", "pulling": "pull", "respect": "salute", "laughing": "laugh", "lol": "laugh",
    "sobbing": "sob", "triumph": "victory", "victorious": "victory", "give": "offer", "giving": "offer", "pay": "offer",
    "paying": "offer", "buy": "offer", "cold": "shiver", "freezing": "shiver", "halt": "stop", "surrender": "hands up",
    "robbed": "hands up", "bright idea": "idea", "eureka": "idea", "listening": "listen", "trip": "stumble", "tripping": "stumble",
    "cheers": "toast", "clapping": "clap", "applause": "clap", "kicking": "kick", "punching": "punch", "hit": "punch",
    "proud": "proud", "chest out": "proud", "shy": "shy", "puzzled": "scratch", "grab": "reach", "grabbing": "reach",
    "wobble": "balance", "in love": "swoon", "no way": "refuse", "waiting": "wait", "bored": "yawn", "stretch": "yawn",
    "defeated": "dead", "game over": "dead", "fainted": "dead", "ko": "dead", "run away": "flee", "escape": "flee",
    "fleeing": "flee", "thumbs": "hold", "thumbs up": "hold", "hands up": "hands up", "fist pump": "fist pump",
    "look up": "look up", "look down": "look down", "jab": "punch",
    "nodding": "nod", "gossip": "whisper", "arms crossed": "cross arms", "unimpressed": "cross arms", "boss pose": "hands on hips", "up there": "point up", "number one": "point up", "listing": "count fingers", "writing": "write", "signing": "write", "typing": "type", "calling": "phone call",
    "hugging": "hug", "high-five": "high five", "shake hands": "handshake",
    "pleading": "beg", "bowing": "curtsy", "peeking": "peek", "hiding": "hide",
    "fainting": "faint", "collapse": "faint", "stomping": "stomp", "marching": "march", "skipping": "skip", "chill": "sway",
    "vibing": "sway", "sweating": "wipe sweat", "phew": "wipe sweat", "sighing": "sigh", "relaxing": "relax", "fanning": "fan", "powering up": "power up", "aura": "power up", "charging": "charge", "rush attack": "charge",
    "dodging": "dodge", "climbing": "climb", "swimming": "swim", "floating": "float", "levitate": "float",
    "meditating": "meditate", "zen": "meditate", "picking up": "pick up", "planting": "plant", "invest seed": "plant", "opening chest": "open chest", "juggling": "juggle", "multitask": "juggle", "hammering": "hammer", "building": "hammer",
    "searching": "search", "looking for": "search", "investigate": "search", "looking around": "look around", "bouncing": "bounce", "spinning": "spin", "twirl": "spin", "cowering": "cower", "terrified": "cower",
}
DEFAULT_FACE = {"wave": "happy", "cheer": "happy", "point": "happy", "present": "happy", "hold": "happy", "shocked": "shocked",
                "sad": "sad", "facepalm": "sad", "shrug": "worried", "think": "neutral", "run": "worried", "attack": "determined",
                "block": "determined", "cast": "determined", "jump": "happy", "dance": "happy", "sneak": "sly", "lie": "sleepy",
                "rage": "angry", "flex": "smug", "fist pump": "happy", "victory": "happy", "laugh": "laugh", "sob": "cry",
                "pray": "worried", "shiver": "worried", "hands up": "scared", "idea": "happy", "stumble": "shocked",
                "toast": "happy", "clap": "happy", "proud": "smug", "shy": "blush", "swoon": "love", "refuse": "angry",
                "yawn": "sleepy", "dead": "dizzy", "flee": "scared", "kneel": "sad", "look down": "sad", "count": "greedy",
                "offer": "happy", "bow": "happy", "punch": "angry", "kick": "angry", "salute": "determined", "dig": "determined",
                "carry": "determined", "push": "determined", "pull": "determined", "look up": "neutral", "drink": "happy",
                "nod": "happy", "shake head": "skeptical", "shush": "sly", "whisper": "sly", "cross arms": "skeptical",
                "hands on hips": "smug", "point up": "happy", "count fingers": "neutral", "write": "determined",
                "type": "determined", "phone call": "neutral", "hug": "happy", "high five": "happy", "handshake": "happy",
                "beg": "worried", "curtsy": "happy", "tip hat": "happy", "peek": "sly", "hide": "scared", "faint": "dizzy",
                "stomp": "angry", "march": "determined", "skip": "happy", "sway": "cool", "wipe sweat": "worried",
                "sigh": "sad", "relax": "cool", "fan": "worried", "power up": "determined", "charge": "angry",
                "dodge": "shocked", "climb": "determined", "swim": "determined", "float": "happy", "meditate": "sleepy",
                "pick up": "happy", "plant": "happy", "pull lever": "determined", "open chest": "greedy", "juggle": "worried",
                "hammer": "determined", "search": "skeptical", "look around": "worried", "bounce": "happy", "spin": "happy",
                "cower": "scared"}

FACES = {"neutral", "happy", "sad", "shocked", "worried", "angry", "smug", "cool", "cry", "love", "dizzy", "evil", "sleepy",
         "determined", "laugh", "greedy", "blush", "sly", "scared", "wink", "skeptical", "tongue"}
FACE_WORDS = {"smile": "happy", "smiling": "happy", "glad": "happy", "excited": "happy", "joy": "happy", "upset": "sad",
              "unhappy": "sad", "amazed": "shocked", "wow": "shocked", "surprise": "shocked", "nervous": "worried",
              "anxious": "worried", "stressed": "worried", "afraid": "scared", "fear": "scared", "terrified": "scared",
              "mad": "angry", "furious": "angry", "grumpy": "angry", "confident": "smug", "smirk": "smug", "sunglasses": "cool",
              "chill": "cool", "tears": "cry", "lovestruck": "love", "hearts": "love", "knocked out": "dizzy", "confused face": "dizzy",
              "wicked": "evil", "villain": "evil", "sleepy": "sleepy", "focused": "determined", "serious": "determined",
              "laughing face": "laugh", "money eyes": "greedy", "rich": "greedy", "embarrassed": "blush", "sneaky": "sly",
              "doubt": "skeptical", "suspicious": "skeptical", "silly": "tongue", "joke": "tongue", "cheeky": "wink"}

CHARS = ["king", "queen", "knight", "skeleton", "goblin", "wizard", "thief", "merchant", "banker", "dwarf", "villager",
         "guard", "friend", "elf", "witch", "pirate", "ninja", "bard", "chef", "jester", "priest", "archer", "mummy",
         "zombie", "vampire", "princess", "orc", "farmer",
         "slime", "ghost", "bat", "rat", "dragon", "mimic", "spider", "snake", "wolf", "imp", "eye", "shroom", "cat", "golem"]
MONSTERS = {"slime", "ghost", "bat", "rat", "dragon", "mimic", "spider", "snake", "wolf", "imp", "eye", "shroom", "cat", "golem"}
FLYING = {"ghost", "bat", "imp", "eye"}
CHAR_WORDS = {"monarch": "king", "lord": "king", "ruler": "king", "emperor": "king", "princess": "queen", "lady": "queen",
              "paladin": "knight", "soldier": "guard", "warrior": "knight", "bones": "skeleton", "undead": "skeleton",
              "zombie": "skeleton", "debt collector": "skeleton", "orc": "goblin", "trader": "merchant", "shopkeeper": "merchant",
              "vendor": "merchant", "seller": "merchant", "mage": "wizard", "sorcerer": "wizard", "sage": "wizard",
              "advisor": "wizard", "mentor": "wizard", "rogue": "thief", "bandit": "thief", "scammer": "thief", "robber": "thief",
              "pickpocket": "thief", "tax collector": "banker", "lender": "banker", "loan shark": "banker", "landlord": "banker",
              "boss": "dragon", "final boss": "dragon", "inflation": "dragon", "monster": "slime", "blob": "slime",
              "spirit": "ghost", "phantom": "ghost", "vampire": "bat", "miner": "dwarf", "peasant": "villager", "npc": "villager",
              "neighbor": "friend", "neighbour": "friend", "rival": "friend", "partner": "friend", "companion": "friend",
              "trap chest": "mimic", "scam chest": "mimic", "fake chest": "mimic", "rats": "rat", "mouse": "rat",
              "ranger": "archer", "hunter": "archer", "elven": "elf", "hag": "witch", "sorceress": "witch", "captain": "pirate",
              "assassin": "ninja", "spy": "ninja", "musician": "bard", "singer": "bard", "influencer": "bard", "cook": "chef",
              "innkeeper": "chef", "baker": "chef", "fool": "jester", "clown": "jester", "cleric": "priest", "monk": "priest",
              "healer": "priest", "lich": "mummy", "pharaoh": "mummy", "walker": "zombie", "dracula": "vampire",
              "bloodsucker": "vampire", "tusk": "orc", "brute": "orc", "peasant farmer": "farmer", "worker": "farmer",
              "tarantula": "spider", "serpent": "snake", "cobra": "snake", "werewolf": "wolf", "devil": "imp", "demon": "imp",
              "watcher": "eye", "big brother": "eye", "mushroom monster": "shroom", "kitty": "cat", "pet": "cat",
              "stone giant": "golem", "giant": "golem", "titan": "golem", "recession": "golem", "market crash": "golem"}

PLACES = {"throne", "dungeon", "treasury", "tavern", "market", "castle", "forest", "cave", "library", "bank", "graveyard",
          "lava", "village", "inn", "mine", "void", "shop", "dawn",
          "harbor", "desert", "snow", "swamp", "ruins", "sky", "underwater", "lab", "arena", "farm", "space", "sewer",
          "battlements", "guild", "casino", "forge", "tomb", "ice",
          "beach", "mountain", "bridge", "waterfall", "cathedral", "academy", "kitchen", "city", "deck", "airship",
          "observatory", "carnival"}
PLACE_WORDS = {"throne room": "throne", "palace": "throne", "court": "throne", "hall": "throne", "prison": "dungeon",
               "cell": "dungeon", "jail": "dungeon", "corridor": "dungeon", "crypt": "dungeon", "vault": "treasury",
               "treasure room": "treasury", "hoard": "treasury", "pub": "tavern", "bar": "tavern", "restaurant": "tavern",
                "cafe": "tavern", "bazaar": "market", "street": "market", "fair": "market",
               "castle walls": "castle", "night": "castle", "outside": "forest", "woods": "forest", "nature": "forest",
               "park": "forest", "cavern": "cave", "tower": "library", "study room": "library", 
               "guild bank": "bank", "temple": "bank", "trading": "bank", "stock market": "bank",
               "cemetery": "graveyard", "grave": "graveyard", "boss room": "lava", "lair": "lava", "volcano": "lava",
               "hell": "lava", "town": "village", "home": "inn", "house": "inn", "bedroom": "inn", "room": "inn", "mines": "mine",
               "plain": "void", "dark": "void", "black": "void", "store": "shop", "potion shop": "shop", "sunrise": "dawn",
               "morning": "dawn", "hill": "dawn", "meadow": "dawn",  "freedom": "dawn",
               "airport": "dawn", "day": "dawn",
               "port": "harbor", "docks": "harbor", "sea port": "harbor", "pier": "harbor", "dunes": "desert", "sand": "desert",
               "winter": "snow", "snowy": "snow", "bog": "swamp", "marsh": "swamp", "jungle": "ruins", "ancient temple": "ruins",
               "clouds": "sky", "heaven": "sky", "floating island": "sky", "sea": "underwater", "ocean": "underwater",
               "laboratory": "lab", "alchemy": "lab", "potion lab": "lab", "colosseum": "arena", "stadium": "arena",
               "field": "farm", "fields": "farm", "countryside": "farm", "barn": "farm", "moon": "space", "to the moon": "space",
               "stars": "space", "galaxy": "space", "drain": "sewer", "underground": "sewer", "rooftop": "battlements",
               "walls": "battlements", "tower top": "battlements", "job board": "guild", "guild hall": "guild",
               "workplace": "guild", "office": "guild", "gambling": "casino", "gambling den": "casino", "betting": "casino",
               "smithy": "forge", "blacksmith": "forge", "workshop": "forge", "factory": "forge", "pyramid": "tomb",
               "crypt of gold": "tomb", "frozen": "ice", "ice cave": "ice", "glacier": "ice",
               "shore": "beach", "island": "beach", "vacation": "beach", "holiday": "beach", "peak": "mountain",
               "summit": "mountain", "cliff": "mountain", "rope bridge": "bridge", "chasm": "bridge", "falls": "waterfall",
               "church": "cathedral", "chapel": "cathedral", "school": "academy", "university": "academy",
               "classroom": "academy", "cooking": "kitchen", "castle kitchen": "kitchen", "capital": "city",
               "downtown": "city", "streets": "city", "ship deck": "deck", "on board": "deck", "zeppelin": "airship",
               "flying ship": "airship", "stargazing": "observatory", "telescope room": "observatory", "fair": "carnival",
               "festival": "carnival", "circus": "carnival"}

EMOJIS = ["emoji smile", "emoji laugh", "emoji cry", "emoji angry", "emoji shock", "emoji love", "emoji cool", "emoji think",
          "emoji money", "emoji sleep", "emoji sweat", "emoji evil", "emoji dizzy", "emoji sick", "emoji wink", "emoji tongue",
          "emoji sad", "emoji party"]
GEM_COLORS = {"ruby": "red", "sapphire": "blue", "emerald": "green", "amethyst": "purple", "diamond": "white", "topaz": "orange"}
POTION_COLORS = {"health potion": "red", "mana potion": "blue", "poison": "green", "elixir": "gold", "love potion": "pink"}
FRAME2 = {k for k in art.SPR if k.endswith("2") and k[:-1] in art.SPR}
PROPS = sorted(set(art.SPR) - FRAME2 | {"coin", "money rain"} | set(EMOJIS) | set(GEM_COLORS) | set(POTION_COLORS))
PROP_WORDS = {
    "coins": "coin", "gold coin": "coin", "money": "coin", "dollar": "coin", "dollars": "coin", "euro": "coin", "euros": "coin",
    "gold": "gold pile", "treasure": "chest", "loot": "chest", "savings": "chest", "inventory": "chest", "bag": "money bag",
    "sack": "money bag", "piggy": "piggy bank", "blade": "sword", "weapon": "sword", "armor": "shield", "protection": "shield",
    "insurance": "shield", "emergency fund": "shield", "unlock": "key", "letter": "scroll", "quest": "scroll", "plan": "map",
    "budget": "scroll", "spellbook": "book", "knowledge": "book", "education": "book", "potion": "health potion",
    "gems": "ruby", "jewel": "ruby", "jewels": "ruby", "investment": "gem", "stocks": "chart up", "stock": "chart up",
    "crown jewels": "crown", "wedding": "ring", "time": "hourglass", "patience": "hourglass", "balance": "scale",
    "justice": "scale", "law": "scale", "light": "candle", "lamp": "lantern", "flame": "torch", "death": "skull",
    "danger": "skull", "scam": "skull", "love": "heart", "health": "heart", "life": "heart", "hp": "hp bar", "lives": "hp bar",
    "heartbreak": "broken heart", "loss": "broken heart", "favorite": "star", "xp": "star", "burn": "fire", "burning": "fire",
    "crash": "bomb", "explosion": "boom", "power": "lightning", "energy": "lightning", "gamble": "dice", "gambling": "dice",
    "luck": "dice", "casino": "cards", "poker": "cards", "lottery": "dice", "win": "trophy", "prize": "trophy", "award": "medal",
    "goal": "flag", "milestone": "flag", "home": "house", "mortgage": "house", "rent": "house", "real estate": "house",
    "kingdom": "castle", "empire": "castle", "camp": "tent", "groceries": "cart", "food": "bread", "meal": "ham",
    "mushrooms": "mushroom", "fruit": "apple", "drink": "beer", "beer mug": "beer", "ale": "beer", "trap": "spikes",
    "career": "ladder", "promotion": "ladder", "climb": "ladder", "opportunity": "door", "sleep": "bed", "work": "anvil",
    "job": "anvil", "craft": "hammer", "tool": "hammer", "tools": "hammer", "side hustle": "pickaxe", "grind": "pickaxe",
    "wand": "staff", "crystal ball": "orb", "future": "orb", "prediction": "orb", "math": "calculator", "taxes": "receipt",
    "tax": "receipt", "bill": "receipt", "bills": "receipt", "invoice": "receipt", "card": "credit card", "credit": "credit card",
    "debt": "chain", "loan": "contract", "banknote": "cash", "banknotes": "cash", "salary": "cash", "paycheck": "cash",
    "income": "cash", "purse": "wallet", "guild bank": "bank", "store": "shop", "stall": "shop", "discount": "price tag",
    "sale": "price tag", "price": "price tag", "interest": "percent", "inflation": "percent", "rate": "percent",
    "growth": "chart up", "profit": "arrow up", "up": "arrow up", "down": "arrow down", "drop": "arrow down",
    "yes": "check", "correct": "check", "no": "cross", "wrong": "cross", "mistake": "cross", "why": "question",
    "alert": "exclamation", "deadline": "clock", "month": "calendar", "year": "calendar", "idea": "lightbulb",
    "locked": "lock", "security": "lock", "stacks": "coin stack", "pile": "gold pile", "riches": "gold pile",
    "wealth": "gold pile", "vampire bat": "bat", "mouse": "rat", "spirit": "ghost", "mail": "envelope", "signpost": "signpost",
    "crossroads": "signpost", "decision": "signpost", "keg": "barrel", "box": "crate", "grave": "tombstone",
    "crystals": "crystal", "brew": "cauldron", "agreement": "contract", "deal": "contract", "emblem": "banner",
    "chart": "chart up", "graph": "chart up", "crash chart": "chart down", "like": "thumbs up", "dislike": "thumbs down",
    "magic": "sparkles", "shine": "sparkles", "kaboom": "boom", "caution": "warning", "risk": "warning", "100": "hundred",
    "sleepy": "zzz", "talk": "speech", "chat": "speech", "egg": "dragon egg", "gateway": "portal", "teleport": "portal",
    "compound interest": "money rain", "rain of coins": "money rain", "jackpot": "money rain", "smartphone": "phone",
    "computer": "laptop", "online": "laptop", "emoji": "emoji smile", "smiley": "emoji smile", "lol": "emoji laugh",
    "skull emoji": "skull", "money face": "emoji money", "party": "emoji party", "mana": "mana potion", "hp potion": "health potion",
    "fake treasure": "mimic", "pickpocket": "money bag",
    "gold bars": "gold bar", "bullion": "gold bar", "ingot": "gold bar", "pearls": "pearl", "notification": "bell",
    "music": "music note", "song": "lute", "guitar": "lute", "archery": "bow", "arrows": "arrow", "target hit": "arrow",
    "necklace": "amulet", "charm": "amulet", "talisman": "amulet", "rune stone": "rune", "secret": "rune", "royal": "scepter",
    "cup": "goblet", "chalice": "goblet", "feather": "quill", "pen": "quill", "signature": "quill", "sign": "quill",
    "counting": "abacus", "accounting": "ledger", "records": "ledger", "strongbox": "safe", "vault door": "safe",
    "poster": "wanted", "bounty": "wanted", "job board": "notice", "jobs": "notice", "board": "notice", "news": "notice",
    "boat": "ship", "sailing": "ship", "trade route": "ship", "stuck": "anchor", "seafood": "fish", "milk": "cheese",
    "bottle": "wine", "dessert": "cake", "birthday": "cake", "slice": "pie", "share": "pie", "eggs": "egg", "vegetable": "carrot",
    "veggies": "carrot", "grain": "wheat", "harvest": "wheat", "crop": "wheat", "seeds": "seed bag", "plant": "sapling",
    "seedling": "sapling", "compound growth": "money tree", "passive income": "money tree", "dividends": "money tree",
    "to the moon": "rocket", "launch": "rocket", "skyrocket": "rocket", "night": "moon", "sunny": "sun", "weather": "cloud",
    "storm": "storm cloud", "recession": "storm cloud", "crash storm": "storm cloud", "hope": "rainbow", "freeze": "snowflake",
    "frozen": "snowflake", "rainy day": "umbrella", "coverage": "umbrella", "bull market": "bull", "bullish": "bull",
    "bear market": "bear", "bearish": "bear", "slow": "snail", "slowly": "snail", "steady": "turtle", "fast": "rabbit",
    "quick": "rabbit", "present": "gift", "bonus": "gift", "reward": "gift", "celebration": "balloon", "first aid": "medkit",
    "health insurance": "medkit", "hospital": "medkit", "medicine": "pill", "drugs": "pill", "travel": "carriage",
    "commute": "carriage", "car": "carriage", "bag pack": "backpack", "items": "backpack", "speed": "boots",
    "headgear": "helmet", "defense": "armor", "tnt": "dynamite", "games": "gamepad", "video game": "gamepad",
    "experience": "xp bar", "progress": "xp bar", "mana bar": "mp bar", "save": "floppy", "save game": "floppy",
    "charge": "battery", "low battery": "battery", "dog": "bone", "jail": "cage", "trapped": "cage", "snare": "bear trap",
    "thinking": "thought", "dream": "thought", "click": "cursor", "lucky": "horseshoe", "four leaf clover": "clover",
    "knife": "dagger", "backstab": "dagger", "announcement": "trumpet", "fanfare": "trumpet",
}
for _e in EMOJIS:
    PROP_WORDS.setdefault(_e.split()[1] + " emoji", _e)
GROUND_PROPS = {"chest", "chest open", "mimic", "house", "castle", "tent", "cart", "barrel", "crate", "tombstone", "anvil", "bed",
                "door", "ladder", "signpost", "cauldron", "gold pile", "bank", "shop", "spikes", "portal", "dragon egg"}
WEAK = {"up", "down", "no", "yes", "work", "time", "light", "power", "life", "love", "home", "box", "plan", "card", "win",
        "food", "drink", "bill", "rate", "price", "sale", "tool", "danger", "goal", "deal", "future", "magic", "chart", "graph",
        "month", "year", "talk", "chat", "pile", "like", "money", "credit", "loss", "gold", "time", "grind", "climb", "luck"}


@dataclass
class Scene:
    pose: str = "stand"
    pose2: str = ""
    face: str = ""
    face2: str = ""
    npc: str = ""
    props: list[str] = field(default_factory=list)
    text: str = ""
    place: str = ""
    hero: bool = True
    pose_set: bool = False
    raw_text: str = ""


def parse(spec: str) -> Scene:
    """Convierte la marca [VISUAL: ...] en una escena. Tolera mayúsculas, comas, barras y palabras sueltas."""
    sc = Scene()
    quoted = re.findall(r"[\"“”«»]([^\"“”«»]{1,48})[\"“”«»]", spec)
    if quoted:
        sc.raw_text = quoted[0].strip()
        sc.text = sc.raw_text.upper()
    rest = re.sub(r"[\"“”«»][^\"“”«»]*[\"“”«»]", " ", spec).lower()
    if re.search(r"\bno hero\b|\bwithout hero\b|\bonly\b", rest):
        sc.hero = False
        rest = re.sub(r"\bno hero\b|\bwithout hero\b|\bonly\b", " ", rest)
    parts = [p.strip() for p in re.split(r"[|,;/]+", rest) if p.strip()]
    for part in parts:
        part = re.sub(r"^(pose|face|bg|place|background|props?|text|npc|who)\s*:\s*", "", part)
        count = 1
        m = re.match(r"^(\d+)\s*x?\s+(.+)$", part)
        if m:
            count, part = min(int(m.group(1)), 5), m.group(2)
        last = part == parts[-1].strip()
        tokens = [part] + ([] if len(part.split()) == 1 else
                           [" ".join(part.split()[i:i + 2]) for i in range(len(part.split()) - 1)] + part.split())
        used: set[str] = set()
        for tok in tokens:
            tok = tok.strip(" .:-!?")
            if not tok or any(w in used for w in tok.split()):
                continue
            hit = _classify(sc, tok, count, whole=(tok == part), last=last and tok == part)
            if hit:
                used.update(tok.split())
                if tok == part:
                    break
    if sc.pose == "hold" and not sc.props:
        sc.props = ["money bag"]
    if sc.npc in ("king", "queen") and not sc.place:
        sc.place = "throne"
    if sc.npc == "dragon" and not sc.place:
        sc.place = "lava"
    if not sc.hero and not sc.npc:
        sc.hero = True
    return sc


def _classify(sc: Scene, tok: str, count: int, whole: bool, last: bool = False) -> bool:
    pose = tok if tok in POSES else POSE_WORDS.get(tok)
    face = tok if tok in FACES else FACE_WORDS.get(tok)
    who = tok if tok in CHARS else CHAR_WORDS.get(tok)
    place = tok if tok in PLACES else PLACE_WORDS.get(tok)
    prop = tok if tok in PROPS else PROP_WORDS.get(tok)
    if prop is None and tok.endswith("s"):
        prop = tok[:-1] if tok[:-1] in PROPS else PROP_WORDS.get(tok[:-1])
    if not whole and tok in WEAK and tok not in PROPS:
        prop = None
    if who and not sc.npc and tok not in PROP_WORDS:
        sc.npc = who
        return True
    if pose:
        if not sc.pose_set:
            sc.pose, sc.pose_set = pose, True
            return True
        if face and not sc.face:
            pass  # «think | sad»: la segunda palabra es la cara del héroe
        elif not sc.pose2 and tok not in FACES or (not sc.pose2 and sc.face and sc.npc):
            sc.pose2 = pose
            return True
    if face:
        if not sc.face:
            sc.face = face
            return True
        if not sc.face2:
            sc.face2 = face
            return True
    if place and not sc.place and (not (prop and tok in PROPS) or (last and sc.pose not in ("hold", "carry") and (sc.props or sc.npc or sc.text or sc.face))):  # «castle» al final = lugar
        sc.place = place
        return True
    if prop and len(set(sc.props)) < 3:
        sc.props += [prop] * (count if prop in ("coin", "gold pile", "cash", "coin stack", "ruby", "gem") else 1)
        return True
    if who and not sc.npc:
        sc.npc = who
        return True
    return False


# =========================================================================== sprites de objetos
@lru_cache(maxsize=512)
def prop_sprite(name: str, frame: int = 0) -> Image.Image:
    """Sprite de un objeto con contorno. `frame` anima los que tienen fotogramas (moneda que gira, fuego...)."""
    if name == "coin":
        return outline(_coin(frame % 8))
    if name.startswith("emoji "):
        return outline(_emoji(name.split(" ", 1)[1], frame))
    if name in GEM_COLORS:
        return outline(from_art(art.SPR["gem"][0], GEM_COLORS[name]))
    if name in POTION_COLORS:
        return outline(from_art(art.SPR["potion"][0], POTION_COLORS[name]))
    if name == "gem":
        return outline(from_art(art.SPR["gem"][0], "cyan"))
    if frame % 2 and name + "2" in art.SPR and name + "2" in FRAME2:
        return outline(from_art(*art.SPR[name + "2"]))
    if name == "fire" and frame % 2:
        return outline(from_art(art.SPR["fire"][0]).transpose(Image.FLIP_LEFT_RIGHT))
    if name in art.SPR:
        rows, ramp = art.SPR[name]
        return outline(from_art(rows, ramp))
    return outline(_coin(0))


def _coin(f: int) -> Image.Image:
    widths = [9, 8, 6, 3, 2, 3, 6, 8]
    w = widths[f]
    img = Image.new("RGBA", (9, 9), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x0 = (9 - w) // 2
    d.ellipse((x0, 0, x0 + w - 1, 8), fill=(*PAL["Y"], 255))
    if w >= 6:
        d.ellipse((x0 + 1, 1, x0 + w - 2, 7), fill=(*PAL["y"], 255))
        d.line((x0 + w // 2, 2, x0 + w // 2, 6), fill=(*PAL["o"], 255))
        d.point((x0 + 1, 2), fill=(*PAL["w"], 255))
    elif w >= 3:
        d.line((x0 + w // 2, 1, x0 + w // 2, 7), fill=(*PAL["y"], 255))
    return img


def _emoji(kind: str, frame: int) -> Image.Image:
    img = Image.new("RGBA", (13, 13), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    base = {"evil": "V", "sick": "l", "angry": "r"}.get(kind, "Y")
    lite = {"evil": "v", "sick": "l", "angry": "r"}.get(kind, "y")
    d.ellipse((0, 0, 12, 12), fill=(*PAL[base], 255))
    d.ellipse((1, 1, 10, 10), fill=(*PAL[lite], 255))
    d.point((3, 2), fill=(*PAL["w"], 255))
    k = (*PAL["k"], 255)
    eyes = [(4, 5), (8, 5)]
    if kind in ("smile", "party", "wink", "tongue", "sick", "think", "sweat"):
        for i, (x, y) in enumerate(eyes):
            if kind == "wink" and i == 1:
                d.line((x - 1, y, x + 1, y), fill=k)
            else:
                d.line((x, y - 1, x, y), fill=k)
        d.line((4, 9, 8, 9), fill=k)
        d.point((3, 8), fill=k)
        d.point((9, 8), fill=k)
        if kind == "tongue":
            d.rectangle((6, 10, 7, 11), fill=(*PAL["r"], 255))
        if kind == "think":
            d.line((4, 9, 7, 8), fill=k)
            d.rectangle((8, 9, 11, 11), fill=(*PAL["Y"], 255))
        if kind == "sweat":
            d.rectangle((10, 2, 11, 4), fill=(*PAL["b"], 255))
        if kind == "party":
            d.polygon([(1, 0), (5, 2), (2, 4)], fill=(*PAL["r"], 255))
    elif kind in ("laugh",):
        for x, y in eyes:
            d.line((x - 1, y, x, y - 1), fill=k)
            d.line((x, y - 1, x + 1, y), fill=k)
        d.rectangle((4, 8, 8, 10), fill=k)
        d.line((5, 10, 7, 10), fill=(*PAL["r"], 255))
        d.point((2, 7 + frame % 2), fill=(*PAL["b"], 255))
    elif kind in ("cry", "sad"):
        for x, y in eyes:
            d.line((x - 1, y, x + 1, y), fill=k)
        d.line((5, 9, 7, 9), fill=k)
        d.point((4, 10), fill=k)
        d.point((8, 10), fill=k)
        if kind == "cry":
            yy = 6 + frame % 4
            d.line((3, 6, 3, yy), fill=(*PAL["b"], 255))
            d.line((9, 6, 9, yy), fill=(*PAL["b"], 255))
    elif kind in ("angry", "evil"):
        d.line((2, 3, 5, 4), fill=k)
        d.line((10, 3, 7, 4), fill=k)
        for x, y in eyes:
            d.point((x, y + 1), fill=k if kind == "angry" else (*PAL["r"], 255))
        if kind == "evil":
            d.line((3, 8, 9, 8), fill=k)
            d.line((4, 9, 8, 9), fill=(*PAL["w"], 255))
            d.point((1, 1), fill=(*PAL["V"], 255))
            d.point((11, 1), fill=(*PAL["V"], 255))
        else:
            d.line((4, 9, 8, 9), fill=k)
    elif kind == "shock":
        for x, y in eyes:
            d.rectangle((x - 1, y - 1, x, y + 1), fill=(*PAL["w"], 255))
            d.point((x, y), fill=k)
        d.ellipse((5, 8, 7, 10), fill=k)
    elif kind == "love":
        for x, y in eyes:
            d.point((x - 1, y - 1), fill=(*PAL["R"], 255))
            d.point((x + 1, y - 1), fill=(*PAL["R"], 255))
            d.line((x - 1, y, x + 1, y), fill=(*PAL["R"], 255))
            d.point((x, y + 1), fill=(*PAL["R"], 255))
        d.line((4, 9, 8, 9), fill=k)
    elif kind == "cool":
        d.rectangle((2, 4, 10, 5), fill=k)
        d.point((3, 4), fill=(*PAL["W"], 255))
        d.line((5, 9, 8, 8), fill=k)
    elif kind == "money":
        for x, y in eyes:
            d.line((x - 1, y - 2, x + 1, y - 2), fill=(*PAL["L"], 255))
            d.point((x - 1, y - 1), fill=(*PAL["L"], 255))
            d.line((x - 1, y, x + 1, y), fill=(*PAL["L"], 255))
            d.point((x + 1, y + 1), fill=(*PAL["L"], 255))
            d.line((x - 1, y + 2, x + 1, y + 2), fill=(*PAL["L"], 255))
        d.line((4, 10, 8, 10), fill=k)
        d.rectangle((5, 11, 7, 12), fill=(*PAL["r"], 255))
    elif kind == "sleep":
        for x, y in eyes:
            d.line((x - 1, y, x + 1, y), fill=k)
        d.ellipse((5, 8, 7, 10), fill=k)
    elif kind == "dizzy":
        for x, y in eyes:
            d.line((x - 1, y - 1, x + 1, y + 1), fill=k)
            d.line((x - 1, y + 1, x + 1, y - 1), fill=k)
        d.line((4, 9, 8, 9), fill=k)
    else:
        for x, y in eyes:
            d.line((x, y - 1, x, y), fill=k)
        d.line((4, 9, 8, 9), fill=k)
    return img


# =========================================================================== personajes
HAIR = {
    "short": (-1, ["..HHHHHHHH..", ".HHHHHHHHHH.", "HHHHHHHHHHHH", "HHHHHHHJJJHH", "HHH.....J...", "HH..........",
                   "HH..........", "H..........."]),
    "spiky": (-3, ["..H...H..H..", "..HH.HH.HH..", ".HHHHHHHHHH.", "HHHHHHHHHHH.", "HHHHHHHHHHHH", "HHHJJHHJ.HH.",
                   "HH..........", "HH..........", "H..........."]),
    "long": (-1, [".HHHHHHHHHH.", "HHHHHHHHHHHH", "HHHHHHHHHHHH", "HHHHJ...HHHH", "HHH.........", "HHH.........",
                  "HHH.........", "HHH.........", "HHH.........", "HHHH........", "HHHH........", "HHH.........",
                  "HH.........."]),
    "bun": (-4, ["..HHH.......", ".HHHHH......", ".HHHHHHHHH..", "HHHHHHHHHHH.", "HHHHHHHHHHHH", "HHHHHHJJJ.HH",
                 "HH..........", "HH.........."]),
    "bald": (0, ["...HHHH.....", "HH..........", "H..........."]),
    "messy": (-2, [".H.HH.HH.H..", "HHHHHHHHHHH.", "HHHHHHHHHHHH", "HHHHHHHHHHHH", "HHHHHJHHJ.HH", "HHH.........",
                   "HH..........", "H..........."]),
}
HATS = {
    "crown": (-5, [".Y...Y...Y..", ".YY.YYY.YY..", ".YYYYYYYYY..", ".YyYrYbYyY..", ".YYYYYYYYY..", ".ooooooooo.."]),
    "tiara": (-3, ["....Y.Y.....", "...YYrYY....", "..YYYYYYY..."]),
    "wizard": (-10, [".......11.....", "......111.....", ".....1121.....", ".....1y21.....", "....111211....",
                     "....1112211...", "...11112221...", "...111122221..", "..1111122221..", "22222222222222",
                     ".333333333333."]),
    "tophat": (-7, ["..KKKKKKKK..", "..KKKKKKKK..", "..KKKKKKKK..", "..KGKKKKKK..", "..RRRRRRRR..", "KKKKKKKKKKKK"]),
    "helmet": (-2, ["...gWWWWg...", "..gWWWWWWg..", ".gWWWWWWWWg.", "gWWWWWWWWWWg", "gWWWWWWWWWWg", "gWWWWWWWWWWg",
                    "gWWWWWkkkkkg", "gWWWWWkkkkkg", "gWWWWWWWWWWg", "gWWWWWWgWgWg", "gGWWWWWgWgWg", ".gGWWWWWWWg.",
                    "..gggggggg.."]),
    "viking": (-4, ["w..........w", "ww........ww", ".wgggggggggw", ".gWWWWWWWWWg", "gWWWWWWWWWWg", "GGGGGGGGGGGG"]),
    "hood": (-2, ["...1111111..", "..111111111.", ".11122222111", "1112......21", "112.......21", "112.........",
                  "112.........", "112.........", "1122........", "11122.......", "11112......."]),
    "cap": (-2, ["..11111111..", ".1111111111.", "111111111111", "2222222222222"]),
    "guard": (-3, ["....gWWg....", "..gWWWWWWg..", ".gWWWWWWWWg.", "gWWWWWWWWWWg", "GGGGGGGGGGGG", "g..........."]),
    "witch": (-9, ["......11.....", ".....111.....", ".....1111....", "....11y11...", "....111111..", "...11111111.",
                   "...11111111.", "2222222222222", ".22222222222."]),
    "feather": (-4, ["........r...", ".......rr...", "..1111rr....", ".111111111..", "111111111111", "2222222222.."]),
    "chef": (-7, ["..wwwwwwww..", ".wwwwwwwwww.", ".wwwwwwwwww.", "..wwwwwwww..", "..wWWWWWWW..", "..wwwwwwww.."]),
    "jester": (-5, ["1..........2", "11........22", ".111....222.", "..11122222..", ".1111222222.", "111111222222", "y..........y"]),
    "mitre": (-8, [".....yy.....", "....wwww....", "...wwyyww...", "...wwyyww...", "..wwwyywww..", "..wwwwwwww..", "..yyyyyyyy.."]),
    "straw": (-3, ["....tttt....", "...tttttt...", "tttttttttttt", ".ttttttttttT"]),
    "ninja": (-1, [".KKKKKKKKKK.", "KKKKKKKKKKKK", "KKKKKKKKKKKK", "KKKKKKKKKKKK", "KKKKKKKKKKKK", "KKK........K",
                   "KKK........K", "KKKKKKKKKKKK", "KKKKKKKKKKKK", ".KKKKKKKKKK.", "..KKKK......", "...KK.R....."]),
    "bandana": (-1, ["..11111111..", ".1111111111.", "111111111111", "122222222111", "1...........", "1..........."]),
}
BEARDS = {  # filas desde la fila 6 de la cabeza
    "full": ["..HH.....HH.", "..HHH...HHHH", "..HHHH..HHHH", "...HHHHHHHH.", "...HHHHHHHH.", "....HHHHHH..",
             ".....HHHH...", "......HH...."],
    "long": ["..HH.....HH.", "..HHH...HHHH", "..HHHH..HHHH", "...HHHHHHHH.", "...HHHHHHHH.", "...HHHHHHHH.",
             "....HHHHHH..", "....HHHHHH..", ".....HHHH...", ".....HHH....", "......H....."],
    "stache": ["............", "............", ".......HHHH.", "......H....H"],
}


@dataclass
class Look:
    kind: str = "hero"
    skin: tuple = PAL["s"]
    skin2: tuple = PAL["S"]
    hair: str = "short"
    hair_col: tuple = (120, 70, 40)
    hat: str = ""
    hat_ramp: str = "red"
    beard: str = ""
    beard_col: tuple = (240, 236, 226)
    body: str = "tunic"  # tunic, robe, armor, suit, gown, bones, vest, rags
    cloth: str = "green"
    cloth2: str = "brown"
    pants: tuple = (60, 52, 80)
    boots: tuple = (84, 50, 36)
    cape: str = ""
    weapon: str = ""
    legs: int = 7
    ears: bool = False
    monocle: bool = False
    face_skin: bool = True
    patch: bool = False
    tusks: bool = False
    collar: bool = False


HERO_CLOTHES = ["green", "blue", "red", "teal", "purple", "orange"]
HERO_HAIR = [(120, 70, 40), (56, 40, 46), (230, 180, 80), (200, 90, 40), (90, 60, 40), (40, 34, 60)]


def hero_look(rnd: random.Random) -> Look:
    lk = Look(kind="hero", hair=rnd.choice(["short", "spiky", "messy", "short"]), hair_col=rnd.choice(HERO_HAIR),
              cloth=rnd.choice(HERO_CLOTHES), cloth2="brown", pants=rnd.choice([(60, 52, 80), (84, 64, 52), (44, 56, 92)]))
    if rnd.random() < 0.45:
        lk.cape = rnd.choice(["red", "blue", "purple", "brown"])
        if lk.cape == lk.cloth:
            lk.cape = "brown"
    if rnd.random() < 0.25:
        lk.hat, lk.hat_ramp = "hood", rnd.choice(["brown", "green", "grey"])
    return lk


def npc_look(kind: str, rnd: random.Random) -> Look:
    if kind == "king":
        return Look(kind, hair="bald", hair_col=(236, 232, 222), hat="crown", beard="long", body="robe", cloth="red",
                    cape="purple", weapon="")
    if kind == "queen":
        return Look(kind, hair="long", hair_col=rnd.choice([(230, 180, 80), (90, 60, 40)]), hat="tiara", body="gown", cloth="purple")
    if kind == "knight":
        return Look(kind, hair="", hat="helmet", body="armor", cloth="grey", cape="red", weapon="sword")
    if kind == "guard":
        return Look(kind, hair="short", hat="guard", body="armor", cloth="grey", cloth2="red", weapon="spear")
    if kind == "skeleton":
        return Look(kind, skin=PAL["z"], skin2=PAL["Z"], hair="", body="bones", weapon="sword", face_skin=False)
    if kind == "goblin":
        return Look(kind, skin=(140, 200, 90), skin2=(70, 140, 60), hair="", hat="cap", hat_ramp="brown", body="vest",
                    cloth="brown", cloth2="gold", ears=True, legs=5)
    if kind == "wizard":
        return Look(kind, hair="bald", hair_col=(236, 232, 222), hat="wizard", hat_ramp="blue", beard="long", body="robe",
                    cloth="blue", weapon="staff")
    if kind == "thief":
        return Look(kind, hair="", hat="hood", hat_ramp="black", body="tunic", cloth="black", cloth2="black",
                    pants=(40, 34, 52), boots=(30, 24, 40))
    if kind == "merchant":
        return Look(kind, hair="short", hair_col=(60, 40, 30), hat="bandana", hat_ramp="orange", beard="stache",
                    beard_col=(60, 40, 30), body="vest", cloth="teal", cloth2="gold", skin=PAL["S"], skin2=PAL["d"])
    if kind == "banker":
        return Look(kind, hair="short", hair_col=(200, 196, 210), hat="tophat", beard="stache", beard_col=(200, 196, 210),
                    body="suit", cloth="black", cloth2="white", monocle=True)
    if kind == "dwarf":
        return Look(kind, hair="", hat="viking", beard="full", beard_col=(214, 104, 40), body="armor", cloth="brown",
                    weapon="axe", legs=4)
    if kind == "friend":
        lk = hero_look(rnd)
        lk.kind = "friend"
        lk.hair = rnd.choice(["long", "bun", "short"])
        return lk
    if kind == "elf":
        return Look(kind, hair="long", hair_col=rnd.choice([(240, 220, 150), (200, 200, 220)]), body="tunic", cloth="green",
                    cloth2="brown", ears=True, weapon="bow", cape="green")
    if kind == "witch":
        return Look(kind, skin=(196, 220, 170), skin2=(140, 170, 120), hair="long", hair_col=(60, 40, 80), hat="witch",
                    hat_ramp="black", body="robe", cloth="purple", weapon="staff")
    if kind == "pirate":
        return Look(kind, hair="short", hair_col=(40, 30, 30), hat="bandana", hat_ramp="red", beard="full", beard_col=(50, 34, 30),
                    body="vest", cloth="red", cloth2="gold", patch=True, weapon="dagger", skin=PAL["S"], skin2=PAL["d"])
    if kind == "ninja":
        return Look(kind, hair="", hat="ninja", body="tunic", cloth="black", cloth2="black", pants=(30, 26, 44),
                    boots=(24, 20, 34), weapon="dagger")
    if kind == "bard":
        return Look(kind, hair="messy", hair_col=(200, 120, 60), hat="feather", hat_ramp="teal", body="tunic", cloth="orange",
                    cloth2="teal", cape="teal", weapon="lute")
    if kind == "chef":
        return Look(kind, hair="short", hair_col=(90, 60, 40), hat="chef", beard="stache", beard_col=(90, 60, 40), body="apron",
                    cloth="white", cloth2="white")
    if kind == "jester":
        return Look(kind, hair="", hat="jester", hat_ramp="red", body="tunic", cloth="purple", cloth2="gold")
    if kind == "priest":
        return Look(kind, hair="bald", hair_col=(200, 196, 210), hat="mitre", body="robe", cloth="white", weapon="staff")
    if kind == "archer":
        return Look(kind, hair="short", hair_col=rnd.choice(HERO_HAIR), hat="hood", hat_ramp="green", body="tunic", cloth="green",
                    cloth2="brown", weapon="bow")
    if kind == "mummy":
        return Look(kind, skin=(222, 210, 180), skin2=(170, 156, 126), hair="", body="bandage", cloth="bone", face_skin=False,
                    pants=(200, 188, 160), boots=(170, 156, 126))
    if kind == "zombie":
        return Look(kind, skin=(150, 190, 120), skin2=(96, 136, 84), hair="messy", hair_col=(60, 50, 40), body="rags",
                    cloth="grey", pants=(70, 60, 80))
    if kind == "vampire":
        return Look(kind, skin=(230, 226, 240), skin2=(180, 170, 200), hair="short", hair_col=(30, 24, 40), body="suit",
                    cloth="black", cloth2="white", cape="red", collar=True)
    if kind == "princess":
        return Look(kind, hair="long", hair_col=rnd.choice([(240, 200, 90), (130, 70, 40)]), hat="tiara", body="gown", cloth="pink")
    if kind == "orc":
        return Look(kind, skin=(120, 170, 90), skin2=(76, 120, 60), hair="", body="armor", cloth="brown", tusks=True, ears=True,
                    weapon="axe")
    if kind == "farmer":
        return Look(kind, hair="short", hair_col=(120, 80, 40), hat="straw", body="tunic", cloth="blue", cloth2="brown",
                    beard="stache", beard_col=(120, 80, 40), weapon="pickaxe" if rnd.random() < 0.3 else "")
    return Look("villager", hair=rnd.choice(["short", "messy", "bun"]), hair_col=rnd.choice(HERO_HAIR), body="rags",
                cloth=rnd.choice(["brown", "grey", "teal"]), skin=rnd.choice([PAL["s"], PAL["S"]]),
                skin2=PAL["S"] if rnd.random() < 0.5 else PAL["d"])


def _lerp_pose(pose: str, t: float) -> dict:
    keys = POSES.get(pose) or POSES["stand"]
    total = sum(k[0] for k in keys)
    tt = t % total
    i = 0
    while tt > keys[i][0] and i < len(keys) - 1:
        tt -= keys[i][0]
        i += 1
    a, b = keys[i][1], keys[(i + 1) % len(keys)][1]
    f = ease(tt / max(keys[i][0], 1e-3)) if pose not in ("shocked",) else ease(tt / keys[i][0])
    out = {}
    for k in B:
        va, vb = a.get(k, B[k]), b.get(k, B[k])
        out[k] = (va[0] + (vb[0] - va[0]) * f, va[1] + (vb[1] - va[1]) * f) if isinstance(va, tuple) else va + (vb - va) * f
    return out


class Actor:
    """Un personaje del juego: su aspecto (fijo en todo el vídeo) y su actuación en este plano."""

    def __init__(self, look: Look, pose: str, face: str, item: str | None = None, rnd: random.Random | None = None):
        self.look, self.pose, self.face, self.item = look, pose, face, item
        rnd = rnd or random.Random()
        self.phase = rnd.uniform(0, 3)
        self.blink_at = [rnd.uniform(0.6, 2.2) + 2.6 * k for k in range(8)]

    ANIM_FPS = 12  # los sprites se animan «a doses», como a mano: más limpio que interpolar a 25 fps
    ONCE = ("attack", "jump", "bow", "throw", "point", "salute", "idea", "kick", "punch", "drink", "offer", "toast")
    CALM = ("stand", "lie", "dead", "sit", "walk", "run", "sneak", "flee")

    def params(self, t: float) -> dict:
        t = math.floor(t * self.ANIM_FPS) / self.ANIM_FPS
        p = _lerp_pose(self.pose, t + (0 if self.pose in self.ONCE else self.phase))
        if t < 0.25 and self.pose not in self.CALM:  # entra en el gesto desde la postura neutra (anticipación)
            k = ease(t / 0.25)
            p = {key: ((B[key][0] + (v[0] - B[key][0]) * k, B[key][1] + (v[1] - B[key][1]) * k) if isinstance(v, tuple)
                       else B[key] + (v - B[key]) * k) for key, v in p.items()}
        if self.pose in ("stand", "think", "hold", "present", "sad", "proud", "read", "wait", "count", "listen", "shy"):
            p["dy"] += 0 if (t * 1.25 + self.phase) % 2 < 1 else 1  # respiración
        return p

    def blinking(self, t: float) -> bool:
        return any(0 <= t - b < 0.12 for b in self.blink_at)

    def render(self, t: float, face: str | None = None, rim: int = 0) -> tuple[Image.Image, dict]:
        p = self.params(t)
        prev = self.params(max(0.0, t - 1 / self.ANIM_FPS))
        p["hy"] += max(-1, min(1, round(prev["dy"] - p["dy"])))  # la cabeza llega un fotograma tarde (inercia)
        ts = math.floor(t * self.ANIM_FPS) / self.ANIM_FPS
        return draw_char(self.look, p, face or self.face, ts, self.blinking(t), self.item, self.pose, rim)


CW, CH, FX, FY = 64, 76, 32, 70  # lienzo de cada personaje y posición de sus pies
JUMPY = {"jump", "cheer", "skip", "bounce", "float", "run", "charge", "flee", "dance", "stumble", "faint"}


def _limb(d: ImageDraw.ImageDraw, a: tuple, b: tuple, col, w: int = 2) -> None:
    d.line((round(a[0]), round(a[1]), round(b[0]), round(b[1])), fill=(*col, 255), width=w)
    if w >= 2:  # PIL deja huecos en diagonales de 2 px: se rellena con un segundo trazo
        d.line((round(a[0]) + 1, round(a[1]), round(b[0]) + 1, round(b[1])), fill=(*col, 255), width=1)


def _overlay(d: ImageDraw.ImageDraw, rows: list[str], x0: int, y0: int, cmap: dict) -> None:
    for yy, r in enumerate(rows):
        for xx, ch in enumerate(r):
            if ch in cmap and cmap[ch]:
                d.point((x0 + xx, y0 + yy), fill=(*cmap[ch], 255))


def _lighten(c, k: float = 0.35):
    return tuple(min(255, int(v + (255 - v) * k)) for v in c)


def _darken(c, k: float = 0.25):
    dk = art.DARK
    return tuple(int(v * (1 - k) + d_ * k) for v, d_ in zip(c, dk))


def draw_char(lk: Look, p: dict, face: str, t: float, blink: bool, item: str | None, pose: str,
              rim: int = 0) -> tuple[Image.Image, dict]:
    img = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ramp = art.RAMPS.get(lk.cloth, art.RAMPS["green"])
    ramp2 = art.RAMPS.get(lk.cloth2, art.RAMPS["brown"])
    # Solo los gestos de salto despegan los pies del suelo. En el resto, el «rebote» (respiración, pequeños botes)
    # se hace doblando las piernas: el cuerpo baja o sube y los pies se quedan plantados, sin flotar.
    raw = p["dy"]
    if pose in JUMPY:
        dy, bend = round(raw), 0
    else:
        dy, bend = 0, max(0, round(raw))
    LL = max(2, lk.legs - round(p["crouch"]) - bend)
    fy = FY + dy
    hip = (FX, fy - LL)
    lean = round(p["lean"])
    top = fy - LL - 9
    sh_f = (FX + 3 + lean, top + 2)
    sh_b = (FX - 4 + lean, top + 2)
    bones = lk.body == "bones"
    robe = lk.body in ("robe", "gown")
    sleeve = ramp[1] if not bones else lk.skin
    sleeve_b = ramp[2] if not bones else lk.skin2
    limb_w = 1 if bones else 2

    def arm(sh, ang, col, hand_col):
        s, e = ang
        ex, ey = ddir(s)
        el = (sh[0] + ex * 4, sh[1] + ey * 4)
        hx, hy = ddir(s + e)
        hd = (el[0] + hx * 5, el[1] + hy * 5)
        _limb(d, sh, el, col, limb_w)
        _limb(d, el, hd, col if bones else col, limb_w)
        d.rectangle((round(hd[0]) - (0 if bones else 0), round(hd[1]), round(hd[0]) + (0 if bones else 1), round(hd[1]) + 1),
                    fill=(*hand_col, 255))
        return hd

    # capa (detrás de todo)
    if lk.cape:
        cr = art.RAMPS.get(lk.cape, art.RAMPS["red"])
        wave = round(math.sin(t * 5) * 1)
        pts = [(FX - 3 + lean, top + 1), (FX + 2 + lean, top + 1), (FX - 1, fy - 1), (FX - 7 + wave, fy - 2)]
        d.polygon(pts, fill=(*cr[2], 255))
        d.line((FX - 3 + lean, top + 2, FX - 6 + wave, fy - 3), fill=(*cr[1], 255))
    # brazo trasero
    hand_b = arm(sh_b, p["ba"], sleeve_b, lk.skin2)
    # piernas
    legs_col = lk.pants if not bones else lk.skin
    for ang, col, off in ((p["bl"], tuple(max(0, int(c * 0.78)) for c in legs_col), -1), (p["fl"], legs_col, 1)):
        x, y = ddir(ang)
        start = (hip[0] + off, hip[1])
        foot = (start[0] + x * LL, start[1] + y * LL)
        if not robe:
            _limb(d, start, foot, col, limb_w)
        bc = lk.boots if not bones else lk.skin2
        fxp, fyp = round(foot[0]), round(foot[1])
        d.rectangle((fxp - 1, fyp - (0 if bones or robe else 1), fxp + 1, fyp), fill=(*bc, 255))
        if not bones:
            d.point((fxp + 1, fyp - (0 if robe else 1)), fill=(*_lighten(bc, 0.3), 255))
    # torso
    x0, x1 = FX - 4 + lean, FX + 4 + lean
    if robe:
        d.polygon([(x0, top), (x1, top), (FX + 6, fy - 1), (FX - 6, fy - 1)], fill=(*ramp[1], 255))
        d.line((FX - 6, fy - 1, FX + 6, fy - 1), fill=(*art.RAMPS["gold"][1], 255))
        d.line((x0, top, FX - 6, fy - 1), fill=(*ramp[2], 255))
        d.line((x1, top + 1, FX + 5, fy - 2), fill=(*ramp[0], 255))
        if lk.kind == "king":
            d.rectangle((x0, top, x1, top + 1), fill=(*PAL["w"], 255))
            d.point((x0 + 2, top + 1), fill=(*PAL["K"], 255))
            d.point((x0 + 6, top), fill=(*PAL["K"], 255))
        if lk.body == "gown":
            d.line((FX, top + 2, FX, fy - 2), fill=(*ramp[0], 255))
    elif bones:
        d.line((FX + lean, top, FX, hip[1]), fill=(*lk.skin, 255))
        for k in range(3):
            yy = top + 1 + k * 2
            d.line((FX - 3 + lean, yy, FX + 3 + lean, yy), fill=(*lk.skin, 255))
        d.rectangle((FX - 2, hip[1] - 1, FX + 2, hip[1]), fill=(*lk.skin2, 255))
    else:
        body_c = ramp[1]
        d.rectangle((x0, top, x1, hip[1]), fill=(*body_c, 255))
        d.line((x0, top, x0, hip[1]), fill=(*ramp[2], 255))
        d.line((x0 + 1, top + 4, x0 + 1, hip[1] - 1), fill=(*_darken(ramp[1], 0.18), 255))  # pliegue en sombra
        d.line((x1, top + 1, x1, hip[1] - 2), fill=(*ramp[0], 255))
        d.point((x1 - 1, top + 1), fill=(*_lighten(ramp[0], 0.3), 255))
        d.line((x0 + 1, top, x1 - 1, top), fill=(*_darken(ramp[1], 0.3), 255))  # sombra de la cabeza sobre el cuello
        if lk.body == "armor":
            d.rectangle((x0 + 1, top + 1, x1 - 1, top + 4), fill=(*art.RAMPS["grey"][0], 255))
            d.point((x0 + 2, top + 2), fill=(*PAL["w"], 255))
            if lk.cloth2 == "red":
                d.line((x0 + 1, top + 5, x1 - 1, top + 5), fill=(*PAL["R"], 255))
        elif lk.body == "suit":
            d.polygon([(FX - 1 + lean, top), (FX + 2 + lean, top), (FX + 1 + lean, top + 4)], fill=(*PAL["w"], 255))
            d.line((FX + lean, top + 1, FX + lean, top + 4), fill=(*PAL["R"], 255))
            d.point((x1 - 1, top + 6), fill=(*PAL["Y"], 255))
        elif lk.body == "vest":
            d.rectangle((FX - 1 + lean, top, FX + 2 + lean, hip[1]), fill=(*PAL["z"], 255))
            d.point((FX + 3 + lean, top + 3), fill=(*ramp2[1], 255))
        elif lk.body == "apron":
            d.rectangle((x0 + 1, top + 2, x1 - 1, hip[1]), fill=(*PAL["w"], 255))
            d.line((x0 + 1, top + 2, x1 - 1, top + 2), fill=(*PAL["W"], 255))
        elif lk.body == "bandage":
            for k in range(top, hip[1] + 1, 2):
                d.line((x0, k, x1, k + 1), fill=(*PAL["Z"], 255))
        elif lk.body == "rags":
            for k in range(0, 9, 3):
                d.point((x0 + k, hip[1]), fill=(0, 0, 0, 0))
        if lk.body in ("tunic", "rags", "suit", "vest", "apron"):
            d.line((x0, hip[1] - 1, x1, hip[1] - 1), fill=(*PAL["h"], 255))
            d.point((FX + 1 + lean, hip[1] - 1), fill=(*PAL["Y"], 255))
    # cabeza
    hx0 = FX - 6 + lean + round(p["hx"])
    hy0 = top - 11 + round(p["hy"])
    if bones:
        d.rounded_rectangle((hx0, hy0, hx0 + 11, hy0 + 9), radius=3, fill=(*lk.skin, 255))
        d.rectangle((hx0 + 3, hy0 + 8, hx0 + 10, hy0 + 10), fill=(*lk.skin, 255))
        d.line((hx0, hy0 + 4, hx0, hy0 + 7), fill=(*lk.skin2, 255))
    else:
        d.rounded_rectangle((hx0, hy0, hx0 + 11, hy0 + 10), radius=3, fill=(*lk.skin, 255))
        d.line((hx0, hy0 + 3, hx0, hy0 + 8), fill=(*lk.skin2, 255))
        d.line((hx0 + 1, hy0 + 8, hx0 + 1, hy0 + 9), fill=(*lk.skin2, 255))
        d.line((hx0 + 2, hy0 + 10, hx0 + 9, hy0 + 10), fill=(*lk.skin2, 255))
        d.point((hx0 + 10, hy0 + 3), fill=(*_lighten(lk.skin, 0.35), 255))  # brillo de la frente
        if lk.ears:
            d.polygon([(hx0 + 1, hy0 + 4), (hx0 - 4, hy0 + 2), (hx0 + 1, hy0 + 7)], fill=(*lk.skin, 255))
            d.point((hx0 - 1, hy0 + 4), fill=(*lk.skin2, 255))
        else:
            d.point((hx0 + 2, hy0 + 6), fill=(*lk.skin2, 255))
    if lk.hair and lk.hair in HAIR and lk.hat != "helmet":
        oy, rows = HAIR[lk.hair]
        jc = tuple(max(0, int(c * 0.7)) for c in lk.hair_col)
        _overlay(d, rows, hx0, hy0 + oy, {"H": lk.hair_col, "J": jc})
        hl = _lighten(lk.hair_col, 0.38)
        px = img.load()
        for yy in (hy0 + oy + 1, hy0 + oy + 2):  # mechones con brillo
            for xx in range(hx0 + 4, hx0 + 10, 2):
                if 0 <= xx < CW and 0 <= yy < CH and px[xx, yy][:3] == tuple(lk.hair_col) and px[xx, yy][3]:
                    px[xx, yy] = (*hl, 255)
    if lk.hat != "helmet":
        _face(d, hx0, hy0, face, blink, t, lk)
    if lk.beard:
        jc = tuple(max(0, int(c * 0.78)) for c in lk.beard_col)
        _overlay(d, BEARDS[lk.beard], hx0, hy0 + 6, {"H": lk.beard_col, "J": jc})
        if lk.beard in ("full", "long"):  # boca sobre la barba
            mf = _MOUTH.get(face, "line")
            d.line((hx0 + 7, hy0 + 8, hx0 + 8, hy0 + 8), fill=(*PAL["k"], 255)) if mf != "open" else \
                d.rectangle((hx0 + 7, hy0 + 8, hx0 + 8, hy0 + 9), fill=(*PAL["m"], 255))
    if lk.hat:
        hr = art.RAMPS.get(lk.hat_ramp, art.RAMPS["red"])
        oy, rows = HATS[lk.hat]
        xo = -1 if lk.hat == "wizard" else 0
        _overlay(d, rows, hx0 + xo, hy0 + oy, {"1": hr[1], "2": hr[2], "3": hr[2], "Y": PAL["Y"], "y": PAL["y"], "o": PAL["o"],
                                               "r": PAL["r"], "b": PAL["b"], "K": PAL["K"], "G": PAL["G"], "R": PAL["R"],
                                               "g": PAL["g"], "W": PAL["W"], "w": PAL["w"], "k": PAL["k"],
                                               "t": PAL["t"], "T": PAL["T"]})
        if lk.hat == "helmet":
            ey = hy0 + 6
            if not blink:
                d.point((hx0 + 7, ey), fill=(*PAL["w"], 255))
                d.point((hx0 + 9, ey), fill=(*PAL["w"], 255))
            d.line((hx0 + 5, hy0 - 2, hx0 + 4, hy0 - 4), fill=(*PAL["R"], 255))
            d.line((hx0 + 4, hy0 - 4, hx0 + 1, hy0 - 4), fill=(*PAL["R"], 255))
        if lk.hat == "hood":  # la cara dentro de la capucha queda en sombra
            pass
    if lk.patch:
        d.rectangle((hx0 + 8, hy0 + 4, hx0 + 10, hy0 + 6), fill=(*PAL["k"], 255))
        d.line((hx0 + 2, hy0 + 2, hx0 + 8, hy0 + 4), fill=(*PAL["k"], 255))
    if lk.tusks:
        d.point((hx0 + 6, hy0 + 8), fill=(*PAL["w"], 255))
        d.point((hx0 + 10, hy0 + 8), fill=(*PAL["w"], 255))
    if lk.body == "bandage":
        for k in range(1, 10, 3):
            d.line((hx0 + 1, hy0 + k, hx0 + 11, hy0 + k + 1), fill=(*PAL["Z"], 255))
    if lk.collar:
        d.polygon([(hx0 - 1, hy0 + 11), (hx0 - 3, hy0 + 4), (hx0 + 2, hy0 + 9)], fill=(*PAL["R"], 255))
        d.point((hx0 + 9, hy0 + 9), fill=(*PAL["w"], 255))
    if lk.monocle:
        d.rectangle((hx0 + 8, hy0 + 4, hx0 + 10, hy0 + 6), outline=(*PAL["Y"], 255))
        d.line((hx0 + 8, hy0 + 7, hx0 + 7, hy0 + 10), fill=(*PAL["Y"], 255))
    # objeto en la mano delantera y brazo delantero
    hand_f = arm(sh_f, p["fa"], sleeve, lk.skin)
    held = item
    if not held and pose in ("attack", "victory") and lk.weapon not in ("staff",):
        held = "sword"
    if not held and lk.weapon and pose not in ("pray", "clap", "facepalm", "sob", "think", "scratch", "salute", "listen"):
        held = lk.weapon
    if held:
        _held(img, d, held, hand_f, p["fa"], t, pose)
    head = (hx0 + 6, hy0 + 5)
    if rim:
        img = rim_light(img, rim)
    out = outline(img)
    return out, {"hand": (hand_f[0] + 1, hand_f[1] + 1), "hand_b": (hand_b[0] + 1, hand_b[1] + 1),
                 "head": (head[0] + 1, head[1] + 1), "top": hy0 + 1 + (HATS.get(lk.hat, (0,))[0] if lk.hat else -2),
                 "feet": (FX + 1, FY + 1)}


def _held(img, d, item, hand, fa, t, pose):
    ang = fa[0] + fa[1]
    if item in ("sword", "spear", "staff", "axe", "pickaxe"):
        ux, uy = ddir(ang + (90 if pose not in ("attack", "victory", "dig") else 0) - (0 if item != "spear" else 90))
        if item in ("sword",) or pose in ("attack", "victory"):
            ux, uy = ddir(ang)
            if pose not in ("attack", "victory"):
                ux, uy = 0.15, -1
        elif item in ("spear", "staff"):
            ux, uy = 0.05, -1
        L = {"sword": 9, "spear": 16, "staff": 13, "axe": 9, "pickaxe": 9}[item]
        hx, hy = hand[0] + 0.5, hand[1] + 0.5
        tip = (hx + ux * L, hy + uy * L)
        base = (hx - ux * 2, hy - uy * 2)
        if item == "sword":
            d.line((round(hx), round(hy), round(tip[0]), round(tip[1])), fill=(*PAL["W"], 255), width=2)
            d.line((round(hx), round(hy), round(tip[0]), round(tip[1])), fill=(*PAL["w"], 255), width=1)
            px, py = -uy, ux
            d.line((round(hx - px * 2), round(hy - py * 2), round(hx + px * 2), round(hy + py * 2)), fill=(*PAL["Y"], 255))
            d.line((round(hx), round(hy), round(base[0]), round(base[1])), fill=(*PAL["T"], 255))
        elif item == "spear":
            d.line((round(base[0]), round(hy + 6), round(tip[0]), round(tip[1])), fill=(*PAL["T"], 255))
            d.polygon([(round(tip[0]) - 1, round(tip[1])), (round(tip[0]) + 1, round(tip[1])), (round(tip[0]), round(tip[1]) - 3)],
                      fill=(*PAL["W"], 255))
        elif item == "staff":
            d.line((round(hx), round(hy + 6), round(tip[0]), round(tip[1])), fill=(*PAL["T"], 255))
            glow = PAL["c"] if int(t * 4) % 2 else PAL["w"]
            d.rectangle((round(tip[0]) - 1, round(tip[1]) - 2, round(tip[0]) + 1, round(tip[1])), fill=(*glow, 255))
        else:
            d.line((round(hx), round(hy + 2), round(tip[0]), round(tip[1])), fill=(*PAL["T"], 255))
            d.rectangle((round(tip[0]) - 1, round(tip[1]), round(tip[0]) + 2, round(tip[1]) + 2), fill=(*PAL["W"], 255))
        return
    sp = prop_sprite(item, int(t * 10))
    if item in ("chest", "chest open", "gold pile", "house", "castle", "bank", "shop") and pose != "carry":
        sp = sp.reduce(1)
    x = round(hand[0] - sp.width / 2 + 1)
    y = round(hand[1] - sp.height + 3) if pose != "carry" else round(hand[1] - sp.height + 2)
    img.alpha_composite(sp.copy(), (max(0, x), max(0, y)))


_MOUTH = {"happy": "smile", "laugh": "open", "shocked": "open", "scared": "open", "sad": "frown", "cry": "frown", "angry": "flat",
          "worried": "wavy", "smug": "smirk", "sly": "smirk", "evil": "grin", "greedy": "grin", "love": "smile", "blush": "smile",
          "cool": "smirk", "determined": "flat", "dizzy": "wavy", "sleepy": "flat", "wink": "smile", "tongue": "tongue",
          "skeptical": "flat", "neutral": "line"}


def _face(d: ImageDraw.ImageDraw, x0: int, y0: int, face: str, blink: bool, t: float, lk: Look) -> None:
    K_ = (*PAL["k"], 255)
    W_ = (*PAL["w"], 255)
    eyes = [(x0 + 5, y0 + 5), (x0 + 9, y0 + 5)]
    skull = lk.body == "bones"
    if skull:
        for ex, ey in eyes:
            d.rectangle((ex - 1, ey - 1, ex, ey), fill=K_)
        glow = {"angry": PAL["r"], "evil": PAL["r"], "greedy": PAL["Y"], "love": PAL["R"]}.get(face)
        if glow:
            for ex, ey in eyes:
                d.point((ex, ey), fill=(*glow, 255))
        d.point((x0 + 7, y0 + 7), fill=K_)
        for k in range(4):
            d.point((x0 + 5 + k * 2, y0 + 9), fill=K_)
        if face in ("laugh", "shocked", "scared"):
            d.rectangle((x0 + 5, y0 + 9, x0 + 10, y0 + 10 + (int(t * 8) % 2 if face == "laugh" else 0)), fill=K_)
        return
    hooded = lk.hat == "hood" and lk.kind == "thief"
    if hooded:
        d.rectangle((x0 + 3, y0 + 4, x0 + 11, y0 + 6), fill=(*PAL["K"], 255))
    f = face if face in FACES else "neutral"
    if blink and f not in ("happy", "laugh", "sleepy", "cry", "dizzy", "cool", "love", "greedy"):
        for ex, ey in eyes:
            d.line((ex - 1, ey + 1, ex, ey + 1), fill=K_)
    elif f in ("happy", "laugh", "blush", "wink") and not (f == "wink" and False):
        for i, (ex, ey) in enumerate(eyes):
            if f == "wink" and i == 0:
                d.line((ex, ey - 1, ex, ey), fill=K_)
                continue
            d.point((ex - 1, ey + 1), fill=K_)
            d.point((ex, ey), fill=K_)
            d.point((ex + 1, ey + 1), fill=K_)
    elif f in ("shocked", "scared"):
        for ex, ey in eyes:
            d.rectangle((ex - 1, ey - 1, ex + 1, ey + 1), fill=W_)
            d.point((ex, ey), fill=K_)
    elif f == "dizzy":
        for ex, ey in eyes:
            d.point((ex - 1, ey - 1), fill=K_)
            d.point((ex + 1, ey + 1), fill=K_)
            d.point((ex + 1, ey - 1), fill=K_)
            d.point((ex - 1, ey + 1), fill=K_)
            d.point((ex, ey), fill=K_)
    elif f == "love":
        R_ = (*PAL["R"], 255)
        for ex, ey in eyes:
            d.point((ex - 1, ey - 1), fill=R_)
            d.point((ex + 1, ey - 1), fill=R_)
            d.line((ex - 1, ey, ex + 1, ey), fill=R_)
            d.point((ex, ey + 1), fill=R_)
    elif f == "greedy":  # ojos de oro brillando
        for ex, ey in eyes:
            d.rectangle((ex - 1, ey - 1, ex, ey), fill=(*PAL["Y"], 255))
            d.point((ex - 1, ey), fill=(*PAL["o"], 255))
            d.point((ex, ey - 1), fill=(*PAL["w"], 255))
    elif f == "cool":
        d.rectangle((x0 + 3, y0 + 4, x0 + 11, y0 + 5), fill=K_)
        d.point((x0 + 4, y0 + 4), fill=(*PAL["g"], 255))
        d.point((x0 + 8, y0 + 4), fill=(*PAL["g"], 255))
    elif f in ("sleepy", "cry"):
        for ex, ey in eyes:
            d.line((ex - 1, ey + 1, ex, ey + 1), fill=K_)
    else:  # ojo de 2x2 con brillo: se lee mejor y da vida a la mirada
        for i, (ex, ey) in enumerate(eyes):
            col = (*PAL["r"], 255) if f == "evil" else K_
            d.rectangle((ex - 1, ey - 1, ex, ey), fill=col)
            d.point((ex, ey - 1), fill=W_ if f != "evil" else (*PAL["y"], 255))
            if f in ("sad", "worried", "cry", "skeptical") or (f == "sly" and i):
                d.line((ex - 1, ey - 1, ex, ey - 1), fill=(*lk.skin2, 255))  # párpado caído
    # cejas
    if f in ("angry", "evil", "determined"):
        d.line((x0 + 4, y0 + 2, x0 + 6, y0 + 3), fill=K_)
        d.line((x0 + 10, y0 + 2, x0 + 8, y0 + 3), fill=K_)
    elif f in ("sad", "worried", "cry", "scared"):
        d.line((x0 + 4, y0 + 3, x0 + 6, y0 + 2), fill=K_)
        d.line((x0 + 10, y0 + 3, x0 + 8, y0 + 2), fill=K_)
    elif f == "skeptical":
        d.line((x0 + 8, y0 + 2, x0 + 10, y0 + 2), fill=K_)
    elif f in ("smug", "sly"):
        d.line((x0 + 4, y0 + 4, x0 + 6, y0 + 4), fill=K_)
        d.line((x0 + 8, y0 + 4, x0 + 10, y0 + 4), fill=K_)
    # boca
    mx, my = x0 + 7, y0 + 8
    m = _MOUTH.get(f, "line")
    if lk.beard in ("full", "long"):
        pass
    elif m == "smile":
        d.point((mx - 1, my - 1), fill=K_)
        d.line((mx, my, mx + 1, my), fill=K_)
        d.point((mx + 2, my - 1), fill=K_)
    elif m == "frown":
        d.point((mx - 1, my + 1), fill=K_)
        d.line((mx, my, mx + 1, my), fill=K_)
        d.point((mx + 2, my + 1), fill=K_)
    elif m == "open":
        h = 1 + (int(t * 8) % 2 if f == "laugh" else 1)
        d.rectangle((mx, my - 1, mx + 1, my - 1 + h), fill=K_)
        if f == "laugh":
            d.point((mx, my - 1 + h), fill=(*PAL["r"], 255))
    elif m == "flat":
        d.line((mx - 1, my, mx + 1, my), fill=K_)
    elif m == "wavy":
        d.point((mx - 1, my), fill=K_)
        d.point((mx, my - 1), fill=K_)
        d.point((mx + 1, my), fill=K_)
        d.point((mx + 2, my - 1), fill=K_)
    elif m == "smirk":
        d.line((mx - 1, my, mx + 1, my), fill=K_)
        d.point((mx + 2, my - 1), fill=K_)
    elif m == "grin":
        d.rectangle((mx - 1, my - 1, mx + 2, my), fill=K_)
        d.line((mx - 1, my - 1, mx + 2, my - 1), fill=W_)
    elif m == "tongue":
        d.line((mx - 1, my, mx + 1, my), fill=K_)
        d.point((mx + 1, my + 1), fill=(*PAL["r"], 255))
    else:
        d.line((mx, my, mx + 1, my), fill=K_)
    if f in ("blush", "love", "happy") and lk.face_skin:
        d.point((x0 + 4, y0 + 7), fill=(*PAL["p"], 255))
        d.point((x0 + 10, y0 + 7), fill=(*PAL["p"], 255))
    if f == "cry":
        yy = y0 + 6 + int(t * 8) % 4
        d.line((x0 + 4, y0 + 6, x0 + 4, yy), fill=(*PAL["b"], 255))
        d.line((x0 + 9, y0 + 6, x0 + 9, yy), fill=(*PAL["b"], 255))


# =========================================================================== monstruos
def draw_monster(kind: str, t: float, face: str, rnd_phase: float = 0.0) -> tuple[Image.Image, dict]:
    """Monstruos sin esqueleto articulado: limo, fantasma, murciélago, rata, cofre trampa y el dragón (jefe final)."""
    tt = t + rnd_phase
    if kind == "slime":
        sq = math.sin(tt * 5)
        w, h = 18 + round(sq * 2), 13 - round(sq * 2)
        img = Image.new("RGBA", (26, 18), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        r = art.RAMPS["green"]
        x0, x1 = 13 - w // 2, 13 + w // 2
        d.ellipse((x0, 17 - h, x1, 17 + h // 2), fill=(*r[1], 255))
        d.rectangle((0, 18, 25, 25), fill=(0, 0, 0, 0))
        img = img.crop((0, 0, 26, 18))
        d = ImageDraw.Draw(img)
        d.line((x0 + 1, 17, x1 - 1, 17), fill=(*r[2], 255))
        d.line((x0 + 3, 17 - h + 2, x0 + 5, 17 - h + 1), fill=(*r[3], 255))
        d.point((x0 + 2, 17 - h + 4), fill=(*r[3], 255))
        ex, ey = 14, 17 - h // 2 - 1
        k = (*PAL["k"], 255)
        if face in ("angry", "evil"):
            d.line((ex - 4, ey - 2, ex - 2, ey - 1), fill=k)
            d.line((ex + 4, ey - 2, ex + 2, ey - 1), fill=k)
        d.rectangle((ex - 3, ey, ex - 3, ey + 1), fill=k)
        d.rectangle((ex + 2, ey, ex + 2, ey + 1), fill=k)
        d.line((ex - 1, ey + 3, ex, ey + 3), fill=k)
        return outline(img), {"head": (14, ey), "top": 17 - h, "hand": (20, ey)}
    if kind == "dragon":
        return _dragon(tt, face)
    if kind == "golem":
        return _golem(tt, face)
    name = kind if kind in art.SPR else "slime"
    sp = prop_sprite(name, int(tt * 6))
    sp = sp.resize((sp.width * 2, sp.height * 2), Image.NEAREST)  # como enemigo, a tamaño de personaje
    if kind == "mimic" and int(tt * 3) % 2:
        sp = sp.transform(sp.size, Image.AFFINE, (1, 0, 0, 0, 1, 1), resample=Image.NEAREST)
    return sp, {"head": (sp.width // 2, sp.height // 3), "top": 0, "hand": (sp.width, sp.height // 2)}  # noqa


def _golem(t: float, face: str) -> tuple[Image.Image, dict]:
    """Gigante de piedra (la recesión, el mercado que se hunde): bloques que respiran y ojos que brillan."""
    img = Image.new("RGBA", (40, 46), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    g = art.RAMPS["grey"]
    b = round(math.sin(t * 2) * 1)
    sw = round(math.sin(t * 2.4) * 2)
    d.rectangle((6, 34, 14, 45), fill=(*g[2], 255))
    d.rectangle((24, 34, 32, 45), fill=(*g[2], 255))
    d.rectangle((4, 14 + b, 34, 36), fill=(*g[1], 255))
    d.line((4, 14 + b, 34, 14 + b), fill=(*g[0], 255))
    for x, y in ((8, 20), (20, 26), (14, 31), (28, 19)):
        d.line((x, y + b, x + 4, y + b), fill=(*g[2], 255))
    d.point((26, 24 + b), fill=(*PAL["l"], 255))
    d.point((10, 28 + b), fill=(*PAL["l"], 255))
    d.rectangle((0, 16 + b + sw, 5, 34 + sw), fill=(*g[1], 255))
    d.rectangle((33, 16 + b - sw, 39, 34 - sw), fill=(*g[1], 255))
    d.rectangle((11, 2 + b, 27, 15 + b), fill=(*g[1], 255))
    d.line((11, 2 + b, 27, 2 + b), fill=(*g[0], 255))
    ec = (*PAL["c"], 255) if face not in ("angry", "evil") else (*PAL["r"], 255)
    if int(t * 5) % 7:
        d.rectangle((14, 7 + b, 16, 8 + b), fill=ec)
        d.rectangle((22, 7 + b, 24, 8 + b), fill=ec)
    d.line((15, 12 + b, 23, 12 + b), fill=(*g[2], 255))
    return outline(img), {"head": (19, 8 + b), "top": 0, "hand": (2, 30)}


def _dragon(t: float, face: str) -> tuple[Image.Image, dict]:
    W_, H_ = 60, 54
    img = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = art.RAMPS["red"]
    g = art.RAMPS["gold"]
    flap = math.sin(t * 4)
    # ala trasera
    wy = round(flap * 5)
    d.polygon([(30, 20), (52, 4 + wy), (58, 10 + wy), (54, 14 + wy), (56, 20 + wy), (50, 22 + wy), (40, 28)], fill=(*r[2], 255))
    d.line((30, 20, 52, 4 + wy), fill=(*r[1], 255))
    # cola
    d.polygon([(38, 44), (54, 46), (58, 40), (56, 50), (36, 50)], fill=(*r[1], 255))
    d.polygon([(56, 38), (59, 40), (57, 42)], fill=(*g[1], 255))
    # cuerpo
    breath = round(math.sin(t * 2) * 1)
    d.ellipse((16, 24 - breath, 46, 52), fill=(*r[1], 255))
    d.ellipse((20, 30 - breath, 36, 51), fill=(*g[1], 255))  # barriga
    for k in range(4):
        d.line((22, 34 + k * 4 - breath, 34, 34 + k * 4 - breath), fill=(*g[2], 255))
    d.text((25, 36 - breath), "", fill=(0, 0, 0, 0))
    # patas
    d.rectangle((18, 46, 24, 52), fill=(*r[2], 255))
    d.rectangle((34, 46, 40, 52), fill=(*r[2], 255))
    for x in (18, 20, 22, 34, 36, 38):
        d.point((x, 53), fill=(*PAL["w"], 255))
    # cuello y cabeza (mira a la izquierda: el héroe suele estar allí; se voltea si hace falta)
    hy = 8 + round(math.sin(t * 2 + 1) * 1)
    d.polygon([(20, 30), (26, 26), (24, 14 + hy - 8), (16, 16 + hy - 8)], fill=(*r[1], 255))
    d.rounded_rectangle((2, hy, 22, hy + 11), radius=3, fill=(*r[1], 255))
    d.rectangle((0, hy + 5, 8, hy + 11), fill=(*r[1], 255))  # hocico
    d.line((0, hy + 9, 8, hy + 9), fill=(*r[2], 255))
    d.point((2, hy + 6), fill=(*PAL["k"], 255))
    for x in (1, 3, 5, 7):
        d.point((x, hy + 10), fill=(*PAL["w"], 255))
    # cuernos
    d.polygon([(14, hy), (18, hy - 7), (19, hy)], fill=(*PAL["z"], 255))
    d.polygon([(19, hy + 1), (25, hy - 5), (23, hy + 2)], fill=(*PAL["Z"], 255))
    # ojo
    ec = (*PAL["y"], 255) if face not in ("evil", "angry") or int(t * 6) % 3 else (*PAL["w"], 255)
    d.rectangle((9, hy + 3, 11, hy + 4), fill=ec)
    d.point((10, hy + 4), fill=(*PAL["k"], 255))
    d.line((8, hy + 2, 12, hy + 1), fill=(*PAL["k"], 255))
    # ala delantera
    d.polygon([(28, 26), (40, 6 - wy), (46, 12 - wy), (44, 16 - wy), (46, 22 - wy), (34, 30)], fill=(*r[1], 255))
    d.line((28, 26, 40, 6 - wy), fill=(*r[0], 255))
    # espinas
    for k, (x, y) in enumerate(((26, 24), (31, 23), (36, 24), (41, 27))):
        d.polygon([(x, y), (x + 2, y - 3), (x + 3, y)], fill=(*g[1], 255))
    out = outline(img)
    return out, {"head": (8, hy + 5), "top": 0, "hand": (2, hy + 8), "mouth": (1, hy + 9)}


# =========================================================================== fondos
@dataclass
class Light:
    x: float
    y: float
    r: float
    s: float = 1.0
    flame: str = ""  # "torch", "brazier", "candle", "fire", "crystal", "lava" (se dibuja animado)


def _rect(d, x0, y0, x1, y1, col):
    if x1 >= x0 and y1 >= y0:
        d.rectangle((int(x0), int(y0), int(x1), int(y1)), fill=(*_c(col), 255) if len(_c(col)) == 3 else _c(col))


def _dither_band(d, W, y0, y1, c0, c1):
    """Degradado vertical con tramado ordenado (pocos colores, como en una consola)."""
    h = max(1, y1 - y0)
    for y in range(int(y0), int(y1)):
        f = (y - y0) / h
        for x in range(W):
            th = (BAYER[y % 4][x % 4] + 0.5) / 16
            d.point((x, y), fill=(*(c1 if f > th else c0), 255))


def _bricks(d, W, y0, y1, base, mortar, rnd, bw=12, bh=6, var=True):
    _rect(d, 0, y0, W, y1, mortar)
    row = 0
    for y in range(int(y0), int(y1), bh):
        off = (bw // 2) * (row % 2)
        for x in range(-off, W, bw):
            c = base if not var else tuple(max(0, min(255, v + rnd.randint(-6, 6))) for v in base)
            _rect(d, x + 1, y + 1, x + bw - 1, min(y + bh - 1, y1), c)
            _rect(d, x + 1, y + 1, x + bw - 2, y + 1, tuple(min(255, v + 10) for v in c))
        row += 1


def _floor(d, W, g, H, base, line, rnd, tile=16):
    _rect(d, 0, g, W, H, base)
    _rect(d, 0, g, W, g, tuple(min(255, v + 18) for v in base))
    y, step = g + 4, 4
    while y < H:
        _rect(d, 0, y, W, y, line)
        step += 2
        y += step
    off = 0
    y = g
    while y < H:
        nxt = y + 4 + (y - g) // 3
        for x in range(-tile + off, W, tile):
            _rect(d, x, y, x, min(nxt, H), line)
        off = (off + tile // 2) % tile
        y = nxt


def _torch_wall(d, x, y):
    _rect(d, x - 1, y, x + 1, y + 1, "G")
    _rect(d, x, y + 2, x, y + 5, "T")
    _rect(d, x - 1, y - 1, x + 1, y - 1, "o")


def _brazier(d, x, g):
    _rect(d, x - 3, g - 9, x + 3, g - 7, "o")
    _rect(d, x - 2, g - 7, x + 2, g - 6, "O")
    _rect(d, x, g - 6, x, g - 1, "O")
    _rect(d, x - 2, g - 1, x + 2, g, "O")


def _window(d, x, y, w, h, sky=(40, 44, 96), moon=True):
    _rect(d, x - 1, y - 1, x + w, y + h, "K")
    _rect(d, x, y, x + w - 1, y + h - 1, sky)
    if moon:
        d.ellipse((x + w - 6, y + 2, x + w - 3, y + 5), fill=(*PAL["i"], 255))
    _rect(d, x + w // 2, y, x + w // 2, y + h - 1, "K")
    _rect(d, x, y + h // 2, x + w - 1, y + h // 2, "K")


def _banner(d, x, y, h, ramp, emblem=True):
    r = art.RAMPS[ramp]
    _rect(d, x - 1, y - 1, x + 7, y - 1, "o")
    _rect(d, x, y, x + 6, y + h, r[1])
    _rect(d, x, y, x, y + h, r[2])
    d.polygon([(x, y + h), (x + 3, y + h - 3), (x + 6, y + h), (x + 6, y + h + 2), (x + 3, y + h - 1), (x, y + h + 2)], fill=(*r[1], 255))
    if emblem:
        d.ellipse((x + 1, y + 3, x + 5, y + 7), fill=(*PAL["Y"], 255))
        d.point((x + 3, y + 5), fill=(*PAL["o"], 255))


def _stars(d, W, y1, rnd, n=40):
    out = []
    for _ in range(n):
        x, y = rnd.randrange(W), rnd.randrange(max(1, int(y1)))
        d.point((x, y), fill=(*rnd.choice([PAL["W"], PAL["g"], PAL["i"]]), 255))
        out.append((x, y))
    return out


def _tree(d, x, g, h, col, col2):
    _rect(d, x - 1, g - h // 3, x + 1, g, (60, 40, 40))
    for k in range(3):
        w = 8 - k * 2
        yy = g - h // 3 - k * (h // 4)
        d.polygon([(x - w, yy), (x + w, yy), (x, yy - h // 3)], fill=(*col, 255))
        d.line((x, yy - h // 3, x + w, yy), fill=(*col2, 255))


def build_background(place: str, W: int, H: int, g: int, rnd: random.Random) -> tuple[Image.Image, list[Light], float, dict]:
    """Dibuja el escenario a plena luz. Devuelve imagen, luces, luz ambiente y extras (partículas, posición del trono...)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    d = ImageDraw.Draw(img)
    lights: list[Light] = []
    amb = 0.32
    ex: dict = {"particles": "motes"}
    cx = W // 2
    if place == "throne":
        _rect(d, 0, 0, W, g, (30, 22, 46))
        for k in range(-H, W + H, 14):  # rombos
            d.line((k, 0, k + g, g), fill=(40, 30, 60, 255))
            d.line((k, 0, k - g, g), fill=(40, 30, 60, 255))
        tx = int(W * (0.62 if W > H else 0.68))
        ex["throne"] = tx
        d.ellipse((tx - 34, g - 52, tx + 34, g + 16), outline=(56, 40, 82, 255))
        d.ellipse((tx - 30, g - 48, tx + 30, g + 12), outline=(48, 34, 72, 255))
        _floor(d, W, g, H, (36, 26, 52), (28, 20, 42), rnd)
        d.ellipse((tx - 30, g - 4, tx + 30, g + 10), fill=(70, 42, 92, 255))
        d.ellipse((tx - 24, g - 2, tx + 24, g + 7), fill=(92, 56, 116, 255))
        _rect(d, tx - 4, g + 6, tx + 4, H, (120, 30, 54))  # alfombra
        # trono
        _rect(d, tx - 9, g - 30, tx + 9, g - 1, "Y")
        _rect(d, tx - 7, g - 28, tx + 7, g - 12, "V")
        _rect(d, tx - 7, g - 28, tx - 6, g - 12, "u")
        _rect(d, tx - 11, g - 14, tx + 11, g - 10, "Y")
        _rect(d, tx - 11, g - 10, tx - 9, g, "o")
        _rect(d, tx + 9, g - 10, tx + 11, g, "o")
        _rect(d, tx - 7, g - 10, tx + 7, g - 7, "V")
        d.polygon([(tx - 3, g - 30), (tx, g - 35), (tx + 3, g - 30)], fill=(*PAL["Y"], 255))
        d.point((tx, g - 32), fill=(*PAL["r"], 255))
        d.line((tx - 9, g - 30, tx + 9, g - 30), fill=(*PAL["y"], 255))
        for bx in (tx - 22, tx + 22):
            _brazier(d, bx, g)
            lights.append(Light(bx, g - 10, 46, 1.0, "brazier"))
        for bx in (int(W * 0.1), int(W * 0.9)):
            if abs(bx - tx) > 30:
                _banner(d, bx - 3, 6, g // 3, "purple")
        lights.append(Light(tx, g - 16, 40, 0.5))
        amb = 0.3
        ex["particles"] = "embers"
    elif place == "dungeon":
        _bricks(d, W, 0, g, (66, 62, 90), (36, 32, 54), rnd)
        _floor(d, W, g, H, (48, 44, 66), (34, 30, 50), rnd)
        n = max(2, W // 80)
        for k in range(n):
            x = int((k + 0.5) * W / n)
            _torch_wall(d, x, g // 2)
            lights.append(Light(x, g // 2 - 3, 50, 1.0, "torch"))
        for k in range(rnd.randint(1, 2)):  # cadenas
            x = rnd.randrange(10, W - 10)
            for y in range(0, g // 2, 3):
                d.point((x, y), fill=(*PAL["g"], 255))
                d.point((x + (y // 3) % 2, y + 1), fill=(*PAL["G"], 255))
        x = rnd.randrange(W // 4, W * 3 // 4)  # ventanuco con barrotes
        _rect(d, x, g // 5, x + 10, g // 5 + 8, "K")
        for b in range(x + 2, x + 10, 3):
            _rect(d, b, g // 5, b, g // 5 + 8, "G")
        for _ in range(2):  # huesos por el suelo
            bx = rnd.randrange(W)
            _rect(d, bx, H - rnd.randint(4, 10), bx + 4, H - 9 + 0, "Z") if False else None
        amb = 0.26
    elif place == "treasury":
        _bricks(d, W, 0, g, (70, 52, 70), (40, 28, 44), rnd)
        _floor(d, W, g, H, (52, 38, 54), (38, 26, 42), rnd)
        vx = int(W * 0.5)
        d.ellipse((vx - 16, g - 36, vx + 16, g - 4), fill=(*PAL["G"], 255), outline=(*PAL["g"], 255))
        d.ellipse((vx - 10, g - 30, vx + 10, g - 10), outline=(*PAL["W"], 255))
        for a in range(0, 360, 60):
            x, y = ddir(a)
            d.line((vx, g - 20, vx + x * 8, g - 20 + y * 8), fill=(*PAL["W"], 255))
        piles = []
        for x in range(4, W, rnd.randint(26, 40)):
            sp = prop_sprite("gold pile")
            paste(img, sp, x + rnd.randint(-3, 3), g + 2, "b")
            piles.append((x, g - 4))
        for x in (int(W * 0.16), int(W * 0.84)):
            _torch_wall(d, x, g // 3)
            lights.append(Light(x, g // 3 - 3, 52, 1.0, "torch"))
        lights.append(Light(cx, g, 70, 0.45))
        ex["particles"] = "sparkles"
        ex["sparkle_pts"] = piles
        amb = 0.36
    elif place == "tavern":
        _rect(d, 0, 0, W, g, (110, 66, 42))
        for x in range(0, W, 7):
            _rect(d, x, 0, x, g, (84, 50, 36))
        _rect(d, 0, g // 3, W, g // 3 + 1, (70, 42, 30))
        _floor(d, W, g, H, (92, 56, 38), (66, 40, 28), rnd, 12)
        fx = int(W * (0.18 if rnd.random() < 0.5 else 0.82))  # chimenea
        _rect(d, fx - 14, g - 26, fx + 14, g, (90, 84, 104))
        _rect(d, fx - 9, g - 16, fx + 9, g, "K")
        _rect(d, fx - 16, g - 28, fx + 16, g - 26, (70, 64, 84))
        lights.append(Light(fx, g - 5, 70, 1.2, "fire"))
        for x in range(10, W, 46):  # barriles al fondo
            if abs(x - fx) > 20:
                paste(img, prop_sprite("barrel"), x, g, "b")
        lx = W - fx
        _rect(d, lx, 0, lx, 10, "K")
        lights.append(Light(lx, 14, 46, 0.9, "lantern"))
        amb = 0.34
        ex["particles"] = "embers"
    elif place == "market":
        _dither_band(d, W, 0, g, (20, 18, 52), (60, 36, 86))
        stars = _stars(d, W, g * 0.6, rnd, 30)
        ex["stars"] = stars
        d.ellipse((W - 30, 8, W - 20, 18), fill=(*PAL["i"], 255))
        for x in range(0, W, 30):  # casas al fondo
            hh = rnd.randint(18, 30)
            _rect(d, x, g - hh, x + 26, g, (44, 36, 66))
            d.polygon([(x - 2, g - hh), (x + 13, g - hh - 10), (x + 28, g - hh)], fill=(36, 28, 56, 255))
            if rnd.random() < 0.7:
                _rect(d, x + 8, g - hh + 6, x + 11, g - hh + 9, "F")
                lights.append(Light(x + 9, g - hh + 7, 14, 0.5))
        _floor(d, W, g, H, (64, 58, 80), (48, 42, 62), rnd, 8)
        for x in range(int(W * 0.12), W, int(W * 0.42)):
            sx = x
            _rect(d, sx - 14, g - 20, sx - 13, g, "T")
            _rect(d, sx + 13, g - 20, sx + 14, g, "T")
            for k in range(-14, 15, 4):
                _rect(d, sx + k, g - 24, sx + k + 1, g - 20, "R")
                _rect(d, sx + k + 2, g - 24, sx + k + 3, g - 20, "w")
            _rect(d, sx - 15, g - 8, sx + 15, g - 6, "t")
            paste(img, prop_sprite(rnd.choice(["health potion", "apple", "bread", "mana potion"])), sx - 6, g - 9, "b")
            paste(img, prop_sprite(rnd.choice(["ruby", "coin stack", "beer", "cheese" if False else "ham"])), sx + 6, g - 9, "b")
            lights.append(Light(sx, g - 18, 34, 0.9, "lantern_hang"))
        amb = 0.42
        ex["particles"] = "fireflies"
    elif place == "castle":
        _dither_band(d, W, 0, g, (14, 14, 44), (50, 34, 88))
        ex["stars"] = _stars(d, W, g * 0.7, rnd, 50)
        mx = int(W * rnd.choice([0.2, 0.8]))
        d.ellipse((mx - 7, 8, mx + 7, 22), fill=(*PAL["i"], 255))
        d.ellipse((mx - 3, 10, mx + 1, 14), fill=(180, 200, 230, 255))
        cxp = W - mx
        bw = 60 if W > H else 46
        base = g - 4
        _rect(d, cxp - bw // 2, base - 30, cxp + bw // 2, base, (40, 36, 70))
        for tx_ in (cxp - bw // 2, cxp + bw // 2 - 10, cxp - 5):
            th = 46 if tx_ == cxp - 5 else 38
            _rect(d, tx_, base - th, tx_ + 10, base, (46, 42, 80))
            for k in range(0, 10, 4):
                _rect(d, tx_ + k, base - th - 3, tx_ + k + 1, base - th, (46, 42, 80))
            _rect(d, tx_ + 4, base - th + 8, tx_ + 6, base - th + 11, "F")
            lights.append(Light(tx_ + 5, base - th + 9, 12, 0.5))
        _rect(d, 0, g - 2, W, H, (32, 52, 46))
        _rect(d, 0, g - 2, W, g - 2, (50, 84, 64))
        for x in range(0, W, 3):
            if rnd.random() < 0.4:
                d.point((x, g - 3), fill=(50, 84, 64, 255))
        d.polygon([(cx - 6, H), (cx + 6, H), (cxp + 4, g), (cxp - 4, g)], fill=(70, 62, 84, 255))
        for x in (int(W * 0.08), int(W * 0.92)):
            _rect(d, x, g - 16, x, g, "T")
            lights.append(Light(x, g - 18, 40, 0.9, "torch"))
        amb = 0.45
        ex["particles"] = "fireflies"
    elif place == "forest":
        _dither_band(d, W, 0, g, (12, 20, 30), (24, 44, 52))
        ex["stars"] = _stars(d, W, g * 0.4, rnd, 18)
        for layer, (c1, c2, hmin) in enumerate((((22, 40, 44), (30, 54, 54), 30), ((18, 52, 42), (36, 80, 58), 40),
                                                 ((14, 40, 32), (26, 66, 46), 52))):
            for x in range(-10, W + 10, 14 + layer * 6):
                _tree(d, x + rnd.randint(-4, 4), g + 2, hmin + rnd.randint(0, 14), c1, c2)
        _rect(d, 0, g, W, H, (28, 46, 34))
        _rect(d, 0, g, W, g, (44, 76, 50))
        for _ in range(4):
            mx_ = rnd.randrange(W)
            paste(img, prop_sprite("mushroom"), mx_, g + rnd.randint(3, max(4, (H - g) // 2)), "b")
        lights.append(Light(int(W * 0.5), g - 10, 90, 0.35))
        amb = 0.4
        ex["particles"] = "fireflies"
    elif place == "cave":
        _rect(d, 0, 0, W, g, (40, 34, 56))
        for _ in range(60):
            x, y, r = rnd.randrange(W), rnd.randrange(g), rnd.randint(4, 12)
            col = rnd.choice([(46, 40, 64), (34, 28, 48), (52, 44, 72)])
            d.ellipse((x - r, y - r // 2, x + r, y + r // 2), fill=(*col, 255))
        for x in range(0, W, 9):  # estalactitas
            hh = rnd.randint(4, 14)
            d.polygon([(x, 0), (x + 6, 0), (x + 3, hh)], fill=(30, 24, 44, 255))
        _floor(d, W, g, H, (44, 38, 60), (34, 28, 48), rnd, 20)
        for _ in range(4):
            x = rnd.randrange(8, W - 8)
            paste(img, prop_sprite("crystal"), x, g + 1, "b")
            lights.append(Light(x, g - 4, 30, 0.8, "crystal"))
        amb = 0.32
        ex["particles"] = "motes"
    elif place == "library":
        _rect(d, 0, 0, W, g, (52, 36, 46))
        for x in range(2, W, 30):
            _rect(d, x, 6, x + 26, g - 1, (84, 50, 36))
            for sh in range(10, g - 2, 9):
                _rect(d, x + 1, sh, x + 25, sh, (60, 36, 26))
                bx = x + 2
                while bx < x + 24:
                    bw_ = rnd.randint(1, 3)
                    col = rnd.choice([PAL["R"], PAL["B"], PAL["L"], PAL["V"], PAL["o"], PAL["C"]])
                    _rect(d, bx, sh - rnd.randint(5, 7), bx + bw_ - 1, sh - 1, col)
                    bx += bw_ + (1 if rnd.random() < 0.3 else 0)
        wx = int(W * 0.5) - 8
        _window(d, wx, 8, 16, 18)
        lights.append(Light(wx + 8, 16, 40, 0.5))
        _floor(d, W, g, H, (70, 46, 40), (54, 34, 30), rnd, 14)
        for x in (int(W * 0.2), int(W * 0.8)):
            paste(img, prop_sprite("candle"), x, g - 1, "b")
            lights.append(Light(x, g - 9, 36, 0.9, "candle"))
        amb = 0.3
    elif place == "bank":
        _rect(d, 0, 0, W, g, (70, 62, 96))
        _rect(d, 0, 0, W, 6, (54, 48, 78))
        for x in range(8, W, 28):
            _rect(d, x, 6, x + 7, g, (186, 178, 200))
            _rect(d, x, 6, x + 1, g, (150, 142, 170))
            _rect(d, x - 1, 6, x + 8, 8, (214, 206, 226))
            _rect(d, x - 1, g - 3, x + 8, g - 1, (214, 206, 226))
        d.ellipse((cx - 12, 12, cx + 12, 36), fill=(*PAL["Y"], 255))
        d.ellipse((cx - 9, 15, cx + 9, 33), fill=(*PAL["y"], 255))
        for row in art.FONT["$"][:7]:
            pass
        sp = text_sprite("$", PAL["o"], 2, None, False)
        paste(img, sp, cx, 24)
        _floor(d, W, g, H, (96, 88, 120), (78, 70, 100), rnd, 16)
        _rect(d, 0, g + 6, W, g + 14, (110, 72, 50)) if False else None
        for x in (int(W * 0.12), int(W * 0.88)):
            _brazier(d, x, g)
            lights.append(Light(x, g - 10, 46, 1.0, "brazier"))
        lights.append(Light(cx, 24, 34, 0.7))
        amb = 0.4
        ex["particles"] = "sparkles"
        ex["sparkle_pts"] = [(cx, 24)]
    elif place == "graveyard":
        _dither_band(d, W, 0, g, (16, 14, 36), (40, 34, 70))
        ex["stars"] = _stars(d, W, g * 0.6, rnd, 30)
        d.ellipse((int(W * 0.75) - 8, 6, int(W * 0.75) + 8, 22), fill=(*PAL["i"], 255))
        for x in range(0, W, 22):
            hh = rnd.randint(12, 22)
            d.line((x, g, x, g - hh), fill=(28, 24, 40, 255), width=2)
            d.line((x, g - hh + 4, x + 6, g - hh - 2), fill=(28, 24, 40, 255))
            d.line((x, g - hh + 8, x - 5, g - hh + 2), fill=(28, 24, 40, 255))
        _rect(d, 0, g, W, H, (34, 40, 46))
        for x in range(6, W, 24):
            paste(img, prop_sprite("tombstone"), x + rnd.randint(-3, 3), g + rnd.randint(1, 4), "b")
        lights.append(Light(int(W * 0.75), 14, 80, 0.45))
        amb = 0.36
        ex["particles"] = "fog"
    elif place == "lava":
        _rect(d, 0, 0, W, g, (36, 20, 28))
        for _ in range(50):
            x, y, r = rnd.randrange(W), rnd.randrange(g), rnd.randint(3, 10)
            d.ellipse((x - r, y - r // 2, x + r, y + r // 2), fill=(*rnd.choice([(44, 24, 32), (30, 16, 24)]), 255))
        _rect(d, 0, g, W, H, (50, 30, 34))
        ly = g + (H - g) // 2
        _rect(d, 0, ly, W, H, "x")
        for x in range(0, W, 2):
            d.point((x, ly + (x // 2) % 2), fill=(*PAL["F"], 255))
        _rect(d, 0, ly + 3, W, H, "F") if H - ly > 8 else None
        for x in range(0, W, 40):
            lights.append(Light(x + 20, ly, 60, 0.9, "lava"))
        for _ in range(3):
            paste(img, prop_sprite("skull"), rnd.randrange(W), g + 3, "b")
        amb = 0.24
        ex["particles"] = "embers_up"
        ex["lava_y"] = ly
    elif place == "village":
        _dither_band(d, W, 0, g, (20, 24, 60), (70, 50, 100))
        ex["stars"] = _stars(d, W, g * 0.5, rnd, 30)
        for x in range(-6, W, 36):
            hh = rnd.randint(20, 28)
            col = rnd.choice([(150, 110, 80), (130, 120, 140), (160, 130, 90)])
            _rect(d, x, g - hh, x + 28, g, col)
            d.polygon([(x - 3, g - hh), (x + 14, g - hh - 12), (x + 31, g - hh)], fill=(*rnd.choice([PAL["R"], PAL["m"], PAL["T"]]), 255))
            _rect(d, x + 4, g - hh + 6, x + 9, g - hh + 11, "F")
            _rect(d, x + 18, g - 10, x + 23, g, "h")
            lights.append(Light(x + 6, g - hh + 8, 18, 0.7))
        _rect(d, 0, g, W, H, (60, 56, 70))
        for x in (int(W * 0.3), int(W * 0.75)):
            _rect(d, x, g - 20, x, g, "G")
            _rect(d, x - 2, g - 23, x + 2, g - 20, "o")
            lights.append(Light(x, g - 21, 40, 0.9, "lantern"))
        amb = 0.42
        ex["particles"] = "fireflies"
    elif place == "inn":
        _rect(d, 0, 0, W, g, (120, 82, 60))
        for x in range(0, W, 9):
            _rect(d, x, 0, x, g, (96, 64, 46))
        wx = int(W * 0.3)
        _window(d, wx, 10, 18, 16)
        lights.append(Light(wx + 9, 18, 40, 0.5))
        _floor(d, W, g, H, (100, 64, 44), (76, 48, 34), rnd, 10)
        bx = int(W * 0.8)
        _rect(d, bx - 22, g - 10, bx + 18, g, "T")
        _rect(d, bx - 20, g - 13, bx + 16, g - 9, "B")
        _rect(d, bx + 10, g - 15, bx + 16, g - 11, "w")
        _rect(d, bx - 24, g - 18, bx - 22, g, "h")
        tx_ = int(W * 0.12)
        _rect(d, tx_ - 6, g - 10, tx_ + 6, g - 9, "T")
        _rect(d, tx_ - 1, g - 9, tx_ + 1, g, "h")
        paste(img, prop_sprite("candle"), tx_, g - 10, "b")
        lights.append(Light(tx_, g - 18, 46, 1.0, "candle"))
        amb = 0.32
    elif place == "mine":
        _rect(d, 0, 0, W, g, (60, 46, 52))
        for _ in range(50):
            x, y, r = rnd.randrange(W), rnd.randrange(g), rnd.randint(3, 9)
            d.ellipse((x - r, y - r // 2, x + r, y + r // 2), fill=(*rnd.choice([(70, 54, 60), (50, 38, 44)]), 255))
        for _ in range(12):
            x, y = rnd.randrange(W), rnd.randrange(g)
            d.point((x, y), fill=(*PAL["Y"], 255))
        for x in range(0, W, 50):
            _rect(d, x, 4, x + 3, g, "T")
            _rect(d, x - 4, 2, x + 48, 6, "T")
            _rect(d, x + 24, 7, x + 24, 12, "K")
            lights.append(Light(x + 24, 15, 40, 0.9, "lantern"))
        _floor(d, W, g, H, (66, 52, 54), (50, 38, 42), rnd, 18)
        _rect(d, 0, g + 5, W, g + 5, "g")
        _rect(d, 0, g + 9, W, g + 9, "g")
        for x in range(0, W, 5):
            _rect(d, x, g + 4, x + 1, g + 10, "h")
        amb = 0.28
        ex["particles"] = "motes"
    elif place == "shop":
        _rect(d, 0, 0, W, g, (84, 60, 70))
        for sh in (14, 30, 46):
            if sh < g - 16:
                _rect(d, 0, sh, W, sh + 1, "T")
                x = 4
                while x < W - 8:
                    paste(img, prop_sprite(rnd.choice(["health potion", "mana potion", "poison", "elixir", "book", "scroll", "ruby", "emerald"])), x + 4, sh, "b")
                    x += rnd.randint(12, 18)
        _floor(d, W, g, H, (80, 56, 46), (62, 42, 36), rnd, 12)
        _rect(d, 0, g - 12, W, g, "t") if False else None
        cxx = int(W * 0.66)
        _rect(d, cxx - 26, g - 12, cxx + 26, g, "T")
        _rect(d, cxx - 26, g - 13, cxx + 26, g - 12, "t")
        paste(img, prop_sprite("scale"), cxx + 10, g - 13, "b")
        for x in (int(W * 0.08), int(W * 0.92)):
            _torch_wall(d, x, g // 2)
            lights.append(Light(x, g // 2 - 3, 50, 1.0, "torch"))
        amb = 0.36
    elif place == "dawn":
        _dither_band(d, W, 0, g // 2, (90, 70, 150), (230, 130, 120))
        _dither_band(d, W, g // 2, g, (230, 130, 120), (255, 200, 120))
        sx = int(W * rnd.choice([0.3, 0.7]))
        d.ellipse((sx - 12, g - 14, sx + 12, g + 10), fill=(*PAL["y"], 255))
        d.ellipse((sx - 9, g - 11, sx + 9, g + 7), fill=(*PAL["f"], 255))
        for k, col in enumerate(((150, 90, 130), (110, 70, 120))):
            pts = [(0, g)]
            for x in range(0, W + 20, 20):
                pts.append((x, g - rnd.randint(8, 22) + k * 6))
            pts.append((W, g))
            d.polygon(pts, fill=(*col, 255))
        _rect(d, 0, g, W, H, (70, 130, 70))
        _rect(d, 0, g, W, g, (130, 200, 100))
        for x in range(0, W, 2):
            if rnd.random() < 0.5:
                d.point((x, g + rnd.randint(1, max(2, H - g - 1))), fill=(90, 160, 80, 255))
        for _ in range(3):  # pájaros
            bx, by = rnd.randrange(W), rnd.randrange(8, g // 2)
            d.point((bx, by), fill=(60, 40, 80, 255))
            d.point((bx - 1, by - 1), fill=(60, 40, 80, 255))
            d.point((bx + 1, by - 1), fill=(60, 40, 80, 255))
        amb = 0.98
        ex["particles"] = "petals"
    elif place == "harbor":
        _dither_band(d, W, 0, g - 10, (18, 20, 54), (54, 40, 92))
        ex["stars"] = _stars(d, W, g * 0.5, rnd, 30)
        d.ellipse((int(W * 0.8) - 6, 8, int(W * 0.8) + 6, 20), fill=(*PAL["i"], 255))
        _rect(d, 0, g - 10, W, H, (30, 44, 90))
        for y in range(g - 9, H, 3):
            for x in range(rnd.randrange(6), W, 9):
                _rect(d, x, y, x + 3, y, (60, 80, 140))
        sx = int(W * 0.65)
        sp = prop_sprite("ship")
        sp = sp.resize((sp.width * 2, sp.height * 2), Image.NEAREST)
        paste(img, sp, sx, g - 6, "b")
        _rect(d, 0, g - 2, int(W * 0.45), g + 2, "T")
        for x in range(2, int(W * 0.45), 10):
            _rect(d, x, g + 2, x + 1, H, "h")
        _rect(d, 0, g + 3, int(W * 0.45), H, (40, 30, 34)) if False else None
        for x in (int(W * 0.1), int(W * 0.4)):
            _rect(d, x, g - 16, x, g - 2, "T")
            lights.append(Light(x, g - 18, 40, 0.9, "lantern"))
        amb = 0.4
        ex["particles"] = "motes"
    elif place == "desert":
        _dither_band(d, W, 0, g, (250, 170, 90), (255, 220, 140))
        sx = int(W * rnd.choice([0.25, 0.75]))
        d.ellipse((sx - 10, 8, sx + 10, 28), fill=(*PAL["f"], 255))
        px = W - sx
        for k, (w_, col) in enumerate(((40, (200, 140, 80)), (26, (176, 118, 70)))):
            x = px + (k * 30 - 15)
            d.polygon([(x - w_ // 2, g), (x, g - w_ // 2 - 4), (x + w_ // 2, g)], fill=(*col, 255))
            d.line((x, g - w_ // 2 - 4, x + w_ // 2, g), fill=(150, 96, 60, 255))
        pts = [(0, g)] + [(x, g - 4 - int(3 * math.sin(x / 12 + 1))) for x in range(0, W + 8, 8)] + [(W, g)]
        d.polygon(pts, fill=(230, 180, 110, 255))
        _rect(d, 0, g, W, H, (236, 194, 124))
        for _ in range(40):
            d.point((rnd.randrange(W), rnd.randrange(g, H)), fill=(214, 168, 100, 255))
        for _ in range(2):
            cx_ = rnd.randrange(8, W - 8)
            _rect(d, cx_, g - 12, cx_ + 2, g, (60, 140, 70))
            _rect(d, cx_ - 3, g - 9, cx_ - 2, g - 5, (60, 140, 70))
            _rect(d, cx_ + 4, g - 10, cx_ + 5, g - 6, (60, 140, 70))
        amb = 0.95
        ex["particles"] = "sand"
    elif place == "snow":
        _dither_band(d, W, 0, g, (40, 50, 100), (120, 130, 180))
        for k, col in enumerate(((150, 160, 200), (190, 200, 230))):
            pts = [(0, g)] + [(x, g - rnd.randint(14, 34) + k * 10) for x in range(0, W + 24, 24)] + [(W, g)]
            d.polygon(pts, fill=(*col, 255))
        for x in range(0, W, 34):
            hh = rnd.randint(14, 20)
            _rect(d, x + 4, g - hh, x + 26, g, (130, 90, 70))
            d.polygon([(x + 1, g - hh), (x + 15, g - hh - 9), (x + 29, g - hh)], fill=(*PAL["w"], 255))
            _rect(d, x + 8, g - hh + 5, x + 11, g - hh + 8, "F")
            lights.append(Light(x + 9, g - hh + 6, 16, 0.6))
        _rect(d, 0, g, W, H, (220, 228, 244))
        _rect(d, 0, g, W, g, (250, 252, 255))
        amb = 0.62
        ex["particles"] = "snow"
    elif place == "swamp":
        _dither_band(d, W, 0, g, (20, 34, 30), (44, 70, 50))
        for x in range(-8, W, 22):
            _rect(d, x + 6, g - 40, x + 9, g, (40, 50, 40))
            d.line((x + 8, g - 30, x + 18, g - 36), fill=(40, 50, 40, 255))
            d.line((x + 7, g - 22, x - 2, g - 28), fill=(40, 50, 40, 255))
            for k in range(3):
                d.line((x + 14 + k * 2, g - 36, x + 14 + k * 2, g - 28 + k * 2), fill=(60, 90, 60, 255))
        _rect(d, 0, g, W, H, (50, 70, 44))
        ly = g + 4
        _rect(d, 0, ly, W, H, (60, 100, 60))
        for x in range(0, W, 3):
            if rnd.random() < 0.3:
                d.point((x, ly), fill=(110, 160, 80, 255))
        lights.append(Light(int(W * 0.5), g - 10, 90, 0.35))
        amb = 0.36
        ex["particles"] = "fireflies"
        ex["bubbles_y"] = ly
    elif place == "ruins":
        _dither_band(d, W, 0, g, (40, 80, 70), (70, 120, 90))
        for x in range(0, W, 40):
            _rect(d, x + 6, g - 44, x + 16, g, (120, 116, 100))
            _rect(d, x + 4, g - 46, x + 18, g - 42, (150, 146, 126))
            for y in range(g - 40, g, 6):
                _rect(d, x + 6, y, x + 16, y, (96, 92, 80))
            for k in range(4):
                vx = x + 6 + rnd.randrange(10)
                d.line((vx, g - 44, vx + rnd.randint(-2, 2), g - 44 + rnd.randint(8, 22)), fill=(60, 140, 70, 255))
        d.polygon([(int(W * 0.5) - 26, g - 24), (int(W * 0.5), g - 44), (int(W * 0.5) + 26, g - 24)], fill=(100, 96, 84, 255))
        _rect(d, int(W * 0.5) - 22, g - 24, int(W * 0.5) + 22, g, (110, 106, 92))
        _rect(d, int(W * 0.5) - 5, g - 14, int(W * 0.5) + 5, g, "K")
        _floor(d, W, g, H, (90, 110, 80), (70, 90, 64), rnd, 14)
        for x in (int(W * 0.5) - 14, int(W * 0.5) + 14):
            _brazier(d, x, g)
            lights.append(Light(x, g - 10, 40, 0.9, "brazier"))
        amb = 0.55
        ex["particles"] = "fireflies"
    elif place == "sky":
        _dither_band(d, W, 0, H, (110, 170, 240), (200, 230, 255))
        for _ in range(6):
            paste(img, prop_sprite("cloud"), rnd.randrange(W), rnd.randrange(4, H - 10))
        isl = [(int(W * 0.5), g, 60), (int(W * 0.12), g - 30, 24), (int(W * 0.88), g - 24, 26)]
        for (x, y, w_) in isl:
            d.polygon([(x - w_ // 2, y), (x + w_ // 2, y), (x + w_ // 4, y + 12), (x, y + 20), (x - w_ // 4, y + 12)], fill=(120, 90, 70, 255))
            _rect(d, x - w_ // 2, y - 2, x + w_ // 2, y, (90, 180, 80))
            _rect(d, x - w_ // 2, y - 2, x + w_ // 2, y - 2, (140, 220, 110))
        _tree(d, int(W * 0.5) + 22, g - 2, 18, (60, 150, 70), (100, 200, 90))
        amb = 0.98
        ex["particles"] = "petals"
    elif place == "underwater":
        _dither_band(d, W, 0, H, (40, 100, 170), (14, 30, 80))
        for x in range(0, W, 12):  # rayos de luz
            if rnd.random() < 0.4:
                d.polygon([(x, 0), (x + 4, 0), (x + 14, g), (x + 10, g)], fill=(60, 130, 200, 255))
        _rect(d, 0, g, W, H, (180, 160, 110))
        for x in range(0, W, 7):
            hh = rnd.randint(6, 18)
            for y in range(hh):
                d.point((x + int(math.sin(y / 2) * 1.5), g - y), fill=(*rnd.choice([(60, 160, 80), (40, 120, 70)]), 255))
        for _ in range(3):
            paste(img, prop_sprite("fish"), rnd.randrange(W), rnd.randrange(10, g - 20))
        paste(img, prop_sprite("chest"), int(W * 0.8), g + 2, "b")
        lights.append(Light(int(W * 0.5), 0, 120, 0.4))
        amb = 0.5
        ex["particles"] = "bubbles"
    elif place == "lab":
        _bricks(d, W, 0, g, (70, 60, 84), (44, 36, 56), rnd)
        for sh in (16, 34):
            _rect(d, 0, sh, W, sh + 1, "T")
            x = 4
            while x < W - 6:
                paste(img, prop_sprite(rnd.choice(["health potion", "mana potion", "poison", "elixir", "love potion", "crystal"])), x + 3, sh, "b")
                x += rnd.randint(9, 14)
        _floor(d, W, g, H, (60, 52, 70), (46, 40, 56), rnd, 14)
        cx_ = int(W * 0.7)
        paste(img, prop_sprite("cauldron"), cx_, g + 1, "b")
        lights.append(Light(cx_, g - 6, 50, 1.0, "fire"))
        _rect(d, int(W * 0.15) - 10, g - 9, int(W * 0.15) + 10, g - 8, "T")
        paste(img, prop_sprite("book"), int(W * 0.15), g - 9, "b")
        paste(img, prop_sprite("candle"), int(W * 0.15) + 8, g - 9, "b")
        lights.append(Light(int(W * 0.15) + 8, g - 18, 30, 0.8, "candle"))
        amb = 0.3
        ex["particles"] = "magic"
    elif place == "arena":
        _dither_band(d, W, 0, g // 3, (40, 30, 70), (90, 60, 100))
        for row in range(4):
            y0 = g // 3 + row * 8
            _rect(d, 0, y0, W, y0 + 7, (120 - row * 8, 96 - row * 6, 90 - row * 6))
            for x in range(1, W, 3):
                d.point((x, y0 + 2 + (x % 2)), fill=(*rnd.choice([PAL["S"], PAL["s"], PAL["d"], PAL["R"], PAL["B"]]), 255))
        _rect(d, 0, g - 6, W, g, (150, 120, 90))
        _rect(d, 0, g, W, H, (200, 160, 110))
        for _ in range(40):
            d.point((rnd.randrange(W), rnd.randrange(g, H)), fill=(180, 140, 96, 255))
        for x in (int(W * 0.06), int(W * 0.94)):
            _brazier(d, x, g)
            lights.append(Light(x, g - 10, 50, 1.0, "brazier"))
        amb = 0.55
        ex["particles"] = "sand"
        ex["crowd"] = (g // 3, g // 3 + 32)
    elif place == "farm":
        _dither_band(d, W, 0, g, (240, 150, 110), (255, 210, 150))
        sx = int(W * 0.8)
        d.ellipse((sx - 8, g - 18, sx + 8, g - 2), fill=(*PAL["y"], 255))
        bx = int(W * 0.22)
        _rect(d, bx - 16, g - 24, bx + 16, g, (180, 50, 50))
        d.polygon([(bx - 19, g - 24), (bx, g - 36), (bx + 19, g - 24)], fill=(120, 40, 40, 255))
        _rect(d, bx - 6, g - 14, bx + 6, g, (240, 230, 210))
        d.line((bx - 6, g - 14, bx + 6, g), fill=(180, 50, 50, 255))
        d.line((bx + 6, g - 14, bx - 6, g), fill=(180, 50, 50, 255))
        _rect(d, 0, g, W, H, (150, 120, 60))
        for y in range(g + 2, H, 4):
            _rect(d, 0, y, W, y + 1, (120, 160, 70))
        for x in range(int(W * 0.5), W, 6):
            paste(img, prop_sprite("wheat"), x, g + 1, "b")
        amb = 0.9
        ex["particles"] = "petals"
    elif place == "space":
        _rect(d, 0, 0, W, H, (10, 8, 26))
        ex["stars"] = _stars(d, W, H, rnd, 80)
        d.ellipse((int(W * 0.78) - 16, 10, int(W * 0.78) + 16, 42), fill=(*PAL["v"], 255))
        d.ellipse((int(W * 0.78) - 16, 10, int(W * 0.78) + 6, 42), fill=(*PAL["V"], 255))
        d.ellipse((int(W * 0.78) - 26, 23, int(W * 0.78) + 26, 29), outline=(*PAL["y"], 255))
        _rect(d, 0, g, W, H, (150, 146, 170))
        for _ in range(8):
            x, r = rnd.randrange(W), rnd.randint(2, 5)
            d.ellipse((x - r, g + 3, x + r, g + 3 + r), fill=(120, 116, 140, 255))
        d.ellipse((int(W * 0.15) - 8, 10, int(W * 0.15) + 8, 26), fill=(80, 140, 220, 255))
        d.ellipse((int(W * 0.15) - 4, 13, int(W * 0.15) + 3, 20), fill=(80, 170, 90, 255))
        amb = 0.7
        ex["particles"] = "motes"
    elif place == "sewer":
        _bricks(d, W, 0, g, (60, 70, 60), (36, 44, 38), rnd)
        for x in range(10, W, 50):
            d.ellipse((x, g // 3, x + 16, g // 3 + 16), fill=(20, 24, 22, 255), outline=(90, 100, 90, 255))
            _rect(d, x + 6, g // 3 + 14, x + 9, g, (90, 150, 70))
        _rect(d, 0, g, W, H, (40, 50, 40))
        ly = g + 5
        _rect(d, 0, ly, W, H, (70, 110, 60))
        for x in range(0, W, 4):
            d.point((x, ly + (x // 4) % 2), fill=(110, 160, 80, 255))
        for x in (int(W * 0.3), int(W * 0.8)):
            _torch_wall(d, x, g // 2)
            lights.append(Light(x, g // 2 - 3, 44, 0.9, "torch"))
        amb = 0.28
        ex["particles"] = "drips"
        ex["bubbles_y"] = ly
    elif place == "battlements":
        _dither_band(d, W, 0, g - 14, (20, 20, 60), (80, 50, 100))
        ex["stars"] = _stars(d, W, g * 0.5, rnd, 40)
        d.ellipse((int(W * 0.2) - 7, 8, int(W * 0.2) + 7, 22), fill=(*PAL["i"], 255))
        for x in range(0, W, 5):  # luces de la ciudad abajo
            if rnd.random() < 0.5:
                d.point((x, g - 15 - rnd.randint(0, 4)), fill=(*rnd.choice([PAL["F"], PAL["y"]]), 255))
        _rect(d, 0, g - 12, W, H, (70, 66, 96))
        for x in range(0, W, 12):
            _rect(d, x, g - 18, x + 6, g - 12, (84, 80, 112))
            _rect(d, x, g - 18, x + 6, g - 18, (110, 104, 140))
        _floor(d, W, g, H, (80, 76, 104), (64, 60, 86), rnd, 16)
        for x in (int(W * 0.1), int(W * 0.9)):
            _rect(d, x, g - 16, x, g, "T")
            lights.append(Light(x, g - 18, 40, 0.9, "torch"))
        _banner(d, int(W * 0.55), g - 40, 16, "red") if False else None
        amb = 0.42
        ex["particles"] = "motes"
    elif place == "guild":
        _rect(d, 0, 0, W, g, (96, 70, 56))
        for x in range(0, W, 8):
            _rect(d, x, 0, x, g, (80, 56, 44))
        nx = int(W * 0.5)
        sp = prop_sprite("notice")
        sp = sp.resize((sp.width * 2, sp.height * 2), Image.NEAREST)
        paste(img, sp, nx, g - 8, "b")
        for x in (int(W * 0.15), int(W * 0.85)):
            _banner(d, x - 3, 4, g // 3, rnd.choice(["red", "blue", "green"]))
        _floor(d, W, g, H, (100, 70, 50), (80, 54, 40), rnd, 12)
        for x in (int(W * 0.25), int(W * 0.75)):
            _rect(d, x - 10, g - 8, x + 10, g - 7, "T")
            _rect(d, x - 9, g - 7, x - 8, g, "h")
            _rect(d, x + 8, g - 7, x + 9, g, "h")
            paste(img, prop_sprite("beer"), x - 4, g - 8, "b")
        lights.append(Light(nx, 6, 40, 0.8, "lantern"))
        lights.append(Light(int(W * 0.05), g // 2, 40, 0.8, "torch"))
        _torch_wall(d, int(W * 0.05), g // 2 + 3)
        amb = 0.38
    elif place == "casino":
        _rect(d, 0, 0, W, g, (60, 20, 44))
        for x in range(0, W, 10):
            for y in range(0, g, 10):
                d.point((x + (y // 10) % 2 * 5, y), fill=(90, 34, 66, 255))
        tx_ = int(W * 0.62)
        d.ellipse((tx_ - 28, g - 12, tx_ + 28, g + 4), fill=(*PAL["e"], 255), outline=(*PAL["T"], 255))
        paste(img, prop_sprite("cards"), tx_ - 10, g - 4)
        paste(img, prop_sprite("dice"), tx_ + 10, g - 5)
        _floor(d, W, g, H, (100, 30, 50), (80, 20, 40), rnd, 10)
        for x in range(8, W, 32):
            _rect(d, x, 0, x, 6, "K")
            lights.append(Light(x, 9, 34, 0.8, "lantern"))
        amb = 0.32
        ex["particles"] = "sparkles"
        ex["sparkle_pts"] = [(tx_, g - 6)]
    elif place == "forge":
        _bricks(d, W, 0, g, (90, 60, 50), (50, 32, 30), rnd)
        fx_ = int(W * 0.2)
        _rect(d, fx_ - 16, g - 30, fx_ + 16, g, (70, 64, 80))
        d.ellipse((fx_ - 10, g - 22, fx_ + 10, g - 2), fill=(*PAL["K"], 255))
        lights.append(Light(fx_, g - 8, 80, 1.3, "fire"))
        paste(img, prop_sprite("anvil"), int(W * 0.62), g + 1, "b")
        for x in range(int(W * 0.75), W, 9):
            paste(img, prop_sprite(rnd.choice(["sword", "axe", "hammer", "shield"])), x, g // 2)
        _floor(d, W, g, H, (66, 50, 46), (50, 36, 34), rnd, 14)
        amb = 0.3
        ex["particles"] = "embers"
    elif place == "tomb":
        _rect(d, 0, 0, W, g, (150, 116, 70))
        for y in range(4, g, 8):
            for x in range(rnd.randrange(6), W, 12):
                col = rnd.choice([(110, 80, 50), (190, 150, 60), (90, 60, 40)])
                d.point((x, y), fill=(*col, 255))
                d.point((x + 1, y + 1), fill=(*col, 255))
                d.point((x + 2, y), fill=(*col, 255))
        _floor(d, W, g, H, (130, 100, 60), (110, 80, 50), rnd, 16)
        cx_ = int(W * 0.5)
        _rect(d, cx_ - 9, g - 22, cx_ + 9, g, (200, 160, 60))
        d.ellipse((cx_ - 6, g - 21, cx_ + 6, g - 12), fill=(*PAL["y"], 255))
        d.point((cx_ - 2, g - 17), fill=(*PAL["n"], 255))
        d.point((cx_ + 2, g - 17), fill=(*PAL["n"], 255))
        for x in (cx_ - 20, cx_ + 20):
            _brazier(d, x, g)
            lights.append(Light(x, g - 10, 46, 1.0, "brazier"))
        amb = 0.32
        ex["particles"] = "sand"
    elif place == "ice":
        _rect(d, 0, 0, W, g, (60, 90, 140))
        for _ in range(40):
            x, y, r = rnd.randrange(W), rnd.randrange(g), rnd.randint(4, 10)
            d.polygon([(x - r, y), (x, y - r), (x + r, y), (x, y + r)], fill=(*rnd.choice([(80, 120, 170), (100, 150, 200), (50, 76, 120)]), 255))
        for x in range(0, W, 8):
            hh = rnd.randint(4, 12)
            d.polygon([(x, 0), (x + 6, 0), (x + 3, hh)], fill=(170, 210, 240, 255))
        _rect(d, 0, g, W, H, (170, 210, 240))
        _rect(d, 0, g, W, g, (230, 245, 255))
        for _ in range(4):
            x = rnd.randrange(8, W - 8)
            paste(img, prop_sprite("crystal"), x, g + 1, "b")
            lights.append(Light(x, g - 4, 30, 0.7, "crystal"))
        amb = 0.5
        ex["particles"] = "snow"
    elif place == "beach":
        _dither_band(d, W, 0, g - 12, (90, 170, 240), (190, 230, 255))
        sx = int(W * 0.78)
        d.ellipse((sx - 9, 6, sx + 9, 24), fill=(*PAL["f"], 255))
        _rect(d, 0, g - 12, W, g, (40, 130, 200))
        for y in range(g - 11, g, 3):
            for x in range(rnd.randrange(6), W, 10):
                _rect(d, x, y, x + 4, y, (110, 190, 240))
        _rect(d, 0, g, W, H, (240, 210, 150))
        for x in range(0, W, 2):
            d.point((x, g + (x // 2) % 2), fill=(250, 250, 250, 255))
        px_ = int(W * 0.15)
        d.line((px_, g, px_ + 4, g - 26), fill=(130, 90, 50, 255), width=2)
        for a in (-60, -20, 20, 60, 100):
            dx, dy = ddir(a + 90)
            d.line((px_ + 4, g - 26, px_ + 4 + dx * 10, g - 26 + dy * 6 + 3), fill=(60, 160, 70, 255), width=2)
        for _ in range(3):
            d.point((rnd.randrange(W), rnd.randrange(8, g // 2)), fill=(250, 250, 250, 255))
        amb = 0.98
        ex["particles"] = "petals"
    elif place == "mountain":
        _dither_band(d, W, 0, g, (70, 110, 190), (200, 220, 250))
        for k, (col, hmin, hmax) in enumerate((((140, 150, 190), 30, 60), ((100, 110, 150), 20, 40))):
            pts = [(0, g)]
            for x in range(-10, W + 30, 26):
                pk = g - rnd.randint(hmin, hmax)
                pts += [(x, g - hmin // 3), (x + 13, pk)]
                if k == 0:
                    d.polygon([(x + 9, pk + 6), (x + 13, pk), (x + 17, pk + 6)], fill=(*PAL["w"], 255))
            pts.append((W, g))
            d.polygon(pts, fill=(*col, 255))
        _rect(d, 0, g, W, H, (110, 100, 96))
        _rect(d, 0, g, W, g, (150, 140, 130))
        fx_ = int(W * 0.82)
        _rect(d, fx_, g - 22, fx_, g, "T")
        d.polygon([(fx_ + 1, g - 22), (fx_ + 10, g - 19), (fx_ + 1, g - 16)], fill=(*PAL["R"], 255))
        amb = 0.95
        ex["particles"] = "snow"
    elif place == "bridge":
        _dither_band(d, W, 0, H, (40, 30, 70), (14, 10, 26))
        ex["stars"] = _stars(d, W, g * 0.5, rnd, 30)
        _rect(d, 0, g - 30, int(W * 0.12), H, (70, 60, 80))
        _rect(d, W - int(W * 0.12), g - 30, W, H, (70, 60, 80))
        for x in range(int(W * 0.12), W - int(W * 0.12), 4):
            sag = int(4 * math.sin(math.pi * (x - W * 0.12) / (W * 0.76)))
            _rect(d, x, g + sag, x + 2, g + sag + 1, "T")
            if x % 12 == 0:
                d.line((x, g + sag, x, g + sag - 12), fill=(*PAL["h"], 255))
        d.line((int(W * 0.12), g - 12, W - int(W * 0.12), g - 12), fill=(*PAL["h"], 255))
        for x in (int(W * 0.1), int(W * 0.9)):
            _rect(d, x, g - 18, x, g, "T")
            lights.append(Light(x, g - 20, 40, 0.9, "torch"))
        amb = 0.36
        ex["particles"] = "fireflies"
    elif place == "waterfall":
        _dither_band(d, W, 0, g, (30, 80, 70), (60, 120, 90))
        cx_ = int(W * 0.6)
        _rect(d, 0, 0, cx_ - 14, g, (70, 90, 80))
        _rect(d, cx_ + 14, 0, W, g, (60, 80, 74))
        _rect(d, cx_ - 12, 0, cx_ + 12, g, (110, 180, 230))
        for y in range(0, g, 3):
            for x in range(cx_ - 12, cx_ + 12, 4):
                d.point((x + (y // 3) % 4, y), fill=(220, 240, 255, 255))
        _rect(d, 0, g, W, H, (50, 120, 170))
        for x in range(0, W, 3):
            d.point((x, g + 1 + (x % 2)), fill=(200, 230, 250, 255))
        for _ in range(8):
            x = rnd.randrange(W)
            d.line((x, 0, x + rnd.randint(-2, 2), rnd.randint(6, 20)), fill=(60, 140, 70, 255))
        amb = 0.85
        ex["particles"] = "bubbles"
        ex["falls"] = (cx_ - 12, cx_ + 12, g)
    elif place == "cathedral":
        _rect(d, 0, 0, W, g, (60, 54, 80))
        for x in range(10, W, 46):
            d.ellipse((x, 6, x + 20, 26), fill=(40, 34, 60, 255))
            _rect(d, x, 16, x + 20, g - 10, (40, 34, 60))
            for k, col in enumerate((PAL["R"], PAL["B"], PAL["Y"], PAL["L"])):
                _rect(d, x + 2 + k * 4, 18, x + 5 + k * 4, g - 14, col)
            lights.append(Light(x + 10, 30, 36, 0.7))
        for x in range(0, W, 24):
            _rect(d, x + 30, 0, x + 34, g, (90, 84, 110))
        _floor(d, W, g, H, (90, 80, 100), (70, 62, 84), rnd, 12)
        _rect(d, int(W * 0.5) - 5, g + 4, int(W * 0.5) + 5, H, (130, 30, 54))
        for x in (int(W * 0.3), int(W * 0.7)):
            paste(img, prop_sprite("candle"), x, g, "b")
            lights.append(Light(x, g - 9, 30, 0.8, "candle"))
        amb = 0.38
        ex["particles"] = "motes"
    elif place == "academy":
        _rect(d, 0, 0, W, g, (90, 80, 110))
        _rect(d, 0, g - 14, W, g, (110, 70, 50))
        bx = int(W * 0.5)
        _rect(d, bx - 30, 8, bx + 30, 36, (40, 70, 50))
        _rect(d, bx - 31, 7, bx + 31, 7, "T")
        _rect(d, bx - 31, 37, bx + 31, 38, "T")
        sp = text_sprite("$ = %", PAL["w"], 1, None, False)
        paste(img, sp, bx, 18)
        d.line((bx - 20, 28, bx - 6, 24), fill=(*PAL["w"], 255))
        d.line((bx - 6, 24, bx + 6, 30), fill=(*PAL["w"], 255))
        d.line((bx + 6, 30, bx + 20, 20), fill=(*PAL["w"], 255))
        for x in range(0, W, 30):
            if abs(x - bx) > 36:
                _window(d, x + 6, 10, 12, 16, sky=(120, 170, 230), moon=False)
        _floor(d, W, g, H, (130, 100, 70), (110, 80, 56), rnd, 12)
        lights.append(Light(bx, 20, 80, 0.4))
        amb = 0.7
    elif place == "kitchen":
        _bricks(d, W, 0, g, (150, 120, 100), (110, 84, 70), rnd, 8, 5)
        ox = int(W * 0.25)
        d.ellipse((ox - 16, g - 30, ox + 16, g + 2), fill=(90, 70, 70, 255))
        d.ellipse((ox - 10, g - 20, ox + 10, g + 2), fill=(*PAL["K"], 255))
        lights.append(Light(ox, g - 6, 60, 1.2, "fire"))
        for x in range(int(W * 0.5), W - 10, 12):
            d.line((x, 4, x, 10), fill=(*PAL["G"], 255))
            d.ellipse((x - 4, 10, x + 4, 16), fill=(*PAL["g"], 255))
        _rect(d, int(W * 0.55), g - 10, int(W * 0.95), g - 9, "t")
        _rect(d, int(W * 0.55), g - 9, int(W * 0.95), g, "T")
        for k, it in enumerate(["bread", "cheese", "carrot", "ham", "pie"]):
            paste(img, prop_sprite(it), int(W * 0.58) + k * 11, g - 10, "b")
        _floor(d, W, g, H, (150, 130, 110), (120, 100, 86), rnd, 10)
        amb = 0.4
        ex["particles"] = "embers"
    elif place == "city":
        _dither_band(d, W, 0, g, (130, 180, 240), (230, 210, 200))
        for k, col in enumerate(((170, 170, 200), (140, 140, 176))):
            for x in range(-4 + k * 9, W, 18):
                hh = rnd.randint(28, 50) - k * 8
                _rect(d, x, g - hh, x + 14, g, col)
                for wy in range(g - hh + 4, g - 4, 6):
                    for wx in (x + 3, x + 9):
                        _rect(d, wx, wy, wx + 2, wy + 2, (90, 110, 160) if k else (110, 130, 180))
        cx_ = int(W * 0.5)
        _rect(d, cx_ - 4, g - 60, cx_ + 4, g, (200, 190, 170))
        d.polygon([(cx_ - 6, g - 60), (cx_, g - 70), (cx_ + 6, g - 60)], fill=(*PAL["R"], 255))
        d.ellipse((cx_ - 3, g - 54, cx_ + 3, g - 48), fill=(*PAL["w"], 255))
        _floor(d, W, g, H, (170, 160, 150), (140, 130, 120), rnd, 8)
        amb = 0.95
        ex["particles"] = "petals"
    elif place == "deck":
        _dither_band(d, W, 0, g - 16, (60, 120, 200), (170, 210, 240))
        _rect(d, 0, g - 16, W, g - 8, (40, 100, 170))
        _rect(d, int(W * 0.45), 0, int(W * 0.45) + 3, g, "h")
        d.polygon([(int(W * 0.45) + 4, 6), (int(W * 0.45) + 40, 14), (int(W * 0.45) + 40, 40), (int(W * 0.45) + 4, 46)], fill=(*PAL["w"], 255))
        d.line((int(W * 0.45) + 4, 46, int(W * 0.45) + 40, 40), fill=(*PAL["W"], 255))
        _rect(d, 0, g - 8, W, g - 2, "T")
        for x in range(0, W, 6):
            _rect(d, x, g - 8, x, g - 2, "h")
        _rect(d, 0, g, W, H, (150, 100, 60))
        for y in range(g + 3, H, 4):
            _rect(d, 0, y, W, y, (120, 80, 50))
        paste(img, prop_sprite("barrel"), int(W * 0.12), g + 1, "b")
        amb = 0.95
        ex["particles"] = "petals"
    elif place == "airship":
        _dither_band(d, W, 0, H, (250, 170, 120), (110, 90, 170))
        for _ in range(5):
            paste(img, prop_sprite("cloud"), rnd.randrange(W), rnd.randrange(g, H))
        d.ellipse((int(W * 0.1), -30, int(W * 0.9), 20), fill=(170, 120, 80, 255))
        d.line((int(W * 0.1), 0, int(W * 0.9), 0), fill=(120, 80, 50, 255))
        for x in range(int(W * 0.2), int(W * 0.85), 20):
            d.line((x, 12, x, g - 8), fill=(*PAL["h"], 255))
        _rect(d, 0, g - 8, W, g - 6, "T")
        _rect(d, 0, g, W, g + 6, (150, 100, 60))
        d.polygon([(0, g + 6), (W, g + 6), (W - 20, g + 16), (20, g + 16)], fill=(120, 80, 50, 255))
        amb = 0.9
        ex["particles"] = "petals"
    elif place == "observatory":
        _rect(d, 0, 0, W, H, (16, 14, 40))
        d.ellipse((-20, -60, W + 20, g + 10), fill=(30, 26, 70, 255))
        ex["stars"] = _stars(d, W, g, rnd, 70)
        tx_ = int(W * 0.65)
        d.line((tx_, g - 4, tx_ + 22, g - 30), fill=(*PAL["Y"], 255), width=4)
        _rect(d, tx_ - 2, g - 6, tx_ + 2, g, "o")
        for k in range(3):  # constelación
            d.line((20 + k * 14, 14 + (k % 2) * 8, 34 + k * 14, 14 + ((k + 1) % 2) * 8), fill=(80, 90, 160, 255))
        _floor(d, W, g, H, (60, 50, 80), (46, 38, 64), rnd, 14)
        lights.append(Light(int(W * 0.2), g - 9, 34, 0.9, "candle"))
        paste(img, prop_sprite("candle"), int(W * 0.2), g, "b")
        amb = 0.36
        ex["particles"] = "motes"
    elif place == "carnival":
        _dither_band(d, W, 0, g, (30, 20, 60), (100, 40, 90))
        ex["stars"] = _stars(d, W, g * 0.5, rnd, 30)
        wx_, wy_ = int(W * 0.72), g - 36
        d.ellipse((wx_ - 28, wy_ - 28, wx_ + 28, wy_ + 28), outline=(*PAL["Y"], 255))
        for a in range(0, 360, 45):
            dx, dy = ddir(a)
            d.line((wx_, wy_, wx_ + dx * 28, wy_ + dy * 28), fill=(*PAL["o"], 255))
            d.rectangle((wx_ + dx * 28 - 2, wy_ + dy * 28, wx_ + dx * 28 + 2, wy_ + dy * 28 + 3), fill=(*rnd.choice([PAL["R"], PAL["B"], PAL["L"]]), 255))
        d.line((wx_, wy_, wx_ - 14, g), fill=(*PAL["o"], 255))
        d.line((wx_, wy_, wx_ + 14, g), fill=(*PAL["o"], 255))
        tx_ = int(W * 0.22)
        d.polygon([(tx_ - 22, g - 18), (tx_, g - 34), (tx_ + 22, g - 18)], fill=(*PAL["R"], 255))
        for k in range(-20, 21, 8):
            d.line((tx_, g - 34, tx_ + k, g - 18), fill=(*PAL["w"], 255))
        _rect(d, tx_ - 20, g - 18, tx_ + 20, g, (170, 40, 60))
        for x in range(0, W, 8):
            lights.append(Light(x, 4, 10, 0.3)) if x % 32 == 0 else None
            d.point((x, 4 + (x // 8) % 2), fill=(*rnd.choice([PAL["y"], PAL["r"], PAL["c"]]), 255))
        _rect(d, 0, g, W, H, (60, 50, 70))
        lights.append(Light(wx_, wy_, 60, 0.6))
        amb = 0.45
        ex["particles"] = "fireflies"
    else:  # void: oscuridad con un círculo de luz (como el salón de la referencia)
        _rect(d, 0, 0, W, H, (24, 18, 36))
        for k in range(-H, W + H, 16):
            d.line((k, 0, k + H, H), fill=(30, 23, 44, 255))
            d.line((k, 0, k - H, H), fill=(30, 23, 44, 255))
        _rect(d, 0, g, W, H, (28, 21, 40))
        d.ellipse((cx - 40, g - 6, cx + 40, g + 12), fill=(52, 36, 70, 255))
        d.ellipse((cx - 30, g - 3, cx + 30, g + 8), fill=(66, 46, 88, 255))
        lights.append(Light(cx, g - 14, 70, 0.8))
        amb = 0.28
    if place in INDOOR:
        _wall_detail(img, d, place, W, g, rnd)
    return img, lights, amb, ex


INDOOR = {"throne", "dungeon", "treasury", "tavern", "library", "bank", "inn", "mine", "shop", "lab", "sewer", "guild",
          "casino", "forge", "tomb", "cave", "ice"}


def _wall_detail(img: Image.Image, d: ImageDraw.ImageDraw, place: str, W: int, g: int, rnd: random.Random) -> None:
    """Detalle que da oficio: grietas, musgo, telarañas y la sombra donde la pared toca el suelo."""
    px = img.load()
    for x in range(W):  # oclusión ambiental: el pie de la pared, más oscuro y tramado
        for k, f in ((1, 0.62), (2, 0.74), (3, 0.86)):
            y = g - k
            if 0 <= y and (k == 1 or BAYER[y % 4][x % 4] < 16 - k * 4):
                c = px[x, y]
                px[x, y] = (int(c[0] * f), int(c[1] * f), int(c[2] * f), 255)
    if place in ("dungeon", "sewer", "tomb", "forge", "treasury", "lab", "mine", "cave"):
        for _ in range(max(3, W // 40)):  # grietas
            x, y = rnd.randrange(4, W - 4), rnd.randrange(4, max(5, g - 10))
            for _k in range(rnd.randint(3, 6)):
                if 0 <= x < W and 0 <= y < g:
                    c = px[x, y]
                    px[x, y] = (int(c[0] * 0.55), int(c[1] * 0.55), int(c[2] * 0.6), 255)
                x += rnd.choice([-1, 0, 1])
                y += 1
    if place in ("dungeon", "sewer", "tomb", "cave"):
        for _ in range(W // 6):  # musgo en la parte baja
            x = rnd.randrange(W)
            y = g - 1 - int(abs(rnd.gauss(0, 4)))
            if 0 <= y < g:
                px[x, y] = (*rnd.choice([(60, 100, 60), (80, 124, 70), (44, 80, 50)]), 255)
    if place in ("dungeon", "tomb", "library", "inn", "mine", "lab"):
        web = (150, 146, 170, 255)
        for cx_, sgn in ((0, 1), (W - 1, -1)):  # telarañas en las esquinas
            if rnd.random() < 0.7:
                r = rnd.randint(5, 8)
                for k in range(r):
                    d.point((cx_ + sgn * k, k), fill=web)
                    d.point((cx_ + sgn * k, 0), fill=web)
                    d.point((cx_, k), fill=web)
                for k in range(2, r, 3):
                    d.line((cx_ + sgn * k, 0, cx_, k), fill=web)


def bake_light(base: Image.Image, lights: list[Light], amb: float, grow: float = 1.0) -> Image.Image:
    """Hornea la luz: cada píxel cae en uno de 5 niveles, con tramado ordenado entre niveles (sin degradados suaves)."""
    W, H = base.size
    src = list(base.convert("RGB").getdata())
    lev = [0.38, 0.56, 0.74, 0.9, 1.0, 1.08]
    dk = art.DARK
    tables = []
    for f in lev:
        warm = 1.0 if f > 1.0 else 0.0
        tables.append(lambda c, f=f, warm=warm: (min(255, int(c[0] * f + dk[0] * (1 - f) + warm * 14)),
                                                 min(255, int(c[1] * f + dk[1] * (1 - f) + warm * 6)),
                                                 min(255, int(c[2] * f + dk[2] * (1 - f)))))
    out = []
    Ls = [(l.x, l.y, (l.r * grow) ** 2, l.r * grow, l.s) for l in lights]
    vig = 0.22 if amb < 0.85 else 0.08
    for y in range(H):
        brow = BAYER[y % 4]
        vy = abs(y - H / 2) / (H / 2)
        for x in range(W):
            vx = abs(x - W / 2) / (W / 2)
            L = amb - vig * max(vx, vy) ** 3  # viñeta: las esquinas se hunden en la oscuridad
            for lx, ly, r2, r, s in Ls:
                dx, dy = x - lx, (y - ly) * 1.15
                dd = dx * dx + dy * dy
                if dd < r2:
                    L += s * (1 - math.sqrt(dd) / r) ** 1.4
            v = L * 4.2 + (brow[x % 4] + 0.5) / 16 - 0.5
            i = 0 if v < 0 else (5 if v >= 5 else int(v))
            out.append(tables[i](src[y * W + x]))
    img = Image.new("RGB", (W, H))
    img.putdata(out)
    return img.convert("RGBA")


def light_at(lights: list[Light], amb: float, x: float, y: float) -> float:
    L = amb
    for l in lights:
        dd = math.hypot(x - l.x, (y - l.y) * 1.15)
        if dd < l.r:
            L += l.s * (1 - dd / l.r) ** 1.4
    return L


def draw_flame(d: ImageDraw.ImageDraw, l: Light, t: float, ph: float) -> None:
    k = int(t * 10 + ph * 7) % 4
    x, y = int(l.x), int(l.y)
    if l.flame in ("torch", "brazier", "candle", "lantern", "fire"):
        big = {"torch": 1, "brazier": 2, "candle": 0, "lantern": 0, "fire": 3}[l.flame]
        h = [5, 6, 4, 6][k] + big * 2
        w = 1 + big
        sway = [0, 1, 0, -1][k]
        if l.flame == "lantern":
            d.rectangle((x - 1, y - 1, x + 1, y + 1), fill=(*PAL["f"], 255))
            d.point((x, y - 2), fill=(*PAL["Y"], 255))
            return
        for i in range(h):
            f = i / h
            ww = max(0, round(w * (1 - f) + 0.4))
            col = PAL["f"] if f < 0.3 else (PAL["F"] if f < 0.7 else PAL["x"])
            if l.flame == "fire":
                col = PAL["f"] if f < 0.25 else (PAL["F"] if f < 0.6 else PAL["x"])
            xx = x + round(sway * f)
            d.line((xx - ww, y - i + (2 if l.flame != "brazier" else 0), xx + ww, y - i + (2 if l.flame != "brazier" else 0)), fill=(*col, 255))
    elif l.flame == "lantern_hang":
        d.line((x, y - 6, x, y - 3), fill=(*PAL["K"], 255))
        d.rectangle((x - 1, y - 2, x + 1, y + 1), fill=(*(PAL["f"] if k % 2 else PAL["y"]), 255))
    elif l.flame == "crystal":
        if k == 0:
            d.point((x, y - 6), fill=(*PAL["w"], 255))


# =========================================================================== efectos
def draw_fx(img: Image.Image, kind: str, head: tuple, t: float, side: int) -> None:
    d = ImageDraw.Draw(img)
    hx, hy = int(head[0]), int(head[1])
    k = int(t * 8)
    if kind == "sweat":
        y = hy - 6 + (k % 6)
        d.rectangle((hx + side * 7, y, hx + side * 7, y + 1), fill=(*PAL["b"], 255))
        d.point((hx + side * 7, y - 1), fill=(*PAL["i"], 255))
    elif kind == "steam":
        for i in range(2):
            yy = hy - 10 - ((k + i * 3) % 6)
            d.point((hx - 5 + i * 10 + (k % 2), yy), fill=(*PAL["W"], 255))
            d.point((hx - 4 + i * 10, yy - 1), fill=(*PAL["W"], 255))
        if k % 4 < 2:
            vx, vy = hx + 4, hy - 7
            for dx, dy in ((0, 0), (2, 0), (0, 2), (2, 2)):
                d.point((vx + dx, vy + dy), fill=(*PAL["r"], 255))
    elif kind == "sparkle":
        for i in range(3):
            if (k + i * 2) % 6 < 3:
                x = hx + [-9, 9, 6][i] * (1 if side > 0 else -1)
                y = hy + [-8, -5, -12][i]
                d.point((x, y), fill=(*PAL["y"], 255))
                d.point((x - 1, y), fill=(*PAL["Y"], 255))
                d.point((x + 1, y), fill=(*PAL["Y"], 255))
                d.point((x, y - 1), fill=(*PAL["Y"], 255))
                d.point((x, y + 1), fill=(*PAL["Y"], 255))
    elif kind == "zzz":
        for i in range(2):
            ph = (t * 0.8 + i * 0.5) % 1
            sp = text_sprite("z" if i else "Z", PAL["b"], 1, None, False)
            paste(img, sp, hx + side * (6 + ph * 8), hy - 8 - ph * 10)
    elif kind == "hearts":
        for i in range(2):
            ph = (t * 0.6 + i * 0.5) % 1
            paste(img, prop_sprite("heart"), hx + (i * 2 - 1) * (5 + ph * 4), hy - 10 - ph * 12)
    elif kind == "rain":
        d.ellipse((hx - 8, hy - 20, hx + 8, hy - 13), fill=(*PAL["g"], 255))
        d.ellipse((hx - 5, hy - 23, hx + 3, hy - 16), fill=(*PAL["W"], 255))
        for i in range(4):
            yy = hy - 12 + (k * 2 + i * 5) % 10
            d.point((hx - 6 + i * 4, yy), fill=(*PAL["b"], 255))
    elif kind == "stars":
        for i in range(3):
            a = t * 5 + i * 2.1
            d.point((hx + round(math.cos(a) * 8), hy - 8 + round(math.sin(a) * 2)), fill=(*PAL["y"], 255))
    elif kind in ("!", "?"):
        sp = prop_sprite("exclamation" if kind == "!" else "question")
        bounce = 0 if t > 0.3 else round((0.3 - t) * 10)
        paste(img, sp, hx + side * 2, hy - 15 - bounce)
    elif kind == "bulb":
        paste(img, prop_sprite("lightbulb"), hx, hy - 17 - (1 if k % 4 < 2 else 0))


def slash_fx(img: Image.Image, hand: tuple, side: int, k: float) -> None:
    """Arco blanco del espadazo (dura pocos fotogramas)."""
    if not 0 <= k <= 1:
        return
    d = ImageDraw.Draw(img)
    cx, cy = hand
    r = 12
    for i in range(7):
        a = math.radians(160 - (i + k * 4) * 18)
        x, y = cx + side * math.sin(a) * r, cy - math.cos(a) * r * 0.9
        if i < 7 - int(k * 5):
            d.point((round(x), round(y)), fill=(*PAL["w"], 255))
            d.point((round(x - side), round(y)), fill=(*PAL["c"], 255))


# =========================================================================== rótulos y diálogo
NUMERIC = re.compile(r"[\d$€£%]")
BANNER_WORDS = ("LEVEL UP", "GAME OVER", "BOSS", "QUEST", "VICTORY", "DEFEAT", "CRITICAL", "NEW ITEM", "ACHIEVEMENT", "YOU DIED",
                "FINAL BOSS", "SAVE POINT", "COMBO", "K.O", "WIN", "LOSE", "START", "PAUSE", "CHAPTER", "WORLD", "STAGE")


def text_mode(sc: Scene) -> str:
    t = sc.text
    if not t:
        return ""
    if re.match(r"^[+\-−]\s*[\d$€£]", t):
        return "damage"
    if any(w in t for w in BANNER_WORDS):
        return "banner"
    if NUMERIC.search(t):
        return "number"
    face = sc.face or DEFAULT_FACE.get(sc.pose, "")
    thought = any(c.islower() for c in sc.raw_text) and len(t.split()) >= 2  # «why did I buy it» = pensamiento
    if thought or face in ("sad", "worried", "angry", "cry", "scared") or sc.pose in ("think", "sad", "sob", "look down"):
        return "dialog"
    return "number"


def dialog_box(text: str, W: int, t: float, chars_per_s: float = 22) -> Image.Image:
    """Caja de diálogo de RPG: fondo azul marino, doble borde y texto que se escribe solo con el cursor ▼."""
    box_w = min(W - 8, max(60, int(W * 0.86)))
    lines = wrap(text.upper(), box_w - 12)
    lines = lines[:3]
    bh = 10 * len(lines) + 9
    img = Image.new("RGBA", (box_w, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, box_w - 1, bh - 1), fill=(*PAL["k"], 255))
    d.rectangle((1, 1, box_w - 2, bh - 2), fill=(*PAL["w"], 255))
    d.rectangle((2, 2, box_w - 3, bh - 3), fill=(*PAL["k"], 255))
    d.rectangle((3, 3, box_w - 4, bh - 4), fill=(28, 34, 86, 255))
    d.line((3, 3, box_w - 4, 3), fill=(50, 60, 130, 255))
    shown = int(max(0.0, t) * chars_per_s)
    y = 6
    for ln in lines:
        part = ln[:max(0, shown)]
        shown -= len(ln)
        if part:
            sp = text_sprite(part, PAL["w"], 1, None, True)
            img.alpha_composite(sp, (6, y))
        y += 10
    if shown > 0 and int(t * 3) % 2 == 0:
        d.polygon([(box_w - 10, bh - 7), (box_w - 6, bh - 7), (box_w - 8, bh - 5)], fill=(*PAL["Y"], 255))
    return img


def title_sprite(text: str, max_w: int, mode: str) -> Image.Image:
    col, shade = (PAL["y"], PAL["Y"]) if mode != "damage" or text.lstrip()[:1] == "+" else (PAL["r"], PAL["R"])
    if mode == "damage" and text.lstrip()[:1] == "+":
        col, shade = PAL["l"], PAL["L"]
    if mode == "banner":
        col, shade = PAL["w"], PAL["W"]
    for scale in (2, 1):
        if art.text_width(text, scale) <= max_w:
            return text_sprite(text, col, scale, OUT, True, shade)
    lines = wrap(text, max_w, 1)
    sps = [text_sprite(ln, col, 1, OUT, True, shade) for ln in lines[:2]]
    img = Image.new("RGBA", (max(s.width for s in sps), sum(s.height for s in sps)), (0, 0, 0, 0))
    y = 0
    for s in sps:
        img.alpha_composite(s, ((img.width - s.width) // 2, y))
        y += s.height
    return img


# =========================================================================== render
def canvas_size(W: int, H: int, shot: str, crowded: bool = False) -> tuple[int, int]:
    if H > W:  # vertical: píxel de 12 (personaje grande y entero); con el dragón o muchos objetos, píxel de 10
        return (108, 192) if crowded else ((72, 128) if shot == "close" else (90, 160))
    return (128, 72) if shot == "close" else (192, 108)


def auto_place(sc: Scene, rnd: random.Random) -> str:
    p = set(sc.props)
    if sc.npc in ("king", "queen"):
        return "throne"
    if sc.npc == "dragon":
        return "lava"
    if sc.npc in ("skeleton", "ghost", "bat", "rat"):
        return rnd.choice(["dungeon", "graveyard", "cave"])
    if sc.npc in ("merchant", "goblin"):
        return rnd.choice(["market", "shop", "tavern"])
    if sc.npc == "banker":
        return "bank"
    if sc.npc == "wizard":
        return rnd.choice(["library", "cave"])
    if sc.npc == "dwarf":
        return rnd.choice(["mine", "forge"])
    by_npc = {"elf": ["forest", "ruins", "sky"], "witch": ["swamp", "lab", "forest"], "pirate": ["harbor", "underwater"],
              "ninja": ["battlements", "village"], "bard": ["tavern", "market", "arena"], "chef": ["tavern", "inn"],
              "jester": ["throne", "arena", "casino"], "priest": ["ruins", "tomb", "bank"], "archer": ["forest", "battlements"],
              "mummy": ["tomb", "desert"], "zombie": ["graveyard", "sewer"], "vampire": ["castle", "graveyard"],
              "princess": ["throne", "castle"], "orc": ["arena", "forge", "cave"], "farmer": ["farm", "village"],
              "spider": ["cave", "tomb"], "snake": ["desert", "ruins", "swamp"], "wolf": ["snow", "forest"], "imp": ["lava", "casino"],
              "eye": ["void", "lab"], "shroom": ["forest", "swamp"], "cat": ["inn", "village"], "golem": ["ruins", "cave", "arena"]}
    if sc.npc in by_npc:
        return rnd.choice(by_npc[sc.npc])
    if p & {"gold pile", "chest", "chest open", "coin stack", "crown", "ruby", "gem", "money rain"}:
        return rnd.choice(["treasury", "treasury", "throne"])
    if p & {"house", "bed", "candle"}:
        return rnd.choice(["inn", "village"])
    if p & {"chart up", "chart down", "percent", "calculator", "scroll", "contract", "book", "receipt"}:
        return rnd.choice(["library", "bank"])
    if p & {"beer", "ham", "bread", "apple", "cart", "price tag", "shop"}:
        return rnd.choice(["tavern", "market"])
    if p & {"skull", "chain", "lock", "spikes", "bomb"}:
        return "dungeon"
    if p & {"ship", "anchor", "fish", "pearl"}:
        return rnd.choice(["harbor", "underwater"])
    if p & {"wheat", "seed bag", "sapling", "carrot", "egg", "money tree"}:
        return "farm"
    if p & {"rocket", "moon"}:
        return "space"
    if p & {"dice", "cards", "casino chip"}:
        return "casino"
    if p & {"notice", "wanted", "anvil", "hammer"}:
        return rnd.choice(["guild", "forge"])
    if p & {"snowflake"}:
        return rnd.choice(["snow", "ice"])
    if p & {"gold bar", "safe", "abacus", "ledger"}:
        return rnd.choice(["bank", "treasury"])
    if sc.pose in ("cheer", "victory", "dance", "jump") and rnd.random() < 0.35:
        return "dawn"
    if sc.pose in ("sad", "sob", "kneel", "look down", "lie") and rnd.random() < 0.5:
        return rnd.choice(["inn", "graveyard", "dungeon"])
    return rnd.choice(["dungeon", "throne", "castle", "forest", "tavern", "cave", "village", "void", "market", "library",
                       "harbor", "snow", "ruins", "guild", "battlements", "swamp", "forge", "sky", "desert", "arena",
                       "city", "mountain", "bridge", "cathedral", "academy", "kitchen", "carnival", "observatory"])


EMOTION_FX = {"worried": "sweat", "angry": "steam", "happy": "sparkle", "sad": "rain", "love": "hearts", "dizzy": "stars",
              "sleepy": "zzz", "greedy": "sparkle", "shocked": "!", "scared": "sweat", "evil": "steam"}


def render_clip(spec: str, seconds: float, out: Path, size: tuple[int, int] = (1920, 1080), fps: int = 25,
                accent=(246, 182, 52), font_family: str = "", seed: int = 0, enc: list[str] | None = None,
                look: str = "", video_seed: int | None = None, quiet: float = 0.0) -> Path:
    """Renderiza la escena `spec` (texto de [VISUAL: ...]) como MP4 sin audio de `seconds` segundos.
    `video_seed` es igual para todas las escenas de un vídeo: fija el aspecto del héroe en todo el vídeo."""
    events: list = []
    frames = list(iter_frames(spec, seconds, size, fps, seed, video_seed, events=events, quiet=quiet))
    W, H = size
    try:  # efectos de sonido de este plano, para que el montaje los coloque (sfx.py)
        import json
        out.with_suffix(".sfx.json").write_text(json.dumps([[round(t, 3), n] for t, n in events if t < seconds]), encoding="utf-8")
    except OSError:
        pass
    try:
        from .media import FFMPEG
    except ImportError:
        FFMPEG = "ffmpeg"
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", *(enc or ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]), "-an", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for fr in frames:
            proc.stdin.write(fr.tobytes())
    finally:
        proc.stdin.close()
        code = proc.wait()
    if code != 0:
        raise RuntimeError(f"ffmpeg falló al renderizar la escena «{spec}»")
    return out


def iter_frames(spec: str, seconds: float, size: tuple[int, int] = (1920, 1080), fps: int = 25, seed: int = 0,
                video_seed: int | None = None, upscale: bool = True, events: list | None = None, quiet: float = 0.0):
    sc = parse(spec)
    W, H = size
    vertical = H > W
    vs = seed if video_seed is None else video_seed
    if video_seed is not None:
        seed = seed + video_seed * 131
    rnd = random.Random(seed * 7919 + len(spec))
    vr = random.Random(vs * 7 + 13)
    hero_lk = hero_look(vr)
    if not sc.place:
        sc.place = auto_place(sc, rnd)
    nframes = max(2, int(round(seconds * fps)))
    props_u = list(dict.fromkeys(p for p in sc.props if p != "money rain"))
    rain = "money rain" in sc.props
    focus_item = len(props_u) == 1 and not sc.npc and sc.pose != "hold" and not vertical
    shot = "wide"
    if not sc.npc and len(props_u) <= 1 and sc.pose not in ("walk", "run", "flee", "lie", "jump", "sit") and seconds >= 2:
        shot = rnd.choices(["wide", "close"], weights=[3, 2])[0]
    if sc.npc in ("dragon", "golem"):
        shot = "wide"
    cw, ch = canvas_size(W, H, shot, crowded=sc.npc in ("dragon", "golem") or len(props_u) >= 2 or (bool(sc.npc) and bool(props_u)))
    g = int(ch * (0.62 if vertical else 0.8))
    base, lights, amb, ex = build_background(sc.place, cw, ch, g, rnd)
    if amb > 0.85:  # escenarios de día: sin parpadeo de antorchas
        lit = [bake_light(base, lights, amb)]
    else:
        lit = [bake_light(base, lights, amb, 1.0), bake_light(base, lights, amb, 1.07)]
    flames = [(l, rnd.uniform(0, 5)) for l in lights if l.flame]

    # reparto
    face1 = sc.face or DEFAULT_FACE.get(sc.pose, "neutral")
    item = props_u[0] if (sc.pose in ("hold", "offer", "carry", "drink", "read", "toast", "count", "throw") and props_u) else None
    if sc.pose == "drink" and not item:
        item = "health potion"
    if sc.pose == "count" and not item:
        item = "coin"
    if sc.pose == "read" and not item:
        item = "scroll"
    if sc.pose == "dig" and not item:
        item = "pickaxe"
    if sc.pose == "block" and not item:
        item = "shield"
    if sc.pose == "toast" and not item:
        item = "beer"
    if sc.pose == "cast" and not item:
        item = "staff"
    item = item or {"write": "quill", "type": "laptop", "phone call": "phone", "search": "magnifier", "hammer": "hammer",
                    "plant": "sapling", "pick up": "coin", "toast": "beer", "handshake": None}.get(sc.pose)
    hero = Actor(hero_lk, sc.pose, face1, item, rnd) if sc.hero else None
    npc = None
    npc_mon = sc.npc in MONSTERS
    npc_pose = sc.pose2 or {"king": "sit" if sc.place == "throne" else "stand", "skeleton": "stand", "wizard": "cast",
                            "thief": "sneak", "merchant": "present", "banker": "count", "goblin": "laugh", "guard": "stand",
                            "knight": "stand", "dwarf": "stand", "queen": "stand"}.get(sc.npc, "stand")
    npc_face = sc.face2 or {"skeleton": "laugh", "thief": "sly", "goblin": "greedy", "banker": "smug", "king": "neutral",
                            "wizard": "determined", "dragon": "evil", "slime": "happy"}.get(sc.npc, DEFAULT_FACE.get(npc_pose, "neutral"))
    if sc.npc and not npc_mon:
        npc = Actor(npc_look(sc.npc, random.Random(vs * 3 + hash(sc.npc) % 97)), npc_pose, npc_face,
                    "coin" if npc_pose == "count" else None, rnd)
    hero_side = 1
    if vertical:
        hero_x = cw * (0.32 if (sc.npc or props_u) else 0.5)
        npc_x = cw * 0.72
    else:
        hero_x = cw * (0.28 if (sc.npc or props_u) else rnd.choice([0.42, 0.5, 0.58]))
        npc_x = cw * 0.7
        if shot == "close":
            hero_x = cw * (0.34 if props_u else 0.5)
    if sc.place == "throne" and ex.get("throne") and sc.npc in ("king", "queen"):
        npc_x = ex["throne"]
    flip = (not vertical) and rnd.random() < 0.4 and sc.npc != "dragon" and sc.place != "throne"
    if flip:
        hero_x, npc_x = cw - hero_x, cw - npc_x
        hero_side = -1
    if sc.pose == "flee":
        hero_side = -hero_side
    if not sc.hero:
        npc_x = cw * 0.5
    # entrada: el héroe llega andando en algunos planos
    enter = sc.hero and seconds >= 3 and rnd.random() < 0.2 and sc.pose in ("stand", "wave", "point", "present", "hold", "think")
    walk_cross = sc.pose in ("walk", "run", "sneak", "flee") and seconds >= 1.5

    # objetos
    item_slots = []
    if props_u:
        if item and props_u[0] == item:
            rest = props_u[1:]
        else:
            rest = props_u
        n = len(rest)
        for i, p in enumerate(rest):
            if sc.npc and not vertical:
                x = cw * 0.5 + (i - (n - 1) / 2) * 18
                y = g - 30
            elif vertical:
                x = cw * (0.72 if n == 1 and not sc.npc else 0.5 + (i - (n - 1) / 2) * 0.26)
                y = g - (16 if n == 1 and not sc.npc else 48)
            else:
                x = (cw - hero_x) + (i - (n - 1) / 2) * 20 if abs(cw - hero_x - hero_x) > 20 else cw * 0.7 + i * 16
                y = g - 18
            if flip and not sc.npc and not vertical:
                pass
            ground = p in GROUND_PROPS
            mult = sc.props.count(p)
            item_slots.append(dict(name=p, x=x, y=g if ground else y, ground=ground, n=min(mult, 5), t0=0.15 + i * 0.18,
                                   style=rnd.choice(["drop", "spawn", "drop"]), ph=rnd.uniform(0, 6),
                                   big=focus_item and not ground))
    tmode = text_mode(sc)
    tsp = None
    if tmode in ("number", "banner", "damage"):
        tsp = title_sprite(sc.text, cw - 10, tmode)
    rain_items = [(rnd.uniform(0, cw), rnd.uniform(-ch, 0), rnd.uniform(28, 46), rnd.randrange(8)) for _ in range(14)] if rain else []
    # partículas
    parts = []
    kind = ex.get("particles", "motes")
    pr = random.Random(seed + 5)
    count = {"motes": 14, "embers": 10, "embers_up": 22, "fireflies": 10, "sparkles": 8, "fog": 6, "petals": 10, "snow": 40,
             "sand": 24, "bubbles": 16, "magic": 14, "drips": 6}.get(kind, 10)
    for i in range(count):
        parts.append([pr.uniform(0, cw), pr.uniform(0, ch), pr.uniform(0, 6), pr.uniform(0.5, 1.5)])
    upscale_k = W // cw
    up_size = (cw * upscale_k, ch * upscale_k)
    shake_events = []
    if sc.pose in ("shocked", "rage") or tmode == "damage" or sc.npc in ("dragon", "golem"):
        shake_events.append(0.15)
    if sc.pose == "attack":
        shake_events += [0.39 + 1.39 * k for k in range(int(seconds / 1.39) + 1)]
    fx_kind = EMOTION_FX.get(face1)
    if sc.pose == "think" and not item:
        fx_kind = "?" if rnd.random() < 0.5 else fx_kind
    if sc.pose == "idea":
        fx_kind = "bulb"
    if sc.pose in ("shrug", "scratch"):
        fx_kind = "?"
    if sc.pose == "lie":
        fx_kind = "zzz"

    if events is not None:
        evs = scene_events(sc, seconds, item_slots, tmode, rain, rnd, flames)
        if quiet:  # los sonidos del rótulo se retrasan con él
            text_sounds = {"select", "cash", "heal", "damage", "levelup", "gameover", "victory", "boss", "itemget", "blip", "explosion"}
            evs = [(t + quiet if n in text_sounds and t < 1.2 + len(sc.text) / 22 else t, n) for t, n in evs]
            evs = [(t, n) for t, n in evs if t < seconds]
        events += evs
    for fi in range(nframes):
        t = fi / fps
        frame = lit[0 if len(lit) == 1 or (fi // 4 + int(t * 1.7)) % 3 else 1].copy()
        d = ImageDraw.Draw(frame)
        for l, ph in flames:
            draw_flame(d, l, t, ph)
        # partículas de fondo
        for p in parts:
            x0, y0, ph, sp = p
            if kind in ("embers", "embers_up"):
                src = flames[int(ph * 10) % len(flames)][0] if flames and kind == "embers" else None
                life = (t * sp * 0.6 + ph) % 1
                if src:
                    x, y = src.x + math.sin(ph * 5 + t * 3) * 3, src.y - 4 - life * 26
                else:
                    x, y = (x0 + math.sin(t + ph) * 4) % cw, ch - (life * ch * 1.2)
                col = PAL["f"] if life < 0.3 else (PAL["F"] if life < 0.7 else PAL["x"])
                if life < 0.9:
                    d.point((int(x), int(y)), fill=(*col, 255))
            elif kind == "fireflies":
                x = (x0 + math.sin(t * 0.8 * sp + ph) * 10) % cw
                y = y0 * 0.6 + g * 0.35 + math.cos(t * 1.1 * sp + ph) * 6
                if int(t * 3 + ph) % 3:
                    d.point((int(x), int(y)), fill=(*PAL["l"], 255))
            elif kind == "sparkles":
                pts = ex.get("sparkle_pts") or [(cw / 2, g - 10)]
                bx, by = pts[int(ph * 10) % len(pts)]
                cyc = (t * sp + ph) % 2
                if cyc < 0.5:
                    x, y = int(bx + math.sin(ph * 9) * 8), int(by - abs(math.cos(ph * 7)) * 8)
                    c = PAL["w"] if cyc < 0.25 else PAL["y"]
                    d.point((x, y), fill=(*c, 255))
                    if cyc < 0.25:
                        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                            d.point((x + dx, y + dy), fill=(*PAL["Y"], 255))
            elif kind == "fog":
                y = g - 4 + math.sin(ph) * 3
                x = (x0 + t * 3 * sp) % (cw + 40) - 20
                for xx in range(int(x), int(x) + 18, 2):
                    d.point((xx + (int(y) % 2), int(y)), fill=(110, 106, 140, 255))
            elif kind == "snow":
                x = (x0 + math.sin(t + ph) * 5) % cw
                y = (y0 + t * 9 * sp) % ch
                d.point((int(x), int(y)), fill=(*PAL["w"], 255))
            elif kind == "sand":
                x = (x0 + t * 22 * sp) % cw
                y = y0 * 0.5 + g * 0.5 + math.sin(t * 2 + ph) * 3
                d.point((int(x), int(y)), fill=(250, 220, 160, 255))
            elif kind == "bubbles":
                x = x0 + math.sin(t * 2 + ph) * 2
                y = ch - ((t * 14 * sp + y0) % ch)
                d.point((int(x), int(y)), fill=(*PAL["i"], 255))
                if sp > 1.2:
                    d.point((int(x) + 1, int(y) - 1), fill=(*PAL["i"], 255))
            elif kind == "magic":
                x = (x0 + math.sin(t * 0.7 + ph) * 8) % cw
                y = (y0 - t * 6 * sp) % ch
                if int(t * 4 + ph) % 3:
                    d.point((int(x), int(y)), fill=(*(PAL["c"] if int(ph) % 2 else PAL["v"]), 255))
            elif kind == "drips":
                life = (t * sp * 0.7 + ph) % 1
                d.point((int(x0), int(life * g)), fill=(110, 160, 90, 255))
            elif kind == "petals":
                x = (x0 + t * 10 * sp) % cw
                y = (y0 + t * 6 * sp) % g
                d.point((int(x), int(y)), fill=(*PAL["p"], 255))
            else:
                x = (x0 + math.sin(t * 0.3 + ph) * 6) % cw
                y = (y0 - t * 2 * sp) % ch
                if int(t * 2 + ph) % 2:
                    d.point((int(x), int(y)), fill=(110, 100, 140, 255))
        if ex.get("stars"):
            for i, (sx, sy) in enumerate(ex["stars"][:12]):
                if int(t * 3 + i * 1.7) % 5 == 0:
                    d.point((sx, sy), fill=(*PAL["w"], 255))
        if ex.get("bubbles_y") is not None:
            for i in range(3):
                bx = int((i * 53 + seed * 7) % cw)
                ph = (t * 0.6 + i * 0.41) % 1
                if ph < 0.25:
                    d.point((bx, ex["bubbles_y"] - int(ph * 8)), fill=(150, 200, 110, 255))
        if ex.get("falls"):
            fx0, fx1, fg = ex["falls"]
            for i in range(10):
                yy = int((t * 40 + i * 13) % fg)
                d.point((fx0 + (i * 7) % (fx1 - fx0), yy), fill=(*PAL["w"], 255))
        if ex.get("crowd"):
            y0c, y1c = ex["crowd"]
            if int(t * 6) % 2:
                for i in range(18):
                    x = (i * 37 + seed) % cw
                    d.point((x, y0c + (i * 13) % (y1c - y0c)), fill=(*PAL["w"], 255))
        if ex.get("lava_y") is not None:
            ly = ex["lava_y"]
            for i in range(4):
                bx = int((i * 61 + seed) % cw)
                ph = (t * 0.8 + i * 0.37) % 1
                if ph < 0.4:
                    d.point((bx, ly + 2 - int(ph * 5)), fill=(*PAL["f"], 255))
        # objetos en el suelo (detrás de los personajes)
        for it in item_slots:
            if it["ground"]:
                _draw_item(frame, it, t, g, lights, amb)
        # personajes
        hero_info = npc_info = None
        actors = []
        if npc is not None or (npc_mon and sc.npc):
            actors.append(("npc", npc_x, -hero_side if sc.hero else rnd.choice([-1, 1]) if False else -hero_side))
        if hero is not None:
            actors.append(("hero", hero_x, hero_side))
        for who, ax, side in actors:
            if who == "npc" and npc_mon:
                spr, info = draw_monster(sc.npc, math.floor(t * 12) / 12, npc_face)
                if sc.npc in ("dragon", "golem"):
                    face_left = side < 0 if sc.npc == "dragon" else True
                    if not face_left:
                        spr = spr.transpose(Image.FLIP_LEFT_RIGHT)
                        info = {k: (spr.width - v[0], v[1]) if isinstance(v, tuple) else v for k, v in info.items()}
                elif side < 0:
                    spr = spr.transpose(Image.FLIP_LEFT_RIGHT)
                    info = {k: (spr.width - v[0], v[1]) if isinstance(v, tuple) else v for k, v in info.items()}
                fy = g + 1
                if sc.npc in FLYING:
                    fy = g - 14 + round(math.sin(t * 3) * 2)
                ox, oy = round(ax - spr.width / 2), round(fy - spr.height)
                f = max(0.62, min(1.08, light_at(lights, amb, ax, g - 10) * 1.6))
                spr = tint(spr, round(f * 6) / 6)
                _shadow(frame, ax, g, spr.width * 0.4)
                frame.alpha_composite(spr, (ox, oy)) if ox >= 0 and oy >= 0 and ox + spr.width <= cw else frame.paste(spr, (ox, oy), spr)
                npc_info = {"head": (ox + info["head"][0], oy + info["head"][1]), "side": side}
                continue
            act = hero if who == "hero" else npc
            x = ax
            local_t = t
            if who == "hero" and walk_cross:
                speed = {"walk": 14, "run": 34, "sneak": 8, "flee": 38}[sc.pose]
                span = min(cw * 0.4, speed * seconds)
                x = ax - side * span / 2 + side * min(span, speed * t)
            elif who == "hero" and enter:
                k = ease(min(1, t / 1.2))
                x = ax - side * (1 - k) * cw * 0.4
                if t < 1.2:
                    act.pose = "walk"
                else:
                    act.pose = sc.pose
            rim = 0
            if amb < 0.85 and lights:
                near = min(lights, key=lambda l: abs(l.x - x) + abs(l.y - (g - 20)) * 0.5)
                if abs(near.x - x) < near.r * 1.3 and abs(near.x - x) > 3:
                    rim = 1 if (near.x > x) == (side > 0) else -1  # en el dibujo el personaje mira a la derecha
            spr, info = act.render(local_t, rim=rim)
            if act.pose == "spin" and int(t * 6) % 2:
                side = -side
            if act.pose == "faint" and t > 0.7:
                act.pose = "dead"
            if act.pose == "lie" or act.pose == "dead":
                spr = spr.rotate(90 if side > 0 else -90, expand=True)
                ox = round(x - spr.width / 2)
                oy = round(g + 2 - spr.height + 18)
                hx_, hy_ = (ox + spr.width - 52, oy + 30) if side > 0 else (ox + 52, oy + 30)
                info = {**info, "head": (ox + (14 if side > 0 else spr.width - 14), g - 6)}
            if side < 0:
                spr = spr.transpose(Image.FLIP_LEFT_RIGHT)
                info = {k: (spr.width - v[0], v[1]) if isinstance(v, tuple) else v for k, v in info.items()}
            f = max(0.64, min(1.08, light_at(lights, amb, x, g - 14) * 1.5))
            spr = tint(spr, round(f * 6) / 6)
            if act.pose in ("lie", "dead"):
                ox, oy = round(x - spr.width / 2), round(g - spr.height + 16)
                info = {**info, "head": (ox + (spr.width - 18 if side < 0 else 18), g - 6)}
            else:
                ox, oy = round(x - FX - 1) if side > 0 else round(x - (spr.width - FX - 1)), g - FY
                info = {k: (ox + v[0], oy + v[1]) if isinstance(v, tuple) else v for k, v in info.items()}
            if sc.pose == "sit" and who == "hero":
                _rect(ImageDraw.Draw(frame), x - 5, g - 6, x + 5, g, "T")
            if act.pose not in ("lie", "dead"):
                _shadow(frame, x, g, 6)
            frame.paste(spr, (ox, oy), spr)
            info["side"] = side
            if who == "hero":
                hero_info = info
            else:
                npc_info = info
            if act.pose == "attack":
                cyc = (t % 1.39 - 0.32) / 0.2
                slash_fx(frame, info["hand"], side, cyc)
        # objetos flotando
        for it in item_slots:
            if not it["ground"]:
                _draw_item(frame, it, t, g, lights, amb)
        # efectos
        if hero_info and fx_kind and t > 0.2:
            draw_fx(frame, fx_kind, hero_info["head"], t - 0.2, hero_info["side"])
        if npc_info and sc.npc == "dragon" and int(t * 1.2) % 3 == 2:
            _fire_breath(frame, npc_info, t, hero_x)
        if sc.pose in ("cast", "meditate", "power up") and hero_info:
            _magic(frame, hero_info["hand"] if sc.pose == "cast" else (hero_info["head"][0], hero_info["head"][1] + 14), t, hero_info["side"])
            if sc.pose == "power up":  # aura que sube
                dd = ImageDraw.Draw(frame)
                for k in range(10):
                    ph = (t * 1.5 + k * 0.1) % 1
                    xx = hero_info["head"][0] + (k - 5) * 2 + round(math.sin(k * 3 + t * 6))
                    dd.point((int(xx), int(g - ph * 34)), fill=(*(PAL["y"] if k % 2 else PAL["F"]), 255))
        if sc.pose == "juggle" and hero_info:
            for k in range(3):
                a = t * 5 + k * 2.09
                paste(frame, prop_sprite("coin", int(t * 12) + k), hero_info["head"][0] + math.cos(a) * 7,
                      hero_info["head"][1] - 10 + math.sin(a) * 6 * (1 if math.cos(a) > 0 else -0.5))
        if sc.pose == "count" and hero_info:
            ph = (t * 1.6) % 1
            paste(frame, prop_sprite("coin", int(t * 12)), hero_info["hand"][0], hero_info["hand"][1] - 4 - math.sin(ph * math.pi) * 10)
        if rain:
            for (rx, ry, sp, f0) in rain_items:
                y = (ry + sp * t) % (ch + 20) - 10
                paste(frame, prop_sprite("coin", f0 + int(t * 10)), rx, y)
        # texto
        if tsp is not None:
            tt = t - 0.15 - quiet
            if tt > 0:
                if tmode == "damage" and hero_info:
                    rise = min(1, tt / 0.6)
                    x, y = hero_info["head"][0], hero_info["head"][1] - 14 - rise * 10
                    if vertical or tsp.width > cw * 0.5:
                        x, y = cw / 2, ch * (0.12 if not vertical else 0.1) - rise * 2
                    x = min(max(x, tsp.width / 2 + 2), cw - tsp.width / 2 - 2)
                    y = max(y, tsp.height / 2 + 2)
                    paste(frame, tsp, x, y)
                else:
                    bounce = round((1 - back(tt / 0.35)) * -12)
                    y = (ch * 0.1 if vertical else 12 + tsp.height / 2 * 0) + bounce
                    if tmode == "banner":
                        bh = tsp.height + 6
                        yy = int(ch * (0.14 if vertical else 0.08))
                        band = Image.new("RGBA", (cw, bh), (*PAL["k"], 200))
                        ImageDraw.Draw(band).line((0, 1, cw, 1), fill=(*PAL["Y"], 255))
                        ImageDraw.Draw(band).line((0, bh - 2, cw, bh - 2), fill=(*PAL["Y"], 255))
                        reveal = int(cw * min(1, tt / 0.3))
                        frame.alpha_composite(band.crop((0, 0, max(1, reveal), bh)), (0, yy))
                        if tt > 0.2:
                            paste(frame, tsp, cw / 2, yy + bh / 2)
                    else:
                        paste(frame, tsp, cw / 2, max(tsp.height / 2 + 2, y + tsp.height / 2 + 2))
        elif tmode == "dialog":
            box = dialog_box(sc.text, cw, t - 0.3 - quiet) if t > quiet + 0.25 else None
            y = int(ch * (0.08 if vertical else 0.04))
            if box is not None:
                frame.alpha_composite(box, ((cw - box.width) // 2, y))
        # sacudida de cámara
        sx = sy = 0
        for te in shake_events:
            if 0 <= t - te < 0.25:
                k = int((t - te) * 40)
                sx, sy = [(2, 0), (-2, 1), (1, -1), (-1, 1), (1, 0), (0, 0)][min(k % 6, 5)]
        if sx or sy:
            frame = ImageChops.offset(frame, sx, sy)
        if upscale:
            fr = frame.convert("RGB").resize(up_size, Image.NEAREST)
            if up_size != (W, H):
                full = Image.new("RGB", (W, H), art.DARK)
                full.paste(fr, ((W - up_size[0]) // 2, (H - up_size[1]) // 2))
                fr = full
            yield fr
        else:
            yield frame


COINISH = {"coin", "coin stack", "gold pile", "money bag", "cash", "ruby", "sapphire", "emerald", "amethyst", "diamond", "topaz",
           "gem", "crown", "ring", "treasure map", "gold bar", "pearl"}
BANNER_SFX = [("LEVEL UP", "levelup"), ("GAME OVER", "gameover"), ("YOU DIED", "gameover"), ("DEFEAT", "gameover"),
              ("LOSE", "gameover"), ("VICTORY", "victory"), ("WIN", "victory"), ("BOSS", "boss"), ("NEW ITEM", "itemget"),
              ("QUEST", "itemget"), ("ACHIEVEMENT", "itemget"), ("CRITICAL", "explosion"), ("COMBO", "powerup"), ("SAVE POINT", "heal")]
POSE_SFX = {"shocked": [(0.2, "alert")], "cast": [(0.25, "magic"), (1.25, "magic")], "cheer": [(0.2, "powerup")],
            "victory": [(0.2, "powerup")], "dead": [(0.3, "gameover")], "drink": [(0.5, "heal")], "idea": [(0.3, "idea")],
            "rage": [(0.15, "damage")], "stumble": [(0.25, "drop")], "throw": [(0.4, "whoosh")], "flee": [(0.1, "jump")],
            "fist pump": [(0.2, "select")], "block": [(0.3, "shield")], "lie": [(0.6, "snore")], "punch": [(0.25, "hit")],
            "kick": [(0.45, "hit")], "offer": [(0.6, "cash")], "dance": [(0.2, "powerup")], "hands up": [(0.2, "alert")],
            "high five": [(0.45, "hit")], "handshake": [(0.3, "cash")], "power up": [(0.3, "powerup")], "charge": [(0.3, "whoosh")],
            "hammer": [(0.42, "hit")], "open chest": [(0.7, "itemget")], "faint": [(0.6, "drop")], "spin": [(0.2, "whoosh")],
            "stomp": [(0.3, "thud")], "float": [(0.3, "magic")], "pick up": [(0.6, "coin")], "dodge": [(0.15, "whoosh")],
            "write": [(0.4, "blip")], "phone call": [(0.3, "select")], "search": [(0.5, "idea")], "nod": [(0.3, "select")],
            "shake head": [(0.3, "error")]}


def scene_events(sc: Scene, seconds: float, items: list, tmode: str, rain: bool, rnd: random.Random, flames) -> list:
    """Qué suena y cuándo en este plano: monedas al aparecer, golpes, fanfarrias, el «bip» de la caja de diálogo..."""
    ev: list = []
    for it in items:
        name = it["name"]
        t0 = it["t0"] + (0.35 if it["ground"] else (0.4 if it["style"] == "drop" else 0.05))
        if it.get("big"):
            ev.append((it["t0"], "itemget"))
        elif it["ground"]:
            ev.append((t0, "thud"))
        elif name in COINISH:
            ev.append((t0, "coin"))
        elif name in ("bomb", "boom", "explosion"):
            ev.append((t0, "explosion"))
        elif name in ("lightning",):
            ev.append((t0, "zap"))
        elif name in ("skull", "ghost", "warning", "broken heart"):
            ev.append((t0, "error"))
        else:
            ev.append((t0, "pop"))
    if sc.text:
        if tmode == "damage":
            ev.append((0.15, "heal" if sc.text.lstrip()[:1] == "+" else "damage"))
            if "GOLD" in sc.text or "$" in sc.text:
                ev.append((0.25, "coin"))
        elif tmode == "banner":
            ev.append((0.15, next((s for w, s in BANNER_SFX if w in sc.text), "select")))
        elif tmode == "dialog":
            n = len(sc.text)
            for k in range(0, n, 5):  # un «bip» suave cada pocas letras, no en cada una
                t = 0.3 + k / 22
                if sc.text[k:k + 1] != " ":
                    ev.append((t, "blip"))
        else:
            ev.append((0.2, "cash" if re.search(r"[$€£]", sc.text) else "select"))
    for t, name in POSE_SFX.get(sc.pose, []):
        if t < seconds:
            ev.append((t, name))
    if sc.pose == "attack":
        k = 0
        while 0.39 + 1.39 * k < seconds and k < 2:
            ev.append((0.36 + 1.39 * k, "slash"))
            if sc.npc:
                ev.append((0.46 + 1.39 * k, "hit"))
            k += 1
    if sc.pose == "jump":
        t = 0.18
        while t < seconds:
            ev.append((t, "jump"))
            t += 2.4
    if sc.pose == "count":
        t = 0.3
        while t < seconds:
            ev.append((t, "coin"))
            t += 2.5
    if sc.pose == "dig":
        t = 0.42
        while t < seconds:
            ev.append((t, "hit"))
            t += 1.32
    if sc.npc == "dragon":
        ev.append((0.3, "roar"))
        for c in range(1):
            st = (c * 3 + 2) / 1.2
            if st < seconds:
                ev.append((st, "fire"))
    elif sc.npc == "golem":
        ev += [(0.2, "boss"), (1.0, "thud"), (2.2, "thud")]
    elif sc.npc == "mimic":
        ev.append((0.4, "chomp"))
    elif sc.npc in ("spider", "snake", "wolf", "imp", "eye"):
        ev.append((0.3, {"spider": "step", "snake": "whoosh", "wolf": "roar", "imp": "zap", "eye": "spooky"}[sc.npc]))
    elif sc.npc == "shroom":
        ev.append((0.3, "boing"))
    elif sc.npc == "cat":
        ev.append((0.3, "idea"))
    elif sc.npc == "slime":
        ev.append((0.3, "boing"))
    elif sc.npc == "ghost":
        ev.append((0.3, "spooky"))
    elif sc.npc == "bat":
        ev.append((0.2, "flap"))
    elif sc.npc and sc.pose not in POSE_SFX and not sc.text and not items:
        ev.append((0.25, "select"))
    if rain:
        t = 0.1
        while t < seconds:
            ev.append((t, "coin"))
            t += rnd.uniform(0.6, 1.0)
    out, last = [], -9.0
    for t, n in sorted(ev):
        if n == "blip" or t - last >= 0.45:  # nunca dos efectos encima: no tapan la voz
            out.append((round(t, 3), n))
            if n != "blip":
                last = t
    return [(t, n) for t, n in out if 0 <= t < seconds]


def _shadow(frame: Image.Image, x: float, g: int, r: float) -> None:
    """Sombra de contacto: óvalo oscuro con los bordes tramados."""
    r = max(3, int(r))
    xi = int(x)
    px = frame.load()
    W, H = frame.size
    for dy, rr in ((0, r), (1, r - 1), (2, r - 3)):
        y = g + dy
        if not 0 <= y < H or rr <= 0:
            continue
        for xx in range(xi - rr, xi + rr + 1):
            if 0 <= xx < W:
                edge = abs(xx - xi) > rr - 2
                if edge and (xx + y) % 2:
                    continue
                c = px[xx, y]
                f = 0.62 if not edge else 0.78
                px[xx, y] = (int(c[0] * f), int(c[1] * f), int(c[2] * f), c[3])


def _draw_item(frame, it, t, g, lights, amb):
    tt = t - it["t0"]
    if tt < 0:
        return
    name = it["name"]
    fr = int(t * 10 + it["ph"])
    sp = prop_sprite(name, fr)
    if it.get("big"):
        sp = sp.resize((sp.width * 2, sp.height * 2), Image.NEAREST)
    n = it["n"]
    x, y = it["x"], it["y"]
    if it["ground"]:
        dy = 0 if tt > 0.35 else -round((1 - back(tt / 0.35)) * 20)
        for k in range(n):
            paste(frame, sp, x + (k - (n - 1) / 2) * (sp.width - 2), g + 2 + dy, "b")
        return
    bob = round(math.sin(t * 3 + it["ph"]) * 1.5)
    if it["style"] == "drop" and tt < 0.4:
        bob -= round((1 - back(tt / 0.4)) * 24)
    if it["style"] == "spawn" and tt < 0.25:
        d = ImageDraw.Draw(frame)
        r = int(tt / 0.25 * 10)
        for a in range(0, 360, 45):
            dx, dy = ddir(a)
            d.point((int(x + dx * r), int(y + dy * r)), fill=(*PAL["w"], 255))
        return
    if it.get("big") and tt < 3:  # rayos detrás del objeto destacado («¡has conseguido...!»)
        d = ImageDraw.Draw(frame)
        for a in range(0, 360, 30):
            ang = a + t * 40
            dx, dy = ddir(ang)
            d.line((int(x + dx * 10), int(y + bob + dy * 10), int(x + dx * 22), int(y + bob + dy * 22)), fill=(*PAL["Y"], 140))
    _shadow(frame, x, int(y + sp.height / 2 + 4), sp.width * 0.35) if not it.get("big") else None
    if n > 1:
        for k in range(n):
            ang = k / n * math.pi * 2
            paste(frame, prop_sprite(name, fr + k), x + math.cos(ang) * 8 + (k - (n - 1) / 2) * 3, y + bob + math.sin(ang) * 3)
    else:
        paste(frame, sp, x, y + bob)
    if fr % 30 < 3:  # destello
        d = ImageDraw.Draw(frame)
        px, py = int(x + sp.width / 3), int(y + bob - sp.height / 3)
        d.point((px, py), fill=(*PAL["w"], 255))


def _fire_breath(frame, info, t, target_x):
    d = ImageDraw.Draw(frame)
    hx, hy = info["head"]
    side = info.get("side", -1)
    for i in range(16):
        k = (t * 3 + i * 0.13) % 1
        x = hx + side * (4 + k * 50)
        y = hy + 4 + math.sin(i * 1.7 + t * 9) * (2 + k * 6)
        col = PAL["f"] if k < 0.3 else (PAL["F"] if k < 0.65 else PAL["x"])
        d.rectangle((int(x), int(y), int(x) + 1, int(y) + 1), fill=(*col, 255))


def _magic(frame, hand, t, side):
    d = ImageDraw.Draw(frame)
    for i in range(6):
        a = t * 4 + i
        r = 3 + (t * 6 + i) % 6
        x = hand[0] + side * 4 + math.cos(a) * r
        y = hand[1] - 6 + math.sin(a) * r
        d.point((int(x), int(y)), fill=(*(PAL["c"] if i % 2 else PAL["w"]), 255))


# =========================================================================== rótulo de capítulo y vistas previas
def chapter_card(out: Path, number: int, title: str, size: tuple[int, int], cover: str = "", channel: str = "",
                 place: str = "") -> Path:
    """Rótulo de capítulo «LEVEL n» en píxeles (capa transparente que el montaje pone encima del vídeo)."""
    W, H = size
    vertical = H > W
    cw, ch = (108, 192) if vertical else (192, 108)
    img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if cover:
        label, main = channel.upper(), cover.upper()
        sub = f"LEVEL {number}  {title.upper()}" if title else ""
    else:
        label, main = f"LEVEL {number}", title.upper()
        sub = place.upper() if place else ""
    lines = wrap(main, cw - 12, 2)
    scale = 2
    if len(lines) > 2:
        scale, lines = 1, wrap(main, cw - 10, 1)
    sps = [text_sprite(ln, PAL["w"], scale, OUT, True, PAL["W"]) for ln in lines[:3]]
    lab = text_sprite(label, PAL["Y"], 1, OUT, True)
    subsp = text_sprite(sub, PAL["y"], 1, OUT, True) if sub else None
    content = lab.height + 2 + sum(sp.height - 1 for sp in sps) + (subsp.height + 2 if subsp else 0)
    bh = content + 12
    cy = ch // 2
    y0 = cy - bh // 2
    for y in range(y0, y0 + bh):  # franja con tramado: densa en el centro, se deshace hacia los bordes
        dist = abs(y - cy) / (bh / 2)
        for x in range(cw):
            if dist < 0.75 or (BAYER[y % 4][x % 4] / 16) > (dist - 0.75) / 0.25:
                d.point((x, y), fill=(*art.DARK, 230))
    d.line((0, y0 + 1, cw, y0 + 1), fill=(*PAL["o"], 255))
    d.line((0, y0 + bh - 2, cw, y0 + bh - 2), fill=(*PAL["o"], 255))
    y = y0 + 6
    paste(img, lab, cw / 2, y + lab.height / 2)
    for x in (cw // 2 - lab.width // 2 - 7, cw // 2 + lab.width // 2 + 7):
        paste(img, prop_sprite("coin", 0), x, y + lab.height / 2 - 1)
    y += lab.height + 2
    for sp in sps:
        paste(img, sp, cw / 2, y + sp.height / 2)
        y += sp.height - 1
    if subsp:
        paste(img, subsp, cw / 2, y + 2 + subsp.height / 2)
    k = W // cw
    up = img.resize((cw * k, ch * k), Image.NEAREST)
    if up.size != (W, H):
        full = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        full.paste(up, ((W - up.width) // 2, (H - up.height) // 2))
        up = full
    up.save(out)
    return out


def preview(spec: str, out: Path, size: tuple[int, int] = (1920, 1080), t: float = 1.2, seed: int = 0,
            video_seed: int | None = None) -> Path:
    """Fotograma suelto de una escena (para vistas previas y miniaturas)."""
    fps = 25
    frames = iter_frames(spec, t + 0.1, size, fps, seed, video_seed)
    last = None
    for k, fr in enumerate(frames):
        last = fr
        if k >= int(t * fps):
            break
    last.save(out)
    return out
