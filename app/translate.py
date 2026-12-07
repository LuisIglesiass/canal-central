"""Traducción gratuita de títulos y descripciones para YouTube (sin clave ni API de pago).

Usa el traductor público de Google (el mismo que usan las extensiones del navegador). No es una API oficial: si un
día falla o limita, la subida sigue igual, solo que sin las traducciones (se avisa en el registro).
Los enlaces, #hashtags y @menciones no se traducen.
"""
from __future__ import annotations

import re
import time

import requests

# idiomas que se ofrecen en Ajustes del canal (código de YouTube -> nombre)
LANGS = {
    "es": "Español", "pt": "Portugués", "fr": "Francés", "de": "Alemán", "it": "Italiano", "hi": "Hindi",
    "id": "Indonesio", "ja": "Japonés", "ko": "Coreano", "ru": "Ruso", "tr": "Turco", "ar": "Árabe",
    "pl": "Polaco", "nl": "Neerlandés", "vi": "Vietnamita", "th": "Tailandés", "zh-Hans": "Chino",
    "en": "Inglés",
}
_GOOGLE = {"zh-Hans": "zh-CN"}  # código del traductor cuando no coincide con el de YouTube
_URL = "https://translate.googleapis.com/translate_a/single"
_KEEP = re.compile(r"(https?://\S+|www\.\S+|[#@][\wÀ-￿]+)")
TITLE_MAX = 100
DESC_MAX_BYTES = 4900


def _google(text: str, target: str, source: str = "auto") -> str:
    last = None
    for attempt in range(3):
        try:
            r = requests.post(_URL, params={"client": "gtx", "sl": source, "tl": _GOOGLE.get(target, target), "dt": "t"},
                              data={"q": text}, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 200:
                data = r.json()
                return "".join(part[0] for part in (data[0] or []) if part and part[0])
            last = RuntimeError(f"el traductor respondió {r.status_code}")
        except (requests.RequestException, ValueError, IndexError, TypeError) as e:
            last = e
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"No se pudo traducir ({last})")


def _segments(text: str) -> list[tuple[str, bool]]:
    """Trozos (texto, traducir?) de una línea: los enlaces, hashtags y menciones se quedan tal cual."""
    out, pos = [], 0
    for m in _KEEP.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], True))
        out.append((m.group(0), False))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], True))
    return out


def _translatable(s: str) -> bool:
    return bool(re.search(r"[^\W\d_]", s))  # tiene alguna letra


def translate_texts(texts: list[str], target: str, source: str = "auto") -> list[str]:
    """Traduce varias líneas en una sola petición, respetando enlaces y hashtags y los espacios de los bordes."""
    pieces: list[list[tuple[str, bool]]] = [[(seg, ok and _translatable(seg)) for seg, ok in _segments(t)] for t in texts]
    todo = [seg.strip() for line in pieces for seg, ok in line if ok]
    if not todo:
        return list(texts)
    done = _google("\n".join(todo), target, source).split("\n")
    if len(done) != len(todo):  # el traductor juntó o partió líneas: una a una
        done = [_google(s, target, source) for s in todo]
    it = iter(done)
    result = []
    for line in pieces:
        parts = []
        for seg, ok in line:
            if ok:
                lead = seg[:len(seg) - len(seg.lstrip())]
                trail = seg[len(seg.rstrip()):]
                parts.append(lead + next(it).strip() + trail)
            else:
                parts.append(seg)
        result.append("".join(parts))
    return result


def _cut_bytes(text: str, limit: int) -> str:
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text
    return raw[:limit].decode("utf-8", "ignore").rsplit("\n", 1)[0].rstrip()


def localizations(title: str, description: str, targets: list[str], source: str = "en", log=print) -> dict:
    """{idioma: {"title", "description"}} listo para el campo «localizations» de YouTube. Los que fallen se saltan."""
    out: dict = {}
    lines = description.split("\n")
    failed = []
    for lang in targets:
        if lang == source or lang not in LANGS:
            continue
        try:
            got = translate_texts([title] + lines, lang, source)
            t = got[0].strip()[:TITLE_MAX].rstrip() or title[:TITLE_MAX]
            out[lang] = {"title": t, "description": _cut_bytes("\n".join(got[1:]).strip(), DESC_MAX_BYTES)}
        except Exception:
            failed.append(lang)
        time.sleep(0.3)
    if out:
        log(f"  Traducido a: {', '.join(LANGS[x] for x in out)}")
    if failed:
        log(f"  Sin traducir ({', '.join(LANGS[x] for x in failed)}): el traductor gratuito no respondió. Se sube igual.")
    return out
