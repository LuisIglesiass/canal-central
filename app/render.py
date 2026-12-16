"""Montaje con ffmpeg (solo filtros incluidos en cualquier instalación: nada de libass ni drawtext).

- planos de vídeo real e imágenes con movimiento variado
- transiciones cruzadas (xfade) entre planos
- rótulo de capítulo con la identidad del canal (moderno o clásico)
- capa opcional: estrellas que flotan y titilan, o destellos de luz cálida en algunos cortes
- etalonaje (neutro, cálido o frío), viñeta y grano
Todo lo que cambia de un canal a otro sale de su perfil a través de RenderCtx."""
from __future__ import annotations

import math
import random
import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import settings
from .assets import Shot
from .media import MediaError, concat_line, popen_ffmpeg, probe_duration, run
from .style import Look

SMOOTH_TRANSITIONS = [("fade", 3), ("dissolve", 2), ("smoothleft", 1), ("smoothright", 1), ("smoothup", 1)]
VARIED_TRANSITIONS = [("dissolve", 5), ("fade", 3), ("smoothleft", 2), ("smoothright", 2), ("zoomin", 2), ("hblur", 1),
                      ("coverleft", 1), ("fadegrays", 1)]
GRADES = {
    "neutro": ["eq=contrast=1.04:saturation=1.08", "vignette=angle=PI/5:eval=init"],
    # sombras algo frías, luces cálidas, contraste suave (aspecto de documental)
    "calido": ["colorbalance=rs=-0.03:bs=0.03:rh=0.05:gh=0.01:bh=-0.05", "eq=contrast=1.07:saturation=0.93:gamma=0.98",
               "vignette=angle=PI/4.5:eval=init"],
    "plano": [],  # sin viñeta ni color: fondos claros (monigotes)
    "frio": ["colorbalance=rs=-0.02:bs=0.04:rh=-0.02:bh=0.03", "eq=contrast=1.06:saturation=0.96",
             "vignette=angle=PI/5:eval=init"],
}


class RenderCtx:
    """Ajustes de render de un canal (y los globales de calidad), resueltos una vez por producción."""

    def __init__(self, ch) -> None:
        g = settings.load()
        self.ch = ch
        self.fps = int(g.get("fps") or 25)
        self.preset = g.get("x264_preset") or "veryfast"
        self.smooth = bool(g.get("zoom_suave", True))
        self.T = float(ch.montaje.get("transicion", 0.8))
        self.crf = str(int(ch.montaje.get("calidad_crf", 20)))
        self.estilo = ch.estilo
        self.look = Look(ch.estilo)
        self.classic = ch.estilo.get("rotulo") == "clasico"

    def enc(self, crf: str | None = None) -> list[str]:
        return ["-c:v", "libx264", "-preset", self.preset, "-crf", crf or self.crf, "-pix_fmt", "yuv420p"]


def size_for(vertical: bool) -> tuple[int, int]:
    return (1080, 1920) if vertical else (1920, 1080)


# --- planos -------------------------------------------------------------------------------
def _motion(kind: int, frames: int, out_w: int, out_h: int, fps: int) -> str:
    D = max(frames - 1, 1)
    p = f"(on/{D})"
    ease = f"(0.5-0.5*cos(PI*{p}))"  # suaviza el arranque y la frenada
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    options = [
        (f"1+0.18*{ease}", cx, cy),                                   # acercar
        (f"1.18-0.18*{ease}", cx, cy),                                # alejar
        ("1.15", f"(iw-iw/zoom)*{ease}", cy),                         # barrido a la derecha
        ("1.15", f"(iw-iw/zoom)*(1-{ease})", cy),                     # barrido a la izquierda
        (f"1.05+0.15*{ease}", f"(iw-iw/zoom)*{ease}", f"(ih-ih/zoom)*{ease}"),          # diagonal acercando
        (f"1.2-0.12*{ease}", f"(iw-iw/zoom)*(1-{ease})", f"(ih-ih/zoom)*(0.3+0.4*{ease})"),  # diagonal alejando
        ("1.15", cx, f"(ih-ih/zoom)*(1-{ease})"),                     # subir
    ]
    z, x, y = options[kind % len(options)]
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={out_w}x{out_h}:fps={fps}"


def _video_seed(shot) -> int:
    """Número fijo por vídeo (sale de su carpeta de trabajo): la ropa y los colores cambian de un vídeo a otro
    pero se mantienen en todas las escenas del mismo, y también en sus Shorts."""
    import zlib
    try:
        return zlib.crc32(str(Path(shot.path).parents[2]).encode()) % 100000
    except Exception:
        return 0


def card_visible_until(rc: RenderCtx, cover: bool) -> float:
    """Segundo en que el rótulo del capítulo (o la portada) termina de desaparecer en render_section."""
    if rc.classic:
        return (6.8 if cover else 4.8) + 1.2
    return (6.0 if cover else 4.5) + 1.0


def shot_clip(rc: RenderCtx, shot: Shot, seconds: float, out: Path, vertical: bool = False, seed: int = 0,
              quiet: float = 0.0) -> Path:
    """`quiet`: segundos del principio en que la escena no pone rótulos propios (está el del capítulo encima)."""
    fps = rc.fps
    w, h = size_for(vertical)
    frames = max(int(round(seconds * fps)), 2)
    rnd = random.Random(seed)
    enc = [*rc.enc("20"), "-an"]
    if shot.kind == "monigote":
        from . import monigote
        return monigote.render_clip(shot.query, frames / fps, out, (w, h), fps, accent=rc.look.accent,
                                    font_family=rc.estilo.get("fuente_titulos", ""), seed=seed, enc=enc[:-1],
                                    look=rc.estilo.get("monigote_estilo", "cine"), video_seed=_video_seed(shot),
                                    character=rc.estilo.get("personaje", ""), ambiente=rc.estilo.get("ambiente", ""))
    if shot.kind == "presenter":  # presentador del canal: entero, sin recortes, con un acercamiento muy suave
        from . import recursos
        big = (w * 2, h * 2)
        still = recursos.presenter_frame(rc.ch, big, settings.CACHE_DIR / "recursos" / rc.ch.id)
        ease = f"(0.5-0.5*cos(PI*(on/{max(frames - 1, 1)})))"
        zoom = (f"zoompan=z='1+0.05*{ease}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:"
                f"s={w}x{h}:fps={fps}")
        run(["ffmpeg", "-y", "-loop", "1", "-i", str(still), "-vf", zoom, "-frames:v", str(frames), "-r", str(fps),
             *enc, str(out)])
        return out
    if shot.kind == "pixel":
        from . import pixel
        return pixel.render_clip(shot.query, frames / fps, out, (w, h), fps, seed=seed, enc=enc[:-1],
                                 video_seed=_video_seed(shot), quiet=quiet)
    if shot.kind == "video":
        dur = probe_duration(shot.path)
        if dur > 0.5:
            slow = 1.0 if dur >= seconds + 0.2 else min(seconds / dur * 1.02, 3.0)
            usable = dur * slow
            if dur > 40:  # vídeos largos (p. ej. NASA): evita la intro con logos y los créditos finales
                start = rnd.uniform(dur * 0.12, max(dur * 0.12, dur * 0.8 - seconds))
            else:
                start = rnd.uniform(0, max(0.0, min(usable - seconds, usable * 0.5))) / slow
            vf = (f"setpts={slow:.4f}*(PTS-STARTPTS),scale={w}:{h}:force_original_aspect_ratio=increase,"
                  f"crop={w}:{h},fps={fps},tpad=stop_mode=clone:stop_duration={seconds}")
            try:
                run(["ffmpeg", "-y", "-ss", f"{start:.2f}", "-i", str(shot.path), "-vf", vf,
                     "-frames:v", str(frames), *enc, str(out)])
                return out
            except MediaError:
                pass  # vídeo defectuoso: seguimos con un fotograma fijo
        still = out.with_suffix(".jpg")
        run(["ffmpeg", "-y", "-i", str(shot.path), "-frames:v", "1", str(still)])
        shot = Shot(still, "image")
    if vertical:
        pre = "scale=-2:3840,crop=2160:3840"
    else:
        pre = "scale=3840:2160" if rc.smooth else "scale=2560:1440"
    vf = f"{pre},{_motion(rnd.randrange(7), frames, w, h, fps)}"
    run(["ffmpeg", "-y", "-loop", "1", "-i", str(shot.path), "-vf", vf, "-frames:v", str(frames), "-r", str(fps), *enc, str(out)])
    return out


# --- capas gráficas -------------------------------------------------------------------------
def star_layer(rc: RenderCtx, vertical: bool = False, seconds: int = 12) -> Path:
    """Bucle perfecto de estrellas que flotan y titilan, sobre negro (se mezcla en modo 'screen'). Se guarda en caché."""
    w, h = size_for(vertical)
    out = settings.CACHE_DIR / f"estrellas_{w}x{h}_{rc.fps}.mp4"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    fps = rc.fps
    n_frames = seconds * fps
    rnd = random.Random(42 + vertical)
    stars = []
    for _ in range(140):
        stars.append(dict(x=rnd.uniform(0, w), y=rnd.uniform(0, h), r=rnd.choice([1.0, 1.2, 1.5, 2.0, 2.6]),
                          ax=rnd.uniform(4, 22), ay=rnd.uniform(3, 14), ph=rnd.uniform(0, 2 * math.pi),
                          m=rnd.choice([1, 2, 3]), tw=rnd.uniform(0, 2 * math.pi), b=rnd.uniform(0.35, 1.0)))
    tmp = out.with_name(out.stem + ".part.mp4")
    proc = popen_ffmpeg(["-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
                         "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(tmp)],
                        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        img = Image.new("RGB", (w, h), (0, 0, 0))
        d = ImageDraw.Draw(img)
        for s in stars:
            x = s["x"] + s["ax"] * math.sin(t + s["ph"])
            y = s["y"] + s["ay"] * math.cos(t + s["ph"])
            lum = int(255 * s["b"] * (0.55 + 0.45 * math.sin(s["m"] * t + s["tw"])))
            r = s["r"]
            d.ellipse((x - r, y - r, x + r, y + r), fill=(lum, lum, min(255, lum + 20)))
        img = img.filter(ImageFilter.GaussianBlur(0.7))
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise MediaError("No se pudo generar la capa de estrellas")
    tmp.replace(out)
    return out


def light_leak(vertical: bool = False) -> Path:
    """Destello de luz cálida (PNG transparente) que barre la imagen en algunos cortes. Se guarda en caché."""
    w, h = size_for(vertical)
    out = settings.CACHE_DIR / f"destello_{w}x{h}.png"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    s = 4  # se dibuja pequeño y se amplía: más rápido y más suave
    small = Image.new("RGBA", (w // s, h // s), (0, 0, 0, 0))
    d = ImageDraw.Draw(small)
    sw, sh = small.size
    for cx, cy, rx, ry, col in ((0.30, 0.45, 0.30, 0.65, (255, 150, 60, 85)), (0.18, 0.30, 0.13, 0.32, (255, 210, 140, 115)),
                                (0.45, 0.70, 0.22, 0.40, (255, 110, 40, 60))):
        d.ellipse(((cx - rx) * sw, (cy - ry) * sh, (cx + rx) * sw, (cy + ry) * sh), fill=col)
    small = small.filter(ImageFilter.GaussianBlur(sw * 0.09))
    small.resize((w, h), Image.BICUBIC).save(out)
    return out


def _tracked(d: ImageDraw.ImageDraw, text: str, font, spacing: float) -> float:
    return sum(d.textlength(ch, font=font) for ch in text) + spacing * (len(text) - 1)


def _draw_tracked(d: ImageDraw.ImageDraw, xy: tuple[float, float], text: str, font, spacing: float, fill) -> None:
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + spacing


def chapter_card(rc: RenderCtx, out: Path, number: int, title: str, vertical: bool = False, place: str = "",
                 cover: str = "") -> Path:
    if rc.estilo.get("pixel"):  # rótulo «LEVEL n» en píxeles
        from . import pixel
        return pixel.chapter_card(out, number, title, size_for(vertical), cover=cover, channel=rc.ch.name, place=place)
    return (_card_classic if rc.classic else _card_modern)(rc, out, number, title, vertical, place, cover)


def _card_modern(rc: RenderCtx, out: Path, number: int, title: str, vertical: bool, place: str, cover: str) -> Path:
    """Rótulo limpio: «C H A P T E R  1» en el color de los rótulos, título en mayúsculas y un filete."""
    look = rc.look
    w, h = size_for(vertical)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    band = Image.new("L", (w, h), 0)
    bd = ImageDraw.Draw(band)
    cy = h // 2
    for y in range(h):  # franja oscura suave detrás del texto
        a = max(0, 190 - abs(y - cy) * 190 // (h // 4))
        bd.line([(0, y), (w, y)], fill=a)
    img.paste((*look.ink, 255), (0, 0), band)
    d = ImageDraw.Draw(img)
    gold, white = (*look.card_accent, 255), (*look.text, 255)
    small, big = look.font("label", int(h * 0.028)), look.font("title", int(h * 0.068))
    label = " ".join(f"CHAPTER {look.number(number)}")  # tracking amplio
    chapter_line = ""
    if cover:  # portada: nombre del canal, título del vídeo y, si se quiere, el primer capítulo debajo
        label = " ".join(rc.ch.name.upper())
        chapter_line = f"Chapter {look.number(number)}  ·  {title}" if title else ""
        title, place = cover, place if title else ""
    tw = d.textlength(label, font=small)
    d.text(((w - tw) / 2, cy - h * 0.095), label, font=small, fill=gold)
    lines = textwrap.wrap(title.upper(), width=26 if not vertical else 16)
    y = cy - h * 0.035
    for line in lines[:2]:
        tw = d.textlength(line, font=big)
        d.text(((w - tw) / 2, y), line, font=big, fill=white)
        y += h * 0.08
    if chapter_line:
        f = look.font("place", int(h * 0.032))
        tw = d.textlength(chapter_line, font=f)
        d.text(((w - tw) / 2, y + h * 0.008), chapter_line, font=f, fill=(*look.text, 255))
        y += h * 0.052
    if place:
        f = look.font("place", int(h * 0.03))
        tw = d.textlength(place, font=f)
        d.text(((w - tw) / 2, y + h * 0.005), place, font=f, fill=(*look.card_soft, 255))
        y += h * 0.05
    lw = w * 0.08
    d.line([((w - lw) / 2, y + h * 0.02), ((w + lw) / 2, y + h * 0.02)], fill=gold, width=max(2, h // 400))
    img.save(out)
    return out


def _card_classic(rc: RenderCtx, out: Path, number: int, title: str, vertical: bool, place: str, cover: str) -> Path:
    """Rótulo de documental clásico: «CHAPTER III», ornamento, título en serif y lugar/fecha.
    Con `cover` (título del vídeo) se convierte en la portada del relato: nombre del canal, título de la historia
    y debajo, en cursiva, el primer capítulo."""
    look = rc.look
    w, h = size_for(vertical)
    u = h / 1080 if not vertical else w / 1080  # unidad de escala
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shade = Image.new("L", (w, h), 0)
    sd = ImageDraw.Draw(shade)
    cy = h // 2
    for y in range(h):  # oscurecido suave detrás del texto (más denso en el centro)
        a = max(0, int(205 * (1 - (abs(y - cy) / (h * 0.36)) ** 2)))
        sd.line([(0, y), (w, y)], fill=a)
    img.paste((*look.ink, 255), (0, 0), shade)

    text_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(text_layer)
    f_label, f_title, f_place = look.font("label", int(30 * u)), look.font("title", int(86 * u)), look.font("place", int(36 * u))
    label = f"CHAPTER {look.number(number)}"
    subs = [place] if place else []
    if cover:
        label = rc.ch.name.upper()
        subs = ([f"Chapter {look.number(number)}  ·  {title}"] + ([place] if place else [])) if title else []
        title = cover
        f_title = look.font("title", int(74 * u))
    sp = 9 * u
    lw = _tracked(d, label, f_label, sp)
    lines = textwrap.wrap(title, width=(28 if cover else 24) if not vertical else 14)[:3]
    line_h = (88 if cover else 100) * u
    block = 46 * u + 40 * u + len(lines) * line_h + 50 * u * len(subs)
    y = cy - block / 2
    _draw_tracked(d, ((w - lw) / 2, y), label, f_label, sp, (*look.card_accent, 255))
    y += 46 * u
    ow, oy = 120 * u, y + 8 * u  # ornamento: dos líneas finas y un rombo
    gold = (*look.card_accent, 230)
    d.line([(w / 2 - ow, oy), (w / 2 - 14 * u, oy)], fill=gold, width=max(1, int(2 * u)))
    d.line([(w / 2 + 14 * u, oy), (w / 2 + ow, oy)], fill=gold, width=max(1, int(2 * u)))
    r = 6 * u
    d.polygon([(w / 2, oy - r), (w / 2 + r, oy), (w / 2, oy + r), (w / 2 - r, oy)], fill=gold)
    y += 40 * u
    for line in lines:
        tw = d.textlength(line, font=f_title)
        d.text(((w - tw) / 2, y), line, font=f_title, fill=(*look.text, 255))
        y += line_h
    for n, sub in enumerate(subs):
        f = f_place if n or not cover else look.font("place", int(40 * u))
        pw = d.textlength(sub, font=f)
        d.text(((w - pw) / 2, y + 14 * u), sub, font=f, fill=(*(look.text if cover and n == 0 else look.card_soft), 255))
        y += 50 * u
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))  # sombra suave para que se lea sobre cualquier imagen
    shadow.putalpha(text_layer.getchannel("A").filter(ImageFilter.GaussianBlur(10 * u)).point(lambda a: min(255, int(a * 1.2))))
    img = Image.alpha_composite(img, shadow)
    img = Image.alpha_composite(img, text_layer)
    img.save(out)
    return out


# --- composición ------------------------------------------------------------------------------
def _pick_transition(rc: RenderCtx, rnd: random.Random) -> str:
    table = VARIED_TRANSITIONS if rc.estilo.get("transiciones") == "variadas" else SMOOTH_TRANSITIONS
    names, weights = zip(*table)
    return rnd.choices(names, weights=weights)[0]


SECTION_VERSION = 4  # súbelo para que los capítulos ya montados se rehagan (p. ej. al cambiar la mezcla de efectos)


def render_section(rc: RenderCtx, clips: list[Path], durations: list[float], out: Path, *, vertical: bool = False,
                   card: Path | None = None, stars: Path | None = None, seed: int = 0,
                   fade_in: float = 0.6, fade_out: float = 0.6, card_hold: float | None = None) -> Path:
    """Une los planos con transiciones y aplica rótulo, capa (estrellas o destellos), etalonaje, viñeta y grano
    en una sola pasada."""
    T = rc.T
    total = sum(durations)
    rnd = random.Random(seed)
    w, h = size_for(vertical)
    cmd = ["ffmpeg", "-y"]
    for c in clips:
        cmd += ["-i", str(c)]
    parts = []
    last = "[0:v]"
    offset = 0.0
    cuts = []
    for i in range(1, len(clips)):
        offset += durations[i - 1]
        tr = _pick_transition(rc, rnd)
        label = f"[x{i}]"
        parts.append(f"{last}[{i}:v]xfade=transition={tr}:duration={T}:offset={offset - T / 2:.3f}{label}")
        last = label
        cuts.append(offset)
    idx = len(clips)
    if stars:
        cmd += ["-stream_loop", "-1", "-i", str(stars)]
        parts.append(f"{last}[{idx}:v]blend=c0_mode=screen:c0_opacity=0.6:c1_expr=A:c2_expr=A:shortest=1[sb]")
        last = "[sb]"
        idx += 1
    ratio = float(rc.ch.montaje.get("destellos", 0.33))
    if rc.estilo.get("capa") == "destellos" and ratio > 0 and cuts:  # destellos en ~1 de cada 3 cortes, nunca seguidos
        leak = light_leak(vertical)
        prev = -99.0
        for n, cut in enumerate(cuts):
            if rnd.random() >= ratio or cut - prev < 12:
                continue
            prev = cut
            L = 1.8
            st = max(cut - L / 2, 0)
            flip = rnd.random() < 0.5
            x = f"W*0.35-W*0.7*(t-{st:.3f})/{L}" if flip else f"-W*0.35+W*0.7*(t-{st:.3f})/{L}"
            cmd += ["-loop", "1", "-framerate", str(rc.fps), "-t", f"{L}", "-i", str(leak)]
            parts.append(f"[{idx}:v]format=rgba,fade=t=in:st=0:d=0.7:alpha=1,fade=t=out:st={L - 0.9:.2f}:d=0.9:alpha=1,"
                         f"setpts=PTS+{st:.3f}/TB[lk{n}];"
                         f"{last}[lk{n}]overlay=x='{x}':y=0:eof_action=pass[lo{n}]")
            last = f"[lo{n}]"
            idx += 1
    if card:
        if rc.classic:  # aparece subiendo suavemente
            hold = card_hold or 4.8
            cmd += ["-loop", "1", "-framerate", str(rc.fps), "-t", f"{hold + 2.6:.2f}", "-i", str(card)]
            rise = int(h * 0.035)
            parts.append(f"[{idx}:v]format=rgba,fade=t=in:st=0.7:d=1.1:alpha=1,fade=t=out:st={hold:.2f}:d=1.0:alpha=1[cd];"
                         f"{last}[cd]overlay=x=0:y='{rise}*pow(max(0,1-max(0,t-0.7)/1.6),3)':eof_action=pass[ov]")
        else:
            hold = card_hold or 4.5
            cmd += ["-loop", "1", "-t", f"{hold + 2.6:.2f}", "-i", str(card)]
            parts.append(f"[{idx}:v]format=rgba,fade=t=in:st=0.8:d=0.9:alpha=1,fade=t=out:st={hold:.2f}:d=0.9:alpha=1[cd];"
                         f"{last}[cd]overlay=0:0:eof_action=pass[ov]")
        last = "[ov]"
        idx += 1
    fin = list(GRADES.get(rc.estilo.get("etalonaje"), GRADES["neutro"]))
    if rc.estilo.get("grano"):
        fin.append("noise=alls=3:allf=t")  # grano fino: más fuerte dispara el peso del archivo
    if fade_in:
        fin.append(f"fade=t=in:st=0:d={float(fade_in):.2f}")
    if fade_out:
        fin.append(f"fade=t=out:st={max(total - float(fade_out), 0):.3f}:d={float(fade_out):.2f}")
    fin.append("format=yuv420p")
    parts.append(f"{last}{','.join(fin)}[v]")
    amap = []
    if rc.estilo.get("pixel") and rc.estilo.get("efectos_sonido", True):  # efectos 8 bits de las escenas pixel-art
        from . import sfx
        gain = float(rc.ch.montaje.get("volumen_efectos", 0.25))
        track = sfx.section_track(clips, durations, T, out.with_suffix(".sfx.wav"), gain)
        cmd += ["-i", str(track)]
        amap = ["-map", f"{cmd.count('-i') - 1}:a", "-c:a", "aac", "-b:a", "160k"]
    cmd += ["-filter_complex", ";".join(parts), "-map", "[v]", *amap, "-t", f"{total:.3f}", "-r", str(rc.fps), *rc.enc(), str(out)]
    run(cmd)
    return out


def shot_lengths(seconds: float, per_shot: float, seed: int = 0, pauses: list[float] | None = None,
                 lead: float = 1.0) -> list[float]:
    """Ritmo variable: planos más largos y más cortos alrededor de `per_shot` (suman exactamente `seconds`).
    `lead` alarga el primer plano (plano de situación bajo el rótulo del capítulo). Con `pauses` (respiraciones
    entre frases) cada corte se desplaza hasta la pausa más cercana: la imagen cambia cuando cambia la idea."""
    per = per_shot
    n = max(1, math.ceil(seconds / per))
    gap = min(2.8, per * 0.65)  # duración mínima de un plano tras ajustar el corte a una pausa
    rnd = random.Random(seed)
    weights = [rnd.uniform(0.72, 1.32) for _ in range(n)]
    if n > 2:
        weights[0] *= lead
    total = sum(weights)
    lens = [seconds * x / total for x in weights]
    if not pauses or n < 2:
        return lens
    cuts, acc = [], 0.0
    for x in lens[:-1]:
        acc += x
        cuts.append(acc)
    snapped, prev = [], 0.0
    for k, c in enumerate(cuts):
        nxt = cuts[k + 1] if k + 1 < len(cuts) else seconds
        near = [p for p in pauses if abs(p - c) <= min(2.5, per * 0.5) and p - prev >= gap and nxt - p >= gap]
        c2 = min(near, key=lambda p: abs(p - c)) if near else c
        if c2 - prev < gap:
            c2 = c
        snapped.append(c2)
        prev = c2
    edges = [0.0] + snapped + [seconds]
    return [b - a for a, b in zip(edges, edges[1:])]


def clip_lengths(durations: list[float], T: float) -> list[float]:
    """Cada plano dura un poco más para solaparse en la transición (xfade centrado en el corte)."""
    n = len(durations)
    out = []
    for i, d in enumerate(durations):
        extra = (T / 2 if i > 0 else 0) + (T / 2 if i < n - 1 else 0)
        out.append(d + extra)
    return out


def concat_videos(clips: list[Path], out: Path) -> Path:
    lst = out.with_suffix(".txt")
    lst.write_text("\n".join(concat_line(c) for c in clips), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    return out


def has_audio(video: Path) -> bool:
    """¿Trae pista de sonido? (ffmpeg -i lo dice en su salida; no depende de ffprobe)."""
    import subprocess
    from .media import FFMPEG
    try:
        r = subprocess.run([FFMPEG, "-hide_banner", "-i", str(video)], capture_output=True, text=True, timeout=30)
    except Exception:
        return False
    return "Audio:" in r.stderr


def pick_music(ch) -> Path | None:
    tracks = ch.music_tracks()
    return random.choice(tracks) if tracks else None


def pick_music_sections(ch, n: int) -> list[Path | None]:
    """Una pista por capítulo (retención: la música cambia con cada parte del relato). Baraja las pistas del canal,
    las reparte en orden y nunca repite la misma en dos capítulos seguidos. Con una sola pista, todos usan esa."""
    tracks = ch.music_tracks()
    if not tracks:
        return [None] * n
    out: list[Path | None] = []
    pool: list[Path] = []
    for _ in range(n):
        if not pool:
            pool = random.sample(tracks, len(tracks))
            if out and len(pool) > 1 and pool[0] == out[-1]:
                pool.append(pool.pop(0))
        out.append(pool.pop(0))
    return out


def music_bed(tracks: list[Path | None], starts: list[float], total: float, out: Path, xfade: float = 3.0) -> Path | None:
    """Pista de música del vídeo largo: cada capítulo con su canción, empezando desde el principio de la pista,
    con un fundido cruzado de `xfade` segundos centrado en el cambio de capítulo. Capítulos seguidos con la misma
    pista se unen (la canción sigue sin cortarse). Devuelve None si no hay música."""
    segs: list[list] = []  # [pista, inicio, fin]
    for i, tr in enumerate(tracks):
        if tr is None:
            continue
        a = 0.0 if i == 0 else starts[i]
        if segs and segs[-1][0] == tr and abs(segs[-1][2] - a) < 0.01:
            segs[-1][2] = starts[i + 1] if i + 1 < len(starts) else total
            continue
        segs.append([tr, a, starts[i + 1] if i + 1 < len(starts) else total])
    if not segs:
        return None
    if len(segs) == 1:
        return segs[0][0]
    out = out.resolve()
    cmd = ["ffmpeg", "-y"]
    parts, labels = [], []
    half = xfade / 2
    for k, (tr, a, b) in enumerate(segs):
        first, last = k == 0, k == len(segs) - 1
        a2 = a if first else max(a - half, 0.0)
        b2 = total if last else b + half
        ln = max(b2 - a2, 0.5)
        cmd += ["-stream_loop", "-1", "-i", str(Path(tr).resolve())]
        f = [f"atrim=0:{ln:.3f}", "asetpts=PTS-STARTPTS", "aformat=sample_rates=44100:channel_layouts=stereo"]
        if not first:
            f.append(f"afade=t=in:d={xfade:.2f}")
        if not last:
            f.append(f"afade=t=out:st={max(ln - xfade, 0):.3f}:d={xfade:.2f}")
        ms = int(round(a2 * 1000))
        if ms:
            f.append(f"adelay={ms}|{ms}")
        parts.append(f"[{k}:a]{','.join(f)}[m{k}]")
        labels.append(f"[m{k}]")
    parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:dropout_transition=0:normalize=0,"
                 f"atrim=0:{total:.3f}[a]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[a]", "-c:a", "pcm_s16le", "-t", f"{total:.3f}", str(out)]
    run(cmd)
    return out


def mux(rc: RenderCtx, video: Path, voice: Path, out: Path, music: Path | None, total: float,
        captions: Path | None = None, caption_y: int = 0, logo: Path | None = None, logo_secs: float = 3.5) -> Path:
    """Une vídeo, voz, música y (opcional) una pista de subtítulos PNG generada por captions.py.
    `logo`: capa PNG del tamaño del vídeo (recursos.logo_frame) que aparece con un fundido los últimos `logo_secs`."""
    video, voice, out = video.resolve(), voice.resolve(), out.resolve()
    cmd = ["ffmpeg", "-y", "-i", str(video), "-i", str(voice)]
    idx = 2
    vol = float(rc.ch.montaje.get("volumen_musica", 0.10))
    fx = rc.estilo.get("pixel") and has_audio(video)  # efectos de sonido que trae el vídeo mudo
    # Con efectos, música y efectos se apartan solos cuando habla la voz (compresión por cadena lateral)
    fx_vol = float(rc.ch.montaje.get("volumen_efectos_final", 0.45))
    duck = ("[bg][v2]sidechaincompress=threshold=0.04:ratio=4:attack=10:release=400:makeup=1[bgd];"
            "[v1][bgd]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
    if music and fx:
        cmd += ["-stream_loop", "-1", "-i", str(music.resolve())]
        audio = (f"[1:a]asplit=2[v1][v2];[{idx}:a]volume={vol},afade=t=in:d=2,afade=t=out:st={max(total - 3, 0)}:d=3[m];"
                 f"[0:a]volume={fx_vol}[f];[f][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[bg];{duck}")
        idx += 1
    elif music:
        cmd += ["-stream_loop", "-1", "-i", str(music.resolve())]
        audio = (f"[{idx}:a]volume={vol},afade=t=in:d=2,afade=t=out:st={max(total - 3, 0)}:d=3[m];"
                 f"[1:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
        idx += 1
    elif fx:
        audio = f"[1:a]asplit=2[v1][v2];[0:a]volume={fx_vol}[bg];{duck}"
    else:
        audio = "[1:a]anull[a]"
    vparts, last = [], "[0:v]"
    if captions:
        cmd += ["-f", "concat", "-safe", "0", "-i", str(captions.resolve())]
        vparts.append(f"{last}[{idx}:v]overlay=0:{caption_y}:eof_action=pass[vc]")
        last = "[vc]"
        idx += 1
    if logo:
        secs = min(float(logo_secs), max(total - 0.5, 0.5))
        st = max(total - secs, 0.0)
        cmd += ["-loop", "1", "-framerate", str(rc.fps), "-t", f"{secs + 0.2:.2f}", "-i", str(Path(logo).resolve())]
        vparts.append(f"[{idx}:v]format=rgba,fade=t=in:st=0:d=0.7:alpha=1,setpts=PTS+{st:.3f}/TB[lg];"
                      f"{last}[lg]overlay=0:0:eof_action=pass[vl]")
        last = "[vl]"
        idx += 1
    if vparts:
        filt = ";".join(vparts) + f";{last}format=yuv420p[v];{audio}"
        vmap = "[v]"
        vcodec = ["-c:v", "libx264", "-preset", rc.preset, "-crf", rc.crf]
    else:
        filt, vmap, vcodec = audio, "0:v", ["-c:v", "copy"]
    cmd += ["-filter_complex", filt, "-map", vmap, "-map", "[a]", *vcodec,
            "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}", "-movflags", "+faststart", str(out)]
    run(cmd)
    return out
