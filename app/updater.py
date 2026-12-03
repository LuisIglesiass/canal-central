"""Actualizaciones desde GitHub. Se publica con «herramientas/Publicar actualización.command», que cambia VERSION y sube el código;
cada instalación compara su VERSION con la del repositorio y, si hay una más nueva, ofrece instalarla.
Nunca toca la carpeta de datos. En una copia de desarrollo (con .git) está desactivado, para no pisar tu código."""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import requests

from . import settings

REPO = "LuisIglesiass/canal-central"  # tiene que ser público para que otros puedan actualizarse
BRANCH = "main"
RAW = os.environ.get("CANAL_CENTRAL_ACTUALIZAR_URL", f"https://raw.githubusercontent.com/{REPO}/{BRANCH}")
ZIP = os.environ.get("CANAL_CENTRAL_ACTUALIZAR_ZIP", f"https://codeload.github.com/{REPO}/zip/refs/heads/{BRANCH}")
STAMP = re.compile(r"\d{4}\.\d{2}\.\d{2}-\d{4}")
# lo único que se copia a una instalación
FILES = ["app", "lanzador.py", "crear_accesos.py", "requirements.txt", "NOVEDADES.txt", "VERSION"]
EXTRA = {"posix": ["mac", "Instalar.command"]}


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def current() -> str:
    return _read(settings.ROOT / "VERSION") or "desarrollo"


def check() -> dict:
    info = {"actual": current(), "nueva": "", "disponible": False, "notas": ""}
    if (settings.ROOT / ".git").exists():
        return info
    try:
        r = requests.get(f"{RAW}/VERSION", timeout=6)
        r.raise_for_status()
        latest = r.text.strip()
        if STAMP.fullmatch(latest) and (not STAMP.fullmatch(info["actual"]) or latest > info["actual"]):
            info.update(nueva=latest, disponible=True)
            notes = requests.get(f"{RAW}/NOVEDADES.txt", timeout=6)
            if notes.ok:
                notes.encoding = "utf-8"
                info["notas"] = notes.text.strip()[:2000]
    except requests.RequestException:
        pass  # sin internet no se avisa de nada
    return info


def _run(cmd: list[str], **kw) -> None:
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", creationflags=flags, **kw)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-600:])


def _copy(src: Path, dst: Path, names: list[str]) -> None:
    for name in names:
        s, d = src / name, dst / name
        if s.is_dir():
            shutil.copytree(s, d, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        elif s.exists():
            shutil.copy2(s, d)


def apply() -> str:
    """Descarga la versión publicada, comprueba que arranca y la copia encima. Devuelve la versión instalada."""
    root = settings.ROOT
    if not check()["disponible"]:
        raise RuntimeError("No hay ninguna actualización pendiente.")
    names = FILES + EXTRA.get(os.name, [])
    python = sys.executable.replace("pythonw.exe", "python.exe")
    with tempfile.TemporaryDirectory(prefix="canal_central_") as tmp:
        try:
            r = requests.get(ZIP, timeout=120)
            r.raise_for_status()
            zipfile.ZipFile(io.BytesIO(r.content)).extractall(tmp)
        except (requests.RequestException, zipfile.BadZipFile) as e:
            raise RuntimeError("No se ha podido descargar la actualización. Comprueba tu conexión.") from e
        src = next((p.parent.parent for p in Path(tmp).glob("*/app/server.py")), None)
        if not src or not STAMP.fullmatch(_read(src / "VERSION")):
            raise RuntimeError("La descarga no parece de Canal Central.")
        if _read(src / "requirements.txt") != _read(root / "requirements.txt"):
            _run([python, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(src / "requirements.txt")])
        # Antes de copiar nada: ¿la versión nueva se puede cargar en este ordenador?
        env = dict(os.environ, CANAL_CENTRAL_DATOS=str(Path(tmp) / "datos"), PYTHONPATH=str(src), PYTHONUTF8="1")
        _run([python, "-c", "import app.server"], cwd=src, env=env)
        backup = settings.DATA / "copia_anterior"  # por si hubiera que volver atrás
        shutil.rmtree(backup, ignore_errors=True)
        backup.mkdir(parents=True)
        _copy(root, backup, names)
        icon_changed = any((src / n).is_file() and (not (root / n).is_file() or (src / n).read_bytes() != (root / n).read_bytes())
                           for n in ("crear_accesos.py", "mac/CanalCentral"))
        try:
            _copy(src, root, names)
        except OSError:
            _copy(backup, root, names)
            raise
        for f in root.glob("*.command"):
            f.chmod(0o755)
        if icon_changed:
            try:
                _run([python, "crear_accesos.py"], cwd=root)
            except RuntimeError:
                pass  # el icono anterior sigue sirviendo
    return current()
