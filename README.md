# Canal Central

**Varios canales de YouTube sin cara, llevados desde una sola app en tu ordenador.**

Pegas un guion y la app produce el vídeo completo: narración, imágenes y vídeos de archivo, montaje con música y subtítulos, Shorts, prompts de miniatura, calendario y subida a YouTube. Para Mac y Windows, sin programar y sin servidores propios.

![Ajustes de estilo de un canal, con vista previa](docs/img/app.png)

## Qué hace

- **Guion a vídeo.** Voz con ElevenLabs (de pago) o Kokoro (gratis, en tu equipo), con subtítulos sincronizados por palabra.
- **Material libre.** Pexels, Pixabay, NASA, Wikimedia Commons, The Met y tus propios clips.
- **Shorts.** Se generan junto al vídeo largo, o como proyectos de solo Shorts. Eliges cuáles subir.
- **Un perfil por canal.** Voz, estilo visual, montaje, fuentes, calendario e instrucciones para tu GPT. Incluye plantillas por nicho.
- **Publicación.** Calendario automático, subida programada y estadísticas de todos los canales.
- **Actualizaciones.** La app avisa cuando hay una versión nueva y la instala con un clic.

## Instalación

La [guía paso a paso](docs/GUIA.md) explica la instalación, las cuentas que necesitas (ElevenLabs, Pexels, Pixabay, Google Cloud) y cómo conectar YouTube.

No hace falta instalar Python ni ffmpeg: el instalador se encarga y no pide permisos de administrador.

**Mac**, desde el código:

```bash
git clone https://github.com/LuisIglesiass/canal-central.git
```

```bash
bash canal-central/Instalar.command
```

**Windows:** usa el paquete `Canal-Central-Windows.zip` y haz doble clic en **Instalar Canal Central**.

## Privacidad

Todo se ejecuta en tu equipo. El servidor solo escucha en `127.0.0.1`, y tus claves, canales y proyectos se guardan en `datos/`, que no se versiona. La app se conecta únicamente a los servicios que configuras y a GitHub para buscar actualizaciones.

## Desarrollo

Backend en FastAPI, interfaz en un único `index.html` sin compilación y montaje con ffmpeg.

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/python -m uvicorn app.server:app --port 8770 --reload
```

Variables útiles: `CANAL_CENTRAL_DATOS` (otra carpeta de datos, por ejemplo para pruebas) y `CANAL_CENTRAL_FFMPEG` (un ffmpeg concreto).

```
app/              servidor, producción de vídeo e interfaz
  server.py         API y arranque
  pipeline.py       voz → material → montaje → Shorts → paquete
  render.py         montaje con ffmpeg
  tts.py            ElevenLabs y Kokoro
  assets.py         búsqueda y descarga de planos
  youtube.py        OAuth, subida y estadísticas
  presets.py        plantillas de canal por nicho
  updater.py        actualizaciones desde este repositorio
  static/           interfaz
mac/              ventana nativa de macOS (Swift); recompilar con mac/compilar.sh
paquete/          instaladores y textos que van dentro de los zips
herramientas/     Preparar paquete (crea los zips) y Publicar actualización
docs/             guía de usuario
lanzador.py       arranca la app y abre su ventana
crear_accesos.py  crea el icono de la app
```

### Publicar una versión

1. `herramientas/Publicar actualización.command` pone el número de versión, pide una frase con las novedades y sube los cambios a `main`.
2. Las instalaciones muestran el aviso al abrirse, o en menos de media hora.

Las copias con carpeta `.git` no se actualizan solas, para no pisar cambios en desarrollo.
