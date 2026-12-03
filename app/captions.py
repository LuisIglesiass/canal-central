"""Subtítulos quemados sin libass: cada frase se dibuja como PNG transparente con Pillow
y ffmpeg la superpone con el filtro overlay (disponible en cualquier build).

El estilo sale del perfil del canal (style.Look): tipografía, color del texto, color de acento para la palabra
que se está diciendo (Shorts) o los nombres propios (vídeo largo), sombra suave y ornamento bajo la placa."""
from __future__ import annotations

import re
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .style import Look

Entry = tuple  # (inicio, fin, texto) o (inicio, fin, texto, índice de la palabra activa)


def word_highlights(entries: list[tuple[float, float, str]]) -> list[tuple[float, float, str, int]]:
    """Divide cada frase en tantos tramos como palabras: el texto completo se mantiene y cambia la palabra resaltada.
    El tiempo de cada palabra es proporcional a su longitud."""
    out = []
    for a, b, text in entries:
        words = text.split()
        if not words:
            continue
        weights = [len(w) + 2 for w in words]
        total, t = sum(weights), a
        for k, wgt in enumerate(weights):
            d = (b - a) * wgt / total
            out.append((t, t + d, text, k))
            t += d
    return out


def short_entries(groups) -> list[tuple[float, float, str, int]]:
    """Shorts: un tramo por palabra con su tiempo real (o estimado); la palabra activa va en dorado."""
    out = []
    for a, b, g in groups:
        text = " ".join(w for w, _, _ in g)
        for k, (w, s, e) in enumerate(g):
            s0 = a if k == 0 else s + (a - g[0][1])
            e0 = b if k == len(g) - 1 else g[k + 1][1] + (a - g[0][1])
            if e0 > s0:
                out.append((s0, e0, text, k))
    return out


def long_entries(groups) -> list[tuple[float, float, str, frozenset]]:
    """Vídeo largo: un rótulo por grupo; los nombres propios (lugares, personas, pueblos) en dorado."""
    out, sentence_start = [], True
    for a, b, g in groups:
        names = set()
        for k, (w, _, _) in enumerate(g):
            clean = w.strip("\"'“”‘’(«")
            first = sentence_start if k == 0 else bool(re.search(r"[.!?…:][\"”’)]*$", g[k - 1][0]))
            if clean[:1].isupper() and not first and clean not in ("I", "I'm", "I've"):
                names.add(k)
        out.append((a, b, " ".join(w for w, _, _ in g), frozenset(names)))
        sentence_start = bool(re.search(r"[.!?…][\"”’)]*$", g[-1][0]))
    return out


LONG_STRIP = 300  # alto de la franja de subtítulos del vídeo largo (se superpone abajo)


def _caption_png(look: Look, text: str, size: tuple[int, int], out: Path, active=None) -> Path:
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    if text:
        vertical = h > w
        strip = not vertical and h <= LONG_STRIP  # franja del vídeo largo
        scale = float(look.e.get("tamano_subtitulos") or 100) / 100
        font_size = int(round((86 if vertical else 48) * scale))
        font = look.font("caption", font_size)
        layer = Image.new("RGBA", size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        if vertical:
            lines = textwrap.wrap(text, width=16)
        elif len(text) <= 58:  # una línea siempre que quepa; si no, dos líneas equilibradas (sin palabras huérfanas)
            lines = [text]
        else:
            lines = textwrap.wrap(text, width=len(text) // 2 + 6)
        line_h = int(font_size * (1.22 if vertical else 1.3))
        cy = int(h * 0.70) if vertical else (h - 96 - (len(lines) - 1) * line_h // 2 if strip else int(h * 0.86))
        y = cy - (len(lines) * line_h) // 2
        space = draw.textlength(" ", font=font)
        k = 0
        widest = 0
        for line in lines:
            words = line.split()
            lw = sum(draw.textlength(x, font=font) for x in words) + space * (len(words) - 1)
            widest = max(widest, lw)
            x = (w - lw) / 2
            for word in words:
                hot = k == active if isinstance(active, int) else bool(active) and k in active
                color = look.accent if hot else look.text
                draw.text((x, y), word, font=font, fill=(*color, 255),
                          stroke_width=3 if vertical else 0, stroke_fill=(*look.ink, 200))
                x += draw.textlength(word, font=font) + space
                k += 1
            y += line_h
        top = cy - (len(lines) * line_h) // 2
        band = Image.new("L", size, 0)
        bd = ImageDraw.Draw(band)
        if strip:
            # placa oscura suave solo detrás del texto, con dos filetes dorados finos: aspecto de rótulo de libro
            pad_x, pad_y = 46, 18
            x0, x1 = (w - widest) / 2 - pad_x, (w + widest) / 2 + pad_x
            bd.rounded_rectangle((x0, top - pad_y, x1, top + len(lines) * line_h + pad_y - 8), radius=26, fill=150)
            band = band.filter(ImageFilter.GaussianBlur(22))
            img.paste((*look.ink, 255), (0, 0), band)
            kind = look.e.get("ornamento", "estrella")
            if kind in ("estrella", "rombo"):  # dos filetes finos y una estrella de 4 puntas o un rombo
                orn = ImageDraw.Draw(img)
                gy = top - pad_y - 4
                half = min(90, widest / 4)
                orn.line([(w / 2 - half, gy), (w / 2 - 9, gy)], fill=(*look.accent, 150), width=2)
                orn.line([(w / 2 + 9, gy), (w / 2 + half, gy)], fill=(*look.accent, 150), width=2)
                if kind == "estrella":
                    orn.polygon([(w / 2, gy - 6), (w / 2 + 1.6, gy - 1.6), (w / 2 + 6, gy), (w / 2 + 1.6, gy + 1.6), (w / 2, gy + 6),
                                 (w / 2 - 1.6, gy + 1.6), (w / 2 - 6, gy), (w / 2 - 1.6, gy - 1.6)], fill=(*look.accent, 210))
                else:
                    orn.polygon([(w / 2, gy - 4), (w / 2 + 4, gy), (w / 2, gy + 4), (w / 2 - 4, gy)], fill=(*look.accent, 190))
        else:
            # banda oscura muy suave detrás del texto para que se lea sobre cielos y piedra clara
            bd.rectangle((0, top - line_h // 2, w, top + (len(lines) + 1) * line_h - line_h // 2), fill=95)
            band = band.filter(ImageFilter.GaussianBlur(line_h * 0.8))
            img.paste((*look.ink, 255), (0, 0), band)
        # sombra difusa (más elegante que un contorno negro grueso)
        shadow = Image.new("RGBA", size, (0, 0, 0, 0))
        alpha = layer.getchannel("A").filter(ImageFilter.GaussianBlur(9 if vertical else 4))
        shadow.putalpha(alpha.point(lambda v: min(255, int(v * 1.1))))
        img = Image.alpha_composite(img, shadow.transform(size, Image.AFFINE, (1, 0, 0, 0, 1, -3)))
        img = Image.alpha_composite(img, layer)
    img.save(out)
    return out


def caption_track(look: Look, entries: list[Entry], size: tuple[int, int], folder: Path, total: float) -> Path:
    """Genera los PNG y una lista ffconcat con sus duraciones. Devuelve la ruta de la lista."""
    folder.mkdir(parents=True, exist_ok=True)
    blank = _caption_png(look, "", size, folder / "vacio.png")
    lines = ["ffconcat version 1.0"]
    t = 0.0
    last = blank
    for i, entry in enumerate(entries):
        a, b, text = entry[:3]
        active = entry[3] if len(entry) > 3 else None
        if a >= total:
            break
        a = max(a, t)
        b = min(b, total)
        if b - a < 0.05:
            continue
        if a - t > 0.01:
            lines += [f"file '{blank.name}'", f"duration {a - t:.3f}"]
        last = _caption_png(look, text, size, folder / f"c{i:04d}.png", active)
        lines += [f"file '{last.name}'", f"duration {b - a:.3f}"]
        t = b
    if total - t > 0.01:
        lines += [f"file '{blank.name}'", f"duration {total - t:.3f}"]
        last = blank
    lines.append(f"file '{last.name}'")  # el demuxer concat necesita repetir el último
    lst = folder / "subs.ffconcat"
    lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lst
