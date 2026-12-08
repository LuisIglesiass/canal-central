"""Generación de voz. ElevenLabs (principal), Kokoro y Piper (gratis, locales) o "prueba"."""
from __future__ import annotations

import base64
import json
import os
import re
import threading
from pathlib import Path

import requests

from . import settings
from .media import concat_line, duration, run, to_wav

# ElevenLabs admite ~10.000 caracteres por petición con multilingual v2; vamos holgados.
_MAX_CHARS = 4500


def _chunks(text: str, limit: int = _MAX_CHARS) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, buf = [], ""
    for p in paragraphs:
        if len(p) > limit:  # párrafo enorme: partir por frases
            for sentence in re.split(r"(?<=[.!?])\s+", p):
                if len(buf) + len(sentence) + 1 > limit and buf:
                    chunks.append(buf)
                    buf = ""
                buf = f"{buf} {sentence}".strip()
            continue
        if len(buf) + len(p) + 2 > limit and buf:
            chunks.append(buf)
            buf = ""
        buf = f"{buf}\n\n{p}".strip()
    if buf:
        chunks.append(buf)
    return chunks


def synthesize(text: str, out_wav: Path, voz: dict, provider: str | None = None) -> Path:
    """`voz` es el bloque «voz» del perfil del canal; `provider` permite forzar otro proveedor (p. ej. «prueba»)."""
    provider = (provider or voz.get("proveedor") or "elevenlabs").lower()
    parts: list[Path] = []
    words: list[list] | None = []  # tiempos palabra a palabra (ElevenLabs, Kokoro, Piper), para subtítulos y cortes exactos
    offset = 0.0
    for i, chunk in enumerate(_chunks(text)):
        part = out_wav.with_name(f"{out_wav.stem}_p{i}.wav")
        if provider in ("elevenlabs", "kokoro", "piper"):
            got = {"elevenlabs": _elevenlabs, "kokoro": _kokoro, "piper": _piper}[provider](chunk, part, voz)
            if got is None or words is None:
                words = None
            else:
                words += [[w, round(a + offset, 3), round(b + offset, 3)] for w, a, b in got]
            offset += duration(part)
        elif provider == "prueba":
            _placeholder(chunk, part)
            words = None
        else:
            raise ValueError(f"Proveedor de voz desconocido: {provider}")
        parts.append(part)
    if words:
        out_wav.with_suffix(".words.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    if len(parts) == 1:
        parts[0].replace(out_wav)
    else:
        list_file = out_wav.with_suffix(".txt")
        list_file.write_text("\n".join(concat_line(p) for p in parts), encoding="utf-8")
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "pcm_s16le", str(out_wav)])
        for p in parts:
            p.unlink(missing_ok=True)
        list_file.unlink(missing_ok=True)
    return out_wav


def _elevenlabs(text: str, out_wav: Path, voz: dict) -> list[tuple[str, float, float]] | None:
    """Genera la voz con el endpoint «with-timestamps» (mismo coste) y devuelve los tiempos de cada palabra.
    Si ese endpoint fallara, usa el normal y devuelve None."""
    key = settings.get("elevenlabs_key")
    if not key:
        raise RuntimeError("Falta la clave de ElevenLabs. Ponla en Ajustes (arriba a la izquierda).")
    base = f"https://api.elevenlabs.io/v1/text-to-speech/{voz.get('voice_id') or 'JBFqnCBsd6RMkjVDRZzb'}"
    body = {
        "text": text,
        "model_id": voz.get("modelo") or "eleven_multilingual_v2",
        "voice_settings": {"stability": float(voz.get("estabilidad", 0.5)), "similarity_boost": float(voz.get("similitud", 0.75)),
                           "style": 0.0, "use_speaker_boost": True},
    }
    headers = {"xi-api-key": key, "Content-Type": "application/json"}
    mp3 = out_wav.with_suffix(".mp3")
    words = None
    resp = requests.post(base + "/with-timestamps", params={"output_format": "mp3_44100_128"}, headers=headers,
                         json=body, timeout=300)
    if resp.status_code == 200:
        data = resp.json()
        mp3.write_bytes(base64.b64decode(data["audio_base64"]))
        words = _words_from_alignment(data.get("alignment") or {})
    else:
        resp = requests.post(base, params={"output_format": "mp3_44100_128"}, headers=headers, json=body, timeout=300)
        if resp.status_code != 200:
            raise RuntimeError(f"ElevenLabs respondió {resp.status_code}: {resp.text[:500]}")
        mp3.write_bytes(resp.content)
    to_wav(mp3, out_wav)
    mp3.unlink(missing_ok=True)
    return words


def _words_from_alignment(al: dict) -> list[tuple[str, float, float]] | None:
    chars = al.get("characters") or []
    starts, ends = al.get("character_start_times_seconds") or [], al.get("character_end_times_seconds") or []
    if not chars or len(chars) != len(starts) or len(chars) != len(ends):
        return None
    words, buf, a, last = [], "", 0.0, 0.0
    for c, s, e in zip(chars, starts, ends):
        if c.isspace():
            if buf:
                words.append((buf, a, last))
                buf = ""
            continue
        if not buf:
            a = s
        buf += c
        last = e
    if buf:
        words.append((buf, a, last))
    return words


# --- Kokoro: voz gratis que funciona en el ordenador (https://huggingface.co/hexgrad/Kokoro-82M) -----------------
# La primera letra del nombre indica el idioma: a = inglés americano, b = británico, e = español, f = francés,
# i = italiano, p = portugués. La segunda, f/m = voz femenina o masculina.
KOKORO_VOICES = [
    ("am_michael", "Michael — americano, grave"), ("am_adam", "Adam — americano, profundo"), ("am_eric", "Eric — americano, suave"),
    ("am_onyx", "Onyx — americano, grave y oscuro"), ("am_fenrir", "Fenrir — americano, intenso"), ("am_liam", "Liam — americano, joven"),
    ("am_echo", "Echo — americano, cálido"), ("am_puck", "Puck — americano, vivo"),
    ("af_heart", "Heart — americana, cálida (la mejor)"), ("af_bella", "Bella — americana, expresiva"), ("af_nicole", "Nicole — americana, susurrada"),
    ("af_sarah", "Sarah — americana, clara"), ("af_sky", "Sky — americana, ligera"), ("af_nova", "Nova — americana, moderna"),
    ("af_river", "River — americana, tranquila"), ("af_aoede", "Aoede — americana, suave"), ("af_kore", "Kore — americana, firme"),
    ("bm_george", "George — británico, narrador"), ("bm_daniel", "Daniel — británico, sobrio"), ("bm_lewis", "Lewis — británico, grave"),
    ("bm_fable", "Fable — británico, cuentacuentos"), ("bf_emma", "Emma — británica, cálida"), ("bf_isabella", "Isabella — británica, elegante"),
    ("bf_alice", "Alice — británica, clara"), ("bf_lily", "Lily — británica, suave"),
    ("em_alex", "Alex — español"), ("ef_dora", "Dora — española"), ("ff_siwis", "Siwis — francesa"),
    ("im_nicola", "Nicola — italiano"), ("if_sara", "Sara — italiana"), ("pm_alex", "Alex — portugués"), ("pf_dora", "Dora — portuguesa"),
]
_SAMPLES = {"a": "Far beyond the last light of the city, a quiet story begins. Listen closely.",
            "b": "Far beyond the last light of the city, a quiet story begins. Listen closely.",
            "e": "Lejos de las luces de la ciudad, empieza una historia tranquila. Escucha con atención.",
            "f": "Loin des lumières de la ville, une histoire tranquille commence. Écoute bien.",
            "i": "Lontano dalle luci della città, comincia una storia tranquilla. Ascolta bene.",
            "p": "Longe das luzes da cidade, começa uma história tranquila. Escuta com atenção."}
_KOKORO: dict = {}
_KOKORO_LOCK = threading.Lock()


def kokoro_installed() -> bool:
    import importlib.util
    return importlib.util.find_spec("kokoro") is not None and importlib.util.find_spec("soundfile") is not None


def _kokoro_audio(text: str, voice: str):
    """Audio de Kokoro y los tiempos de cada fragmento (palabra o signo), o None si el idioma no los da."""
    import warnings
    warnings.filterwarnings("ignore", module="torch")  # avisos internos de PyTorch, inofensivos
    os.environ.setdefault("HF_HUB_VERBOSITY", "error")
    import numpy as np
    from kokoro import KPipeline
    lang = voice[:1] if voice[:1] in _SAMPLES else "a"
    with _KOKORO_LOCK:  # un solo uso a la vez (producción y muestras comparten el modelo)
        if lang not in _KOKORO:  # la primera vez descarga el modelo (~330 MB) y lo deja en caché
            _KOKORO[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
        chunks, tokens, offset = [], [], 0.0
        for r in _KOKORO[lang](text, voice=voice):
            audio = r.audio.numpy() if hasattr(r.audio, "numpy") else np.asarray(r.audio)
            toks = getattr(r, "tokens", None) or []
            if tokens is not None:
                if not toks or any(t.start_ts is None or t.end_ts is None for t in toks):
                    tokens = None
                else:
                    # el último fragmento de cada tramo cierra palabra aunque Kokoro no le ponga espacio
                    tokens += [(t.text, bool(t.whitespace) or k == len(toks) - 1, offset + t.start_ts, offset + t.end_ts)
                               for k, t in enumerate(toks)]
            chunks.append(audio)
            offset += len(audio) / 24000
        return np.concatenate(chunks), tokens


def _norm(w: str) -> str:
    return re.sub(r"[^0-9a-záéíóúüñàèìòùâêîôûçäöß]", "", w.lower())


def _align_words(text: str, tokens: list) -> list[tuple[str, float, float]] | None:
    """Junta los fragmentos de Kokoro en palabras y los empareja con las palabras del guion (mismo orden y número).
    Si no cuadran (Kokoro reescribió algo), devuelve None y la app estima los tiempos como antes."""
    merged, buf = [], None
    for txt, space, a, b in tokens:  # «meters» + «,» → «meters,»
        if buf is None:
            buf = [txt, a, b]
        else:
            buf[0] += txt
            buf[2] = b
        if space:
            merged.append(tuple(buf))
            buf = None
    if buf:
        merged.append(tuple(buf))
    words = text.split()
    out, j, misses = [], 0, 0
    for w in words:
        target = _norm(w)
        if not target:  # signo suelto («—»): sin duración propia
            if j < len(merged) and not _norm(merged[j][0]):
                j += 1
            t = out[-1][2] if out else 0.0
            out.append((w, t, t))
            continue
        while j < len(merged) and not _norm(merged[j][0]):
            j += 1
        if j >= len(merged):
            return None
        acc, a, b = "", merged[j][1], merged[j][2]
        while j < len(merged) and len(acc) < len(target):
            acc += _norm(merged[j][0])
            b = merged[j][2]
            j += 1
        if acc != target:
            misses += 1
        out.append((w, a, b))
    return out if misses <= max(2, len(words) // 20) else None


def _kokoro(text: str, out_wav: Path, voz: dict) -> list[tuple[str, float, float]] | None:
    """Genera la voz con Kokoro y devuelve los tiempos de cada palabra (o None si no se pueden sacar)."""
    if not kokoro_installed():
        raise RuntimeError("Kokoro no está instalado. Instálalo en Ajustes del canal > Voz del narrador.")
    import soundfile as sf
    raw = out_wav.with_name(out_wav.stem + "_raw.wav")
    audio, tokens = _kokoro_audio(text, voz.get("kokoro_voz") or "am_michael")
    sf.write(raw, audio, 24000)
    to_wav(raw, out_wav)
    raw.unlink(missing_ok=True)
    return _align_words(text, tokens) if tokens else None


def kokoro_preview(voice: str, cache: Path) -> Path:
    """Muestra corta de una voz de Kokoro (se genera una vez y se guarda)."""
    if voice not in dict(KOKORO_VOICES):
        raise ValueError("Voz desconocida")
    out = cache / f"kokoro_{voice}.wav"
    if not out.exists():
        import soundfile as sf
        cache.mkdir(parents=True, exist_ok=True)
        sf.write(out, _kokoro_audio(_SAMPLES.get(voice[:1], _SAMPLES["a"]), voice)[0], 24000)
    return out


# --- Piper: voces gratis que funcionan en el ordenador, con varias en alemán (https://github.com/OHF-Voice/piper1-gpl) --
# Las de Thorsten son del proyecto Thorsten-Voice (https://www.thorsten-voice.de), entrenadas solo en alemán.
# Cada voz se descarga una vez (20-110 MB) desde https://huggingface.co/rhasspy/piper-voices. «modelo:hablante»
# elige un hablante dentro de un modelo con varios (Thorsten emocional).
PIPER_VOICES = [
    ("de_DE-thorsten-high", "Thorsten — alemán, narrador (Thorsten-Voice, la mejor)", "de"),
    ("de_DE-thorsten-medium", "Thorsten — alemán, más ligera (Thorsten-Voice)", "de"),
    ("de_DE-thorsten_emotional-medium:neutral", "Thorsten emocional — alemán, neutro (Thorsten-Voice)", "de"),
    ("de_DE-thorsten_emotional-medium:sleepy", "Thorsten emocional — alemán, somnoliento, para dormir (Thorsten-Voice)", "de"),
    ("de_DE-thorsten_emotional-medium:whisper", "Thorsten emocional — alemán, susurrado (Thorsten-Voice)", "de"),
    ("de_DE-thorsten_emotional-medium:surprised", "Thorsten emocional — alemán, sorprendido (Thorsten-Voice)", "de"),
    ("de_DE-karlsson-low", "Karlsson — alemán, masculino", "de"),
    ("de_DE-pavoque-low", "Pavoque — alemán, masculino", "de"),
    ("de_DE-kerstin-low", "Kerstin — alemana, femenina", "de"),
    ("de_DE-ramona-low", "Ramona — alemana, femenina", "de"),
    ("de_DE-eva_k-x_low", "Eva — alemana, femenina (ligera)", "de"),
    ("es_ES-davefx-medium", "Dave — español de España, masculino", "es"),
    ("es_ES-sharvard-medium", "Sharvard — español de España", "es"),
    ("es_MX-ald-medium", "Ald — español de México, masculino", "es"),
    ("en_US-ryan-high", "Ryan — inglés americano, masculino", "en"),
    ("en_US-lessac-high", "Lessac — inglés americano, femenina", "en"),
    ("en_GB-alan-medium", "Alan — inglés británico, masculino", "en"),
]
PIPER_SAMPLES = {"de": "Weit hinter den letzten Lichtern der Stadt beginnt eine stille Geschichte. Hör genau zu.",
                 "es": _SAMPLES["e"], "en": _SAMPLES["a"]}
_PIPER_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/{fam}/{code}/{name}/{q}/{code}-{name}-{q}{ext}"
_PIPER: dict = {}
_PIPER_LOCK = threading.Lock()


def piper_installed() -> bool:
    import importlib.util
    return importlib.util.find_spec("piper") is not None


def piper_dir() -> Path:
    return settings.DATA / "voces_piper"


def piper_lang(voice: str) -> str:
    return voice[:2]


def _piper_model(model: str) -> Path:
    """Ruta del modelo .onnx; lo descarga la primera vez."""
    m = re.match(r"^([a-z]+)_([A-Z]+)-([^-]+)-(.+)$", model)
    if not m:
        raise ValueError(f"Voz de Piper desconocida: {model}")
    out = piper_dir() / f"{model}.onnx"
    if out.exists() and out.with_suffix(".onnx.json").exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    fam, code, name, q = m.group(1), f"{m.group(1)}_{m.group(2)}", m.group(3), m.group(4)
    for ext in (".onnx.json", ".onnx"):  # el .onnx al final: si existe, la descarga terminó
        dest = piper_dir() / f"{model}{ext}"
        tmp = dest.with_name(dest.name + ".part")
        with requests.get(_PIPER_URL.format(fam=fam, code=code, name=name, q=q, ext=ext), stream=True, timeout=60) as r:
            if r.status_code != 200:
                raise RuntimeError(f"No se pudo descargar la voz {model} ({r.status_code})")
            with open(tmp, "wb") as f:
                for block in r.iter_content(1 << 20):
                    f.write(block)
        tmp.replace(dest)
    return out


def _piper_voice(model: str):
    try:
        from piper_tts import PiperVoice
    except ImportError:
        from piper import PiperVoice
    if model not in _PIPER:
        path = _piper_model(model)
        _PIPER[model] = PiperVoice.load(str(path), config_path=str(path) + ".json")
    return _PIPER[model]


def _piper_audio(text: str, voice: str, speed: float = 1.0):
    """Audio de Piper frase a frase y los tiempos de cada palabra (repartidos dentro de cada frase)."""
    import numpy as np
    try:
        from piper_tts import SynthesisConfig
    except ImportError:
        from piper import SynthesisConfig
    model, _, speaker = voice.partition(":")
    with _PIPER_LOCK:
        pv = _piper_voice(model)
        rate = pv.config.sample_rate
        sid = pv.config.speaker_id_map.get(speaker) if speaker else None
        cfg = SynthesisConfig(speaker_id=sid, length_scale=1.0 / max(0.5, min(2.0, speed or 1.0)))
        # frases: grupos de palabras del guion que terminan en . ! ? … (así los tiempos cuadran palabra a palabra)
        sentences, buf = [], []
        for w in text.split():
            buf.append(w)
            if re.search(r"[.!?…:;][\"”’)»]*$", w):
                sentences.append(buf)
                buf = []
        if buf:
            sentences.append(buf)
        pause = np.zeros(int(rate * 0.35), dtype=np.float32)
        audio, words, t = [], [], 0.0
        for k, ws in enumerate(sentences):
            parts = [c.audio_float_array for c in pv.synthesize(" ".join(ws), syn_config=cfg)]
            a = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
            d = len(a) / rate
            weights = [len(_norm(w)) + 1 for w in ws]
            total, acc = sum(weights) or 1, 0.0
            for w, wt in zip(ws, weights):  # reparto por longitud dentro de la frase (sin el silencio de los bordes)
                a0 = t + 0.05 + (d - 0.1) * acc / total
                acc += wt
                words.append((w, round(a0, 3), round(t + 0.05 + (d - 0.1) * acc / total, 3)))
            audio.append(a)
            t += d
            if k < len(sentences) - 1:
                audio.append(pause)
                t += len(pause) / rate
        return (np.concatenate(audio) if audio else np.zeros(rate // 2, dtype=np.float32)), rate, words


def _piper(text: str, out_wav: Path, voz: dict) -> list[tuple[str, float, float]] | None:
    if not piper_installed():
        raise RuntimeError("Piper no está instalado. Instálalo en Ajustes del canal > Voz del narrador.")
    import soundfile as sf
    raw = out_wav.with_name(out_wav.stem + "_raw.wav")
    audio, rate, words = _piper_audio(text, voz.get("piper_voz") or "de_DE-thorsten-high", float(voz.get("piper_velocidad") or 1.0))
    sf.write(raw, audio, rate)
    to_wav(raw, out_wav)
    raw.unlink(missing_ok=True)
    return words


def piper_preview(voice: str, cache: Path, speed: float = 1.0) -> Path:
    """Muestra corta de una voz de Piper (se genera una vez y se guarda)."""
    if voice not in {v for v, _, _ in PIPER_VOICES}:
        raise ValueError("Voz desconocida")
    out = cache / f"piper_{voice.replace(':', '_')}_{speed:.2f}.wav"
    if not out.exists():
        import soundfile as sf
        cache.mkdir(parents=True, exist_ok=True)
        audio, rate, _ = _piper_audio(PIPER_SAMPLES.get(piper_lang(voice), PIPER_SAMPLES["en"]), voice, speed)
        sf.write(out, audio, rate)
    return out


def list_voices() -> list[dict]:
    """Voces de tu cuenta de ElevenLabs (consultarlas es gratis)."""
    key = settings.get("elevenlabs_key")
    if not key:
        return []
    r = requests.get("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": key}, timeout=20)
    r.raise_for_status()
    out = []
    for v in r.json().get("voices", []):
        labels = v.get("labels") or {}
        out.append({"id": v["voice_id"], "nombre": v.get("name", ""), "preview": v.get("preview_url") or "",
                    "info": " · ".join(x for x in (labels.get("gender"), labels.get("accent"), labels.get("age"),
                                                   labels.get("description") or labels.get("use_case")) if x)})
    return sorted(out, key=lambda x: x["nombre"].lower())


def _placeholder(text: str, out_wav: Path) -> None:
    """Tono suave con la duración aproximada de la locución (2,5 palabras/segundo). Solo para probar."""
    seconds = max(2.0, len(text.split()) / 2.5)
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}",
         "-af", "volume=0.05", "-ar", "44100", "-ac", "2", str(out_wav)])
