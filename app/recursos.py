"""Recursos fijos del canal: el logo y la imagen del presentador, subidos una vez desde Ajustes del canal y
reutilizados en todos los vídeos sin retocar su diseño.

    datos/canales/<id>/recursos/logo.png          logo de la marca (mejor PNG con fondo transparente)
    datos/canales/<id>/recursos/presentador.png   personaje o presentador (mejor PNG con fondo transparente)

En el guion:
    [PRESENTER]  (o [PRESENTADOR], [MODERATOR], [HOST], o [VISUAL: <nombre del presentador>])
        desde aquí hasta la siguiente marca visual se ve al presentador.
    [LOGO]  (o la línea de cabecera «LOGO: yes»)
        el logo aparece en el cierre. En modo «auto» también sale si la narración nombra la marca.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

KINDS = ("logo", "presentador", "avatar")  # avatar: cara pequeña de la cabecera (vídeos por escenas)
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
PRESENTER_TERM = "@presenter"  # búsqueda especial que pone el lector del guion con [PRESENTER]


def folder(ch) -> Path:
    return ch.dir / "recursos"


def file(ch, kind: str) -> Path | None:
    d = folder(ch)
    if kind not in KINDS or not d.is_dir():
        return None
    for p in sorted(d.iterdir()):
        if p.stem == kind and p.suffix.lower() in IMG_EXT:
            return p
    return None


def save(ch, kind: str, data: bytes, filename: str = "") -> Path:
    if kind not in KINDS:
        raise ValueError("Recurso desconocido")
    ext = Path(filename or "").suffix.lower()
    import io
    try:
        img = Image.open(io.BytesIO(data))
        img.verify()
    except Exception:
        raise ValueError("No es una imagen válida. Usa PNG (mejor con fondo transparente), JPG o WEBP.")
    if ext not in IMG_EXT:
        ext = ".png"
    remove(ch, kind)
    folder(ch).mkdir(parents=True, exist_ok=True)
    dest = folder(ch) / f"{kind}{ext}"
    dest.write_bytes(data)
    return dest


def remove(ch, kind: str) -> None:
    while (p := file(ch, kind)) is not None:
        p.unlink()


def info(ch) -> dict:
    out = {}
    for k in KINDS:
        p = file(ch, k)
        out[k] = {"ok": bool(p), "v": int(p.stat().st_mtime) if p else 0}
    return out


def config(ch) -> dict:
    return ch.data.get("recursos") or {}


# --- presentador ---------------------------------------------------------------------------------
def is_presenter(ch, query: str) -> bool:
    q = (query or "").strip().lower()
    if q == PRESENTER_TERM:
        return True
    name = (config(ch).get("presentador_nombre") or "").strip().lower()
    return bool(name) and q == name


def _has_transparency(img: Image.Image) -> bool:
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        alpha = img.convert("RGBA").getchannel("A")
        return alpha.getextrema()[0] < 250
    return False


def _hex(color: str, fallback=(24, 28, 40)) -> tuple[int, int, int]:
    c = (color or "").lstrip("#")
    try:
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except ValueError:
        return fallback


def presenter_frame(ch, size: tuple[int, int], dest_dir: Path) -> Path:
    """Fotograma con el presentador entero, centrado y sin recortar ni retocar. Fondo: si el PNG es transparente,
    un degradado suave con el color del canal; si no, la misma imagen ampliada y desenfocada."""
    src = file(ch, "presentador")
    if not src:
        raise FileNotFoundError("Falta la imagen del presentador (Ajustes del canal > Recursos del canal)")
    w, h = size
    tag = hashlib.md5(f"{src}{src.stat().st_mtime}{w}x{h}{ch.data.get('color')}".encode()).hexdigest()[:8]
    out = dest_dir / f"presentador_{w}x{h}_{tag}.jpg"
    if out.exists():
        return out
    dest_dir.mkdir(parents=True, exist_ok=True)
    img = ImageOps.exif_transpose(Image.open(src))
    transparent = _has_transparency(img)
    img = img.convert("RGBA")
    if transparent:
        base = _hex(ch.data.get("color", ""))
        dark = tuple(int(c * 0.22) for c in base)
        mid = tuple(int(c * 0.55) for c in base)
        bg = Image.new("RGB", (w, h), dark)
        glow = Image.new("L", (w, h), 0)
        ImageDraw.Draw(glow).ellipse((w * 0.1, h * 0.18, w * 0.9, h * 0.95), fill=255)
        glow = glow.filter(ImageFilter.GaussianBlur(min(w, h) * 0.18))
        bg.paste(Image.new("RGB", (w, h), mid), (0, 0), glow)
    else:
        bg = ImageOps.fit(img.convert("RGB"), (w, h)).filter(ImageFilter.GaussianBlur(min(w, h) * 0.03))
        bg = Image.blend(bg, Image.new("RGB", (w, h), (0, 0, 0)), 0.45)
    # el presentador ocupa hasta el 78 % del alto (vertical: 86 % del ancho), apoyado abajo si es transparente
    scale = min(h * 0.78 / img.height, w * (0.86 if h > w else 0.7) / img.width)
    fig = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
    x = (w - fig.width) // 2
    y = (h - fig.height) - int(h * 0.04) if transparent else (h - fig.height) // 2
    if transparent:  # sombra suave para separarlo del fondo
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        a = Image.new("L", (w, h), 0)
        a.paste(fig.getchannel("A"), (x, y + int(h * 0.006)))
        sh.putalpha(a.filter(ImageFilter.GaussianBlur(min(w, h) * 0.012)).point(lambda v: int(v * 0.55)))
        bg = Image.alpha_composite(bg.convert("RGBA"), sh).convert("RGB")
    bg.paste(fig, (x, y), fig)
    bg.save(out, quality=94)
    return out


# --- logo de cierre ------------------------------------------------------------------------------
def mentions_brand(ch, text: str) -> bool:
    name = (config(ch).get("marca_nombre") or "").strip()
    return bool(name) and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text or "", re.IGNORECASE) is not None


def wants_logo(ch, marked: bool, text: str) -> bool:
    """¿Lleva logo de cierre? «auto»: si el guion pone [LOGO] o la narración nombra la marca."""
    if not file(ch, "logo"):
        return False
    mode = (config(ch).get("logo_cierre") or "auto").lower()
    if mode == "nunca":
        return False
    if mode == "siempre":
        return True
    return marked or mentions_brand(ch, text)


def logo_frame(ch, size: tuple[int, int], dest: Path) -> Path:
    """Capa transparente del tamaño del vídeo: velo oscuro y el logo centrado (sin deformarlo)."""
    src = file(ch, "logo")
    w, h = size
    img = ImageOps.exif_transpose(Image.open(src)).convert("RGBA")
    scale = min(w * (0.62 if h > w else 0.42) / img.width, h * 0.3 / img.height)
    logo = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    veil = Image.new("L", (w, h), 0)
    ImageDraw.Draw(veil).rectangle((0, 0, w, h), fill=150)
    layer.paste((0, 0, 0, 255), (0, 0), veil)
    layer.alpha_composite(logo, ((w - logo.width) // 2, (h - logo.height) // 2))
    dest.parent.mkdir(parents=True, exist_ok=True)
    layer.save(dest)
    return dest


def logo_seconds(ch) -> float:
    try:
        return max(1.5, min(float(config(ch).get("segundos_logo") or 3.5), 10.0))
    except (TypeError, ValueError):
        return 3.5
