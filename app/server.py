"""Servidor local de Canal Central: http://localhost:8770 (solo accesible desde este ordenador)."""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from . import channels, export, presets, media, pipeline, propio, recursos, schedule, settings, style, tecno, translate, tts, updater, youtube
from .script_parser import ScriptError

settings.ensure_dirs()
pipeline.recover_interrupted()
app = FastAPI(title="Canal Central")
# solo se responde a «localhost»: evita que una web externa hable con la app a través de trucos de DNS
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
STATIC = Path(__file__).parent / "static"


# --- cifras automáticas ------------------------------------------------------------------------
AUTO_CIFRAS_HORAS = 6  # cada cuánto se piden solas las cifras a YouTube mientras la app está abierta
_auto_cifras = {"ultima": 0.0, "proxima": 0.0}


def refresh_all_stats() -> None:
    """Pide a YouTube las cifras de cada canal conectado: el total al momento (foto del día) y las vistas por día de
    YouTube Analytics, que sobrescriben las estimadas en cuanto YouTube las confirma (1-3 días de retraso)."""
    for ch in channels.list_channels():
        if not ch.token_file.exists():
            continue
        try:
            youtube.sync_analytics(ch, force=True)  # primero: así stats() no la repite
            youtube.stats(ch, refresh=True)
        except Exception as e:  # un canal sin conexión o sin cupo no debe parar a los demás
            print(f"[cifras] {ch.id}: {str(e)[:160]}", flush=True)
    _auto_cifras["ultima"] = time.time()


def _auto_cifras_loop() -> None:
    time.sleep(20)  # deja arrancar la app primero
    while True:
        _auto_cifras["proxima"] = time.time() + AUTO_CIFRAS_HORAS * 3600
        try:
            refresh_all_stats()
        except Exception as e:
            print(f"[cifras] {str(e)[:160]}", flush=True)
        time.sleep(AUTO_CIFRAS_HORAS * 3600)


@app.on_event("startup")
def _start_auto_cifras() -> None:
    if not os.environ.get("CANAL_CENTRAL_SIN_AUTO"):
        threading.Thread(target=_auto_cifras_loop, daemon=True, name="auto-cifras").start()


# --- modelos ---------------------------------------------------------------------------------
class ScriptIn(BaseModel):
    script: str
    tts: Optional[str] = None
    mode: Optional[str] = None  # «shorts» = solo Shorts sueltos · «propio» = tu vídeo + voz y música
    title: str = ""  # «Mi vídeo»: título si el guion es texto normal sin TITLE:
    own: Optional[Dict[str, Any]] = None  # «Mi vídeo»: subtitulos, musica, ajuste


class ChannelIn(BaseModel):
    nombre: str
    plantilla: str = "general"
    nicho: str = ""
    idioma: str = "en"
    color: str = ""


class GptIn(BaseModel):
    guionista: Optional[str] = None
    ideas: Optional[str] = None


class StatusIn(BaseModel):
    state: Optional[str] = None  # None | "scheduled" | "published"


class ShortIn(BaseModel):
    upload: bool = True


class ScheduleIn(BaseModel):
    items: List[str]


class PieceDateIn(BaseModel):
    n: int = 0          # 0 = vídeo largo, k = Short k (en «Solo Shorts», k = Short k también)
    iso: str            # nueva fecha y hora
    youtube_id: str = ""  # para lo programado solo en YouTube (sin proyecto)


class ReorderIn(BaseModel):
    desde: str
    incluir_subidos: bool = False
    aplicar: bool = False


class ArchiveIn(BaseModel):
    archived: bool = True


class UploadIn(BaseModel):
    privacy: str = "private"
    publish_at: Optional[str] = None
    shorts: bool = True
    synthetic: bool = False


class SecretIn(BaseModel):
    json_text: str


class OrderIn(BaseModel):
    ids: List[str]


# --- utilidades ------------------------------------------------------------------------------
def _ch(cid: str) -> channels.Channel:
    try:
        return channels.get(cid)
    except KeyError:
        raise HTTPException(404, "Canal no encontrado")


def _folder(ch: channels.Channel, pid: str) -> Path:
    try:
        return pipeline.project_folder(ch, pid)
    except FileNotFoundError:
        raise HTTPException(404, "Proyecto no encontrado")


def _open(path: Path) -> None:
    opener = "open" if sys.platform == "darwin" else "explorer" if sys.platform == "win32" else "xdg-open"
    try:
        subprocess.Popen([opener, str(path)])
    except Exception:
        pass


def _meta(folder: Path) -> tuple[Path, dict]:
    f = folder / "subida" / "metadatos.json"
    if not f.exists():
        raise HTTPException(400, "El vídeo aún no está terminado")
    return f, json.loads(f.read_text(encoding="utf-8"))


# --- páginas ---------------------------------------------------------------------------------
@app.get("/")
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/favicon.svg")
@app.get("/favicon.ico")
def favicon():
    return FileResponse(STATIC / "favicon.svg", media_type="image/svg+xml")


# --- ajustes globales ------------------------------------------------------------------------
@app.get("/api/settings")
def get_settings():
    data = settings.public()
    data["ffmpeg"] = media.available()
    data["presets"] = presets.catalog()
    try:
        data["version"] = (settings.ROOT / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        data["version"] = "desarrollo"
    data["idiomas"] = channels.LANGS
    data["idiomas_traduccion"] = translate.LANGS
    return data


@app.put("/api/settings")
def put_settings(body: Dict[str, Any]):
    settings.save(body)
    return settings.public()


@app.post("/api/settings/google")
def put_google_secret(body: SecretIn):
    try:
        return youtube.save_client_secret(body.json_text)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/settings/test/{name}")
def test_key(name: str):
    """Comprueba que una clave funciona (consultas que no gastan créditos)."""
    try:
        if name == "elevenlabs":
            key = settings.get("elevenlabs_key")
            r = requests.get("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": key}, timeout=15) if key else None
        elif name == "pexels":
            key = settings.get("pexels_key")
            r = requests.get("https://api.pexels.com/v1/search", params={"query": "nature", "per_page": 1},
                             headers={"Authorization": key}, timeout=15) if key else None
        elif name == "pixabay":
            key = settings.get("pixabay_key")
            r = requests.get("https://pixabay.com/api/", params={"key": key, "q": "nature", "per_page": 3}, timeout=15) if key else None
        else:
            raise HTTPException(404, "Clave desconocida")
    except requests.RequestException as e:
        return {"ok": False, "detalle": f"No se pudo conectar ({type(e).__name__}). ¿Hay internet?"}
    if r is None:
        return {"ok": False, "detalle": "Aún no has puesto esta clave."}
    if r.status_code in (401, 403):
        return {"ok": False, "detalle": "La clave no es válida: revisa que la has copiado entera, sin espacios."}
    if r.status_code != 200:
        return {"ok": False, "detalle": f"El servicio respondió {r.status_code}. Prueba de nuevo en un minuto."}
    return {"ok": True, "detalle": "La clave funciona."}


@app.get("/api/elevenlabs")
def elevenlabs_info():
    """Voces de la cuenta y caracteres que quedan este mes (consultarlo es gratis)."""
    key = settings.get("elevenlabs_key")
    if not key:
        return {"ok": False, "voices": [], "error": "Sin clave"}
    try:
        voices = tts.list_voices()
        sub = requests.get("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": key}, timeout=15)
        info = sub.json() if sub.ok else {}
        return {"ok": True, "voices": voices, "used": info.get("character_count"), "limit": info.get("character_limit"),
                "reset": info.get("next_character_count_reset_unix"), "plan": info.get("tier")}
    except Exception as e:
        return {"ok": False, "voices": [], "error": str(e)[:200]}


_kokoro_install: dict = {"state": None, "error": None}


@app.get("/api/kokoro")
def kokoro_info():
    return {"installed": tts.kokoro_installed(), "installing": _kokoro_install["state"] == "installing",
            "error": _kokoro_install["error"], "voices": [{"id": k, "nombre": v} for k, v in tts.KOKORO_VOICES]}


@app.post("/api/kokoro/install")
def kokoro_install():
    """Instala Kokoro (voz gratis local, ~1 GB) en segundo plano."""
    if tts.kokoro_installed() or _kokoro_install["state"] == "installing":
        return kokoro_info()

    def work():
        _kokoro_install.update(state="installing", error=None)
        cmds = [[sys.executable, "-m", "pip", "install", "-q", "kokoro", "soundfile"]]
        uv = shutil.which("uv") or str(Path.home() / ".local/bin/uv")
        cmds.append([uv, "pip", "install", "--python", sys.executable, "-q", "kokoro", "soundfile"])
        err = ""
        for cmd in cmds:
            try:
                res = subprocess.run(cmd, capture_output=True, text=True)
            except OSError as e:
                err = str(e)
                continue
            if res.returncode == 0:
                import importlib
                importlib.invalidate_caches()
                _kokoro_install.update(state="done", error=None)
                return
            err = (res.stderr or res.stdout)[-400:]
        _kokoro_install.update(state="error", error=err or "No se pudo instalar Kokoro")

    threading.Thread(target=work, daemon=True).start()
    return {**kokoro_info(), "installing": True}


@app.get("/api/kokoro/preview/{voice}")
def kokoro_preview(voice: str):
    if not tts.kokoro_installed():
        raise HTTPException(400, "Kokoro no está instalado")
    try:
        return FileResponse(tts.kokoro_preview(voice, settings.CACHE_DIR / "voces"), media_type="audio/wav")
    except ValueError as e:
        raise HTTPException(404, str(e))


_piper_install: dict = {"state": None, "error": None}


@app.get("/api/piper")
def piper_info():
    have = {f.name[:-5] for f in tts.piper_dir().glob("*.onnx")} if tts.piper_dir().exists() else set()
    return {"installed": tts.piper_installed(), "installing": _piper_install["state"] == "installing",
            "error": _piper_install["error"],
            "voices": [{"id": k, "nombre": v, "idioma": lang, "descargada": k.split(":")[0] in have} for k, v, lang in tts.PIPER_VOICES]}


@app.post("/api/piper/install")
def piper_install():
    """Instala Piper (voces gratis locales, con alemán; ~100 MB) en segundo plano."""
    if tts.piper_installed() or _piper_install["state"] == "installing":
        return piper_info()

    def work():
        _piper_install.update(state="installing", error=None)
        pkgs = ["piper-tts>=1.3", "soundfile"]
        uv = shutil.which("uv") or str(Path.home() / ".local/bin/uv")
        err = ""
        for cmd in ([sys.executable, "-m", "pip", "install", "-q", *pkgs], [uv, "pip", "install", "--python", sys.executable, "-q", *pkgs]):
            try:
                res = subprocess.run(cmd, capture_output=True, text=True)
            except OSError as e:
                err = str(e)
                continue
            if res.returncode == 0:
                import importlib
                importlib.invalidate_caches()
                _piper_install.update(state="done", error=None)
                return
            err = (res.stderr or res.stdout)[-400:]
        _piper_install.update(state="error", error=err or "No se pudo instalar Piper")

    threading.Thread(target=work, daemon=True).start()
    return {**piper_info(), "installing": True}


@app.get("/api/piper/preview/{voice}")
def piper_preview(voice: str, speed: float = 1.0):
    if not tts.piper_installed():
        raise HTTPException(400, "Piper no está instalado")
    try:
        return FileResponse(tts.piper_preview(voice, settings.CACHE_DIR / "voces", speed), media_type="audio/wav")
    except ValueError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        raise HTTPException(502, f"No se pudo generar la muestra: {str(e)[:200]}")


@app.get("/api/sounds")
def sounds():
    return media.sounds()


@app.post("/api/sounds/{name}")
def test_sound(name: str):
    media.play_sound(name)
    return {"ok": True}


@app.get("/api/fonts")
def fonts():
    return style.available()


@app.post("/api/fonts/open")
def open_fonts():
    settings.FONTS_DIR.mkdir(parents=True, exist_ok=True)
    _open(settings.FONTS_DIR)
    return {"ok": True}


# --- canales ---------------------------------------------------------------------------------
@app.get("/api/channels")
def list_channels():
    return [{**c.summary(), "sin_ver": pipeline.unseen_count(c)} for c in channels.list_channels()]


@app.post("/api/channels")
def create_channel(body: ChannelIn):
    if not body.nombre.strip():
        raise HTTPException(400, "Ponle un nombre al canal")
    ch = channels.create(body.nombre, body.plantilla, body.nicho, body.idioma, body.color)
    return ch.summary()


@app.post("/api/channels/order")
def order_channels(body: OrderIn):
    for n, cid in enumerate(body.ids):
        ch = _ch(cid)
        ch.data["orden"] = n
        ch.save()
    return {"ok": True}


@app.get("/api/channels/{cid}")
def get_channel(cid: str):
    ch = _ch(cid)
    return {"id": ch.id, **ch.data, "rutas": {"proyectos": str(ch.projects_dir), "exportar": str(ch.export_dir),
            "musica": str(ch.music_dir), "imagenes": str(ch.local_dir)},
            "musica": [{"nombre": p.stem, "credito": p.with_suffix(".credit.txt").exists()} for p in ch.music_tracks()],
            "youtube_estado": youtube.status(ch), "recursos_archivos": recursos.info(ch)}


@app.put("/api/channels/{cid}")
def put_channel(cid: str, body: Dict[str, Any]):
    ch = _ch(cid)
    ch.update(body)
    return get_channel(cid)


@app.delete("/api/channels/{cid}")
def delete_channel(cid: str):
    ch = _ch(cid)
    if any(p["running"] for p in pipeline.list_projects(ch)):
        raise HTTPException(400, "Hay un vídeo de este canal produciéndose. Espera a que termine.")
    dest = channels.remove(ch)
    return {"where": str(dest)}


@app.get("/api/channels/{cid}/recursos/{kind}")
def get_resource(cid: str, kind: str):
    f = recursos.file(_ch(cid), kind)
    if not f:
        raise HTTPException(404, "Sin archivo")
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@app.put("/api/channels/{cid}/recursos/{kind}")
async def put_resource(cid: str, kind: str, request: Request, x_filename: str = Header("")):
    """Sube el logo o la imagen del presentador (cuerpo = el archivo tal cual; nombre en la cabecera X-Filename)."""
    ch = _ch(cid)
    data = await request.body()
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(400, "La imagen es demasiado grande (máximo 25 MB)")
    try:
        recursos.save(ch, kind, data, x_filename)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"recursos_archivos": recursos.info(ch)}


@app.delete("/api/channels/{cid}/recursos/{kind}")
def delete_resource(cid: str, kind: str):
    ch = _ch(cid)
    if kind not in recursos.KINDS:
        raise HTTPException(404, "Recurso desconocido")
    recursos.remove(ch, kind)
    return {"recursos_archivos": recursos.info(ch)}


@app.post("/api/channels/{cid}/open/{what}")
def open_channel_folder(cid: str, what: str):
    ch = _ch(cid)
    path = {"musica": ch.music_dir, "imagenes": ch.local_dir, "proyectos": ch.projects_dir,
            "exportar": ch.export_dir}.get(what)
    if not path:
        raise HTTPException(404, "Carpeta desconocida")
    path.mkdir(parents=True, exist_ok=True)
    _open(path)
    return {"ok": True}


@app.get("/api/channels/{cid}/style-preview")
def style_preview(cid: str, kind: str = "card", t: str = ""):
    """Muestra del estilo del canal: rótulo de capítulo o subtítulos, sobre un fondo de prueba."""
    from PIL import Image, ImageOps
    from . import captions, render
    ch = _ch(cid)
    rc = render.RenderCtx(ch)
    tmp = settings.CACHE_DIR / f"preview_{cid}"
    tmp.mkdir(parents=True, exist_ok=True)
    vertical = kind == "short"
    w, h = (1080, 1920) if vertical else (1920, 1080)
    bg = Image.new("RGB", (w, h), rc.look.ink)
    # una foto de prueba si el canal ya tiene material descargado; si no, el color de fondo del canal
    sample = next(iter(sorted(ch.projects_dir.glob("*/trabajo/img/*/*.jpg"))), None) if ch.projects_dir.exists() else None
    if sample:
        try:
            bg = ImageOps.fit(Image.open(sample).convert("RGB"), (w, h))
        except Exception:
            pass
    if kind == "cover":
        with_chapter = ch.montaje.get("rotulos_capitulo", True) and ch.montaje.get("portada_capitulo", True)
        png = render.chapter_card(rc, tmp / "cover.png", 1, "The First Signal" if with_chapter else "",
                                  place="Somewhere · 1185 BCE" if with_chapter and rc.classic else "",
                                  cover="The Title of Your Video Goes Here")
        pos = (0, 0)
    elif kind == "card":
        png = render.chapter_card(rc, tmp / "card.png", 3, "The Edge of the Known",
                                  place="Somewhere · 1185 BCE" if rc.classic else "")
        pos = (0, 0)
    elif kind == "short":
        png = captions._caption_png(rc.look, "Nobody expected what came next", (w, h), tmp / "short.png", 2)
        pos = (0, 0)
    else:
        png = captions._caption_png(rc.look, "Far beyond Neptune, a small world keeps its secrets.", (w, captions.LONG_STRIP),
                                    tmp / "sub.png", frozenset({2}))
        pos = (0, h - captions.LONG_STRIP)
    layer = Image.open(png)
    bg.paste(layer, pos, layer)
    buf = io.BytesIO()
    bg.convert("RGB").save(buf, "JPEG", quality=85)
    return Response(buf.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


# --- GPT ---------------------------------------------------------------------------------------
@app.get("/api/channels/{cid}/gpt")
def get_gpt(cid: str):
    ch = _ch(cid)
    return {"guionista": ch.gpt_text("guionista"), "ideas": ch.gpt_text("ideas")}


@app.put("/api/channels/{cid}/gpt")
def put_gpt(cid: str, body: GptIn):
    ch = _ch(cid)
    for kind in ("guionista", "ideas"):
        text = getattr(body, kind)
        if text is not None:
            ch.set_gpt_text(kind, text)
    return get_gpt(cid)


@app.post("/api/channels/{cid}/gpt/reset/{kind}")
def reset_gpt(cid: str, kind: str, plantilla: str = ""):
    ch = _ch(cid)
    if kind not in ("guionista", "ideas"):
        raise HTTPException(404, "Tipo desconocido")
    if plantilla and plantilla not in channels.PRESETS:
        raise HTTPException(404, "Plantilla desconocida")
    ch.set_gpt_text(kind, channels.gpt_from_template(kind, ch, plantilla or None))
    return get_gpt(cid)


# --- YouTube -----------------------------------------------------------------------------------
@app.get("/api/channels/{cid}/youtube")
def yt_status(cid: str):
    ch = _ch(cid)
    return youtube.status(ch)


@app.post("/api/channels/{cid}/youtube/connect")
def yt_connect(cid: str, force: bool = False):
    ch = _ch(cid)
    if not settings.CLIENT_SECRET.exists():
        raise HTTPException(400, "Primero sube la credencial de Google en Ajustes > YouTube.")
    youtube.connect(ch, force=force)  # force=True: vuelve a pedir permisos aunque ya esté conectado (p. ej. para Analytics)
    return {"ok": True}


@app.post("/api/channels/{cid}/youtube/disconnect")
def yt_disconnect(cid: str):
    youtube.disconnect(_ch(cid))
    return {"ok": True}


_last_sync: dict = {}


@app.post("/api/channels/{cid}/youtube/translate")
def translate_existing(cid: str, overwrite: bool = False):
    ch = _ch(cid)
    if not ch.token_file.exists():
        raise HTTPException(400, "Conecta antes este canal a YouTube.")
    if youtube.translate_status(ch).get("state") == "running":
        return {"ok": True}
    threading.Thread(target=youtube.translate_existing, args=(ch, overwrite), daemon=True).start()
    return {"ok": True}


@app.get("/api/channels/{cid}/youtube/translate")
def translate_existing_status(cid: str):
    return youtube.translate_status(_ch(cid))


@app.post("/api/channels/{cid}/sync")
def sync_channel(cid: str, force: bool = False):
    """Sincroniza con YouTube lo que hay programado (máximo una vez cada 5 minutos salvo que se fuerce)."""
    import time
    ch = _ch(cid)
    if not ch.token_file.exists():
        return {"ok": False, "motivo": "sin conectar"}
    if not force and time.time() - _last_sync.get(cid, 0) < 300:
        return {"ok": True, "cache": True}
    try:
        res = pipeline.sync_youtube(ch)
    except Exception as e:
        raise HTTPException(502, str(e)[:300])
    _last_sync[cid] = time.time()
    return {"ok": True, **res}


@app.get("/api/dashboard")
def dashboard(refresh: bool = False):
    """Resumen de todos los canales juntos. Las cifras salen de la misma fuente que las estadísticas de cada canal."""
    from . import history
    chans, top = [], []
    goal = int(settings.get("meta_vistas_mes") or 500000)
    for ch in channels.list_channels():
        row = {"id": ch.id, "nombre": ch.name, "color": ch.data["color"], "miniatura": ch.data["youtube"].get("miniatura", ""),
               "conectado": ch.token_file.exists(), "analytics": youtube.has_analytics(ch), "analytics_error": "", "error": "", "suscriptores": 0, "vistas": 0, "videos": 0, "recientes_30d": 0,
               "mes": {"vistas": 0, "dias": 0, "proyeccion": 0}}
        if row["conectado"]:
            try:
                st = youtube.stats(ch, refresh)
                row.update(suscriptores=st["suscriptores"], vistas=st["vistas"], videos=st["videos"], recientes_30d=st["nuevos_30d"],
                           mes=history.month_views(ch.id), analytics_error=youtube.status(ch)["analytics_error"], actualizado=st["actualizado"], obsoleto=bool(st.get("obsoleto")))
                top += [{**v, "canal": ch.name, "color": ch.data["color"], "cid": ch.id} for v in youtube.cached_videos(ch)]
            except Exception as e:
                row["error"] = str(e)[:200]
        chans.append(row)
    ok = [c for c in chans if c["conectado"] and not c["error"]]
    # el ritmo real solo se usa cuando TODOS los canales tienen histórico; si no, todos usan el mismo cálculo provisional
    medido = bool(ok) and all(c["mes"]["dias"] >= 1 for c in ok)
    return {"meta": goal, "canales": chans, "medido": medido, "desde": history.STATS_FROM.isoformat(),
            "errores": [f"{c['nombre']}: {c['error']}" for c in chans if c["error"]],
            "total": {"suscriptores": sum(c["suscriptores"] for c in ok), "vistas": sum(c["vistas"] for c in ok),
                      "videos": sum(c["videos"] for c in ok),
                      "mes": sum(c["mes"]["vistas"] for c in ok), "proyeccion": sum(c["mes"]["proyeccion"] for c in ok),
                      "dias": min((c["mes"]["dias"] for c in ok), default=0),
                      "recientes_30d": sum(c["recientes_30d"] for c in ok)},
            "diario": history.daily_gains([c["id"] for c in ok]),
            "exacto_hasta": min((history.exact_until(c["id"]) or "" for c in ok if c["analytics"]), default=""),
            "auto": {"ultima": time.strftime("%H:%M", time.localtime(_auto_cifras["ultima"])) if _auto_cifras["ultima"] else "",
                     "horas": AUTO_CIFRAS_HORAS},
            "top": sorted(top, key=lambda v: -v["vistas"])[:8]}


@app.get("/api/channels/{cid}/videos")
def channel_videos(cid: str, page: str = "", refresh: bool = False):
    """Todos los vídeos subidos al canal en YouTube, con sus cifras (paginado)."""
    ch = _ch(cid)
    if not ch.token_file.exists():
        raise HTTPException(400, "Este canal no está conectado a YouTube.")
    try:
        return youtube.channel_videos(ch, page or None, refresh=refresh)
    except Exception as e:
        raise HTTPException(502, str(e)[:300])


@app.get("/api/channels/{cid}/thumb/{pid}/{n}")
def piece_thumb(cid: str, pid: str, n: int):
    """Miniatura de una pieza programada: la miniatura del vídeo si existe; si no, un fotograma del propio vídeo."""
    ch = _ch(cid)
    folder = _folder(ch, pid)
    out = folder / "subida"
    if n == 0 and (out / "miniatura.jpg").exists():
        return FileResponse(out / "miniatura.jpg", media_type="image/jpeg")
    src = out / ("video.mp4" if n == 0 else f"shorts/short_{n}.mp4")
    dest = settings.CACHE_DIR / "miniaturas" / cid / f"{pid}_{n}.jpg"
    if not src.exists():  # el vídeo ya no está en el disco (limpieza): vale la copia guardada o, si no, la de YouTube
        if not dest.exists():
            yt = {}
            try:
                yt = json.loads((out / "youtube.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            ids = [yt.get("video")] + list(yt.get("shorts") or [])
            vid = ids[n] if n < len(ids) else None
            if not vid:
                raise HTTPException(404, "Sin vídeo")
            r = requests.get(f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg", timeout=15)
            if r.status_code != 200:  # los vídeos privados no tienen miniatura pública
                raise HTTPException(404, "Sin miniatura")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
        return FileResponse(dest, media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})
    if not dest.exists() or dest.stat().st_mtime < src.stat().st_mtime:
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            media.run(["ffmpeg", "-y", "-ss", "4", "-i", str(src), "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "4", str(dest)])
        except media.MediaError:
            media.run(["ffmpeg", "-y", "-i", str(src), "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "4", str(dest)])
    return FileResponse(dest, media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})


@app.get("/api/channels/{cid}/calendar")
def channel_calendar(cid: str, month: str = ""):
    ch = _ch(cid)
    try:
        y, m = (int(x) for x in month.split("-")) if month else (datetime.now().year, datetime.now().month)
    except ValueError:
        y, m = datetime.now().year, datetime.now().month
    return pipeline.calendar(ch, y, max(1, min(12, m)))


@app.get("/api/calendar")
def general_calendar(month: str = ""):
    """Calendario general: lo del mes de todos los canales juntos, cada pieza con su canal y su color.
    En los días que vienen, marca qué canales aún no tienen nada (con una publicación al día, eso es un hueco)."""
    try:
        y, m = (int(x) for x in month.split("-")) if month else (datetime.now().year, datetime.now().month)
    except ValueError:
        y, m = datetime.now().year, datetime.now().month
    m = max(1, min(12, m))
    days: dict = {}
    chans, today = [], datetime.now().date().isoformat()
    for ch in channels.list_channels():
        info = {"id": ch.id, "nombre": ch.name, "color": ch.data["color"], "modo": ch.pub.get("modo") or "diario",
                "counts": {"video": 0, "short": 0, "pending": 0, "published": 0}, "error": ""}
        try:
            cal = pipeline.calendar(ch, y, m)
        except Exception as e:  # un canal roto no tumba el calendario de los demás
            info["error"] = str(e)[:200]
            chans.append(info)
            continue
        info["counts"] = cal["counts"]
        today = cal["today"]
        for d, items in cal["days"].items():
            for it in items:
                days.setdefault(d, []).append({**it, "cid": ch.id})
        chans.append(info)
    for v in days.values():
        v.sort(key=lambda x: (x["time"], x["cid"]))
    return {"year": y, "month": m, "today": today, "days": days, "channels": chans}


def _yt_reschedule(ch, vid: str, iso: str) -> str:
    """Intenta mover también la fecha en YouTube. Devuelve qué pasó, para avisar en la interfaz."""
    if not vid:
        return ""
    if not ch.token_file.exists():
        return "YouTube no está conectado: cambia también la fecha en YouTube Studio."
    try:
        youtube.reschedule(ch, vid, iso)
        return "ok"
    except Exception as e:
        return f"No se pudo cambiar en YouTube: {str(e)[:200]}"


@app.post("/api/channels/{cid}/calendar/move")
def calendar_move(cid: str, body: PieceDateIn):
    """Mueve una pieza a otro día u hora desde el calendario (y en YouTube si ya está subida y programada)."""
    ch = _ch(cid)
    try:
        when = datetime.fromisoformat(body.iso)
        if when.tzinfo is None:
            when = when.replace(tzinfo=schedule._tz(ch))
    except ValueError:
        raise HTTPException(400, "Fecha no válida")
    if when <= datetime.now(when.tzinfo):
        raise HTTPException(400, "Elige una fecha en el futuro")
    return _calendar_move_external(ch, body, when.isoformat())


def _calendar_move_external(ch, body: PieceDateIn, iso: str) -> dict:
    """Lo programado solo en YouTube (sin proyecto en la app)."""
    yt_note = _yt_reschedule(ch, body.youtube_id, iso)
    if yt_note != "ok":
        raise HTTPException(400, yt_note or "Falta el vídeo de YouTube")
    f = ch.dir / "yt_programados.json"
    try:
        rows = json.loads(f.read_text(encoding="utf-8"))
        for r in rows:
            if r.get("id") == body.youtube_id:
                r["iso"] = iso
        f.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError):
        pass
    return {"youtube": "ok", "note": "Fecha cambiada en YouTube."}


@app.post("/api/channels/{cid}/projects/{pid}/move")
def project_piece_move(cid: str, pid: str, body: PieceDateIn):
    """Mueve un vídeo o Short de un proyecto a otro día u hora (desde el calendario)."""
    ch = _ch(cid)
    folder = _folder(ch, pid)
    f, meta = _meta(folder)
    try:
        when = datetime.fromisoformat(body.iso)
        if when.tzinfo is None:
            when = when.replace(tzinfo=schedule._tz(ch))
    except ValueError:
        raise HTTPException(400, "Fecha no válida")
    if when <= datetime.now(when.tzinfo):
        raise HTTPException(400, "Elige una fecha en el futuro")
    sched = meta.get("schedule") or {"items": [], "tips": []}
    items = sched.get("items") or []
    idx = body.n - 1 if meta.get("kind") == "shorts" else body.n
    if not 0 <= idx < len(items):
        raise HTTPException(400, "Esa pieza no tiene fecha en el calendario")
    isos = [it["iso"] for it in items]
    isos[idx] = when.isoformat()
    meta["schedule"] = schedule.set_manual(ch, sched, isos, exclude=folder)
    f.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    vid = pipeline._youtube_id(folder, body.n)
    yt_note = _yt_reschedule(ch, vid or "", when.isoformat())
    note = meta["schedule"].get("note", "")
    return {"youtube": yt_note, "note": note if note.startswith("Ojo") else ""}


@app.post("/api/channels/{cid}/calendar/reorder")
def calendar_reorder(cid: str, body: ReorderIn):
    """Reordena lo pendiente desde una fecha según el ritmo del canal. Sin «aplicar», solo devuelve la vista previa."""
    ch = _ch(cid)
    if body.incluir_subidos and body.aplicar and not ch.token_file.exists():
        raise HTTPException(400, "Para mover lo ya subido, conecta antes el canal con YouTube")
    try:
        return pipeline.reorder(ch, body.desde, body.incluir_subidos, body.aplicar)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/channels/{cid}/stats")
def channel_stats(cid: str, refresh: bool = False):
    ch = _ch(cid)
    out = {"local": pipeline.channel_counts(ch), "youtube": None, "error": None}
    if ch.token_file.exists():
        try:
            out["youtube"] = youtube.stats(ch, refresh)
        except Exception as e:
            out["error"] = str(e)[:300]
    return out


# --- proyectos ---------------------------------------------------------------------------------
@app.post("/api/preview")
def preview(body: ScriptIn):
    try:
        return pipeline.preview(body.script, body.mode, body.title)
    except ScriptError as e:
        raise HTTPException(400, str(e))


@app.post("/api/app/{action}")
def app_power(action: str, x_canal: str = Header("")):
    """Apagar o reiniciar la app desde la propia app. La cabecera X-Canal impide que otra web pueda hacerlo."""
    if action not in ("apagar", "reiniciar") or x_canal != "1":
        raise HTTPException(403, "No permitido")

    _leave(action == "reiniciar")
    return {"ok": True}


def _leave(restart: bool) -> None:
    """Cierra el servidor (pausando lo que se esté produciendo) y, si se pide, lo vuelve a arrancar."""
    def work():
        time.sleep(0.3)  # para que la respuesta llegue al navegador
        pipeline.pause_all()
        code = 0
        if restart:
            if os.environ.get("CANAL_CENTRAL_LANZADOR"):
                code = 42  # el lanzador la vuelve a arrancar
            else:  # arrancada desde una terminal: se lanza una copia que espera a que esta se cierre
                kw = {"cwd": settings.ROOT, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
                if os.name == "nt":
                    kw["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                else:
                    kw["start_new_session"] = True
                subprocess.Popen([sys.executable, str(settings.ROOT / "lanzador.py"), "--servidor"], **kw)
        os._exit(code)

    threading.Thread(target=work, daemon=True).start()


@app.get("/api/update")
def update_check():
    """Comprueba en GitHub si hay versión nueva (la llaman el aviso automático y el botón de Ajustes)."""
    return updater.check()


_updating = threading.Lock()


@app.post("/api/update")
def update_apply(x_canal: str = Header("")):
    if x_canal != "1":
        raise HTTPException(403, "No permitido")
    if not _updating.acquire(blocking=False):
        raise HTTPException(409, "Ya se está actualizando")
    try:
        version = updater.apply()
    except (RuntimeError, OSError) as e:
        raise HTTPException(500, f"No se ha podido actualizar (todo sigue como estaba). {e}")
    finally:
        _updating.release()
    _leave(True)
    return {"version": version}


@app.get("/api/activity")
def activity():
    """Lo que se está produciendo ahora mismo en cualquier canal."""
    return pipeline.activity()


@app.get("/api/channels/{cid}/projects")
def projects(cid: str):
    return pipeline.list_projects(_ch(cid))


@app.post("/api/channels/{cid}/projects")
def create_project(cid: str, body: ScriptIn):
    ch = _ch(cid)
    try:
        folder = pipeline.create_project(ch, body.script, body.tts, body.mode, body.title, body.own)
    except ScriptError as e:
        raise HTTPException(400, str(e))
    if body.mode != "propio" and body.tts != "propia":  # «Mi vídeo» empieza cuando llega el vídeo; «Mi grabación», cuando llega la voz
        pipeline.start(ch, folder)
    return {"id": folder.name}


@app.put("/api/channels/{cid}/projects/{pid}/voz")
async def project_own_voice(cid: str, pid: str, request: Request, x_filename: str = Header("voz.mp3"), start: int = 1):
    """Tu propia grabación de voz para este vídeo (cuerpo de la petición tal cual). La app la reparte entre
    las secciones o escenas por las pausas. start=1 arranca la producción (en «Mi vídeo» arranca el vídeo)."""
    from urllib.parse import unquote
    ch = _ch(cid)
    folder = _folder(ch, pid)
    ext = Path(unquote(x_filename)).suffix.lower()
    if ext not in tecno.AUD_EXT:
        raise HTTPException(400, f"Formato de audio no admitido ({ext or 'sin extensión'}). Usa MP3, WAV, M4A, AAC, OGG o FLAC.")
    rec = folder / "recursos"
    rec.mkdir(parents=True, exist_ok=True)
    for old in rec.glob(pipeline.OWN_VOICE + ".*"):
        old.unlink(missing_ok=True)
    dest = rec / f"{pipeline.OWN_VOICE}{ext}"
    size = 0
    with open(dest, "wb") as f:
        async for chunk in request.stream():
            f.write(chunk)
            size += len(chunk)
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "La grabación ha llegado vacía")
    try:
        secs = media.duration(dest)
        if secs <= 0.3:
            raise media.MediaError("La grabación no tiene sonido")
    except media.MediaError as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, f"No se puede leer la grabación «{unquote(x_filename)}»: {e}")
    shutil.rmtree(folder / "trabajo" / "voz", ignore_errors=True)  # los trozos de la voz anterior
    opts_p = folder / "ajustes.json"
    opts = json.loads(opts_p.read_text(encoding="utf-8")) if opts_p.exists() else {}
    if opts.get("mode") == "escenas":
        doc = tecno.load_doc(folder)
        try:
            tecno.split_voice(folder, doc, dest.name)
        except (ValueError, media.MediaError) as e:
            raise HTTPException(400, str(e))
        tecno.save_doc(folder, doc)
    if start and opts.get("mode") != "propio":
        pipeline.start(ch, folder)
    return {"ok": True, "segundos": round(secs, 1)}


@app.put("/api/channels/{cid}/projects/{pid}/video")
async def project_video(cid: str, pid: str, request: Request, x_filename: str = Header("video.mp4")):
    """«Mi vídeo»: recibe tu vídeo tal cual (cuerpo de la petición, sin formularios) y arranca la producción."""
    ch = _ch(cid)
    folder = _folder(ch, pid)
    ext = Path(x_filename).suffix.lower() or ".mp4"
    if ext not in propio.VIDEO_EXT:
        raise HTTPException(400, f"Formato no admitido ({ext}). Usa MP4, MOV, WEBM o GIF.")
    for old in folder.glob("original.*"):
        old.unlink(missing_ok=True)
    dest = folder / f"original{ext}"
    size = 0
    with open(dest, "wb") as f:
        async for chunk in request.stream():
            f.write(chunk)
            size += len(chunk)
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "El vídeo ha llegado vacío")
    try:
        propio.video_info(dest)
    except media.MediaError as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, str(e))
    pipeline.start(ch, folder)
    return {"ok": True, "bytes": size}


@app.get("/api/channels/{cid}/projects/{pid}")
def project(cid: str, pid: str):
    ch = _ch(cid)
    return pipeline.project_detail(ch, _folder(ch, pid))


@app.post("/api/channels/{cid}/projects/{pid}/visto")
def project_seen(cid: str, pid: str):
    ch = _ch(cid)
    pipeline.mark_seen(_folder(ch, pid))
    return {"ok": True}


@app.get("/api/channels/{cid}/projects/{pid}/script")
def project_script(cid: str, pid: str):
    ch = _ch(cid)
    return {"script": (_folder(ch, pid) / "guion.txt").read_text(encoding="utf-8")}


@app.get("/api/channels/{cid}/files/{pid}/{path:path}")
def project_file(cid: str, pid: str, path: str):
    ch = _ch(cid)
    folder = _folder(ch, pid)
    f = (folder / path).resolve()
    if folder not in f.parents or not f.is_file():
        raise HTTPException(404, "Archivo no encontrado")
    return FileResponse(f)


# --- vídeos por escenas (modo «escenas», app/tecno.py) ----------------------------------------------------------------
def _scenes_project(cid: str, pid: str):
    ch = _ch(cid)
    folder = _folder(ch, pid)
    opts = json.loads((folder / "ajustes.json").read_text(encoding="utf-8"))
    if opts.get("mode") != "escenas":
        raise HTTPException(400, "Este vídeo no es un vídeo por escenas")
    return ch, folder, opts


def _err(e: Exception):
    """Errores legibles: si falta un archivo o un programa, su nombre y la ruta que se intentó abrir."""
    if isinstance(e, HTTPException):
        raise e
    if isinstance(e, FileNotFoundError):
        name = Path(e.filename or "").name or "archivo"
        raise HTTPException(500, f"Falta «{name}». Ruta que se intentó abrir: {e.filename or '(desconocida)'}")
    if isinstance(e, OSError) and getattr(e, "filename", None):
        raise HTTPException(500, f"No se pudo abrir «{Path(e.filename).name}» ({e.strerror}). Ruta: {e.filename}")
    raise HTTPException(500 if not isinstance(e, ValueError) else 400, str(e))


@app.get("/api/channels/{cid}/projects/{pid}/escenas")
def scenes_get(cid: str, pid: str):
    ch, folder, opts = _scenes_project(cid, pid)
    st = tecno.status(ch, folder, opts.get("tts") or ch.voz.get("proveedor") or "elevenlabs")
    music = [p.name for p in ch.music_tracks()] if hasattr(ch, "music_tracks") else []
    uploads = sorted(p.name for p in (folder / "recursos").glob("*")) if (folder / "recursos").is_dir() else []
    return {**st, "tipos": tecno.TYPES, "musica_canal": music, "subidos": uploads, "tts": opts.get("tts") or ch.voz.get("proveedor"),
            "running": pipeline.is_running(ch, folder)}


@app.put("/api/channels/{cid}/projects/{pid}/escenas")
def scenes_put(cid: str, pid: str, body: Dict[str, Any]):
    ch, folder, opts = _scenes_project(cid, pid)
    if pipeline.is_running(ch, folder):
        raise HTTPException(409, "Se está exportando: espera a que termine para guardar cambios")
    if not isinstance(body.get("escenas"), list) or not body["escenas"]:
        raise HTTPException(400, "El montaje necesita al menos una escena")
    tecno.save_doc(folder, body)
    if body.get("tts") and body["tts"] != opts.get("tts"):
        opts["tts"] = body["tts"]
        (folder / "ajustes.json").write_text(json.dumps(opts), encoding="utf-8")
    return {"ok": True}


@app.post("/api/channels/{cid}/projects/{pid}/escenas/nueva")
def scenes_new(cid: str, pid: str, body: Dict[str, Any]):
    """Escena vacía de un tipo (con sus campos por defecto), para añadirla en el editor."""
    ch, folder, _ = _scenes_project(cid, pid)
    tipo = body.get("tipo") if body.get("tipo") in tecno.TYPES else "imagen"
    texto = body.get("texto") or ""
    sc = tecno._auto_scene(tipo, texto, [], [], texto, {"items": [], "diff": None}, tecno.cfg(ch).get("moneda") or "€", tecno.cfg(ch))
    import uuid
    sc["id"] = "e" + uuid.uuid4().hex[:8]
    return sc


@app.post("/api/channels/{cid}/projects/{pid}/escenas/voz_completa")
def scenes_full_voice(cid: str, pid: str, body: Dict[str, Any]):
    """Reparte una locución completa (ya subida con /archivo) entre las escenas y guarda el montaje."""
    ch, folder, _ = _scenes_project(cid, pid)
    doc = body.get("doc") or tecno.load_doc(folder)
    try:
        trozos = tecno.split_voice(folder, doc, str(body.get("archivo") or ""))
    except (ValueError, media.MediaError) as e:
        raise HTTPException(400, str(e))
    tecno.save_doc(folder, doc)
    return {"trozos": trozos, "doc": doc}


@app.post("/api/channels/{cid}/projects/{pid}/escenas/{sid}/vista")
def scenes_preview(cid: str, pid: str, sid: str):
    ch, folder, opts = _scenes_project(cid, pid)
    try:
        out = tecno.preview_scene(ch, folder, sid, opts.get("tts") or ch.voz.get("proveedor") or "elevenlabs")
    except Exception as e:
        _err(e)
    return {"file": str(out.relative_to(folder)).replace("\\", "/")}


@app.put("/api/channels/{cid}/projects/{pid}/archivo")
async def scenes_upload(cid: str, pid: str, request: Request, x_filename: str = Header("archivo")):
    """Sube una imagen, un vídeo, música o una grabación para este vídeo (cuerpo de la petición tal cual)."""
    ch, folder, _ = _scenes_project(cid, pid)
    data = await request.body()
    if not data:
        raise HTTPException(400, "El archivo ha llegado vacío")
    if len(data) > 400 * 1024 * 1024:
        raise HTTPException(400, "Archivo demasiado grande (máx. 400 MB)")
    from urllib.parse import unquote
    try:
        name = tecno.save_upload(folder, data, unquote(x_filename))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"archivo": name}


@app.get("/api/channels/{cid}/projects/{pid}/galeria")
def scenes_gallery(cid: str, pid: str, q: str, tipo: str = "image"):
    ch, folder, _ = _scenes_project(cid, pid)
    try:
        return {"resultados": tecno.gallery_search(ch, q, "video" if tipo == "video" else "image"),
                "claves": {"pexels": bool(settings.get("pexels_key")), "pixabay": bool(settings.get("pixabay_key"))}}
    except Exception as e:
        _err(e)


@app.post("/api/channels/{cid}/projects/{pid}/galeria")
def scenes_gallery_take(cid: str, pid: str, body: Dict[str, Any]):
    ch, folder, _ = _scenes_project(cid, pid)
    try:
        return tecno.gallery_take(folder, body)
    except Exception as e:
        _err(e)


@app.post("/api/channels/{cid}/projects/{pid}/audio")
def scenes_remix(cid: str, pid: str):
    """Cambia solo el audio (música, volumen o salida) sin volver a dibujar las escenas."""
    ch, folder, _ = _scenes_project(cid, pid)
    if pipeline.is_running(ch, folder):
        raise HTTPException(409, "Se está exportando: espera a que termine")
    try:
        tecno.remix(ch, folder)
    except Exception as e:
        _err(e)
    return {"ok": True}


@app.post("/api/channels/{cid}/tecno/probar")
def tecno_voice_test(cid: str, body: Dict[str, Any]):
    """Frase de prueba con la voz del canal y su diccionario de pronunciación."""
    ch = _ch(cid)
    text = (body.get("texto") or "").strip()[:400]
    if not text:
        raise HTTPException(400, "Escribe una frase de prueba")
    try:
        out = tecno.voice_test(ch, text, body.get("tts") or ch.voz.get("proveedor") or "elevenlabs", settings.CACHE_DIR / "prueba_voz")
    except Exception as e:
        _err(e)
    return FileResponse(out, media_type="audio/wav")


@app.post("/api/channels/{cid}/projects/{pid}/rerun")
def rerun(cid: str, pid: str):
    ch = _ch(cid)
    pipeline.start(ch, _folder(ch, pid))
    return {"ok": True}


@app.post("/api/channels/{cid}/projects/{pid}/pause")
def pause(cid: str, pid: str):
    ch = _ch(cid)
    if not pipeline.pause(ch, _folder(ch, pid)):
        raise HTTPException(409, "Ese vídeo no se está produciendo ahora mismo")
    return {"ok": True}


@app.post("/api/channels/{cid}/projects/{pid}/open")
def open_folder(cid: str, pid: str):
    ch = _ch(cid)
    folder = _folder(ch, pid)
    _open(folder / "subida" if (folder / "subida").exists() else folder)
    return {"ok": True}


@app.post("/api/channels/{cid}/projects/{pid}/export")
def export_project(cid: str, pid: str):
    ch = _ch(cid)
    folder = _folder(ch, pid)
    _meta(folder)
    try:
        dest = export.export_project(ch, folder)
    except PermissionError as e:
        raise HTTPException(500, f"macOS no deja escribir en {ch.export_dir}. Ve a Ajustes del Sistema > Privacidad y "
                                 f"seguridad > Archivos y carpetas y da acceso a Terminal a Documentos. ({e})")
    except Exception as e:
        raise HTTPException(500, f"No se pudo guardar en {ch.export_dir}: {type(e).__name__}: {e}")
    _open(dest)
    return {"path": str(dest)}


@app.post("/api/channels/{cid}/projects/{pid}/reschedule")
def reschedule(cid: str, pid: str):
    """Busca el siguiente hueco libre sin pisar a otros vídeos del canal."""
    ch = _ch(cid)
    folder = _folder(ch, pid)
    f, meta = _meta(folder)
    n = len(meta.get("shorts", []))
    meta["schedule"] = (schedule.plan_shorts(ch, n, exclude=folder) if meta.get("kind") == "shorts"
                        else schedule.plan(ch, n, exclude=folder))
    f.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta["schedule"]


@app.post("/api/channels/{cid}/projects/{pid}/shorts/{n}")
def short_upload(cid: str, pid: str, n: int, body: ShortIn):
    """Decidir si un Short se sube o no (los que no, no ocupan día en el calendario ni se copian al guardar)."""
    ch = _ch(cid)
    folder = _folder(ch, pid)
    _, meta = _meta(folder)
    if not 1 <= n <= len(meta.get("shorts", [])):
        raise HTTPException(404, "Short desconocido")
    skip = schedule.excluded_shorts(folder)
    skip.discard(n) if body.upload else skip.add(n)
    (folder / "subida" / "excluidos.json").write_text(json.dumps({"shorts": sorted(skip)}), encoding="utf-8")
    return {"excluded": sorted(skip)}


@app.post("/api/channels/{cid}/projects/{pid}/schedule")
def set_schedule(cid: str, pid: str, body: ScheduleIn):
    """Guarda las fechas que tú has puesto (por ejemplo, las que programaste en YouTube)."""
    ch = _ch(cid)
    folder = _folder(ch, pid)
    f, meta = _meta(folder)
    try:
        meta["schedule"] = schedule.set_manual(ch, meta.get("schedule") or {"items": [], "tips": []}, body.items, exclude=folder)
    except ValueError:
        raise HTTPException(400, "Fecha no válida")
    f.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta["schedule"]


@app.post("/api/channels/{cid}/projects/{pid}/status")
def set_status(cid: str, pid: str, body: StatusIn):
    """Marca el vídeo como programado o publicado (o lo vuelve a dejar pendiente)."""
    ch = _ch(cid)
    folder = _folder(ch, pid)
    f = folder / "subida" / "publicacion.json"
    if body.state not in (None, "scheduled", "published"):
        raise HTTPException(400, "Estado no válido")
    if body.state is None:
        f.unlink(missing_ok=True)
    else:
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps({"state": body.state, "updated": datetime.now().isoformat(timespec="seconds")}), encoding="utf-8")
    return {"publication": pipeline.publication(folder)}


@app.post("/api/channels/{cid}/projects/{pid}/archive")
def archive(cid: str, pid: str, body: ArchiveIn):
    """Archiva (oculta de la lista) o desarchiva un vídeo. No borra nada."""
    ch = _ch(cid)
    marker = _folder(ch, pid) / "archivado.json"
    if body.archived:
        marker.write_text("{}", encoding="utf-8")
    else:
        marker.unlink(missing_ok=True)
    return {"archived": body.archived}


@app.delete("/api/channels/{cid}/projects/{pid}")
def delete_project(cid: str, pid: str):
    """Mueve el proyecto a la Papelera de macOS (recuperable). Si no se puede, a datos/papelera/."""
    ch = _ch(cid)
    folder = _folder(ch, pid)
    if pipeline.is_running(ch, folder):
        raise HTTPException(400, "Espera a que termine la producción antes de eliminarlo")
    if sys.platform == "darwin":
        script = f'tell application "Finder" to delete POSIX file "{folder}"'
        res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        if res.returncode == 0 and not folder.exists():
            return {"where": "Papelera"}
    settings.TRASH_DIR.mkdir(parents=True, exist_ok=True)
    dest = settings.TRASH_DIR / folder.name
    n = 2
    while dest.exists():
        dest = settings.TRASH_DIR / f"{folder.name}-{n}"
        n += 1
    shutil.move(str(folder), str(dest))
    return {"where": "papelera de la app"}


@app.get("/api/storage")
def storage_info():
    """Espacio que ocupan los proyectos de cada canal y lo que se puede liberar (lo ya subido a YouTube)."""
    return [pipeline.storage(ch) for ch in channels.list_channels()]


@app.post("/api/storage/free")
def storage_free():
    """Borra los vídeos y archivos de trabajo de todos los proyectos ya subidos enteros a YouTube."""
    freed = n = 0
    for ch in channels.list_channels():
        if ch.projects_dir.exists():
            for folder in ch.projects_dir.iterdir():
                b = pipeline.free_project(ch, folder)
                if b:
                    freed += b
                    n += 1
    return {"freed": freed, "projects": n}


@app.get("/api/channels/{cid}/calendar")
def calendar(cid: str):
    ch = _ch(cid)
    return [{"iso": o["when"].isoformat(), "what": o["what"], "title": o["title"]} for o in schedule.booked(ch)]


@app.post("/api/channels/{cid}/projects/{pid}/upload")
def upload(cid: str, pid: str, body: UploadIn):
    ch = _ch(cid)
    folder = _folder(ch, pid)
    if not ch.token_file.exists():
        raise HTTPException(400, "Conecta antes este canal a YouTube (Ajustes del canal > YouTube).")
    job = pipeline.Job(folder)

    def work():
        job.state["uploading"] = True
        job.state["upload_error"] = ""
        job.log("▶ Subiendo a YouTube")
        try:
            youtube.upload_project(ch, folder, body.privacy, body.publish_at or None, body.shorts, body.synthetic, log=job.log)
            job.log("✅ Subida terminada")
            if settings.get("borrar_tras_subir"):
                try:
                    freed = pipeline.free_project(ch, folder)
                    if freed:
                        job.log(f"🧹 Vídeos y archivos de trabajo borrados del ordenador: {freed / 1e9:.1f} GB liberados")
                except Exception as e:
                    job.log(f"⚠️ No se pudieron borrar los archivos del ordenador: {e}")
        except Exception as e:
            job.log(f"❌ {youtube.quota_message(e) or f'Error al subir: {e}'}")
            job.state["upload_error"] = youtube.quota_message(e) or str(e)[:300]
        finally:
            job.state["uploading"] = False
            job.save()

    threading.Thread(target=work, daemon=True).start()
    return {"ok": True}
