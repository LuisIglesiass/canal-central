"""Vídeos por escenas («Tecnología»): guion → escenas editables → montaje vertical con gráficos animados.

Cada proyecto en este modo guarda, además de guion.txt y ajustes.json:
    escenas.json            el montaje editable: escenas (tipo, locución, rótulos, imagen, duración), audio y cierre
    recursos/               imágenes, vídeos, música o grabaciones subidas para este vídeo
    trabajo/voz/            una voz por escena (se reutiliza mientras el texto y la voz no cambien)
    trabajo/escenas/        un clip mudo por escena (se rehace solo si cambia esa escena)
    trabajo/vista/          vistas previas de una escena con su voz
    trabajo/montaje.mp4     las escenas seguidas, sin sonido
    subida/shorts/short_1.mp4   el MP4 final (mezcla, solo voz o sin audio), con la voz y la música en pistas aparte
                                en subida/pistas/

Cambiar la música o su volumen solo vuelve a mezclar el audio (segundos). Cambiar una imagen solo rehace esa escena.
Todo se dibuja con Pillow y se codifica con ffmpeg: no hace falta ninguna API de pago."""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import requests
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

from . import media, settings, timing, tts

ENGINE_VERSION = 6
W, H = 1080, 1920
FPS = 30
TAIL = 0.3  # silencio tras la voz de cada escena (s)
FONT_FILE = Path(__file__).parent / "fuentes" / "Manrope.ttf"  # OFL (Google Fonts), variable 200-800
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
VID_EXT = {".mp4", ".mov", ".m4v", ".webm"}
AUD_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
UA = {"User-Agent": "CanalCentral/1.0 (local video tool)"}

TYPES = {
    "gancho": "Gancho (pregunta grande + dispositivos)",
    "dispositivo": "Un dispositivo con rótulo",
    "chip": "Mismo chip / dato revelado",
    "precios": "Precios con contador",
    "camaras": "Detalle con zoom (cámaras)",
    "ficha": "Tarjeta del modelo (nombre y datos)",
    "imagen": "Imagen o vídeo a pantalla",
    "lista": "Lista o top (puntos numerados)",
    "versus": "Frente a frente (tabla de datos)",
    "dato": "Dato grande con contador",
    "antesdespues": "Antes y después",
    "linea": "Línea de tiempo",
    "proscontras": "Pros y contras",
    "encuesta": "Pregunta al público",
    "marca": "Tarjeta de la marca",
    "cierre": "Cierre con el presentador",
}

THEMES = {
    "lila": {"bg_top": (24, 12, 44), "bg_bottom": (44, 20, 72), "glow": (120, 70, 220), "card": (26, 16, 46),
             "card_line": (70, 52, 110), "text": (255, 255, 255), "soft": (186, 160, 255), "muted": (160, 150, 190),
             "accent": (255, 166, 48), "accent_ink": (40, 20, 10), "track": (60, 44, 92)},
}

DEFAULT_CFG = {
    "tema": "lila",
    "cabecera": "",            # «BENNO ENTDECKT TECHNIK» (vacío: nombre del canal)
    "moneda": "€",
    "pronunciacion": {},       # {"iPhone SE": "Ei-Fon Es-Ih"}: solo cambia lo que oye la voz, no los subtítulos
    "subtitulos": True,
    "marca": {"nombre": "", "claim": "", "puntos": [], "dato": "", "dato_pie": "", "boton": "", "url": ""},
    "volumen_musica": 0.12,
}

# --- utilidades -------------------------------------------------------------------------------------------------


def cfg(ch) -> dict:
    raw = ch.data.get("tecno") or {}
    out = {**DEFAULT_CFG, **raw}
    out["marca"] = {**DEFAULT_CFG["marca"], **(raw.get("marca") or {})}
    rec = ch.data.get("recursos") or {}
    if not out["marca"]["nombre"]:
        out["marca"]["nombre"] = rec.get("marca_nombre") or ""
    return out


def _clamp(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return a if x < a else b if x > b else x


def ease_out(x: float) -> float:
    x = _clamp(x)
    return 1 - (1 - x) ** 3


def ease_back(x: float) -> float:
    x = _clamp(x)
    c1, c3 = 1.4, 2.4
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def ease_io(x: float) -> float:
    x = _clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


_fonts: dict[tuple[int, int], ImageFont.FreeTypeFont] = {}


_font_bytes: bytes | None = None


def font(size: int, weight: int = 700) -> ImageFont.FreeTypeFont:
    key = (size, weight)
    if key not in _fonts:
        try:
            global _font_bytes
            if _font_bytes is None:  # en memoria: en Windows, una fuente abierta desde archivo queda bloqueada y la actualización no puede reemplazarla
                _font_bytes = FONT_FILE.read_bytes()
            f = ImageFont.truetype(io.BytesIO(_font_bytes), size)
            try:
                f.set_variation_by_axes([weight])
            except Exception:
                pass
        except OSError:
            from .style import load_font
            f = load_font(size, weight >= 600)
        _fonts[key] = f
    return _fonts[key]


def text_w(t: str, f) -> float:
    return f.getlength(t)


def fit_font(t: str, max_w: float, size: int, weight: int = 800, min_size: int = 28) -> ImageFont.FreeTypeFont:
    while size > min_size and text_w(t, font(size, weight)) > max_w:
        size -= 4
    return font(size, weight)


def wrap(t: str, f, max_w: float) -> list[str]:
    lines, cur = [], ""
    for w in t.split():
        test = f"{cur} {w}".strip()
        if cur and text_w(test, f) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = test
    if cur:
        lines.append(cur)
    return lines


def rgba(c, a: int = 255) -> tuple:
    return (c[0], c[1], c[2], a)


def fmt_num(v: float, dec: int = 0) -> str:
    """1149 → «1.149» (formato alemán y español)."""
    s = f"{v:,.{dec}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def parse_num(s: str) -> float:
    s = s.strip().replace(" ", "")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s):
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def missing_file(path, what: str = "archivo") -> media.MediaError:
    p = Path(path)
    return media.MediaError(f"Falta el {what} «{p.name}». Ruta que se intentó abrir: {p}")


def open_image(path: Path) -> Image.Image:
    if not Path(path).exists():
        raise missing_file(path, "archivo de imagen")
    return ImageOps.exif_transpose(Image.open(path)).convert("RGBA")


# --- lectura del guion → escenas ----------------------------------------------------------------------------------
_MODEL_RE = re.compile(
    r"\b(iPhone|iPad(?: Pro| Air| mini)?|Galaxy|Pixel|MacBook(?: Air| Pro)?|Apple Watch|AirPods(?: Pro| Max)?|Xperia|Redmi|"
    r"OnePlus|Nothing Phone)\s?((?:SE|XS|XR|X|\d{1,2}[a-z]?|[A-Z]\d{1,2})(?:\s(?:Pro|Max|Plus|mini|Mini|Ultra|Lite|FE|Edge))*)(?![\wäöü])")
_KNOWN_YEARS = {"iPhone X": 2017, "iPhone XS": 2018, "iPhone XR": 2018, "iPhone 11": 2019, "iPhone 11 Pro": 2019,
                "iPhone 11 Pro Max": 2019, "iPhone 12": 2020, "iPhone 12 Pro": 2020, "iPhone 13": 2021, "iPhone 13 Pro": 2021,
                "iPhone 14": 2022, "iPhone 14 Pro": 2022, "iPhone 15": 2023, "iPhone 15 Pro": 2023, "iPhone 16": 2024,
                "iPhone 16 Pro": 2024, "iPhone 8": 2017, "iPhone 7": 2016}
_COUNT = {"eine": 1, "einer": 1, "ein": 1, "1": 1, "zwei": 2, "2": 2, "drei": 3, "3": 3, "vier": 4, "4": 4,
          "one": 1, "two": 2, "three": 3, "four": 4, "una": 1, "dos": 2, "tres": 3, "cuatro": 4}
_LENSES = ["Ultraweitwinkel", "Weitwinkel", "Teleobjektiv", "Tele", "Makro", "LiDAR", "Periskop",
           "Ultra Wide", "Wide", "Telephoto", "Ultra gran angular", "Gran angular", "Teleobjetivo"]
_FEATURES = {"home-taste": "Die runde Home-Taste", "home button": "The home button", "botón de inicio": "El botón de inicio",
             "notch": "Die Notch", "dynamic island": "Dynamic Island", "face id": "Face ID", "touch id": "Touch ID",
             "usb-c": "USB-C", "lightning": "Lightning-Anschluss"}
_SCENE_MARK = re.compile(r"^\s*\[(?:SZENE|SCENE|ESCENA)\s*:\s*([a-záéíóúäöü/&\- ]+?)\s*\]\s*$", re.I | re.M)
_TIME_MARK = re.compile(r"^\s*[\[(]?\d{1,2}:\d{2}(?:[.,]\d+)?(?:\s*[-–]\s*\d{1,2}:\d{2}(?:[.,]\d+)?)?[\])]?\s*[:\-–]?\s*", re.M)
_CURRENCY = r"(?:€|Euro|EUR|Dollar|\$|Franken|CHF|euros?)"


def _sentences(t: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?…])\s+", t.strip()) if s.strip()]


def find_models(text: str) -> list[str]:
    out = []
    for m in _MODEL_RE.finditer(text):
        name = f"{m.group(1)} {m.group(2)}".strip()
        name = re.sub(r"\s(von|aus|vs)$", "", name)
        if name not in out:
            out.append(name)
    return out


def _alias(word: str, models: list[str]) -> str | None:
    """«das SE», «beim Pro» → el modelo ya nombrado que termina así."""
    for m in models:
        if m.split()[-1].lower() == word.lower() or m.lower().endswith(" " + word.lower()):
            return m
    return None


def _mentioned(text: str, models: list[str]) -> list[str]:
    """Modelos que nombra el texto, por su nombre completo o por su alias, en orden de aparición."""
    hits = []
    for m in models:
        pos = text.find(m)
        if pos < 0:
            short = m.split()[-1]
            mm = re.search(rf"(?<!\w){re.escape(short)}(?!\w)", text)
            pos = mm.start() if mm else -1
        if pos >= 0:
            hits.append((pos, m))
    best: dict[int, str] = {}  # «iPhone 15» dentro de «iPhone 15 Pro»: gana el nombre más largo
    for pos, m in hits:
        if len(m) > len(best.get(pos, "")):
            best[pos] = m
    return [best[p] for p in sorted(best)]


def _year(model: str, script: str) -> str:
    m = re.search(rf"{re.escape(model)}\s+(?:von|aus|from|de|del)\s+((?:19|20)\d\d)", script)
    if m:
        return m.group(1)
    return str(_KNOWN_YEARS.get(model, ""))


def _new_id(i: int, text: str) -> str:
    return f"e{i + 1:02d}-{hashlib.md5(text.encode()).hexdigest()[:5]}"


def _scene(tipo: str, texto: str, **datos) -> dict:
    return {"tipo": tipo, "texto": texto.strip(), "duracion": None, "visual": [], "datos": datos}


# Nombres de escena en alemán / inglés / con tilde → tipo interno
_MARK_ALIAS = {"hook": "gancho", "intro": "gancho", "start": "gancho", "gerät": "dispositivo", "geraet": "dispositivo", "device": "dispositivo",
               "preise": "precios", "preis": "precios", "prices": "precios", "price": "precios", "kamera": "camaras", "kameras": "camaras",
               "cámaras": "camaras", "camera": "camaras", "cameras": "camaras", "steckbrief": "ficha", "karte": "ficha", "card": "ficha",
               "bild": "imagen", "image": "imagen", "video": "imagen", "liste": "lista", "list": "lista", "top": "lista",
               "vergleich": "versus", "vs": "versus", "zahl": "dato", "fakt": "dato", "fact": "dato", "number": "dato",
               "vorhernachher": "antesdespues", "beforeafter": "antesdespues", "zeitleiste": "linea", "timeline": "linea",
               "línea": "linea", "geschichte": "linea", "procontra": "proscontras", "proscons": "proscontras", "umfrage": "encuesta",
               "frage": "encuesta", "poll": "encuesta", "question": "encuesta", "marke": "marca", "brand": "marca", "shop": "marca",
               "ende": "cierre", "outro": "cierre", "end": "cierre", "schluss": "cierre"}


def strip_marks(text: str) -> str:
    return _TIME_MARK.sub("", text)


def parse_scenes(text: str, ch=None) -> list[dict]:
    """Divide el guion en escenas y propone un tipo, rótulos y datos para cada una (todo se puede cambiar después)."""
    c = cfg(ch) if ch else DEFAULT_CFG
    brand = (c["marca"].get("nombre") or "").strip()
    cur = c.get("moneda") or "€"
    raw = text.replace("\r\n", "\n")
    # cabeceras del GPT (TITLE:, TAGS:…) fuera
    raw = "\n".join(l for l in raw.split("\n") if not re.match(r"^\s*(TITLE|TAGS|DESCRIPTION|THUMBNAIL_TEXT|FORMAT|SCRIPT)\s*:", l))
    blocks: list[tuple[str | None, str]] = []
    forced = None
    for para in re.split(r"\n\s*\n", raw):
        mk = _SCENE_MARK.search(para)
        if mk:
            forced = mk.group(1).lower()
            forced = re.sub(r"[\s/&\-]+", "", forced)
            forced = _MARK_ALIAS.get(forced, forced)
            para = _SCENE_MARK.sub("", para)
        para = strip_marks(para).strip()
        if para:
            blocks.append((forced, " ".join(para.split())))
            forced = None
    full = " ".join(b for _, b in blocks)
    models = find_models(full)
    prices = _price_info(full, models)
    scenes: list[dict] = []
    for bi, (forced, para) in enumerate(blocks):
        first, last = bi == 0, bi == len(blocks) - 1
        sents = _sentences(para)
        here = _mentioned(para, models)
        if forced in TYPES:
            scenes.append(_auto_scene(forced, para, models, here, full, prices, cur, c))
            continue
        if brand and re.search(rf"(?<!\w){re.escape(brand)}(?!\w)", para, re.I):
            body, tail = (sents[:-1], sents[-1]) if len(sents) > 1 else (sents, "")
            scenes.append(_auto_scene("marca", " ".join(body), models, here, full, prices, cur, c))
            if tail:
                scenes.append(_auto_scene("cierre", tail, models, here, full, prices, cur, c))
            continue
        if first:
            feat = next((k for k in _FEATURES if k in para.lower()), None)
            if len(sents) > 1 and feat:
                scenes.append(_auto_scene("gancho", sents[0], models, here, full, prices, cur, c))
                scenes.append(_auto_scene("dispositivo", " ".join(sents[1:]), models, here, full, prices, cur, c, feature=feat))
            else:
                scenes.append(_auto_scene("gancho", para, models, here, full, prices, cur, c))
            continue
        low = para.lower()
        years = re.findall(r"\b(?:19|20)\d\d\b", para)
        units = _spec_values(para)
        if len(re.findall(r"\d[\d.,]*\s*" + _CURRENCY, para, re.I)) >= 1 and len(re.findall(r"\d{2,}", para)) >= 2:
            tipo = "precios"
        elif re.search(r"vorher|nachher|früher .* heute|antes .* (después|ahora)|before .* after|then .* now", low):
            tipo = "antesdespues"
        elif re.search(r"vorteil|nachteil|pro und contra|pros und cons|dafür spricht|dagegen spricht|ventaja|desventaja|pros y contras|downside|upside", low):
            tipo = "proscontras"
        elif len(set(years)) >= 2 and not re.search(r"\bchip\b", low):
            tipo = "linea"
        elif len(here) >= 2 and len(units) >= 2:
            tipo = "versus"
        elif _list_items(para):
            tipo = "lista"
        elif re.search(r"\bchip|prozessor|procesador|\bA\d{1,2}\b|snapdragon|tensor|\bM\d\b", para, re.I):
            tipo = "chip"
        elif re.search(r"kamera|rückseite|camera|cámara", low) or (scenes and scenes[-1]["tipo"] == "camaras" and _count_in(para)):
            tipo = "camaras"
        elif last and para.rstrip().endswith("?") or re.search(r"kommentar|comment|comentario", low):
            tipo = "encuesta"
        elif last:
            tipo = "cierre"
        elif len(sents) <= 2 and re.search(r"\d[\d.,]*\s*(%|prozent|millionen|milliarden|million|billion|millones|stunden|jahre|mal\b|x\b)", low):
            tipo = "dato"
        elif here:
            tipo = "ficha" if len(here) == 1 and re.search(r"\d", para) else "dispositivo"
        else:
            tipo = "imagen"
        scenes.append(_auto_scene(tipo, para, models, here, full, prices, cur, c))
    if scenes and scenes[-1]["tipo"] != "cierre":  # el presentador cierra siempre
        last = scenes[-1]
        sents = _sentences(last["texto"])
        if len(sents) > 1 and last["tipo"] not in ("precios", "chip"):
            last["texto"] = " ".join(sents[:-1])
            scenes.append(_auto_scene("cierre", sents[-1], models, [], full, prices, cur, c))
        else:
            scenes.append(_auto_scene("cierre", "", models, [], full, prices, cur, c))
    for i, s in enumerate(scenes):
        s["id"] = _new_id(i, s["tipo"] + s["texto"])
    return scenes


_UNITS = {"mah": "Akku", "hz": "Display", "zoll": "Bildschirm", '"': "Bildschirm", "pulgadas": "Pantalla", "inch": "Screen",
          "gb": "Speicher", "tb": "Speicher", "mp": "Kamera", "megapixel": "Kamera", "gramm": "Gewicht", "g": "Gewicht",
          "watt": "Laden", "w": "Laden", "nits": "Helligkeit", "stunden": "Laufzeit", "megabit": "Tempo", "gigabit": "Tempo", "mbit/s": "Tempo", "gbit/s": "Tempo", "horas": "Autonomía", "hours": "Battery life"}


def _spec_values(text: str) -> list[tuple[str, str, int]]:
    """(categoría, valor con unidad, posición) de cada dato técnico: «4.000 mAh», «120 Hz», «6,1 Zoll»…"""
    out = []
    for m in re.finditer(r"(\d[\d.,]*)\s*(mAh|Hz|Zoll|\"|GB|TB|MP|Megapixel|Gramm|g|Watt|W|Nits|Stunden|horas|hours|pulgadas|inch|Megabit|Gigabit|Mbit/s|Gbit/s)(?![\wäöü])", text):
        cat = _UNITS.get(m.group(2).lower())
        if cat:
            out.append((cat, f"{m.group(1)} {m.group(2)}", m.start()))
    return out


_ORD = r"(erstens|zweitens|drittens|viertens|fünftens|platz \d|nummer \d|tipp \d|primero|segundo|tercero|first|second|third|(?<![\d.,])\d\.(?=\s))"


def _list_items(para: str) -> list[str]:
    """Puntos de una lista: «Erstens… Zweitens…», «Tipp 1… Tipp 2…» o «1. … 2. …»."""
    parts = [x.strip(" .:-") for x in re.split(rf"(?i)\b{_ORD}\s*[:,.]?\s*", para) if x and x.strip(" .:-")]
    marks = re.findall(rf"(?i)\b{_ORD}", para)
    if len(marks) < 2:
        return []
    items = [x for x in parts if not re.fullmatch(_ORD, x, re.I)]
    return items[-len(marks):] if len(items) >= len(marks) else items


def _short(t: str, n: int = 60) -> str:
    t = t.strip().rstrip(".")
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


_LABEL_RE = re.compile(r"(?i)^(?:der |die |das |el |la |lo )?(?:vorher|nachher|früher|heute|vorteil|nachteil|pro|contra|antes|después|"
                       r"ahora|ventaja|desventaja|inconveniente|before|after|now|upside|downside)\s*:\s*")


def _unlabel(t: str) -> str:
    """Quita «Vorher:», «Der Vorteil:»… del principio: ya lo dice el rótulo de la escena."""
    t = _LABEL_RE.sub("", t.strip())
    return t[:1].upper() + t[1:] if t else t


def _count_in(t: str) -> int:
    for w in re.findall(r"[\wäöüÄÖÜ]+", t):
        if w.lower() in _COUNT:
            return _COUNT[w.lower()]
    return 0


def _price_info(full: str, models: list[str]) -> dict:
    """Precios del guion: modelo → (precio, palabra que lo dice) y la diferencia si se menciona."""
    items, diff = [], None
    for s in _sentences(full):
        nums = re.findall(r"(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?)(?=\s*(?:" + _CURRENCY + r")?)", s)
        nums = [n for n in nums if parse_num(n) >= 20 and not re.fullmatch(r"(19|20)\d\d", n)]
        if not nums:
            continue
        if re.search(r"unterschied|differenz|difference|diferencia|weniger|mehr|macht|spar", s, re.I) and items:
            diff = (parse_num(nums[0]), nums[0])
            continue
        if not re.search(_CURRENCY, s, re.I) and not items and not re.search(r"start|kost|preis|price|precio", s, re.I):
            continue
        who = _mentioned(s, models)
        for k, n in enumerate(nums):
            m = who[k] if k < len(who) else (who[-1] if who else "")
            items.append({"nombre": m, "precio": parse_num(n), "en": n})
    if items and diff is None and len(items) >= 2:
        d = abs(items[1]["precio"] - items[0]["precio"])
        diff = (d, "")
    return {"items": items, "diff": diff}


def _auto_scene(tipo: str, para: str, models, here, full, prices, cur, c, feature: str | None = None) -> dict:
    pair = (here or models)[:2]
    devs = [{"nombre": m, "anio": _year(m, full)} for m in pair]
    if tipo == "gancho":
        d = prices.get("diff")
        if d and d[0]:
            return _scene(tipo, para, titulo=f"{fmt_num(d[0])} {cur}", titulo2=_less_word(full), dispositivos=devs)
        q = _sentences(para)[0] if para else ""
        if not devs:  # «Gebrauchtes iPhone kaufen?»: sin modelo concreto, un móvil genérico mejor que el «?»
            g = re.search(r"\b(iPhone|Galaxy|Pixel|Handy|Smartphone|móvil|phone)\b", para, re.I)
            if g:
                devs = [{"nombre": g.group(1) if g.group(1) in ("iPhone", "Galaxy", "Pixel") else "", "anio": ""}]
        return _scene(tipo, para, titulo=_short(q, 64), titulo2="", dispositivos=devs)
    if tipo == "dispositivo":
        m = next((x for x in (here or models) if "SE" in x.split() or re.search(r"\b[5-8]\b", x)), (here or models or [""])[0]) \
            if feature in ("home-taste", "home button", "botón de inicio", "touch id") else (here or models or [""])[0]
        return _scene(tipo, para, titulo="", rotulo=_FEATURES.get(feature or "", m), modelo=m, lado="frente")
    if tipo == "chip":
        mm = re.search(r"\b(A\d{1,2}|M\d|Snapdragon \d+(?: Gen \d)?|Tensor(?: G\d)?)\s?(Bionic|Pro|Max)?", para)
        chip, sub = (mm.group(1), (mm.group(2) or "").upper()) if mm else ("Chip", "")
        same = re.search(r"derselbe|dieselbe|gleich|same|mismo", para, re.I)
        return _scene(tipo, para, titulo="Gleicher Chip?" if same else "Der Chip", dispositivos=devs, chip=chip, chip_sub=sub,
                      pie=(f"Beide mit {chip} {sub.title()}".strip() if len(devs) > 1 else f"{chip} {sub.title()}".strip()),
                      en=chip)
    if tipo == "precios":
        its = []
        for it in prices["items"]:
            if it["en"] in para or (it["nombre"] and it["nombre"].split()[-1] in para):
                its.append({"nombre": it["nombre"], "anio": _year(it["nombre"], full), "precio": it["precio"], "en": it["en"]})
        d = prices.get("diff")
        country = re.search(r"\bin (Deutschland|Österreich|der Schweiz|Spanien|Europa)\b", para)
        start = re.search(r"start", para, re.I)
        return _scene(tipo, para, titulo="Startpreise" if start else "Preise", titulo2=f"in {country.group(1)}" if country else "",
                      items=its, diferencia=(d[0] if d else 0), diferencia_en=(d[1] if d else ""),
                      diferencia_rotulo="PREISUNTERSCHIED", diferencia_pie="zwischen den Startpreisen" if start else "Unterschied",
                      moneda=cur)
    if tipo == "camaras":
        n = _count_in(para) or 1
        m = (here or models or [""])[0]
        word = next((w for w in re.findall(r"[\wäöüÄÖÜ]+", para) if w.lower() in _COUNT), "")
        lenses = []
        low = para.lower()
        for L in _LENSES:
            mm = re.search(rf"(?<![\wäöü]){re.escape(L.lower())}(?![\wäöü])", low)
            if mm and L not in [x for _, x in lenses]:
                lenses.append((mm.start(), L))
        lenses = [L for _, L in sorted(lenses)]
        if not lenses:
            lenses = ["Weitwinkel"]
        return _scene(tipo, para, titulo="Ein Blick auf die", titulo2="Rückseite", modelo=m, camaras=n,
                      valor=f"{n} Rückkamera{'s' if n != 1 else ''}", pie=" · ".join(lenses), en=word, lado="espalda")
    if tipo == "lista":
        items = _list_items(para) or [s for s in _sentences(para)][1:6] or _sentences(para)
        intro = _sentences(para)[0] if not _list_items(para) else re.split(rf"(?i)\b{_ORD}", para)[0].strip()
        return _scene(tipo, para, titulo=_short(intro, 40) if intro else "", titulo2="", items=[_unlabel(_short(x, 70)) for x in items[:5]],
                      orden="normal")
    if tipo == "versus":
        a, b = (here + models + ["", ""])[:2]
        rows: dict[str, dict] = {}
        for sent in _sentences(para):
            who = _mentioned(sent, [a, b])
            vals = _spec_values(sent)
            for k, (cat, val, _) in enumerate(vals):
                r = rows.setdefault(cat, {"etiqueta": cat, "a": "", "b": "", "ganador": "", "en": val.split()[0]})
                m = who[k] if k < len(who) else (who[-1] if who else (a if not r["a"] else b))
                if re.search(r"\b(beide|both|ambos)\b", sent, re.I):
                    r["a"] = r["a"] or val
                    r["b"] = r["b"] or val
                else:
                    r["a" if m == a and not r["a"] else "b"] = val
        for r in rows.values():
            try:
                big = lambda v: 1000 if re.search(r"(?i)\b(gigabit|gbit/s|tb)\b", v) else 1
                va, vb = parse_num(r["a"].split()[0]) * big(r["a"]), parse_num(r["b"].split()[0]) * big(r["b"])
                if va != vb:  # más es mejor, salvo el peso
                    r["ganador"] = ("a" if va > vb else "b") if r["etiqueta"] != "Gewicht" else ("a" if va < vb else "b")
            except (IndexError, ValueError):
                pass
        return _scene(tipo, para, titulo="Im Vergleich", a=a, b=b, a_anio=_year(a, full), b_anio=_year(b, full), filas=list(rows.values())[:5])
    if tipo == "dato":
        m = re.search(r"(\d[\d.,]*)\s*(%|Prozent|Millionen|Milliarden|Million|Billion|millones|Stunden|Jahre|[Mm]al|x)?(?![\wäöü])", para)
        num, unit = (m.group(1), (m.group(2) or "")) if m else ("0", "")
        unit = {"Prozent": "%", "Mal": "×", "mal": "×", "x": "×"}.get(unit, unit)
        rest = _short(para, 80)
        return _scene(tipo, para, titulo="", valor=parse_num(num), decimales=1 if "," in num and "." not in num else 0, unidad=unit,
                      pie=rest, en=num, anillo=unit == "%")
    if tipo == "antesdespues":
        ss = _sentences(para)
        half = max(1, len(ss) // 2)
        left = " ".join(ss[:half]); right = " ".join(ss[half:]) or left
        de = bool(re.search(r"\b(der|die|das|und|früher|vorher)\b", para, re.I))
        es = bool(re.search(r"\b(el|la|antes|después)\b", para, re.I))
        return _scene(tipo, para, titulo="", rotulo_a="Vorher" if de else ("Antes" if es else "Before"),
                      rotulo_b="Nachher" if de else ("Después" if es else "After"), texto_a=_short(_unlabel(left), 80), texto_b=_short(_unlabel(right), 80),
                      en=next((w for w in re.findall(r"[\wäöüÄÖÜ]+", right)[:1]), ""))
    if tipo == "linea":
        evs = []
        for sent in _sentences(para):
            y = re.search(r"\b((?:19|20)\d\d)\b", sent)
            if y:
                evs.append({"anio": y.group(1), "texto": _short(re.sub(rf"\s*\b(im Jahr |in |en |im )?{y.group(1)}\b,?", "", sent), 60), "en": y.group(1)})
        return _scene(tipo, para, titulo="Die Geschichte" if re.search(r"\b(der|die|das)\b", para) else "La historia", eventos=evs[:5])
    if tipo == "proscontras":
        pros, cons = [], []
        for sent in _sentences(para):
            (cons if re.search(r"nachteil|aber|leider|dagegen|schlecht|contra|desventaja|pero|downside|but\b", sent, re.I) else pros).append(_short(_unlabel(sent), 60))
        return _scene(tipo, para, titulo="Pro & Contra", pros=pros[:3], contras=cons[:3], rotulo_pro="Dafür", rotulo_contra="Dagegen")
    if tipo == "encuesta":
        qs = [x for x in _sentences(para) if x.endswith("?")]
        q = next((x for x in qs if re.search(r"\s(oder|o|or)\s", x)), max(qs, key=len) if qs else (_sentences(para)[0] if para else ""))
        opts = re.split(r"\s+(?:oder|o|or)\s+", q.rstrip("?"))
        opts = [_short(re.sub(r"(?i)^.*?\b(eher|lieber|mejor|rather)\b\s*", "", o).strip(" ,"), 30) for o in opts] if len(opts) >= 2 else []
        de = bool(re.search(r"\b(du|ihr|oder)\b", para))
        return _scene(tipo, para, pregunta=_short(q, 90), opciones=opts[:3],
                      llamada="Schreib's in die Kommentare" if de else "Cuéntamelo en los comentarios")
    if tipo == "ficha":
        m = (here or models or [""])[0]
        facts = [s for s in _sentences(para) if re.search(r"\d", s)][:3]
        return _scene(tipo, para, modelo=m, anio=_year(m, full), lineas=facts)
    if tipo == "marca":
        mk = c["marca"]
        pts = list(mk.get("puntos") or []) or [s.rstrip(".") for s in _sentences(para)][:3]
        return _scene(tipo, para, nombre=mk.get("nombre") or "", claim=mk.get("claim") or "", puntos=pts,
                      dato=mk.get("dato") or "", dato_pie=mk.get("dato_pie") or "", boton=mk.get("boton") or "")
    if tipo == "cierre":
        mk = c["marca"]
        return _scene(tipo, para, logo=bool(mk.get("nombre")), url=mk.get("url") or "", zoom=True, objeto_pos="mano")
    # imagen / genérica
    s0 = _sentences(para)[0] if para else ""
    return _scene("imagen", para, titulo=s0[:48], busqueda=" ".join(pair) or s0[:40])


def _less_word(full: str) -> str:
    if re.search(r"\b(der|die|das|und|ist|nicht|mit)\b", full):
        return "weniger?"
    if re.search(r"\b(el|la|los|con|que|es)\b", full):
        return "menos?"
    return "less?"


def split_header(text: str) -> tuple[dict, str]:
    """Cabecera opcional del GPT (TITLE:, TAGS:, DESCRIPTION:, SCRIPT:) y el texto que se narra."""
    head: dict = {}
    t = text.replace("\r\n", "\n")
    m = re.search(r"^\s*\**SCRIPT\**\s*:\s*$", t, re.M | re.I)
    top, body = (t[:m.start()], t[m.end():]) if m else ("", t)
    if not m:  # sin SCRIPT:, solo se quitan las líneas de cabecera sueltas
        keep = []
        for line in t.split("\n"):
            mm = re.match(r"^\s*\**(TITLE|TAGS|DESCRIPTION)\**\s*:\s*(.*)$", line, re.I)
            if mm:
                head[mm.group(1).lower()] = mm.group(2).strip()
            else:
                keep.append(line)
        body = "\n".join(keep)
    else:
        cur = None
        for line in top.split("\n"):
            mm = re.match(r"^\s*\**(TITLE|TAGS|DESCRIPTION|THUMBNAIL_TEXT|FORMAT)\**\s*:\s*(.*)$", line, re.I)
            if mm:
                cur = mm.group(1).lower()
                head[cur] = mm.group(2).strip()
            elif cur == "description" and line.strip():
                head[cur] = (head[cur] + "\n" + line.strip()).strip()
    return head, body.strip()


def new_doc(ch, text: str) -> dict:
    c = cfg(ch)
    head, body = split_header(text)
    doc = {"version": 1, "tema": c.get("tema") or "lila", "escenas": parse_scenes(body, ch),
           "audio": {"musica": "", "volumen": float(c.get("volumen_musica") or 0.12), "salida": "mezcla"},
           "subtitulos": bool(c.get("subtitulos", True))}
    if head.get("title"):
        doc["titulo"] = head["title"]
    if head.get("tags"):
        doc["tags"] = [x.strip() for x in head["tags"].split(",") if x.strip()]
    if head.get("description"):
        doc["descripcion"] = head["description"]
    return doc


def load_doc(folder: Path) -> dict:
    f = folder / "escenas.json"
    if not f.exists():
        raise missing_file(f, "montaje por escenas")
    return json.loads(f.read_text(encoding="utf-8"))


def save_doc(folder: Path, doc: dict) -> None:
    for i, s in enumerate(doc.get("escenas") or []):
        if not s.get("id"):
            s["id"] = _new_id(i, f"{time.time()}{i}")
        s.setdefault("datos", {})
        s.setdefault("visual", [])
    tmp = folder / "escenas.json.tmp"
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(folder / "escenas.json")


# --- recursos dibujados: teléfonos, chip ----------------------------------------------------------------------------
def _features(model: str) -> dict:
    toks = model.split()
    home = bool(toks) and toks[0] == "iPhone" and ("SE" in toks or any(t in ("6", "7", "8", "6s") for t in toks))
    pro = "Pro" in toks
    cams = 3 if (pro or "Ultra" in toks) else (1 if home or "XR" in toks else 2)
    body = (78, 90, 84) if pro else (88, 90, 98)
    return {"home": home, "cams": cams, "body": body}


def _round_mask(size, r) -> Image.Image:
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), r, fill=255)
    return m


def _vgrad(size, top, bottom) -> Image.Image:
    w, h = size
    col = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        col.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return col.resize((w, h))


def _screen(size) -> Image.Image:
    """Pantalla de colores (morado, rosa, naranja, azul) como fondo de pantalla genérico."""
    w, h = size
    small = Image.new("RGB", (8, 14))
    cols = [(232, 72, 130), (120, 70, 220), (40, 140, 230), (255, 140, 60), (90, 40, 180), (30, 200, 200)]
    for y in range(14):
        for x in range(8):
            a = math.sin(x * 0.9 + y * 0.5) * 0.5 + 0.5
            b = math.cos(y * 0.6 - x * 0.4) * 0.5 + 0.5
            c1, c2 = cols[(x + y) // 4 % len(cols)], cols[(x * 2 + y) // 5 % len(cols)]
            small.putpixel((x, y), tuple(int(c1[i] * a + c2[i] * (1 - a) * b + 20) for i in range(3)))
    return small.resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(w * 0.06))


def phone_sprite(model: str, side: str = "frente", width: int = 360, cams: int | None = None) -> Image.Image:
    """Ilustración de un móvil (no es una foto del modelo): frente con pantalla o espalda con sus cámaras."""
    f = _features(model)
    if cams:
        f["cams"] = int(cams)
    w = width
    h = int(w * (2.05 if not f["home"] else 2.0))
    r = int(w * (0.13 if f["home"] else 0.16))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if side == "frente":
        d.rounded_rectangle((0, 0, w - 1, h - 1), r, fill=(18, 18, 24, 255), outline=(150, 150, 165, 255), width=max(2, w // 90))
        if f["home"]:
            top, bot, sx = int(h * 0.12), int(h * 0.12), int(w * 0.055)
            scr = (sx, top, w - sx, h - bot)
            d.rounded_rectangle((w * 0.38, top * 0.45, w * 0.62, top * 0.45 + w * 0.025), w * 0.012, fill=(60, 60, 70, 255))
            cx, cy, rr = w / 2, h - bot / 2, bot * 0.3
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(205, 160, 90, 255), width=max(3, w // 70))
        else:
            sx = int(w * 0.04)
            scr = (sx, sx, w - sx, h - sx)
        sw, sh = scr[2] - scr[0], scr[3] - scr[1]
        screen = _screen((sw, sh))
        rad = 4 if f["home"] else int(r * 0.85)
        img.paste(screen, (scr[0], scr[1]), _round_mask((sw, sh), rad))
        if not f["home"]:
            nw, nh = int(w * 0.46), int(w * 0.075)
            d.rounded_rectangle(((w - nw) / 2, scr[1] - 2, (w + nw) / 2, scr[1] + nh), nh * 0.45, fill=(18, 18, 24, 255))
        # brillo diagonal
        gl = Image.new("L", (w, h), 0)
        ImageDraw.Draw(gl).polygon([(0, 0), (w * 0.55, 0), (0, h * 0.45)], fill=38)
        img.alpha_composite(Image.merge("RGBA", (*Image.new("RGB", (w, h), (255, 255, 255)).split(), ImageChops.multiply(gl, img.getchannel("A")))))
        return img
    # espalda
    base = _vgrad((w, h), tuple(min(255, c + 40) for c in f["body"]), tuple(max(0, c - 25) for c in f["body"]))
    img.paste(base, (0, 0), _round_mask((w, h), r))
    d.rounded_rectangle((0, 0, w - 1, h - 1), r, outline=(200, 205, 215, 255), width=max(2, w // 80))

    def lens(cx, cy, rr):
        d.ellipse((cx - rr * 1.18, cy - rr * 1.18, cx + rr * 1.18, cy + rr * 1.18), fill=(40, 44, 50, 255))
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(12, 14, 22, 255), outline=(110, 115, 125, 255), width=max(2, int(rr * 0.12)))
        d.ellipse((cx - rr * 0.55, cy - rr * 0.55, cx + rr * 0.55, cy + rr * 0.55), fill=(20, 30, 60, 255))
        d.ellipse((cx - rr * 0.35, cy - rr * 0.45, cx - rr * 0.05, cy - rr * 0.15), fill=(120, 150, 230, 200))

    if f["cams"] == 1:
        lens(w * 0.2, w * 0.2, w * 0.085)
        fr = w * 0.035
        d.ellipse((w * 0.33 - fr, w * 0.2 - fr, w * 0.33 + fr, w * 0.2 + fr), fill=(250, 248, 235, 255))
    else:
        bw = w * (0.5 if f["cams"] >= 3 else 0.36)
        x0, y0 = w * 0.06, w * 0.06
        d.rounded_rectangle((x0, y0, x0 + bw, y0 + bw), bw * 0.24, fill=tuple(min(255, c + 25) for c in f["body"]) + (255,),
                            outline=(170, 178, 185, 255), width=max(2, w // 120))
        rr = bw * 0.17
        pos = [(0.3, 0.28), (0.3, 0.72), (0.72, 0.5)] if f["cams"] >= 3 else [(0.3, 0.3), (0.3, 0.72)]
        for px, py in pos[:f["cams"]]:
            lens(x0 + bw * px, y0 + bw * py, rr)
        fr = bw * 0.07
        d.ellipse((x0 + bw * 0.72 - fr, y0 + bw * 0.2 - fr, x0 + bw * 0.72 + fr, y0 + bw * 0.2 + fr), fill=(250, 248, 235, 255))
    # logo discreto
    lw = w * 0.13
    d.ellipse((w / 2 - lw / 2, h * 0.45 - lw / 2, w / 2 + lw / 2, h * 0.45 + lw / 2), fill=tuple(min(255, c + 18) for c in f["body"]) + (255,))
    return img


def camera_point(model: str, cams: int | None = None) -> tuple[float, float]:
    """Dónde están las cámaras en la espalda (fracción del ancho y del alto), para el zoom."""
    f = _features(model)
    n = int(cams or f["cams"])
    if n == 1:
        return 0.22, 0.1
    return 0.3, 0.15


def chip_sprite(label: str, sub: str, size: int, th: dict) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = size * 0.14
    pins = 9
    for i in range(pins):
        t = pad + (size - 2 * pad) * (i + 0.5) / pins
        for (x0, y0, x1, y1) in ((t - 4, 0, t + 4, pad), (t - 4, size - pad, t + 4, size), (0, t - 4, pad, t + 4), (size - pad, t - 4, size, t + 4)):
            d.rounded_rectangle((x0, y0 + 6 if y0 == 0 else y0, x1, y1 - 6 if y1 == size else y1), 3, fill=rgba(th["soft"], 255))
    d.rounded_rectangle((pad, pad, size - pad, size - pad), size * 0.06, fill=(30, 20, 54, 255), outline=rgba(th["soft"]), width=max(3, size // 60))
    d.rounded_rectangle((pad * 1.35, pad * 1.35, size - pad * 1.35, size - pad * 1.35), size * 0.04, outline=(90, 70, 150, 255), width=2)
    f1 = fit_font(label, size * 0.6, int(size * 0.2), 800)
    f2 = font(int(size * 0.07), 700)
    cy = size / 2 - (size * 0.05 if sub else 0)
    d.text((size / 2, cy), label, font=f1, fill=(255, 255, 255, 255), anchor="mm")
    if sub:
        d.text((size / 2, cy + size * 0.15), sub, font=f2, fill=rgba(th["soft"]), anchor="mm")
    return img


def shadow_of(sprite: Image.Image, blur: int = 24, alpha: float = 0.55, grow: int = 30) -> Image.Image:
    w, h = sprite.size
    sh = Image.new("RGBA", (w + grow * 2, h + grow * 2), (0, 0, 0, 0))
    a = Image.new("L", sh.size, 0)
    a.paste(sprite.getchannel("A"), (grow, grow))
    a = a.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: int(v * alpha))
    sh.putalpha(a)
    return sh


# --- imágenes del proyecto ----------------------------------------------------------------------------------------
def visual_path(folder: Path, scene: dict, k: int = 0) -> Path | None:
    vis = scene.get("visual") or []
    if len(vis) <= k or not vis[k].get("archivo"):
        return None
    return folder / "recursos" / vis[k]["archivo"]


def library_match(ch, name: str) -> Path | None:
    """Imagen del modelo en imagenes_locales del canal: «iphone-11-pro-espalda.png» para «iPhone 11 Pro» (espalda)."""
    if not ch or not name:
        return None
    d = ch.local_dir
    if not d.is_dir():
        return None
    key = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    best = None
    for p in d.glob("**/*"):
        if p.suffix.lower() not in IMG_EXT:
            continue
        stem = re.sub(r"[^a-z0-9]+", "-", p.stem.lower())
        if stem == key or stem.startswith(key + "-"):
            rest = stem[len(key):]
            # «iphone-11» no debe coger «iphone-11-pro»
            if rest and not re.match(r"-(frente|front|vorne|espalda|back|hinten|ruckseite|r-ckseite|\d+)", rest):
                continue
            best = best or p
    return best


def model_image(ch, folder: Path, scene: dict, model: str, side: str, k: int = 0) -> Path | None:
    own = visual_path(folder, scene, k)
    if own:
        return own
    if not ch:
        return None
    if side == "espalda":
        for suf in ("espalda", "back", "ruckseite", "hinten"):
            p = library_match(ch, f"{model} {suf}")
            if p:
                return p
        return None
    for suf in ("frente", "front", "vorne"):
        p = library_match(ch, f"{model} {suf}")
        if p:
            return p
    return library_match(ch, model)


def fit_sprite(path: Path, box: tuple[int, int], rounded: int = 36) -> Image.Image:
    """Imagen subida: si es PNG transparente se usa tal cual; si es una foto, en una tarjeta con esquinas redondeadas."""
    img = open_image(path)
    has_alpha = img.getchannel("A").getextrema()[0] < 250
    s = min(box[0] / img.width, box[1] / img.height)
    img = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.LANCZOS)
    if not has_alpha:
        img.putalpha(_round_mask(img.size, rounded))
    return img


# --- motor de dibujo ------------------------------------------------------------------------------------------------
class Ctx:
    """Lo que necesita el dibujo de una escena: tema, cabecera, avatar y tiempos de las palabras."""

    def __init__(self, ch, folder: Path, doc: dict) -> None:
        self.ch, self.folder, self.doc = ch, folder, doc
        c = cfg(ch) if ch else DEFAULT_CFG
        self.cfg = c
        self.th = THEMES.get(doc.get("tema") or c.get("tema") or "lila", THEMES["lila"])
        self.header = (c.get("cabecera") or (ch.name if ch else "")).upper()
        self.title = doc.get("titulo") or ""
        self.subs = bool(doc.get("subtitulos", True))
        self._bg = None
        self._avatar = None

    def background(self) -> Image.Image:
        if self._bg is None:
            th = self.th
            bg = _vgrad((W, H), th["bg_top"], th["bg_bottom"]).convert("RGBA")
            glow = Image.new("L", (W, H), 0)
            ImageDraw.Draw(glow).ellipse((-200, 500, W + 200, 1500), fill=110)
            glow = glow.filter(ImageFilter.GaussianBlur(220))
            bg.paste(Image.new("RGBA", (W, H), rgba(th["glow"])), (0, 0), glow)
            self._bg = bg
        return self._bg

    def avatar(self, size: int = 64) -> Image.Image | None:
        if self._avatar is None:
            from . import recursos
            src = None
            if self.ch:
                src = recursos.file(self.ch, "avatar") or recursos.file(self.ch, "presentador")
            if not src:
                self._avatar = False
                return None
            img = ImageOps.fit(open_image(src), (size, size), Image.LANCZOS)
            m = Image.new("L", (size * 4, size * 4), 0)
            ImageDraw.Draw(m).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
            img.putalpha(ImageChops.multiply(img.getchannel("A"), m.resize((size, size), Image.LANCZOS)))
            self._avatar = img
        return self._avatar or None


def draw_header(fr: Image.Image, ctx: Ctx, sub: str) -> None:
    d = ImageDraw.Draw(fr)
    th = ctx.th
    x = 60
    av = ctx.avatar(72)
    if av:
        d.ellipse((x - 4, 56, x + 76, 136), fill=(255, 255, 255, 255))
        fr.alpha_composite(av, (x, 60))
        x += 96
    d.text((x, 76), ctx.header[:34], font=font(28, 800), fill=rgba(th["text"]))
    if sub:
        d.text((x, 112), sub[:60], font=font(20, 500), fill=rgba(th["muted"]))
    for k in range(3):
        d.rounded_rectangle((W - 112 + (k % 2) * 12, 82 + k * 12, W - 60, 86 + k * 12), 2, fill=rgba(th["accent"]))


def draw_progress(fr: Image.Image, ctx: Ctx, frac: float) -> None:
    d = ImageDraw.Draw(fr)
    x0, x1, y = 70, W - 70, 1786
    d.rounded_rectangle((x0, y, x1, y + 7), 4, fill=rgba(ctx.th["track"]))
    d.rounded_rectangle((x0, y, x0 + max(10, (x1 - x0) * _clamp(frac)), y + 7), 4, fill=rgba(ctx.th["accent"]))


def draw_title(fr: Image.Image, ctx: Ctx, l1: str, l2: str, a: float, y: int = 250, big: bool = False) -> None:
    """Título de dos líneas centrado; la segunda en color suave (o la primera en acento si big)."""
    if not (l1 or l2) or a <= 0:
        return
    th = ctx.th
    layer = Image.new("RGBA", (W, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    if big and text_w(l1, font(110, 800)) > W - 140:  # pregunta larga: en varias líneas
        f1 = font(84, 800)
        rows = wrap(l1, f1, W - 160)[:3]
        y0 = 150 - (len(rows) - 1) * 50
        for k, row in enumerate(rows):
            d.text((W / 2, y0 + k * 100), row, font=f1, fill=rgba(th["accent"] if k == 0 else th["text"]), anchor="mm")
        if l2:
            d.text((W / 2, y0 + len(rows) * 100 + 10), l2, font=fit_font(l2, W - 140, 72, 800), fill=rgba(th["soft"]), anchor="mm")
    elif big:
        f1 = fit_font(l1, W - 140, 170, 800)
        f2 = fit_font(l2, W - 140, 92, 800)
        d.text((W / 2, 110), l1, font=f1, fill=rgba(th["accent"]), anchor="mm")
        if l2:
            d.text((W / 2, 255), l2, font=f2, fill=rgba(th["text"]), anchor="mm")
    else:
        f1 = fit_font(l1, W - 140, 78, 800)
        f2 = fit_font(l2, W - 140, 78, 800)
        d.text((W / 2, 80), l1, font=f1, fill=rgba(th["text"]), anchor="mm")
        if l2:
            d.text((W / 2, 172), l2, font=f2, fill=rgba(th["soft"]), anchor="mm")
    _paste(fr, layer, (0, y - 80 + int((1 - ease_out(a)) * 40)), a)


def _paste(fr: Image.Image, sprite: Image.Image, xy: tuple[int, int], alpha: float = 1.0) -> None:
    if alpha <= 0:
        return
    if alpha < 0.999:
        sprite = sprite.copy()
        sprite.putalpha(sprite.getchannel("A").point(lambda v, a=alpha: int(v * a)))
    fr.alpha_composite(sprite, (int(xy[0]), int(xy[1]))) if 0 <= xy[0] and 0 <= xy[1] and xy[0] + sprite.width <= fr.width \
        and xy[1] + sprite.height <= fr.height else _paste_clip(fr, sprite, xy)


def _paste_clip(fr: Image.Image, sprite: Image.Image, xy) -> None:
    x, y = int(xy[0]), int(xy[1])
    l, t = max(0, -x), max(0, -y)
    r, b = min(sprite.width, fr.width - x), min(sprite.height, fr.height - y)
    if r <= l or b <= t:
        return
    fr.alpha_composite(sprite.crop((l, t, r, b)), (x + l, y + t))


_shadows: dict[int, tuple[Image.Image, Image.Image]] = {}


def _xform(img: Image.Image, scale: float, rot: float) -> Image.Image:
    if abs(scale - 1) > 0.002:
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.BICUBIC)
    if abs(rot) > 0.05:
        img = img.rotate(rot, resample=Image.BICUBIC, expand=True)
    return img


def _affine(fr: Image.Image, img: Image.Image, cx: float, cy: float, scale: float, rot: float, alpha: float,
            clip_y: tuple[int, int] | None = None) -> None:
    """Escala y gira `img` alrededor de su centro y la pega centrada en (cx, cy) en una sola transformación,
    calculando solo la parte que cae dentro del fotograma (mucho más rápido que resize + rotate de la imagen entera)."""
    w, h = img.size
    th = math.radians(rot)
    co, si = math.cos(th), math.sin(th)
    hw, hh = w * scale / 2, h * scale / 2
    ex = abs(hw * co) + abs(hh * si)
    ey = abs(hw * si) + abs(hh * co)
    y_lo, y_hi = (clip_y if clip_y else (0, fr.height))
    x0, y0 = max(0, int(cx - ex) - 1), max(y_lo, int(cy - ey) - 1)
    x1, y1 = min(fr.width, int(cx + ex) + 2), min(y_hi, int(cy + ey) + 2)
    if x1 <= x0 or y1 <= y0 or alpha <= 0:
        return
    # píxel de salida (x, y) → punto de la imagen original
    a_, b_ = co / scale, -si / scale
    d_, e_ = si / scale, co / scale
    dx0, dy0 = x0 - cx, y0 - cy
    c_ = a_ * dx0 + b_ * dy0 + w / 2
    f_ = d_ * dx0 + e_ * dy0 + h / 2
    out = img.transform((x1 - x0, y1 - y0), Image.AFFINE, (a_, b_, c_, d_, e_, f_), resample=Image.BILINEAR)
    _paste(fr, out, (x0, y0), alpha)


def place(fr, sprite, cx, cy, a=1.0, scale=1.0, rot=0.0, shadow=None, clip_y: tuple[int, int] | None = None) -> None:
    """Pega un elemento centrado en (cx, cy) con opacidad, escala, giro y sombra (la sombra se calcula una vez)."""
    if a <= 0:
        return
    if shadow:
        key = id(sprite)
        if key not in _shadows or _shadows[key][0] is not sprite:
            if len(_shadows) > 64:
                _shadows.clear()
            _shadows[key] = (sprite, shadow_of(sprite, blur=26, alpha=0.6))
        _affine(fr, _shadows[key][1], cx + 10, cy + 28, scale, rot, a, clip_y)
    if abs(scale - 1) < 0.002 and abs(rot) < 0.05 and not clip_y:
        _paste(fr, sprite, (cx - sprite.width / 2, cy - sprite.height / 2), a)
        return
    _affine(fr, sprite, cx, cy, scale, rot, a, clip_y)


def _clip_y(img: Image.Image, top: float, rng: tuple[int, int]) -> tuple[Image.Image, float]:
    """Recorta lo que queda fuera de la franja vertical rng (con un borde suave)."""
    y0, y1 = rng
    a, b = max(0, int(y0 - top)), min(img.height, int(y1 - top))
    if b <= a:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0)), top
    img = img.crop((0, a, img.width, b))
    return img, top + a


def card(size, th, radius=30, fill=None, line=None) -> Image.Image:
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius, fill=rgba(fill or th["card"], 235),
                                          outline=rgba(line or th["card_line"]), width=2)
    return img


def ring(fr, cx, cy, r, th, t, a=1.0):
    """Arco fino que gira detrás del objeto (como en la referencia)."""
    lay = Image.new("RGBA", (int(r * 2 + 8), int(r * 2 + 8)), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    start = (t * 40) % 360
    d.arc((4, 4, r * 2 + 4, r * 2 + 4), start, start + 250, fill=rgba(th["soft"], 150), width=3)
    _paste(fr, lay, (cx - r - 4, cy - r - 4), a)


def word_time(words, key: str, default: float, after: float = 0.0) -> float:
    """Momento en que la voz dice `key` (o la primera palabra que la contiene)."""
    if not key:
        return default
    k = re.sub(r"[^\wäöüß.,]", "", key.lower()).strip(".,")
    for w, a, _ in words:
        ww = re.sub(r"[^\wäöüß.,]", "", w.lower()).strip(".,")
        if a >= after - 0.01 and ww and (ww == k or (len(k) > 2 and k in ww)):
            return a
    return default


class Scene:
    """Dibuja los fotogramas de una escena. Lo pesado (fotos, teléfonos, tarjetas) se prepara una vez."""

    def __init__(self, ctx: Ctx, scene: dict, dur: float, words: list, t0: float, total: float) -> None:
        self.ctx, self.s, self.dur, self.words, self.t0, self.total = ctx, scene, dur, words, t0, total
        self.d = dict(scene.get("datos") or {})
        self.th = ctx.th
        self.cache: dict = {}
        self.caps = timing.chunks(words, max_words=4, max_chars=26, hold=0.25) if words and ctx.subs else []
        getattr(self, "prep_" + scene.get("tipo", "imagen"), self.prep_imagen)()

    # --- utilidades por escena
    def device(self, model: str, side: str, width: int, k: int = 0, cams=None) -> Image.Image:
        p = model_image(self.ctx.ch, self.ctx.folder, self.s, model, side, k)
        if p:
            return fit_sprite(p, (width, int(width * 2.1)))
        return phone_sprite(model, side, width, cams)

    def label(self, text: str, size: int = 30, weight: int = 700, color=None) -> Image.Image:
        f = font(size, weight)
        w = int(text_w(text, f)) + 8
        img = Image.new("RGBA", (max(8, w), size + 14), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((4, 2), text, font=f, fill=rgba(color or self.th["text"]))
        return img

    def appear(self, t, start, dur=0.45):
        return ease_out((t - start) / dur)

    # --- preparación según el tipo
    def prep_gancho(self):
        devs = self.d["dispositivos"] = [x for x in (self.d.get("dispositivos") or []) if x and x.get("nombre")]
        self.cache["devs"] = [self.device(x.get("nombre", ""), "frente", 360, k) for k, x in enumerate(devs[:2])]
        p = visual_path(self.ctx.folder, self.s)
        self.cache["img"] = fit_sprite(p, (W - 160, 900), 40) if (p and not devs and p.suffix.lower() in IMG_EXT) else None

    def prep_dispositivo(self):
        side = self.d.get("lado") or "frente"
        self.cache["dev"] = self.device(self.d.get("modelo", ""), side, 470)

    def prep_chip(self):
        devs = self.d["dispositivos"] = [x for x in (self.d.get("dispositivos") or []) if x and x.get("nombre")]
        self.cache["devs"] = [self.device(x.get("nombre", ""), "frente", 230, k) for k, x in enumerate(devs[:2])]
        self.cache["chip"] = chip_sprite(self.d.get("chip") or "Chip", self.d.get("chip_sub") or "", 300, self.th)

    def prep_precios(self):
        pass

    def _prep_image(self, k=0, box=(W - 160, 900)):
        p = visual_path(self.ctx.folder, self.s, k)
        return fit_sprite(p, box, 36) if (p and p.suffix.lower() in IMG_EXT) else None

    def prep_lista(self):
        pass

    def prep_versus(self):
        self.cache["a"] = self.device(self.d.get("a", ""), "frente", 170, 0) if self.d.get("a") else None
        self.cache["b"] = self.device(self.d.get("b", ""), "frente", 170, 1) if self.d.get("b") else None

    def prep_dato(self):
        self.cache["img"] = self._prep_image(0, (520, 420))

    def prep_antesdespues(self):
        self.cache["ia"] = self._prep_image(0, (W - 140, 980))
        self.cache["ib"] = self._prep_image(1, (W - 140, 980))

    def prep_linea(self):
        pass

    def prep_proscontras(self):
        pass

    def prep_encuesta(self):
        self.cache["img"] = self._prep_image(0, (600, 420))

    def prep_camaras(self):
        m = self.d.get("modelo", "")
        self.cache["dev"] = self.device(m, "espalda", 620, cams=self.d.get("camaras"))
        own = model_image(self.ctx.ch, self.ctx.folder, self.s, m, "espalda")
        self.cache["focus"] = (float(self.d.get("zoom_x", 0.3)), float(self.d.get("zoom_y", 0.2))) if own \
            else camera_point(m, self.d.get("camaras"))

    def prep_ficha(self):
        m = self.d.get("modelo", "")
        self.cache["dev"] = self.device(m, "frente", 300)

    def prep_imagen(self):
        p = visual_path(self.ctx.folder, self.s)
        self.cache["video"] = None
        self.cache["img"] = None
        if p and p.suffix.lower() in VID_EXT:
            self.cache["video"] = VideoFrames(p, (W - 120, 1060), self.dur)
        elif p:
            self.cache["img"] = fit_sprite(p, (W - 120, 1060), 40)

    def prep_marca(self):
        from . import recursos
        lg = recursos.file(self.ctx.ch, "logo") if self.ctx.ch else None
        own = visual_path(self.ctx.folder, self.s)
        src = own or lg
        self.cache["logo"] = fit_sprite(src, (200, 200), 40) if src else None

    def prep_cierre(self):
        from . import recursos
        own = visual_path(self.ctx.folder, self.s)
        src = own or (recursos.file(self.ctx.ch, "presentador") if self.ctx.ch else None)
        self.cache["pose"] = None
        if src:
            img = open_image(src)
            self.cache["transp"] = img.getchannel("A").getextrema()[0] < 250
            box = (900, 1080) if not self.cache["transp"] else (860, 1060)
            s = max(box[0] / img.width, box[1] / img.height) if not self.cache["transp"] else min(box[0] / img.width, box[1] / img.height)
            big = img.resize((int(img.width * s * 1.25), int(img.height * s * 1.25)), Image.LANCZOS)
            self.cache["pose"], self.cache["box"] = big, box
        obj = visual_path(self.ctx.folder, self.s, 1)
        self.cache["obj"] = fit_sprite(obj, (300, 420), 24) if obj else None
        lg = recursos.file(self.ctx.ch, "logo") if self.ctx.ch else None
        self.cache["logo"] = fit_sprite(lg, (120, 120), 24) if (lg and self.d.get("logo")) else None

    # --- fotograma
    def frame(self, t: float) -> Image.Image:
        fr = self.ctx.background().copy()
        tipo = self.s.get("tipo", "imagen")
        getattr(self, "draw_" + tipo, self.draw_imagen)(fr, t)
        draw_header(fr, self.ctx, self.ctx.title)
        if self.caps:
            self.draw_caption(fr, t)
        draw_progress(fr, self.ctx, (self.t0 + t) / max(0.1, self.total))
        return fr

    def draw_caption(self, fr, t):
        for a, b, grp in self.caps:
            if a <= t < b:
                break
        else:
            return
        th = self.th
        f = font(50, 800)
        words = [w for w, _, _ in grp]
        active = max([i for i, (_, wa, _) in enumerate(grp) if wa <= t] or [0])
        widths = [text_w(w, f) for w in words]
        gap = text_w(" ", f)
        total = sum(widths) + gap * (len(words) - 1)
        if total > W - 120:
            f = font(int(50 * (W - 120) / total), 800)
            widths = [text_w(w, f) for w in words]
            gap = text_w(" ", f)
            total = sum(widths) + gap * (len(words) - 1)
        lay = Image.new("RGBA", (W, 120), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        x = (W - total) / 2
        for i, w in enumerate(words):
            d.text((x, 60), w, font=f, fill=rgba(th["accent"] if i == active else th["text"]), anchor="lm",
                   stroke_width=5, stroke_fill=(16, 8, 30, 255))
            x += widths[i] + gap
        _paste(fr, lay, (0, 1616), 1.0)

    def draw_gancho(self, fr, t):
        a = self.appear(t, 0.0)
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), a, y=260, big=True)
        devs = self.cache["devs"]
        devs_d = self.d.get("dispositivos") or []
        ring(fr, W / 2, 1060, 330, self.th, t, self.appear(t, 0.3, 0.6) * 0.8)
        if len(devs) == 2:
            for k, sp in enumerate(devs):
                e = ease_back((t - 0.15 - k * 0.15) / 0.55)
                cx = W / 2 + (-185 if k == 0 else 185) + (1 - e) * (-260 if k == 0 else 260)
                rot = (8 if k == 0 else -8) * e + math.sin(t * 1.4 + k) * 1.2
                place(fr, sp, cx, 1030 + math.sin(t * 1.6 + k * 2) * 8, _clamp(e * 2), 1.0, rot, shadow=True)
                info = devs_d[k]
                lab = self.label(info.get("nombre", ""), 32, 700)
                place(fr, lab, cx, 1470, self.appear(t, 0.5 + k * 0.1))
                if info.get("anio"):
                    place(fr, self.label(str(info["anio"]), 24, 500, self.th["muted"]), cx, 1515, self.appear(t, 0.6 + k * 0.1))
        elif devs:
            e = ease_back(t / 0.6)
            place(fr, devs[0], W / 2, 1030, _clamp(e * 2), 0.9 + 0.1 * e, 0, shadow=True)
        elif self.cache.get("img") is not None:
            e = ease_back(t / 0.6)
            place(fr, self.cache["img"], W / 2, 1040, _clamp(e * 2), (0.92 + 0.08 * e) * (1 + 0.05 * ease_io(t / max(1, self.dur))), shadow=True)
        else:
            self.big_mark(fr, t, "?")

    def big_mark(self, fr, t, mark):
        """Signo grande con halo (cuando la escena no tiene imagen)."""
        th = self.th
        e = ease_back((t - 0.15) / 0.6)
        pulse = 1 + 0.03 * math.sin(t * 3)
        glow = Image.new("RGBA", (700, 700), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((120, 120, 580, 580), fill=rgba(th["glow"], 170))
        place(fr, glow.filter(ImageFilter.GaussianBlur(70)), W / 2, 1000, _clamp(e * 2))
        disc = Image.new("RGBA", (420, 420), (0, 0, 0, 0))
        dd = ImageDraw.Draw(disc)
        dd.ellipse((4, 4, 416, 416), fill=rgba(th["card"]), outline=rgba(th["accent"]), width=8)
        dd.text((210, 214), mark, font=font(240, 800), fill=rgba(th["accent"]), anchor="mm")
        place(fr, disc, W / 2, 1000, _clamp(e * 2), (0.7 + 0.3 * e) * pulse)
        ring(fr, W / 2, 1000, 300, th, t, self.appear(t, 0.3) * 0.8)

    def draw_dispositivo(self, fr, t):
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), self.appear(t, 0), y=250)
        e = ease_back(t / 0.55)
        zoom = 1.0 + 0.06 * ease_io(t / max(1, self.dur))
        ring(fr, W / 2, 960, 380, self.th, t, self.appear(t, 0.2) * 0.8)
        place(fr, self.cache["dev"], W / 2, 960 + (1 - e) * 120, _clamp(e * 2), zoom, -3 * (1 - e), shadow=True)
        rot = self.d.get("rotulo") or ""
        if rot:
            place(fr, self.label(rot, 40, 800), W / 2, 1520, self.appear(t, 0.5))

    def draw_chip(self, fr, t):
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), self.appear(t, 0), y=250)
        devs = self.cache["devs"]
        devs_d = self.d.get("dispositivos") or []
        for k, sp in enumerate(devs):
            cx = W / 2 + ((-230 if k == 0 else 230) if len(devs) == 2 else 0)
            e = ease_back((t - k * 0.12) / 0.5)
            place(fr, sp, cx, 700 + (1 - e) * 80, _clamp(e * 2), 1.0, (6 if k == 0 else -6), shadow=True)
            place(fr, self.label(devs_d[k].get("nombre", ""), 28, 700), cx, 980, self.appear(t, 0.35))
        tc = word_time(self.words, self.d.get("en", ""), min(1.2, self.dur * 0.4))
        e = ease_back((t - tc) / 0.5)
        if t >= tc - 0.05:
            d = ImageDraw.Draw(fr)
            prog = ease_out((t - tc) / 0.6)
            cy = 1230
            for side in (-1, 1):  # pistas del circuito
                for k, dy in enumerate((-60, 0, 60)):
                    x0 = W / 2 + side * 160
                    x1 = x0 + side * (120 + k * 30) * prog
                    d.line((x0, cy + dy, x1, cy + dy), fill=rgba(self.th["soft"], 160), width=3)
                    if prog > 0.95:
                        pulse = 0.5 + 0.5 * math.sin(t * 5 + k)
                        r = 6 + pulse * 2
                        d.ellipse((x1 - r, cy + dy - r, x1 + r, cy + dy + r), fill=rgba(self.th["soft"], 220))
            # líneas desde los teléfonos al chip
            for k in range(len(devs)):
                cx = W / 2 + ((-230 if k == 0 else 230) if len(devs) == 2 else 0)
                d.line((cx, 1010, cx + (W / 2 - cx) * prog, 1010 + 70 * prog), fill=rgba(self.th["soft"], 120), width=3)
            glow = Image.new("RGBA", (420, 420), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse((40, 40, 380, 380), fill=rgba(self.th["glow"], int(140 * _clamp(e))))
            place(fr, glow.filter(ImageFilter.GaussianBlur(50)), W / 2, cy, 1.0)
            place(fr, self.cache["chip"], W / 2, cy, _clamp(e * 2), 0.7 + 0.3 * e)
            pie = self.d.get("pie") or ""
            if pie:
                place(fr, self.label(pie, 36, 800, self.th["accent"]), W / 2, 1460, self.appear(t, tc + 0.3))

    def draw_precios(self, fr, t):
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), self.appear(t, 0), y=250)
        th = self.th
        items = [i for i in (self.d.get("items") or []) if i and (i.get("nombre") or i.get("precio"))]
        cur = self.d.get("moneda") or self.ctx.cfg.get("moneda") or "€"
        mx = max([float(i.get("precio") or 0) for i in items] or [1]) or 1
        y = 470
        last_t = 0.0
        for k, it in enumerate(items[:3]):
            ta = word_time(self.words, str(it.get("en") or ""), 0.25 + k * 1.2, after=last_t)
            ta = max(0.0, ta - 0.25)
            last_t = ta
            a = self.appear(t, ta, 0.4)
            if a <= 0:
                y += 240
                continue
            c = card((W - 140, 210), th)
            d = ImageDraw.Draw(c)
            d.text((36, 30), it.get("nombre", ""), font=font(34, 700), fill=rgba(th["text"]))
            if it.get("anio"):
                d.text((W - 140 - 36, 34), str(it["anio"]), font=font(26, 500), fill=rgba(th["muted"]), anchor="ra")
            col = th["accent"] if k == len(items) - 1 and len(items) > 1 else th["soft"]
            cnt = float(it.get("precio") or 0) * ease_out((t - ta) / 0.8)
            d.text((36, 80), f"ab {fmt_num(cnt)} {cur}", font=font(56, 800), fill=rgba(col))
            d.rounded_rectangle((36, 168, W - 140 - 36, 178), 5, fill=rgba(th["track"]))
            bw = (W - 140 - 72) * float(it.get("precio") or 0) / mx * ease_out((t - ta - 0.15) / 0.8)
            d.rounded_rectangle((36, 168, 36 + max(10, bw), 178), 5, fill=rgba(col))
            _paste(fr, c, (70, y + (1 - a) * 40), a)
            y += 240
        diff = float(self.d.get("diferencia") or 0)
        if diff:
            td = word_time(self.words, str(self.d.get("diferencia_en") or ""), max(last_t + 1.0, self.dur * 0.6), after=last_t)
            td = max(0.0, td - 0.3)
            a = self.appear(t, td, 0.35)
            if a > 0:
                bx = Image.new("RGBA", (W - 140, 300), (0, 0, 0, 0))
                d = ImageDraw.Draw(bx)
                d.rounded_rectangle((0, 0, W - 141, 299), 34, fill=rgba(th["accent"]))
                d.text(((W - 140) / 2, 52), self.d.get("diferencia_rotulo") or "", font=font(26, 800), fill=rgba(th["accent_ink"]), anchor="mm")
                val = diff * ease_out((t - td) / 1.0)
                d.text(((W - 140) / 2, 150), f"{fmt_num(val)} {cur}", font=font(118, 800), fill=rgba(th["accent_ink"]), anchor="mm")
                d.text(((W - 140) / 2, 250), self.d.get("diferencia_pie") or "", font=font(28, 600), fill=rgba(th["accent_ink"]), anchor="mm")
                sc = 0.9 + 0.1 * ease_back((t - td) / 0.45)
                place(fr, bx, W / 2, y + 160, a, sc)

    def draw_camaras(self, fr, t):
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), self.appear(t, 0), y=250)
        th = self.th
        tz = word_time(self.words, self.d.get("en", ""), self.dur * 0.35)
        z = ease_io((t - tz) / 0.9)
        dev = self.cache["dev"]
        fx, fy = self.cache["focus"]
        scale = 0.9 + 0.8 * z
        # el punto de las cámaras viaja hasta el centro del encuadre mientras se acerca
        px, py = (fx - 0.5) * dev.width * scale, (fy - 0.5) * dev.height * scale
        cx = (1 - z) * (W / 2) + z * (W / 2 - px)
        cy = (1 - z) * 1040 + z * (900 - py)
        e = ease_back(t / 0.5)
        ring(fr, W / 2, 1000, 380, th, t, (1 - z) * 0.8 * self.appear(t, 0.2))
        place(fr, dev, cx, cy + (1 - e) * 120, _clamp(e * 2), scale, -10 * (1 - z), shadow=True, clip_y=(470, 1420))
        n = int(self.d.get("camaras") or 1)
        d = ImageDraw.Draw(fr)
        for k in range(n):  # indicadores de cámaras
            a = self.appear(t, tz + 0.2 + k * 0.15, 0.3)
            if a > 0:
                x = W - 110 - (n - 1 - k) * 42
                d.ellipse((x - 15, 520 - 15, x + 15, 520 + 15), outline=rgba(th["accent"], int(255 * a)), width=3)
                d.ellipse((x - 6, 520 - 6, x + 6, 520 + 6), fill=rgba(th["accent"], int(255 * a)))
        c = card((W - 140, 200), th)
        dc = ImageDraw.Draw(c)
        dc.text((34, 26), self.d.get("modelo", ""), font=font(28, 700), fill=rgba(th["text"]))
        av = self.appear(t, tz, 0.35)
        if av > 0:
            dc.text((34, 66), self.d.get("valor", ""), font=font(52, 800), fill=rgba(th["accent"], int(255 * av)))
            dc.text((34, 142), self.d.get("pie", ""), font=font(24, 500), fill=rgba(th["muted"], int(255 * av)))
        _paste(fr, c, (70, 1340), self.appear(t, 0.15))

    def draw_ficha(self, fr, t):
        th = self.th
        e = ease_back(t / 0.5)
        place(fr, self.cache["dev"], W / 2, 690, _clamp(e * 2), 0.82 + 0.08 * e, 4 * (1 - e), shadow=True)
        c = card((W - 140, 520), th)
        d = ImageDraw.Draw(c)
        d.text((40, 36), self.d.get("modelo", ""), font=fit_font(self.d.get("modelo", ""), W - 260, 60, 800), fill=rgba(th["text"]))
        if self.d.get("anio"):
            d.text((40, 112), str(self.d["anio"]), font=font(30, 600), fill=rgba(th["soft"]))
        y = 176
        for k, ln in enumerate((self.d.get("lineas") or [])[:4]):
            a = self.appear(t, 0.4 + k * 0.5, 0.35)
            f = font(32, 600)
            d.ellipse((40, y + 14, 54, y + 28), fill=rgba(th["accent"], int(255 * a)))
            for row in wrap(ln, f, W - 260)[:2]:
                d.text((70, y), row, font=f, fill=rgba(th["text"], int(255 * a)))
                y += 44
            y += 18
        _paste(fr, c, (70, 1030 + (1 - self.appear(t, 0.1)) * 40), self.appear(t, 0.1))

    def draw_imagen(self, fr, t):
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), self.appear(t, 0), y=250)
        img = self.cache.get("img")
        vid = self.cache.get("video")
        if vid:
            img = vid.at(t)
        if img is None:
            if self.d.get("texto_grande") or not self.d.get("titulo"):
                txt = self.d.get("texto_grande") or self.s.get("texto", "")[:80]
                f = font(64, 800)
                y = 760
                for row in wrap(txt, f, W - 160)[:6]:
                    place(fr, self.label(row, 64, 800), W / 2, y, self.appear(t, 0.2))
                    y += 86
            return
        a = self.appear(t, 0.05, 0.4)
        z = 1.0 + 0.08 * ease_io(t / max(1, self.dur))  # zoom lento
        place(fr, img, W / 2, 1010, a, z if not vid else 1.0, shadow=True)
        cr = (self.s.get("visual") or [{}])[0].get("credito") or ""
        if cr:
            place(fr, self.label(cr[:70], 20, 500, self.th["muted"]), W / 2, 1565, a)

    def _times(self, keys: list[str], start: float = 0.3) -> list[float]:
        """Momento de entrada de cada elemento: cuando la voz dice su palabra o, si no, repartidos a lo largo de la escena."""
        n = max(1, len(keys))
        span = max(0.6, self.dur * 0.8 - start)
        out, last = [], 0.0
        for k, key in enumerate(keys):
            default = start + span * k / n
            tk = word_time(self.words, key, default, after=last) if key else default
            tk = max(0.0, min(tk - 0.2, self.dur - 0.6))
            out.append(tk)
            last = tk
        return out

    @staticmethod
    def _first_word(t: str) -> str:
        ws = [w for w in re.findall(r"[\wäöüÄÖÜß]+", t or "") if len(w) > 3]
        return ws[0] if ws else ""

    def draw_lista(self, fr, t):
        th = self.th
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), self.appear(t, 0), y=250)
        items = [x for x in (self.d.get("items") or []) if x][:5]
        if not items:
            return
        times = self._times([self._first_word(x) for x in items])
        n = len(items)
        hcard = min(190, int((1520 - 460) / n) - 20)
        y = 470 + (1060 - n * (hcard + 20)) / 2 * 0.3
        current = max([k for k, tk in enumerate(times) if t >= tk] or [-1])
        top = self.d.get("orden") == "top"
        for k, it in enumerate(items):
            a = self.appear(t, times[k], 0.4)
            if a > 0:
                on = k == current
                c = card((W - 140, hcard), th, 28, line=th["accent"] if on else None)
                d = ImageDraw.Draw(c)
                num = str(n - k) if top else str(k + 1)
                r = min(46, hcard // 2 - 14)
                d.ellipse((30, hcard / 2 - r, 30 + 2 * r, hcard / 2 + r), fill=rgba(th["accent"] if on else th["track"]))
                d.text((30 + r, hcard / 2), num, font=font(int(r * 1.1), 800), fill=rgba(th["accent_ink"] if on else th["text"]), anchor="mm")
                f = font(40 if hcard > 150 else 34, 700)
                rows = wrap(it, f, W - 140 - 70 - 2 * r - 30)[:2]
                ty = hcard / 2 - (len(rows) - 1) * 24
                for row in rows:
                    d.text((60 + 2 * r, ty), row, font=f, fill=rgba(th["text"]), anchor="lm")
                    ty += 48
                _paste(fr, c, (70 + (1 - ease_out((t - times[k]) / 0.4)) * 80, y), a)
            y += hcard + 20

    def draw_versus(self, fr, t):
        th = self.th
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), self.appear(t, 0), y=230)
        cols = (W / 2 - 230, W / 2 + 230)
        for k, key in enumerate(("a", "b")):
            sp = self.cache.get(key)
            e = ease_back((t - k * 0.12) / 0.5)
            if sp is not None:
                place(fr, sp, cols[k], 560, _clamp(e * 2), 1.0, (5 if k == 0 else -5), shadow=True)
            name = self.d.get(key) or ""
            place(fr, self.label(name, 32, 800), cols[k], 760, self.appear(t, 0.2))
            if self.d.get(key + "_anio"):
                place(fr, self.label(str(self.d[key + "_anio"]), 22, 500, th["muted"]), cols[k], 800, self.appear(t, 0.25))
        filas = [r for r in (self.d.get("filas") or []) if r and (r.get("a") or r.get("b"))][:5]
        if not filas:
            return
        times = self._times([str(r.get("en") or "") for r in filas], 0.6)
        y = 850
        hrow = min(132, int(650 / len(filas)) - 12)
        for k, r in enumerate(filas):
            a = self.appear(t, times[k], 0.35)
            if a > 0:
                c = card((W - 140, hrow), th, 24)
                d = ImageDraw.Draw(c)
                d.text(((W - 140) / 2, 26), (r.get("etiqueta") or "").upper(), font=font(22, 800), fill=rgba(th["muted"]), anchor="mm")
                for side, x in (("a", cols[0] - 70), ("b", cols[1] - 70)):
                    win = r.get("ganador") == side
                    col = th["accent"] if win else th["text"]
                    v = r.get(side) or "–"
                    d.text((x, hrow / 2 + 14), v, font=fit_font(v, 380, 46, 800, 24), fill=rgba(col), anchor="mm")
                    if win:
                        cx = x + text_w(v, fit_font(v, 380, 46, 800, 24)) / 2 + 26
                        d.ellipse((cx - 13, hrow / 2 + 1, cx + 13, hrow / 2 + 27), fill=rgba(th["accent"]))
                        d.line((cx - 6, hrow / 2 + 14, cx - 1, hrow / 2 + 19, cx + 7, hrow / 2 + 9), fill=rgba(th["accent_ink"]), width=4)
                d.line(((W - 140) / 2, 46, (W - 140) / 2, hrow - 18), fill=rgba(th["card_line"]), width=2)
                _paste(fr, c, (70, y + (1 - a) * 30), a)
            y += hrow + 12

    def draw_dato(self, fr, t):
        th = self.th
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), self.appear(t, 0), y=250)
        img = self.cache.get("img")
        cy = 940
        if img is not None:
            place(fr, img, W / 2, 640, self.appear(t, 0.05), shadow=True)
            cy = 1130
        tv = word_time(self.words, str(self.d.get("en") or ""), 0.4)
        tv = max(0.0, tv - 0.25)
        prog = ease_out((t - tv) / 1.1)
        try:
            val = float(self.d.get("valor") or 0)
        except (TypeError, ValueError):
            val = 0.0
        unit = self.d.get("unidad") or ""
        dec = int(self.d.get("decimales") or 0)
        if self.d.get("anillo") and unit == "%" and img is None:
            r = 330
            lay = Image.new("RGBA", (2 * r + 40, 2 * r + 40), (0, 0, 0, 0))
            dl = ImageDraw.Draw(lay)
            dl.ellipse((20, 20, 2 * r + 20, 2 * r + 20), outline=rgba(th["track"]), width=26)
            if prog > 0:
                dl.arc((20, 20, 2 * r + 20, 2 * r + 20), -90, -90 + 360 * _clamp(val / 100) * prog, fill=rgba(th["accent"]), width=26)
            place(fr, lay, W / 2, cy, self.appear(t, 0.0))
        txt = f"{fmt_num(val * prog, dec)}{'' if unit in ('%', 'x') else ' '}{unit}".strip()
        f = fit_font(txt, W - 260 if self.d.get("anillo") else W - 140, 190, 800, 60)
        e = ease_back((t - tv) / 0.5)
        if t >= tv - 0.3:
            place(fr, self.label(txt, f.size, 800, th["accent"]), W / 2, cy, _clamp((t - tv + 0.3) * 4), 0.85 + 0.15 * e)
        pie = self.d.get("pie") or ""
        if pie:
            fp = font(44, 700)
            yy = cy + (400 if self.d.get("anillo") and img is None else 170)
            for row in wrap(pie, fp, W - 180)[:3]:
                place(fr, self.label(row, 44, 700), W / 2, yy, self.appear(t, tv + 0.5))
                yy += 60

    def draw_antesdespues(self, fr, t):
        th = self.th
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), self.appear(t, 0), y=250)
        ia, ib = self.cache.get("ia"), self.cache.get("ib")
        tb = word_time(self.words, self.d.get("en", ""), self.dur * 0.45)
        sw = ease_io((t - tb + 0.2) / 0.9)  # barrido de «antes» a «después»
        pill = lambda txt, col, ink: self._pill(txt, col, ink)
        if ia is not None and ib is not None:
            w, h = max(ia.width, ib.width), max(ia.height, ib.height)
            base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            base.alpha_composite(ia, ((w - ia.width) // 2, (h - ia.height) // 2))
            top = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            top.alpha_composite(ib, ((w - ib.width) // 2, (h - ib.height) // 2))
            cut = int(w * sw)
            if cut > 0:
                base.alpha_composite(top.crop((0, 0, cut, h)), (0, 0))
                ImageDraw.Draw(base).rectangle((cut - 3, 0, cut + 3, h), fill=(255, 255, 255, 230))
            place(fr, base, W / 2, 1000, self.appear(t, 0.05), shadow=True)
            place(fr, pill(self.d.get("rotulo_a", ""), (40, 30, 60), th["text"]), 220, 560, self.appear(t, 0.2) * (1 - sw))
            place(fr, pill(self.d.get("rotulo_b", ""), th["accent"], th["accent_ink"]), W - 220, 560, sw)
            return
        # sin imágenes: dos tarjetas de texto
        for k, (lab, txt, y0, ta) in enumerate(((self.d.get("rotulo_a", ""), self.d.get("texto_a", ""), 500, 0.2),
                                               (self.d.get("rotulo_b", ""), self.d.get("texto_b", ""), 1010, tb - 0.2))):
            a = self.appear(t, ta, 0.45)
            if a <= 0:
                continue
            c = card((W - 140, 440), th, 34, line=th["accent"] if k else None)
            d = ImageDraw.Draw(c)
            img = ia if k == 0 else ib
            f = font(50, 800)
            ty = 150
            for row in wrap(txt, f, W - 220)[:4]:
                d.text((40, ty), row, font=f, fill=rgba(th["text"] if k else th["muted"]))
                ty += 66
            _paste(fr, c, (70, y0 + (1 - a) * 50), a)
            place(fr, pill(lab, th["accent"] if k else th["track"], th["accent_ink"] if k else th["text"]), 70 + 40 + 110, y0 + 70, a)

    def _pill(self, txt, col, ink):
        f = font(34, 800)
        w = int(text_w(txt, f)) + 60
        img = Image.new("RGBA", (max(80, w), 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, img.width - 1, 63), 32, fill=rgba(col))
        d.text((img.width / 2, 32), txt, font=f, fill=rgba(ink), anchor="mm")
        return img

    def draw_linea(self, fr, t):
        th = self.th
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), self.appear(t, 0), y=250)
        evs = [e for e in (self.d.get("eventos") or []) if e and (e.get("anio") or e.get("texto"))][:5]
        if not evs:
            return
        times = self._times([str(e.get("en") or e.get("anio") or "") for e in evs])
        x0, y0 = 170, 500
        step = min(300, (1460 - y0) / max(1, len(evs) - 1)) if len(evs) > 1 else 0
        d = ImageDraw.Draw(fr)
        cur = max([k for k, tk in enumerate(times) if t >= tk] or [-1])
        grow = y0 + step * (cur + ease_out((t - times[cur]) / 0.4) if cur >= 0 else 0) if cur >= 0 else y0
        d.line((x0, y0, x0, y0 + step * (len(evs) - 1)), fill=rgba(th["track"]), width=6)
        d.line((x0, y0, x0, min(grow, y0 + step * (len(evs) - 1))), fill=rgba(th["accent"]), width=6)
        for k, ev in enumerate(evs):
            yy = y0 + step * k
            a = self.appear(t, times[k], 0.4)
            on = k == cur
            r = 22 if on else 16
            d.ellipse((x0 - r, yy - r, x0 + r, yy + r), fill=rgba(th["accent"] if a > 0 else th["track"]))
            if a > 0:
                lab = self.label(str(ev.get("anio") or ""), 60, 800, th["accent"] if on else th["soft"])
                _paste(fr, lab, (x0 + 50 + (1 - a) * 40, yy - 50), a)
                f = font(42, 600)
                ty = yy + 22
                for row in wrap(ev.get("texto") or "", f, W - x0 - 130)[:2]:
                    _paste(fr, self.label(row, 42, 600), (x0 + 50 + (1 - a) * 40, ty), a)
                    ty += 54

    def draw_proscontras(self, fr, t):
        th = self.th
        draw_title(fr, self.ctx, self.d.get("titulo", ""), self.d.get("titulo2", ""), self.appear(t, 0), y=250)
        pros = [x for x in (self.d.get("pros") or []) if x][:3]
        cons = [x for x in (self.d.get("contras") or []) if x][:3]
        keys = [self._first_word(x) for x in pros + cons]
        times = self._times(keys)
        y = 560 if len(pros) + len(cons) <= 3 else 470
        k = 0
        for lst, lab, col, good in ((pros, self.d.get("rotulo_pro") or "Pro", (60, 190, 120), True),
                                    (cons, self.d.get("rotulo_contra") or "Contra", (235, 80, 90), False)):
            if not lst:
                continue
            a0 = self.appear(t, times[k] - 0.15 if k < len(times) else 0, 0.35)
            place(fr, self._pill(lab, col, (255, 255, 255)), 70 + 90, y + 32, a0)
            y += 90
            for it in lst:
                a = self.appear(t, times[k], 0.35)
                f = font(44, 700)
                rows = wrap(it, f, W - 140 - 130)[:2]
                hc = 70 + 54 * len(rows)
                if a > 0:
                    c = card((W - 140, hc), th, 24)
                    d = ImageDraw.Draw(c)
                    cy = hc / 2
                    d.ellipse((28, cy - 22, 72, cy + 22), fill=rgba(col))
                    if good:
                        d.line((39, cy, 47, cy + 8, 61, cy - 8), fill=(255, 255, 255, 255), width=5)
                    else:
                        d.line((40, cy - 10, 60, cy + 10), fill=(255, 255, 255, 255), width=5)
                        d.line((40, cy + 10, 60, cy - 10), fill=(255, 255, 255, 255), width=5)
                    ty = cy - (len(rows) - 1) * 27
                    for row in rows:
                        d.text((96, ty), row, font=f, fill=rgba(th["text"]), anchor="lm")
                        ty += 54
                    _paste(fr, c, (70 + (1 - a) * 60, y), a)
                y += hc + 14
                k += 1
            y += 26

    def draw_encuesta(self, fr, t):
        th = self.th
        q = self.d.get("pregunta") or ""
        f = font(72, 800)
        rows = wrap(q, f, W - 160)[:4]
        y = 330
        for k, row in enumerate(rows):
            place(fr, self.label(row, 72, 800, th["text"] if k else th["accent"]), W / 2, y, self.appear(t, 0.05 + k * 0.08))
            y += 92
        img = self.cache.get("img")
        opts = [o for o in (self.d.get("opciones") or []) if o][:3]
        if img is not None and not opts:
            place(fr, img, W / 2, y + 260, self.appear(t, 0.2), shadow=True)
            y += 520
        y += 40
        letters = "ABC"
        for k, o in enumerate(opts):
            a = self.appear(t, 0.5 + k * 0.35, 0.4)
            if a <= 0:
                continue
            c = card((W - 140, 130), th, 65)
            d = ImageDraw.Draw(c)
            pulse = 0.5 + 0.5 * math.sin(t * 3 + k * 2)
            d.ellipse((24, 24, 106, 106), fill=rgba(th["accent"] if k == 0 else th["soft"]))
            d.text((65, 66), letters[k], font=font(46, 800), fill=rgba(th["accent_ink"]), anchor="mm")
            d.text((134, 65), o, font=fit_font(o, W - 140 - 170, 46, 800, 26), fill=rgba(th["text"]), anchor="lm")
            _paste(fr, c, (70, y), a)
            if k == 0 and len(opts) > 1:
                place(fr, self.label("vs", 34, 800, th["muted"]), W / 2, y + 150, a)
            y += 180
        if not opts and img is None:
            self.big_mark(fr, t, "?")
        ll = self.d.get("llamada") or ""
        if ll:
            a = self.appear(t, max(0.8, self.dur * 0.5))
            place(fr, self._pill(ll, (236, 226, 255), (30, 16, 50)), W / 2, 1500, a, 0.9 + 0.1 * ease_back((t - max(0.8, self.dur * 0.5)) / 0.4))

    def draw_marca(self, fr, t):
        th = self.th
        lg = self.cache.get("logo")
        need = (160 if lg else 0) + (100 if self.d.get("nombre") else 0) + (80 if self.d.get("claim") else 0) + 20 \
            + 122 * len((self.d.get("puntos") or [])[:4]) + (150 if self.d.get("dato") else 0) + (110 if self.d.get("boton") else 0)
        y = int(max(260, 260 + (1300 - need) / 2))
        if lg:
            e = ease_back(t / 0.5)
            place(fr, lg, W / 2, y + 60, _clamp(e * 2), 0.8 + 0.2 * e)
            y += 160
        name = self.d.get("nombre") or ""
        if name:
            place(fr, self.label(name.upper(), 72, 800), W / 2, y + 40, self.appear(t, 0.15))
            y += 100
        if self.d.get("claim"):
            place(fr, self.label(self.d["claim"], 36, 700, th["soft"]), W / 2, y + 20, self.appear(t, 0.25))
            y += 80
        y += 20
        for k, pt in enumerate((self.d.get("puntos") or [])[:4]):
            ta = word_time(self.words, pt.split()[0] if pt else "", 0.4 + k * 0.6, after=0)
            a = self.appear(t, min(ta, 0.4 + k * 0.6), 0.35)
            c = card((W - 140, 100), th, 24)
            d = ImageDraw.Draw(c)
            d.ellipse((30, 30, 70, 70), fill=(60, 190, 120, 255))
            d.line((40, 50, 48, 58, 61, 41), fill=(255, 255, 255, 255), width=5)
            f = fit_font(pt, W - 140 - 120, 34, 700, 22)
            d.text((92, 50), pt, font=f, fill=rgba(th["text"]), anchor="lm")
            _paste(fr, c, (70 + (1 - a) * 60, y), a)
            y += 122
        if self.d.get("dato"):
            a = self.appear(t, 1.6)
            place(fr, self.label(self.d["dato"], 56, 800, th["accent"]), W / 2, y + 50, a)
            if self.d.get("dato_pie"):
                place(fr, self.label(self.d["dato_pie"], 26, 500, th["muted"]), W / 2, y + 105, a)
            y += 150
        if self.d.get("boton"):
            a = self.appear(t, 1.9)
            f = font(32, 700)
            bw = int(text_w(self.d["boton"], f)) + 120
            b = Image.new("RGBA", (bw, 84), (0, 0, 0, 0))
            db = ImageDraw.Draw(b)
            db.rounded_rectangle((0, 0, bw - 1, 83), 42, fill=(236, 226, 255, 255))
            db.text((bw / 2, 42), self.d["boton"], font=f, fill=(30, 16, 50, 255), anchor="mm")
            place(fr, b, W / 2, min(y + 60, 1500), a, 0.9 + 0.1 * ease_back((t - 1.9) / 0.4))

    def draw_cierre(self, fr, t):
        th = self.th
        pose = self.cache.get("pose")
        url = (self.d.get("url") or "") if self.d.get("logo") else ""
        top, bottom = 200, (1380 if url else 1520)
        if pose is not None:
            e = ease_back(t / 0.6)
            box = self.cache["box"]
            if not self.cache.get("transp"):
                # foto o ilustración con fondo: marco redondeado; «reinzoomen»: acercamiento lento
                bw, bh = box[0], min(box[1], bottom - top)
                z = 1.0 + (0.12 if self.d.get("zoom", True) else 0.02) * ease_io(t / max(1, self.dur))
                sw, sh = pose.width / 1.25 * z, pose.height / 1.25 * z
                ox, oy = float(self.d.get("foco_x", 0.5)), float(self.d.get("foco_y", 0.45))
                crop_w, crop_h = bw / sw * pose.width, bh / sh * pose.height
                cx, cy = pose.width * ox, pose.height * oy
                l = _clamp(cx - crop_w / 2, 0, pose.width - crop_w)
                tp = _clamp(cy - crop_h / 2, 0, pose.height - crop_h)
                view = pose.crop((int(l), int(tp), int(l + crop_w), int(tp + crop_h))).resize((bw, bh), Image.BICUBIC)
                view.putalpha(_round_mask((bw, bh), 40))
                place(fr, view, W / 2, top + bh / 2 + (1 - e) * 80, _clamp(e * 2), 0.94 + 0.06 * e, shadow=True)
            else:
                sp = pose.resize((int(pose.width / 1.25), int(pose.height / 1.25)), Image.BICUBIC)
                bob = math.sin(t * 2.2) * 10
                tilt = math.sin(t * 1.3) * 2.2
                place(fr, sp, W / 2, top + (bottom - top) / 2 + bob + (1 - e) * 200, _clamp(e * 2), 0.9 + 0.1 * e, tilt, shadow=True)
        else:
            place(fr, self.label(self.ctx.header or "", 48, 800), W / 2, 800, self.appear(t, 0))
        obj = self.cache.get("obj")
        if obj is not None:
            to = 0.5
            e2 = ease_back((t - to) / 0.5)
            pos = {"mano": (W * 0.66, 1000), "centro": (W / 2, 900), "izquierda": (W * 0.3, 1000)}.get(self.d.get("objeto_pos") or "mano", (W * 0.66, 1000))
            place(fr, obj, pos[0], pos[1] + math.sin(t * 3) * 6 + (1 - e2) * 60, _clamp(e2 * 2), 0.85 + 0.15 * e2, math.sin(t * 2) * 4, shadow=True)
        lg = self.cache.get("logo")
        if lg is not None:
            a = self.appear(t, 0.6)
            place(fr, lg, 130, top + 70, a, 0.6 + 0.4 * ease_back((t - 0.6) / 0.4))
        if url:
            a = self.appear(t, 0.8)
            f = font(44, 800)
            bw = W - 240
            b = Image.new("RGBA", (bw, 100), (0, 0, 0, 0))
            db = ImageDraw.Draw(b)
            db.rounded_rectangle((0, 0, bw - 1, 99), 30, fill=(236, 226, 255, 255))
            db.text((bw / 2, 50), url, font=f, fill=(30, 16, 50, 255), anchor="mm")
            place(fr, b, W / 2, 1470, a, 0.9 + 0.1 * ease_back((t - 0.8) / 0.4))


class VideoFrames:
    """Fotogramas de un clip (subido o de galería) ajustados a una caja, leídos con ffmpeg y repetidos si es corto."""

    def __init__(self, path: Path, box: tuple[int, int], dur: float) -> None:
        if not path.exists():
            raise missing_file(path, "vídeo")
        w0, h0 = _video_size(path)
        s = min(box[0] / w0, box[1] / h0)
        self.w, self.h = int(w0 * s) // 2 * 2, int(h0 * s) // 2 * 2
        n = int(dur * FPS) + 2
        cmd = ["-v", "error", "-stream_loop", "-1", "-i", str(path), "-t", f"{dur + 0.2:.2f}",
               "-vf", f"fps={FPS},scale={self.w}:{self.h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        out = _ffmpeg_bytes(cmd)
        size = self.w * self.h * 3
        self.frames = [out[i * size:(i + 1) * size] for i in range(min(n, len(out) // size))]
        self.mask = _round_mask((self.w, self.h), 36)

    def at(self, t: float) -> Image.Image | None:
        if not self.frames:
            return None
        k = min(len(self.frames) - 1, int(t * FPS))
        img = Image.frombytes("RGB", (self.w, self.h), self.frames[k]).convert("RGBA")
        img.putalpha(self.mask)
        return img


def _ffmpeg_bytes(args: list[str]) -> bytes:
    try:
        p = subprocess.run([media.FFMPEG, *args], capture_output=True)
    except OSError as e:
        raise media.MediaError(media.missing_program_msg(media.FFMPEG, e))
    if p.returncode != 0:
        raise media.MediaError(f"ffmpeg falló: {p.stderr.decode(errors='ignore')[-600:]}")
    return p.stdout


def _video_size(path: Path) -> tuple[int, int]:
    try:
        p = subprocess.run([media.FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    except OSError as e:
        raise media.MediaError(media.missing_program_msg(media.FFMPEG, e))
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", p.stderr)
    return (int(m.group(1)), int(m.group(2))) if m else (1080, 1920)


def encode(scene_obj: Scene, out: Path, dur: float) -> Path:
    """Dibuja todos los fotogramas y los codifica en H.264 (sin sonido)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.mp4")
    args = ["-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp)]
    proc = media.popen_ffmpeg(args, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    n = max(1, int(round(dur * FPS)))
    try:
        for i in range(n):
            if i % 15 == 0:
                media.check_pause()
            proc.stdin.write(scene_obj.frame(i / FPS).convert("RGB").tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode(errors="ignore")
        proc.wait()
    except BaseException:
        proc.kill()
        tmp.unlink(missing_ok=True)
        raise
    if proc.returncode != 0:
        tmp.unlink(missing_ok=True)
        raise media.MediaError(f"ffmpeg falló al codificar la escena: {err[-600:]}")
    tmp.replace(out)
    return out


# --- voz por escena ----------------------------------------------------------------------------------------------
def spoken(text: str, pron: dict) -> str:
    """Texto que se manda a la voz: aplica el diccionario de pronunciación (nombres largos primero)."""
    for k in sorted((pron or {}).keys(), key=len, reverse=True):
        v = pron[k]
        if k and v:
            text = re.sub(rf"(?<!\w){re.escape(k)}(?!\w)", v, text)
    return text


def voice_key(ch, scene: dict, provider: str) -> str:
    c = cfg(ch)
    txt = spoken(scene.get("texto", ""), c.get("pronunciacion"))
    return hashlib.md5(json.dumps([txt, provider, ch.voz], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:10]


def scene_voice(ch, folder: Path, scene: dict, provider: str, log=print) -> tuple[Path | None, float, list]:
    """Voz de una escena (o la grabación propia subida). Devuelve (wav, duración, palabras con tiempos)."""
    text = (scene.get("texto") or "").strip()
    own = scene.get("audio_propio")
    vdir = folder / "trabajo" / "voz"
    vdir.mkdir(parents=True, exist_ok=True)
    if own:
        src = folder / "recursos" / own
        if not src.exists():
            raise missing_file(src, "audio")
        wav = vdir / f"{scene['id']}-propio-{hashlib.md5(str(src.stat().st_mtime).encode()).hexdigest()[:6]}.wav"
        if not wav.exists():
            media.run(["ffmpeg", "-y", "-i", str(src), "-ar", "44100", "-ac", "1", str(wav)])
        dur = media.duration(wav)
        return wav, dur, timing.estimate(text.split(), wav, dur) if text else []
    if not text:
        return None, 0.0, []
    if provider == "propia":  # vídeo con tu grabación, pero esta escena no tiene trozo: voz del canal
        provider = (ch.voz.get("proveedor") or "elevenlabs") if ch.voz.get("proveedor") != "propia" else "elevenlabs"
    key = voice_key(ch, scene, provider)
    wav = vdir / f"{scene['id']}-{key}.wav"
    c = cfg(ch)
    say = spoken(text, c.get("pronunciacion"))
    if not wav.exists():
        log(f"  Voz de la escena «{text[:40]}…»")
        tts.synthesize(say, wav, ch.voz, provider)
    dur = media.duration(wav)
    words = timing.words_for(say, wav, dur)
    if say != text:  # los subtítulos muestran el texto original: se reparten los tiempos de lo dicho
        orig = text.split()
        if len(orig) == len(words):
            words = [(o, a, b) for o, (_, a, b) in zip(orig, words)]
        else:
            words = timing.estimate(orig, wav, dur)
    return wav, dur, words


def scene_length(scene: dict, vdur: float) -> float:
    base = vdur + TAIL if vdur else 2.5
    try:
        fixed = float(scene.get("duracion") or 0)
    except (TypeError, ValueError):
        fixed = 0
    return round(max(base, fixed) if fixed else base, 3)


def scene_sig(ctx: Ctx, scene: dict, dur: float, words: list, t0: float, total: float) -> str:
    files = []
    for v in scene.get("visual") or []:
        p = ctx.folder / "recursos" / (v.get("archivo") or "")
        files.append([v.get("archivo"), p.stat().st_mtime if p.exists() else 0])
    from . import recursos
    res = []
    if ctx.ch:
        for k in ("logo", "presentador", "avatar"):
            p = recursos.file(ctx.ch, k)
            res.append([str(p), p.stat().st_mtime if p else 0])
    data = [ENGINE_VERSION, scene.get("tipo"), scene.get("datos"), scene.get("texto"), files, res, round(dur, 3),
            [[w, round(a, 2)] for w, a, _ in words], round(t0, 2), round(total, 2), ctx.th, ctx.header, ctx.title, ctx.subs]
    return hashlib.md5(json.dumps(data, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:10]


# --- producción completa -------------------------------------------------------------------------------------------
_locks: dict[str, threading.Lock] = {}


def _lock(folder: Path) -> threading.Lock:
    return _locks.setdefault(str(folder), threading.Lock())


def plan(ch, folder: Path, doc: dict, provider: str, log=print, progress=None) -> list[dict]:
    """Voz de cada escena y su duración; devuelve la lista con tiempos (inicio, duración, palabras)."""
    out, t = [], 0.0
    scenes = doc.get("escenas") or []
    for i, s in enumerate(scenes):
        media.check_pause()
        wav, vdur, words = scene_voice(ch, folder, s, provider, log)
        dur = scene_length(s, vdur)
        out.append({"scene": s, "wav": wav, "vdur": vdur, "dur": dur, "words": words, "t0": t})
        t += dur
        if progress:
            progress(i + 1, len(scenes))
    return out


def render_scene(ctx: Ctx, item: dict, total: float, log=print) -> Path:
    s = item["scene"]
    sig = scene_sig(ctx, s, item["dur"], item["words"], item["t0"], total)
    out = ctx.folder / "trabajo" / "escenas" / f"{s['id']}-{sig}.mp4"
    if out.exists():
        return out
    for old in (ctx.folder / "trabajo" / "escenas").glob(f"{s['id']}-*.mp4"):
        old.unlink(missing_ok=True)
    log(f"  Escena {s.get('tipo')}: {item['dur']:.1f} s")
    encode(Scene(ctx, s, item["dur"], item["words"], item["t0"], total), out, item["dur"])
    return out


def voice_track(items: list[dict], out: Path) -> Path:
    """Voz completa: cada escena con silencio hasta su duración."""
    work = out.parent
    parts = []
    for k, it in enumerate(items):
        p = work / f"_v{k:02d}.wav"
        if it["wav"]:
            media.run(["ffmpeg", "-y", "-i", str(it["wav"]), "-af", f"apad=whole_dur={it['dur']:.3f},atrim=0:{it['dur']:.3f}",
                       "-ar", "44100", "-ac", "2", str(p)])
        else:
            media.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{it['dur']:.3f}", str(p)])
        parts.append(p)
    lst = work / "_voz.txt"
    lst.write_text("\n".join(media.concat_line(p) for p in parts), encoding="utf-8")
    media.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "pcm_s16le", str(out)])
    for p in parts:
        p.unlink(missing_ok=True)
    lst.unlink(missing_ok=True)
    return out


def music_file(ch, folder: Path, doc: dict) -> Path | None:
    name = (doc.get("audio") or {}).get("musica") or ""
    if not name:
        return None
    if name.startswith("canal:"):
        p = ch.music_dir / name[6:]
    else:
        p = folder / "recursos" / name
    if not p.exists():
        raise missing_file(p, "archivo de música")
    return p


def _replace(tmp: Path, dest: Path) -> None:
    """En Windows el MP4 puede estar abierto (reproductor de la app): se reintenta un momento antes de avisar."""
    for _ in range(12):
        try:
            tmp.replace(dest)
            return
        except PermissionError:
            time.sleep(0.4)
    raise media.MediaError(f"No se pudo sustituir «{dest.name}» porque está abierto en otro programa. Ruta: {dest}. "
                           "Ciérralo y pulsa «Reintentar exportación».")


def mix(ch, folder: Path, doc: dict, video: Path, voice: Path, total: float, dest: Path, log=print) -> Path:
    """MP4 final: mezcla (voz + música), solo voz o sin audio. Guarda también las pistas por separado."""
    a = doc.get("audio") or {}
    salida = a.get("salida") or "mezcla"
    music = music_file(ch, folder, doc) if salida == "mezcla" else None
    pistas = folder / "subida" / "pistas"
    pistas.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(voice, pistas / "voz.wav")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp.mp4")
    if salida == "sin_audio":
        media.run(["ffmpeg", "-y", "-i", str(video), "-c:v", "copy", "-an", "-movflags", "+faststart", str(tmp)])
    elif music:
        vol = max(0.0, min(1.0, float(a.get("volumen", 0.12))))
        fade = max(0.0, total - 2.0)
        log(f"  Música: {music.name} al {round(vol * 100)} %")
        media.run(["ffmpeg", "-y", "-i", str(music), "-af", f"aloop=loop=-1:size=2e9,atrim=0:{total:.3f},volume={vol:.3f},"
                   f"afade=t=in:d=0.6,afade=t=out:st={fade:.3f}:d=2", "-ar", "44100", "-ac", "2", str(pistas / "musica.wav")])
        media.run(["ffmpeg", "-y", "-i", str(video), "-i", str(voice), "-i", str(pistas / "musica.wav"), "-filter_complex",
                   "[1:a][2:a]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]", "-map", "0:v", "-map", "[a]",
                   "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", str(tmp)])
    else:
        (pistas / "musica.wav").unlink(missing_ok=True)
        media.run(["ffmpeg", "-y", "-i", str(video), "-i", str(voice), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
                   "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", str(tmp)])
    _replace(tmp, dest)
    return dest


def produce(ch, folder: Path, job, opts: dict) -> None:
    """Producción completa (o reanudación): voz por escena, clips de las escenas que cambiaron, montaje y exportación."""
    from .pipeline import _hashtags, _keep_schedule, _music_credit
    from . import schedule
    doc = load_doc(folder)
    provider = opts.get("tts") or ch.voz.get("proveedor") or "elevenlabs"
    work, out = folder / "trabajo", folder / "subida"
    for d in (work / "voz", work / "escenas", out / "shorts"):
        d.mkdir(parents=True, exist_ok=True)
    job.set_step("Voz", 5)

    def prog(i, n):
        job.state["progress"] = 5 + int(20 * i / max(1, n))
        job.save()

    items = plan(ch, folder, doc, provider, job.log, prog)
    total = sum(it["dur"] for it in items)
    job.log(f"  {len(items)} escenas · {total:.1f} s")
    if total > 180:
        job.log("  ⚠️ Pasa de 3 minutos: YouTube no lo tratará como Short")
    job.set_step("Material visual", 25)
    ctx = Ctx(ch, folder, doc)
    clips = []
    job.set_step("Montaje", 30)
    for i, it in enumerate(items):
        clips.append(render_scene(ctx, it, total, job.log))
        job.state["progress"] = 30 + int(55 * (i + 1) / len(items))
        job.save()
    job.set_step("Shorts", 86)
    montage = work / "montaje.mp4"
    lst = work / "montaje.txt"
    lst.write_text("\n".join(media.concat_line(c) for c in clips), encoding="utf-8")
    media.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(montage)])
    voice = voice_track(items, work / "voz_completa.wav")
    dest = out / "shorts" / "short_1.mp4"
    mix(ch, folder, doc, montage, voice, total, dest, job.log)
    # textos de subida
    job.set_step("Paquete de subida", 95)
    text_all = " ".join(it["scene"].get("texto", "") for it in items)
    title = doc.get("titulo") or (opts.get("titulo") or "").strip() or (_sentences(text_all)[0][:90] if text_all else folder.name)
    tags = doc.get("tags") or []
    music = None
    try:
        music = music_file(ch, folder, doc) if (doc.get("audio") or {}).get("salida", "mezcla") == "mezcla" else None
    except media.MediaError:
        music = None
    credits = []
    for it in items:
        for v in it["scene"].get("visual") or []:
            if v.get("fuente") and v.get("fuente") not in ("Propio", "Local"):
                credits.append(f"{v.get('fuente')}: {v.get('credito') or ''} {v.get('url') or ''}".strip())
    base_tags = ch.pub.get("hashtags") or "#shorts"
    desc = "\n\n".join(x for x in (doc.get("descripcion") or _sentences(text_all)[0] if text_all else "",
                                    _hashtags(tags, base_tags), _music_credit(music),
                                    ("Bildquellen:\n" + "\n".join(dict.fromkeys(credits))) if credits else "") if x)
    shorts_meta = [{"file": "shorts/short_1.mp4", "title": f"{title} #shorts"[:100], "description": desc[:4900],
                    "duration": media.fmt_timestamp(total)}]
    cal = _keep_schedule(out, 1) or schedule.plan_shorts(ch, 1, exclude=folder)
    meta = {"kind": "shorts", "scenes": True, "title": title[:100], "description": doc.get("descripcion") or "", "tags": tags,
            "duration": "1 Short", "shorts": shorts_meta, "thumbnail_prompts": [], "schedule": cal, "sections": [],
            "seconds": round(total), "audio": (doc.get("audio") or {}).get("salida", "mezcla")}
    (out / "metadatos.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    plan_txt = "\n".join(f"- {r['what']}: {r['local']} ({r['us']})" for r in cal["items"])
    (out / "metadatos.txt").write_text(f"SHORT 1 · shorts/short_1.mp4\nTÍTULO: {shorts_meta[0]['title']}\nDESCRIPCIÓN:\n{desc}\n\n"
                                       f"CALENDARIO\n{plan_txt}\n", encoding="utf-8")
    # escenas viejas que ya no se usan
    keep = {c.name for c in clips}
    for old in (work / "escenas").glob("*.mp4"):
        if old.name not in keep:
            old.unlink(missing_ok=True)


def preview_scene(ch, folder: Path, sid: str, provider: str) -> Path:
    """Vista previa de una escena con su voz (sin música). Reutiliza el clip si no cambió."""
    with _lock(folder):
        doc = load_doc(folder)
        scenes = doc.get("escenas") or []
        idx = next((i for i, s in enumerate(scenes) if s.get("id") == sid), None)
        if idx is None:
            raise ValueError("Esa escena ya no existe")
        # tiempos reales de todo el vídeo (para la barra de progreso): voces ya hechas o estimadas
        t0, total, item = 0.0, 0.0, None
        for i, s in enumerate(scenes):
            if i == idx:
                wav, vdur, words = scene_voice(ch, folder, s, provider)
                it = {"scene": s, "wav": wav, "vdur": vdur, "dur": scene_length(s, vdur), "words": words, "t0": t0}
                item = it
                d = it["dur"]
            else:
                key = voice_key(ch, s, provider)
                wav = folder / "trabajo" / "voz" / f"{s['id']}-{key}.wav"
                d = scene_length(s, media.duration(wav) if wav.exists() else len((s.get("texto") or "").split()) / 2.6)
            if i < idx:
                t0 += d
            total += d
        item["t0"] = t0
        ctx = Ctx(ch, folder, doc)
        clip = render_scene(ctx, item, total)
        vdir = folder / "trabajo" / "vista"
        vdir.mkdir(parents=True, exist_ok=True)
        for old in vdir.glob(f"{sid}-*.mp4"):
            if old.stem != f"{sid}-{clip.stem.split('-')[-1]}":
                old.unlink(missing_ok=True)
        out = vdir / f"{sid}-{clip.stem.split('-')[-1]}.mp4"
        if not out.exists():
            if item["wav"]:
                media.run(["ffmpeg", "-y", "-i", str(clip), "-i", str(item["wav"]), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                           "-c:a", "aac", "-af", f"apad=whole_dur={item['dur']:.3f}", "-t", f"{item['dur']:.3f}", str(out)])
            else:
                shutil.copyfile(clip, out)
        return out


def remix(ch, folder: Path) -> Path:
    """Solo audio: cambia la música, el volumen o la salida sin volver a dibujar nada."""
    with _lock(folder):
        doc = load_doc(folder)
        work = folder / "trabajo"
        montage, voice = work / "montaje.mp4", work / "voz_completa.wav"
        if not montage.exists() or not voice.exists():
            raise media.MediaError("Aún no hay montaje: pulsa «Exportar vídeo» primero.")
        total = media.duration(voice)
        dest = folder / "subida" / "shorts" / "short_1.mp4"
        mix(ch, folder, doc, montage, voice, total, dest)
        mf = folder / "subida" / "metadatos.json"
        if mf.exists():
            m = json.loads(mf.read_text(encoding="utf-8"))
            m["audio"] = (doc.get("audio") or {}).get("salida", "mezcla")
            mf.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        return dest


def status(ch, folder: Path, provider: str) -> dict:
    """Para el editor: qué escenas tienen ya voz y clip al día."""
    doc = load_doc(folder)
    out = []
    for s in doc.get("escenas") or []:
        key = voice_key(ch, s, provider) if (s.get("texto") or "").strip() else ""
        wav = folder / "trabajo" / "voz" / f"{s.get('id')}-{key}.wav"
        prev = sorted((folder / "trabajo" / "vista").glob(f"{s.get('id')}-*.mp4"), key=lambda p: p.stat().st_mtime) \
            if (folder / "trabajo" / "vista").is_dir() else []
        out.append({"id": s.get("id"), "voz": wav.exists() or bool(s.get("audio_propio")),
                    "segundos": round(media.duration(wav), 1) if wav.exists() else None,
                    "vista": f"trabajo/vista/{prev[-1].name}" if prev else None})
    return {"doc": doc, "estado": out}


# --- recursos subidos y galerías ---------------------------------------------------------------------------------
def save_upload(folder: Path, data: bytes, filename: str) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in IMG_EXT | VID_EXT | AUD_EXT:
        raise ValueError("Formato no admitido. Usa PNG, JPG, WEBP, MP4, MOV, MP3, WAV o M4A.")
    if ext in IMG_EXT:
        try:
            Image.open(io.BytesIO(data)).verify()
        except Exception:
            raise ValueError("No es una imagen válida.")
    d = folder / "recursos"
    d.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^\w\-]+", "-", Path(filename).stem)[:50].strip("-") or "archivo"
    name = f"{stem}-{hashlib.md5(data).hexdigest()[:6]}{ext}"
    (d / name).write_bytes(data)
    return name


LICENSES = {
    "Pexels": ("Licencia de Pexels", "https://www.pexels.com/license/", "Uso comercial gratis. Atribución opcional."),
    "Pixabay": ("Licencia de contenido de Pixabay", "https://pixabay.com/service/license-summary/", "Uso comercial gratis. Atribución opcional."),
}


def gallery_search(ch, q: str, kind: str = "image") -> list[dict]:
    """Busca en Pexels, Pixabay (con su clave gratuita, en Ajustes) y Wikimedia Commons. Solo licencias aptas para uso comercial."""
    res: list[dict] = []
    pk, xk = settings.get("pexels_key") or "", settings.get("pixabay_key") or ""
    errors = []
    if pk:
        try:
            if kind == "video":
                r = requests.get("https://api.pexels.com/videos/search", params={"query": q, "per_page": 12, "orientation": "portrait"},
                                 headers={"Authorization": pk, **UA}, timeout=20)
                r.raise_for_status()
                for v in r.json().get("videos", []):
                    files = sorted([f for f in v.get("video_files", []) if (f.get("width") or 0) <= 1440 and f.get("link")],
                                   key=lambda f: -(f.get("width") or 0))
                    if files:
                        res.append({"fuente": "Pexels", "miniatura": v.get("image"), "url_archivo": files[0]["link"], "url": v.get("url"),
                                    "credito": (v.get("user") or {}).get("name", ""), "tipo": "video", **_lic("Pexels")})
            else:
                r = requests.get("https://api.pexels.com/v1/search", params={"query": q, "per_page": 15}, headers={"Authorization": pk, **UA}, timeout=20)
                r.raise_for_status()
                for p in r.json().get("photos", []):
                    res.append({"fuente": "Pexels", "miniatura": p["src"]["medium"], "url_archivo": p["src"]["large2x"], "url": p["url"],
                                "credito": p.get("photographer", ""), "tipo": "image", **_lic("Pexels")})
        except Exception as e:
            errors.append(f"Pexels: {str(e)[:80]}")
    if xk:
        try:
            if kind == "video":
                r = requests.get("https://pixabay.com/api/videos/", params={"key": xk, "q": q, "per_page": 12, "safesearch": "true"}, headers=UA, timeout=20)
                r.raise_for_status()
                for h in r.json().get("hits", []):
                    v = (h.get("videos") or {}).get("medium") or {}
                    if v.get("url"):
                        res.append({"fuente": "Pixabay", "miniatura": v.get("thumbnail") or "", "url_archivo": v["url"], "url": h.get("pageURL"),
                                    "credito": h.get("user", ""), "tipo": "video", **_lic("Pixabay")})
            else:
                r = requests.get("https://pixabay.com/api/", params={"key": xk, "q": q, "image_type": "photo", "per_page": 15, "safesearch": "true"},
                                 headers=UA, timeout=20)
                r.raise_for_status()
                for h in r.json().get("hits", []):
                    res.append({"fuente": "Pixabay", "miniatura": h.get("webformatURL"), "url_archivo": h.get("largeImageURL"), "url": h.get("pageURL"),
                                "credito": h.get("user", ""), "tipo": "image", **_lic("Pixabay")})
        except Exception as e:
            errors.append(f"Pixabay: {str(e)[:80]}")
    if kind != "video":
        try:
            res += _commons(q)
        except Exception as e:
            errors.append(f"Wikimedia: {str(e)[:80]}")
    if not res and errors:
        raise media.MediaError("No se pudo buscar: " + " · ".join(errors))
    return res


def _lic(src: str) -> dict:
    n, u, note = LICENSES[src]
    return {"licencia": n, "licencia_url": u, "nota": note}


def _commons(q: str) -> list[dict]:
    r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=20, params={
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 20,
        "gsrsearch": f"{q} filetype:bitmap", "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": 1200})
    r.raise_for_status()
    out = []
    pages = sorted(r.json().get("query", {}).get("pages", {}).values(), key=lambda pg: pg.get("index", 99))
    for pg in pages:
        info = (pg.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName", {}).get("value") or "").strip()
        low = lic.lower()
        ok = low.startswith(("public domain", "cc0", "cc by", "cc-by", "pd")) and "nc" not in low.replace("-", " ").split() and "nd" not in low.replace("-", " ").split()
        if not ok:
            continue
        artist = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value") or "").strip()[:80]
        url = info.get("thumburl") or info.get("url")
        if not url:
            continue
        needs = not low.startswith(("public domain", "cc0", "pd"))
        out.append({"fuente": "Wikimedia Commons", "miniatura": url, "url_archivo": url, "url": info.get("descriptionurl", url),
                    "credito": artist, "tipo": "image", "licencia": lic,
                    "licencia_url": (meta.get("LicenseUrl", {}).get("value") or ""),
                    "nota": "Hay que citar al autor y la licencia (se añade a la descripción)." if needs else "Dominio público."})
        if len(out) >= 12:
            break
    return out


def gallery_take(folder: Path, item: dict) -> dict:
    """Descarga el recurso elegido en recursos/ y devuelve la entrada «visual» con su fuente, licencia y crédito."""
    url = item.get("url_archivo") or ""
    if not url.startswith("https://"):
        raise ValueError("Dirección no válida")
    host = re.sub(r"^https://([^/]+)/.*$", r"\1", url)
    if not re.search(r"(pexels\.com|pixabay\.com|wikimedia\.org|vimeo\.com|akamaized\.net|vimeocdn\.com)$", host):
        raise ValueError("Ese recurso no viene de una galería admitida")
    r = requests.get(url, headers=UA, timeout=120)
    r.raise_for_status()
    if len(r.content) > 300 * 1024 * 1024:
        raise ValueError("Archivo demasiado grande")
    ext = ".mp4" if item.get("tipo") == "video" else (Path(url.split("?")[0]).suffix.lower() if Path(url.split("?")[0]).suffix.lower() in IMG_EXT else ".jpg")
    name = save_upload(folder, r.content, f"{item.get('fuente', 'galeria')}{ext}")
    return {"archivo": name, "fuente": item.get("fuente", ""), "licencia": item.get("licencia", ""), "licencia_url": item.get("licencia_url", ""),
            "credito": item.get("credito", ""), "url": item.get("url", ""), "tipo": item.get("tipo", "image")}


def voice_test(ch, text: str, provider: str, dest_dir: Path) -> Path:
    """Frase de prueba con la voz del canal y el diccionario de pronunciación."""
    c = cfg(ch)
    say = spoken(text, c.get("pronunciacion"))
    key = hashlib.md5(json.dumps([say, provider, ch.voz], sort_keys=True).encode()).hexdigest()[:10]
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / f"prueba-{key}.wav"
    if not out.exists():
        tts.synthesize(say, out, ch.voz, provider)
    return out


def _silences(wav: Path) -> list[tuple[float, float]]:
    """Pausas (inicio, fin) de una grabación, con silencedetect de ffmpeg."""
    proc = subprocess.run([media.FFMPEG, "-hide_banner", "-i", str(wav), "-af", "silencedetect=noise=-35dB:d=0.2", "-f", "null", "-"],
                          capture_output=True, text=True)
    out, start = [], None
    for line in proc.stderr.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", line)
        if m:
            start = float(m.group(1))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and start is not None:
            out.append((start, float(m.group(1))))
            start = None
    return out


def split_audio(src: Path, texts: list[str], dests: list[Path], work: Path) -> list[float]:
    """Corta una grabación completa en len(texts) trozos: cada corte cae en la pausa más cercana al punto
    donde debería empezar el texto siguiente según su número de palabras. Escribe los trozos en dests
    (WAV) y devuelve sus duraciones."""
    work.mkdir(parents=True, exist_ok=True)
    full = work / f"completa-{hashlib.md5(src.read_bytes()).hexdigest()[:8]}.wav"
    if not full.exists():
        media.run(["ffmpeg", "-y", "-i", str(src), "-ar", "44100", "-ac", "1", str(full)])
    total = media.duration(full)
    if len(texts) == 1:
        shutil.copyfile(full, dests[0])
        return [total]
    sil = _silences(full)
    t0 = sil[0][1] if sil and sil[0][0] <= 0.05 else 0.0
    t1 = sil[-1][0] if sil and sil[-1][1] >= total - 0.05 else total
    inner = [(a, b) for a, b in sil if a > t0 + 0.05 and b < t1 - 0.05]
    words = [max(1, len(t.split())) for t in texts]
    cuts, acc, last = [t0], 0, t0
    span = max(0.1, t1 - t0)
    for k in range(len(texts) - 1):
        acc += words[k]
        want = t0 + span * acc / sum(words)
        win = span / len(texts) * 0.6
        cands = [((a + b) / 2, b - a) for a, b in inner if (a + b) / 2 > last + 0.3]
        # la pausa más cercana a lo esperado; las largas (cambio de párrafo) pesan más
        best = min(cands, key=lambda c: abs(c[0] - want) - min(c[1], 1.5) * win * 0.5, default=None)
        cut = best[0] if best and abs(best[0] - want) <= win else want
        cut = max(cut, last + 0.3)
        cuts.append(cut)
        last = cut
    cuts.append(t1)

    def gap(t):  # la pausa en la que cae un corte
        return next(((x, y) for x, y in inner if x - 0.01 <= t <= y + 0.01), None)
    out = []
    for k in range(len(texts)):
        a, b = cuts[k], cuts[k + 1]
        ga, gb = (gap(a) if k else None), (gap(b) if k < len(texts) - 1 else None)
        if ga:  # cada trozo empieza justo antes de hablar y acaba poco después: la pausa la pone el montaje
            a = max(a, ga[1] - 0.08)
        if gb:
            b = min(b, gb[0] + 0.15)
        media.run(["ffmpeg", "-y", "-i", str(full), "-ss", f"{a:.3f}", "-to", f"{b:.3f}", str(dests[k])])
        out.append(media.duration(dests[k]))
    return out


def split_voice(folder: Path, doc: dict, archivo: str) -> list[dict]:
    """Reparte una locución completa (un solo archivo) entre las escenas y deja cada trozo como
    «grabación propia» de su escena. Devuelve [{id, archivo, segundos}]."""
    src = folder / "recursos" / archivo
    if not src.exists():
        raise missing_file(src, "audio")
    scenes = [s for s in doc.get("escenas", []) if (s.get("texto") or "").strip()]
    if not scenes:
        raise ValueError("Ninguna escena tiene texto de locución.")
    stem = Path(archivo).stem[:30]
    dests = [folder / "recursos" / f"{stem}-{s['id']}.wav" for s in scenes]
    durs = split_audio(src, [s["texto"] for s in scenes], dests, folder / "trabajo" / "voz")
    out = []
    for s, d, sec in zip(scenes, dests, durs):
        s["audio_propio"] = d.name
        out.append({"id": s["id"], "archivo": d.name, "segundos": round(sec, 1)})
    doc.setdefault("audio", {})["voz_completa"] = archivo
    return out
