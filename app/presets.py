"""Plantillas para crear canales nuevos con un clic.

Cada plantilla define el perfil inicial del canal (estilo, voz, fuentes de material, publicación), los datos
para generar las instrucciones de sus GPT y una «guía del nicho» que la app muestra al usuario.
Las cifras de RPM son estimaciones públicas por nicho y duración media (en dólares por 1.000 visualizaciones
monetizadas); varían mucho según el país de la audiencia y la temporada. Solo sirven para comparar nichos.

Nichos descartados a propósito: los que dependen de material ajeno o reutilizado (bodycam, dashcam,
historias de Reddit, recaps de anime y películas, deportes, videojuegos), porque YouTube no monetiza el
«contenido reutilizado», y los de consejo médico o financiero directo (riesgo de políticas y de responsabilidad).
"""
from __future__ import annotations

# Duraciones (las palabras marcan los caracteres de ElevenLabs que gasta cada vídeo: ~6 caracteres por palabra)
D25 = {"duracion": "about 25 minutes", "palabras": "3,400-3,800", "max_chars": "22,000", "secciones": "6-8 sections of 400-600 words"}
D32 = {"duracion": "about 30-35 minutes", "palabras": "4,400-4,800", "max_chars": "28,000", "secciones": "7-9 sections of 500-650 words"}
D20 = {"duracion": "about 18-22 minutes", "palabras": "2,700-3,100", "max_chars": "18,000", "secciones": "5-7 sections of 400-550 words"}

# Voces prediseñadas de ElevenLabs (están en todas las cuentas; si alguna no aparece, elige otra en Ajustes del canal)
V_BRIAN = ("nPczCjzI2devNBz1zQrb", "Brian")       # americano, grave y pausado
V_GEORGE = ("JBFqnCBsd6RMkjVDRZzb", "George")     # británico, cálido, narrador
V_DANIEL = ("onwK4e9ZLuTAKqWW03F9", "Daniel")     # británico, informativo
V_BILL = ("pqHfZKP75CvOlQylNhV4", "Bill")         # americano mayor, documental
V_LILY = ("pFZP5JQG7iQjIQuC4Bku", "Lily")         # británica, cálida
V_ALICE = ("Xb7hH8MSUJpSbSDYk0k2", "Alice")       # británica, clara
V_MATILDA = ("XrExE9yKIg1WjnnlVkGX", "Matilda")   # americana, cálida
V_CALLUM = ("N2lVS1w4EtoT3dr4eOWO", "Callum")     # intenso, ronco
V_ADAM = ("pNInz6obpgDQGcFmaJgB", "Adam")         # americano, grave
V_SARAH = ("EXAVITQu4vr4xnSDxMaL", "Sarah")       # americana, suave
V_ERIC = ("cjVigY5qzO86Huf0OWal", "Eric")         # americano, suave y cercano
V_ROGER = ("CwhRBWXzGAHq8TQ4Fs17", "Roger")       # americano, seguro


def _voz(v: tuple[str, str], estabilidad: float = 0.5) -> dict:
    return {"voice_id": v[0], "voice_nombre": v[1], "estabilidad": estabilidad}


_THUMB_TAIL = ("One single clear subject, large, filling about 60% of the frame, placed on the right side. Strong rim "
               "light so the subject pops. No clutter, no small details, no extra text, no logos, no watermarks, no "
               "recognisable real people. Must still read clearly when shrunk to a small phone thumbnail.")

PRESETS: dict[str, dict] = {
    # ---------------------------------------------------------------- originales
    "espacio": {
        "label": "Espacio y astronomía",
        "nicho": "space and astronomy",
        "descripcion_canal": "calm space documentary channel",
        "color": "#9eccff",
        "voz": _voz(V_BRIAN),
        "estilo": {"acento": "#9eccff", "acento_rotulos": "#f2c46d", "texto": "#f0f4fc", "sombra": "#040712",
                   "fuente_subtitulos": "Avenir Next Demi Bold", "fuente_titulos": "Arial Bold", "fuente_rotulo": "Arial Bold",
                   "fuente_lugar": "Arial Bold", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "estrella",
                   "etalonaje": "neutro", "capa": "estrellas", "transiciones": "suaves", "grano": False},
        "montaje": {"segundos_plano": 6, "proporcion_video": 0.5, "transicion": 0.8, "calidad_crf": 20},
        "fuentes": {"imagenes": ["nasa", "pexels", "pixabay", "local"],
                    "videos": ["local_match", "pexels", "pixabay", "nasa", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "space"},
        "publicacion": {"hashtags": "#shorts #space #astronomy", "categoria": "28", "dia": 3, "hora": "21:00",
                        "miniatura_estilo": ("Style: cinematic, photorealistic space art, ultra sharp, high contrast, deep midnight navy (#0B1026) and black "
                                             "background with a warm gold (#F2C46D) accent light. Calm but awe-inspiring mood. " + _THUMB_TAIL),
                        "miniatura_escala": "a tiny Earth, a spacecraft or a silhouette of a person on a cliff"},
        "gpt": {**D25, "narrador": "one calm voice", "temas_ejemplo": '"Venus", "the moons of Jupiter"',
                "pautas_visuales": ('- Mix terms that return real video ("nebula timelapse", "galaxy rotating", "rocket launch", '
                                    '"earth from space") with precise NASA terms ("Magellan radar Venus", "Hubble M87 jet").'),
                "material_gratis": ("NASA, ESA and Hubble/JWST images, NASA video, and stock footage (starfields, nebula "
                                    "timelapses, rocket launches, Earth from orbit, observatories at night)")},
        "guia": {"rpm": "$8.65 – $16.11", "rpm_detalle": "30-60 min: $8.65 · 60+ min: $16.11", "duracion": "25-35 min",
                 "nombres": ["Beyond the Pale Dot", "Starlight Archive", "The Long Orbit"],
                 "voz": "Grave y pausada (Brian, George).", "musica": "Ambient espacial, pads largos, piano lento. Busca «ambient», «space», «calm» en la Biblioteca de audio.",
                 "por_que": "Visuales gratis y espectaculares (NASA es dominio público) y uno de los RPM más altos en vídeos largos.",
                 "riesgo": ""},
    },
    "historia": {
        "label": "Historia antigua",
        "nicho": "ancient history and lost civilisations",
        "descripcion_canal": "calm documentary channel about ancient history and lost civilisations",
        "color": "#f2c46d",
        "voz": _voz(V_GEORGE),
        "estilo": {"acento": "#f2c46d", "acento_rotulos": "#f2c46d", "acento_suave": "#e2c492", "texto": "#f7f0e4",
                   "sombra": "#0e0a06", "fuente_subtitulos": "Optima Bold", "tamano_subtitulos": 104,
                   "fuente_titulos": "Baskerville SemiBold", "fuente_rotulo": "Optima", "fuente_lugar": "Baskerville Italic",
                   "rotulo": "clasico", "numeros": "romanos", "ornamento": "rombo", "etalonaje": "calido",
                   "capa": "destellos", "transiciones": "variadas", "grano": True},
        "montaje": {"segundos_plano": 7, "proporcion_video": 0.85, "transicion": 0.9, "calidad_crf": 23},
        "fuentes": {"imagenes": ["wikimedia", "met", "pexels", "pixabay", "local"],
                    "videos": ["local_match", "wikimedia", "pexels", "pixabay"],
                    "filtro_moderno": True, "busqueda_relleno": "ancient ruins"},
        "publicacion": {"hashtags": "#shorts #history #ancienthistory", "categoria": "27", "dia": 6, "hora": "20:00",
                        "miniatura_estilo": ("Style: cinematic, photorealistic historical scene, like a still from a high-end documentary, ultra sharp, "
                                             "high contrast, deep shadow and warm dusk light, earthy sepia and umber tones with a warm gold (#F2C46D) accent light. "
                                             "Calm, mysterious mood. Historically plausible architecture, clothing and objects; figures only as distant silhouettes. " + _THUMB_TAIL),
                        "miniatura_escala": "a lone traveller or a camel caravan in silhouette"},
        "gpt": {**D25, "narrador": "a deep, older storyteller voice", "temas_ejemplo": '"the fall of Carthage", "daily life in ancient Ur"',
                "pautas_visuales": ('- Prefer terms that return VIDEO: places that exist today ("Petra Treasury", "Giza pyramids aerial"), '
                                    'elements ("storm clouds timelapse", "fire burning night"), timeless crafts. For artefacts use precise '
                                    'archive terms ("Standard of Ur", "map of ancient Mesopotamia"). Nothing modern.'),
                "pautas_extra": ("- Myths and fringe theories (Atlantis, ancient aliens) are never fact: tell them as beliefs, then show the evidence. "
                                 "Respect every culture. Mention violence briefly, never graphically."),
                "material_gratis": ("Wikimedia Commons (ruins, maps, public-domain paintings), museum objects from The Met, and stock "
                                    "footage of real places and timeless scenes (ruins from a drone, deserts, rivers, oil lamps, crafts)")},
        "guia": {"rpm": "$3.99 – $6.07", "rpm_detalle": "30-60 min: $3.99 · 60+ min: $6.07", "duracion": "25-35 min",
                 "nombres": ["Dust of Empires", "The Old World Stories"],
                 "voz": "Narrador mayor, grave y cálido (George, Bill).", "musica": "Orquestal suave, cuerdas, ambientes étnicos sin percusión fuerte.",
                 "por_que": "RPM medio pero audiencia enorme y fiel; muchísimo material de dominio público.",
                 "riesgo": "Comprueba fechas y nombres: en historia los errores se notan en los comentarios."},
    },
    "general": {
        "label": "Otro tema",
        "nicho": "",
        "descripcion_canal": "calm documentary channel",
        "color": "#8b7cff",
        "voz": _voz(V_GEORGE),
        "estilo": {"acento": "#ffd166", "acento_rotulos": "#ffd166", "texto": "#ffffff", "sombra": "#0b0b12",
                   "fuente_subtitulos": "Avenir Next Bold", "fuente_titulos": "Futura Bold", "fuente_rotulo": "Avenir Next Demi Bold",
                   "fuente_lugar": "Avenir Next Medium", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "ninguno",
                   "etalonaje": "neutro", "capa": "ninguna", "transiciones": "suaves", "grano": False},
        "montaje": {"segundos_plano": 6, "proporcion_video": 0.7, "transicion": 0.8, "calidad_crf": 21},
        "fuentes": {"imagenes": ["pexels", "pixabay", "wikimedia", "local"],
                    "videos": ["local_match", "pexels", "pixabay", "wikimedia", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "landscape"},
        "publicacion": {},
        "gpt": {**D25, "narrador": "one calm voice", "temas_ejemplo": '"<topic one>", "<topic two>"', "pautas_visuales": "",
                "material_gratis": "stock footage and photos from Pexels and Pixabay, and openly licensed images from Wikimedia Commons"},
        "guia": {"rpm": "", "rpm_detalle": "", "duracion": "20-30 min", "nombres": [], "voz": "", "musica": "",
                 "por_que": "Empieza desde cero y ajústalo todo a tu gusto.", "riesgo": ""},
    },

    "tecno": {
        "label": "Tecnología por escenas (Shorts)",
        "nicho": "consumer tech explained in short, visual comparisons: phones, laptops, gadgets, prices and specs",
        "descripcion_canal": "short visual tech explainers and device comparisons",
        "color": "#8b5cf6",
        "voz": _voz(V_ERIC, 0.45),
        "estilo": {"acento": "#ffa630", "acento_rotulos": "#ffa630", "texto": "#ffffff", "sombra": "#180c2c",
                   "fuente_subtitulos": "Avenir Next Heavy", "fuente_titulos": "Avenir Next Heavy", "fuente_rotulo": "Avenir Next Heavy",
                   "fuente_lugar": "Avenir Next Demi Bold", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "ninguno",
                   "etalonaje": "neutro", "capa": "ninguna", "transiciones": "suaves", "grano": False},
        "montaje": {"segundos_plano": 4, "proporcion_video": 0.6, "transicion": 0.3, "calidad_crf": 21, "rotulos_capitulo": False},
        "fuentes": {"imagenes": ["local", "pexels", "pixabay", "wikimedia"], "videos": ["local_match", "pexels", "pixabay"],
                    "filtro_moderno": False, "busqueda_relleno": "smartphone close up"},
        "publicacion": {"hashtags": "#shorts #tech #smartphone", "categoria": "28", "dia": 3, "hora": "18:00"},
        "gpt": {**D25, "duracion": "45-60 seconds", "palabras": "110-160", "max_chars": "1,000", "secciones": "6-9 scenes",
                "plantilla": "tecno", "narrador": "one curious, friendly host with dry humour",
                "temas_ejemplo": '"iPhone SE vs iPhone 11 Pro", "why your battery dies in winter"', "pautas_visuales": "",
                "material_gratis": "animated cards drawn by the app, your own product photos and free Pexels/Pixabay/Wikimedia images"},
        "guia": {"rpm": "$3 – $8 (estimado)", "rpm_detalle": "Tecnología: buen RPM en vídeos largos; en Shorts, sobre todo para llevar público a la tienda o al canal.",
                 "duracion": "45-60 s",
                 "nombres": ["Benno entdeckt Technik", "Tech in 60", "Gadget Duell"],
                 "voz": "Masculina adulta, cercana y curiosa (Eric, Roger) o Piper en alemán si no quieres gastar.",
                 "musica": "Electrónica suave y con ritmo. Busca «tech», «corporate», «future bass» en la Biblioteca de audio.",
                 "por_que": "Formato «Por escenas»: pegas el guion y sale un Short con gráficos animados (comparativas, precios, listas, datos) que puedes retocar escena a escena.",
                 "riesgo": "Datos verificados y fotos con licencia: nada de imágenes de marcas sin permiso ni precios inventados."},
    },

    "monigotes": {
        "label": "Monigotes: ¿y si...? con dinero",
        "nicho": "personal finance and money 'what if' scenarios explained with stick figures",
        "descripcion_canal": "animated stick figure channel about money 'what if' scenarios",
        "color": "#ff9f43",
        "voz": _voz(V_ERIC, 0.45),
        "estilo": {"acento": "#ff9f43", "acento_rotulos": "#ff9f43", "texto": "#ffffff", "sombra": "#18181c",
                   "fuente_subtitulos": "Avenir Next Heavy", "fuente_titulos": "Arial Black", "fuente_rotulo": "Avenir Next Heavy",
                   "fuente_lugar": "Avenir Next Demi Bold", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "ninguno",
                   "etalonaje": "plano", "capa": "ninguna", "transiciones": "suaves", "grano": True, "monigotes": True, "monigote_estilo": "cine"},
        "montaje": {"segundos_plano": 5, "proporcion_video": 1.0, "transicion": 0.25, "calidad_crf": 21, "rotulos_capitulo": False},
        "fuentes": {"imagenes": ["local"], "videos": ["monigote"], "filtro_moderno": False, "busqueda_relleno": "stand, coin"},
        "publicacion": {"hashtags": "#shorts #money #whatif #personalfinance", "categoria": "27", "dia": 4, "hora": "18:00",
                        "miniatura_estilo": ("Style: cinematic 2D animation still with a moody low-poly 3D feel: a character with a big round solid black head, simple white eyes and smile, wearing a rust-orange jacket and dark trousers, soft rim light, dramatic warm and purple dusk lighting, slightly blurred detailed background (street, room or office), one huge bright object (money, a house, a chart) in gold and green. Funny, emotional, instantly readable. " + _THUMB_TAIL),
                        "miniatura_escala": "the stick figure next to a giant pile of money or a huge arrow"},
        "gpt": {"duracion": "about 9-12 minutes", "palabras": "1,400-1,800", "max_chars": "11,000",
                "secciones": "6-8 sections of 180-260 words", "plantilla": "monigotes",
                "narrador": "an upbeat, friendly American voice", "temas_ejemplo": '"what if you invested 100 dollars a month for 40 years", "what if you won the lottery"',
                "pautas_visuales": "",
                "pautas_extra": ("- Use real, current numbers and say the country and the assumptions. Never recommend a specific stock, coin, "
                                 "app or product, and never promise returns."),
                "ideas_extra": "Think in series: salaries (what if you earned 30k, 100k, 1 million a year), ages, countries, decades.",
                "material_gratis": "stick figure scenes drawn by the app"},
        "guia": {"rpm": "$9 – $18 (estimado)", "rpm_detalle": "Finanzas personales, 8-15 min. Estimación: varía mucho según el país de la audiencia.",
                 "duracion": "9-12 min",
                 "nombres": ["Stick Wealth", "What If Wallet", "Pocket What If"],
                 "voz": "Masculina cercana y con energía (Eric, Roger) o Kokoro am_michael si no quieres gastar.",
                 "musica": "Lo-fi o ukelele alegre de fondo, bajito. Busca «upbeat», «quirky», «lofi» en la Biblioteca de audio.",
                 "por_que": "El formato «¿y si...?» engancha mucho y el tema dinero atrae a anunciantes que pagan bien. Las escenas las dibuja la app: cero coste en material.",
                 "riesgo": "Es educación, no consejo financiero: sin recomendar acciones ni criptos. YouTube penaliza lo repetitivo: cada guion tiene que ser distinto."},
    },

    "pixel": {
        "label": "Pixel RPG: el dinero como una mazmorra",
        "nicho": "personal finance and money explained as a retro pixel-art RPG adventure (inflation is the final boss, savings are your inventory, every money mistake is a dungeon level)",
        "descripcion_canal": "retro pixel-art RPG channel about money, saving and investing",
        "color": "#f6b634",
        "voz": _voz(V_ROGER, 0.45),
        "estilo": {"acento": "#f6b634", "acento_rotulos": "#f6b634", "texto": "#faf6ec", "sombra": "#0e0a16",
                   "fuente_subtitulos": "Pixel Quest", "fuente_titulos": "Pixel Quest", "fuente_rotulo": "Pixel Quest",
                   "fuente_lugar": "Pixel Quest", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "ninguno",
                   "etalonaje": "plano", "capa": "ninguna", "transiciones": "suaves", "grano": False, "pixel": True},
        "montaje": {"segundos_plano": 5, "proporcion_video": 1.0, "transicion": 0.2, "calidad_crf": 20, "rotulos_capitulo": True},
        "fuentes": {"imagenes": ["local"], "videos": ["pixel"], "filtro_moderno": False, "busqueda_relleno": "stand, coin"},
        "publicacion": {"hashtags": "#shorts #money #personalfinance #pixelart", "categoria": "27", "dia": 3, "hora": "18:00",
                        "miniatura_estilo": ("Style: authentic 16-bit retro pixel art, crisp hard-edged square pixels, no anti-aliasing, limited "
                                             "palette of deep purple and midnight blue shadows with warm torch-orange and coin-gold highlights. "
                                             "A small chibi adventurer hero in a tunic and cape inside a dark dungeon or throne room lit by wall "
                                             "torches, dithered light glow, a huge glowing pixel object (treasure chest, gold pile, red dragon, "
                                             "broken piggy bank) on the right. Looks like a screenshot of a classic RPG. " + _THUMB_TAIL),
                        "miniatura_escala": "the tiny pixel hero next to a giant treasure chest or a huge red dragon"},
        "gpt": {"duracion": "about 9-12 minutes", "palabras": "1,400-1,800", "max_chars": "11,000",
                "secciones": "6-8 levels of 180-260 words", "plantilla": "pixel",
                "narrador": "a warm, playful American storyteller voice, like a game narrator", "temas_ejemplo": '"why your savings lose to inflation", "the 5 money traps that keep you poor"',
                "pautas_visuales": "",
                "pautas_extra": ("- Use real, current numbers and say the country and the assumptions. Never recommend a specific stock, coin, "
                                 "app or product, and never promise returns."),
                "ideas_extra": "Think in campaigns: a series is a world (World 1: Debt Dungeon, World 2: Budget Forest, World 3: Investing Castle).",
                "material_gratis": "pixel-art RPG scenes drawn by the app"},
        "guia": {"rpm": "$9 – $18 (estimado)", "rpm_detalle": "Finanzas personales, 8-15 min. Estimación: varía mucho según el país de la audiencia.",
                 "duracion": "9-12 min",
                 "nombres": ["Gold Quest", "Coin Dungeon", "Level Up Money"],
                 "voz": "Masculina cálida y con chispa, de narrador de videojuego (Roger, Eric) o Kokoro am_michael si no quieres gastar.",
                 "musica": "Chiptune o 8-bit suave de fondo, bajito. Busca «8 bit», «chiptune», «retro game» en la Biblioteca de audio.",
                 "por_que": "Finanzas personales (anunciantes que pagan bien) con una estética que destaca en el feed y engancha a un público joven. Las escenas las dibuja la app: cero coste en material.",
                 "riesgo": "Es educación, no consejo financiero: sin recomendar acciones ni criptos. Que la metáfora del juego no tape el contenido: cada nivel enseña algo concreto."},
    },

    "lucky": {
        "label": "Lucky Stick: supervivencia y suspense con un monigote",
        "nicho": "animated survival and suspense stories starring Lucky, the unluckiest stick figure alive, told in first person with dark humour",
        "descripcion_canal": "animated stick figure survival and suspense series with a recurring character",
        "color": "#f5c542",
        "voz": _voz(V_ROGER, 0.4),
        "estilo": {"acento": "#f5c542", "acento_rotulos": "#f5c542", "texto": "#ffffff", "sombra": "#141a2e",
                   "fuente_subtitulos": "Avenir Next Heavy", "fuente_titulos": "Luckiest Guy", "fuente_rotulo": "Luckiest Guy",
                   "fuente_lugar": "Avenir Next Demi Bold", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "ninguno",
                   "etalonaje": "plano", "capa": "ninguna", "transiciones": "suaves", "grano": True, "monigotes": True,
                   "monigote_estilo": "cine-negro", "personaje": "lucky", "ambiente": "suspense"},
        "montaje": {"segundos_plano": 5, "proporcion_video": 1.0, "transicion": 0.25, "calidad_crf": 21, "rotulos_capitulo": False},
        "fuentes": {"imagenes": ["local"], "videos": ["monigote"], "filtro_moderno": False, "busqueda_relleno": "stand, door"},
        "publicacion": {"hashtags": "#shorts #animation #survival #stickman", "categoria": "24", "dia": 5, "hora": "18:00",
                        "miniatura_estilo": ("Style: cinematic 2D animation still, flat vector with soft volume: a stick figure with a perfectly round solid black head, "
                                             "big white oval eyes, a small white band-aid on his forehead and a mustard-yellow hoodie, looking terrified or nervously "
                                             "grinning. Dark night scene in midnight blue (#141A2E) and teal, a flashlight beam or one warm light source, one clear "
                                             "threat or danger (glowing eyes in the dark, a zombie silhouette, a locked door, rising water). Suspenseful but fun, never gory. " + _THUMB_TAIL),
                        "miniatura_escala": "Lucky small in the corner, the danger huge and close"},
        "gpt": {"duracion": "about 15-20 minutes", "palabras": "2,200-2,800", "max_chars": "17,000",
                "secciones": "6-8 sections of 300-420 words", "plantilla": "lucky",
                "narrador": "Lucky himself: a young, slightly anxious, funny American voice telling his own story",
                "temas_ejemplo": '"30 days locked inside a mall", "the night shift at a hotel has 7 rules"',
                "pautas_visuales": "",
                "pautas_extra": "",
                "ideas_extra": "Think in seasons: one place per arc (Mall Week, Island Month, Hotel Rules) and recurring running jokes (the band-aid, his catchphrase).",
                "material_gratis": "stick figure scenes drawn by the app"},
        "guia": {"rpm": "$2 – $6 (estimado)", "rpm_detalle": "Entretenimiento y animación, 15-20 min. Más bajo que finanzas, pero con mucho más volumen posible.",
                 "duracion": "15-20 min",
                 "nombres": ["Lucky Stick", "Bad Night Stick", "Stick vs The World"],
                 "voz": "Masculina joven, nerviosa y con gracia (Roger, Eric, Callum) o Kokoro am_michael si no quieres gastar.",
                 "musica": "Ambiente de suspense suave y algo de humor. Busca «suspense», «tension», «mystery» en la Biblioteca de audio.",
                 "por_que": "Las historias de supervivencia y «reglas» con monigotes están dando millones de vistas. Un personaje fijo con humor te separa de los cientos de canales clon.",
                 "riesgo": "Suspense, nunca gore ni sufrimiento real: YouTube no monetiza lo angustioso. Historias originales: nada de copiar películas o creepypastas."},
    },

    # ---------------------------------------------------------------- nichos nuevos (ordenados por RPM)
    "noir": {
        "label": "Filosofía en óleo (estilo IntraNoir)",
        "nicho": "philosophy and psychology for self-mastery, told through the lives of history's great minds and classical oil paintings",
        "descripcion_canal": "dark, calm channel about philosophy and self-mastery, illustrated with classical paintings",
        "color": "#c9a46a",
        "voz": _voz(V_BRIAN, 0.55),
        "estilo": {"acento": "#d9b77a", "acento_rotulos": "#d9b77a", "acento_suave": "#c8b48e", "texto": "#f4efe6",
                   "sombra": "#080605", "fuente_subtitulos": "Optima Bold", "fuente_titulos": "Big Caslon",
                   "fuente_rotulo": "Optima", "fuente_lugar": "Optima Italic", "rotulo": "clasico", "numeros": "romanos",
                   "ornamento": "rombo", "etalonaje": "calido", "capa": "ninguna", "transiciones": "suaves", "grano": True},
        "montaje": {"segundos_plano": 6.5, "proporcion_video": 0.1, "transicion": 1.0, "calidad_crf": 22},
        "fuentes": {"imagenes": ["met", "wikimedia", "local", "pixabay"], "videos": ["local_match", "wikimedia", "pexels"],
                    "filtro_moderno": True, "busqueda_relleno": "oil painting man alone"},
        "publicacion": {"hashtags": "#shorts #philosophy #selfimprovement #wisdom #stoicism", "categoria": "27", "dia": 2,
                        "hora": "14:00", "hora_shorts": "18:00",
                        "miniatura_estilo": ("Style: a classical 19th-century oil painting (academic realism or Romanticism), visible brushwork and "
                                             "old varnish, deep chiaroscuro, near-black background, warm candle or dusk light, muted ochre, umber and "
                                             "deep red. A solitary man in period clothing, serious and contemplative. Looks like a real museum "
                                             "painting, never a photo or 3D render. " + _THUMB_TAIL),
                        "miniatura_escala": "a lone figure on a cliff, in a doorway or at a candlelit desk"},
        "gpt": {"duracion": "about 8-10 minutes", "palabras": "1,250-1,450", "max_chars": "9,000",
                "secciones": "8-12 short chapters of 100-200 words", "plantilla": "noir",
                "narrador": "a deep, calm, grave male voice", "temas_ejemplo": '"the man who can be alone", "how to stop seeking approval"',
                "pautas_visuales": "",
                "material_gratis": ("public-domain oil paintings, engravings and drawings from The Met and Wikimedia Commons "
                                    "(portraits of philosophers, Romantic landscapes, candlelit interiors, genre scenes)")},
        "guia": {"rpm": "$6 – $10", "rpm_detalle": "8-12 min, audiencia EE. UU./Reino Unido · estimación de nicho autoayuda/filosofía",
                 "duracion": "8-10 min, uno al día",
                 "nombres": ["Mind in Oil", "Vesper Philosophy", "The Inner Gallery", "Ink & Umbra"],
                 "voz": "Masculina grave y lenta (Brian, Adam) o una de tu biblioteca de ElevenLabs (Cornelius, Grant).",
                 "musica": "Piano oscuro y lento, chelo, drones graves. Nada épico ni con percusión.",
                 "por_que": "Formato corto (≈1.400 palabras, poco gasto de voz) que permite subir a diario; imágenes gratis y bonitas de dominio público.",
                 "riesgo": "Nicho lleno de citas falsas y clones con IA: cita fuentes reales en la descripción y cuenta historias concretas."},
    },
    "jardineria": {
        "label": "Jardinería y huerto",
        "nicho": "gardening, growing food and the quiet life of plants",
        "descripcion_canal": "calm gardening documentary channel",
        "color": "#7bc47f",
        "voz": _voz(V_LILY, 0.55),
        "estilo": {"acento": "#c9e66b", "acento_rotulos": "#c9e66b", "texto": "#fbfbf3", "sombra": "#0d140c",
                   "fuente_subtitulos": "Gill Sans SemiBold", "fuente_titulos": "Cochin", "fuente_rotulo": "Gill Sans",
                   "fuente_lugar": "Cochin Italic", "rotulo": "clasico", "numeros": "arabigos", "ornamento": "rombo",
                   "etalonaje": "calido", "capa": "destellos", "transiciones": "suaves", "grano": False},
        "montaje": {"segundos_plano": 6.5, "proporcion_video": 0.85, "transicion": 0.9, "calidad_crf": 21, "destellos": 0.2},
        "fuentes": {"imagenes": ["pexels", "pixabay", "wikimedia", "local"], "videos": ["local_match", "pexels", "pixabay", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "garden plants close up"},
        "publicacion": {"hashtags": "#shorts #gardening #garden #growyourown", "categoria": "26", "dia": 5, "hora": "16:00", "hora_shorts": "15:00",
                        "miniatura_estilo": ("Style: photorealistic, soft golden-hour garden light, rich greens and warm earth tones, shallow depth of field, "
                                             "dew and texture, cosy and abundant mood. " + _THUMB_TAIL),
                        "miniatura_escala": "a gardener's hand or a small watering can"},
        "gpt": {**D32, "narrador": "a warm, gentle British voice", "temas_ejemplo": '"why tomatoes split", "a year in a forgotten walled garden"',
                "pautas_visuales": ('- Garden footage is abundant: "seedling timelapse", "tomato plant close up", "hands soil planting", '
                                    '"bee on flower slow motion", "rain on leaves", "vegetable garden aerial". Botanical illustrations for history.'),
                "pautas_extra": ("- Give real, practical value inside the story: what to do, when, and why, tied to seasons. Mention that climate zones differ. "
                                 "Never present a plant as medicine or claim health cures. Name plants with common and Latin names once."),
                "ideas_extra": "Mix seasonal how-to stories, plant biographies, garden history, famous gardens and pest mysteries. Publish seasonal topics 2-3 weeks before the season.",
                "material_gratis": "stock footage of gardens, plants, soil, insects and timelapses (Pexels, Pixabay) and public-domain botanical illustrations (Wikimedia Commons)"},
        "guia": {"rpm": "$11.86", "rpm_detalle": "15-30 min: $8.43 · 30-60 min: $11.86 (el más alto de la tabla en 30-60)", "duracion": "30-35 min",
                 "nombres": ["The Slow Garden", "Roots & Seasons", "The Quiet Allotment", "Green Hours"],
                 "voz": "Femenina británica cálida (Lily, Alice) o masculina suave (George).",
                 "musica": "Acústica, piano y guitarra suave, ambiente de pájaros. Busca «acoustic», «calm», «nature».",
                 "por_que": "El RPM más alto en 30-60 min: anunciantes de jardín y hogar pagan bien. Vídeo de stock abundante y bonito.",
                 "riesgo": "Muy estacional: planifica temas por temporada. Nada de remedios medicinales con plantas."},
    },
    "nostalgia": {
        "label": "Nostalgia (décadas pasadas)",
        "nicho": "nostalgia: everyday life, inventions and pop culture of past decades (1950s-1990s)",
        "descripcion_canal": "nostalgic documentary channel about everyday life in past decades",
        "color": "#ff9f6b",
        "voz": _voz(V_BILL, 0.55),
        "estilo": {"acento": "#ffb36b", "acento_rotulos": "#ffb36b", "texto": "#fff6ea", "sombra": "#1a0f08",
                   "fuente_subtitulos": "Futura Bold", "fuente_titulos": "Rockwell Bold", "fuente_rotulo": "Futura Medium",
                   "fuente_lugar": "Futura Medium", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "ninguno",
                   "etalonaje": "calido", "capa": "destellos", "transiciones": "variadas", "grano": True},
        "montaje": {"segundos_plano": 5.5, "proporcion_video": 0.6, "transicion": 0.8, "calidad_crf": 22, "destellos": 0.3},
        "fuentes": {"imagenes": ["wikimedia", "pexels", "pixabay", "local"], "videos": ["local_match", "wikimedia", "pexels", "pixabay", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "vintage retro"},
        "publicacion": {"hashtags": "#shorts #nostalgia #retro #vintage", "categoria": "24", "dia": 2, "hora": "20:00",
                        "miniatura_estilo": ("Style: warm faded film photograph look, Kodachrome colours, slight grain, soft vignette, sunny suburban "
                                             "nostalgia, objects from the era (radios, cars, diners, TVs) rendered generically without brand logos. " + _THUMB_TAIL),
                        "miniatura_escala": "a child on a bicycle or a family car of the era"},
        "gpt": {**D32, "narrador": "a warm, older American storyteller voice", "temas_ejemplo": '"a Saturday morning in 1985", "why every home had a rotary phone"',
                "pautas_visuales": ('- Use "vintage", "retro" and the decade in searches: "1950s diner", "vintage television", "retro kitchen", '
                                    '"old film camera", "1980s street". Public-domain archive photos for history (Wikimedia). No brand logos or film clips.'),
                "pautas_extra": ("- Speak to the listener's memories: \"you might remember...\". Ground every detail in facts (prices, dates, how things worked). "
                                 "Never use copyrighted songs, TV clips or brand mascots; describe them in words instead."),
                "ideas_extra": "Mix 'a day in the life' episodes, forgotten inventions, how ordinary things worked, and comparisons then vs now.",
                "material_gratis": "public-domain archive photos (Wikimedia Commons, Library of Congress via Commons) and retro-styled stock footage (Pexels, Pixabay)"},
        "guia": {"rpm": "$8.89 – $10.25", "rpm_detalle": "15-30 min: $8.89 · 30-60 min: $10.25", "duracion": "30-35 min",
                 "nombres": ["Rewind Lane", "Back Then", "The Rotary Years", "Saturday Morning Stories"],
                 "voz": "Americano mayor y cálido (Bill) o británico narrador (George).",
                 "musica": "Jazz suave, lo-fi retro, piano de los 50-60 (sin canciones conocidas).",
                 "por_que": "Audiencia mayor (más valiosa para anunciantes), muy fiel y que ve vídeos enteros.",
                 "riesgo": "No uses clips de TV, anuncios ni canciones de la época: son material con copyright. Describe, no muestres."},
    },
    "prepping": {
        "label": "Supervivencia y autosuficiencia",
        "nicho": "preparedness, self-reliance and off-grid living",
        "descripcion_canal": "calm documentary channel about preparedness and self-reliance",
        "color": "#a3b36b",
        "voz": _voz(V_ROGER, 0.55),
        "estilo": {"acento": "#d6c26b", "acento_rotulos": "#d6c26b", "texto": "#f4f2ea", "sombra": "#0f110a",
                   "fuente_subtitulos": "DIN Condensed Bold", "tamano_subtitulos": 112, "fuente_titulos": "Futura Condensed ExtraBold",
                   "fuente_rotulo": "DIN Condensed Bold", "fuente_lugar": "Futura Medium", "rotulo": "moderno", "numeros": "arabigos",
                   "ornamento": "ninguno", "etalonaje": "frio", "capa": "ninguna", "transiciones": "suaves", "grano": True},
        "montaje": {"segundos_plano": 6, "proporcion_video": 0.85, "transicion": 0.7, "calidad_crf": 22},
        "fuentes": {"imagenes": ["pexels", "pixabay", "wikimedia", "local"], "videos": ["local_match", "pexels", "pixabay", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "forest cabin"},
        "publicacion": {"hashtags": "#shorts #prepping #offgrid #selfreliance", "categoria": "26", "dia": 1, "hora": "19:00",
                        "miniatura_estilo": ("Style: photorealistic, moody overcast light, muted olive and slate tones, rugged outdoor texture, sense of calm readiness "
                                             "(cabin, pantry shelves, campfire, storm on the horizon). " + _THUMB_TAIL),
                        "miniatura_escala": "a lone cabin or a person in silhouette with a backpack"},
        "gpt": {**D32, "narrador": "a calm, confident American voice", "temas_ejemplo": '"how long a city lasts without power", "the 1977 blackout pantry lessons"',
                "pautas_visuales": ('- "storm clouds timelapse", "cabin in forest snow", "pantry shelves jars", "campfire night", "water filter stream", '
                                    '"empty highway", "candle in dark room". Keep it calm, never violent.'),
                "pautas_extra": ("- Calm and practical, never fear-mongering, political or conspiratorial. Base scenarios on real past events (blackouts, storms, "
                                 "shortages) and official guidance. No weapons tutorials, no medical treatment instructions: point to official sources."),
                "ideas_extra": "Mix real historical emergencies told as stories, practical self-reliance skills, and 'what would happen if' scenarios grounded in evidence.",
                "material_gratis": "stock footage of nature, weather, cabins, campfires, pantries and outdoor skills (Pexels, Pixabay)"},
        "guia": {"rpm": "$8.39 – $9.50", "rpm_detalle": "15-30 min: $8.39 · 30-60 min: $9.50", "duracion": "30-35 min",
                 "nombres": ["Ready Hollow", "The Quiet Prepper", "Off the Grid Hours", "Steady Ground"],
                 "voz": "Masculina segura y tranquila (Roger, Brian).",
                 "musica": "Ambiente oscuro suave, guitarra ambient, drones graves. Nada épico.",
                 "por_que": "RPM alto y audiencia adulta con poder de compra (equipamiento, outdoor).",
                 "riesgo": "Evita el alarmismo y la política: YouTube limita los anuncios en contenido que da miedo o desinforma."},
    },
    "paranormal": {
        "label": "Paranormal y misterios",
        "nicho": "unexplained mysteries, folklore and paranormal accounts",
        "descripcion_canal": "atmospheric documentary channel about unexplained mysteries and folklore",
        "color": "#8f7cff",
        "voz": _voz(V_CALLUM, 0.45),
        "estilo": {"acento": "#b9a8ff", "acento_rotulos": "#b9a8ff", "texto": "#eeeaf7", "sombra": "#07060d",
                   "fuente_subtitulos": "Optima Bold", "fuente_titulos": "Hoefler Text Black", "fuente_rotulo": "Copperplate",
                   "fuente_lugar": "Hoefler Text", "rotulo": "clasico", "numeros": "romanos", "ornamento": "rombo",
                   "etalonaje": "frio", "capa": "ninguna", "transiciones": "suaves", "grano": True},
        "montaje": {"segundos_plano": 7, "proporcion_video": 0.8, "transicion": 1.1, "calidad_crf": 22},
        "fuentes": {"imagenes": ["wikimedia", "pexels", "pixabay", "local"], "videos": ["local_match", "pexels", "pixabay", "wikimedia", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "foggy forest night"},
        "publicacion": {"hashtags": "#shorts #mystery #unexplained #folklore", "categoria": "24", "dia": 4, "hora": "22:00", "hora_shorts": "21:00",
                        "miniatura_estilo": ("Style: cinematic, photorealistic night scene, cold blue and violet moonlight, fog, a single warm light source, "
                                             "eerie but not gory, sense of something just out of sight. " + _THUMB_TAIL),
                        "miniatura_escala": "a lone figure with a flashlight or an old house in the distance"},
        "gpt": {**D32, "narrador": "a low, intimate, slightly husky voice", "temas_ejemplo": '"the Dyatlov Pass incident", "the lights of Hessdalen"',
                "pautas_visuales": ('- Atmosphere first: "foggy forest night", "abandoned house interior", "candle flicker dark", "full moon clouds", '
                                    '"old forest path", "lighthouse storm". Archive photos and old engravings for historic cases. No gore.'),
                "pautas_extra": ("- Treat cases as accounts and investigations, never as proven fact: say what witnesses reported, what investigators found, "
                                 "and the most likely explanations, then leave the open question. Respect real victims and families. No gore, no graphic detail."),
                "ideas_extra": "Mix famous cases, regional folklore, strange places, and cases that were later solved. Each idea needs real documents or reports behind it.",
                "material_gratis": "atmospheric stock footage (fog, forests, abandoned places, night skies) and public-domain archive photos and engravings (Wikimedia Commons)"},
        "guia": {"rpm": "$8.98 – $9.60", "rpm_detalle": "30-60 min: $8.98 · 60+ min: $9.60", "duracion": "30-35 min (60+ si tu plan de ElevenLabs lo permite)",
                 "nombres": ["Hollow Signals", "The Unlit Road", "Quiet Hauntings", "Files of the Unexplained"],
                 "voz": "Grave e íntima (Callum, Adam). Estabilidad algo baja para más expresividad.",
                 "musica": "Dark ambient, drones, piano grave espaciado. Busca «dark», «suspense», «ambient».",
                 "por_que": "Muy alto tiempo de visualización (la gente lo escucha de noche) y buen RPM en vídeos largos.",
                 "riesgo": "Presenta los casos como relatos e investigaciones, no como hechos. Cuidado con víctimas reales."},
    },
    "terror": {
        "label": "Relatos de terror (ficción original)",
        "nicho": "original horror and suspense fiction, told as narrated short stories",
        "descripcion_canal": "atmospheric channel of original narrated horror stories",
        "color": "#ff6b7a",
        "voz": _voz(V_CALLUM, 0.4),
        "estilo": {"acento": "#ff6b6b", "acento_rotulos": "#d9d2c5", "texto": "#f2efe9", "sombra": "#070505",
                   "fuente_subtitulos": "Optima Bold", "fuente_titulos": "Didot Bold", "fuente_rotulo": "Copperplate Light",
                   "fuente_lugar": "Didot", "rotulo": "clasico", "numeros": "romanos", "ornamento": "ninguno",
                   "etalonaje": "frio", "capa": "ninguna", "transiciones": "suaves", "grano": True},
        "montaje": {"segundos_plano": 7.5, "proporcion_video": 0.8, "transicion": 1.2, "calidad_crf": 22, "volumen_musica": 0.12},
        "fuentes": {"imagenes": ["pexels", "pixabay", "wikimedia", "local"], "videos": ["local_match", "pexels", "pixabay", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "dark hallway"},
        "publicacion": {"hashtags": "#shorts #horrorstory #scarystories #creepy", "categoria": "24", "dia": 5, "hora": "22:00", "hora_shorts": "21:00",
                        "miniatura_estilo": ("Style: cinematic, photorealistic, deep black shadows, one cold light source, desaturated with a single red accent, "
                                             "unsettling empty space, suspense not gore. " + _THUMB_TAIL),
                        "miniatura_escala": "a door left ajar or a lone streetlight"},
        "gpt": {**D32, "narrador": "a low, intimate storyteller voice", "temas_ejemplo": '"the night shift at the lighthouse", "a cabin that is warmer at night"',
                "pautas_visuales": ('- Mood shots that follow the scene: "dark hallway", "flickering light bulb", "rain on window night", "empty road fog", '
                                    '"forest at night", "old staircase". Never gore, never real crime scenes.'),
                "pautas_extra": ("- Write ORIGINAL fiction only (never retell Reddit posts, creepypastas or published stories). First line: this is a work of fiction. "
                                 "Suspense over shock: dread, small wrong details, a twist that lands. No gore, no sexual content, no real people or places presented as real events."),
                "ideas_extra": "Propose original premises with a strong hook and setting (a job, a place, a rule that must not be broken). Mix long single stories and anthologies of 3 short ones.",
                "material_gratis": "atmospheric stock footage (dark interiors, fog, night roads, forests, storms) from Pexels and Pixabay"},
        "guia": {"rpm": "$7.59 – $11.48", "rpm_detalle": "30-60 min: $7.59 · 60+ min: $11.48", "duracion": "30-35 min (antologías de 60 min rinden aún más)",
                 "nombres": ["Low Light Tales", "After the Lamps Go Out", "The Night Shift Stories", "Hush Hollow"],
                 "voz": "Grave, íntima, con estabilidad baja (Callum, Adam).",
                 "musica": "Dark ambient, drones, sonidos de lluvia y viento. Volumen algo más alto que en otros nichos.",
                 "por_que": "60+ min con RPM de $11.48 y la gente lo pone de fondo durante horas.",
                 "riesgo": "Solo ficción original: las historias de Reddit o creepypastas leídas son contenido reutilizado y no se monetizan."},
    },
    "realeza": {
        "label": "Realeza y monarquías",
        "nicho": "royal history: kings, queens, palaces and court life through the centuries",
        "descripcion_canal": "elegant documentary channel about royal history and court life",
        "color": "#c9a0ff",
        "voz": _voz(V_ALICE, 0.55),
        "estilo": {"acento": "#e3c77a", "acento_rotulos": "#e3c77a", "acento_suave": "#d8c39a", "texto": "#fbf7ef", "sombra": "#120c16",
                   "fuente_subtitulos": "Optima Bold", "fuente_titulos": "Didot Bold", "fuente_rotulo": "Copperplate",
                   "fuente_lugar": "Baskerville Italic", "rotulo": "clasico", "numeros": "romanos", "ornamento": "rombo",
                   "etalonaje": "calido", "capa": "destellos", "transiciones": "suaves", "grano": False},
        "montaje": {"segundos_plano": 7, "proporcion_video": 0.55, "transicion": 0.9, "calidad_crf": 21, "destellos": 0.25},
        "fuentes": {"imagenes": ["wikimedia", "met", "pexels", "pixabay", "local"], "videos": ["local_match", "wikimedia", "pexels", "pixabay"],
                    "filtro_moderno": True, "busqueda_relleno": "palace interior"},
        "publicacion": {"hashtags": "#shorts #royalhistory #history #royals", "categoria": "27", "dia": 0, "hora": "20:00",
                        "miniatura_estilo": ("Style: painterly yet photorealistic, like an old master portrait brought to life, candlelit palace interior, "
                                             "deep plum and gold tones, rich fabrics and jewels, regal and intimate mood. " + _THUMB_TAIL),
                        "miniatura_escala": "a palace corridor or a throne in the distance"},
        "gpt": {**D32, "narrador": "an elegant, clear British voice", "temas_ejemplo": '"the last night of Marie Antoinette at Versailles", "Henry VIII\'s six wives as one story"',
                "pautas_visuales": ('- Public-domain portraits and paintings by name ("portrait of Elizabeth I", "Versailles Hall of Mirrors painting"), '
                                    'palaces that exist today ("Versailles aerial", "Hampton Court Palace"), and details ("candle chandelier", "crown jewels illustration").'),
                "pautas_extra": ("- Focus on historical royals (before about 1950). For living royals only cite documented public facts, no gossip, rumours "
                                 "or claims about health and private life. Show the people behind the crowns: servants, courtiers, children."),
                "ideas_extra": "Mix dramatic reigns, palace daily life, royal mysteries, forgotten royals and how court rituals worked.",
                "material_gratis": "public-domain royal portraits and paintings (Wikimedia Commons, The Met), and stock footage of palaces, castles and gardens"},
        "guia": {"rpm": "$6.77 – $12.28", "rpm_detalle": "30-60 min: $6.77 · 60+ min: $12.28 (de los más altos en 60+)", "duracion": "30-35 min (o 60+ en compilaciones)",
                 "nombres": ["Crowns & Candlelight", "The Royal Archive", "Behind the Throne", "Gilded Courts"],
                 "voz": "Femenina británica elegante (Alice, Lily) o masculina británica (George, Daniel).",
                 "musica": "Barroco y clásico suave (clave, cuerdas, música de cámara de dominio público).",
                 "por_que": "60+ min con RPM de $12.28 y audiencia mayor y fiel. Toneladas de retratos de dominio público.",
                 "riesgo": "Evita la realeza actual y los cotilleos: más riesgo de quejas, de desinformación y de fotos con copyright."},
    },
    "estoicismo": {
        "label": "Estoicismo y filosofía",
        "nicho": "Stoic philosophy and timeless wisdom applied to modern life",
        "descripcion_canal": "calm channel about Stoic philosophy and timeless wisdom",
        "color": "#d8d1c4",
        "voz": _voz(V_DANIEL, 0.6),
        "estilo": {"acento": "#e0c48a", "acento_rotulos": "#e0c48a", "texto": "#f5f3ee", "sombra": "#0c0b0a",
                   "fuente_subtitulos": "Optima Bold", "fuente_titulos": "Big Caslon", "fuente_rotulo": "Optima",
                   "fuente_lugar": "Optima Italic", "rotulo": "clasico", "numeros": "romanos", "ornamento": "rombo",
                   "etalonaje": "neutro", "capa": "ninguna", "transiciones": "suaves", "grano": True},
        "montaje": {"segundos_plano": 7.5, "proporcion_video": 0.6, "transicion": 1.0, "calidad_crf": 22},
        "fuentes": {"imagenes": ["met", "wikimedia", "pexels", "pixabay", "local"], "videos": ["local_match", "pexels", "pixabay", "wikimedia"],
                    "filtro_moderno": False, "busqueda_relleno": "marble statue"},
        "publicacion": {"hashtags": "#shorts #stoicism #philosophy #wisdom", "categoria": "27", "dia": 0, "hora": "07:00", "hora_shorts": "08:00",
                        "miniatura_estilo": ("Style: classical marble bust or statue in dramatic chiaroscuro, black background, warm side light, "
                                             "sculpted texture, serene and powerful mood. " + _THUMB_TAIL),
                        "miniatura_escala": "a small human figure at the foot of a huge statue"},
        "gpt": {**D32, "narrador": "a calm, measured British voice", "temas_ejemplo": '"Marcus Aurelius on a sleepless night at the frontier", "how Seneca handled losing everything"',
                "pautas_visuales": ('- Classical art by name ("bust of Marcus Aurelius", "Seneca statue", "Roman forum ruins"), marble textures, '
                                    'and calm life scenes ("man walking alone at dawn", "mountain lake mist", "ocean waves slow motion", "candle desk writing").'),
                "pautas_extra": ("- Tell the lives of the philosophers as stories and turn each idea into one clear practice for today. Quote only real, "
                                 "attributed lines (Meditations, Letters, Discourses) and say which book. No fake quotes, no hustle-culture clichés."),
                "ideas_extra": "Mix philosopher biographies, one idea explained through history, and 'how a Stoic would face X' episodes.",
                "material_gratis": "public-domain classical sculpture and paintings (The Met, Wikimedia Commons) and calm nature and city stock footage (Pexels, Pixabay)"},
        "guia": {"rpm": "$7.01 – $8.95", "rpm_detalle": "15-30 min: $7.01 · 30-60 min: $8.95", "duracion": "25-35 min",
                 "nombres": ["The Quiet Stoic", "Marble & Morning", "Inner Citadel", "Letters from the Porch"],
                 "voz": "Masculina británica pausada (Daniel, George).",
                 "musica": "Piano mínimo, cuerdas lentas, ambient. Sin percusión.",
                 "por_que": "Buen RPM, audiencia joven-adulta muy fiel y temas que no caducan.",
                 "riesgo": "Nicho saturado de citas falsas: cita solo fuentes reales y aporta historia propia para diferenciarte."},
    },
    "psicologia": {
        "label": "Psicología y mente",
        "nicho": "psychology: how the mind works, famous experiments and human behaviour",
        "descripcion_canal": "calm documentary channel about psychology and the human mind",
        "color": "#6bc5ff",
        "voz": _voz(V_SARAH, 0.55),
        "estilo": {"acento": "#7fd3ff", "acento_rotulos": "#7fd3ff", "texto": "#f3f7fb", "sombra": "#060b12",
                   "fuente_subtitulos": "Avenir Next Demi Bold", "fuente_titulos": "Avenir Next Heavy", "fuente_rotulo": "Avenir Next Medium",
                   "fuente_lugar": "Avenir Next Medium", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "ninguno",
                   "etalonaje": "frio", "capa": "ninguna", "transiciones": "suaves", "grano": False},
        "montaje": {"segundos_plano": 5.5, "proporcion_video": 0.8, "transicion": 0.7, "calidad_crf": 21},
        "fuentes": {"imagenes": ["pexels", "pixabay", "wikimedia", "local"], "videos": ["local_match", "pexels", "pixabay", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "people walking city slow motion"},
        "publicacion": {"hashtags": "#shorts #psychology #mind #humanbehavior", "categoria": "27", "dia": 2, "hora": "19:00",
                        "miniatura_estilo": ("Style: clean cinematic photo, cool blue palette with one warm accent, a person seen from behind or in silhouette, "
                                             "soft surreal touch (a light inside a head, a maze), thoughtful mood. " + _THUMB_TAIL),
                        "miniatura_escala": "a single person in a large empty space"},
        "gpt": {**D32, "narrador": "a calm, warm, intelligent voice", "temas_ejemplo": '"the Stanford prison experiment, retold", "why we remember embarrassing moments at night"',
                "pautas_visuales": ('- Human scenes without faces in focus: "crowd crossing street slow motion", "person looking out window rain", '
                                    '"hands typing night", "city lights bokeh", "brain illustration", "maze aerial".'),
                "pautas_extra": ("- Base claims on real studies (name the researcher and year) and say when results failed to replicate. "
                                 "Educational only: no diagnosis or therapy advice; for mental health struggles, suggest speaking to a professional."),
                "ideas_extra": "Mix famous experiments told as stories, everyday biases, the psychology of historical events, and 'why do we...' questions.",
                "material_gratis": "stock footage of people, cities, nature and abstract visuals (Pexels, Pixabay) plus diagrams and portraits of researchers (Wikimedia Commons)"},
        "guia": {"rpm": "$6.69 – $8.95", "rpm_detalle": "30-60 min: $6.69 · 60+ min: $8.95", "duracion": "30-35 min",
                 "nombres": ["Inner Weather", "The Quiet Mind Lab", "Why We Do It", "Mind Archive"],
                 "voz": "Femenina suave y clara (Sarah, Matilda) o masculina cálida (Eric).",
                 "musica": "Ambient electrónico suave, piano, texturas. Busca «ambient», «chill».",
                 "por_que": "Temas universales con mucha búsqueda y buen RPM en vídeos largos.",
                 "riesgo": "Nada de consejos de salud mental ni diagnósticos: solo divulgación con fuentes."},
    },
    "ciencia": {
        "label": "Ciencia y naturaleza",
        "nicho": "science stories: discoveries, the natural world and how things work",
        "descripcion_canal": "calm science documentary channel",
        "color": "#4fd6c8",
        "voz": _voz(V_DANIEL, 0.55),
        "estilo": {"acento": "#5fe0d0", "acento_rotulos": "#5fe0d0", "texto": "#f1fbfa", "sombra": "#04100f",
                   "fuente_subtitulos": "Avenir Next Demi Bold", "fuente_titulos": "Futura Bold", "fuente_rotulo": "Avenir Next Medium",
                   "fuente_lugar": "Avenir Next Medium", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "estrella",
                   "etalonaje": "neutro", "capa": "ninguna", "transiciones": "suaves", "grano": False},
        "montaje": {"segundos_plano": 6, "proporcion_video": 0.7, "transicion": 0.8, "calidad_crf": 21},
        "fuentes": {"imagenes": ["nasa", "wikimedia", "pexels", "pixabay", "local"], "videos": ["local_match", "pexels", "pixabay", "nasa", "wikimedia", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "microscope cells"},
        "publicacion": {"hashtags": "#shorts #science #nature #didyouknow", "categoria": "28", "dia": 3, "hora": "18:00",
                        "miniatura_estilo": ("Style: crisp macro or cinematic science imagery, deep teal and black with a bright accent, glowing detail "
                                             "(a cell, a crystal, a storm from orbit), sense of wonder. " + _THUMB_TAIL),
                        "miniatura_escala": "a tiny human silhouette or a familiar object for scale"},
        "gpt": {**D32, "narrador": "a calm, curious British voice", "temas_ejemplo": '"the day we split the atom", "what happens inside a lightning bolt"',
                "pautas_visuales": ('- Real footage terms: "microscope cells", "lightning slow motion", "volcano eruption", "ocean waves aerial", '
                                    '"laboratory scientist", "earth from space", plus precise NASA and archive terms for discoveries.'),
                "pautas_extra": ("- Follow the scientists and the moment of discovery. Separate what is established, what is likely and what is debated. "
                                 "Use comparisons the listener can picture for every number."),
                "ideas_extra": "Mix discovery stories, 'how X works' journeys, extreme nature, and unsolved questions in science.",
                "material_gratis": "NASA images and video (public domain), Wikimedia Commons, and nature and lab stock footage (Pexels, Pixabay)"},
        "guia": {"rpm": "$6.42 – $9.52", "rpm_detalle": "30-60 min: $6.42 · 60+ min: $9.52", "duracion": "30-35 min",
                 "nombres": ["The Curious Hour", "Small Wonders Lab", "How the World Works", "Field Notes"],
                 "voz": "Británica informativa (Daniel) o americana grave (Brian).",
                 "musica": "Ambient luminoso, electrónica suave, piano.",
                 "por_que": "Material visual gratuito excelente (NASA) y 60+ min con buen RPM.",
                 "riesgo": ""},
    },
    "viajes": {
        "label": "Documentales de viaje",
        "nicho": "travel documentaries: remarkable places, cultures and journeys around the world",
        "descripcion_canal": "calm travel documentary channel",
        "color": "#ffc46b",
        "voz": _voz(V_GEORGE, 0.55),
        "estilo": {"acento": "#ffd27a", "acento_rotulos": "#ffffff", "texto": "#ffffff", "sombra": "#0a0d12",
                   "fuente_subtitulos": "Avenir Next Bold", "fuente_titulos": "Futura Bold", "fuente_rotulo": "Avenir Next Demi Bold",
                   "fuente_lugar": "Avenir Next Medium", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "ninguno",
                   "etalonaje": "calido", "capa": "ninguna", "transiciones": "variadas", "grano": False},
        "montaje": {"segundos_plano": 5.5, "proporcion_video": 0.9, "transicion": 0.8, "calidad_crf": 20},
        "fuentes": {"imagenes": ["pexels", "pixabay", "wikimedia", "local"], "videos": ["local_match", "pexels", "pixabay", "wikimedia", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "aerial landscape drone"},
        "publicacion": {"hashtags": "#shorts #travel #travelvlog #wanderlust", "categoria": "19", "dia": 6, "hora": "17:00", "hora_shorts": "12:00",
                        "miniatura_estilo": ("Style: vivid cinematic travel photograph, golden hour, epic landscape or iconic place, saturated but natural "
                                             "colours, strong depth. " + _THUMB_TAIL),
                        "miniatura_escala": "a lone traveller with a backpack on a viewpoint"},
        "gpt": {**D32, "narrador": "a warm, worldly British voice", "temas_ejemplo": '"72 hours in the Faroe Islands", "the Silk Road from Samarkand to Bukhara"',
                "pautas_visuales": ('- Drone and city footage is abundant: "<place> aerial", "<city> street night", "<place> drone", "train through mountains", '
                                    '"market spices", "ferry sea", "local food cooking". Always include the place name in the term.'),
                "pautas_extra": ("- Tell it as a journey with a route, seasons, history and people. Give useful travel facts (best time, getting around, "
                                 "rough costs as ranges) but say they change. Respect local cultures; no stereotypes."),
                "ideas_extra": "Mix famous destinations with a fresh angle, hidden places, great train and road journeys, and 'the history of a city in one walk'.",
                "material_gratis": "drone, city and landscape stock footage (Pexels, Pixabay) and photos and maps from Wikimedia Commons"},
        "guia": {"rpm": "$7.38 – $9.66", "rpm_detalle": "30-60 min: $7.38 · 60+ min: $9.66", "duracion": "30-35 min",
                 "nombres": ["Slow Atlas", "Far Roads", "The Window Seat", "Quiet Journeys"],
                 "voz": "Británica cálida y mundana (George, Lily).",
                 "musica": "World music suave, acústica, cinematográfica ligera según el país.",
                 "por_que": "El vídeo de stock de drones y ciudades es abundantísimo y gratis; anunciantes de viajes pagan bien.",
                 "riesgo": "Los datos prácticos (precios, visados) cambian: dalos como orientativos."},
    },
    "espiritualidad": {
        "label": "Espiritualidad y calma",
        "nicho": "spirituality, mindfulness and the wisdom traditions of the world",
        "descripcion_canal": "serene channel about spirituality, mindfulness and wisdom traditions",
        "color": "#f0a6ca",
        "voz": _voz(V_MATILDA, 0.65),
        "estilo": {"acento": "#f5c6dc", "acento_rotulos": "#f5c6dc", "texto": "#fffafc", "sombra": "#120a10",
                   "fuente_subtitulos": "Optima Bold", "fuente_titulos": "Optima", "fuente_rotulo": "Optima",
                   "fuente_lugar": "Optima Italic", "rotulo": "clasico", "numeros": "arabigos", "ornamento": "rombo",
                   "etalonaje": "calido", "capa": "destellos", "transiciones": "suaves", "grano": False},
        "montaje": {"segundos_plano": 8, "proporcion_video": 0.9, "transicion": 1.3, "calidad_crf": 21, "volumen_musica": 0.14, "destellos": 0.2},
        "fuentes": {"imagenes": ["pexels", "pixabay", "wikimedia", "met", "local"], "videos": ["local_match", "pexels", "pixabay", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "calm lake sunrise"},
        "publicacion": {"hashtags": "#shorts #mindfulness #spirituality #peace", "categoria": "22", "dia": 0, "hora": "21:00", "hora_shorts": "07:00",
                        "miniatura_estilo": ("Style: dreamy soft-focus photograph, pastel dawn light, mist over water, a single glowing element, "
                                             "peaceful and luminous mood. " + _THUMB_TAIL),
                        "miniatura_escala": "a person meditating in silhouette by a lake"},
        "gpt": {**D32, "narrador": "a soft, warm, unhurried voice", "temas_ejemplo": '"what the Buddha taught about letting go", "a quiet hour with the Desert Fathers"',
                "pautas_visuales": ('- Slow, peaceful footage: "calm lake sunrise", "mist mountains", "candle flame close up", "temple bells", '
                                    '"forest light rays", "waves on sand slow motion". Long, gentle shots.'),
                "pautas_extra": ("- Present each tradition respectfully and accurately, citing its texts and teachers. Offer gentle reflections and simple "
                                 "practices, never promises (healing, manifestation, money) and never medical claims. Slow rhythm, room for silence."),
                "ideas_extra": "Mix teachings of one tradition, lives of mystics and teachers, sacred places, and calm guided reflections for sleep or morning.",
                "material_gratis": "slow nature and sacred-place stock footage (Pexels, Pixabay) and public-domain religious art (The Met, Wikimedia Commons)"},
        "guia": {"rpm": "$7.96 – $8.16", "rpm_detalle": "30-60 min: $7.96 · 60+ min: $8.16", "duracion": "30-35 min (o 60 min para dormir)",
                 "nombres": ["Still Waters Hour", "The Gentle Path", "Lantern & Stillness", "Quiet Sanctuary"],
                 "voz": "Suave y lenta (Matilda, Lily, Sarah). Estabilidad alta.",
                 "musica": "Ambient muy suave, cuencos, drones cálidos. Algo más presente que en otros nichos.",
                 "por_que": "Se escucha entero (a menudo para dormir) y mantiene buen RPM en 60+ min.",
                 "riesgo": "Nada de promesas de sanación, dinero o «manifestación»: YouTube y los anunciantes lo penalizan."},
    },
    "superacion": {
        "label": "Superación personal",
        "nicho": "self-improvement told through real stories: habits, discipline and turning points",
        "descripcion_canal": "story-driven self-improvement channel",
        "color": "#ffb36b",
        "voz": _voz(V_ERIC, 0.5),
        "estilo": {"acento": "#ffc85a", "acento_rotulos": "#ffc85a", "texto": "#ffffff", "sombra": "#0d0b08",
                   "fuente_subtitulos": "Avenir Next Heavy", "tamano_subtitulos": 104, "fuente_titulos": "Futura Condensed ExtraBold",
                   "fuente_rotulo": "Avenir Next Demi Bold", "fuente_lugar": "Avenir Next Medium", "rotulo": "moderno", "numeros": "arabigos",
                   "ornamento": "ninguno", "etalonaje": "calido", "capa": "ninguna", "transiciones": "variadas", "grano": False},
        "montaje": {"segundos_plano": 5, "proporcion_video": 0.85, "transicion": 0.6, "calidad_crf": 21},
        "fuentes": {"imagenes": ["pexels", "pixabay", "wikimedia", "local"], "videos": ["local_match", "pexels", "pixabay", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "sunrise running"},
        "publicacion": {"hashtags": "#shorts #selfimprovement #discipline #motivation", "categoria": "22", "dia": 0, "hora": "06:00", "hora_shorts": "07:00",
                        "miniatura_estilo": ("Style: cinematic photo, dawn light, warm amber and deep shadow, a person in motion seen from behind "
                                             "(running, climbing, writing), determined mood. " + _THUMB_TAIL),
                        "miniatura_escala": "a small figure climbing stairs or a mountain path"},
        "gpt": {**D32, "narrador": "a warm, grounded American voice", "temas_ejemplo": '"how a failed painter built the habit that saved him", "the 1% rule told through a cyclist\'s comeback"',
                "pautas_visuales": ('- "sunrise running", "man writing journal", "woman hiking mountain", "alarm clock morning", "city timelapse dawn", '
                                    '"hands building", "rain window coffee". Real, human, no flashy luxury.'),
                "pautas_extra": ("- Every idea comes through a real, documented story (historical figures, athletes, scientists) plus one research finding "
                                 "and one concrete action. No get-rich promises, no shaming, no clichés like 'grind'."),
                "ideas_extra": "Mix comeback stories, habits of historical figures explained, one-idea deep dives, and 'what science says about X'.",
                "material_gratis": "lifestyle, nature and city stock footage (Pexels, Pixabay) and archive portraits (Wikimedia Commons)"},
        "guia": {"rpm": "$7.38 – $8.80", "rpm_detalle": "30-60 min: $8.80 · 60+ min: $7.38", "duracion": "30 min",
                 "nombres": ["The 1% Hour", "Quiet Discipline", "Turning Points", "Morning Ledger"],
                 "voz": "Masculina cercana (Eric, Roger) o femenina cálida (Matilda).",
                 "musica": "Piano emotivo, cinematográfica ligera, ambient con pulso suave.",
                 "por_que": "RPM alto en 30-60 min y audiencia que vuelve cada semana.",
                 "riesgo": "Saturado de vídeos genéricos: diferénciate con historias reales bien contadas."},
    },
    "negocios": {
        "label": "Historias de empresas",
        "nicho": "business history: how companies, inventions and fortunes were built and lost",
        "descripcion_canal": "documentary channel about business history and the stories behind companies",
        "color": "#6bd6a0",
        "voz": _voz(V_ROGER, 0.5),
        "estilo": {"acento": "#7dffb2", "acento_rotulos": "#7dffb2", "texto": "#f4fbf7", "sombra": "#060d09",
                   "fuente_subtitulos": "Helvetica Neue Bold", "fuente_titulos": "Helvetica Neue Condensed Black", "fuente_rotulo": "Helvetica Neue Medium",
                   "fuente_lugar": "Helvetica Neue Medium", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "ninguno",
                   "etalonaje": "neutro", "capa": "ninguna", "transiciones": "suaves", "grano": False},
        "montaje": {"segundos_plano": 5.5, "proporcion_video": 0.7, "transicion": 0.7, "calidad_crf": 21},
        "fuentes": {"imagenes": ["wikimedia", "pexels", "pixabay", "local"], "videos": ["local_match", "pexels", "pixabay", "wikimedia", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "city skyline timelapse"},
        "publicacion": {"hashtags": "#shorts #business #entrepreneur #history", "categoria": "27", "dia": 2, "hora": "18:00",
                        "miniatura_estilo": ("Style: cinematic editorial photo, dark background, emerald and gold accents, a symbolic object "
                                             "(a factory at dusk, a vintage invention, a falling chart drawn as light), no real brand logos. " + _THUMB_TAIL),
                        "miniatura_escala": "a small figure in front of a giant factory or skyscraper"},
        "gpt": {**D32, "narrador": "a confident, clear American voice", "temas_ejemplo": '"how Kodak invented the future and lost it", "the rise and fall of the Dutch East India Company"',
                "pautas_visuales": ('- "factory assembly line vintage", "city skyline timelapse", "stock exchange floor", "warehouse workers", '
                                    '"old typewriter office", "container ship aerial", and archive photos of founders and products by name.'),
                "pautas_extra": ("- Tell the founders' decisions as a drama with stakes, numbers in context and the lesson at the end. "
                                 "Facts must be sourced; no defamation, no investment advice and no 'buy this stock'."),
                "ideas_extra": "Mix rise-and-fall stories, origin stories of everyday products, historic trading empires and famous business mistakes.",
                "material_gratis": "archive photos of companies, founders and inventions (Wikimedia Commons) and industrial, city and office stock footage (Pexels, Pixabay)"},
        "guia": {"rpm": "$8.44 – $8.94", "rpm_detalle": "30-60 min: $8.94 · 60+ min: $8.44 (bienes raíces: $8.85)", "duracion": "30-35 min",
                 "nombres": ["Ledger & Rise", "Empire Files", "The Boardroom Archive", "How It Was Built"],
                 "voz": "Masculina segura (Roger, Brian).",
                 "musica": "Cinematográfica moderna, pulso suave, piano y sintetizador.",
                 "por_que": "Anunciantes de finanzas y software pagan de los RPM más altos; historias con drama natural.",
                 "riesgo": "No des consejos de inversión. Cuidado con logos y marcas en miniaturas."},
    },
    "cristianismo": {
        "label": "Cristianismo e historia bíblica",
        "nicho": "Christian faith, Bible stories and church history",
        "descripcion_canal": "reverent documentary channel about Bible stories and church history",
        "color": "#e8d39a",
        "voz": _voz(V_BILL, 0.6),
        "estilo": {"acento": "#f0d58c", "acento_rotulos": "#f0d58c", "acento_suave": "#e4d3a8", "texto": "#fffaf0", "sombra": "#0f0b05",
                   "fuente_subtitulos": "Optima Bold", "fuente_titulos": "Baskerville SemiBold", "fuente_rotulo": "Copperplate",
                   "fuente_lugar": "Baskerville Italic", "rotulo": "clasico", "numeros": "romanos", "ornamento": "rombo",
                   "etalonaje": "calido", "capa": "destellos", "transiciones": "suaves", "grano": True},
        "montaje": {"segundos_plano": 7, "proporcion_video": 0.6, "transicion": 1.0, "calidad_crf": 22},
        "fuentes": {"imagenes": ["met", "wikimedia", "pexels", "pixabay", "local"], "videos": ["local_match", "pexels", "pixabay", "wikimedia"],
                    "filtro_moderno": True, "busqueda_relleno": "candle church light"},
        "publicacion": {"hashtags": "#shorts #bible #faith #christianity", "categoria": "27", "dia": 6, "hora": "08:00", "hora_shorts": "07:00",
                        "miniatura_estilo": ("Style: like a Renaissance oil painting brought to life, warm golden light breaking through darkness, "
                                             "biblical landscape, reverent and awe-inspiring mood, figures as silhouettes. " + _THUMB_TAIL),
                        "miniatura_escala": "a lone figure on a desert hill or before an ancient city gate"},
        "gpt": {**D32, "narrador": "a warm, older, reverent voice", "temas_ejemplo": '"the journey of Ruth", "the first Christians in Rome"',
                "pautas_visuales": ('- Public-domain religious art by name ("Rembrandt Return of the Prodigal Son", "Caravaggio Calling of Saint Matthew"), '
                                    'holy land places today ("Jerusalem old city aerial", "Sea of Galilee"), and "candle church light", "ancient scroll".'),
                "pautas_extra": ("- Reverent and faithful to the text: cite book, chapter and verse; separate scripture, tradition and historical scholarship. "
                                 "Respect all denominations and other faiths; no attacks on anyone."),
                "ideas_extra": "Mix Bible stories retold as narrative, lives of saints and reformers, church history, and the archaeology of biblical places.",
                "material_gratis": "public-domain religious paintings (The Met, Wikimedia Commons) and stock footage of churches, deserts, candles and the Holy Land"},
        "guia": {"rpm": "$7.01 – $8.56", "rpm_detalle": "30-60 min: $7.01 · 60+ min: $8.56", "duracion": "30-35 min",
                 "nombres": ["Light Through Stone", "The Quiet Scroll", "Psalms & Stories", "Ancient Paths"],
                 "voz": "Mayor, cálida y reverente (Bill, George).",
                 "musica": "Coral y órgano suaves de dominio público, cuerdas lentas.",
                 "por_que": "Audiencia enorme, fiel y mayor; miles de cuadros religiosos de dominio público.",
                 "riesgo": "Respeto absoluto a todas las confesiones: los comentarios se calientan con facilidad."},
    },
    "fauna": {
        "label": "Fauna salvaje",
        "nicho": "wildlife: the hidden lives of animals and wild places",
        "descripcion_canal": "calm wildlife documentary channel",
        "color": "#c9a66b",
        "voz": _voz(V_GEORGE, 0.55),
        "estilo": {"acento": "#ffd27a", "acento_rotulos": "#ffffff", "texto": "#ffffff", "sombra": "#0b0a06",
                   "fuente_subtitulos": "Gill Sans SemiBold", "fuente_titulos": "Futura Bold", "fuente_rotulo": "Gill Sans",
                   "fuente_lugar": "Gill Sans", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "ninguno",
                   "etalonaje": "calido", "capa": "ninguna", "transiciones": "suaves", "grano": False},
        "montaje": {"segundos_plano": 6.5, "proporcion_video": 0.9, "transicion": 0.9, "calidad_crf": 20},
        "fuentes": {"imagenes": ["pexels", "pixabay", "wikimedia", "local"], "videos": ["local_match", "pexels", "pixabay", "wikimedia", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "wildlife savanna"},
        "publicacion": {"hashtags": "#shorts #wildlife #animals #nature", "categoria": "15", "dia": 4, "hora": "18:00",
                        "miniatura_estilo": ("Style: award-winning wildlife photograph, telephoto, animal's eyes sharp, soft natural background, "
                                             "golden light, intimate and dramatic. " + _THUMB_TAIL),
                        "miniatura_escala": "a tiny human figure or vehicle on the horizon"},
        "gpt": {**D32, "narrador": "a calm, warm British voice", "temas_ejemplo": '"one year in the life of a snow leopard", "the great wildebeest crossing"',
                "pautas_visuales": ('- Name the animal and the action: "lion cubs playing", "humpback whale breaching", "owl flying slow motion", '
                                    '"ants carrying leaves macro", "savanna sunset aerial". Avoid violent kills in close-up.'),
                "pautas_extra": ("- Follow one animal or family through seasons. Science first: real behaviour, real numbers, conservation context without preaching. "
                                 "Never anthropomorphise as fact; mark it as imagination."),
                "ideas_extra": "Mix animal biographies, migrations, extreme survivors, and 'a day in the life' of one species.",
                "material_gratis": "wildlife and nature stock footage (Pexels, Pixabay) and openly licensed animal photos (Wikimedia Commons)"},
        "guia": {"rpm": "$5.65 – $7.32", "rpm_detalle": "30-60 min: $5.65 · 60+ min: $7.32", "duracion": "30 min",
                 "nombres": ["Wild Hours", "The Quiet Savanna", "Fur & Feather Tales", "Small Lives, Big World"],
                 "voz": "Británica cálida (George, Lily).",
                 "musica": "Orquestal suave, ambient de naturaleza.",
                 "por_que": "Audiencia global enorme y vídeo de animales gratis en abundancia.",
                 "riesgo": "RPM más bajo que otros nichos: compénsalo con más volumen y Shorts."},
    },
    "aviacion": {
        "label": "Aviación",
        "nicho": "aviation: the history, engineering and dramatic moments of flight",
        "descripcion_canal": "documentary channel about aviation history and engineering",
        "color": "#7fb2ff",
        "voz": _voz(V_DANIEL, 0.55),
        "estilo": {"acento": "#8cc4ff", "acento_rotulos": "#ffffff", "texto": "#f5f8fc", "sombra": "#05080e",
                   "fuente_subtitulos": "DIN Condensed Bold", "tamano_subtitulos": 112, "fuente_titulos": "Helvetica Neue Condensed Black",
                   "fuente_rotulo": "DIN Condensed Bold", "fuente_lugar": "Helvetica Neue Medium", "rotulo": "moderno", "numeros": "arabigos",
                   "ornamento": "ninguno", "etalonaje": "frio", "capa": "ninguna", "transiciones": "suaves", "grano": False},
        "montaje": {"segundos_plano": 5.5, "proporcion_video": 0.7, "transicion": 0.7, "calidad_crf": 21},
        "fuentes": {"imagenes": ["wikimedia", "nasa", "pexels", "pixabay", "local"], "videos": ["local_match", "pexels", "pixabay", "nasa", "wikimedia", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "airplane above clouds"},
        "publicacion": {"hashtags": "#shorts #aviation #avgeek #planes", "categoria": "28", "dia": 1, "hora": "18:00",
                        "miniatura_estilo": ("Style: cinematic aviation photograph, aircraft in dramatic sky, steel blue tones with sunset rim light, "
                                             "sense of speed and scale, no airline logos. " + _THUMB_TAIL),
                        "miniatura_escala": "a tiny person on the runway or a control tower"},
        "gpt": {**D32, "narrador": "a precise, calm British voice", "temas_ejemplo": '"the Concorde\'s last flight", "how the Miracle on the Hudson really happened"',
                "pautas_visuales": ('- "airplane above clouds", "cockpit view night", "jet takeoff slow motion", "airport runway lights", '
                                    '"vintage biplane", plus archive photos of aircraft by name ("Wright Flyer 1903", "Boeing 747 prototype").'),
                "pautas_extra": ("- For accidents, rely on official investigation reports, focus on lessons and the people who solved them, "
                                 "never graphic detail and always respect for victims. Explain engineering simply."),
                "ideas_extra": "Mix legendary aircraft, engineering explainers, record flights, and accident investigations that changed aviation.",
                "material_gratis": "public-domain aviation archive photos (Wikimedia Commons, NASA) and airport and flight stock footage (Pexels, Pixabay)"},
        "guia": {"rpm": "$4.91 – $5.74", "rpm_detalle": "30-60 min: $4.91 · 60+ min: $5.74", "duracion": "25-30 min",
                 "nombres": ["Above the Clouds", "Flight Deck Stories", "Cleared for History", "The Long Runway"],
                 "voz": "Británica precisa (Daniel) o americana grave (Brian).",
                 "musica": "Cinematográfica, ambient con pulso, sintetizador suave.",
                 "por_que": "Audiencia apasionada y muy fiel; mucho archivo de dominio público.",
                 "riesgo": "En accidentes, solo datos de informes oficiales y respeto a las víctimas."},
    },
    "desastres": {
        "label": "Desastres naturales",
        "nicho": "natural disasters and the science behind them: storms, earthquakes, eruptions",
        "descripcion_canal": "documentary channel about natural disasters and the science behind them",
        "color": "#ff8a5b",
        "voz": _voz(V_BRIAN, 0.5),
        "estilo": {"acento": "#ff9a5c", "acento_rotulos": "#ff9a5c", "texto": "#fbf6f2", "sombra": "#0e0806",
                   "fuente_subtitulos": "Avenir Next Bold", "fuente_titulos": "Futura Condensed ExtraBold", "fuente_rotulo": "Avenir Next Demi Bold",
                   "fuente_lugar": "Avenir Next Medium", "rotulo": "moderno", "numeros": "arabigos", "ornamento": "ninguno",
                   "etalonaje": "frio", "capa": "ninguna", "transiciones": "suaves", "grano": True},
        "montaje": {"segundos_plano": 5.5, "proporcion_video": 0.8, "transicion": 0.7, "calidad_crf": 21},
        "fuentes": {"imagenes": ["nasa", "wikimedia", "pexels", "pixabay", "local"], "videos": ["local_match", "pexels", "pixabay", "nasa", "wikimedia", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "storm clouds timelapse"},
        "publicacion": {"hashtags": "#shorts #naturaldisaster #science #weather", "categoria": "28", "dia": 3, "hora": "19:00",
                        "miniatura_estilo": ("Style: cinematic, photorealistic force of nature (hurricane from orbit, volcano at night, tsunami wave), "
                                             "dark sky with fiery orange accent, scale and awe, no suffering people. " + _THUMB_TAIL),
                        "miniatura_escala": "a tiny lighthouse or town beneath the storm"},
        "gpt": {**D25, "narrador": "a grave, calm American voice", "temas_ejemplo": '"Krakatoa 1883, hour by hour", "inside a Category 5 hurricane"',
                "pautas_visuales": ('- "hurricane from space", "volcano eruption night", "lightning storm timelapse", "flood river aerial", '
                                    '"earthquake seismograph", "tornado supercell", plus NASA satellite terms by event name.'),
                "pautas_extra": ("- Explain the science and tell the human story with dignity: survivors, scientists, rescuers. No graphic suffering, "
                                 "no sensationalism, and for recent events wait for reliable sources and avoid speculation."),
                "ideas_extra": "Mix historic disasters hour by hour, the science of each phenomenon, near misses, and how prediction improved.",
                "material_gratis": "NASA satellite imagery (public domain), Wikimedia Commons archive photos, and weather and nature stock footage (Pexels, Pixabay)"},
        "guia": {"rpm": "$6.07 – $6.28", "rpm_detalle": "15-30 min: $6.07 · 30-60 min: $6.28", "duracion": "20-30 min",
                 "nombres": ["Force of Nature Files", "The Restless Earth", "Storm Ledger", "When the Ground Moved"],
                 "voz": "Grave y serena (Brian, Adam).",
                 "musica": "Cinematográfica tensa pero sobria, drones, cuerdas graves.",
                 "por_que": "Mucho interés recurrente y material de satélite gratis de NASA.",
                 "riesgo": "Evita sacar vídeos de tragedias recientes en caliente: YouTube limita anuncios en sucesos trágicos."},
    },
    "catastrofes": {
        "label": "Catástrofes y accidentes explicados",
        "nicho": "man-made disasters and accidents explained minute by minute: shipwrecks, air crashes, mine collapses, dam failures, fires and industrial accidents",
        "descripcion_canal": "calm documentary channel that explains historic disasters and accidents minute by minute",
        "color": "#d9a066",
        "voz": _voz(V_BILL, 0.55),
        "estilo": {"acento": "#e3b07a", "acento_rotulos": "#e8c48a", "acento_suave": "#cfae86", "texto": "#f4efe8",
                   "sombra": "#0a0908", "fuente_subtitulos": "Avenir Next Demi Bold", "tamano_subtitulos": 104,
                   "fuente_titulos": "Baskerville SemiBold", "fuente_rotulo": "DIN Condensed Bold", "fuente_lugar": "Courier New Bold",
                   "rotulo": "clasico", "numeros": "arabigos", "ornamento": "ninguno", "etalonaje": "frio",
                   "capa": "ninguna", "transiciones": "suaves", "grano": True},
        "montaje": {"segundos_plano": 6, "proporcion_video": 0.7, "transicion": 0.8, "calidad_crf": 22},
        "fuentes": {"imagenes": ["wikimedia", "nasa", "pexels", "pixabay", "local"],
                    "videos": ["local_match", "pexels", "pixabay", "wikimedia", "nasa", "local"],
                    "filtro_moderno": False, "busqueda_relleno": "stormy sea night"},
        "publicacion": {"hashtags": "#shorts #history #disaster #documentary", "categoria": "27", "dia": 5, "hora": "19:00",
                        "miniatura_estilo": ("Style: cinematic, photorealistic historical reconstruction, like a still from a high-end documentary, "
                                             "ultra sharp, cold desaturated steel-blue and charcoal tones with one warm amber (#E8C48A) accent light "
                                             "(a lamp, a flare, a window). Tense, sombre, respectful mood. The ship, aircraft, mine, dam or building "
                                             "is the subject, in the moment just before or during the event; no victims, no bodies, no blood, no "
                                             "suffering faces, no real airline or company logos. " + _THUMB_TAIL),
                        "miniatura_escala": "a lifeboat, a lone rescuer with a lamp or a tiny lit window"},
        "gpt": {**D25, "narrador": "an older, grave, steady American documentary voice",
                "temas_ejemplo": '"the sinking of the Andrea Doria", "the Sayano-Shushenskaya dam accident"',
                "pautas_visuales": ('- Archive photos by exact name and year ("Titanic Southampton 1912", "Hindenburg Lakehurst 1937", '
                                    '"St. Francis Dam 1928"), official diagrams and maps ("Titanic deck plan", "map of the North Atlantic"), '
                                    'and timeless stock that matches the moment ("stormy sea night", "ship deck rain", "cockpit instruments night", '
                                    '"coal mine tunnel", "dam spillway aerial", "control room old", "rescue boat searchlight", "clock ticking close up"). '
                                    'Never search for victims, bodies or injuries.'),
                "pautas_extra": ("- MINUTE BY MINUTE: build the story as a ticking timeline. Open in the exact minute before things go wrong, "
                                 "then go back to how the people, the machine and the decisions got there, then tell the event with spoken "
                                 "timestamps (\"At eleven forty, the lookout...\"), then the rescue, the investigation and what changed afterwards.\n"
                                 "- Facts first: rely on official inquiries and investigation reports (NTSB, Coast Guard, board of inquiry, "
                                 "national commissions) and reputable historians. Give death tolls as the official figure or a range. Name what is "
                                 "known, what is estimated and what is still debated. Never invent dialogue: quote only recorded words (transcripts, "
                                 "testimony) and say where they come from.\n"
                                 "- Respect for the victims: they are people, not a body count. Name a few with dignity when sources allow, give space "
                                 "to survivors, rescuers and investigators. No graphic injuries, no gore, no lingering on suffering, no mocking, no "
                                 "blaming individuals beyond what the official findings say.\n"
                                 "- Advertiser-friendly: no sensational words (\"horrifying\", \"gruesome\", \"shocking footage\") in titles, thumbnails "
                                 "or narration. Prefer events at least 15-20 years old; never cover tragedies from the last few years or ongoing cases.\n"
                                 "- Every video ends with the lesson: the rule, design change or safety system that exists today because of this event."),
                "ideas_extra": ("Mix famous disasters told minute by minute, forgotten accidents with great archive material, near misses where "
                                "everyone survived, chains of small errors, and series by type (sea, air, rail, mines, dams, fire, industry). "
                                "Prefer events older than 15-20 years and anniversaries in the next 4-8 weeks."),
                "material_gratis": ("public-domain archive photos and newspaper pages (Wikimedia Commons, Library of Congress), official "
                                    "investigation diagrams and maps, NASA imagery, and stock footage of the sea, ships, aircraft, mines, dams, "
                                    "control rooms and rescue scenes (Pexels, Pixabay)")},
        "guia": {"rpm": "$5 – $9 (estimación)", "rpm_detalle": "20-30 min: ~$5-7 · 30-60 min: ~$6-9. Estimación por nichos cercanos (aviación, desastres, true crime documental).",
                 "duracion": "25 min (+ 3 Shorts por vídeo y Shorts sueltos)",
                 "nombres": ["Black Box Hours", "The Last Watch", "Minute Zero", "Board of Inquiry"],
                 "voz": "Narrador mayor, grave y pausado (Bill, Brian, George).",
                 "musica": "Cinematográfica sobria y tensa: drones graves, piano lento, cuerdas. Nada de sustos ni efectos de terror.",
                 "por_que": "Historias reales con arco natural (antes, minuto a minuto, rescate, lección), audiencia enorme y mucho archivo de dominio público.",
                 "riesgo": "Tragedias recientes, lenguaje morboso o imágenes de víctimas limitan anuncios. Solo datos de informes oficiales."},
    },
    "militar": {
        "label": "Historia militar",
        "nicho": "military history: battles, strategy and the people who fought, told with respect",
        "descripcion_canal": "documentary channel about military history",
        "color": "#b8b08a",
        "voz": _voz(V_ADAM, 0.55),
        "estilo": {"acento": "#e6d28c", "acento_rotulos": "#e6d28c", "texto": "#f5f3ea", "sombra": "#0b0b08",
                   "fuente_subtitulos": "DIN Condensed Bold", "tamano_subtitulos": 112, "fuente_titulos": "Copperplate Bold",
                   "fuente_rotulo": "DIN Condensed Bold", "fuente_lugar": "Futura Medium", "rotulo": "clasico", "numeros": "romanos",
                   "ornamento": "ninguno", "etalonaje": "frio", "capa": "ninguna", "transiciones": "suaves", "grano": True},
        "montaje": {"segundos_plano": 6, "proporcion_video": 0.5, "transicion": 0.8, "calidad_crf": 22},
        "fuentes": {"imagenes": ["wikimedia", "met", "pexels", "pixabay", "local"], "videos": ["local_match", "wikimedia", "pexels", "pixabay"],
                    "filtro_moderno": True, "busqueda_relleno": "old map battle"},
        "publicacion": {"hashtags": "#shorts #militaryhistory #history #ww2", "categoria": "27", "dia": 4, "hora": "20:00",
                        "miniatura_estilo": ("Style: dramatic historical war painting look, smoke and dusk light, desaturated khaki and steel with a warm "
                                             "accent, sense of scale and gravity, no gore, no extremist symbols. " + _THUMB_TAIL),
                        "miniatura_escala": "a lone soldier silhouette on a ridge"},
        "gpt": {**D32, "narrador": "a deep, grave, steady voice", "temas_ejemplo": '"the 300 hours of Stalingrad\'s grain elevator", "how Hannibal crossed the Alps"',
                "pautas_visuales": ('- Archive photos and paintings by name ("Battle of Waterloo painting", "D-Day landing 1944 photo"), maps ("map of the Western Front"), '
                                    'and timeless terms ("smoke over field", "old map close up", "trench mud", "artillery historical").'),
                "pautas_extra": ("- Educational and respectful: strategy, logistics and human experience on all sides. No glorification of violence, "
                                 "no extremist symbols or propaganda shown approvingly, no graphic gore. Cite sources and casualty estimates as ranges."),
                "ideas_extra": "Mix famous battles minute by minute, forgotten campaigns, legendary commanders, and the daily life of soldiers in each era.",
                "material_gratis": "public-domain war photos and paintings (Wikimedia Commons, The Met), historical maps, and timeless landscape stock footage"},
        "guia": {"rpm": "$4.19 – $7.29", "rpm_detalle": "30-60 min: $4.19 · 60+ min: $7.29", "duracion": "30-35 min (60 min rinde mucho más)",
                 "nombres": ["Iron & Ink", "The Long March Archive", "Field Maps", "Echoes of the Front"],
                 "voz": "Grave y firme (Adam, Brian).",
                 "musica": "Orquestal sobria, tambores lejanos, cuerdas graves.",
                 "por_que": "60+ min con buen RPM y audiencia que ve vídeos larguísimos.",
                 "riesgo": "Nada de glorificar la violencia ni mostrar símbolos extremistas sin contexto: YouTube lo desmonetiza."},
    },
}

# Orden en el selector: originales primero, después los nichos por RPM
ORDER = ["espacio", "historia", "tecno", "monigotes", "pixel", "lucky", "noir", "jardineria", "nostalgia", "realeza", "terror", "prepping", "paranormal", "estoicismo",
         "psicologia", "ciencia", "viajes", "negocios", "superacion", "espiritualidad", "cristianismo", "fauna",
         "desastres", "catastrofes", "militar", "aviacion", "general"]


def catalog() -> list[dict]:
    """Lista para la interfaz: lo justo para pintar el selector de plantillas."""
    out = []
    for key in ORDER:
        p = PRESETS[key]
        e = p["estilo"]
        out.append({"id": key, "label": p["label"], "nicho": p["nicho"], "color": p["color"],
                    "colores": [e.get("sombra"), e.get("acento"), e.get("acento_rotulos")], **p.get("guia", {})})
    return out
