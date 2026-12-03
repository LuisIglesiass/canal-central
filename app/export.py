"""Copia el vídeo terminado y sus Shorts a la carpeta de exportación del canal: <carpeta>/<título>/."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from .schedule import excluded_shorts



def safe_name(text: str) -> str:
    text = re.sub(r'[\\/:*?"<>|]+', "", text).strip().rstrip(".")
    return re.sub(r"\s+", " ", text)[:120] or "video"


def _copy(src: Path, dst: Path) -> None:
    """Copia solo el contenido (sin permisos ni atributos de macOS, que a veces dan 'Operation not permitted')."""
    tmp = dst.with_name(dst.name + ".part")
    shutil.copyfile(src, tmp)
    try:
        tmp.replace(dst)
    except OSError:
        # macOS no deja sustituir un fichero bloqueado (p. ej. de un intento anterior): guarda una copia nueva
        n = 2
        while (alt := dst.with_name(f"{dst.stem} ({n}){dst.suffix}")).exists():
            n += 1
        tmp.rename(alt)


def export_project(ch, folder: Path) -> Path:
    out = folder / "subida"
    meta = json.loads((out / "metadatos.json").read_text(encoding="utf-8"))
    title = safe_name(meta["title"])
    dest = ch.export_dir / title
    dest.mkdir(parents=True, exist_ok=True)
    if (out / "video.mp4").exists():
        _copy(out / "video.mp4", dest / f"{title}.mp4")
    skip = excluded_shorts(folder)
    for n, s in enumerate(meta.get("shorts", []), 1):
        if n in skip:
            continue
        src = out / s["file"]
        if src.exists():
            _copy(src, dest / f"Short {n} - {safe_name(s['title'].replace('#shorts', '').strip())}.mp4")
    for extra, name in (("miniatura.jpg", "Miniatura.jpg"), ("subtitulos.srt", f"{title}.srt"),
                        ("metadatos.txt", "Datos para subir.txt")):
        if (out / extra).exists():
            _copy(out / extra, dest / name)
    (out / "exportado.json").write_text(json.dumps({"path": str(dest)}, ensure_ascii=False), encoding="utf-8")
    return dest
