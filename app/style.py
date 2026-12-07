"""Tipografías y colores de cada canal.

Las fuentes salen del sistema (macOS o Windows) y de datos/fuentes/ (cualquier .ttf u .otf que dejes ahí).
Si un canal usa una fuente que no existe en este ordenador (p. ej. «Avenir Next» en Windows), se usa la más parecida."""
from __future__ import annotations

import os

from pathlib import Path

from PIL import ImageFont

from . import settings

_SYS = "/System/Library/Fonts/"
_SUP = _SYS + "Supplemental/"

# nombre visible -> (archivo, índice dentro del .ttc)
CATALOG: dict[str, tuple[str, int]] = {
    "Avenir Next Demi Bold": (_SYS + "Avenir Next.ttc", 2),
    "Avenir Next Bold": (_SYS + "Avenir Next.ttc", 0),
    "Avenir Next Medium": (_SYS + "Avenir Next.ttc", 5),
    "Avenir Next Heavy": (_SYS + "Avenir Next.ttc", 8),
    "Helvetica Neue Bold": (_SYS + "HelveticaNeue.ttc", 1),
    "Helvetica Neue Medium": (_SYS + "HelveticaNeue.ttc", 10),
    "Helvetica Neue Condensed Black": (_SYS + "HelveticaNeue.ttc", 9),
    "Futura Bold": (_SUP + "Futura.ttc", 2),
    "Futura Medium": (_SUP + "Futura.ttc", 0),
    "Futura Condensed ExtraBold": (_SUP + "Futura.ttc", 4),
    "Gill Sans SemiBold": (_SUP + "GillSans.ttc", 4),
    "Gill Sans": (_SUP + "GillSans.ttc", 0),
    "Optima": (_SYS + "Optima.ttc", 0),
    "Optima Bold": (_SYS + "Optima.ttc", 1),
    "Optima Italic": (_SYS + "Optima.ttc", 2),
    "Arial Bold": (_SUP + "Arial Bold.ttf", 0),
    "Arial Black": (_SUP + "Arial Black.ttf", 0),
    "Impact": (_SUP + "Impact.ttf", 0),
    "DIN Condensed Bold": (_SUP + "DIN Condensed Bold.ttf", 0),
    "Rockwell Bold": (_SUP + "Rockwell.ttc", 2),
    "Copperplate": (_SUP + "Copperplate.ttc", 0),
    "Copperplate Light": (_SUP + "Copperplate.ttc", 1),
    "Copperplate Bold": (_SUP + "Copperplate.ttc", 2),
    "Baskerville SemiBold": (_SUP + "Baskerville.ttc", 4),
    "Baskerville Bold": (_SUP + "Baskerville.ttc", 1),
    "Baskerville Italic": (_SUP + "Baskerville.ttc", 2),
    "Big Caslon": (_SUP + "BigCaslon.ttf", 0),
    "Palatino Bold": (_SYS + "Palatino.ttc", 2),
    "Palatino Italic": (_SYS + "Palatino.ttc", 1),
    "Didot": (_SUP + "Didot.ttc", 0),
    "Didot Bold": (_SUP + "Didot.ttc", 2),
    "Hoefler Text": (_SUP + "Hoefler Text.ttc", 0),
    "Hoefler Text Black": (_SUP + "Hoefler Text.ttc", 1),
    "Cochin": (_SUP + "Cochin.ttc", 0),
    "Cochin Italic": (_SUP + "Cochin.ttc", 2),
    "Georgia Bold": (_SUP + "Georgia Bold.ttf", 0),
    "Georgia Italic": (_SUP + "Georgia Italic.ttf", 0),
    "Pixel Quest": (str(Path(__file__).parent / "fuentes" / "PixelQuest.ttf"), 0),
    "Luckiest Guy": (str(Path(__file__).parent / "fuentes" / "LuckiestGuy.ttf"), 0),  # rótulos de Lucky Stick (Apache 2.0)  # fuente de píxeles propia (pixel_art.py)
}

# alternativas si la fuente elegida no existe (otro sistema, archivo borrado...)
# --- Windows: las mismas ideas con las fuentes que trae el sistema -----------------------------------------------
_WIN = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
WIN_FONTS: dict[str, str] = {  # nombre visible -> archivo en C:\Windows\Fonts
    "Segoe UI Bold": "segoeuib.ttf", "Segoe UI Semibold": "seguisb.ttf", "Segoe UI": "segoeui.ttf",
    "Arial Bold": "arialbd.ttf", "Arial Black": "ariblk.ttf", "Impact": "impact.ttf",
    "Georgia Bold": "georgiab.ttf", "Georgia Italic": "georgiai.ttf",
    "Trebuchet MS Bold": "trebucbd.ttf", "Verdana Bold": "verdanab.ttf", "Calibri Bold": "calibrib.ttf",
    "Cambria Bold": "cambriab.ttf", "Constantia Bold": "constanb.ttf", "Constantia Italic": "constani.ttf",
    "Century Gothic Bold": "GOTHICB.TTF", "Palatino Linotype Bold": "palab.ttf", "Palatino Linotype Italic": "palai.ttf",
    "Rockwell Bold": "ROCKB.TTF", "Franklin Gothic Medium": "framd.ttf", "Bahnschrift": "bahnschrift.ttf",
    "Candara Bold": "candarab.ttf", "Corbel Bold": "corbelb.ttf", "Gill Sans MT Bold": "GILB____.TTF",
}
# fuente de macOS que falta -> archivos de Windows parecidos, por orden de preferencia
_SUBST = [("Avenir", ["segoeuib.ttf"]), ("Helvetica", ["arialbd.ttf"]), ("Futura", ["GOTHICB.TTF", "framd.ttf"]),
          ("Gill Sans", ["GILB____.TTF", "candarab.ttf"]), ("Optima", ["candarab.ttf", "GILB____.TTF"]),
          ("Copperplate", ["constanb.ttf", "georgiab.ttf"]), ("DIN", ["bahnschrift.ttf", "arialbd.ttf"]),
          ("Impact", ["impact.ttf"]), ("Rockwell", ["ROCKB.TTF", "georgiab.ttf"]), ("Arial", ["arialbd.ttf"]),
          ("Baskerville", ["georgiab.ttf", "palab.ttf"]), ("Big Caslon", ["georgiab.ttf"]), ("Didot", ["georgiab.ttf"]),
          ("Hoefler", ["georgiab.ttf"]), ("Cochin", ["georgiab.ttf", "constanb.ttf"]), ("Palatino", ["palab.ttf"]),
          ("Georgia", ["georgiab.ttf"])]


def _win_candidates(name: str) -> list[tuple[str, int]]:
    """Archivos de Windows para esa fuente: la propia, o la más parecida (en cursiva si el nombre lo es)."""
    out = []
    if name in WIN_FONTS:
        out.append(WIN_FONTS[name])
    italic = "italic" in name.lower()
    for key, files in _SUBST:
        if name.startswith(key):
            out += ["georgiai.ttf" if italic else f for f in files] if key in ("Baskerville", "Cochin", "Palatino", "Optima", "Georgia") and italic else files
            break
    return [(str(_WIN / f), 0) for f in out]


_FALLBACK_BOLD = [(str(_WIN / "arialbd.ttf"), 0), (_SUP + "Arial Bold.ttf", 0), ("DejaVuSans-Bold.ttf", 0), ("arialbd.ttf", 0),
                  ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0)]
_FALLBACK_REGULAR = [(str(_WIN / "arial.ttf"), 0), (_SUP + "Arial.ttf", 0), ("DejaVuSans.ttf", 0), ("arial.ttf", 0),
                     ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 0)]


def _user_fonts() -> dict[str, tuple[str, int]]:
    if not settings.FONTS_DIR.exists():
        return {}
    return {p.stem: (str(p), 0) for p in sorted(settings.FONTS_DIR.iterdir()) if p.suffix.lower() in {".ttf", ".otf", ".ttc"}}


def available() -> list[str]:
    """Fuentes que existen en este ordenador, para el selector de la interfaz."""
    names = [n for n, (path, _) in CATALOG.items() if Path(path).exists()]
    names += [n for n, f in WIN_FONTS.items() if n not in names and (_WIN / f).exists()]
    return names + [n for n in _user_fonts() if n not in names]


def load(name: str, size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    choices = []
    user = _user_fonts()
    if name in user:
        choices.append(user[name])
    if name in CATALOG:
        choices.append(CATALOG[name])
    if name and os.name == "nt":
        choices += _win_candidates(name)
    choices += _FALLBACK_BOLD if bold else _FALLBACK_REGULAR
    for path, index in choices:
        try:
            return ImageFont.truetype(path, size, index=index)
        except OSError:
            continue
    return ImageFont.load_default(size)


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    """Fuente genérica (rellenos, avisos)."""
    return load("", size, bold)


def rgb(value, default=(255, 255, 255)) -> tuple[int, int, int]:
    """«#f2c46d» o [242, 196, 109] -> (242, 196, 109)."""
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return tuple(int(x) for x in value[:3])
    s = str(value or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    try:
        return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return default


def mix(a: tuple, b: tuple, t: float) -> tuple[int, int, int]:
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def roman(n: int) -> str:
    vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
            (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for v, s in vals:
        while n >= v:
            out += s
            n -= v
    return out


class Look:
    """Paleta y tipografías de un canal ya resueltas, listas para dibujar."""

    def __init__(self, estilo: dict) -> None:
        self.e = estilo
        self.accent = rgb(estilo.get("acento"), (158, 204, 255))          # palabra activa / nombres propios
        self.card_accent = rgb(estilo.get("acento_rotulos"), self.accent)  # rótulos de capítulo
        self.text = rgb(estilo.get("texto"), (240, 244, 252))
        self.ink = rgb(estilo.get("sombra"), (4, 7, 18))                  # placas y sombras
        soft = estilo.get("acento_suave")
        self.card_soft = rgb(soft) if soft else mix(self.card_accent, self.text, 0.3)

    def font(self, role: str, size: int) -> ImageFont.FreeTypeFont:
        key = {"caption": "fuente_subtitulos", "title": "fuente_titulos", "label": "fuente_rotulo",
               "place": "fuente_lugar"}[role]
        return load(self.e.get(key, ""), size, bold=role != "place")

    def number(self, n: int) -> str:
        return roman(n) if self.e.get("numeros") == "romanos" else str(n)
