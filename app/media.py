"""Utilidades de ffmpeg, con pausa: al pausar se corta el ffmpeg en marcha y la producción se detiene
en el siguiente punto seguro. Al reanudar se aprovecha todo lo ya hecho (voz, planos, capítulos)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path


class MediaError(RuntimeError):
    pass


class DiskFull(MediaError):
    """No queda espacio en el disco del ordenador."""


def free_gb(path: Path | str) -> float:
    """GB libres en el disco donde está esa ruta."""
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    return shutil.disk_usage(str(p)).free / 1e9


def disk_full_msg(path: Path | str) -> str:
    return (f"Disco lleno: solo quedan {free_gb(path):.1f} GB libres en el ordenador. "
            "Libera espacio (Ajustes > Espacio en disco, o la Papelera/Descargas del Mac) y pulsa «Reanudar»: "
            "se aprovecha todo lo ya hecho.")


class Paused(Exception):
    """El usuario ha pausado la producción."""


def _find(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for folder in ("/opt/homebrew/bin", "/usr/local/bin"):
        p = Path(folder) / name
        if p.exists():
            return str(p)
    return None


def _bundled_ffmpeg() -> str | None:
    """ffmpeg que viene dentro del paquete imageio-ffmpeg (lo instala Instalar.command si no hay Homebrew)."""
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


_FORCED = os.environ.get("CANAL_CENTRAL_FFMPEG")  # para pruebas: forzar un ffmpeg concreto
FFMPEG = _FORCED or _find("ffmpeg") or _bundled_ffmpeg() or "ffmpeg"
FFPROBE = None if _FORCED else _find("ffprobe")  # opcional: sin él, la duración se lee de la salida de ffmpeg


def available() -> bool:
    try:
        return subprocess.run([FFMPEG, "-version"], capture_output=True).returncode == 0
    except OSError:
        return False


# Proceso ffmpeg en marcha de cada hilo de producción y peticiones de pausa
_active: dict[int, subprocess.Popen] = {}
_pause: set[int] = set()


def request_pause(thread_id: int) -> None:
    _pause.add(thread_id)
    proc = _active.get(thread_id)
    if proc and proc.poll() is None:
        proc.terminate()


def clear_pause(thread_id: int) -> None:
    _pause.discard(thread_id)


def check_pause() -> None:
    if threading.get_ident() in _pause:
        raise Paused()


def run(cmd: list[str], cwd: Path | None = None) -> None:
    """Ejecuta ffmpeg (el primer elemento puede ser «ffmpeg»: se cambia por el ejecutable encontrado)."""
    check_pause()
    if cmd and cmd[0] == "ffmpeg":
        cmd = [FFMPEG, *cmd[1:]]
    tid = threading.get_ident()
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(cwd) if cwd else None)
    except OSError as e:  # p. ej. «[WinError 2]»: el programa no está donde se esperaba
        raise MediaError(missing_program_msg(cmd[0], e)) from e
    _active[tid] = proc
    try:
        _, stderr = proc.communicate()
    finally:
        _active.pop(tid, None)
    if tid in _pause:
        out = Path(cmd[-1])
        if out.suffix and out.exists():  # archivo a medias: se borra para rehacerlo al reanudar
            out.unlink(missing_ok=True)
        raise Paused()
    if proc.returncode != 0:
        out = Path(cmd[-1])
        if out.suffix and out.exists():  # archivo a medias: se borra para no reutilizarlo roto al reanudar
            out.unlink(missing_ok=True)
        if "No space left on device" in (stderr or ""):
            raise DiskFull(disk_full_msg(out.parent if out.suffix else Path.home()))
        raise MediaError(f"ffmpeg falló:\n{' '.join(cmd)}\n{(stderr or '')[-2000:]}")


SOUNDS_DIR = Path("/System/Library/Sounds")
# Windows: sonidos de aviso del sistema (winsound), con nombre en español
WIN_SOUNDS = {"Asterisco": "SystemAsterisk", "Exclamación": "SystemExclamation", "Pregunta": "SystemQuestion",
              "Predeterminado": "SystemDefault", "Error": "SystemHand"}


def sounds() -> list[str]:
    """Sonidos del sistema disponibles para el aviso de fin."""
    if os.name == "nt":
        return list(WIN_SOUNDS)
    return sorted(p.stem for p in SOUNDS_DIR.glob("*.aiff")) if SOUNDS_DIR.exists() else []


def play_sound(name: str) -> None:
    """Reproduce un sonido del sistema sin bloquear (suena aunque el navegador esté cerrado)."""
    if not name:
        return
    if os.name == "nt":
        try:
            import winsound
            winsound.PlaySound(WIN_SOUNDS.get(name) or "SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC)
        except Exception:
            pass
        return
    f = SOUNDS_DIR / f"{name}.aiff"
    if f.exists() and shutil.which("afplay"):
        try:
            subprocess.Popen(["afplay", str(f)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass


def missing_program_msg(prog: str, e: OSError) -> str:
    """Mensaje claro cuando no se puede abrir un programa (ffmpeg…): su nombre y la ruta que se intentó abrir."""
    return (f"No se pudo abrir el programa «{Path(prog).name}» ({e.strerror or e}). Ruta que se intentó abrir: {prog}. "
            "Si falta, cierra y vuelve a abrir Canal Central (o reinstala con Instalar) y pulsa «Reintentar».")


def popen_ffmpeg(args: list[str], **kw) -> subprocess.Popen:
    try:
        return subprocess.Popen([FFMPEG, *args], **kw)
    except OSError as e:
        raise MediaError(missing_program_msg(FFMPEG, e)) from e


def probe_duration(path: Path) -> float:
    """Duración en segundos (0 si no se puede leer)."""
    if FFPROBE:
        proc = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                              capture_output=True, text=True)
        try:
            return float(json.loads(proc.stdout)["format"]["duration"])
        except Exception:
            pass
    proc = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not m:
        return 0.0
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


MEDIA_EXT = {".mp4", ".mov", ".m4a", ".wav", ".mp3", ".aac"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def drop_broken(folder: Path) -> list[Path]:
    """Borra los archivos de trabajo que quedaron rotos (vacíos o cortados a medias, p. ej. por disco lleno o un cierre):
    así se vuelven a generar al reanudar en vez de hacer fallar a ffmpeg. Devuelve los borrados."""
    gone = []
    if not folder.is_dir():
        return gone
    for f in folder.rglob("*"):
        ext = f.suffix.lower()
        if ext not in MEDIA_EXT and ext not in IMAGE_EXT:
            continue
        try:
            if not f.is_file() or f.is_symlink():
                continue
            broken = f.stat().st_size == 0 or (ext in MEDIA_EXT and probe_duration(f) <= 0)
        except OSError:
            continue
        if broken:
            f.unlink(missing_ok=True)
            gone.append(f)
    return gone


def duration(path: Path) -> float:
    d = probe_duration(path)
    if d <= 0:
        raise MediaError(f"No pude leer la duración de {path}")
    return d


def to_wav(src: Path, dst: Path) -> Path:
    run(["ffmpeg", "-y", "-i", str(src), "-ar", "44100", "-ac", "2", str(dst)])
    return dst


def concat_audio(parts: list[Path], dst: Path, gap_seconds: float = 0.6) -> Path:
    """Une los audios de las secciones con una pausa corta entre ellas."""
    list_file = dst.with_suffix(".txt")
    silence = dst.parent / "_silence.wav"
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", str(gap_seconds), str(silence)])
    lines = []
    for i, p in enumerate(parts):
        lines.append(concat_line(p))
        if i < len(parts) - 1:
            lines.append(concat_line(silence))
    list_file.write_text("\n".join(lines), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "pcm_s16le", str(dst)])
    return dst


def concat_line(p: Path) -> str:
    """Línea «file '...'» de una lista ffconcat: barras normales (también en Windows) y comillas escapadas."""
    return "file '" + p.resolve().as_posix().replace("'", r"'\''") + "'"


def fmt_timestamp(seconds: float) -> str:
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def silences(path: Path, noise_db: int = -35, min_len: float = 0.25) -> list[tuple[float, float]]:
    """Pausas de la voz (inicio, fin): sirven para cortar los Shorts justo entre dos frases."""
    proc = subprocess.run([FFMPEG, "-i", str(path), "-af", f"silencedetect=noise={noise_db}dB:d={min_len}", "-f", "null", "-"],
                          capture_output=True, text=True)
    out, start = [], None
    for line in proc.stderr.splitlines():
        if "silence_start:" in line:
            start = float(line.split("silence_start:")[1].split()[0])
        elif "silence_end:" in line and start is not None:
            out.append((start, float(line.split("silence_end:")[1].split()[0])))
            start = None
    return out
