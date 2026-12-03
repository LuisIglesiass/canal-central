"""Prompts para generar la miniatura con ChatGPT (imágenes) siguiendo el estilo del canal.

Siempre salen tres opciones con enfoques distintos, las dos claramente sobre el vídeo:
  A · el objeto o tema principal, en primer plano, con composición limpia.
  B · una escena del relato (otro momento del vídeo), plano abierto, con un elemento humano para dar escala,
      otra composición, otro ángulo, otro color de acento y otro texto.
  C · el contraste entre el principio y el final del relato, composición partida y una palabra enorme."""
from __future__ import annotations

import re

from .script_parser import Script

# contraste de color para B: si A usa el acento del canal, B usa su complementario
_ALT_ACCENT = "an opposite, contrasting accent colour (for example cold teal against a warm scene, or warm amber against a cold scene)"


_WEAK = {"a", "an", "the", "of", "in", "on", "at", "to", "for", "and", "or", "but", "with", "from", "by", "as", "that",
         "which", "who", "its", "his", "her", "their", "our", "this", "these", "those", "into", "than", "was", "were", "is",
         "be", "had", "has", "did", "do", "does", "would", "could", "should", "what", "where", "when", "why", "how", "if",
         "not", "no", "can", "will", "are", "it", "you", "we", "they"}


def _headline(text: str, max_words: int = 5) -> str:
    """Un texto de miniatura que se entienda solo: una frase COMPLETA de 2 a `max_words` palabras, o nada.
    Nunca corta una frase por la mitad («WHAT DID THE…»): si no cabe entera, prueba con el primer tramo
    completo (antes de «:», «—» o «,») y, si tampoco, devuelve vacío para que se use otro texto."""
    text = re.sub(r"[^\w'’ ,.:?!—–-]", "", text or "").strip()
    cands = [text] + [t.strip() for t in re.split(r"[:—–]|,\s", text) if t.strip()]  # «4,000» no es una pausa
    for c in cands:
        words = c.split()
        if 2 <= len(words) <= max_words and words[-1].strip("?!.,").lower() not in _WEAK:
            return c.strip(" ,:—–-")
    return ""


def _keyword(title: str) -> str:
    """Último recurso: la palabra más larga del título que no sea de relleno (una palabra enorme también funciona)."""
    words = [w.strip("?!.,:'’") for w in title.split() if w.strip("?!.,:'’").lower() not in _WEAK]
    return max(words, key=len, default=title.split()[0] if title.split() else "").upper()


def _pick_text(candidates: list[str], used: set[str], title: str) -> str:
    for c in candidates:
        h = _headline(c).upper()
        if h and h not in used:
            return h
    kw = _keyword(title)
    return kw if kw not in used else _keyword(" ".join(sorted(title.split(), key=len)[:-1]) or title)


def _look_only(style: str) -> str:
    """El estilo del canal sin sus frases de composición (sujeto único a la derecha, luz de contorno...):
    así B conserva el aspecto (colores, luz, calidad) pero cambia la composición."""
    parts = re.split(r"(?<=[.!?])\s+", style.strip())
    return " ".join(p for p in parts if not re.search(r"single clear subject|right side|rim light|filling about", p, re.I))


# Reglas que se añaden a las tres opciones: el texto de la miniatura tiene que leerse completo y sin errores
TEXT_RULES = ("TEXT RULES, VERY IMPORTANT: the text must be fully visible and never cut off by the frame, with a safe margin "
              "of at least 5% from every edge; very large (letter height at least 12% of the image height), at most 2 lines; "
              "maximum contrast against the background (add a dark translucent band or a thick outline behind it if needed); "
              "no other words, letters, numbers or watermarks anywhere in the image; every letter spelled exactly as given. "
              "Before finishing, check that the text is complete, correctly spelled and easy to read at a small phone-thumbnail "
              "size; if a letter is wrong or missing, regenerate.")


def thumbnail_prompts(script: Script, ch) -> list[dict]:
    pub = ch.pub
    style = pub.get("miniatura_estilo") or ""
    scale = pub.get("miniatura_escala") or "a small human silhouette"
    accent = (ch.estilo.get("acento_rotulos") or "#F2C46D").upper()
    title = script.title
    text_a = (_headline(script.thumbnail_text) or _headline(title) or script.thumbnail_text or title).upper()

    # A: el tema principal. B: otro momento del vídeo (la sección central, normalmente el giro del relato)
    sections = script.sections
    subject_a = (script.thumbnail_idea or (sections[0].image_queries[0] if sections else title)).strip().rstrip(".")
    mid = sections[len(sections) // 2] if sections else None
    subject_b = (mid.image_queries[0] if mid and mid.image_queries else title)
    moment_b = mid.title if mid else title
    others = [x.title for k, x in enumerate(sections) if x is not mid]
    text_b = _pick_text([moment_b, *others, title], {text_a}, title)

    base = (f"Create a YouTube thumbnail, 16:9, 1280x720 px, for a {ch.data.get('descripcion_canal') or 'documentary channel'} "
            f"called \"{ch.name}\". Video title: \"{title}\".")
    a = (f"{base} APPROACH A, THE SUBJECT: show the video's main subject as a single large, iconic hero image: {subject_a}. "
         f"Tight, close composition, subject filling about 60% of the frame on the right side, strong rim light, calm and "
         f"awe-inspiring mood. {style} On the left third write exactly \"{text_a}\" in a very bold, clean sans-serif, 2 lines max, "
         f"white with the last word in {accent}, thin dark shadow for legibility. Spell it exactly as given.")
    b = (f"{base} APPROACH B, THE STORY MOMENT: this must look completely different from approach A (different composition, "
         f"camera angle, lighting and colour) while still being clearly about this video. Instead of the main subject, show a "
         f"dramatic moment from the middle of the story, \"{moment_b}\": {subject_b}, as a wide, cinematic establishing shot "
         f"with depth and atmosphere. Include {scale} as a small figure or familiar object for scale, off-centre, so the size "
         f"and the stakes feel overwhelming. Low or high camera angle instead of eye level, subject centred or on the left, "
         f"and {_ALT_ACCENT} as the dominant light. Keep the channel's overall mood and quality. {_look_only(style)} Place the text on the "
         f"right third: write exactly \"{text_b}\" in a bold, clean sans-serif, 2 lines max, white, with a thin dark shadow "
         f"for legibility. Spell it exactly as given.")
    # C: el contraste entre el principio y el final del relato (antes / después), con una sola palabra o pregunta enorme
    first = sections[0].image_queries[0] if sections and sections[0].image_queries else subject_a
    last = sections[-1].image_queries[0] if sections and sections[-1].image_queries else subject_b
    text_c = _pick_text([title, *(x.title for x in reversed(sections))], {text_a, text_b}, title)
    c = (f"{base} APPROACH C, THE CONTRAST: a third option, completely different from A and from B, built on a strong "
         f"before/after or this-versus-that idea that is clearly about this video. Split composition with a sharp diagonal "
         f"divide: one side shows where the story starts ({first}), the other shows where it ends ({last}), each side with "
         f"its own colour grade (for example cold and desaturated against warm and vivid) so the difference is instantly "
         f"obvious at a glance. Bold graphic look, high contrast, very simple shapes, no clutter. Keep the channel's overall "
         f"mood and quality. {_look_only(style)} Put one huge word or short phrase across the middle, over the divide: write "
         f"exactly \"{text_c}\" in an extra-bold, clean sans-serif, white, with a thick dark shadow so it reads on both "
         f"sides. Spell it exactly as given.")
    return [
        {"name": "A · El tema principal (primer plano)", "prompt": f"{a} {TEXT_RULES}", "text": text_a},
        {"name": "B · Un momento del relato (plano abierto, otro enfoque)", "prompt": f"{b} {TEXT_RULES}", "text": text_b},
        {"name": "C · El contraste (principio y final, antes y después)", "prompt": f"{c} {TEXT_RULES}", "text": text_c},
    ]
