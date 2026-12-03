"""Crea el icono de «Canal Central» para abrirla como una app (lo llaman los instaladores).
macOS: una app en ~/Applications y un acceso en el Escritorio. Windows: accesos en Escritorio y menú Inicio.
El icono solo apunta a esta carpeta: puedes seguir tocando el código. Si mueves la carpeta, vuelve a ejecutarlo."""
from __future__ import annotations

import os
import plistlib
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ICONS = ROOT / "app" / "static"


def mac() -> list[Path]:
    app = Path.home() / "Applications" / "Canal Central.app"
    if app.exists():
        shutil.rmtree(app)
    (app / "Contents" / "MacOS").mkdir(parents=True)
    (app / "Contents" / "Resources").mkdir()
    shutil.copy2(ICONS / "icono.icns", app / "Contents" / "Resources" / "icono.icns")
    # Ventana propia (mac/CanalCentral, ya compilada). Si faltara, se abre en el navegador como antes.
    native = ROOT / "mac" / "CanalCentral"
    info = {"CFBundleName": "Canal Central", "CFBundleDisplayName": "Canal Central",
            "CFBundleIdentifier": "local.canalcentral", "CFBundlePackageType": "APPL",
            "CFBundleIconFile": "icono", "CFBundleShortVersionString": "1.0"}
    if native.exists():
        info.update(CFBundleExecutable="CanalCentral", NSHighResolutionCapable=True,
                    NSAppTransportSecurity={"NSAllowsLocalNetworking": True})
        exe = app / "Contents" / "MacOS" / "CanalCentral"
        shutil.copyfile(native, exe)
        (app / "Contents" / "Resources" / "carpeta.txt").write_text(str(ROOT), encoding="utf-8")
    else:
        info.update(CFBundleExecutable="abrir", LSUIElement=True)
        exe = app / "Contents" / "MacOS" / "abrir"
        exe.write_text(f"#!/bin/bash\ncd {shlex.quote(str(ROOT))} || exit 1\n"
                       f"export PATH=\"/opt/homebrew/bin:/usr/local/bin:$PATH\"\nexec .venv/bin/python lanzador.py\n", encoding="utf-8")
    exe.chmod(0o755)
    with open(app / "Contents" / "Info.plist", "wb") as f:
        plistlib.dump(info, f)
    if native.exists():
        subprocess.run(["codesign", "--force", "--sign", "-", str(app)], capture_output=True)
    made = [app]
    desk = Path.home() / "Desktop" / "Canal Central"
    try:
        if desk.is_symlink():
            desk.unlink()
        if not desk.exists():
            desk.symlink_to(app)
            made.append(desk)
    except OSError:
        pass
    return made


def windows() -> list[Path]:
    target = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    q = lambda p: str(p).replace("'", "''")
    ps = f"""
$w = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {{
  $s = $w.CreateShortcut((Join-Path $dir 'Canal Central.lnk'))
  $s.TargetPath = '{q(target)}'
  $s.Arguments = 'lanzador.py'
  $s.WorkingDirectory = '{q(ROOT)}'
  $s.IconLocation = '{q(ICONS / "icono.ico")}'
  $s.Description = 'Canal Central'
  $s.Save()
}}
"""
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], check=True)
    return [Path("Escritorio") / "Canal Central", Path("Menú Inicio") / "Canal Central"]


if __name__ == "__main__":
    try:
        made = windows() if os.name == "nt" else mac() if sys.platform == "darwin" else []
        for p in made:
            print(f"  Acceso creado: {p}")
    except Exception as e:  # sin icono la app sigue funcionando
        print(f"  No se pudo crear el icono: {e}")
        sys.exit(1)
