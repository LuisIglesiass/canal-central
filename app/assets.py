"""Busca y descarga planos gratuitos para un canal.

Vídeo: tus clips (imagenes_locales/), Pexels, Pixabay, NASA y Wikimedia Commons.
Imágenes: NASA, Wikimedia Commons, The Met, Pexels, Pixabay y tus fotos.
Las fuentes y su orden se eligen en los ajustes de cada canal."""
from __future__ import annotations

import hashlib
import io
import random
import re
from dataclasses import dataclass
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from . import settings
from .media import check_pause
from .style import load_font, mix, rgb

TARGET = (2560, 1440)  # algo más grande que 1080p para que el zoom no pixele
UA = {"User-Agent": "canal-central/1.0 (local documentary tool)"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
STOCK = {"pexels", "pixabay"}
MODERN = {"liberty", "city", "cityscape", "skyscraper", "car", "cars", "traffic", "street", "phone", "smartphone", "laptop",
          "computer", "office", "business", "woman", "man", "girl", "boy", "people", "person", "couple", "selfie", "model",
          "fashion", "highway", "airplane", "plane", "train", "bridge", "neon", "night-club", "party", "concert", "drink",
          "beer", "coffee", "food", "kitchen", "lion", "lions", "cat", "dog", "goat", "goats", "zoo", "glass", "bottle",
          "water-glass", "tourist", "tourists", "modern", "construction", "factory", "nyc", "usa", "new-york", "cruise", "kayak",
          "speedboat", "speed", "castle", "equestrian", "reiter", "ai", "generated", "christmas", "wedding", "church", "cathedral",
          "doctor", "medical", "hospital", "businessman", "ipad", "technology", "digital", "smile", "smiling", "portrait"}
# títulos de Commons que delatan una foto moderna aunque salga el yacimiento (aviones sobre Giza, visitas oficiales...)
MODERN_TITLE = {"aircraft", "airplane", "bomber", "jet", "helicopter", "b", "military", "army", "soldiers", "tank", "flag",
                "president", "minister", "visit", "visits", "tourist", "tourists", "car", "bus", "selfie", "hotel", "festival",
                "concert", "protest", "police", "construction", "airport", "f", "usaf", "navy", "nasa", "iss", "satellite"}
# palabras de encuadre que no dicen nada del tema: «close up» no debe bastar para aceptar un vídeo de canicas
_SHOT_WORDS = {"close", "closeup", "view", "shot", "detail", "details", "footage", "slow", "motion", "dark", "light",
               "background", "timelapse", "time", "lapse", "drone", "aerial", "macro", "cinematic", "scene", "wide",
               "dawn", "dusk", "sunset", "sunrise", "night", "morning", "evening"}
_GENERIC = {"ancient", "the", "of", "and", "roman", "greek", "egyptian", "bronze", "age", "drone", "aerial", "ruins", "map",
            "painting", "engraving", "relief", "statue", "temple", "city", "old"}


@dataclass
class Credit:
    source: str
    url: str
    author: str = ""


@dataclass
class Shot:
    path: Path
    kind: str  # "image" | "video" | "monigote" | "pixel" (escenas dibujadas por la app) | "presenter" (recursos del canal)
    query: str = ""
    credit: Credit | None = None


@dataclass
class _Candidate:
    url: str
    kind: str
    credit: Credit
    duration: float = 0.0
    tags: str = ""  # palabras clave de la fuente, para descartar planos modernos


def _local_source(p: Path, root: Path) -> str:
    """Crédito según el nombre o la carpeta (las licencias CC BY piden citarlo):
    «webb/…» → ESA/Webb, «hubble/…» → ESA/Hubble, «wikimedia/…» → Wikimedia Commons, «met/…» → The Met."""
    try:
        p = p.relative_to(root)
    except ValueError:
        pass
    words = set(re.split(r"[^a-z0-9]+", str(p).lower()))
    for key, label in (("webb", "ESA/Webb"), ("hubble", "ESA/Hubble"), ("esa", "ESA"), ("wikimedia", "Wikimedia Commons"),
                       ("commons", "Wikimedia Commons"), ("met", "The Met"), ("nasa", "NASA")):
        if key in words:
            return label
    return "Local"


def _overlap(q: str, text: str) -> float:
    """Parte de las palabras útiles de la búsqueda que aparecen en el texto (compara raíces de 5 letras)."""
    words = {w[:5] for w in re.split(r"[^a-z]+", q.lower()) if len(w) > 2 and w not in _GENERIC}
    toks = {w[:5] for w in re.split(r"[^a-z]+", text.lower()) if len(w) > 2}
    return len(words & toks) / len(words) if words else 1.0


def _get(url: str, **kw) -> requests.Response:
    """GET con reintentos cuando la API pide calma (429): Wikimedia limita las ráfagas de peticiones."""
    import time
    for wait in (2, 5, 10, 0):
        r = requests.get(url, **kw)
        if r.status_code != 429 or not wait:
            return r
        time.sleep(wait)
    return r


class ShotFinder:
    def __init__(self, ch) -> None:
        """`ch` es el canal (channels.Channel): de él salen las fuentes, su orden y la carpeta de imágenes propias."""
        self.ch = ch
        self.local_dir: Path = ch.local_dir
        self.video_sources: list[str] = list(ch.fuentes.get("videos") or [])
        self.image_sources: list[str] = list(ch.fuentes.get("imagenes") or [])
        self.modern_filter: bool = bool(ch.fuentes.get("filtro_moderno"))
        self.video_ratio: float = float(ch.montaje.get("proporcion_video", 0.5))
        self.fallback_query: str = ch.fuentes.get("busqueda_relleno") or ch.data.get("nicho") or "landscape"
        self.pexels_key: str = settings.get("pexels_key") or ""
        self.pixabay_key: str = settings.get("pixabay_key") or ""
        self.nasa_max = int(float(settings.get("nasa_max_mb") or 250) * 1024 * 1024)
        self.video_max = int(float(settings.get("video_max_mb") or 300) * 1024 * 1024)
        self.ink = ch.estilo.get("sombra") or "#0a0a10"
        self.used: set[str] = set()
        self.credits: list[Credit] = []
        self._cache: dict[tuple[str, str, str], list[_Candidate]] = {}
        self._failed: set[str] = set()

    # --- fuentes de vídeo -------------------------------------------------------------
    def _pexels_videos(self, q: str) -> list[_Candidate]:
        if not self.pexels_key:
            return []
        r = requests.get("https://api.pexels.com/videos/search",
                         params={"query": q, "per_page": 15, "orientation": "landscape", "size": "medium"},
                         headers={"Authorization": self.pexels_key, **UA}, timeout=30)
        r.raise_for_status()
        out = []
        for v in r.json().get("videos", []):
            files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and (f.get("width") or 0) >= 1280]
            if not files:
                continue
            best = min(files, key=lambda f: abs((f.get("width") or 0) - 1920))
            slug = re.sub(r"[^a-z]+", " ", v["url"].rstrip("/").rsplit("/", 1)[-1].lower())  # «aerial-view-of-petra-123»
            out.append(_Candidate(best["link"], "video", Credit("Pexels", v["url"], v.get("user", {}).get("name", "")),
                                  float(v.get("duration") or 0), slug.strip() or "video"))
        return out

    def _pixabay_videos(self, q: str) -> list[_Candidate]:
        if not self.pixabay_key:
            return []
        r = requests.get("https://pixabay.com/api/videos/",
                         params={"key": self.pixabay_key, "q": q, "per_page": 15, "safesearch": "true"},
                         headers=UA, timeout=30)
        r.raise_for_status()
        out = []
        for h in r.json().get("hits", []):
            v = h.get("videos", {})
            f = v.get("large") if (v.get("large") or {}).get("url") else v.get("medium")
            if f and f.get("url") and (f.get("width") or 0) >= 1280:
                out.append(_Candidate(f["url"], "video", Credit("Pixabay", h["pageURL"], h.get("user", "")),
                                      float(h.get("duration") or 0), h.get("tags", "")))
        return out

    def _nasa_videos(self, q: str) -> list[_Candidate]:
        """Vídeos de NASA (dominio público, sin clave). Prioriza animaciones y B-roll; evita charlas y ruedas de prensa."""
        r = requests.get("https://images-api.nasa.gov/search", params={"q": q, "media_type": "video"},
                         headers=UA, timeout=30)
        r.raise_for_status()
        skip = ("conference", "briefing", "interview", "press", "panel", "webinar", "lecture", "talks", "speaks",
                "explains", "q&a", "news", "ceremony", "award", "meeting", "chat", "live", "broadcast", "podcast",
                "this week", "what's up", "hangout", "town hall", "testimony", "spanish", "español")
        good = ("b-roll", "broll", "animation", "visualization", "time-lapse", "timelapse", "flyover", "fly-through",
                "simulation", "zoom", "footage", "launch", "render")
        items = []
        for item in r.json().get("collection", {}).get("items", [])[:40]:
            data = (item.get("data") or [{}])[0]
            text = f"{data.get('title', '')} {' '.join(data.get('keywords') or [])} {data.get('description', '')[:300]}".lower()
            if any(w in text for w in skip):
                continue
            items.append((sum(w in text for w in good), item, data))
        items.sort(key=lambda x: -x[0])
        out = []
        for _, item, data in items[:8]:
            try:
                manifest = requests.get(item["href"], headers=UA, timeout=30).json()
            except Exception:
                continue
            for suffix in ("~large.mp4", "~orig.mp4", "~medium.mp4"):
                url = next((u for u in manifest if u.endswith(suffix)), None)
                if not url:
                    continue
                url = url.replace("http://", "https://").replace(" ", "%20")
                try:
                    size = int(requests.head(url, headers=UA, timeout=20, allow_redirects=True).headers.get("Content-Length") or 0)
                except Exception:
                    size = 0
                if size <= self.nasa_max and (size > 0 or suffix != "~orig.mp4"):
                    page = f"https://images.nasa.gov/details/{data.get('nasa_id', '')}"
                    out.append(_Candidate(url, "video", Credit("NASA", page, data.get("center", ""))))
                    break
            if len(out) >= 4:
                break
        return out

    # --- fuentes de imagen ------------------------------------------------------------
    def _nasa(self, q: str) -> list[_Candidate]:
        r = requests.get("https://images-api.nasa.gov/search", params={"q": q, "media_type": "image"},
                         headers=UA, timeout=30)
        r.raise_for_status()
        out = []
        skip = ("conference", "briefing", "portrait", "ceremony", "meeting", "speaks", "award", "press")
        for item in r.json().get("collection", {}).get("items", [])[:12]:
            data = (item.get("data") or [{}])[0]
            text = f"{data.get('title', '')} {data.get('description', '')}".lower()
            if any(w in text for w in skip):
                continue
            try:
                manifest = requests.get(item["href"], headers=UA, timeout=30).json()
            except Exception:
                continue
            large = next((u for u in manifest if u.endswith("~large.jpg")), None) or \
                next((u for u in manifest if u.endswith("~orig.jpg")), None)
            if large:
                large = large.replace("http://", "https://")
                out.append(_Candidate(large, "image", Credit("NASA", large)))
            if len(out) >= 6:
                break
        return out

    def _pexels(self, q: str) -> list[_Candidate]:
        if not self.pexels_key:
            return []
        r = requests.get("https://api.pexels.com/v1/search", params={"query": q, "per_page": 10, "orientation": "landscape"},
                         headers={"Authorization": self.pexels_key, **UA}, timeout=30)
        r.raise_for_status()
        return [_Candidate(p["src"]["large2x"], "image", Credit("Pexels", p["url"], p.get("photographer", "")), tags=p.get("alt") or "")
                for p in r.json().get("photos", [])]

    def _pixabay(self, q: str) -> list[_Candidate]:
        if not self.pixabay_key:
            return []
        r = requests.get("https://pixabay.com/api/", params={"key": self.pixabay_key, "q": q, "image_type": "photo",
                                                             "orientation": "horizontal", "per_page": 10, "safesearch": "true"},
                         headers=UA, timeout=30)
        r.raise_for_status()
        return [_Candidate(h["largeImageURL"], "image", Credit("Pixabay", h["pageURL"], h.get("user", "")), tags=h.get("tags", ""))
                for h in r.json().get("hits", [])]


    # --- fuentes de historia (gratis, sin clave) ----------------------------------------
    _OPEN_LICENSES = ("public domain", "pd", "cc0", "cc by", "cc-by", "no restrictions")

    def _wikimedia(self, q: str) -> list[_Candidate]:
        """Wikimedia Commons: cuadros, mapas, grabados y fotos de ruinas. Solo dominio público o CC BY / BY-SA."""
        r = _get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 20,
            "gsrsearch": f"{q} filetype:bitmap", "prop": "imageinfo", "iiprop": "url|extmetadata|size",
            "iiurlwidth": TARGET[0]})
        r.raise_for_status()
        pages = sorted(r.json().get("query", {}).get("pages", {}).values(), key=lambda pg: pg.get("index", 99))
        out = []
        for pg in pages:
            info = (pg.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata") or {}
            lic = (meta.get("LicenseShortName", {}).get("value") or "").lower()
            if not any(lic.startswith(x) or x in lic for x in self._OPEN_LICENSES) or "nc" in lic.split() or "-nc" in lic:
                continue
            if max(info.get("width") or 0, info.get("height") or 0) < 1000:
                continue
            if set(re.split(r"[^a-z0-9]+", pg.get("title", "").lower())) & MODERN_TITLE:
                continue
            artist = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value") or "").strip()[:80]
            url = info.get("thumburl") or info.get("url")
            if url:
                out.append(_Candidate(url, "image", Credit("Wikimedia Commons", info.get("descriptionurl", url),
                                                           f"{artist} ({lic})" if artist else lic)))
            if len(out) >= 8:
                break
        return out

    def _wikimedia_videos(self, q: str) -> list[_Candidate]:
        """Vídeos de Wikimedia Commons (yacimientos, museos, vuelos de dron). Licencias abiertas, mínimo 1280 px."""
        r = _get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 20,
            "gsrsearch": f"{q} filetype:video", "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime"})
        r.raise_for_status()
        pages = sorted(r.json().get("query", {}).get("pages", {}).values(), key=lambda pg: pg.get("index", 99))
        out = []
        for pg in pages:
            info = (pg.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata") or {}
            lic = (meta.get("LicenseShortName", {}).get("value") or "").lower()
            if not any(lic.startswith(x) or x in lic for x in self._OPEN_LICENSES) or "nc" in lic.split() or "-nc" in lic:
                continue
            if (info.get("width") or 0) < 1280 or (info.get("size") or 0) > self.video_max:
                continue
            if set(re.split(r"[^a-z0-9]+", pg.get("title", "").lower())) & MODERN_TITLE:
                continue
            artist = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value") or "").strip()[:80]
            title = re.sub(r"[^a-z]+", " ", pg.get("title", "").lower())
            if _overlap(q, title) < 0.66:
                continue  # Commons devuelve vídeos que solo comparten una palabra suelta
            out.append(_Candidate(info["url"], "video", Credit("Wikimedia Commons", info.get("descriptionurl", info["url"]),
                                                               f"{artist} ({lic})" if artist else lic),
                                  float(info.get("duration") or 0), title))
            if len(out) >= 6:
                break
        return out

    def _met(self, q: str) -> list[_Candidate]:
        """The Metropolitan Museum of Art, Open Access (CC0): objetos, relieves, esculturas, cuadros."""
        r = requests.get("https://collectionapi.metmuseum.org/public/collection/v1.1/search",
                         params={"q": q, "hasImages": "true", "limit": 15}, headers=UA, timeout=30)
        r.raise_for_status()
        out = []
        for oid in (r.json().get("objectIDs") or [])[:15]:
            try:
                o = requests.get(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}",
                                 headers=UA, timeout=20).json()
            except Exception:
                continue
            if o.get("isPublicDomain") and o.get("primaryImage"):
                out.append(_Candidate(o["primaryImage"], "image",
                                      Credit("The Met", o.get("objectURL", ""), o.get("title", "")[:80])))
            if len(out) >= 6:
                break
        return out

    def _local(self, kind: str, q: str = "", only_matching: bool = False) -> list[_Candidate]:
        """Archivos de imagenes_locales/. Con only_matching, solo los que comparten palabras con la búsqueda
        (el nombre del archivo o de su carpeta: p. ej. «petra-treasury-drone.mp4» o «carthage/clip1.mp4»)."""
        exts = VIDEO_EXT if kind == "video" else IMAGE_EXT
        files = [p for p in self.local_dir.glob("**/*") if p.suffix.lower() in exts]
        random.shuffle(files)
        if only_matching:
            words = {w for w in q.lower().replace("-", " ").split() if len(w) > 2}
            scored = []
            for p in files:
                name = str(p.relative_to(self.local_dir)).lower().replace("-", " ").replace("_", " ")
                hit = sum(w in name for w in words)
                if hit:
                    scored.append((hit, p))
            files = [p for _, p in sorted(scored, key=lambda x: -x[0])]
        return [_Candidate(str(p), kind, Credit(_local_source(p, self.local_dir), p.name)) for p in files]

    def _search(self, source: str, kind: str, q: str, log) -> list[_Candidate]:
        key = (source, kind, q)
        if key in self._cache:
            return self._cache[key]
        if source in self._failed:
            return []
        fn = {("pexels", "video"): self._pexels_videos, ("pixabay", "video"): self._pixabay_videos,
              ("nasa", "video"): self._nasa_videos,
              ("nasa", "image"): self._nasa, ("pexels", "image"): self._pexels, ("pixabay", "image"): self._pixabay,
              ("wikimedia", "image"): self._wikimedia, ("wikimedia", "video"): self._wikimedia_videos,
              ("met", "image"): self._met}.get((source, kind))
        res: list[_Candidate] = []
        try:
            if source == "local":
                res = self._local(kind)
            elif source == "local_match":
                res = self._local(kind, q, only_matching=True)
            elif fn:
                res = fn(q)
                if source in STOCK and self.modern_filter:  # descarta planos claramente modernos o fuera de tema
                    words = {w for w in re.split(r"[^a-z]+", q.lower()) if len(w) > 3} - _SHOT_WORDS
                    keep = []
                    for c in res:
                        toks = set(re.split(r"[^a-z]+", f"{c.credit.url} {c.tags}".lower()))
                        # sin palabras modernas y, si la fuente da etiquetas, al menos una palabra de la búsqueda
                        if not toks & MODERN and (not c.tags or not words or words & toks):
                            keep.append(c)
                    res = keep
        except Exception as e:
            log(f"  · {source} ({kind}) falló para «{q}»: {str(e)[:120]}")
            if "403" in str(e) or "401" in str(e) or "Proxy" in str(e):
                self._failed.add(source)
        self._cache[key] = res
        return res

    # --- API pública ------------------------------------------------------------------
    def find_shots(self, queries: list[str], count: int, dest: Path, log=print, seed: int = 0) -> list[Shot]:
        """Un plano por cada ~SECONDS_PER_SHOT. Las búsquedas se reparten en orden a lo largo de la sección."""
        dest.mkdir(parents=True, exist_ok=True)
        rnd = random.Random(seed)
        queries = queries or [self.fallback_query]
        from . import recursos
        presenter = recursos.file(self.ch, "presentador")
        if any(recursos.is_presenter(self.ch, q) for q in queries) and not presenter:
            log("  · El guion pide el presentador, pero el canal no tiene su imagen (Ajustes del canal > Recursos del canal)")
        for drawn in ("monigote", "pixel"):  # monigotes o pixel-art: cada plano es una escena dibujada, sin descargas
            if drawn in self.video_sources:
                out = []
                for k in range(count):
                    q = queries[min(len(queries) - 1, k * len(queries) // count)]
                    if presenter and recursos.is_presenter(self.ch, q):
                        out.append(Shot(presenter, "presenter", q))
                    else:
                        out.append(Shot(dest / f"{k:03d}_escena.txt", drawn, q if q != recursos.PRESENTER_TERM else "stand"))
                return out
        shots: list[Shot] = []
        for k in range(count):
            check_pause()
            q = queries[min(len(queries) - 1, k * len(queries) // count)]
            if recursos.is_presenter(self.ch, q):
                if presenter:
                    shots.append(Shot(presenter, "presenter", q))
                    continue
                q = self.fallback_query
            # tus archivos cuyo nombre coincide con la búsqueda («velaros-x5-front.jpg» para [VISUAL: Velaros X5])
            # van siempre primero, sean foto o vídeo: el plano del modelo exacto no lo cubre una galería
            own = None
            for kind in ("video", "image"):
                for cand in self._search("local_match", kind, q, log):
                    if cand.url not in self.used:
                        own = cand
                        break
                if own:
                    break
            if own:
                path = self._save(own, dest, len(shots))
                if path:
                    self.used.add(own.url)
                    self.credits.append(own.credit)
                    shots.append(Shot(path, own.kind, q, own.credit))
                    continue
            # Nombres propios («Hattusa Lion Gate», «Standard of Ur») → solo material de archivo: el stock de
            # Pexels/Pixabay devuelve leones o ciudades modernas. Los términos de ambiente («desert dunes») sí usan vídeo.
            archival = self.modern_filter and any(w[:1].isupper() for w in q.split())
            # nombres propios que el plano de stock tiene que mencionar sí o sí («Petra», «Giza», «Colosseum»)
            names = {w.lower() for w in re.findall(r"[A-Z][a-zA-Z]+", q) if w.lower() not in _GENERIC and len(w) > 2}
            want_video = rnd.random() < self.video_ratio
            order = ["video", "image"] if want_video else ["image", "video"]
            shot = None
            for kind in order:
                sources = self.video_sources if kind == "video" else ["local_match", *self.image_sources]
                if archival and kind == "image":
                    sources = [s for s in sources if s not in STOCK]
                for src in sources:
                    for cand in self._search(src, kind, q, log):
                        if cand.url in self.used:
                            continue
                        if archival and src in STOCK:
                            toks = set(re.split(r"[^a-z]+", f"{cand.credit.url} {cand.tags}".lower()))
                            if not names or not names <= toks:
                                continue  # vídeo de stock sin el nombre del lugar: seguramente no es ese lugar
                        path = self._save(cand, dest, len(shots))
                        self.used.add(cand.url)
                        if path:
                            self.credits.append(cand.credit)
                            shot = Shot(path, kind, q, cand.credit)
                            break
                    if shot:
                        break
                if shot:
                    break
            if shot:
                shots.append(shot)
        if not shots:
            log("  · Sin material: uso un fondo de relleno (añade claves de Pexels/Pixabay en Ajustes o tus archivos en Imágenes propias)")
            shots.append(Shot(placeholder(dest / "relleno_0.jpg", label=False, ink=self.ink), "image"))
        i = 0
        while len(shots) < count:  # si faltan, se repiten con otro movimiento
            shots.append(shots[i % len(shots)])
            i += 1
        return shots

    def _save(self, cand: _Candidate, dest: Path, idx: int) -> Path | None:
        name = hashlib.md5(cand.url.encode()).hexdigest()[:10]
        try:
            if cand.kind == "video":
                path = dest / f"{idx:03d}_{name}.mp4"
                if cand.url.startswith("http"):
                    with requests.get(cand.url, headers=UA, timeout=120, stream=True) as r:
                        r.raise_for_status()
                        got = 0
                        with open(path, "wb") as fh:
                            for chunk in r.iter_content(1 << 20):
                                got += len(chunk)
                                if got > self.video_max:
                                    raise ValueError("vídeo demasiado grande")
                                fh.write(chunk)
                else:
                    path.write_bytes(Path(cand.url).read_bytes())
                return path
            if cand.url.startswith("http"):
                r = requests.get(cand.url, headers=UA, timeout=60)
                r.raise_for_status()
                img = Image.open(io.BytesIO(r.content))
            else:
                img = Image.open(cand.url)
            img = ImageOps.exif_transpose(img).convert("RGB")
            if max(img.width, img.height) < 800:
                return None
            img = frame(img, self.ink)
            path = dest / f"{idx:03d}_{name}.jpg"
            img.save(path, quality=92)
            return path
        except Exception:
            return None


def frame(img: Image.Image, ink="#0a0704") -> Image.Image:
    """16:9 sin cortar cabezas ni mapas: si la imagen es vertical o muy distinta, se centra entera
    sobre una versión ampliada y difuminada de sí misma (como en los documentales)."""
    ratio = img.width / img.height
    target_ratio = TARGET[0] / TARGET[1]
    if ratio >= target_ratio * 0.82:
        return ImageOps.fit(img, TARGET, Image.LANCZOS)
    bg = ImageOps.fit(img, TARGET, Image.LANCZOS).filter(ImageFilter.GaussianBlur(40))
    bg = Image.blend(bg, Image.new("RGB", TARGET, rgb(ink)), 0.45)
    fg = ImageOps.contain(img, (int(TARGET[0] * 0.92), int(TARGET[1] * 0.94)), Image.LANCZOS)
    bg.paste(fg, ((TARGET[0] - fg.width) // 2, (TARGET[1] - fg.height) // 2))
    return bg


def placeholder(path: Path, text: str = "", label: bool = True, ink="#0a0a14") -> Path:
    """Fondo de relleno con puntitos de luz, en los colores del canal (si no se encuentra ningún plano)."""
    base = rgb(ink)
    bg = mix(base, (255, 255, 255), 0.06)
    img = Image.new("RGB", TARGET, bg)
    draw = ImageDraw.Draw(img)
    rnd = random.Random(text or str(path))
    for _ in range(900):
        x, y = rnd.randrange(TARGET[0]), rnd.randrange(TARGET[1])
        r = rnd.choice([1, 1, 1, 2, 3])
        draw.ellipse((x, y, x + r, y + r), fill=mix(bg, (255, 255, 255), 0.55))
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    if text and label:
        draw = ImageDraw.Draw(img)
        draw.text((80, TARGET[1] - 160), text, fill=(225, 225, 230), font=load_font(70))
    img.save(path, quality=90)
    return path
