"""Tiempos palabra a palabra de cada sección narrada.

Fuente exacta: el fichero «NN.words.json» que guarda tts.py con los tiempos de ElevenLabs.
Si no existe (voces antiguas, Kokoro), se estiman: se reparte el texto solo sobre el tiempo en que se habla
(las pausas detectadas en el audio no cuentan) y los finales de frase se anclan a las pausas reales."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import media

Word = tuple[str, float, float]  # (palabra, inicio, fin)
_END = re.compile(r"[.!?…;:][\"”’)]*$")


def words_for(text: str, wav: Path, dur: float) -> list[Word]:
    words = text.split()
    exact = wav.with_suffix(".words.json")
    if exact.exists():
        try:
            data = [tuple(x) for x in json.loads(exact.read_text(encoding="utf-8"))]
            if len(data) == len(words):
                return [(w, float(a), float(b)) for (_, a, b), w in zip(data, words)]
        except (ValueError, TypeError):
            pass
    return estimate(words, wav, dur)


def estimate(words: list[str], wav: Path, dur: float) -> list[Word]:
    if not words:
        return []
    sil = media.silences(wav, min_len=0.2)
    start, end = 0.0, dur
    if sil and sil[0][0] <= 0.05:
        start = sil[0][1]
    if sil and sil[-1][1] >= dur - 0.05:
        end = sil[-1][0]
    if end - start < dur * 0.3:  # casi todo «silencio» (voz de prueba muy baja): se reparte sobre todo el audio
        start, end, sil = 0.0, dur, []
    pauses = [(a, b) for a, b in sil if start < a and b < end]
    if sum(b - a for a, b in pauses) > (end - start) * 0.6:  # audio raro (música, ruido): sin anclas
        pauses = []
    weight = [len(w) + 1 for w in words]
    cum, acc = [], 0
    for x in weight:
        acc += x
        cum.append(acc)
    total = acc

    speech = (end - start) - sum(b - a for a, b in pauses)

    def warp(chars: float) -> float:
        """Posición en el texto -> tiempo real, saltando las pausas."""
        t, s = start, speech * chars / total
        for a, b in pauses:
            if t + s <= a:
                break
            s -= a - t
            t = b
        return t + s

    # anclas: cada pausa de al menos 0,3 s se asigna a la palabra con puntuación más cercana (en orden)
    anchors: list[tuple[int, float, float]] = []
    last_k = -1
    ends = [k for k, w in enumerate(words) if _END.search(w) or w.endswith(",")]
    for a, b in pauses:
        if b - a < 0.3:
            continue
        cand = [k for k in ends if k > last_k and k < len(words) - 1]
        if not cand:
            break
        k = min(cand, key=lambda k: abs(warp(cum[k]) - a))
        if abs(warp(cum[k]) - a) > 3.0:
            continue
        anchors.append((k, a, b))
        last_k = k

    out: list[Word] = []
    seg_first, seg_t = 0, start
    for k, a, b in anchors + [(len(words) - 1, end, end)]:
        span = weight[seg_first:k + 1]
        tot = sum(span) or 1
        t = seg_t
        for j, wgt in zip(range(seg_first, k + 1), span):
            d = (a - seg_t) * wgt / tot
            out.append((words[j], t, t + d))
            t += d
        seg_first, seg_t = k + 1, b
    return out


def chunks(words: list[Word], max_words: int = 9, max_chars: int = 70, offset: float = 0.0,
           hold: float = 0.5) -> list[tuple[float, float, list[Word]]]:
    """Agrupa las palabras en rótulos que nunca cruzan un final de frase. Cada rótulo dura hasta que empieza
    el siguiente, salvo en pausas largas, donde desaparece poco después de la última palabra."""
    sentences: list[list[Word]] = []
    buf: list[Word] = []
    for w in words:
        buf.append(w)
        if _END.search(w[0]):
            sentences.append(buf)
            buf = []
    if buf:
        sentences.append(buf)
    merged: list[list[Word]] = []
    for sent in sentences:
        merged += _split(sent, max_words, max_chars)
    out = []
    for i, g in enumerate(merged):
        a = g[0][1]
        b = g[-1][2] + hold
        if i + 1 < len(merged):
            b = min(max(b, g[-1][2]), merged[i + 1][0][1]) if merged[i + 1][0][1] - g[-1][2] > hold else merged[i + 1][0][1]
        out.append((a + offset, b + offset, g))
    return out


_WEAK = {"a", "an", "the", "of", "in", "on", "at", "to", "for", "and", "or", "but", "with", "from", "by", "as",
         "that", "which", "who", "its", "his", "her", "their", "our", "this", "these", "those", "into", "than", "was",
         "were", "is", "be", "had", "has", "what", "where", "when", "so", "not", "no", "very", "more", "most", "one"}


def _len(ws: list[Word]) -> int:
    return sum(len(w[0]) + 1 for w in ws) - 1


def _split(sent: list[Word], max_words: int, max_chars: int) -> list[list[Word]]:
    """Parte una frase en trozos parecidos, cortando en comas cuando se puede y nunca después de
    una palabra «débil» (artículo, preposición, conjunción): así cada rótulo se lee como una unidad."""
    if len(sent) <= max_words + 2 and _len(sent) <= max_chars + 10:
        return [sent]
    n = max(2, -(-_len(sent) // max_chars), -(-len(sent) // (max_words + max_words // 3)))
    target = _len(sent) / n
    best, best_cost = None, 1e9
    acc = 0
    for k in range(1, len(sent)):
        acc += len(sent[k - 1][0]) + 1
        if k < 2 or len(sent) - k < 2:
            continue
        prev = sent[k - 1][0]
        cost = abs(acc - target) / target
        if prev.endswith((",", ";", "—", "–")):
            cost -= 0.45
        if prev.lower().strip("\"'“”‘’") in _WEAK:
            cost += 0.6
        if k > max_words + max_words // 3 or acc > max_chars + 6:
            cost += 2
        if cost < best_cost:
            best, best_cost = k, cost
    if best is None:
        return [sent]
    return _split(sent[:best], max_words, max_chars) + _split(sent[best:], max_words, max_chars)


def pause_points(words: list[Word], min_gap: float = 0.35) -> list[float]:
    """Momentos de respiración entre frases (centro del hueco): ahí es donde mejor cae un corte de plano."""
    pts = []
    for (w, _, e), (_, s, _) in zip(words, words[1:]):
        if s - e >= min_gap and (_END.search(w) or w.endswith(",")):
            pts.append((e + s) / 2)
    return pts
