"""Histórico diario de cifras de cada canal (suscriptores, visualizaciones totales, vídeos).

YouTube Data API solo da el total acumulado de visualizaciones, no las de «los últimos 30 días». Para saber cuántas
vistas se hacen al mes, la app guarda una foto de esas cifras cada día que la abres y calcula la diferencia.
Se guarda en datos/historial.json: {canal: {"2026-12-02": {"v": vistas, "s": suscriptores, "n": vídeos}}}."""
from __future__ import annotations

import json
from datetime import date, timedelta

from . import settings

FILE = settings.DATA / "historial.json"


VERSION = 2  # definición de las cifras: v2 = suma de las visualizaciones de todos los vídeos


def _load() -> dict:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    except ValueError:
        data = {}
    if data.get("_v") != VERSION:  # fotos hechas con otra definición: no se pueden comparar con las nuevas, se empieza de cero
        return {}
    return {k: v for k, v in data.items() if k != "_v"}


def record(cid: str, views: int, subs: int, videos: int, today: date | None = None) -> None:
    data = _load()
    day = (today or date.today()).isoformat()
    data.setdefault(cid, {})[day] = {"v": views, "s": subs, "n": videos}
    settings.ensure_dirs()
    FILE.write_text(json.dumps({"_v": VERSION, **data}, ensure_ascii=False), encoding="utf-8")


def series(cid: str) -> dict:
    return _load().get(cid, {})


def month_views(cid: str, today: date | None = None) -> dict:
    """Vistas ganadas en los últimos 30 días a partir de las fotos diarias.
    Si aún no hay 30 días de histórico, usa los que haya y proyecta el resto (`proyeccion`)."""
    today = today or date.today()
    pts = sorted(series(cid).items())
    if len(pts) < 2:
        return {"vistas": 0, "dias": 0, "proyeccion": 0}
    last_day, last = pts[-1]
    limit = (today - timedelta(days=30)).isoformat()
    old = [p for p in pts if p[0] <= limit]
    first_day, first = old[-1] if old else pts[0]
    dias = (date.fromisoformat(last_day) - date.fromisoformat(first_day)).days
    if dias <= 0:
        return {"vistas": 0, "dias": 0, "proyeccion": 0}
    gained = max(0, last["v"] - first["v"])
    return {"vistas": gained, "dias": min(dias, 30), "proyeccion": round(gained / min(dias, 30) * 30)}


def daily_gains(cids: list[str], days: int = 45) -> list[dict]:
    """Vistas ganadas cada día (suma de los canales), repartiendo los huecos entre fotos a partes iguales."""
    out: dict[str, float] = {}
    for cid in cids:
        pts = sorted(series(cid).items())
        for (d0, a), (d1, b) in zip(pts, pts[1:]):
            span = (date.fromisoformat(d1) - date.fromisoformat(d0)).days
            if span <= 0:
                continue
            per = max(0, b["v"] - a["v"]) / span
            for k in range(1, span + 1):
                day = (date.fromisoformat(d0) + timedelta(days=k)).isoformat()
                out[day] = out.get(day, 0) + per
    start = (date.today() - timedelta(days=days)).isoformat()
    return [{"fecha": d, "vistas": round(v)} for d, v in sorted(out.items()) if d >= start]
