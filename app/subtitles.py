"""Subtítulos SRT sin coste.

Por defecto reparte el texto de cada sección según su duración real de audio
(suficientemente preciso para YouTube). Si instalas `faster-whisper`, puedes
activar «Subtítulos exactos (Whisper)» en los ajustes para tiempos palabra a palabra.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import settings


def _fmt(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def caption_chunks(text: str, max_words: int) -> list[str]:
    chunks: list[str] = []
    for sentence in re.split(r"(?<=[.!?;:])\s+", " ".join(text.split())):
        words = sentence.split()
        while words:
            n = len(words) if len(words) <= max_words + 2 else max_words
            chunks.append(" ".join(words[:n]))
            words = words[n:]
    return [c for c in chunks if c]


def timed_captions(text: str, start: float, dur: float, max_words: int = 9) -> list[tuple[float, float, str]]:
    chunks = caption_chunks(text, max_words)
    total = sum(len(c) for c in chunks) or 1
    out, t = [], start
    for c in chunks:
        d = dur * len(c) / total
        out.append((t, t + d, c))
        t += d
    return out


def write_srt(entries: list[tuple[float, float, str]], path: Path) -> Path:
    lines = []
    for i, (a, b, txt) in enumerate(entries, 1):
        lines += [str(i), f"{_fmt(a)} --> {_fmt(b)}", txt, ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def whisper_srt(audio: Path, path: Path, max_words: int = 9) -> Path | None:
    if not settings.get("whisper"):
        return None
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None
    model = WhisperModel("small", device="auto", compute_type="int8")
    segments, _ = model.transcribe(str(audio), word_timestamps=True)
    words = [w for seg in segments for w in (seg.words or [])]
    entries, buf = [], []
    for w in words:
        buf.append(w)
        if len(buf) >= max_words or w.word.strip().endswith((".", "!", "?")):
            entries.append((buf[0].start, buf[-1].end, "".join(x.word for x in buf).strip()))
            buf = []
    if buf:
        entries.append((buf[0].start, buf[-1].end, "".join(x.word for x in buf).strip()))
    return write_srt(entries, path)

