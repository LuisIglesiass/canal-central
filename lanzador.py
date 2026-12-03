"""Abre Canal Central como una aplicación: arranca el servidor en segundo plano (sin ventana de terminal)
y abre su ventana. El icono «Canal Central» ejecuta este archivo.

    lanzador.py              abre la app (la arranca si hace falta)
    lanzador.py --arrancar   (interno, lo usa la app de Mac) solo arranca el servidor, sin abrir ventana
    lanzador.py --servidor   (interno) mantiene el servidor y lo vuelve a arrancar al pulsar «Reiniciar»

El código sigue siendo editable: cambia lo que quieras y pulsa «Reiniciar» dentro de la app."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("CANAL_CENTRAL_PUERTO", "8770"))
URL = f"http://localhost:{PORT}"
RESTART = 42  # código de salida con el que el servidor pide que lo arranquen de nuevo
LOG = Path(os.environ.get("CANAL_CENTRAL_DATOS", ROOT / "datos")).expanduser() / "registro.log"


def running() -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/settings", timeout=2)
        return True
    except Exception:
        return False


def serve() -> None:
    """Bucle del servidor: si sale con el código de reinicio, se vuelve a arrancar (con el código nuevo)."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONWARNINGS="ignore", HF_HUB_VERBOSITY="error",
               HF_HUB_DISABLE_PROGRESS_BARS="1", CANAL_CENTRAL_LANZADOR="1")
    python = sys.executable.replace("pythonw.exe", "python.exe")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    LOG.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(40):  # al reiniciar, espera a que la app anterior haya soltado el puerto
        if not running():
            break
        time.sleep(0.5)
    while True:
        if LOG.exists() and LOG.stat().st_size > 2_000_000:
            LOG.unlink()
        with open(LOG, "a", encoding="utf-8") as log:
            log.write(f"\n--- arranque {time.strftime('%d/%m %H:%M:%S')} ---\n")
            log.flush()
            code = subprocess.call([python, "-m", "uvicorn", "app.server:app", "--host", "127.0.0.1", "--port", str(PORT),
                                    "--log-level", "warning"], cwd=ROOT, env=env, stdout=log, stderr=log, creationflags=flags)
        if code != RESTART:
            return
        time.sleep(1)


def open_window() -> None:
    """Ventana propia (sin pestañas ni barra de direcciones) si hay Chrome, Edge o Brave; si no, el navegador normal."""
    if sys.platform == "darwin":
        own = Path.home() / "Applications" / "Canal Central.app"
        folder = own / "Contents" / "Resources" / "carpeta.txt"
        if folder.exists() and folder.read_text(encoding="utf-8").strip() == str(ROOT):  # app con ventana propia
            subprocess.Popen(["open", str(own)])
            return
        for app in ("Google Chrome", "Microsoft Edge", "Brave Browser"):
            if Path(f"/Applications/{app}.app").exists():
                subprocess.Popen(["open", "-na", app, "--args", f"--app={URL}"])
                return
    elif os.name == "nt":
        bases = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        for rel in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe",
                    r"BraveSoftware\Brave-Browser\Application\brave.exe"):
            for base in bases:
                exe = Path(base) / rel
                if base and exe.exists():
                    subprocess.Popen([str(exe), f"--app={URL}"])
                    return
    else:
        exe = shutil.which("google-chrome") or shutil.which("chromium")
        if exe:
            subprocess.Popen([exe, f"--app={URL}"])
            return
    webbrowser.open(URL)


def start_detached() -> None:
    cmd = [sys.executable, str(ROOT / "lanzador.py"), "--servidor"]
    kw: dict = {"cwd": ROOT, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(cmd, **kw)


def ensure_running() -> bool:
    if running():
        return True
    start_detached()
    for _ in range(120):
        if running():
            return True
        time.sleep(0.5)
    return False


def main() -> None:
    if "--servidor" in sys.argv:
        serve()
        return
    if "--arrancar" in sys.argv:
        sys.exit(0 if ensure_running() else 1)
    if not ensure_running():
        msg = f"Canal Central no ha podido arrancar. Mira el archivo {LOG}"
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, msg, "Canal Central", 0x10)
        elif sys.platform == "darwin":
            subprocess.run(["osascript", "-e", f'display alert "Canal Central" message "{msg}"'])
        print(msg)
        return
    open_window()


if __name__ == "__main__":
    main()
