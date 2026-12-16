"""«Mi vídeo»: pones tú el vídeo (por ejemplo una animación hecha con Claude, sin sonido) y el guion.

La app genera la voz con la voz del canal, ajusta el vídeo a la duración de la voz, añade música de fondo y
subtítulos, y deja el resultado listo para subir y programar como cualquier otro proyecto:
    vertical   → un Short   (subida/shorts/short_1.mp4)
    horizontal → un vídeo   (subida/video.mp4)

Archivos del proyecto: original.<ext> (tu vídeo tal cual), guion.txt, ajustes.json (opciones), trabajo/ y subida/."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from . import captions, media, recursos, render, schedule, settings, subtitles, timing
from .media import concat_audio, duration, fmt_timestamp
from .script_parser import Script, parse_script

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".gif"}
GAP = 0.6
TAIL = 0.8  # segundos de vídeo tras la última palabra
# opciones por defecto (se guardan en ajustes.json del proyecto)
DEFAULTS = {"subtitulos": True, "musica": True, "ajuste": "auto"}  # ajuste: auto | video


def wrap_plain(text: str, title: str = "") -> str:
    """Admite un guion en texto normal: si no trae TITLE:, se añade (el título del formulario o las primeras palabras)
    y todo el texto pasa a ser la narración."""
    clean = text.replace("\r\n", "\n").strip()
    if re.search(r"^\s*\**TITLE\**\s*:", clean, re.IGNORECASE | re.MULTILINE):
        return clean
    if not title.strip():
        first = " ".join(re.split(r"(?<=[.!?])\s+", clean, maxsplit=1)[0].split())
        title = first if len(first) <= 70 else first[:70].rsplit(" ", 1)[0] + "…"
    return f"TITLE: {title.strip()[:95] or 'Video'}\nSCRIPT:\n{clean}"


def original(folder: Path) -> Path | None:
    for f in sorted(folder.glob("original.*")):
        if f.suffix.lower() in VIDEO_EXT and f.stat().st_size > 0:
            return f
    return None


def video_info(path: Path) -> tuple[int, int, float]:
    """Ancho, alto (ya girado si el móvil lo grabó de lado) y duración."""
    proc = subprocess.run([media.FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", proc.stderr)
    if not m:
        raise media.MediaError("No reconozco el vídeo. Usa un MP4 o MOV.")
    w, h = int(m.group(1)), int(m.group(2))
    rot = re.search(r"rotation of (-?\d+(?:\.\d+)?)|rotate\s*:\s*(-?\d+)", proc.stderr)
    if rot and abs(round(float(rot.group(1) or rot.group(2)))) % 180 == 90:
        w, h = h, w
    return w, h, media.probe_duration(path)


def fit_plan(video_len: float, voice_len: float, mode: str) -> dict:
    """Cómo encajar el vídeo con la voz.
    auto:  el vídeo dura lo que la voz (+ un respiro). Si la diferencia es pequeña se acelera o ralentiza un poco;
           si el vídeo es mucho más corto se repite en bucle; si es mucho más largo se deja entero a velocidad normal
           (la voz acaba antes y la música sigue): no se pierde nada de tu animación.
    video: el vídeo se queda como está; si la voz es más larga se congela el último fotograma."""
    target = voice_len + TAIL
    if mode == "video":
        total = max(video_len, target)
        return {"speed": 1.0, "loop": False, "freeze": max(0.0, total - video_len), "total": total}
    ratio = target / max(video_len, 0.1)  # >1: hay que alargar el vídeo
    if 0.75 <= ratio <= 1.33:
        return {"speed": ratio, "loop": False, "freeze": 0.0, "total": target}
    if ratio > 1.33:  # vídeo muy corto: un poco más lento y en bucle
        return {"speed": 1.15, "loop": True, "freeze": 0.0, "total": target}
    return {"speed": 1.0, "loop": False, "freeze": 0.0, "total": video_len}  # vídeo mucho más largo: entero, sin tocar


def prepare_video(src: Path, out: Path, vertical: bool, plan: dict, fps: int, rc: render.RenderCtx) -> Path:
    """Vídeo base sin sonido, al tamaño de YouTube (1080×1920 o 1920×1080). Si tu vídeo no tiene esa forma,
    el hueco se rellena con el mismo vídeo ampliado y desenfocado (sin barras negras)."""
    W, H = render.size_for(vertical)
    chain = [f"setpts={plan['speed']:.5f}*PTS"]
    if plan["freeze"] > 0:
        chain.append(f"tpad=stop_mode=clone:stop_duration={plan['freeze']:.3f}")
    pre = ",".join(chain)
    filt = (f"[0:v]{pre},fps={fps},split=2[a][b];"
            f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.08[bg];"
            f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[v]")
    cmd = ["ffmpeg", "-y"]
    if plan["loop"]:
        cmd += ["-stream_loop", "-1"]
    cmd += ["-i", str(src.resolve()), "-filter_complex", filt, "-map", "[v]", "-an", *rc.enc(),
            "-t", f"{plan['total']:.3f}", str(out.resolve())]
    media.run(cmd)
    return out


def produce(ch, folder: Path, job, script: Script, voices: list[Path], durs: list[float], opts: dict) -> None:
    from .pipeline import _hashtags, _keep_schedule, _music_credit  # evita importación circular

    o = {**DEFAULTS, **(opts.get("propio") or {})}
    work, out = folder / "trabajo", folder / "subida"
    src = original(folder)
    if not src:
        raise media.MediaError("Falta tu vídeo en este proyecto. Bórralo y créalo de nuevo subiendo el vídeo.")
    rc = render.RenderCtx(ch)
    g = settings.load()

    # 1. Voz completa (las secciones del guion, si las hay, van seguidas con una pausa breve)
    voice = voices[0] if len(voices) == 1 else concat_audio(voices, work / "voz_completa.wav", GAP)
    vlen = duration(voice)
    starts, t = [], 0.0
    for d in durs:
        starts.append(t)
        t += d + GAP
    words = [timing.words_for(s.narration, voices[i], durs[i]) for i, s in enumerate(script.sections)]

    # 2. Vídeo ajustado a la voz
    job.set_step("Material visual", 30)  # mismos pasos que el resto de proyectos (barra de progreso de la app)
    job.log("  Ajustando tu vídeo a la voz")
    w, h, dlen = video_info(src)
    vertical = h >= w  # vertical o cuadrado → Short
    plan = fit_plan(dlen, vlen, o["ajuste"])
    pct = round(100 / plan["speed"])
    how = ["a velocidad normal" if pct == 100 else f"al {pct} % de velocidad"]
    if plan["loop"]:
        how.append("repetido en bucle")
    if plan["freeze"]:
        how.append(f"último fotograma congelado {plan['freeze']:.1f} s")
    job.log(f"  Tu vídeo: {w}×{h}, {dlen:.1f} s · voz {vlen:.1f} s → {'Short vertical' if vertical else 'vídeo horizontal'} de "
            f"{plan['total']:.1f} s, {', '.join(how)}")
    if plan["total"] > vlen + 4:
        job.log(f"  ℹ️ La voz acaba {plan['total'] - vlen:.0f} s antes que el vídeo (sigue la música). Si quieres, alarga el guion.")
    if vertical and plan["total"] > 180:
        job.log("  ⚠️ Pasa de 3 minutos: YouTube no lo tratará como Short")
    base = prepare_video(src, work / "video_base.mp4", vertical, plan, rc.fps, rc)
    total = plan["total"]
    padded = work / "voz_hasta_el_final.wav"  # la voz con silencio hasta el final: la música llega hasta el último fotograma
    media.run(["ffmpeg", "-y", "-i", str(voice.resolve()), "-af", f"apad=whole_dur={total:.3f}", "-ar", "44100", "-ac", "2",
               str(padded.resolve())])
    voice = padded

    # 3. Subtítulos
    burn, cap_y = None, 0
    W, H = render.size_for(vertical)
    if o["subtitulos"]:
        job.set_step("Montaje", 60)
        job.log("  Subtítulos")
        if vertical:
            groups = []
            for i in range(len(script.sections)):
                groups += timing.chunks(words[i], max_words=4, max_chars=24, offset=starts[i], hold=0.3)
            burn = captions.caption_track(rc.look, captions.short_entries(groups), (W, H), work / "subs", total)
        else:
            groups = []
            for i in range(len(script.sections)):
                groups += timing.chunks(words[i], max_words=9, max_chars=70, offset=starts[i])
            burn = captions.caption_track(rc.look, captions.long_entries(groups), (W, captions.LONG_STRIP), work / "subs", total)
            cap_y = H - captions.LONG_STRIP
    srt_groups = []
    for i in range(len(script.sections)):
        srt_groups += timing.chunks(words[i], max_words=9, max_chars=70, offset=starts[i])
    srt = [(a, b, " ".join(x for x, _, _ in grp)) for a, b, grp in srt_groups]

    # 4. Música y montaje final
    if not o["subtitulos"]:
        job.set_step("Montaje", 75)
    job.state["progress"] = 75
    job.save()
    music = render.pick_music(ch) if o["musica"] else None
    job.log(f"  Música: {music.name if music else ('ninguna (añade pistas en la carpeta de música del canal)' if o['musica'] else 'desactivada')}")
    base_tags = ch.pub.get("hashtags") or "#shorts"
    logo = None  # logo del canal en el cierre (Recursos del canal)
    if recursos.wants_logo(ch, script.logo, " ".join([script.title, *(s.narration for s in script.sections)])):
        logo = recursos.logo_frame(ch, (W, H), work / "logo_cierre.png")
        job.log("  Logo del canal en el cierre")
    if vertical:
        (out / "shorts").mkdir(parents=True, exist_ok=True)
        dest = out / "shorts" / "short_1.mp4"
        render.mux(rc, base, voice, dest, music, total, captions=burn, logo=logo, logo_secs=recursos.logo_seconds(ch))
        subtitles.write_srt(srt, out / "subtitulos.srt")
        first = re.split(r"(?<=[.!?])\s+", script.sections[0].narration.strip())[0]
        body = script.sections[0].caption or script.description.strip() or first
        desc = "\n\n".join(x for x in (body, _hashtags(script.tags, base_tags), _music_credit(music)) if x)
        shorts_meta = [{"file": "shorts/short_1.mp4", "title": f"{script.title} #shorts"[:100], "description": desc[:4900],
                        "duration": fmt_timestamp(total)}]
        cal = _keep_schedule(out, 1) or schedule.plan_shorts(ch, 1, exclude=folder)
        meta = {"kind": "shorts", "own_video": True, "title": script.title[:100], "description": script.description.strip(),
                "tags": script.tags, "duration": "1 Short", "shorts": shorts_meta, "thumbnail_prompts": [], "schedule": cal,
                "sections": [], "seconds": round(total)}
        blocks = f"SHORT 1 · shorts/short_1.mp4\nTÍTULO: {shorts_meta[0]['title']}\nDESCRIPCIÓN:\n{desc}"
    else:
        render.mux(rc, base, voice, out / "video.mp4", music, total, captions=burn, caption_y=cap_y, logo=logo,
                   logo_secs=recursos.logo_seconds(ch))
        subtitles.write_srt(srt, out / "subtitulos.srt")
        description = "\n\n".join(x for x in (script.description.strip(), _music_credit(music)) if x)
        cal = _keep_schedule(out, 1) or schedule.plan(ch, 0, exclude=folder)
        meta = {"own_video": True, "title": script.title[:100], "description": description, "tags": script.tags,
                "duration": fmt_timestamp(total), "shorts": [], "thumbnail_prompts": [], "schedule": cal,
                "sections": [{"title": s.title, "start": fmt_timestamp(starts[i])} for i, s in enumerate(script.sections)]}
        blocks = f"TÍTULO\n{meta['title']}\n\nDESCRIPCIÓN\n{description}"
    (out / "metadatos.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    plan_txt = "\n".join(f"- {r['what']}: {r['local']} ({r['us']})" for r in cal["items"])
    (out / "metadatos.txt").write_text(f"{blocks}\n\nTAGS\n{', '.join(script.tags)}\n\nCALENDARIO\n{plan_txt}\n", encoding="utf-8")
    job.set_step("Paquete de subida", 95)
    if not g.get("guardar_temporales"):
        shutil.rmtree(work / "subs", ignore_errors=True)
