"""Actualizaciones desde GitHub. Se publica con «herramientas/Publicar actualización.command», que cambia VERSION y sube el código;
cada instalación compara su VERSION con la del repositorio y, si hay una más nueva, ofrece instalarla.
Nunca toca la carpeta de datos. Una copia con .git se actualiza con «git pull» y solo si no tiene cambios propios,
para no pisar tu código. La app lo comprueba sola al abrirse y cada 30 minutos, y en Ajustes › Versión hay un botón para
comprobarlo a mano."""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path

import requests

from . import settings

REPO = "LuisIglesiass/canal-central"  # tiene que ser público para que otros puedan actualizarse
BRANCH = "main"
API = f"https://api.github.com/repos/{REPO}/commits/{BRANCH}"
RAW = os.environ.get("CANAL_CENTRAL_ACTUALIZAR_URL", f"https://raw.githubusercontent.com/{REPO}")
ZIP = os.environ.get("CANAL_CENTRAL_ACTUALIZAR_ZIP", f"https://codeload.github.com/{REPO}/zip")
STAMP = re.compile(r"\d{4}\.\d{2}\.\d{2}-\d{4}")
SHA = re.compile(r"[0-9a-f]{40}")
NO_CACHE = {"Cache-Control": "no-cache", "Pragma": "no-cache", "User-Agent": "CanalCentral-actualizador"}
# lo único que se copia a una instalación
FILES = ["app", "lanzador.py", "crear_accesos.py", "requirements.txt", "NOVEDADES.txt", "VERSION"]
EXTRA = {"posix": ["mac", "Instalar.command"]}
_last: dict = {}  # última comprobación, para el botón de Ajustes


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def current() -> str:
    return _read(settings.ROOT / "VERSION") or "desarrollo"


def _is_git() -> bool:
    return (settings.ROOT / ".git").exists()


def _latest_ref() -> str:
    """El commit exacto publicado en main. Pedir VERSION y el zip por commit evita las cachés de GitHub (raw guarda
    «main» hasta 5 minutos y codeload por su lado), que hacían que una instalación viera la versión nueva pero
    descargara la anterior, o no la viera hasta un rato después. Si la API no responde (límite de 60 consultas
    por hora), se usa «main» saltándose la caché."""
    try:
        r = requests.get(API, headers={**NO_CACHE, "Accept": "application/vnd.github.sha"}, timeout=6)
        if r.ok and SHA.fullmatch(r.text.strip()):
            return r.text.strip()
    except requests.RequestException:
        pass
    return BRANCH


def _get(url: str, timeout: int = 8) -> requests.Response:
    if not SHA.search(url):  # una rama cambia; un commit no, así que solo hace falta saltarse la caché con la rama
        url += ("&" if "?" in url else "?") + f"t={int(time.time())}"
    r = requests.get(url, headers=NO_CACHE, timeout=timeout)
    r.raise_for_status()
    return r


def check() -> dict:
    """Compara la versión instalada con la publicada. Nunca lanza: si algo falla lo dice en «error»."""
    info = {"actual": current(), "nueva": "", "disponible": False, "notas": "", "error": "", "git": _is_git(),
            "comprobado": datetime.now().isoformat(timespec="seconds"), "ref": ""}
    try:
        ref = _latest_ref()
        latest = _get(f"{RAW}/{ref}/VERSION").text.strip()
        if not STAMP.fullmatch(latest):
            raise ValueError(latest[:40])
        info["ref"] = ref
        if not STAMP.fullmatch(info["actual"]) or latest > info["actual"]:
            info.update(nueva=latest, disponible=True)
            try:
                notes = _get(f"{RAW}/{ref}/NOVEDADES.txt")
                notes.encoding = "utf-8"
                info["notas"] = notes.text.strip()[:2000]
            except requests.RequestException:
                pass
        else:
            info["nueva"] = latest
    except requests.RequestException:
        info["error"] = "No se ha podido conectar con GitHub. Comprueba tu conexión a internet (o el antivirus/cortafuegos) y vuelve a probar."
    except ValueError:
        info["error"] = "GitHub ha respondido algo inesperado. Vuelve a probar en un par de minutos."
    _last.clear()
    _last.update(info)
    return info


def last() -> dict:
    return dict(_last)


def _run(cmd: list[str], **kw) -> None:
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", creationflags=flags, **kw)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[-600:])


def _same(a: Path, b: Path) -> bool:
    try:
        return b.is_file() and a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()
    except OSError:
        return False


def _copy_file(s: Path, d: Path) -> None:
    """Copia un archivo si ha cambiado. Los que no cambian no se tocan: en Windows un archivo en uso
    (p. ej. una fuente abierta por la app, «WinError 1224») no se puede sobrescribir."""
    if _same(s, d):
        return
    d.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copy2(s, d)
    except OSError:  # WinError 1224 / 32: archivo en uso
        if os.name != "nt":
            raise
        old = d.with_name(d.name + ".viejo")  # Windows deja renombrar un archivo en uso aunque no sobrescribirlo
        try:
            old.unlink(missing_ok=True)
        except OSError:
            pass
        d.rename(old)
        shutil.copy2(s, d)


def _copy(src: Path, dst: Path, names: list[str]) -> None:
    for name in names:
        s, d = src / name, dst / name
        if s.is_dir():
            for f in s.rglob("*"):
                rel = f.relative_to(s)
                if f.is_file() and "__pycache__" not in rel.parts and f.name != ".DS_Store":
                    _copy_file(f, d / rel)
        elif s.exists():
            _copy_file(s, d)


def _git_pull(root: Path, python: str) -> str:
    """Instalación que es una copia de git (clonada del repositorio): se actualiza con git, sin pisar cambios propios."""
    git = shutil.which("git")
    if not git:
        raise RuntimeError("Esta copia se instaló con git, pero git no está disponible. Reinstala con el último paquete.")
    r = subprocess.run([git, "status", "--porcelain", "--untracked-files=no"], cwd=root, capture_output=True, text=True, errors="replace")
    if r.returncode or r.stdout.strip():
        raise RuntimeError("Esta carpeta tiene cambios propios en el código (es una copia de desarrollo). "
                           "Publica o descarta esos cambios antes de actualizar.")
    req = _read(root / "requirements.txt")
    _run([git, "pull", "--ff-only", "origin", BRANCH], cwd=root)
    if _read(root / "requirements.txt") != req:
        _run([python, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(root / "requirements.txt")])
    return current()


def _download(ref: str, dest: str) -> Path:
    r = _get(f"{ZIP}/{ref}", timeout=120)
    zipfile.ZipFile(io.BytesIO(r.content)).extractall(dest)
    src = next((p.parent.parent for p in Path(dest).glob("*/app/server.py")), None)
    if not src or not STAMP.fullmatch(_read(src / "VERSION")):
        raise RuntimeError("La descarga no parece de Canal Central.")
    return src


def apply() -> str:
    """Descarga la versión publicada, comprueba que arranca y la copia encima. Devuelve la versión instalada."""
    root = settings.ROOT
    info = check()
    if info["error"]:
        raise RuntimeError(info["error"])
    if not info["disponible"]:
        raise RuntimeError("Ya tienes la última versión.")
    python = sys.executable.replace("pythonw.exe", "python.exe")
    if info["git"]:
        return _git_pull(root, python)
    names = FILES + EXTRA.get(os.name, [])
    with tempfile.TemporaryDirectory(prefix="canal_central_") as tmp:
        try:
            src = _download(info["ref"], str(Path(tmp) / "a"))
            if _read(src / "VERSION") < info["nueva"] and info["ref"] == BRANCH:
                time.sleep(5)  # GitHub aún servía el zip anterior: un segundo intento
                src = _download(BRANCH, str(Path(tmp) / "b"))
        except (requests.RequestException, zipfile.BadZipFile) as e:
            raise RuntimeError("No se ha podido descargar la actualización. Comprueba tu conexión.") from e
        got = _read(src / "VERSION")
        if STAMP.fullmatch(info["actual"]) and got <= info["actual"]:
            raise RuntimeError(f"GitHub todavía está preparando la versión {info['nueva']}. Vuelve a probar en un par de minutos.")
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
