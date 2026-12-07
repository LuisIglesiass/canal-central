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
    if ch.pub.get("modo") == "ciclo":
        return _plan_cycle(ch, n_shorts, now, others)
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
    if ch.pub.get("modo") == "ciclo":
        return _plan_cycle(ch, 0, now, booked(ch, exclude, now), shorts_only=n)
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



# --------------------------------------------------------------------------- ritmo en ciclo
# publicacion.modo = "ciclo": una secuencia de días que se repite, cada uno con N vídeos largos y M Shorts.
# Ejemplo: [{"videos": 1, "shorts": 0}, {"videos": 0, "shorts": 3}] = un día vídeo, al día siguiente 3 Shorts, y vuelta.
DEFAULT_CYCLE = [{"videos": 1, "shorts": 0}, {"videos": 0, "shorts": 3}]


def cycle(ch) -> list[dict]:
    out = []
    for d in ch.pub.get("ciclo") or DEFAULT_CYCLE:
        try:
            out.append({"videos": max(0, min(5, int(d.get("videos", 0)))), "shorts": max(0, min(10, int(d.get("shorts", 0))))})
        except (TypeError, ValueError, AttributeError):
            continue
    return out or [dict(x) for x in DEFAULT_CYCLE]


def cycle_start(ch) -> date:
    try:
        return date.fromisoformat(ch.pub.get("ciclo_inicio") or "")
    except ValueError:
        return date(2026, 1, 5)


def _add(hhmm: str, hours: int) -> str:
    h, m = (int(x) for x in hhmm.split(":"))
    return f"{(h + hours) % 24:02d}:{m:02d}"


def slot_hours(ch, kind: str, n: int) -> list[str]:
    """Horas de las publicaciones de un día: las que pongas en «horas_videos» / «horas_shorts», o repartidas cada 3 h."""
    key = "horas_videos" if kind == "video" else "horas_shorts"
    base = (ch.pub.get("hora") or "21:00") if kind == "video" else (ch.pub.get("hora_shorts") or "17:00")
    own = [h for h in (ch.pub.get(key) or []) if isinstance(h, str) and ":" in h]
    if not own:
        own = [base] if kind == "video" else ["12:00", base, "20:00"] if base not in ("12:00", "20:00") else ["12:00", "16:00", "20:00"]
    hours = sorted(dict.fromkeys(own))
    while len(hours) < n:
        hours.append(_add(hours[-1], 2))
    return sorted(hours[:n]) if kind == "short" else hours[:n]


def day_plan(ch, d: date) -> dict:
    cyc = cycle(ch)
    return cyc[(d - cycle_start(ch)).days % len(cyc)]


def _kind(o: dict) -> str:
    if o.get("external"):
        return "short" if o["external"].get("short") else "video"
    return "video" if o.get("n") == 0 else "short"


def _free_hours(ch, d: date, kind: str, taken: dict) -> list[str]:
    """Horas libres de ese día para ese tipo de pieza: las del ciclo que no ocupa ya otra publicación."""
    cap = day_plan(ch, d)["videos" if kind == "video" else "shorts"]
    used = taken.get((d, kind), set())
    left = cap - len(used)
    if left <= 0:
        return []
    free = [h for h in slot_hours(ch, kind, cap) if h not in used]
    extra = slot_hours(ch, kind, cap + len(used))
    free += [h for h in extra if h not in used and h not in free and h > (free[-1] if free else "00:00")]
    return free[:left]


def _free_slots(ch, kind: str, start: datetime, others: list, taken: dict, count: int, margin_h: float = 3) -> list[datetime]:
    """Los `count` primeros huecos libres del ciclo para ese tipo de pieza a partir de `start`."""
    tz = _tz(ch)
    out: list[datetime] = []
    d = start.astimezone(tz).date()
    now = datetime.now(tz)
    for _ in range(730):
        for hhmm in _free_hours(ch, d, kind, taken):
            cand = datetime.combine(d, time(*(int(x) for x in hhmm.split(":"))), tzinfo=tz)
            if cand < start or cand - now < timedelta(hours=margin_h):
                continue
            taken.setdefault((d, kind), set()).add(hhmm)
            out.append(cand)
            if len(out) >= count:
                return out
        d += timedelta(days=1)
    return out


def _taken(ch, others: list) -> dict:
    taken: dict = {}
    for o in others:
        taken.setdefault((o["when"].date(), _kind(o)), set()).add(o["when"].strftime("%H:%M"))
    return taken


def _plan_cycle(ch, n_shorts: int, now: datetime, others: list, shorts_only: int = 0) -> dict:
    cyc = cycle(ch)
    taken = _taken(ch, others)
    has_v = any(d["videos"] for d in cyc)
    has_s = any(d["shorts"] for d in cyc)
    items = []
    if shorts_only:
        if not has_s:  # el ciclo no tiene días de Shorts: uno al día en los huecos libres, como siempre
            busy = {o["when"].date() for o in others}
            items, day = [], now
            while len(items) < shorts_only:
                cand = _at(day, ch.pub.get("hora_shorts") or "17:00")
                if cand - now >= timedelta(hours=3) and cand.date() not in busy:
                    items.append({"what": f"Short {len(items) + 1}", "when": cand})
                    busy.add(cand.date())
                day += timedelta(days=1)
            return {"items": [row(ch, it["what"], it["when"]) for it in items],
                    "note": "Tu ciclo no tiene días de Shorts: uno al día en los huecos libres.",
                    "upload_by": (items[0]["when"] - timedelta(hours=2)).strftime("%d/%m %H:%M") if items else "", "tips": []}
        whens = _free_slots(ch, "short", now, others, taken, shorts_only)
        items = [{"what": f"Short {i + 1}", "when": w} for i, w in enumerate(whens)]
        note = "Según tu ciclo: cada Short va al siguiente hueco de Shorts libre."
    else:
        if not has_v:
            return _plan_daily(ch, n_shorts, now, {o["when"].date() for o in others}, others)
        v = _free_slots(ch, "video", now, others, taken, 1)[0]
        items.append({"what": "Vídeo largo", "when": v})
        if n_shorts:
            if has_s:
                whens = _free_slots(ch, "short", v, others, taken, n_shorts)
            else:
                whens = [v + timedelta(days=i + 1) for i in range(n_shorts)]
            items += [{"what": f"Short {i + 1}", "when": w} for i, w in enumerate(whens)]
        note = "Según tu ciclo: el vídeo va al primer día de vídeo libre y sus Shorts a los siguientes huecos de Shorts."
    return {
        "items": [row(ch, it["what"], it["when"]) for it in items],
        "note": note,
        "upload_by": (items[0]["when"] - timedelta(hours=2)).strftime("%d/%m %H:%M") if items else "",
        "tips": [
            "Sube el vídeo largo y los Shorts como privados con antelación y prográmalos a estas horas.",
            "En cada Short, añade el vídeo largo como 'Vídeo relacionado' para llevar espectadores hacia él.",
            "Durante la primera hora tras publicar, responde los comentarios: ayuda a que YouTube lo empuje.",
        ],
    }


def cycle_preview(ch, days: int = 14) -> dict:
    """Los próximos días según el ciclo, con cada hueco ocupado (título) o libre. Para planear qué producir."""
    tz = _tz(ch)
    now = datetime.now(tz)
    others = booked(ch, now=now - timedelta(hours=12))
    taken = _taken(ch, others)
    by_day: dict = {}
    for o in others:
        by_day.setdefault((o["when"].date(), _kind(o)), []).append(o)
    out, free_v, free_s = [], 0, 0
    for i in range(days):
        d = now.date() + timedelta(days=i)
        plan_d = day_plan(ch, d)
        slots = []
        for kind in ("video", "short"):
            cap = plan_d["videos" if kind == "video" else "shorts"]
            got = sorted(by_day.get((d, kind), []), key=lambda o: o["when"])
            for o in got:
                slots.append({"kind": kind, "time": o["when"].strftime("%H:%M"), "title": o.get("piece_title") or o.get("title") or "",
                              "pid": o.get("pid") or "", "extra": False, "past": False})
            for hhmm in _free_hours(ch, d, kind, taken):
                past = datetime.combine(d, time(*(int(x) for x in hhmm.split(":"))), tzinfo=tz) < now + timedelta(hours=3)
                slots.append({"kind": kind, "time": hhmm, "title": "", "pid": "", "extra": False, "past": past})
                if not past:
                    if kind == "video":
                        free_v += 1
                    else:
                        free_s += 1
            if len(got) > cap:
                for sl in slots[-len(got):]:
                    pass
        slots.sort(key=lambda x: (x["time"], x["kind"]))
        out.append({"date": d.isoformat(), "label": f"{DAYS[d.weekday()]} {d.strftime('%d/%m')}",
                    "plan": plan_d, "slots": slots})
    return {"days": out, "free_videos": free_v, "free_shorts": free_s}
