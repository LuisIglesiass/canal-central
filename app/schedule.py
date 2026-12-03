"""Calendario de publicación de un canal: vídeo largo el día fijo de la semana y los 3 Shorts repartidos después.

Cada canal tiene su propio calendario (zona horaria, día, horas) y solo se compara con sus propios proyectos."""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


def _tz(ch) -> ZoneInfo:
    try:
        return ZoneInfo(ch.pub.get("zona") or "Europe/Berlin")
    except Exception:
        return ZoneInfo("Europe/Berlin")


DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _at(day: datetime, hhmm: str) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime.combine(day.date(), time(h, m), tzinfo=day.tzinfo)


def row(ch, what: str, w: datetime) -> dict:
    tz = _tz(ch)
    w = w.astimezone(tz)
    ny, la = ZoneInfo("America/New_York"), ZoneInfo("America/Los_Angeles")
    return {
        "what": what,
        "iso": w.isoformat(),
        "local": f"{DAYS[w.weekday()]} {w.strftime('%d/%m')} a las {w.strftime('%H:%M')}",
        "us": f"{w.astimezone(ny).strftime('%H:%M')} Nueva York · {w.astimezone(la).strftime('%H:%M')} Los Ángeles",
    }


def set_manual(ch, sched: dict, isos: list[str], exclude: Path | None = None) -> dict:
    """Fechas puestas a mano (p. ej. las que ya programaste en YouTube). Avisa si coinciden con otro vídeo."""
    tz = _tz(ch)
    items = sched.get("items", [])
    whens = [datetime.fromisoformat(x).astimezone(tz) for x in isos]
    sched["items"] = [row(ch, it["what"], w) for it, w in zip(items, whens)] + items[len(whens):]
    first = datetime.fromisoformat(sched["items"][0]["iso"])
    sched["upload_by"] = (first - timedelta(hours=2)).strftime("%d/%m %H:%M")
    sched["manual"] = True
    clashes = []
    mine = {datetime.fromisoformat(it["iso"]).date(): it["what"] for it in sched["items"]}
    for o in booked(ch, exclude, now=datetime.now(tz) - timedelta(days=60)):
        if o["when"].date() in mine:
            clashes.append(f"{mine[o['when'].date()]} coincide el {o['when'].strftime('%d/%m')} con {o['what']} de «{o['title']}»")
    sched["note"] = ("Ojo: " + "; ".join(clashes) + ".") if clashes else "Fechas puestas a mano."
    return sched


def excluded_shorts(folder: Path) -> set[int]:
    """Números de los Shorts que el usuario ha decidido NO subir (subida/excluidos.json)."""
    try:
        return {int(x) for x in json.loads((folder / "subida" / "excluidos.json").read_text(encoding="utf-8")).get("shorts", [])}
    except (OSError, ValueError):
        return set()


def booked(ch, exclude: Path | None = None, now: datetime | None = None) -> list[dict]:
    """Fechas futuras ya reservadas por otros proyectos (vídeo largo y Shorts). Los archivados no cuentan."""
    tz = _tz(ch)
    now = (now or datetime.now(tz)).astimezone(tz)
    out = []
    if not ch.projects_dir.exists():
        return out
    for folder in sorted(ch.projects_dir.iterdir()):
        if exclude is not None and folder.resolve() == Path(exclude).resolve():
            continue
        if (folder / "archivado.json").exists():  # los archivados no ocupan huecos del calendario
            continue
        meta_file = folder / "subida" / "metadatos.json"
        if not meta_file.exists():
            continue
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            continue
        skip = excluded_shorts(folder)
        for idx, it in enumerate((meta.get("schedule") or {}).get("items", [])):
            if (idx + 1 if meta.get("kind") == "shorts" else idx) in skip:
                continue  # Short que no se va a subir: no ocupa día
            try:
                when = datetime.fromisoformat(it["iso"]).astimezone(tz)
            except Exception:
                continue
            if when >= now - timedelta(hours=1):
                # n: 0 = vídeo largo, k = Short k (en proyectos de «Solo Shorts» todas las piezas son Shorts)
                n = idx + 1 if meta.get("kind") == "shorts" else idx
                short = (meta.get("shorts") or [])
                title = short[n - 1]["title"].replace("#shorts", "").strip() if n and n - 1 < len(short) else meta.get("title", folder.name)
                out.append({"when": when, "what": it.get("what", ""), "title": meta.get("title", folder.name),
                            "piece_title": title if n else meta.get("title", folder.name), "pid": folder.name, "n": n})
    # programados en YouTube que no son de la app (ver pipeline.sync_youtube): también ocupan su día
    ext = ch.dir / "yt_programados.json"
    if ext.exists():
        try:
            for v in json.loads(ext.read_text(encoding="utf-8")):
                when = datetime.fromisoformat(v["iso"]).astimezone(tz)
                if when >= now - timedelta(hours=1):
                    out.append({"when": when, "what": "Short" if v.get("short") else "Vídeo largo", "title": v["title"],
                                "piece_title": v["title"], "pid": None, "n": -1, "external": v})
        except Exception:
            pass
    return sorted(out, key=lambda x: x["when"])


def plan(ch, n_shorts: int, now: datetime | None = None, exclude: Path | None = None) -> dict:
    """Calcula el calendario saltando los días que ya ocupan otros vídeos o Shorts."""
    tz = _tz(ch)
    now = (now or datetime.now(tz)).astimezone(tz)
    others = booked(ch, exclude, now)
    busy: set[date] = {o["when"].date() for o in others}
    if (ch.pub.get("modo") or "diario") == "diario":
        return _plan_daily(ch, n_shorts, now, busy, others)
    # primer día elegido libre, con al menos 20 h de margen para revisar y subir
    day = now
    while True:
        cand = _at(day, ch.pub.get("hora") or "21:00")
        if (cand.weekday() == int(ch.pub.get("dia", 3)) and cand - now >= timedelta(hours=20)
                and cand.date() not in busy):
            break
        day += timedelta(days=1)
    used = {cand.date()}
    offsets = [int(x) for x in ch.pub.get("dias_shorts") or [2, 4, 6]]
    items = [{"what": "Vídeo largo", "when": cand}]
    for i in range(n_shorts):
        off = offsets[i] if i < len(offsets) else 2 * (i + 1)
        d = cand + timedelta(days=off)
        while d.date() in busy or d.date() in used:
            d += timedelta(days=1)
        used.add(d.date())
        items.append({"what": f"Short {i + 1}", "when": _at(d, ch.pub.get("hora_shorts") or "17:00")})
    rows = [row(ch, it["what"], it["when"]) for it in items]
    before = [o for o in others if o["what"] == "Vídeo largo" and o["when"] < cand]
    titles = list(dict.fromkeys(o["title"] for o in before))
    note = (f"Va detrás de {len(titles)} vídeo{'s' if len(titles) > 1 else ''} ya programado{'s' if len(titles) > 1 else ''}: "
            + ", ".join(titles) + ". No se pisa con ninguno.") if titles else ""
    return {
        "items": rows,
        "note": note,
        "upload_by": (cand - timedelta(hours=2)).strftime("%d/%m %H:%M"),
        "tips": [
            "Sube el vídeo largo y los Shorts como privados con antelación y prográmalos a estas horas.",
            "En cada Short, añade el vídeo largo como 'Vídeo relacionado' para llevar espectadores hacia él.",
            "Durante la primera hora tras publicar, responde los comentarios: ayuda a que YouTube lo empuje.",
            "Fija un comentario con una pregunta sobre el tema para animar la conversación.",
        ],
    }


def _plan_daily(ch, n_shorts: int, now: datetime, busy: set, others: list) -> dict:
    """Una publicación al día: el vídeo largo en el primer día libre y cada Short en los días libres siguientes."""
    items, day = [], now
    pieces = ["Vídeo largo"] + [f"Short {i + 1}" for i in range(n_shorts)]
    while len(items) < len(pieces):
        hhmm = (ch.pub.get("hora") or "21:00") if not items else (ch.pub.get("hora_shorts") or "17:00")
        cand = _at(day, hhmm)
        if cand - now >= timedelta(hours=3) and cand.date() not in busy:  # margen mínimo para subirlo
            items.append({"what": pieces[len(items)], "when": cand})
            busy = busy | {cand.date()}
        day += timedelta(days=1)
    before = [o for o in others if o["when"] < items[0]["when"]]
    return {
        "items": [row(ch, it["what"], it["when"]) for it in items],
        "note": f"Una publicación al día: empieza en el primer día libre, después de {len(before)} ya programadas." if before else "Una publicación al día.",
        "upload_by": (items[0]["when"] - timedelta(hours=2)).strftime("%d/%m %H:%M"),
        "tips": [
            "Sube el vídeo largo y los Shorts como privados con antelación y prográmalos a estas horas.",
            "En cada Short, añade el vídeo largo como 'Vídeo relacionado' para llevar espectadores hacia él.",
            "Durante la primera hora tras publicar, responde los comentarios: ayuda a que YouTube lo empuje.",
        ],
    }


def plan_shorts(ch, n: int, now: datetime | None = None, exclude: Path | None = None) -> dict:
    """Shorts sueltos: uno por día a la hora de los Shorts, en los primeros días libres (sin pisar otros vídeos)."""
    tz = _tz(ch)
    now = (now or datetime.now(tz)).astimezone(tz)
    busy: set[date] = {o["when"].date() for o in booked(ch, exclude, now)}
    every = 1 if (ch.pub.get("modo") or "diario") == "diario" else max(1, int(ch.pub.get("cada_dias_shorts") or 1))
    items, day = [], now
    while len(items) < n:
        cand = _at(day, ch.pub.get("hora_shorts") or "17:00")
        margin = 3 if (ch.pub.get("modo") or "diario") == "diario" else 20
        if cand - now >= timedelta(hours=margin) and cand.date() not in busy:
            items.append({"what": f"Short {len(items) + 1}", "when": cand})
            day = cand + timedelta(days=every)
            continue
        day += timedelta(days=1)
    rows = [row(ch, it["what"], it["when"]) for it in items]
    return {
        "items": rows,
        "note": "Un Short por día en los huecos libres del calendario." if n > 1 else "",
        "upload_by": (items[0]["when"] - timedelta(hours=2)).strftime("%d/%m %H:%M") if items else "",
        "tips": [
            "Sube los Shorts como privados con antelación y programa cada uno a su hora.",
            "En cada Short, enlaza como 'Vídeo relacionado' el vídeo largo del canal que más encaje con el tema.",
            "Responde los comentarios durante la primera hora tras publicar.",
        ],
    }

