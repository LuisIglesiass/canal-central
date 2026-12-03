# Canal Central · Guía de instalación y primeros pasos

Canal Central es una app que funciona en tu ordenador (Mac o Windows) y convierte un guion en un vídeo de YouTube terminado: voz del narrador, imágenes y vídeos gratuitos, montaje con música y subtítulos, 3 Shorts, miniatura, calendario y subida a YouTube. Puedes llevar todos los canales que quieras, cada uno con su estilo.

No hace falta saber programar. Sigue los pasos en orden: la primera vez tardarás unos 30-40 minutos (la mayor parte, en crear las cuentas).

---

## Qué necesitas

| Cosa | Para qué | Coste |
| --- | --- | --- |
| Un Mac (mejor con chip Apple M1 o posterior) o un PC con Windows 10/11 | La app funciona en tu ordenador | — |
| Cuenta de **ElevenLabs** | La voz del narrador | De pago según uso (el plan Creator va bien) |
| **ChatGPT Plus** | Los GPT que escriben los guiones | El que ya tengas |
| Cuenta de **Pexels** y de **Pixabay** | Vídeos y fotos gratis | Gratis |
| Cuenta de **Google** con tu canal de YouTube | Subir, programar y ver estadísticas | Gratis |

Unos 10 GB libres en el disco por cada 10 vídeos largos (puedes borrar los antiguos desde la app).

---

## 1. Instalar la app (una sola vez)

Funciona en **Mac** y en **Windows 10 u 11**. No hace falta instalar nada antes (ni Python ni programas de vídeo): el instalador lo trae todo y **no pide contraseña de administrador**.

<!-- windows -->
### En Windows
1. Descomprime **Canal-Central-Windows.zip**: clic derecho sobre el archivo → **Extraer todo**. (No lo abras desde dentro del zip.)
2. Haz **doble clic en `Instalar Canal Central`**.
   - Si aparece una ventana azul **«Windows protegió su PC»**: pulsa **Más información** → **Ejecutar de todas formas**. Es normal con programas que no vienen de la tienda.
   - Si tu antivirus protesta, permite el archivo (es un instalador de texto: lo puedes abrir con el Bloc de notas y ver lo que hace).
3. Se abre una ventana negra que instala todo sola. Tarda **3-8 minutos** según tu internet. Cuando ponga **«Listo»**, la app se abre y tienes el icono **Canal Central** en el Escritorio. Ya puedes borrar el zip y la carpeta extraída.

La app queda instalada en `C:\Users\TU-USUARIO\Canal Central`.

> Si algo falla, vuelve a hacer doble clic en `Instalar Canal Central`: repetirlo no rompe nada. Si sigue fallando, haz una foto de la ventana negra y mándala.
<!-- /windows -->

<!-- mac -->
### En Mac
1. Descomprime **Canal-Central-Mac.zip** y mueve la carpeta **Canal Central** a **Documentos** (o donde quieras; no la muevas después).
2. Haz **doble clic en `Instalar.command`**.
   - Si el Mac dice que *no se puede abrir porque es de un desarrollador no identificado*: **clic derecho** sobre el archivo → **Abrir** → **Abrir**. Solo la primera vez. Si no deja, abre **Ajustes del Sistema → Privacidad y seguridad**, baja al final y pulsa **Abrir igualmente**.
3. Se abre una ventana de Terminal que instala todo sola (2-5 minutos). Cuando ponga **«✓ Listo»**, pulsa Intro para cerrarla.
<!-- /mac -->

## 2. Abrir, reiniciar y apagar la app

Al instalar se crea el icono **Canal Central** (en el **Escritorio**; en Mac también en tu carpeta **Aplicaciones**, desde donde puedes arrastrarlo al Dock). Es una app más:

- **Abrir:** doble clic en el icono. En Mac es una app con su propia ventana; en Windows se abre en su ventana (con Chrome, Edge o Brave) o en tu navegador. No aparece ninguna ventana negra. Si no ves el icono, vuelve a ejecutar el instalador.
- **Cerrar la ventana no la apaga:** sigue trabajando por detrás (útil mientras produce un vídeo). Vuelve a pulsar el icono para verla.
- **Reiniciar** y **Apagar:** botones abajo a la izquierda, dentro de la app. Si hay un vídeo produciéndose, se pausa y luego pulsas «Reanudar» sin perder nada.
- La primera vez te recibe el asistente de **Primeros pasos**.
- La app solo funciona en tu ordenador: nadie de fuera puede entrar.
<!-- mac -->
- Si mueves la carpeta a otro sitio, vuelve a ejecutar `Instalar.command` para rehacer el icono.
<!-- /mac -->

---

## 3. Poner las claves (una vez para todos los canales)

En la app, abajo a la izquierda, pulsa **Ajustes**.

### ElevenLabs (voz)
1. Entra en [elevenlabs.io](https://elevenlabs.io) e inicia sesión.
2. Abajo a la izquierda, en tu perfil → **API Keys** → **Create API Key**. Dale un nombre (p. ej. «Canal Central») y créala.
3. Copia la clave (empieza por `sk_`), pégala en la app en **ElevenLabs** y pulsa **Guardar**. Debe aparecer **«✓ Clave válida»**.

### Pexels (gratis)
1. Entra en [pexels.com/api](https://www.pexels.com/api/), crea una cuenta y pulsa **Your API Key**.
2. Rellena el formulario corto (en «uso» puedes poner: *Creating documentary videos for YouTube*).
3. Copia la clave, pégala en la app en **Pexels** y pulsa **Guardar**.

### Pixabay (gratis)
1. Crea una cuenta en [pixabay.com](https://pixabay.com) y entra en [pixabay.com/api/docs](https://pixabay.com/api/docs/).
2. En el apartado *Parameters* verás tu clave (**key**) en verde. Cópiala, pégala en la app en **Pixabay** y pulsa **Guardar**.

> NASA, Wikimedia Commons y The Met no necesitan clave.

---

## 4. Crear tu primer canal

1. En la barra de la izquierda, pulsa **Nuevo canal**.
2. Elige un **nicho**. Hay 20 plantillas listas (jardinería, nostalgia, realeza, relatos de terror, paranormal, estoicismo, psicología, ciencia, viajes, historias de empresas, espiritualidad, fauna, aviación…). Cada una muestra su **RPM estimado** (lo que paga YouTube por cada 1.000 visualizaciones), la duración ideal, el tipo de voz y de música que encaja y los riesgos del nicho. Al elegirla, el canal ya viene con su estilo visual, su voz, sus fuentes de material, las instrucciones de sus GPT y el estilo de sus miniaturas. Si eliges «Otro tema», escribe la temática **en inglés** (p. ej. *deep sea creatures and ocean mysteries*).
   - El RPM es orientativo: cambia mucho según el país de tu audiencia y la época del año. Las cifras son de canales en inglés.
3. Pulsa **Crear canal**. Se abre la pestaña **Ajustes del canal**. Revisa sobre todo:
   - **Voz del narrador**: elige la voz de ElevenLabs de la lista (pulsa ▶ para escucharla y otra vez para pararla). Usa una voz distinta en cada canal.
   - ¿Sin presupuesto para ElevenLabs? Elige **Kokoro (gratis)**: es una voz que funciona en tu propio ordenador. La primera vez pulsa **Instalar Kokoro** (descarga ~1 GB, tarda unos minutos) y luego elige entre más de 30 voces en inglés, español, francés, italiano y portugués. Suena algo menos natural que ElevenLabs.
   - **Calendario de publicación**: el día y la hora a la que quieres publicar.
4. En la pestaña **Estilo** cambias colores, tipografías, rótulos y efectos. La vista previa de la derecha se actualiza sola.

### Música
En **Ajustes del canal → Carpetas**, pulsa **Música** y deja ahí entre 5 y 10 pistas `.mp3` tranquilas. Buenas fuentes gratis:
- **Biblioteca de audio de YouTube Studio** (studio.youtube.com → Biblioteca de audio). Las que no piden atribución son las más cómodas.
- **Kevin MacLeod** (incompetech.com), licencia CC BY: hay que darle crédito. Pon junto a la pista un archivo de texto con el mismo nombre terminado en `.credit.txt` (p. ej. `Kevin MacLeod - Healing.credit.txt`) con el texto del crédito. La app lo añade sola a la descripción de cada vídeo.

---

## 5. Crear los GPT en ChatGPT (una vez por canal)

Los guiones los escribe un GPT personalizado de ChatGPT. La app te da sus instrucciones ya preparadas para tu canal.

1. En la app, entra en tu canal → pestaña **GPT**.
2. En ChatGPT: menú de la izquierda → **GPT** (Explorar GPTs) → **Crear** (arriba a la derecha) → pestaña **Configurar**.
3. Copia desde la app y pega en ChatGPT:
   - **Nombre**: botón *Copiar* junto a «Guionista de …».
   - **Descripción**: botón *Copiar* junto a la descripción.
   - **Instrucciones**: botón **Copiar instrucciones** (caben en el límite de 8.000 caracteres; la app te avisa si te pasas al editarlas).
4. En **Capacidades** deja marcada **Búsqueda web** y desmarca **Generación de imágenes**.
5. Pulsa **Crear** → «Solo yo» → **Guardar**.
6. Repite lo mismo con el **GPT de ideas** (te propone temas para nuevos vídeos).

---

## 6. Tu primer vídeo

1. En el GPT guionista escribe solo el tema, en inglés: *the moons of Jupiter*. Para probar algo corto: *the moons of Jupiter, short*. Para un Short suelto: *shorts: Saturn's hexagon*.
2. Copia la respuesta entera. Si acaba en **[CONTINUE]**, escribe *continue* y copia también la siguiente parte (pega todo seguido).
3. **Lee el guion y cambia algo**: una frase, una curiosidad, tu opinión. Ese toque personal es lo que YouTube distingue del contenido en masa.
4. En la app: tu canal → **Vídeos** → pega el guion. Verás las secciones, la duración estimada y los caracteres de voz.
   - Para probar sin gastar créditos de ElevenLabs, elige la voz **Prueba**.
5. Pulsa **Producir vídeo**. Un vídeo de 25 minutos tarda unos 20-30 minutos. Puedes seguir usando el Mac; si necesitas parar, pulsa **Pausar** y luego **Reanudar** (no se pierde nada ni se vuelve a pagar la voz).
6. Cuando termine, revisa el vídeo, los Shorts y los prompts para la miniatura (pestaña **Miniatura**: cópialos en ChatGPT, genera la imagen y guárdala como `miniatura.jpg` con el botón **Abrir carpeta**).
7. **Guardar en carpeta** copia el vídeo, los Shorts, la miniatura y un archivo con título, descripción y tags a tu carpeta de Documentos.

Puedes subirlo a mano (arrastra el vídeo a YouTube Studio y copia los textos de la pestaña **Publicar**) o desde la app (siguiente paso).

---

## 7. Conectar YouTube (opcional, gratis)

Sirve para subir y programar desde la app y ver las estadísticas del canal. Hay que crear **una** credencial en Google Cloud (vale para todos tus canales). Son unos 10 minutos y solo se hace una vez.

### 7.1 Crear el proyecto y activar la API
1. Entra en [console.cloud.google.com](https://console.cloud.google.com) con tu cuenta de Google (la del canal). Si es la primera vez, acepta las condiciones.
2. Arriba, junto al logo de Google Cloud, pulsa el selector de proyectos → **Proyecto nuevo**. Nombre: `Canal Central` → **Crear**. Espera unos segundos y asegúrate de que arriba aparece seleccionado ese proyecto.
3. En el buscador de arriba escribe **YouTube Data API v3**, ábrela y pulsa **Habilitar**.

### 7.2 Pantalla de consentimiento
1. En el menú de la izquierda (☰) → **APIs y servicios** → **Pantalla de consentimiento de OAuth** (en algunas cuentas se llama **Google Auth Platform**). Pulsa **Empezar** / **Comenzar**.
2. **Información de la app**: nombre de la app `Canal Central`, tu correo como correo de asistencia → **Siguiente**.
3. **Público**: elige **Externo** → **Siguiente**.
4. **Información de contacto**: tu correo → **Siguiente** → acepta la política → **Crear**.
5. Entra en **Público** (Audience) y, en **Usuarios de prueba**, pulsa **Añadir usuarios** y añade tu correo de Google (el del canal).
6. Deja la app en modo **«Prueba»** (Testing). Funciona igual; la única pega es que Google caduca la conexión cada 7 días y tendrás que pulsar **Conectar** de nuevo (10 segundos). Si quieres evitarlo, pulsa **Publicar app**: Google te pedirá antes rellenar en **Branding** una página de inicio y una política de privacidad tuyas (por ejemplo, las de tu web). No subas logo: obliga a una revisión.

### 7.3 Crear la credencial
1. Ve a **Clientes** (o **APIs y servicios → Credenciales → Crear credenciales → ID de cliente de OAuth**).
2. Tipo de aplicación: **App de escritorio**. Nombre: `Canal Central` → **Crear**.
3. En la ventana que aparece pulsa **Descargar JSON** (si no lo ves, pulsa el icono de descarga ⬇ junto al cliente en la lista). Se descarga un archivo `client_secret_….json`.

### 7.4 Subirla a la app y conectar cada canal
1. En la app: **Ajustes → YouTube → Subir el archivo JSON de Google** y elige el archivo descargado.
2. Entra en tu canal → **Ajustes del canal → YouTube → Conectar con YouTube**.
3. Se abre el navegador: elige tu cuenta de Google y, si tienes varios canales en esa cuenta, **el canal correcto**.
4. Google avisará de que **«Google no ha verificado esta app»**. Es normal: la app es tuya. Pulsa **Configuración avanzada → Ir a Canal Central (no seguro)** → marca los permisos → **Continuar**.
5. Verás «Listo. Ya puedes cerrar esta pestaña». Vuelve a la app: el canal aparece como conectado.

Repite el paso 2 en cada canal (cada uno puede ser una cuenta o un canal de marca distinto).

### A tener en cuenta
- **Los vídeos subidos por la API quedan en «privado»** mientras Google no audite tu proyecto. Desde YouTube Studio los publicas o programas con un clic. Si quieres que se publiquen solos, puedes pedir la auditoría gratuita con [este formulario](https://support.google.com/youtube/contact/yt_api_form).
- La cuota gratuita da para unas **6 subidas al día** (cada Short cuenta como una subida).
- Para subir miniaturas por la API, el canal debe estar verificado por teléfono (youtube.com/verify).

---

## Uso diario, en resumen

1. GPT de ideas → elige un tema → GPT guionista → copia el guion.
2. Retoca el guion → pégalo en la app → **Producir**.
3. Revisa → miniatura → **Subir** (o subida manual) → marca el vídeo como **Programado** o **Publicado**.
4. Responde a los comentarios la primera hora tras publicar.

---

## Problemas frecuentes

<!-- mac -->
**«No se puede abrir porque es de un desarrollador no identificado».** Clic derecho → Abrir → Abrir (solo la primera vez).
<!-- /mac -->

**La app no se abre.** Escribe a mano `http://localhost:8770` en el navegador. Si tampoco, mira el archivo `datos/registro.log` (dice qué ha fallado) y mándalo.

**«Falta la clave de ElevenLabs» o «ElevenLabs respondió 401».** La clave está mal copiada o se borró. Crea otra en ElevenLabs y pégala en Ajustes.

**«ElevenLabs respondió 402» o «quota_exceeded».** Te has quedado sin caracteres este mes. Mira el contador en Ajustes o usa la voz Prueba para seguir probando.

<!-- windows -->
**«Windows protegió su PC».** Pulsa **Más información** → **Ejecutar de todas formas**.

**El icono no abre nada.** Vuelve a hacer doble clic en `Instalar Canal Central` (desde el zip extraído); no se pierde nada.
<!-- /windows -->

**Salen pocas imágenes o se repiten.** Pon las claves de Pexels y Pixabay. En **Ajustes del canal → De dónde sale el material** puedes activar más fuentes. También puedes dejar tus propios clips en «Imágenes propias»: si el nombre del archivo coincide con lo que se busca, se usan primero.

<!-- mac -->
**«Guardar en carpeta» da error de permisos.** Ajustes del Sistema → Privacidad y seguridad → Archivos y carpetas → Terminal → activa Documentos.
<!-- /mac -->

**YouTube: «Access blocked» o «Error 403: access_denied».** Tu correo no está en **Usuarios de prueba** (paso 7.2.5) o la app no está publicada. Añádelo y vuelve a conectar.

**YouTube: «Error 403: org_internal» / «solo puede usarse dentro de la organización».** En Google Cloud elegiste el tipo de usuario **Interno**. Ve a Pantalla de consentimiento (Google Auth Platform) → **Público** → **Hacer externo**, añade tu correo en Usuarios de prueba y vuelve a conectar. Si no aparece «Hacer externo», el proyecto se creó con una cuenta de empresa: crea uno nuevo con la cuenta de Gmail del canal (paso 7).

**YouTube: «La autorización ha caducado».** En modo «Prueba» Google la caduca a los 7 días. Pulsa de nuevo **Conectar con YouTube** (o publica la app, paso 7.2.6).

**La app se apagó mientras producía.** Ábrela de nuevo: el vídeo aparece «en pausa». Pulsa **Reanudar**; se aprovecha todo lo que ya estaba hecho.

---

## Actualizar a una versión nueva (sin perder nada)

**La app te avisa sola.** Cuando hay una versión nueva aparece **«Hay una versión nueva»** al abrirla. Pulsa **Actualizar ahora**: en menos de un minuto se reinicia con los cambios. Tus claves, canales y vídeos viven en la carpeta `datos`, que la actualización **no toca**.

<!-- windows -->
Si el aviso no funciona, también vale un zip nuevo: apaga la app, extrae el zip y haz doble clic en **`Instalar Canal Central`**.
<!-- /windows -->

- Tus ajustes nuevos que traiga la versión aparecen solos; los antiguos se conservan.
- En **Ajustes → Versión** puedes ver qué versión tienes.
- Si algo falla, tus datos siguen intactos: repite el paso o manda una foto de la ventana.

**Reinstalación limpia sin perder tus datos** (si algo va raro): cierra la app, **borra solo la carpeta `.venv`** de la carpeta de la app y vuelve a ejecutar el instalador. La carpeta `datos` no se toca.

**Copia de seguridad:** copia la carpeta `datos` a otro sitio. Para restaurarla, vuelve a ponerla en la carpeta de la app.

---

## Dónde están tus cosas

Todo lo tuyo vive en la carpeta **`datos`** de la app: ajustes, canales, música, GPT, autorizaciones y proyectos.

<!-- windows -->
En Windows está en `C:\Users\TU-USUARIO\Canal Central\datos`.
<!-- /windows -->

Tus claves se guardan solo en tu ordenador (en `datos/ajustes.json`). No compartas esa carpeta con nadie.
