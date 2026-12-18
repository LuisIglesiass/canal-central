"""Orquesta un vídeo de un canal: guion → voz → material visual → montaje → Shorts → paquete de subida.

Cada proyecto es una carpeta dentro de la carpeta de proyectos del canal:
    guion.txt, ajustes.json (voz elegida y modo), estado.json (progreso y registro),
    trabajo/ (voz, planos, capítulos: se reaprovechan al reanudar) y subida/ (lo que se sube a YouTube)."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import threading
import time
import traceback
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

from . import captions, channels, media, propio, recursos, render, schedule, settings, subtitles, tecno, timing, tts
from .assets import ShotFinder
from .channels import Channel, slugify
from .media import concat_audio, duration, fmt_timestamp
from .script_parser import PRESENTER_TERM, Script, parse_script
from .thumbnail import thumbnail_prompts

GAP = 0.6  # pausa entre secciones (s)


class Job:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.status_file = folder / "estado.json"
        self.state = self._read()

    def _read(self) -> dict:
        if self.status_file.exists():
            try:
                return json.loads(self.status_file.read_text(encoding="utf-8"))
            except ValueError:
                pass
        return {"step": None, "progress": 0, "log": [], "done": False, "error": None, "running": False}

    def save(self) -> None:
        self.status_file.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")

    def log(self, msg: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.state["log"].append(f"[{stamp}] {msg}")
        self.state["log"] = self.state["log"][-300:]
        self.save()

    def set_step(self, name: str, progress: int) -> None:
        self.state["step"], self.state["progress"] = name, progress
        self.log(f"▶ {name}")


def pixel_version() -> int:
    from . import pixel
    return pixel.ENGINE_VERSION


def project_folder(ch: Channel, pid: str) -> Path:
    folder = (ch.projects_dir / pid).resolve()
    if folder.parent != ch.projects_dir.resolve() or not (folder / "guion.txt").exists():
        raise FileNotFoundError(pid)
    return folder


def create_project(ch: Channel, script_text: str, provider: str | None = None, mode: str | None = None,
                   title: str = "", own: dict | None = None) -> Path:
    raw_text = script_text
    if mode in ("propio", "escenas"):  # «Mi vídeo» y «Por escenas»: el guion puede ser texto normal, sin TITLE ni secciones
        script_text = propio.wrap_plain(script_text, title)
    script = parse_script(script_text)
    base = f"{time.strftime('%Y-%m-%d')}-{slugify(script.title, 'video')}"
    folder = ch.projects_dir / base
    n = 2
    while folder.exists():
        folder = ch.projects_dir / f"{base}-{n}"
        n += 1
    folder.mkdir(parents=True)
    (folder / "guion.txt").write_text(script_text, encoding="utf-8")
    opts = {"tts": provider or ch.voz.get("proveedor") or "elevenlabs"}
    if mode == "propio":
        opts["mode"] = "propio"
        opts["propio"] = {**propio.DEFAULTS, **{k: v for k, v in (own or {}).items() if k in propio.DEFAULTS}}
    elif mode == "escenas":  # vídeo de tecnología por escenas: el montaje editable va en escenas.json
        opts["mode"] = "escenas"
        doc = tecno.new_doc(ch, raw_text)
        doc["titulo"] = doc.get("titulo") or script.title
        tecno.save_doc(folder, doc)
    elif mode == "shorts" or script.format.startswith("short"):
        opts["mode"] = "shorts"
    (folder / "ajustes.json").write_text(json.dumps(opts), encoding="utf-8")
    return folder


# --- producción en segundo plano, con pausa --------------------------------------------------
_running: dict[str, threading.Thread] = {}


def _key(ch: Channel, folder: Path) -> str:
    return f"{ch.id}/{folder.name}"


def is_running(ch: Channel, folder: Path) -> bool:
    t = _running.get(_key(ch, folder))
    return bool(t and t.is_alive())


def start(ch: Channel, folder: Path) -> None:
    if is_running(ch, folder):
        return
    t = threading.Thread(target=run_pipeline, args=(ch.id, folder), daemon=True)
    _running[_key(ch, folder)] = t
    t.start()


def pause(ch: Channel, folder: Path) -> bool:
    """Pide pausar la producción: corta el paso de ffmpeg actual y se detiene en el siguiente punto seguro."""
    t = _running.get(_key(ch, folder))
    if not t or not t.is_alive():
        return False
    media.request_pause(t.ident)
    Job(folder).log("⏸ Pausando…")
    return True


def run_pipeline(cid: str, folder: Path) -> None:
    ch = channels.get(cid)  # perfil recién leído: se aplican los últimos cambios de estilo
    job = Job(folder)
    resumed = job.state.get("paused")
    retry = resumed or job.state.get("error")  # venía de una pausa o de un fallo: puede haber archivos a medias
    job.state.update({"running": True, "done": False, "error": None, "progress": 0, "paused": False, "sin_ver": False})
    job.save()
    if resumed:
        job.log("▶ Reanudando: se aprovecha la voz y los planos ya hechos")
    media.clear_pause(threading.get_ident())
    try:
        _ensure_space(ch, folder, job)
        if retry:
            broken = media.drop_broken(folder / "trabajo")
            if broken:
                job.log(f"🧹 Borrados {len(broken)} archivos a medias de la vez anterior: se vuelven a generar")
        _produce(ch, folder, job)
        job.state.update({"done": True, "progress": 100, "step": "Listo", "sin_ver": True})  # burbuja hasta que se abra
        job.log("✅ Todo listo. Revisa el vídeo y súbelo.")
        media.play_sound(settings.get("sonido_fin") or "")
    except media.Paused:
        job.state["paused"] = True
        job.log("⏸ En pausa. Pulsa «Reanudar» para seguir donde lo dejaste.")
    except media.DiskFull as e:
        job.state["paused"] = True  # se puede reanudar en cuanto haya sitio
        job.state["error"] = str(e)
        job.log(f"💾 {e}")
        if settings.get("sonido_fin"):
            media.play_sound("Basso")
    except Exception as e:
        if isinstance(e, OSError) and getattr(e, "filename", None):  # falta un archivo o un programa: nombre y ruta
            e = media.MediaError(f"No se pudo abrir «{Path(str(e.filename)).name}» ({e.strerror or e}). "
                                 f"Ruta que se intentó abrir: {e.filename}")
        job.state["error"] = str(e)
        job.log(f"❌ Error: {e}")
        if settings.get("sonido_fin"):
            media.play_sound("Basso")  # sonido distinto si algo falla
        (folder / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        media.clear_pause(threading.get_ident())
        job.state["running"] = False
        job.save()


# espacio libre mínimo para empezar (GB): un vídeo largo deja varios GB de planos y capítulos
MIN_FREE_GB = {"long": 8.0, "shorts": 2.0}


def _ensure_space(ch: Channel, folder: Path, job: Job) -> None:
    """Antes de producir: si falta espacio, borra lo ya subido (si está activado) y, si aún no basta, avisa claro."""
    try:
        opts = json.loads((folder / "ajustes.json").read_text(encoding="utf-8"))
        fmt = parse_script((folder / "guion.txt").read_text(encoding="utf-8")).format
    except Exception:
        opts, fmt = {}, ""
    need = MIN_FREE_GB["shorts" if opts.get("mode") in ("shorts", "propio", "escenas") or fmt.startswith("short") else "long"]
    if media.free_gb(folder) >= need:
        return
    if settings.get("borrar_tras_subir") is not False:
        freed = 0
        for c in channels.list_channels():
            if c.projects_dir.exists():
                for f in c.projects_dir.iterdir():
                    if f.is_dir() and f != folder:
                        try:
                            freed += free_project(c, f)
                        except Exception:
                            pass
        if freed:
            job.log(f"🧹 Poco espacio: borrados {freed / 1e9:.1f} GB de vídeos ya subidos")
    if media.free_gb(folder) < need:
        raise media.DiskFull(media.disk_full_msg(folder) + f" Hacen falta al menos {need:.0f} GB para empezar.")


def pause_all(wait: float = 8.0) -> None:
    """Antes de apagar o reiniciar: pausa lo que se esté produciendo (al reanudar no se pierde nada)."""
    threads = []
    for key, t in list(_running.items()):
        if t.is_alive():
            media.request_pause(t.ident)
            threads.append(t)
    end = time.time() + wait
    for t in threads:
        t.join(max(0.0, end - time.time()))


def activity() -> list[dict]:
    """Producciones y subidas en marcha de todos los canales, en resumen (para el aviso flotante)."""
    out = []
    for key, t in list(_running.items()):
        if not t.is_alive():
            continue
        cid, pid = key.split("/", 1)
        try:
            ch = channels.get(cid)
            folder = project_folder(ch, pid)
        except (KeyError, FileNotFoundError):
            continue
        st = Job(folder).state
        try:
            title = parse_script((folder / "guion.txt").read_text(encoding="utf-8")).title
        except Exception:
            title = pid
        last = (st.get("log") or [""])[-1]
        out.append({"cid": cid, "canal": ch.name, "color": ch.data["color"], "miniatura": ch.data["youtube"].get("miniatura", ""),
                    "pid": pid, "title": title, "step": st.get("step"), "progress": st.get("progress", 0),
                    "detail": re.sub(r"^\[.*?\]\s*", "", last), "uploading": bool(st.get("uploading")), "paused": bool(st.get("paused"))})
    return out


def recover_interrupted() -> None:
    """Si la app se cerró en mitad de una producción, ese proyecto queda en pausa (no «produciendo» para siempre)."""
    for ch in channels.list_channels():
        if not ch.projects_dir.exists():
            continue
        for folder in ch.projects_dir.iterdir():
            f = folder / "estado.json"
            # si se tocó hace poco, puede que otra app (la versión antigua) lo esté produciendo: no se toca
            if f.exists() and time.time() - f.stat().st_mtime > 1800:
                job = Job(folder)
                if job.state.get("running"):
                    job.state.update({"running": False, "paused": True})
                    job.log("⏸ La app se cerró durante la producción. Pulsa «Reanudar» para seguir.")


# --- planificación de planos ----------------------------------------------------------------
def plan_visuals(section, words: list, seg: float, per_shot: float, seed: int = 0) -> tuple[list[float], list[str]]:
    """Duración y búsqueda de cada plano de una sección.

    Con marcas [VISUAL: ...] en el guion, cada marca empieza justo cuando el narrador dice la frase que sigue
    y dura hasta la siguiente marca (partida en varios planos del mismo tema si es larga). Sin marcas, las
    búsquedas de IMAGES se reparten en orden. En ambos casos los cortes caen en las respiraciones del narrador."""
    pauses = timing.pause_points(words)
    if not section.cues or not words:
        lens = render.shot_lengths(seg, per_shot, seed=seed, pauses=pauses, lead=1.35)
        q = section.image_queries or [section.title]
        return lens, [q[min(len(q) - 1, k * len(q) // len(lens))] for k in range(len(lens))]
    beats: list[tuple[float, str]] = []
    for idx, term in section.cues:
        if idx <= 0 or not beats and idx < 3:
            t = 0.0
        elif idx >= len(words):
            continue
        else:
            prev_end, start_ = words[idx - 1][2], words[idx][1]
            t = (prev_end + start_) / 2 if start_ - prev_end < 1.2 else start_ - 0.3
        if beats and t - beats[-1][0] < 2.5:  # dos marcas casi seguidas: gana la segunda
            beats[-1] = (beats[-1][0], term)
            continue
        beats.append((t, term))
    if not beats:
        return plan_visuals(type(section)(section.title, section.narration, section.image_queries), words, seg, per_shot, seed)
    if beats[0][1] == PRESENTER_TERM and beats[0][0] >= 2.5:  # el presentador entra a mitad: antes, las imágenes de la sección
        beats.insert(0, (0.0, (section.image_queries or [section.title])[0]))
    beats[0] = (0.0, beats[0][1])
    lens, queries = [], []
    for k, (a, term) in enumerate(beats):
        b = beats[k + 1][0] if k + 1 < len(beats) else seg
        inner = [p - a for p in pauses if a + 2.8 < p < b - 2.8]
        if term == PRESENTER_TERM:  # un solo plano del presentador, sin cortes
            lens.append(b - a)
            queries.append(term)
            continue
        part = render.shot_lengths(b - a, per_shot, seed=seed * 100 + k, pauses=inner, lead=1.35 if k == 0 else 1.0)
        lens += part
        queries += [term] * len(part)
    return lens, queries


def short_length(section, voice: Path, dur: float, max_seconds: float) -> float:
    """Dónde cortar el Short: siempre al final de una frase, nunca a mitad.
    Los finales de frase son las pausas largas de la voz (≥0,55 s; las comas dejan pausas de 0,2-0,4 s).
    Si el guion marca [SHORT END], se corta en la pausa larga más cercana a esa marca; si no, en la última que quepa."""
    limit = min(dur, max_seconds)
    if dur <= max_seconds:
        return dur
    total = max(len(section.narration), 1)
    pauses = [(a, b) for a, b in media.silences(voice, min_len=0.2) if 0 < a < dur - 0.1]
    if pauses and sum(b - a for a, b in pauses) > dur * 0.6:
        pauses = []  # audio sin voz real (modo prueba)
    ends = [a for a, b in pauses if b - a >= 0.55] or [a for a, b in pauses if b - a >= 0.45]
    if not ends:  # sin pausas detectables: estimación por el texto
        ends = [dur * m.end() / total for m in re.finditer(r"[.!?…][\"”’)]*(?=\s|$)", section.narration)]
    gap = {a: b - a for a, b in pauses}

    def cut(a: float) -> float:
        return a + min(0.35, gap.get(a, 0.7) / 2)

    if section.short_chars:
        target = dur * section.short_chars / total
        near = [a for a in ends if abs(a - target) <= 6 and 15 <= a <= limit - 0.4]
        if near:
            return cut(min(near, key=lambda a: abs(a - target)))
    fits = [a for a in ends if 15 <= a <= limit - 0.4]
    return cut(max(fits)) if fits else limit


# --- producción -------------------------------------------------------------------------------
OWN_VOICE = "voz_propia"


def own_voice(folder: Path) -> Path | None:
    """La grabación de voz subida para este vídeo (recursos/voz_propia.*), si hay."""
    return next(iter(sorted((folder / "recursos").glob(OWN_VOICE + ".*"))), None) if (folder / "recursos").exists() else None


def _voices(ch: Channel, script: Script, work: Path, job: Job, provider: str | None) -> tuple[list[Path], list[float]]:
    """Voz de cada sección (se reutiliza si ya existe: no gasta caracteres de ElevenLabs al repetir)."""
    job.set_step("Voz", 5)
    voices: list[Path] = []
    use = (provider or ch.voz.get("proveedor") or "elevenlabs").lower()
    own = own_voice(work.parent)
    if own or use == "propia":  # tu grabación: se reparte entre las secciones, sin generar voz
        if not own:
            raise media.MediaError("Este vídeo usa tu grabación, pero no está en el proyecto. Súbela de nuevo con «Subir mi grabación».")
        dests = [work / "voz" / f"{i:02d}.wav" for i in range(len(script.sections))]
        if not all(d.exists() for d in dests):
            job.log(f"  Tu grabación «{own.name}»: repartiéndola entre {len(dests)} sección(es) por las pausas")
            tecno.split_audio(own, [s.narration for s in script.sections], dests, work / "voz")
        job.state["progress"] = 25
        job.save()
        return dests, [duration(v) for v in dests]
    for i, s in enumerate(script.sections):
        media.check_pause()
        wav = work / "voz" / f"{i:02d}.wav"
        if wav.exists() and use == "kokoro" and not wav.with_suffix(".words.json").exists():
            # voz de Kokoro hecha antes de que la app guardara los tiempos de cada palabra: se rehace (es gratis)
            # para que los subtítulos y los cortes vayan sincronizados, y se rehacen los capítulos montados
            wav.unlink()
            (work.parent / "subida" / "shorts" / f"short_{i + 1}.mp4").unlink(missing_ok=True)  # modo Solo Shorts
            shutil.rmtree(work / "secciones", ignore_errors=True)
            (work / "secciones").mkdir(parents=True, exist_ok=True)
            shutil.rmtree(work / "clips", ignore_errors=True)
            (work / "clips").mkdir(parents=True, exist_ok=True)
        if not wav.exists():
            job.log(f"  Voz sección {i + 1}/{len(script.sections)}: {s.title} ({len(s.narration)} caracteres)")
            tts.synthesize(s.narration, wav, ch.voz, provider)
        voices.append(wav)
        job.state["progress"] = 5 + int(20 * (i + 1) / len(script.sections))
        job.save()
    return voices, [duration(v) for v in voices]


def _keep_schedule(out: Path, n_items: int) -> dict | None:
    """Al volver a producir, conserva las fechas ya reservadas si siguen en el futuro."""
    old = out / "metadatos.json"
    if not old.exists():
        return None
    try:
        prev = json.loads(old.read_text(encoding="utf-8")).get("schedule")
        first = datetime.fromisoformat(prev["items"][0]["iso"])
        if len(prev["items"]) == n_items and first > datetime.now(first.tzinfo) + timedelta(hours=2):
            return prev
    except Exception:
        return None
    return None


def _produce(ch: Channel, folder: Path, job: Job) -> None:
    opts = json.loads((folder / "ajustes.json").read_text(encoding="utf-8"))
    if opts.get("mode") == "escenas":
        return tecno.produce(ch, folder, job, opts)
    script = parse_script((folder / "guion.txt").read_text(encoding="utf-8"))
    work, out = folder / "trabajo", folder / "subida"
    for d in (work / "voz", work / "img", work / "clips", work / "secciones", out / "shorts"):
        d.mkdir(parents=True, exist_ok=True)
    rc = render.RenderCtx(ch)
    g = settings.load()

    # 1. Voz
    voices, durs = _voices(ch, script, work, job, opts.get("tts"))
    if opts.get("mode") == "propio":
        return propio.produce(ch, folder, job, script, voices, durs, opts)
    if opts.get("mode") == "shorts" or script.format.startswith("short"):
        return _produce_shorts(ch, rc, folder, job, script, voices, durs)
    voice_full = concat_audio(voices, work / "voz_completa.wav", GAP)
    total = duration(voice_full)
    job.log(f"  Duración total: {fmt_timestamp(total)}")
    starts, t = [], 0.0
    for d in durs:
        starts.append(t)
        t += d + GAP
    # tiempos de cada palabra (exactos de ElevenLabs o estimados con las pausas): subtítulos y cortes en las pausas
    words = [timing.words_for(s.narration, voices[i], durs[i]) for i, s in enumerate(script.sections)]

    # 2. Material visual (vídeo real + imágenes)
    job.set_step("Material visual", 25)
    finder = ShotFinder(ch)
    per_shot = float(ch.montaje.get("segundos_plano", 6))
    section_shots: list[list] = []
    section_lens: list[list[float]] = []
    for i, s in enumerate(script.sections):
        seg = durs[i] + (GAP if i < len(durs) - 1 else 0)
        lens, queries = plan_visuals(s, words[i], seg, per_shot, seed=i)
        shots = finder.find_shots(queries, len(lens), work / "img" / f"{i:02d}", job.log, seed=i)
        job.log(f"  Sección {i + 1}: {len(lens)} planos ({sum(1 for x in shots if x.kind == 'video')} de vídeo)")
        section_shots.append(shots)
        section_lens.append(lens)
        job.state["progress"] = 25 + int(15 * (i + 1) / len(script.sections))
        job.save()

    # 3. Montaje del vídeo largo, sección a sección
    job.set_step("Montaje", 40)
    # si cambiaste el estilo, la portada o los rótulos, los capítulos ya montados se rehacen al volver a producir
    sig = hashlib.md5(json.dumps([ch.estilo, ch.montaje, render.SECTION_VERSION], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    sig_file = work / "secciones" / "ajustes.sig"
    if not sig_file.exists() or sig_file.read_text() != sig:
        for old in (work / "secciones").glob("*.mp4"):
            old.unlink()
        sig_file.write_text(sig)
    stars = render.star_layer(rc) if ch.estilo.get("capa") == "estrellas" else None
    sections_out: list[Path] = []
    total_shots = sum(len(x) for x in section_shots)
    done, last = 0, len(section_shots) - 1
    for i, (shots, lens) in enumerate(zip(section_shots, section_lens)):
        sec_file = work / "secciones" / f"{i:02d}.mp4"
        if not sec_file.exists():
            clips = []
            # mientras el rótulo del capítulo o la portada están en pantalla, las escenas no ponen sus textos
            has_card = (ch.montaje.get("rotulos_capitulo", True) and len(script.sections) > 1) or (i == 0 and ch.montaje.get("portada"))
            card_end = render.card_visible_until(rc, i == 0 and ch.montaje.get("portada")) if has_card else 0.0
            start = 0.0
            for j, (shot, ln) in enumerate(zip(shots, render.clip_lengths(lens, rc.T))):
                quiet = max(0.0, card_end - (start - (rc.T / 2 if j else 0))) if card_end else 0.0
                start += lens[j]
                tag = f"_p{pixel_version()}" if ch.estilo.get("pixel") else ""  # nueva versión del dibujo pixel = planos nuevos
                clip = work / "clips" / (f"{i:02d}_{j:03d}{tag}.mp4" if not quiet else f"{i:02d}_{j:03d}{tag}_q{quiet:.1f}.mp4")
                if not clip.exists():
                    render.shot_clip(rc, shot, ln, clip, seed=i * 1000 + j, quiet=quiet)
                clips.append(clip)
                done += 1
                if done % 5 == 0:
                    job.state["progress"] = 40 + int(32 * done / total_shots)
                    job.log(f"  Planos {done}/{total_shots}")
            card = None
            chapters = ch.montaje.get("rotulos_capitulo", True) and len(script.sections) > 1
            cover = i == 0 and ch.montaje.get("portada")
            if cover:  # portada con el título del vídeo al principio (con o sin el primer capítulo debajo)
                with_chapter = chapters and ch.montaje.get("portada_capitulo", True)
                card = render.chapter_card(rc, work / "secciones" / "titulo_00.png", 1,
                                           script.sections[0].title if with_chapter else "",
                                           place=script.sections[0].place if with_chapter else "", cover=script.title)
            elif chapters:
                card = render.chapter_card(rc, work / "secciones" / f"titulo_{i:02d}.png", i + 1, script.sections[i].title,
                                           place=script.sections[i].place,
                                           cover="")
            job.log(f"  Componiendo capítulo {i + 1}: transiciones, título y acabado")
            if rc.classic:  # breve fundido a negro entre capítulos; la portada del relato se queda más tiempo
                fades = dict(fade_in=0.6 if i == 0 else 0.35, fade_out=0.6 if i == last else 0.35,
                             card_hold=6.8 if i == 0 and ch.montaje.get("portada") else 4.8)
            else:
                fades = dict(fade_in=0.6 if i == 0 else 0, fade_out=0.6 if i == last else 0, card_hold=6.0 if i == 0 and ch.montaje.get("portada") else None)
            render.render_section(rc, clips, lens, sec_file, card=card, stars=stars, seed=i, **fades)
        else:
            done += len(shots)
        sections_out.append(sec_file)
    silent = render.concat_videos(sections_out, work / "video_mudo.mp4")

    groups = []
    for i in range(len(script.sections)):
        groups += timing.chunks(words[i], max_words=9, max_chars=70, offset=starts[i])
    srt = [(a, b, " ".join(w for w, _, _ in grp)) for a, b, grp in groups]
    subtitles.whisper_srt(voice_full, out / "subtitulos.srt") or subtitles.write_srt(srt, out / "subtitulos.srt")

    music_secs = render.pick_music_sections(ch, len(script.sections))
    used = list(dict.fromkeys(m for m in music_secs if m))
    if used:
        job.log(f"  Música: {len(used)} pista(s), una por capítulo: " + ", ".join(m.name for m in used))
    else:
        job.log("  Música: ninguna (añade pistas en la carpeta de música del canal)")
    music = render.music_bed(music_secs, starts, total, work / "musica_capitulos.wav")
    burn = None
    W, H = render.size_for(False)
    if ch.estilo.get("subtitulos_largo", True):
        job.log(f"  Subtítulos del vídeo largo: {len(groups)} rótulos")
        burn = captions.caption_track(rc.look, captions.long_entries(groups), (W, captions.LONG_STRIP), work / "subs_largo", total)
    job.set_step("Montaje", 74)
    logo = None
    if recursos.wants_logo(ch, script.logo, " ".join([script.title, *(s.narration for s in script.sections)])):
        logo = recursos.logo_frame(ch, (W, H), work / "logo_cierre.png")
        job.log("  Logo del canal en el cierre")
    render.mux(rc, silent, voice_full, out / "video.mp4", music, total, captions=burn, caption_y=H - captions.LONG_STRIP,
               logo=logo, logo_secs=recursos.logo_seconds(ch))

    # 4. Shorts (secciones marcadas con SHORT: yes; si faltan, las más cortas)
    job.set_step("Shorts", 78)
    marked = [i for i, s in enumerate(script.sections) if s.is_short]
    if len(marked) < 3:
        marked += [k for k in sorted(range(len(durs)), key=lambda k: durs[k]) if k not in marked][: 3 - len(marked)]
    stars_v = render.star_layer(rc, vertical=True) if ch.estilo.get("capa") == "estrellas" else None
    hashtags = ch.pub.get("hashtags") or "#shorts"
    shorts_meta = []
    for n, i in enumerate(marked[:3], 1):
        media.check_pause()
        s = script.sections[i]
        length = short_length(s, voices[i], durs[i], float(g.get("short_max_segundos") or 58))
        sdir = work / f"short_{n}"
        sdir.mkdir(exist_ok=True)
        shots = section_shots[i]
        k = max(2, round(length / 4))  # planos más cortos: más ritmo en vertical
        lens = [length / k] * k
        # cada plano del Short es el mismo que se ve en el vídeo largo en ese instante de la narración
        edges, acc = [], 0.0
        for x in section_lens[i]:
            acc += x
            edges.append(acc)
        pick = [min(next((q for q, e in enumerate(edges) if j * length / len(lens) + 0.5 < e), len(shots) - 1),
                    len(shots) - 1) for j in range(len(lens))]
        sclips = [render.shot_clip(rc, shots[pick[j]], ln, sdir / f"{j:02d}.mp4", vertical=True, seed=n * 77 + j)
                  for j, ln in enumerate(render.clip_lengths(lens, rc.T))]
        svideo = render.render_section(rc, sclips, lens, sdir / "mudo.mp4", vertical=True, stars=stars_v, seed=n,
                                       fade_in=0, fade_out=0.6)
        ssubs = captions.caption_track(rc.look, captions.short_entries(timing.chunks(words[i], max_words=4, max_chars=24, hold=0.3)),
                                       (1080, 1920), sdir / "subs", length)
        dest = out / "shorts" / f"short_{n}.mp4"
        slogo = (recursos.logo_frame(ch, (1080, 1920), sdir / "logo_cierre.png")
                 if recursos.wants_logo(ch, s.logo, f"{s.title} {s.narration}") else None)
        render.mux(rc, svideo, voices[i], dest, music_secs[i], length, captions=ssubs, logo=slogo,
                   logo_secs=recursos.logo_seconds(ch))
        shorts_meta.append({"file": f"shorts/short_{n}.mp4", "title": f"{s.title} #shorts"[:100],
                            "description": f"{script.title} — full documentary on the channel.\n\n{hashtags}"})
        job.log(f"  Short {n}: {s.title} ({length:.0f}s)")
        job.state["progress"] = 78 + 5 * n
        job.save()

    # 5. Paquete de subida
    job.set_step("Paquete de subida", 95)
    description = build_description(script, starts, finder, used)
    cal = _keep_schedule(out, len(shorts_meta) + 1) or schedule.plan(ch, len(shorts_meta), exclude=folder)
    meta = {"title": script.title[:100], "description": description, "tags": script.tags,
            "duration": fmt_timestamp(total), "shorts": shorts_meta,
            "thumbnail_prompts": thumbnail_prompts(script, ch), "schedule": cal,
            "sections": [{"title": s.title, "start": fmt_timestamp(starts[i])} for i, s in enumerate(script.sections)]}
    (out / "metadatos.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    plan_txt = "\n".join(f"- {r['what']}: {r['local']} ({r['us']})" for r in cal["items"])
    prompts_txt = "\n\n".join(f"{p['name']}\n{p['prompt']}" for p in meta["thumbnail_prompts"])
    (out / "metadatos.txt").write_text(
        f"TÍTULO\n{meta['title']}\n\nDESCRIPCIÓN\n{description}\n\nTAGS\n{', '.join(script.tags)}\n\n"
        f"CALENDARIO\n{plan_txt}\n\nPROMPTS DE MINIATURA (guarda la imagen como subida/miniatura.jpg)\n{prompts_txt}\n",
        encoding="utf-8")
    if not g.get("guardar_temporales"):
        shutil.rmtree(work / "clips", ignore_errors=True)
        shutil.rmtree(work / "subs_largo", ignore_errors=True)


def _music_credit(music) -> str:
    """Créditos de la música: una pista o la lista de pistas usadas (una por capítulo)."""
    tracks = music if isinstance(music, (list, tuple)) else [music]
    credits = [t.with_suffix(".credit.txt").read_text(encoding="utf-8").strip()
               for t in tracks if t and t.with_suffix(".credit.txt").exists()]
    return "Music:\n" + "\n\n".join(dict.fromkeys(credits)) if credits else ""


def _hashtags(tags: list[str], base: str) -> str:
    extra = ["#" + re.sub(r"[^A-Za-z0-9]", "", t.title()) for t in tags[:3]]
    out: dict[str, str] = {}
    for x in [x for x in extra if len(x) > 2] + base.split():
        out.setdefault(x.lower(), x)
    return " ".join(out.values())


def _produce_shorts(ch: Channel, rc: render.RenderCtx, folder: Path, job: Job, script: Script, voices: list[Path],
                    durs: list[float]) -> None:
    """Modo «Solo Shorts»: cada sección del guion es un Short vertical independiente, sin vídeo largo."""
    work, out = folder / "trabajo", folder / "subida"
    g = settings.load()
    limit = float(g.get("solo_shorts_max_segundos") or 179)  # YouTube acepta Shorts de hasta 3 minutos
    words = [timing.words_for(s.narration, voices[i], durs[i]) for i, s in enumerate(script.sections)]
    finder = ShotFinder(ch)
    music = render.pick_music(ch)
    job.log(f"  Música: {music.name if music else 'ninguna (añade pistas en la carpeta de música del canal)'}")
    stars_v = render.star_layer(rc, vertical=True) if ch.estilo.get("capa") == "estrellas" else None
    base_tags = ch.pub.get("hashtags") or "#shorts"
    per_shot = float(ch.montaje.get("segundos_plano_short", 3.8))
    shorts_meta = []
    n_total = len(script.sections)
    for n, s in enumerate(script.sections, 1):
        media.check_pause()
        i = n - 1
        dest = out / "shorts" / f"short_{n}.mp4"
        length = durs[i]
        if length > limit:  # demasiado largo: corta en el último final de frase que quepa
            ends = [e for w, _, e in words[i] if re.search(r"[.!?…][\"”’)]*$", w) and e <= limit - 0.4]
            length = (max(ends) + 0.35) if ends else limit
        if not dest.exists():
            job.set_step("Material visual", 25 + int(50 * i / n_total))
            sdir = work / f"short_{n}"
            sdir.mkdir(exist_ok=True)
            lens, queries = plan_visuals(s, [w for w in words[i] if w[1] < length], length, per_shot, seed=n)
            shots = finder.find_shots(queries, len(lens), work / "img" / f"{i:02d}", job.log, seed=n)
            job.set_step("Shorts", 25 + int(50 * (i + 0.5) / n_total))
            sclips = [render.shot_clip(rc, shots[j], ln, sdir / f"{j:02d}.mp4", vertical=True, seed=n * 77 + j)
                      for j, ln in enumerate(render.clip_lengths(lens, rc.T))]
            svideo = render.render_section(rc, sclips, lens, sdir / "mudo.mp4", vertical=True, stars=stars_v, seed=n,
                                           fade_in=0, fade_out=0.6)
            ssubs = captions.caption_track(rc.look, captions.short_entries(timing.chunks(words[i], max_words=4, max_chars=24, hold=0.3)),
                                           (1080, 1920), sdir / "subs", length)
            slogo = (recursos.logo_frame(ch, (1080, 1920), sdir / "logo_cierre.png")
                     if recursos.wants_logo(ch, s.logo or (script.logo and len(script.sections) == 1),
                                            f"{s.title} {s.narration}") else None)
            render.mux(rc, svideo, voices[i], dest, music, length, captions=ssubs, logo=slogo,
                       logo_secs=recursos.logo_seconds(ch))
        first = re.split(r"(?<=[.!?])\s+", s.narration.strip())[0]
        body = s.caption or first
        desc = "\n\n".join(x for x in (body, script.description.strip(), _hashtags(script.tags, base_tags),
                                          _music_credit(music)) if x)
        shorts_meta.append({"file": f"shorts/short_{n}.mp4", "title": f"{s.title} #shorts"[:100], "description": desc[:4900],
                            "duration": fmt_timestamp(length)})
        job.log(f"  Short {n}/{n_total}: {s.title} ({length:.0f}s)")
        job.state["progress"] = 25 + int(70 * n / n_total)
        job.save()
    job.set_step("Paquete de subida", 95)
    cal = _keep_schedule(out, len(shorts_meta)) or schedule.plan_shorts(ch, len(shorts_meta), exclude=folder)
    total = sum(min(d, limit) for d in durs)
    meta = {"kind": "shorts", "title": script.title[:100], "description": script.description.strip(), "tags": script.tags,
            "duration": f"{len(shorts_meta)} Shorts", "shorts": shorts_meta, "thumbnail_prompts": [], "schedule": cal,
            "sections": [], "seconds": round(total)}
    (out / "metadatos.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    plan_txt = "\n".join(f"- {r['what']}: {r['local']} ({r['us']})" for r in cal["items"])
    blocks = "\n\n".join(f"SHORT {k} · {x['file']}\nTÍTULO: {x['title']}\nDESCRIPCIÓN:\n{x['description']}"
                         for k, x in enumerate(shorts_meta, 1))
    (out / "metadatos.txt").write_text(f"{meta['title']}\n\nTAGS\n{', '.join(script.tags)}\n\nCALENDARIO\n{plan_txt}\n\n{blocks}\n",
                                       encoding="utf-8")
    if not g.get("guardar_temporales"):
        for k in range(1, len(script.sections) + 1):
            shutil.rmtree(work / f"short_{k}", ignore_errors=True)


def build_description(script: Script, starts: list[float], finder: ShotFinder, music=None) -> str:
    parts = [script.description.strip()] if script.description else []
    if len(script.sections) >= 3:
        chapters = [f"{fmt_timestamp(0 if i == 0 else st)} {s.title}" for i, (s, st) in enumerate(zip(script.sections, starts))]
        parts.append("Chapters:\n" + "\n".join(chapters))
    sources = sorted({c.source for c in finder.credits if c.source != "Local"})
    if sources:
        credit = "Footage and images: " + ", ".join(sources)
        if "NASA" in sources:
            credit += " (NASA imagery is public domain; NASA does not endorse this channel)"
        if {"Wikimedia Commons", "The Met"} & set(sources):
            credit += ". Artworks, maps and photographs are public domain or openly licensed via their institutions"
        parts.append(credit)
    # CC BY / BY-SA de Wikimedia piden autor y licencia: se listan (sin repetir) los que no son dominio público
    attrib, seen = [], set()
    for c in finder.credits:
        if c.source == "Wikimedia Commons" and c.author and "public domain" not in c.author and c.url not in seen:
            seen.add(c.url)
            attrib.append(f"- {c.author}: {c.url}")
    if attrib:
        parts.append("Image credits (Wikimedia Commons):\n" + "\n".join(attrib[:25]))
    body = "\n\n".join(parts)
    # Crédito de la música (obligatorio en licencias CC BY, p. ej. Kevin MacLeod): nunca se recorta
    tail = _music_credit(music)
    if tail:
        tail = "\n\n" + tail
        return body[:4900 - len(tail)] + tail
    return body[:4900]


# --- consultas para la interfaz ---------------------------------------------------------------
def _marked(folder: Path) -> dict | None:
    """Lo que consta: marcado por ti en el panel, o subido a YouTube (queda programado)."""
    f = folder / "subida" / "publicacion.json"
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            return None
    if (folder / "subida" / "youtube.json").exists():
        return {"state": "scheduled"}
    return None


def _passed(iso: str | None) -> bool:
    try:
        return datetime.fromisoformat(iso).astimezone() <= datetime.now().astimezone()
    except (TypeError, ValueError):
        return False


def _youtube_id(folder: Path, n: int) -> str | None:
    """Id en YouTube de una pieza (0 = vídeo largo, k = Short k), si se subió."""
    yt = _read_json(folder / "subida" / "youtube.json") or {}
    if n == 0:
        return yt.get("video")
    shorts = yt.get("shorts") or []
    return shorts[n - 1] if n - 1 < len(shorts) else None


def publication(folder: Path) -> dict | None:
    """Estado de publicación. Lo programado pasa solo a «publicado» cuando llega su hora: el vídeo largo, o en los
    proyectos de «Solo Shorts» todos los Shorts. «pending» = Shorts que aún no han salido. No se guarda nada, así que
    si cambias la fecha (aquí o en YouTube) vuelve a «programado»."""
    state = _marked(folder)
    if not state or state.get("state") != "scheduled":
        return state
    meta = _read_json(folder / "subida" / "metadatos.json") or {}
    only = meta.get("kind") == "shorts"
    skip = schedule.excluded_shorts(folder)
    by_hand = (folder / "subida" / "publicacion.json").exists()
    pieces = []  # (ya ha salido) de cada pieza que va a publicarse
    for idx, it in enumerate((meta.get("schedule") or {}).get("items") or []):
        n = idx + 1 if only else idx
        if n not in skip:
            pieces.append((n, _passed(it.get("iso")) and (by_hand or bool(_youtube_id(folder, n)))))
    main = [out for n, out in pieces if only or n == 0]
    if main and all(main):
        return {**state, "state": "published", "auto": True, "pending": sum(1 for _, out in pieces if not out)}
    return state


def _read_json(f: Path):
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    except ValueError:
        return None


def list_projects(ch: Channel) -> list[dict]:
    items = []
    if not ch.projects_dir.exists():
        return items
    for folder in sorted(ch.projects_dir.iterdir(), reverse=True):
        if not folder.is_dir() or not (folder / "guion.txt").exists():
            continue
        job = Job(folder)
        meta = _read_json(folder / "subida" / "metadatos.json") or {}
        title = meta.get("title")
        if not title:
            try:
                title = parse_script((folder / "guion.txt").read_text(encoding="utf-8")).title
            except Exception:
                title = folder.name
        opts = _read_json(folder / "ajustes.json") or {}
        pub = publication(folder) or {}
        items.append({"id": folder.name, "title": title, **{k: job.state.get(k) for k in
                      ("step", "progress", "done", "error", "running", "paused")},
                      "sin_ver": bool(job.state.get("sin_ver")),
                      "running": bool(job.state.get("running")) and is_running(ch, folder),
                      "kind": "shorts" if meta.get("kind") == "shorts" or opts.get("mode") in ("shorts", "escenas") else "video",
                      "escenas": opts.get("mode") == "escenas",
                      "uploaded": (folder / "subida" / "youtube.json").exists(),
                      "publication": pub.get("state"), "pending": pub.get("pending", 0),
                      "archived": (folder / "archivado.json").exists(),
                      "publish_at": ((meta.get("schedule") or {}).get("items") or [{}])[0].get("iso")})
    return items


def unseen_count(ch: Channel) -> int:
    """Vídeos terminados de producir que aún no se han abierto en la app."""
    if not ch.projects_dir.exists():
        return 0
    n = 0
    for folder in ch.projects_dir.iterdir():
        st = _read_json(folder / "estado.json") if folder.is_dir() else None
        if st and st.get("sin_ver") and st.get("done"):
            n += 1
    return n


def mark_seen(folder: Path) -> None:
    job = Job(folder)
    if job.state.get("sin_ver"):
        job.state["sin_ver"] = False
        job.save()


def project_detail(ch: Channel, folder: Path) -> dict:
    job = Job(folder)
    exported = _read_json(folder / "subida" / "exportado.json")
    state = dict(job.state)
    state["running"] = bool(state.get("running")) and is_running(ch, folder)
    meta = _read_json(folder / "subida" / "metadatos.json")
    if meta and meta.get("kind") != "shorts":
        try:  # los prompts de miniatura se calculan al momento: así siempre salen los últimos (también en vídeos ya hechos)
            meta["thumbnail_prompts"] = thumbnail_prompts(parse_script((folder / "guion.txt").read_text(encoding="utf-8")), ch)
        except Exception:
            pass
    opts = _read_json(folder / "ajustes.json") or {}
    return {"id": folder.name, **state,
            "meta": meta, "mode": opts.get("mode") or "", "tts": opts.get("tts") or "",
            "youtube": _read_json(folder / "subida" / "youtube.json"),
            "exported": exported.get("path") if exported else None,
            "excluded": sorted(schedule.excluded_shorts(folder)),
            "publication": publication(folder),
            "archived": (folder / "archivado.json").exists(),
            "cleaned": _read_json(folder / "limpiado.json")}


def preview(script_text: str, mode: str | None = None, title: str = "") -> dict:
    s = parse_script(propio.wrap_plain(script_text, title) if mode in ("propio", "escenas") else script_text)
    chars = sum(len(x.narration) for x in s.sections)
    return {"title": s.title, "sections": [asdict(x) | {"chars": len(x.narration)} for x in s.sections],
            "words": s.word_count, "chars": chars, "est_minutes": round(s.word_count / 150, 1),
            "shorts": sum(1 for x in s.sections if x.is_short), "tags": s.tags, "format": s.format,
            "est_seconds": [round(len(x.narration.split()) / 2.4) for x in s.sections]}


def _tkey(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", re.sub(r"#\w+", "", title.lower()))


def sync_youtube(ch: Channel) -> dict:
    """Trae lo programado en YouTube y lo refleja en la app:
    - los vídeos de la app con el mismo título toman la fecha real de YouTube y quedan como subidos;
    - los que solo existen en YouTube se guardan aparte para que ocupen su día y salgan en «Próximos vídeos»."""
    from . import youtube
    vids = youtube.scheduled_videos(ch)
    by_key = {_tkey(v["title"]): v for v in vids}
    matched, updated = set(), 0
    for folder in sorted(ch.projects_dir.iterdir()) if ch.projects_dir.exists() else []:
        mf = folder / "subida" / "metadatos.json"
        meta = _read_json(mf)
        if not meta or (folder / "archivado.json").exists():
            continue
        items = (meta.get("schedule") or {}).get("items") or []
        only = meta.get("kind") == "shorts"
        titles = ([] if only else [meta["title"]]) + [s["title"] for s in meta.get("shorts", [])]
        found = [by_key.get(_tkey(t)) for t in titles]
        if not any(found) or len(found) != len(items):
            continue
        yt_file = folder / "subida" / "youtube.json"
        old = _read_json(yt_file) or {}
        for k, v in enumerate(found):
            if v:
                matched.add(v["id"])
                when = datetime.fromisoformat(v["iso"]).astimezone(schedule._tz(ch))
                if items[k].get("iso") != when.isoformat():
                    items[k] = schedule.row(ch, items[k]["what"], when)
                    updated += 1
        meta["schedule"]["items"] = items
        meta["schedule"]["manual"] = True
        mf.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        ids = [v["id"] if v else None for v in found]
        if not yt_file.exists() or old.get("synced"):
            res = {"video": None if only else ids[0], "shorts": ids if only else ids[1:], "synced": True}
            yt_file.write_text(json.dumps(res), encoding="utf-8")
    rest = [v for v in vids if v["id"] not in matched]
    (ch.dir / "yt_programados.json").write_text(json.dumps(rest, ensure_ascii=False), encoding="utf-8")
    return {"programados": len(vids), "actualizados": updated, "solo_youtube": len(rest)}


def upcoming(ch: Channel, limit: int = 60) -> list[dict]:
    """Próximas publicaciones del canal, con lo necesario para pintarlas con miniatura."""
    items = []
    for o in schedule.booked(ch):
        if o.get("external"):  # solo existe en YouTube
            e = o["external"]
            if _passed(o["when"].isoformat()):
                continue  # ya publicado
            items.append({"iso": o["when"].isoformat(), "what": o["what"], "kind": "short" if e.get("short") else "video",
                          "title": e["title"].replace("#shorts", "").strip(), "project": "", "pid": "", "n": -1,
                          "youtube_id": e["id"], "uploaded": True, "marked": True, "v": 0, "thumb_url": e.get("thumb", "")})
            continue
        folder = ch.projects_dir / o["pid"]
        state = _marked(folder) or {}
        if state.get("state") == "published":
            continue  # marcado a mano como publicado: no es «próximo»
        vid = _youtube_id(folder, o["n"])
        by_hand = (folder / "subida" / "publicacion.json").exists()
        if _passed(o["when"].isoformat()) and (vid or (by_hand and state.get("state") == "scheduled")):
            continue  # su hora ya pasó: está publicado
        thumb = folder / "subida" / ("miniatura.jpg" if o["n"] == 0 else "")
        items.append({"iso": o["when"].isoformat(), "what": o["what"], "kind": "video" if o["n"] == 0 else "short",
                      "title": o["piece_title"], "project": o["title"], "pid": o["pid"], "n": o["n"],
                      "youtube_id": vid, "uploaded": bool(vid), "marked": state.get("state") == "scheduled", "v": int(thumb.stat().st_mtime) if o["n"] == 0 and thumb.exists() else 0})
    return items[:limit]


def calendar(ch: Channel, year: int, month: int) -> dict:
    """Todo lo del mes en un vistazo: cada vídeo y Short en su día con su estado, y los huecos libres del ciclo."""
    from datetime import date as _date, time as _time
    tz = schedule._tz(ch)
    first = _date(year, month, 1)
    nxt = _date(year + (month == 12), month % 12 + 1, 1)
    start = datetime.combine(first, _time(0), tzinfo=tz)
    now = datetime.now(tz)
    days: dict = {}
    counts = {"video": 0, "short": 0, "pending": 0, "published": 0}
    for o in schedule.booked(ch, now=start + timedelta(hours=1)):
        d = o["when"].date()
        if not first <= d < nxt:
            continue
        if o.get("external"):
            e = o["external"]
            kind = "short" if e.get("short") else "video"
            st = "published" if o["when"] <= now else "uploaded"
            item = {"time": o["when"].strftime("%H:%M"), "kind": kind, "title": e["title"].replace("#shorts", "").strip(),
                    "pid": "", "youtube_id": e.get("id", ""), "state": st, "external": True, "n": -1}
        else:
            folder = ch.projects_dir / o["pid"]
            mark = _marked(folder) or {}
            vid = _youtube_id(folder, o["n"])
            by_hand = (folder / "subida" / "publicacion.json").exists()
            kind = "video" if o["n"] == 0 else "short"
            if mark.get("state") == "published" or (o["when"] <= now and (vid or (by_hand and mark.get("state") == "scheduled"))):
                st = "published"
            elif vid:
                st = "uploaded"
            elif mark.get("state") == "scheduled":
                st = "marked"
            else:
                st = "late" if o["when"] < now else "pending"
            item = {"time": o["when"].strftime("%H:%M"), "kind": kind, "title": o["piece_title"], "project": o["title"],
                    "pid": o["pid"], "n": o["n"], "youtube_id": vid or "", "state": st}
        counts[item["kind"]] += 1
        if item["state"] == "published":
            counts["published"] += 1
        elif item["state"] in ("pending", "late"):
            counts["pending"] += 1
        days.setdefault(d.isoformat(), []).append(item)
    if ch.pub.get("modo") == "ciclo":  # huecos libres del ciclo (solo en el futuro)
        taken = schedule._taken(ch, schedule.booked(ch, now=start))
        d = max(first, now.date())
        while d < nxt:
            for kind in ("video", "short"):
                for hhmm in schedule._free_hours(ch, d, kind, taken):
                    when = datetime.combine(d, _time(*(int(x) for x in hhmm.split(":"))), tzinfo=tz)
                    if when > now + timedelta(hours=3):
                        days.setdefault(d.isoformat(), []).append({"time": hhmm, "kind": kind, "title": "", "state": "free"})
            d += timedelta(days=1)
    for v in days.values():
        v.sort(key=lambda x: (x["time"], x["kind"]))
    return {"year": year, "month": month, "today": now.date().isoformat(), "days": days, "counts": counts,
            "cycle": ch.pub.get("modo") == "ciclo"}


def reorder(ch: Channel, start_day: str, include_uploaded: bool = False, apply: bool = False) -> dict:
    """Recoloca todo lo pendiente desde `start_day` según el ritmo de los ajustes del canal (ciclo, diario o semanal).
    Mantiene el orden actual (cada Short sigue después de su vídeo). Lo publicado, lo de antes de esa fecha y, salvo
    que se pida, lo ya subido a YouTube se quedan donde están y ocupan su hueco."""
    from datetime import date as _date, time as _time
    tz = schedule._tz(ch)
    now = datetime.now(tz)
    try:
        d0 = _date.fromisoformat(start_day)
    except ValueError:
        raise ValueError("Fecha no válida")
    start = max(datetime.combine(d0, _time(0), tzinfo=tz), now + timedelta(hours=3))
    movable, fixed = [], []
    for o in schedule.booked(ch, now=now):
        kind = schedule._kind(o)
        if o.get("external") or o["when"] < start:
            fixed.append(o)
            continue
        folder = ch.projects_dir / o["pid"]
        mark = _marked(folder) or {}
        vid = _youtube_id(folder, o["n"])
        if mark.get("state") == "published" or (vid and not include_uploaded):
            fixed.append(o)
            continue
        movable.append({**o, "kind": kind, "vid": vid or ""})
    movable.sort(key=lambda o: o["when"])
    mode = ch.pub.get("modo") or "diario"
    taken = schedule._taken(ch, fixed)
    busy_days = {o["when"].date() for o in fixed}
    last = {"video": start, "short": start}
    video_at: dict = {}
    moves = []

    def hm(kind):
        return (ch.pub.get("hora") or "21:00") if kind == "video" else (ch.pub.get("hora_shorts") or "17:00")

    def next_slot(kind: str, after: datetime) -> datetime:
        if mode == "ciclo":
            got = schedule._free_slots(ch, kind, after, fixed, taken, 1, margin_h=0)
            if got:
                return got[0]
        d = after.date()
        for _ in range(800):
            ok = d not in busy_days and (mode != "semanal" or kind != "video" or d.weekday() == int(ch.pub.get("dia", 3)))
            cand = datetime.combine(d, _time(*(int(x) for x in hm(kind).split(":"))), tzinfo=tz)
            if ok and cand >= after:
                busy_days.add(d)
                return cand
            d += timedelta(days=1)
        return after
    last_of: dict = {}  # última pieza ya colocada de cada proyecto (sus Shorts siguen en orden tras su vídeo)
    for o in movable:
        kind = o["kind"]
        if mode == "ciclo":  # los Shorts rellenan el primer hueco libre: no se dejan días de Shorts vacíos
            after = last["video"] if kind == "video" else start
        else:
            after = max(last["video"], last["short"])
        if o["pid"] in last_of:
            after = max(after, last_of[o["pid"]] + timedelta(minutes=1))
        if kind == "short" and o["pid"] in video_at:
            after = max(after, video_at[o["pid"]] + timedelta(minutes=1))
        new = next_slot(kind, after)
        last[kind] = new + timedelta(minutes=1)
        if mode != "ciclo":
            last["video"] = last["short"] = new + timedelta(minutes=1)
        if kind == "video":
            video_at[o["pid"]] = new
        last_of[o["pid"]] = new
        moves.append({"pid": o["pid"], "n": o["n"], "kind": kind, "title": o["piece_title"], "project": o["title"],
                      "old": o["when"].isoformat(), "new": new.isoformat(), "uploaded": bool(o["vid"]), "vid": o["vid"],
                      "changed": new != o["when"]})
    report = {"moves": moves, "changed": sum(1 for m in moves if m["changed"]), "kept": len(fixed),
              "until": moves[-1]["new"] if moves else "", "applied": False, "youtube_errors": []}
    if not apply:
        return report
    by_pid: dict = {}
    for m in moves:
        if m["changed"]:
            by_pid.setdefault(m["pid"], []).append(m)
    for pid, ms in by_pid.items():
        folder = ch.projects_dir / pid
        mf = folder / "subida" / "metadatos.json"
        meta = _read_json(mf)
        if not meta:
            continue
        items = (meta.get("schedule") or {}).get("items") or []
        only = meta.get("kind") == "shorts"
        for m in ms:
            idx = m["n"] - 1 if only else m["n"]
            if 0 <= idx < len(items):
                items[idx] = schedule.row(ch, items[idx]["what"], datetime.fromisoformat(m["new"]))
        meta["schedule"]["items"] = items
        meta["schedule"]["manual"] = True
        meta["schedule"]["note"] = "Reordenado con el ritmo del canal."
        if items:
            meta["schedule"]["upload_by"] = (datetime.fromisoformat(items[0]["iso"]) - timedelta(hours=2)).strftime("%d/%m %H:%M")
        mf.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        for m in ms:
            if m["vid"]:
                try:
                    from . import youtube
                    youtube.reschedule(ch, m["vid"], m["new"])
                except Exception as e:
                    report["youtube_errors"].append(f"{m['title']}: {str(e)[:120]}")
    report["applied"] = True
    return report


def piece_counts(ch: Channel) -> dict:
    """Vídeos y Shorts (no proyectos) publicados, programados y sin subir: la misma unidad que cuenta YouTube."""
    out = {"published": 0, "scheduled": 0, "ready": 0}
    if not ch.projects_dir.exists():
        return out
    for folder in ch.projects_dir.iterdir():
        meta = _read_json(folder / "subida" / "metadatos.json")
        if not meta:
            continue
        archived = (folder / "archivado.json").exists()
        only = meta.get("kind") == "shorts"
        skip = schedule.excluded_shorts(folder)
        mark = (_marked(folder) or {}).get("state")
        by_hand = (folder / "subida" / "publicacion.json").exists()
        for idx, it in enumerate((meta.get("schedule") or {}).get("items") or []):
            n = idx + 1 if only else idx
            if n in skip:
                continue
            vid = _youtube_id(folder, n)
            passed = _passed(it.get("iso"))
            if mark == "published" or (passed and (vid or (by_hand and mark == "scheduled"))):
                out["published"] += 1
            elif archived:
                continue
            elif vid or mark == "scheduled":
                out["scheduled"] += 1
            else:
                out["ready"] += 1
    return out


def channel_counts(ch: Channel) -> dict:
    """Resumen local del canal para el panel de estadísticas."""
    items = list_projects(ch)
    return {"total": len(items), "producing": sum(1 for p in items if p["running"]), **piece_counts(ch),
            "upcoming": upcoming(ch),
            "plan": schedule.cycle_preview(ch) if ch.pub.get("modo") == "ciclo" else None}


# --- liberar espacio: lo ya subido a YouTube no necesita quedarse en el ordenador -------------------------------
def fully_uploaded(folder: Path) -> bool:
    """Todo lo que iba a publicarse ya está en YouTube (o lo marcaste a mano como programado/publicado)."""
    hand = _read_json(folder / "subida" / "publicacion.json") or {}
    if hand.get("state") in ("scheduled", "published"):
        return True
    yt = _read_json(folder / "subida" / "youtube.json")
    meta = _read_json(folder / "subida" / "metadatos.json")
    if not yt or not meta:
        return False
    if meta.get("kind") != "shorts" and not yt.get("video"):
        return False
    up = list(yt.get("shorts") or [])
    skip = schedule.excluded_shorts(folder)
    return all(n in skip or (n - 1 < len(up) and up[n - 1]) for n in range(1, len(meta.get("shorts") or []) + 1))


def _heavy(folder: Path) -> list[Path]:
    """Lo que se puede borrar tras subir: la carpeta de trabajo y los vídeos de subida (guion, textos y miniatura se quedan)."""
    out = folder / "subida"
    files = [p for p in (out / "video.mp4",) if p.exists()]
    if (out / "shorts").is_dir():
        files += sorted((out / "shorts").glob("*.mp4"))
    if (folder / "trabajo").is_dir():
        files.append(folder / "trabajo")
    return files


def _bytes(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    total = 0
    for f in p.rglob("*"):
        try:
            if f.is_file() and not f.is_symlink():
                total += f.stat().st_size
        except OSError:
            pass
    return total


def freeable(ch: Channel, folder: Path) -> int:
    if not folder.is_dir() or is_running(ch, folder) or Job(folder).state.get("uploading") or not fully_uploaded(folder):
        return 0
    return sum(_bytes(p) for p in _heavy(folder))


def _keep_thumbs(ch: Channel, folder: Path) -> None:
    """Guarda un fotograma de cada pieza antes de borrar los vídeos: el calendario sigue teniendo imagen
    (los vídeos programados son privados y YouTube no da su miniatura)."""
    out = folder / "subida"
    meta = _read_json(out / "metadatos.json") or {}
    pieces = [(0, out / "video.mp4")] + [(n, out / s["file"]) for n, s in enumerate(meta.get("shorts") or [], 1) if s.get("file")]
    for n, src in pieces:
        dest = settings.CACHE_DIR / "miniaturas" / ch.id / f"{folder.name}_{n}.jpg"
        if dest.exists() or not src.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            media.run(["ffmpeg", "-y", "-ss", "4", "-i", str(src), "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "4", str(dest)])
        except Exception:
            pass


def free_project(ch: Channel, folder: Path) -> int:
    """Borra del ordenador los vídeos y archivos de trabajo de un proyecto ya subido entero. Devuelve los bytes liberados."""
    size = freeable(ch, folder)
    if not size:
        return 0
    _keep_thumbs(ch, folder)
    for p in _heavy(folder):
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        else:
            p.unlink(missing_ok=True)
    prev = _read_json(folder / "limpiado.json") or {}
    (folder / "limpiado.json").write_text(json.dumps({"when": datetime.now().astimezone().isoformat(timespec="seconds"),
                                                      "bytes": int(prev.get("bytes", 0)) + size}), encoding="utf-8")
    return size


def storage(ch: Channel) -> dict:
    """Cuánto ocupan los proyectos del canal y cuánto se puede liberar (lo ya subido)."""
    total = free = n = 0
    if ch.projects_dir.exists():
        for folder in ch.projects_dir.iterdir():
            if not folder.is_dir():
                continue
            total += _bytes(folder)
            b = freeable(ch, folder)
            if b:
                free += b
                n += 1
    return {"cid": ch.id, "name": ch.name, "total": total, "freeable": free, "projects": n}
