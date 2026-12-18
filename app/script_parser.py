"""Lee el guion que devuelve el GPT personalizado.

Formato esperado (ver gpt/instrucciones_gpt.md):

    TITLE: ...
    THUMBNAIL_TEXT: ...
    TAGS: a, b, c
    DESCRIPTION:
    texto de varias líneas...

    ## SECTION: Nombre del capítulo
    PLACE: Ugarit · 1185 BCE   (opcional, sale en el rótulo del capítulo)
    IMAGES: keyword uno; keyword dos; keyword tres
    SHORT: yes
    [VISUAL: Ugarit ruins drone]     (opcional: qué se ve desde aquí hasta la siguiente marca)
    [PRESENTER]                      (opcional: desde aquí se ve al presentador del canal, ver recursos.py)
    [LOGO]                           (opcional: el logo del canal sale en el cierre)
    Texto que se narra...
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Section:
    title: str
    narration: str
    image_queries: list[str] = field(default_factory=list)
    is_short: bool = False
    place: str = ""  # lugar y fecha para el rótulo del capítulo: «Ugarit · 1185 BCE»
    short_chars: int = 0  # dónde termina el pasaje del Short (marca [SHORT END]); 0 = no marcado
    cues: list[tuple[int, str]] = field(default_factory=list)  # (nº de palabra, búsqueda): plano ligado a esa frase
    caption: str = ""  # Shorts sueltos: descripción de YouTube de este Short
    logo: bool = False  # marca [LOGO]: el logo del canal sale al final


@dataclass
class Script:
    title: str = ""
    thumbnail_text: str = ""
    thumbnail_idea: str = ""
    description: str = ""
    tags: list[str] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    format: str = ""  # «shorts» = cada sección es un Short suelto, sin vídeo largo
    logo: bool = False  # cabecera «LOGO: yes» o alguna marca [LOGO]: logo del canal en el cierre

    @property
    def word_count(self) -> int:
        return sum(len(s.narration.split()) for s in self.sections)


_HEADER_KEYS = {"TITLE", "THUMBNAIL_TEXT", "THUMBNAIL_IDEA", "TAGS", "DESCRIPTION", "FORMAT", "LOGO"}
_YES = {"yes", "si", "sí", "ja", "true", "1"}
PRESENTER_TERM = "@presenter"  # igual que recursos.PRESENTER_TERM
_PRESENTER_RE = re.compile(r"^\[\s*(?:PRESENTER|PRESENTADOR|MODERATOR|MODERADOR|HOST)\s*\]\.?$", re.IGNORECASE)
_LOGO_RE = re.compile(r"^\[\s*LOGO\s*\]\.?$", re.IGNORECASE)
_SECTION_RE = re.compile(r"^(?:#{1,3}\s*)?\**SECTION\**\s*:\s*(.+)$", re.IGNORECASE)
_CUE_RE = re.compile(r"^(?:\[\s*(?:VISUAL|SEE|SHOT|B-?ROLL)\s*:\s*(.+?)\s*\]|>>\s*(?:VISUAL\s*:)?\s*(.+))$", re.IGNORECASE)
_KEY_RE = re.compile(r"^\**([A-Z_]+)\**\s*:\s*(.*)$")


class ScriptError(ValueError):
    pass


def parse_script(text: str) -> Script:
    text = text.replace("\r\n", "\n").strip()
    # ChatGPT a veces envuelve la respuesta en un bloque de código
    text = re.sub(r"^```[a-z]*\n|\n```$", "", text)
    text, loose = _add_missing_section(text)
    script = Script()
    current: Section | None = None
    in_description = False
    description_lines: list[str] = []
    narration_lines: list[str] = []

    def close_section() -> None:
        nonlocal current, narration_lines
        if current is not None:
            current.narration = _clean_narration("\n".join(narration_lines))
            duplicate = any(x.title.lower() == current.title.lower() for x in script.sections)
            if current.narration and not duplicate:  # evita pagar dos veces una sección pegada repetida
                script.sections.append(current)
        current = None
        narration_lines = []

    for raw in text.split("\n"):
        line = raw.strip()
        if re.fullmatch(r"\[?\s*(CONTINUE|END)\s*\]?\.?", line, re.IGNORECASE):
            continue  # marcas de corte del GPT
        if _LOGO_RE.match(line):
            script.logo = True
            if current is not None:
                current.logo = True
            continue  # marca del logo de cierre: no se narra
        if current is not None and _PRESENTER_RE.match(line):
            current.cues.append((len(_clean_narration("\n".join(narration_lines)).split()), PRESENTER_TERM))
            continue  # el presentador sale desde aquí: no se narra
        cue = _CUE_RE.match(line) if current is not None else None
        if cue:
            term = (cue.group(1) or cue.group(2) or "").strip(" .;\"'")
            if term:
                current.cues.append((len(_clean_narration("\n".join(narration_lines)).split()), term))
            continue  # marca visual: no se narra
        short_mark = re.fullmatch(r"\[\s*SHORT\s*(?::\s*(\w+))?\s*\]\.?", line, re.IGNORECASE) if current is not None else None
        if short_mark:  # el GPT a veces escribe «[SHORT: yes]» dentro de la narración: es la marca, no se lee
            current.is_short = (short_mark.group(1) or "yes").lower() in _YES
            continue
        if current is not None and re.fullmatch(r"\[?\s*SHORT[ _-]?END\s*\]?\.?", line, re.IGNORECASE):
            current.short_chars = len(_clean_narration("\n".join(narration_lines)))
            continue  # fin del pasaje del Short: no se narra
        sec = _SECTION_RE.match(line)
        if sec:
            in_description = False
            close_section()
            current = Section(title=sec.group(1).strip(" *#"), narration="")
            continue

        key_match = _KEY_RE.match(line)
        key = key_match.group(1).upper() if key_match else None

        if current is None:
            if key in _HEADER_KEYS:
                value = key_match.group(2).strip()
                in_description = key == "DESCRIPTION"
                if key == "TITLE":
                    script.title = value
                elif key == "THUMBNAIL_TEXT":
                    script.thumbnail_text = value
                elif key == "THUMBNAIL_IDEA":
                    script.thumbnail_idea = value
                elif key == "FORMAT":
                    script.format = value.lower()
                elif key == "LOGO":
                    script.logo = script.logo or value.strip().lower() in _YES
                elif key == "TAGS":
                    script.tags = [t.strip() for t in value.split(",") if t.strip()]
                elif key == "DESCRIPTION" and value:
                    description_lines.append(value)
            elif in_description:
                description_lines.append(raw.rstrip())
            continue

        if key == "IMAGES":
            current.image_queries = [q.strip() for q in re.split(r"[;|]", key_match.group(2)) if q.strip()]
        elif key in {"PLACE", "WHEN", "WHERE"}:
            current.place = key_match.group(2).strip()[:60]
        elif key == "CAPTION":
            current.caption = key_match.group(2).strip()
        elif key == "SHORT":
            current.is_short = key_match.group(2).strip().lower() in {"yes", "si", "sí", "true", "1"}
        else:
            narration_lines.append(raw)

    close_section()
    script.description = "\n".join(description_lines).strip()

    if loose and not script.format and script.word_count <= 250:
        script.format = "shorts"  # texto corrido y corto sin secciones: es un Short suelto
    if not script.title:
        raise ScriptError("Falta la línea TITLE: al principio del guion.")
    if not script.sections:
        raise ScriptError("No hay ninguna sección. Cada capítulo empieza con '## SECTION: Nombre'.")
    for s in script.sections:
        if not s.image_queries:
            s.image_queries = [t for _, t in s.cues if t != PRESENTER_TERM] or [s.title]
    return script


def _add_missing_section(text: str) -> tuple[str, bool]:
    """A veces el GPT se salta «## SECTION:» y pone «SCRIPT:» y el texto seguido. Si no hay ninguna sección, se crea una
    donde empieza la narración (línea «SCRIPT:» o primera marca [VISUAL: …]), con el título del vídeo."""
    lines = text.split("\n")
    if any(_SECTION_RE.match(x.strip()) for x in lines):
        return text, False
    title = next((m.group(1).strip(" *") for x in lines if (m := re.match(r"\s*\**TITLE\**\s*:\s*(.+)", x, re.IGNORECASE))), "")
    for i, x in enumerate(lines):
        mark = re.match(r"\s*\**(?:SCRIPT|NARRATION|GUI[OÓ]N)\**\s*:\**\s*(.*)$", x, re.IGNORECASE)
        if title and (mark or _CUE_RE.match(x.strip())):
            rest = [mark.group(1)] if mark else [x]
            return "\n".join(lines[:i] + [f"## SECTION: {title}"] + rest + lines[i + 1:]), True
    return text, False


def _clean_narration(text: str) -> str:
    # Quita marcas de markdown que no deben leerse en voz alta (y un [END] pegado al final de una frase)
    text = re.sub(r"\[\s*(?:END|CONTINUE)\s*\]", "", text, flags=re.IGNORECASE)
    text = re.sub(r"[*_`#>]", "", text)
    text = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
