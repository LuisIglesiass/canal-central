"""YouTube con la API oficial (gratis; cuota de 10.000 unidades/día ≈ 6 subidas).

- Una sola credencial OAuth de Google Cloud para toda la app (datos/google_client_secret.json, tipo «Aplicación de escritorio»).
- Cada canal se conecta por separado y guarda su propia autorización (datos/canales/<id>/youtube_token.json).
  Al conectar, Google deja elegir la cuenta o el canal de marca, así un mismo Google puede llevar varios canales.
- Estadísticas: suscriptores, visualizaciones y los últimos vídeos (YouTube Data API, sin coste).
Ojo: hasta que Google audite tu proyecto, los vídeos subidos por API quedan en privado.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from . import schedule, settings, translate

ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.force-ssl", ANALYTICS_SCOPE]
ANALYTICS_API_URL = "https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com"
_analytics_err: dict[str, str] = {}   # último fallo de YouTube Analytics por canal (para avisar en la interfaz)
_analytics_at: dict[str, float] = {}  # última consulta correcta por canal

NO_CHANNEL = ("Has autorizado la cuenta de Google, pero no el canal. Si tu canal es un «canal de marca», pulsa otra vez "
              "«Conectar con YouTube» y, en la pantalla «Elige una cuenta o un canal», elige el canal (no tu nombre).")
_connecting: dict[str, dict] = {}  # estado de las conexiones en marcha: {canal: {"state": ..., "error": ...}}
_stats_cache: dict[str, tuple[float, dict]] = {}


def _libs():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as e:
        raise RuntimeError("Faltan librerías de Google. Vuelve a ejecutar el instalador.") from e
    return Request, Credentials, InstalledAppFlow, build


def save_client_secret(raw: str) -> dict:
    """Guarda el JSON descargado de Google Cloud tras comprobar que es una credencial de escritorio."""
    try:
        data = json.loads(raw)
    except ValueError:
        raise ValueError("Eso no es un archivo JSON válido.")
    if "installed" not in data:
        if "web" in data:
            raise ValueError("Esta credencial es de tipo «Aplicación web». Crea una de tipo «App de escritorio».")
        raise ValueError("No parece una credencial OAuth de Google (falta el apartado «installed»).")
    settings.ensure_dirs()
    settings.CLIENT_SECRET.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return {"ok": True}


def status(ch) -> dict:
    st = _connecting.get(ch.id, {})
    return {"client_secret": settings.CLIENT_SECRET.exists(), "authorized": ch.token_file.exists(),
            "analytics": has_analytics(ch), "analytics_error": _analytics_err.get(ch.id, ""), "analytics_api_url": ANALYTICS_API_URL,
            "connecting": st.get("state") == "connecting", "error": st.get("error"), "cuenta": ch.data.get("youtube") or {}}


def has_analytics(ch) -> bool:
    """¿La conexión de este canal incluye el permiso de YouTube Analytics (estadísticas exactas por día)?"""
    try:
        return ANALYTICS_SCOPE in (json.loads(ch.token_file.read_text(encoding="utf-8")).get("scopes") or [])
    except (OSError, ValueError):
        return False


def _credentials(ch, interactive: bool = False, force: bool = False):
    Request, Credentials, InstalledAppFlow, _ = _libs()
    if not settings.CLIENT_SECRET.exists():
        raise RuntimeError("Falta la credencial de Google. Súbela en Ajustes > YouTube (mira la guía de instalación).")
    # sin pasar los permisos: se usan los que ya tiene la conexión guardada (las antiguas no incluyen Analytics)
    creds = Credentials.from_authorized_user_file(str(ch.token_file)) if ch.token_file.exists() and not force else None
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            ch.token_file.write_text(creds.to_json(), encoding="utf-8")
            return creds
        except Exception:
            if not interactive:
                # caducó (en modo «Prueba» Google la caduca a los 7 días): se borra para que la app muestre «Conectar»
                ch.token_file.unlink(missing_ok=True)
                raise RuntimeError("La conexión con YouTube ha caducado (Google la renueva cada 7 días en modo Prueba). "
                                   "Pulsa «Conectar con YouTube» en Ajustes del canal.")
    if not interactive:
        raise RuntimeError("Este canal no está conectado a YouTube. Conéctalo en Ajustes del canal > YouTube.")
    flow = InstalledAppFlow.from_client_secrets_file(str(settings.CLIENT_SECRET), SCOPES)
    # abre el navegador; «select_account» deja elegir la cuenta o el canal de marca correcto
    creds = flow.run_local_server(port=0, prompt="consent select_account", authorization_prompt_message="", timeout_seconds=300,
                                  success_message="Listo. Ya puedes cerrar esta pestaña y volver a Canal Central.")
    ch.dir.mkdir(parents=True, exist_ok=True)
    ch.token_file.write_text(creds.to_json(), encoding="utf-8")
    return creds


def _service(ch):
    build = _libs()[3]
    return build("youtube", "v3", credentials=_credentials(ch), cache_discovery=False)


def connect(ch, force: bool = False) -> None:
    """Abre el navegador para autorizar el canal (en segundo plano: la interfaz consulta status())."""
    if _connecting.get(ch.id, {}).get("state") == "connecting":
        return

    def work():
        _connecting[ch.id] = {"state": "connecting"}
        try:
            _credentials(ch, interactive=True, force=force)
            _analytics_err.pop(ch.id, None)
            _analytics_at.pop(ch.id, None)
            info = channel_info(ch)
            ch.data["youtube"] = info
            ch.save()
            _connecting[ch.id] = {"state": "done"}
        except Exception as e:
            if not force:  # al reconectar se conserva la conexión que ya funcionaba
                ch.token_file.unlink(missing_ok=True)  # sin canal no sirve de nada: se vuelve a mostrar «Conectar»
            _connecting[ch.id] = {"state": "error", "error": str(e)[:300]}

    threading.Thread(target=work, daemon=True).start()


def disconnect(ch) -> None:
    ch.token_file.unlink(missing_ok=True)
    ch.data["youtube"] = {"canal_id": "", "titulo": "", "miniatura": "", "url": ""}
    ch.save()
    _stats_cache.pop(ch.id, None)


def channel_info(ch) -> dict:
    res = _service(ch).channels().list(part="snippet", mine=True).execute(num_retries=4)
    items = res.get("items") or []
    if not items:
        raise RuntimeError(NO_CHANNEL)
    sn = items[0]["snippet"]
    return {"canal_id": items[0]["id"], "titulo": sn.get("title", ""),
            "miniatura": ((sn.get("thumbnails") or {}).get("default") or {}).get("url", ""),
            "url": f"https://www.youtube.com/channel/{items[0]['id']}"}


def _refresh_identity(ch, item: dict) -> bool:
    """Si en YouTube han cambiado el nombre, el logo o la dirección del canal, se actualizan aquí.
    (El nombre que le diste al canal en la app no se toca: solo los datos de YouTube.)"""
    sn = item.get("snippet") or {}
    new = {"canal_id": item.get("id") or ch.data["youtube"].get("canal_id", ""), "titulo": sn.get("title", ""),
           "miniatura": ((sn.get("thumbnails") or {}).get("default") or {}).get("url", ""),
           "url": f"https://www.youtube.com/channel/{item['id']}" if item.get("id") else ch.data["youtube"].get("url", "")}
    new = {k: v for k, v in new.items() if v}
    if all(ch.data["youtube"].get(k) == v for k, v in new.items()):
        return False
    ch.data["youtube"].update(new)
    ch.save()
    return True


_videos_cache: dict[str, list] = {}


def _video_row(v: dict) -> dict:
    s, st = v.get("statistics") or {}, v.get("status") or {}
    return {"id": v["id"], "titulo": v["snippet"].get("title", ""), "fecha": v["snippet"].get("publishedAt", ""),
            "miniatura": ((v["snippet"].get("thumbnails") or {}).get("medium") or {}).get("url", ""),
            "estado": st.get("privacyStatus", ""), "programado": st.get("publishAt", ""),
            "segundos": _iso_seconds((v.get("contentDetails") or {}).get("duration", "")),
            "vistas": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)), "comentarios": int(s.get("commentCount", 0))}


def _fetch_all(yt, uploads: str, max_pages: int = 20) -> list[dict]:
    """Todos los vídeos subidos al canal (hasta ~1.000) con sus cifras: es la ÚNICA fuente de las cifras de la app
    (estadísticas, resumen general y listado), para que nunca se contradigan entre sí."""
    out, page = [], None
    for _ in range(max_pages):
        kw = {"pageToken": page} if page else {}
        pl = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, **kw).execute(num_retries=4)
        ids = [x["contentDetails"]["videoId"] for x in pl.get("items", [])]
        if ids:
            out += [_video_row(v) for v in yt.videos().list(part="snippet,statistics,status,contentDetails", id=",".join(ids)).execute(num_retries=4).get("items", [])]
        page = pl.get("nextPageToken")
        if not page:
            break
    return out


def _is_scheduled(v: dict, now: float | None = None) -> bool:
    from datetime import datetime
    if not v.get("programado"):
        return False
    try:
        return datetime.fromisoformat(v["programado"].replace("Z", "+00:00")).timestamp() > (now or time.time())
    except ValueError:
        return False


def stats(ch, refresh: bool = False) -> dict:
    """Cifras del canal. Todo sale de la suma de sus vídeos (el total que da YouTube para el canal va con retraso y a veces
    baja o sube sin motivo). Se guarda 10 minutos."""
    cached = _stats_cache.get(ch.id)
    if cached and not refresh and time.time() - cached[0] < 300 and not _published_since(ch, cached[0]):
        return cached[1]
    try:
        return _stats_fresh(ch)
    except Exception as e:
        # YouTube no respondió o falló: se enseña la última foto buena (con aviso) antes que ceros o un error
        last = cached[1] if cached else _load_last(ch)
        if last is not None and "revoked" not in str(e).lower() and "caducado" not in str(e).lower() and "conectado" not in str(e).lower():
            note = f"Cupo diario de YouTube agotado (se renueva {quota_reset()})" if "quota" in str(e).lower() else ""
            return {**last, "obsoleto": True, "motivo": note}
        raise


def _published_since(ch, fetched: float) -> bool:
    """¿Ha llegado la hora de alguna publicación después de la última consulta? Entonces las cifras guardadas están viejas."""
    from datetime import datetime, timezone
    from . import schedule
    now = time.time()
    try:
        since = datetime.fromtimestamp(fetched, timezone.utc)
        return any(fetched < o["when"].timestamp() + 90 <= now for o in schedule.booked(ch, now=since))
    except Exception:
        return False


def _load_last(ch) -> dict | None:
    f = ch.dir / "cifras.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        _videos_cache.setdefault(ch.id, d.get("videos", []))
        return d["data"]
    except (OSError, ValueError, KeyError):
        return None


def _steady_views(ch, videos: list[dict], now: float | None = None) -> None:
    """YouTube responde con cifras distintas según qué servidor conteste: dos consultas seguidas pueden dar más y luego
    menos vistas. Se guarda la cifra más alta vista de cada vídeo y no se baja, salvo que YouTube lleve 48 h seguidas
    sin volver a darla (entonces es que ha descontado vistas de verdad)."""
    now = now or time.time()
    f = ch.dir / "vistas_max.json"
    try:
        old = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # primera vez: se parte de la última consulta guardada
        try:
            last = json.loads((ch.dir / "cifras.json").read_text(encoding="utf-8"))
            old = {v["id"]: [v["vistas"], last.get("t", now)] for v in last.get("videos", [])}
        except (OSError, ValueError, KeyError):
            old = {}
    new = {}
    for v in videos:
        top, seen = old.get(v["id"]) or (0, now)
        if v["vistas"] >= top or now - seen > 48 * 3600:
            top, seen = v["vistas"], now
        v["vistas"] = top
        new[v["id"]] = [top, seen]
    try:
        f.write_text(json.dumps(new), encoding="utf-8")
    except OSError:
        pass


def _stats_fresh(ch) -> dict:
    from datetime import datetime, timedelta, timezone
    from . import history
    yt = _service(ch)
    res = yt.channels().list(part="snippet,statistics,contentDetails", mine=True).execute(num_retries=4)
    if not res.get("items"):
        ch.token_file.unlink(missing_ok=True)
        raise RuntimeError(NO_CHANNEL)
    item = res["items"][0]
    st = item.get("statistics") or {}
    uploads = ((item.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
    allv = _fetch_all(yt, uploads) if uploads else []
    _steady_views(ch, allv)
    now = time.time()
    done = sorted((v for v in allv if not _is_scheduled(v, now)), key=lambda v: v["fecha"], reverse=True)
    views = sum(v["vistas"] for v in allv)
    cutoff = max(datetime.now(timezone.utc) - timedelta(days=30), datetime.combine(history.STATS_FROM, datetime.min.time(), tzinfo=timezone.utc))

    def recent(v):
        try:
            return datetime.fromisoformat(v["fecha"].replace("Z", "+00:00")) >= cutoff
        except ValueError:
            return False

    subs, hidden = int(st.get("subscriberCount", 0)), bool(st.get("hiddenSubscriberCount"))
    last = _load_last(ch)
    prev = max([(last or {}).get("suscriptores", 0)] + [p.get("s", 0) for p in list(history.series(ch.id).values())[-3:]])
    if subs == 0 and prev > 0 and not hidden:  # YouTube a veces devuelve 0 de golpe: se mantiene el último dato bueno
        subs = prev
    data = {"suscriptores": subs, "ocultos": hidden, "vistas": views,
            "videos": sum(1 for v in allv if v["estado"] == "public"),
            "titulo": (item.get("snippet") or {}).get("title", ""), "recientes": done[:12],
            "nuevos_30d": sum(v["vistas"] for v in done if recent(v)), "actualizado": time.strftime("%H:%M")}
    _stats_cache[ch.id] = (time.time(), data)
    _videos_cache[ch.id] = done
    try:
        (ch.dir / "cifras.json").write_text(json.dumps({"data": data, "videos": done, "t": time.time()}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    _refresh_identity(ch, item)
    try:
        history.record(ch.id, data["vistas"], data["suscriptores"], data["videos"])
    except Exception:
        pass
    try:
        sync_analytics(ch)
    except Exception:
        pass
    return data


def daily_views(ch, days: int = 120) -> dict[str, int]:
    """Visualizaciones del canal día a día (YouTube Analytics, las cifras exactas de Studio). Llegan con 1-3 días de retraso."""
    from datetime import date, timedelta
    build = _libs()[3]
    svc = build("youtubeAnalytics", "v2", credentials=_credentials(ch), cache_discovery=False)
    end = date.today()
    res = svc.reports().query(ids="channel==MINE", startDate=(end - timedelta(days=days)).isoformat(), endDate=end.isoformat(),
                              metrics="views", dimensions="day", sort="day").execute(num_retries=3)
    return {r[0]: int(r[1]) for r in res.get("rows") or []}


def sync_analytics(ch, force: bool = False) -> bool:
    """Trae las vistas diarias exactas y las guarda en el histórico. Como mucho una vez cada 3 h por canal. True si hay datos."""
    from . import history
    if not has_analytics(ch):
        return False
    if not force and time.time() - _analytics_at.get(ch.id, 0) < 3 * 3600:
        return True
    try:
        rows = daily_views(ch)
    except Exception as e:
        msg = str(e)
        if "accessNotConfigured" in msg or "has not been used" in msg or "is disabled" in msg:
            _analytics_err[ch.id] = "Falta activar «YouTube Analytics API» en tu proyecto de Google Cloud."
        elif "insufficient" in msg.lower() or "forbidden" in msg.lower() or "403" in msg:
            _analytics_err[ch.id] = "Google no deja leer las estadísticas con esta conexión. Reconecta el canal."
        else:
            _analytics_err[ch.id] = msg[:160]
        return False
    _analytics_err.pop(ch.id, None)
    _analytics_at[ch.id] = time.time()
    history.record_analytics(ch.id, rows)
    return True


def cached_videos(ch) -> list[dict]:
    """Vídeos ya subidos (no programados) de la última consulta; si no hay, la hace."""
    if ch.id not in _videos_cache:
        stats(ch)
    return _videos_cache.get(ch.id, [])


def _iso_seconds(d: str) -> int:
    """«PT1H2M3S» → segundos."""
    import re
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    days, h, mi, sec = (int(x or 0) for x in m.groups())
    return days * 86400 + h * 3600 + mi * 60 + sec


def channel_videos(ch, page: str | None = None, size: int = 24, refresh: bool = False) -> dict:
    """Vídeos ya subidos al canal (los programados para el futuro no salen), del más nuevo al más antiguo,
    con las mismas cifras que el resto de la app. `page` es el «next» de la respuesta anterior (una posición)."""
    if refresh:
        stats(ch, True)
    allv = cached_videos(ch)
    start = int(page or 0)
    chunk = allv[start:start + size]
    return {"videos": chunk, "next": str(start + size) if start + size < len(allv) else None, "total": len(allv)}


def scheduled_videos(ch, max_pages: int = 8) -> list[dict]:
    """Vídeos del canal programados para el futuro en YouTube (los que programaste en Studio o desde la app)."""
    from datetime import datetime
    yt = _service(ch)
    res = yt.channels().list(part="contentDetails", mine=True).execute(num_retries=4)
    if not res.get("items"):
        return []
    uploads = res["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    out, page, now = [], None, time.time()
    for _ in range(max_pages):
        kw = {"pageToken": page} if page else {}
        pl = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, **kw).execute(num_retries=4)
        ids = [x["contentDetails"]["videoId"] for x in pl.get("items", [])]
        if ids:
            for v in yt.videos().list(part="snippet,status,contentDetails", id=",".join(ids)).execute(num_retries=4).get("items", []):
                at = (v.get("status") or {}).get("publishAt")
                if not at:
                    continue
                try:
                    ts = datetime.fromisoformat(at.replace("Z", "+00:00"))
                except ValueError:
                    continue
                if ts.timestamp() > now:
                    out.append({"id": v["id"], "title": v["snippet"].get("title", ""), "iso": ts.isoformat(),
                                "short": 0 < _iso_seconds((v.get("contentDetails") or {}).get("duration", "")) <= 180,
                                "thumb": ((v["snippet"].get("thumbnails") or {}).get("medium") or {}).get("url", "")})
        page = pl.get("nextPageToken")
        if not page:
            break
    return sorted(out, key=lambda x: x["iso"])


def reschedule(ch, video_id: str, publish_at: str) -> None:
    """Cambia la fecha de publicación de un vídeo ya subido y aún sin publicar (sigue privado hasta esa hora)."""
    yt = _service(ch)
    res = yt.videos().list(part="status", id=video_id).execute(num_retries=4)
    if not res.get("items"):
        raise RuntimeError("Ese vídeo ya no está en YouTube")
    st = res["items"][0]["status"]
    if st.get("privacyStatus") == "public":
        raise RuntimeError("Ya está publicado en YouTube: su fecha no se puede cambiar")
    body = {"privacyStatus": "private", "publishAt": publish_at}
    for k in ("selfDeclaredMadeForKids", "embeddable", "license", "publicStatsViewable"):
        if k in st:
            body[k] = st[k]
    yt.videos().update(part="status", body={"id": video_id, "status": body}).execute(num_retries=4)


def upload(ch, video: Path, title: str, description: str, tags: list[str], privacy: str = "private",
           publish_at: str | None = None, thumbnail: Path | None = None, captions: Path | None = None,
           synthetic: bool = False, log=print) -> str:
    from googleapiclient.http import MediaFileUpload

    yt = _service(ch)
    lang = ch.data.get("idioma") or "en"
    status_body = {"privacyStatus": "private" if publish_at else privacy,
                   "selfDeclaredMadeForKids": False, "containsSyntheticMedia": synthetic}
    if publish_at:
        status_body["publishAt"] = publish_at  # ISO 8601, p. ej. 2026-12-20T18:00:00+01:00
    body = {"snippet": {"title": title[:100], "description": description, "tags": tags[:30],
                        "categoryId": str(ch.pub.get("categoria") or "27"), "defaultLanguage": lang,
                        "defaultAudioLanguage": lang},
            "status": status_body}
    parts = "snippet,status"
    locs = translations_for(ch, title[:100], description, log)
    if locs:
        body["localizations"] = locs
        parts += ",localizations"
    req = yt.videos().insert(part=parts, body=body,
                             media_body=MediaFileUpload(str(video), chunksize=8 * 1024 * 1024, resumable=True))
    response = None
    while response is None:
        st, response = req.next_chunk()
        if st:
            log(f"  Subiendo {int(st.progress() * 100)}%")
    video_id = response["id"]
    log(f"  Subido: https://youtu.be/{video_id}")
    if thumbnail and thumbnail.exists():
        try:
            yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(thumbnail))).execute(num_retries=4)
        except Exception as e:  # requiere canal verificado por teléfono
            log(f"  Miniatura no subida ({e}). Súbela a mano en Studio.")
    if captions and captions.exists():
        try:
            yt.captions().insert(part="snippet", body={"snippet": {"videoId": video_id, "language": lang,
                                 "name": "", "isDraft": False}}, media_body=MediaFileUpload(str(captions))).execute(num_retries=4)
        except Exception as e:
            log(f"  Subtítulos no subidos ({e}).")
    _stats_cache.pop(ch.id, None)
    return video_id


def translation_targets(ch) -> list[str]:
    """Idiomas a los que se traducen título y descripción al subir (Ajustes del canal > Otros idiomas)."""
    pub = ch.pub
    if not pub.get("traducir_activo", True):
        return []
    lang = ch.data.get("idioma") or "en"
    return [x for x in (pub.get("traducir") or []) if x != lang and x in translate.LANGS]


def translations_for(ch, title: str, description: str, log=print) -> dict:
    targets = translation_targets(ch)
    if not targets:
        return {}
    try:
        return translate.localizations(title, description, targets, ch.data.get("idioma") or "en", log=log)
    except Exception as e:  # nunca debe impedir la subida
        log(f"  Traducciones no añadidas ({e}). Se sube igual.")
        return {}


_translating: dict[str, dict] = {}  # estado de «Traducir los vídeos ya subidos» por canal


def translate_status(ch) -> dict:
    return _translating.get(ch.id) or {"state": "idle"}


def translate_existing(ch, overwrite: bool = False) -> None:
    """Añade títulos y descripciones traducidos a los vídeos ya subidos del canal que aún no los tienen.
    Cupo de Google: ~50 unidades por vídeo (unos 150 vídeos con el cupo diario entero)."""
    st = {"state": "running", "done": 0, "total": 0, "skipped": 0, "errors": 0, "message": ""}
    _translating[ch.id] = st
    try:
        targets = translation_targets(ch)
        if not targets:
            raise RuntimeError("Activa antes algún idioma en «Otros idiomas».")
        lang = ch.data.get("idioma") or "en"
        yt = _service(ch)
        info = yt.channels().list(part="contentDetails", mine=True).execute(num_retries=4)
        uploads = info["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        ids, page = [], None
        for _ in range(20):
            kw = {"pageToken": page} if page else {}
            pl = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, **kw).execute(num_retries=4)
            ids += [x["contentDetails"]["videoId"] for x in pl.get("items", [])]
            page = pl.get("nextPageToken")
            if not page:
                break
        st["total"] = len(ids)
        for i in range(0, len(ids), 50):
            items = yt.videos().list(part="snippet,localizations", id=",".join(ids[i:i + 50])).execute(num_retries=4).get("items", [])
            for v in items:
                sn = v["snippet"]
                have = dict(v.get("localizations") or {})
                missing = targets if overwrite else [x for x in targets if x not in have]
                if not missing:
                    st["skipped"] += 1
                    st["done"] += 1
                    continue
                try:
                    src = sn.get("defaultLanguage") or lang
                    got = translate.localizations(sn.get("title", ""), sn.get("description", ""), missing, src, log=lambda *_: None)
                    if not got:
                        raise RuntimeError("el traductor gratuito no respondió")
                    have.update(got)
                    snippet = {"title": sn.get("title", ""), "description": sn.get("description", ""),
                               "categoryId": sn.get("categoryId") or "27", "defaultLanguage": src}
                    for k in ("tags", "defaultAudioLanguage"):
                        if sn.get(k):
                            snippet[k] = sn[k]
                    yt.videos().update(part="snippet,localizations",
                                       body={"id": v["id"], "snippet": snippet, "localizations": have}).execute(num_retries=4)
                except Exception as e:
                    if "quota" in str(e).lower():
                        raise
                    st["errors"] += 1
                    st["message"] = str(e)[:200]
                st["done"] += 1
        st["state"] = "done"
    except Exception as e:
        st["state"] = "error"
        st["message"] = quota_message(e) or str(e)[:300]


def quota_reset() -> str:
    """Cuándo se renueva el cupo diario de Google (medianoche de California), en tu hora."""
    try:
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo
        night = (datetime.now(ZoneInfo("America/Los_Angeles")) + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        local = night.astimezone()
        day = "hoy" if local.date() == datetime.now().date() else "mañana"
        return f"{day} a las {local:%H:%M}"
    except Exception:
        return "a medianoche de California"


def quota_message(e: Exception) -> str | None:
    """Traduce el límite diario de Google a algo que se entienda; None si el error es otro."""
    if "quota" not in str(e).lower():
        return None
    return (f"YouTube no deja subir más por hoy: se ha gastado el cupo diario de tu proyecto de Google (es el mismo para "
            f"todos tus canales). Se renueva {quota_reset()}. Lo que ya se subió queda guardado: vuelve a pulsar «Subir» y solo "
            f"se subirá lo que falte.")


def upload_project(ch, folder: Path, privacy: str, publish_at: str | None, include_shorts: bool,
                   synthetic: bool, log=print) -> dict:
    out = folder / "subida"
    meta = json.loads((out / "metadatos.json").read_text(encoding="utf-8"))
    plan = [x["iso"] for x in meta.get("schedule", {}).get("items", [])]
    use_plan = publish_at == "plan"
    skip = schedule.excluded_shorts(folder)
    main_at = (plan[0] if plan else None) if use_plan else publish_at
    shorts = meta.get("shorts", [])
    try:  # lo que ya se subió en un intento anterior no se vuelve a subir (saldría duplicado)
        old = json.loads((out / "youtube.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    done = list(old.get("shorts") or [])
    result = {"video": old.get("video"), "shorts": done + [None] * (len(shorts) - len(done))}

    def save():  # tras cada pieza: si la siguiente falla, esta queda apuntada
        (out / "youtube.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    only = meta.get("kind") == "shorts"  # proyecto de Shorts sueltos: no hay vídeo largo
    if not only:
        if result["video"]:
            log("  Vídeo: ya estaba subido")
        else:
            result["video"] = upload(ch, out / "video.mp4", meta["title"], meta["description"], meta["tags"], privacy,
                                     main_at, out / "miniatura.jpg", out / "subtitulos.srt", synthetic, log=log)
            save()
    if only or include_shorts:
        for n, s in enumerate(shorts, 1):
            if result["shorts"][n - 1]:
                log(f"  Short {n}: ya estaba subido")
                continue
            if n in skip:
                log(f"  Short {n}: marcado para no subir")
                continue
            desc = s["description"] if only else s["description"] + f"\n\nFull video: https://youtu.be/{result['video']}"
            i = n - 1 if only else n
            at = (plan[i] if len(plan) > i else None) if use_plan else publish_at
            result["shorts"][n - 1] = upload(ch, out / s["file"], s["title"], desc, meta["tags"], privacy, at,
                                             synthetic=synthetic, log=log)
            save()
    save()
    return result
