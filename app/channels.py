"""Canales: cada uno es una carpeta en datos/canales/<id>/ con su perfil (canal.json), su música,
sus imágenes propias, sus instrucciones de GPT, su conexión con YouTube y sus proyectos.

    datos/canales/quiet-cosmos/
        canal.json            perfil: nombre, voz, estilo, calendario...
        gpt/guionista.txt     instrucciones del GPT guionista (se copian desde la app)
        gpt/ideas.txt         instrucciones del GPT de ideas
        musica/               pistas (y «<pista>.credit.txt» con el crédito si la licencia lo pide)
        imagenes_locales/     clips y fotos propios
        recursos/             logo y presentador del canal (logo.png, presentador.png)
        youtube_token.json    autorización de YouTube de este canal
        proyectos/            un vídeo por carpeta (o la carpeta que indique carpetas.proyectos)
"""
from __future__ import annotations

import copy
import json
import re
import shutil
import threading
import unicodedata
from pathlib import Path

from . import presets, settings

# Perfil completo con sus valores por defecto. Lo que falte en un canal.json se toma de aquí.
BASE: dict = {
    "nombre": "",
    "nicho": "",                 # en inglés, para el GPT: «space and astronomy»
    "descripcion_canal": "",     # en inglés, para los prompts de miniatura: «calm space documentary channel»
    "idioma": "en",
    "color": "#8b7cff",          # color del canal en la app
    "plantilla": "general",
    "voz": {
        "proveedor": "elevenlabs",  # elevenlabs | kokoro | piper | prueba
        "voice_id": "JBFqnCBsd6RMkjVDRZzb",
        "voice_nombre": "George",
        "modelo": "eleven_multilingual_v2",
        "estabilidad": 0.5,
        "similitud": 0.75,
        "kokoro_voz": "am_michael",
        "kokoro_idioma": "a",
        "piper_voz": "de_DE-thorsten-high",   # voces gratis con alemán (Thorsten-Voice y otras)
        "piper_velocidad": 1.0,               # 0.8 = más lenta y tranquila
    },
    "estilo": {
        "acento": "#9eccff",          # palabra que se está diciendo (Shorts) y nombres propios (vídeo largo)
        "acento_rotulos": "#f2c46d",  # rótulos de capítulo
        "acento_suave": "",           # lugar y fecha del rótulo (vacío = mezcla de acento y texto)
        "texto": "#f0f4fc",
        "sombra": "#040712",          # placas y sombras detrás del texto
        "fuente_subtitulos": "Avenir Next Demi Bold",
        "tamano_subtitulos": 100,     # %
        "fuente_titulos": "Arial Bold",
        "fuente_rotulo": "Arial Bold",
        "fuente_lugar": "Arial Bold",
        "rotulo": "moderno",          # moderno | clasico
        "numeros": "arabigos",        # arabigos | romanos
        "ornamento": "estrella",      # estrella | rombo | ninguno (bajo los subtítulos del vídeo largo)
        "etalonaje": "neutro",        # neutro | calido | frio
        "capa": "ninguna",            # estrellas | destellos | ninguna
        "transiciones": "suaves",     # suaves | variadas
        "grano": False,
        "subtitulos_largo": True,
    },
    "montaje": {
        "segundos_plano": 6,
        "segundos_plano_short": 3.8,
        "proporcion_video": 0.5,      # parte de los planos que intenta que sea vídeo real
        "transicion": 0.8,
        "volumen_musica": 0.10,
        "rotulos_capitulo": True,
        "portada": False,            # título del vídeo en grande al principio
        "portada_capitulo": True,    # mostrar el primer capítulo debajo del título en la portada
        "calidad_crf": 20,            # 18 = mejor calidad y archivo más grande, 23 = más ligero
        "destellos": 0.33,            # con capa «destellos»: parte de los cortes con destello de luz
    },
    "fuentes": {
        "imagenes": ["pexels", "pixabay", "wikimedia", "local"],
        "videos": ["local_match", "pexels", "pixabay", "local"],
        "filtro_moderno": False,      # historia: descarta planos de stock modernos y usa archivo para nombres propios
        "busqueda_relleno": "landscape",
    },
    "publicacion": {
        "hashtags": "#shorts",
        "categoria": "27",            # 27 = Educación, 28 = Ciencia y tecnología
        "miniatura_estilo": ("Style: cinematic, photorealistic, ultra sharp, high contrast, dark background with a warm "
                             "accent light. One single clear subject, large, filling about 60% of the frame, placed on the "
                             "right side. Strong rim light. No clutter, no extra text, no logos, no watermarks. Must still "
                             "read clearly when shrunk to a small phone thumbnail."),
        "miniatura_escala": "a small human silhouette",
        "zona": "Europe/Berlin",
        "modo": "diario",             # diario = una publicación cada día | semanal = vídeo largo un día fijo + Shorts
        "dia": 3,                     # 0 = lunes ... 6 = domingo (solo en modo semanal)
        "hora": "21:00",
        "hora_shorts": "17:00",
        "dias_shorts": [2, 4, 6],
        "cada_dias_shorts": 1,
        # otros idiomas: al subir, YouTube recibe título y descripción traducidos (los ve cada uno en su idioma)
        "traducir_activo": True,
        "traducir": ["es", "pt", "fr", "de", "hi", "id", "ja", "ko"],
    },
    "carpetas": {"proyectos": "", "exportar": ""},
    # recursos fijos (archivos en recursos/, ver recursos.py): presentador con [PRESENTER] y logo de cierre
    "recursos": {"presentador_nombre": "", "marca_nombre": "", "logo_cierre": "auto", "segundos_logo": 3.5},
    # vídeos por escenas (app/tecno.py): cabecera, marca del cierre y diccionario de pronunciación
    "tecno": {"cabecera": "", "moneda": "€", "pronunciacion": {},
              "marca": {"nombre": "", "claim": "", "puntos": [], "dato": "", "dato_pie": "", "boton": "", "url": ""}},
    "youtube": {"canal_id": "", "titulo": "", "miniatura": "", "url": ""},
    # guía del nicho (sale de la plantilla): RPM orientativo, duración, nombres, voz, música, riesgos
    "guia": {},
}

PRESETS = presets.PRESETS  # plantillas para crear canales (ver presets.py)

LANGS = {"en": "English", "es": "Spanish", "de": "German", "fr": "French", "it": "Italian", "pt": "Portuguese"}
TEMPLATES = Path(__file__).parent / "plantillas"
_lock = threading.Lock()


def slugify(text: str, fallback: str = "canal") -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:50] or fallback


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


class Channel:
    def __init__(self, cid: str) -> None:
        self.id = cid
        self.dir = settings.CHANNELS_DIR / cid
        self.file = self.dir / "canal.json"
        raw = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}
        self.data = _merge(BASE, raw)
        if "portada" not in (raw.get("montaje") or {}):  # canales anteriores a la opción: se mantiene lo que ya hacían
            self.data["montaje"]["portada"] = bool(self.data["estilo"].get("rotulo") == "clasico" and self.data["montaje"].get("rotulos_capitulo"))

    # --- datos ------------------------------------------------------------------------
    @property
    def name(self) -> str:
        return self.data["nombre"] or self.id

    @property
    def voz(self) -> dict:
        return self.data["voz"]

    @property
    def estilo(self) -> dict:
        return self.data["estilo"]

    @property
    def montaje(self) -> dict:
        return self.data["montaje"]

    @property
    def fuentes(self) -> dict:
        return self.data["fuentes"]

    @property
    def pub(self) -> dict:
        return self.data["publicacion"]

    def save(self) -> None:
        with _lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    def update(self, changes: dict) -> None:
        changes = {k: v for k, v in changes.items() if k in BASE and k != "youtube"}
        self.data = _merge(self.data, changes)
        self.save()

    # --- carpetas ---------------------------------------------------------------------
    @property
    def projects_dir(self) -> Path:
        custom = (self.data["carpetas"].get("proyectos") or "").strip()
        return Path(custom).expanduser() if custom else self.dir / "proyectos"

    @property
    def export_dir(self) -> Path:
        custom = (self.data["carpetas"].get("exportar") or "").strip()
        return Path(custom).expanduser() if custom else Path.home() / "Documents" / "Canal Central" / self.name

    @property
    def music_dir(self) -> Path:
        return self.dir / "musica"

    @property
    def local_dir(self) -> Path:
        return self.dir / "imagenes_locales"

    @property
    def gpt_dir(self) -> Path:
        return self.dir / "gpt"

    @property
    def token_file(self) -> Path:
        return self.dir / "youtube_token.json"

    def ensure_dirs(self) -> None:
        for d in (self.dir, self.music_dir, self.local_dir, self.gpt_dir, self.projects_dir):
            d.mkdir(parents=True, exist_ok=True)

    def music_tracks(self) -> list[Path]:
        if not self.music_dir.exists():
            return []
        return sorted(p for p in self.music_dir.iterdir() if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg"})

    # --- instrucciones del GPT -----------------------------------------------------------
    def gpt_text(self, kind: str) -> str:
        f = self.gpt_dir / f"{kind}.txt"
        return f.read_text(encoding="utf-8") if f.exists() else ""

    def set_gpt_text(self, kind: str, text: str) -> None:
        self.gpt_dir.mkdir(parents=True, exist_ok=True)
        (self.gpt_dir / f"{kind}.txt").write_text(text.strip() + "\n", encoding="utf-8")

    def summary(self) -> dict:
        return {"id": self.id, "nombre": self.name, "color": self.data["color"], "nicho": self.data["nicho"],
                "youtube": self.data["youtube"].get("titulo") or "", "conectado": self.token_file.exists(),
                "miniatura": self.data["youtube"].get("miniatura") or ""}


def gpt_from_template(kind: str, ch: Channel, preset: str | None = None) -> str:
    p = {**presets.D25, **PRESETS.get(preset or ch.data.get("plantilla") or "general", PRESETS["general"])["gpt"]}
    values = {"nombre": ch.name, "nicho": ch.data["nicho"] or "its topic", "idioma_nombre": LANGS.get(ch.data["idioma"], "English"),
              "narrador": p["narrador"], "temas_ejemplo": p["temas_ejemplo"], "material_gratis": p["material_gratis"],
              "pautas_visuales": p.get("pautas_visuales", ""), "pautas_extra": p.get("pautas_extra", ""),
              "ideas_extra": ("- " + p["ideas_extra"]) if p.get("ideas_extra") else "", "duracion": p["duracion"], "palabras": p["palabras"],
              "max_chars": p["max_chars"], "secciones": p["secciones"]}
    own = TEMPLATES / f"{kind}_{p['plantilla']}.txt" if p.get("plantilla") else None
    text = (own if own and own.exists() else TEMPLATES / f"{kind}.txt").read_text(encoding="utf-8")
    for k, v in values.items():
        text = text.replace("{" + k + "}", v)
    return re.sub(r"\n{3,}", "\n\n", text)


def list_channels() -> list[Channel]:
    if not settings.CHANNELS_DIR.exists():
        return []
    out = [Channel(p.name) for p in sorted(settings.CHANNELS_DIR.iterdir()) if (p / "canal.json").exists()]
    return sorted(out, key=lambda c: c.data.get("orden", 99))


def get(cid: str) -> Channel:
    if not re.fullmatch(r"[a-z0-9-]+", cid or "") or not (settings.CHANNELS_DIR / cid / "canal.json").exists():
        raise KeyError(cid)
    return Channel(cid)


def create(name: str, preset: str = "general", nicho: str = "", idioma: str = "en", color: str = "") -> Channel:
    settings.ensure_dirs()
    base = slugify(name)
    cid, n = base, 2
    while (settings.CHANNELS_DIR / cid).exists():
        cid = f"{base}-{n}"
        n += 1
    p = PRESETS.get(preset, PRESETS["general"])
    data = {k: v for k, v in p.items() if k in BASE}
    data.update({"nombre": name.strip(), "plantilla": preset, "idioma": idioma, "orden": len(list_channels())})
    if nicho:
        data["nicho"] = nicho.strip()
    if color:
        data["color"] = color
    ch = Channel(cid)
    ch.data = _merge(BASE, data)
    if "portada" not in (data.get("montaje") or {}):  # el estilo clásico empieza con la portada del título
        ch.data["montaje"]["portada"] = bool(ch.data["estilo"].get("rotulo") == "clasico" and ch.data["montaje"].get("rotulos_capitulo"))
    ch.ensure_dirs()
    ch.save()
    for kind in ("guionista", "ideas"):
        ch.set_gpt_text(kind, gpt_from_template(kind, ch, preset))
    return ch


def remove(ch: Channel) -> Path:
    """Mueve la carpeta del canal a datos/papelera/ (no se borra nada). Una carpeta de proyectos externa no se toca."""
    settings.TRASH_DIR.mkdir(parents=True, exist_ok=True)
    dest = settings.TRASH_DIR / ch.id
    n = 2
    while dest.exists():
        dest = settings.TRASH_DIR / f"{ch.id}-{n}"
        n += 1
    shutil.move(str(ch.dir), str(dest))
    return dest
