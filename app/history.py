"""Histórico diario de cifras de cada canal (suscriptores, visualizaciones totales, vídeos).

YouTube Data API solo da el total acumulado de visualizaciones, no las de «los últimos 30 días». Para saber cuántas
vistas se hacen al mes, la app guarda una foto de esas cifras cada día que la abres y calcula la diferencia.
Se guarda en datos/historial.json: {canal: {"2026-12-02": {"v": vistas, "s": suscriptores, "n": vídeos}}}."""
from __future__ import annotations

import json
from datetime import date, timedelta

from . import settings

FILE = settings.DATA / "historial.json"


STATS_FROM = date(2026, 12, 1)  # las medias y el ritmo solo cuentan desde aquí (lo anterior no es comparable)
VERSION = 2  # definición de las cifras: v2 = suma de las visualizaciones de todos los vídeos


def _load() -> dict:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    except ValueError:
        data = {}
    if data.get("_v") != VERSION:  # fotos hechas con otra definición: no se pueden comparar con las nuevas, se empieza de cero
        return {}
    return {k: v for k, v in data.items() if k != "_v"}


AN_FILE = settings.DATA / "analytics.json"


def record_analytics(cid: str, rows: dict) -> None:
    """Vistas por día que da YouTube Analytics (cifras exactas). Sustituyen a las deducidas de las fotos diarias."""
    try:
        data = json.loads(AN_FILE.read_text(encoding="utf-8")) if AN_FILE.exists() else {}
    except ValueError:
        data = {}
    data.setdefault(cid, {}).update(rows)
    settings.ensure_dirs()
    AN_FILE.write_text(json.dumps(data), encoding="utf-8")


def analytics_series(cid: str) -> dict:
    try:
        return json.loads(AN_FILE.read_text(encoding="utf-8")).get(cid, {}) if AN_FILE.exists() else {}
    except ValueError:
        return {}


def daily_map(cid: str) -> dict[str, float]:
    """Vistas de cada día de un canal: las exactas de YouTube Analytics donde las hay y, para los días que aún no
    han llegado (retraso de 1-3 días), la diferencia entre las fotos diarias."""
    out: dict[str, float] = {}
    pts = sorted(series(cid).items())
    for (d0, a), (d1, b) in zip(pts, pts[1:]):
        span = (date.fromisoformat(d1) - date.fromisoformat(d0)).days
        if span <= 0:
            continue
        per = max(0, b["v"] - a["v"]) / span
        for k in range(1, span + 1):
            out[(date.fromisoformat(d0) + timedelta(days=k)).isoformat()] = per
    exact = analytics_series(cid)
    if exact:
        last_exact = max(exact)
        snap = out
        out = {d: float(v) for d, v in exact.items()}
        after = sorted(d for d in snap if d > last_exact)
        if after and pts:
            # Las fotos diarias van con retraso respecto a Analytics: el salto que una foto ve el día 6 pueden ser
            # vistas que Analytics ya puso en los días 4-5. Para no contarlas dos veces, lo que falta después del
            # último dato exacto es el total actual menos lo que Analytics ya ha contado.
            first_day = min(exact)
            covers_all = exact[first_day] == 0  # Analytics llega a antes de que el canal tuviera vistas
            if covers_all:
                rest = max(0.0, pts[-1][1]["v"] - sum(exact.values()))
                weights = [snap[d] for d in after]
                tot = sum(weights)
                for d, w in zip(after, weights):
                    out[d] = rest * (w / tot if tot else 1 / len(after))
            else:  # canal más antiguo que la ventana de Analytics: se usa la diferencia entre fotos
                for d in after:
                    out[d] = snap[d]
    return out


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
    exact = analytics_series(cid)
    if exact:  # con Analytics se suman las vistas reales de los últimos 30 días
        dm = daily_map(cid)
        since = max(today - timedelta(days=30), STATS_FROM - timedelta(days=1)).isoformat()
        win = {d: v for d, v in dm.items() if since < d <= today.isoformat()}
        dias = min(30, len(win))
        gained = round(sum(win.values()))
        return {"vistas": gained, "dias": dias, "proyeccion": round(gained / dias * 30) if dias else 0, "exacto": True}
    pts = [p for p in sorted(series(cid).items()) if p[0] >= STATS_FROM.isoformat()]
    if len(pts) < 2:
        return {"vistas": 0, "dias": 0, "proyeccion": 0}
    last_day, last = pts[-1]
    limit = max(today - timedelta(days=30), STATS_FROM).isoformat()
    old = [p for p in pts if p[0] <= limit]
    first_day, first = old[-1] if old else pts[0]
    dias = (date.fromisoformat(last_day) - date.fromisoformat(first_day)).days
    if dias <= 0:
        return {"vistas": 0, "dias": 0, "proyeccion": 0}
    gained = max(0, last["v"] - first["v"])
    return {"vistas": gained, "dias": min(dias, 30), "proyeccion": round(gained / min(dias, 30) * 30)}


def daily_gains(cids: list[str], days: int = 45) -> list[dict]:
    """Vistas ganadas cada día (suma de los canales) y el desglose por canal en `canales`."""
    out: dict[str, float] = {}
    per: dict[str, dict[str, float]] = {}
    for cid in cids:
        for d, v in daily_map(cid).items():
            out[d] = out.get(d, 0) + v
            per.setdefault(d, {})[cid] = per.get(d, {}).get(cid, 0) + v
    start = max(date.today() - timedelta(days=days), STATS_FROM).isoformat()
    return [{"fecha": d, "vistas": round(v), "canales": {c: round(x) for c, x in per[d].items()}}
            for d, v in sorted(out.items()) if d >= start]
