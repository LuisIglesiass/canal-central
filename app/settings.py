"""Ajustes globales de la app (claves de API, tema, calidad de render), guardados en datos/ajustes.json.

Todo lo que es de un canal concreto (voz, estilo, calendario...) vive en channels.py."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("CANAL_CENTRAL_DATOS", ROOT / "datos")).expanduser()
CHANNELS_DIR = DATA / "canales"
CACHE_DIR = DATA / "cache"
TRASH_DIR = DATA / "papelera"
FONTS_DIR = DATA / "fuentes"  # tipografías propias (.ttf / .otf) que aparecen en el selector de fuentes
CLIENT_SECRET = DATA / "google_client_secret.json"  # credencial OAuth de Google Cloud (una para todos los canales)
FILE = DATA / "ajustes.json"

DEFAULTS: dict = {
    # claves (ElevenLabs es la única de pago; Pexels y Pixabay son gratis)
    "elevenlabs_key": "",
    "pexels_key": "",
    "pixabay_key": "",
    # aspecto de la app
    "tema": "oscuro",  # oscuro | claro
    "acento": "#8b7cff",
    # render
    "fps": 25,
    "x264_preset": "veryfast",
    "zoom_suave": True,
    "whisper": False,
    "guardar_temporales": False,
    # al terminar de subir a YouTube un proyecto entero, borra sus vídeos y archivos de trabajo del ordenador
    "borrar_tras_subir": True,
    "nasa_max_mb": 250,
    "video_max_mb": 300,
    "short_max_segundos": 58,
    "solo_shorts_max_segundos": 179,
    # aviso sonoro cuando termina un vídeo (sonidos de macOS); "" = sin sonido
    "sonido_fin": "Asterisco" if os.name == "nt" else "Glass",
    # meta de visualizaciones al mes entre todos los canales (para el Resumen)
    "meta_vistas_mes": 500000,
}
SECRET_KEYS = ("elevenlabs_key", "pexels_key", "pixabay_key")

_lock = threading.Lock()


def ensure_dirs() -> None:
    for d in (DATA, CHANNELS_DIR, CACHE_DIR, FONTS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def load() -> dict:
    data = dict(DEFAULTS)
    if FILE.exists():
        try:
            data.update(json.loads(FILE.read_text(encoding="utf-8")))
        except ValueError:
            pass
    return data


def get(key: str):
    return load().get(key, DEFAULTS.get(key))


def save(changes: dict) -> dict:
    with _lock:
        data = load()
        for k, v in changes.items():
            if k in DEFAULTS:
                data[k] = v.strip() if isinstance(v, str) else v
        ensure_dirs()
        FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data


def public() -> dict:
    """Ajustes para la interfaz: las claves nunca se envían enteras, solo si existen y sus 4 últimos caracteres."""
    data = load()
    for k in SECRET_KEYS:
        v = data.get(k) or ""
        data[k] = {"set": bool(v), "end": v[-4:] if len(v) > 8 else ""}
    data["google_client_secret"] = CLIENT_SECRET.exists()
    return data
