"""Escenas animadas con monigotes (stick figures), dibujadas por código: gratis, locales y siempre iguales.

El guion marca cada escena con una línea [VISUAL: ...] que se lee con palabras sencillas:

    [VISUAL: think | coins, piggy bank | "$100 A MONTH" | office]
    [VISUAL: shocked worried | chart down | night]
    [VISUAL: cheer | money rain | "FREEDOM"]
    [VISUAL: point | friend | house, car]

- Postura (una): stand, wave, think, point, present, shrug, cheer, shocked, sad, facepalm, hold, walk, run, sit.
- Cara (opcional): happy, neutral, sad, shocked, worried, angry, smug.
- Objetos (0-4): ver PROPS. Un número delante repite el objeto («3 coins»). «friend» añade un segundo monigote.
- Texto entre comillas: rótulo grande en la escena (máx. ~4 palabras).
- Fondo (opcional): plain, office, home, city, bank, shop, night, nature.
Lo que no se reconoce se ignora: el monigote nunca falla, como mucho sale una escena más sencilla.

Cada plano se renderiza con la duración exacta que necesita el montaje, en horizontal o vertical."""
from __future__ import annotations

import math
import random
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from PIL import ImageChops,  Image, ImageDraw, ImageFont

try:  # dentro de la app
    from .style import load as load_font
except ImportError:  # pruebas sueltas
    load_font = None

SS = 2  # supermuestreo: se dibuja al doble y se reduce (bordes suaves sin librerías extra)

# --------------------------------------------------------------------------- vocabulario
POSES = {
    #          brazo izq. (hombro, codo)  brazo der.        pierna izq.   pierna der.   inclinación cara
    "stand":    dict(la=(-14, -6), ra=(14, 6), ll=(-9, -4), rl=(9, 4), lean=0, face="neutral"),
    "wave":     dict(la=(-14, -6), ra=(118, 165), ll=(-9, -4), rl=(9, 4), lean=0, face="happy"),
    "think":    dict(la=(-12, 78), ra=(28, -158), ll=(-9, -4), rl=(9, 4), lean=0, face="neutral", tilt=8),
    "point":    dict(la=(-14, -6), ra=(96, 92), ll=(-9, -4), rl=(9, 4), lean=-3, face="happy"),
    "present":  dict(la=(-14, -6), ra=(58, 112), ll=(-9, -4), rl=(9, 4), lean=-2, face="happy"),
    "shrug":    dict(la=(-48, -128), ra=(48, 128), ll=(-9, -4), rl=(9, 4), lean=0, face="worried", tilt=-8),
    "cheer":    dict(la=(-152, -170), ra=(152, 170), ll=(-14, -6), rl=(14, 6), lean=0, face="happy"),
    "shocked":  dict(la=(-62, -112), ra=(62, 112), ll=(-14, -10), rl=(14, 10), lean=4, face="shocked"),
    "sad":      dict(la=(-4, -2), ra=(4, 2), ll=(-6, -3), rl=(6, 3), lean=-10, face="sad", tilt=10),
    "facepalm": dict(la=(-12, -6), ra=(16, -172), ll=(-9, -4), rl=(9, 4), lean=-6, face="sad", tilt=12),
    "hold":     dict(la=(-14, -6), ra=(104, 142), ll=(-9, -4), rl=(9, 4), lean=0, face="happy"),
    "walk":     dict(la=(-14, -6), ra=(14, 6), ll=(-9, -4), rl=(9, 4), lean=-4, face="neutral"),
    "run":      dict(la=(-14, -6), ra=(14, 6), ll=(-9, -4), rl=(9, 4), lean=-12, face="worried"),
    "sit":      dict(la=(30, 80), ra=(40, 90), ll=(88, 0), rl=(84, -4), lean=0, face="neutral", sit=True),
    "punch":    dict(la=(-14, -6), ra=(14, 6), ll=(-9, -4), rl=(9, 4), lean=0, face="angry"),
    "jump":     dict(la=(-14, -6), ra=(14, 6), ll=(-9, -4), rl=(9, 4), lean=0, face="happy"),
    "crouch":   dict(la=(-14, -6), ra=(14, 6), ll=(-9, -4), rl=(9, 4), lean=0, face="sad"),
    "lie":      dict(la=(-14, -6), ra=(14, 6), ll=(-9, -4), rl=(9, 4), lean=0, face="neutral"),
}
POSE_WORDS = {"standing": "stand", "idle": "stand", "hello": "wave", "waving": "wave", "hi": "wave", "thinking": "think",
              "wonder": "think", "wondering": "think", "pointing": "point", "explain": "present", "explaining": "present",
              "show": "present", "showing": "present", "confused": "shrug", "dunno": "shrug", "celebrate": "cheer",
              "celebrating": "cheer", "happy dance": "cheer", "win": "cheer", "surprised": "shocked", "scared": "shocked",
              "panic": "shocked", "crying": "sad", "depressed": "sad", "broke": "sad", "regret": "facepalm",
              "holding": "hold", "walking": "walk", "running": "run", "rush": "run", "sitting": "sit", "desk": "sit",
              "punching": "punch", "fight": "punch", "boxing": "punch", "hit": "punch", "jumping": "jump", "hop": "jump",
              "excited jump": "jump", "hug knees": "crouch", "crouching": "crouch", "lonely": "crouch", "kneel": "crouch",
              "sleep": "lie", "sleeping": "lie", "bed": "lie", "lying": "lie", "tired": "lie", "rest": "lie"}
FACES = {"happy", "neutral", "sad", "shocked", "worried", "angry", "smug"}
FACE_WORDS = {"smile": "happy", "smiling": "happy", "excited": "happy", "glad": "happy", "upset": "sad", "nervous": "worried",
              "anxious": "worried", "stressed": "worried", "mad": "angry", "furious": "angry", "proud": "smug", "confident": "smug",
              "amazed": "shocked", "wow": "shocked"}
BACKGROUNDS = {"plain", "office", "home", "city", "bank", "shop", "night", "nature", "bedroom", "kitchen", "cafe", "beach", "station",
               "rooftop", "trading", "library", "garage", "mountain", "park", "classroom", "street", "airport"}
BG_WORDS = {"work": "office", "workplace": "office", "house interior": "home", "living room": "home", "room": "home",
            "street": "city", "downtown": "city", "store": "shop", "supermarket": "shop", "mall": "shop", "dark": "night",
            "outside": "nature", "countryside": "nature", "white": "plain",
            "bed room": "bedroom", "my room": "bedroom", "coffee shop": "cafe", "restaurant": "cafe", "coffeeshop": "cafe",
            "seaside": "beach", "sea": "beach", "ocean": "beach", "train station": "station", "subway": "station", "platform": "station",
            "roof": "rooftop", "terrace": "rooftop", "stock market": "trading", "trading floor": "trading", "wall street": "trading",
            "exchange": "trading", "broker": "trading", "books": "library", "study": "library", "school": "classroom",
            "university": "classroom", "class": "classroom", "lesson": "classroom", "mountains": "mountain", "hills": "mountain",
            "snow": "mountain", "shops": "street", "avenue": "street", "neighborhood": "street", "neighbourhood": "street",
            "plane": "airport", "terminal": "airport", "travel": "airport", "airplane": "airport", "workshop": "garage",
            "gardens": "park", "garden": "park", "bank branch": "bank",
            "woods": "forest", "jungle": "forest", "trees": "forest", "island": "beach", "cruise": "ship", "boat deck": "ship",
            "deck": "ship", "cruise ship": "ship", "lighthouse": "beach", "corridor": "hallway", "hall": "hallway",
            "hospital": "hallway", "hotel": "hallway", "school hallway": "hallway", "lab": "classroom", "laboratory": "classroom",
            "motel": "bedroom", "hotel room": "bedroom", "log cabin": "cabin", "shopping mall": "mall", "shopping center": "mall",
            "food court": "mall", "parking": "garage", "parking lot": "garage", "warehouse": "garage", "bunker": "basement",
            "cellar": "basement", "boiler room": "basement", "cave": "mountain", "elevator": "hallway", "security room": "office",
            "control room": "office", "rooftop at night": "rooftop"}
PROPS = ["coin", "cash", "money bag", "piggy bank", "wallet", "credit card", "bank", "house", "car", "phone", "laptop",
         "clock", "calendar", "chart up", "chart down", "gold", "briefcase", "cart", "gift", "rocket", "lightbulb",
         "question", "exclamation", "heart", "fire", "lock", "receipt", "coffee", "money rain", "friend", "arrow up",
         "arrow down", "check", "cross", "globe", "pizza", "shield", "trophy"]
PROP_WORDS = {"coins": "coin", "money": "cash", "dollar": "cash", "dollars": "cash", "bill": "cash", "bills": "cash",
              "banknote": "cash", "banknotes": "cash", "euros": "cash", "salary": "cash", "paycheck": "cash",
              "bag of money": "money bag", "moneybag": "money bag", "savings": "piggy bank", "piggy": "piggy bank",
              "card": "credit card", "debt": "credit card", "loan": "credit card", "bank building": "bank",
              "home": "house", "mortgage": "house", "rent": "house", "apartment": "house", "smartphone": "phone",
              "computer": "laptop", "time": "clock", "watch": "clock", "years": "calendar", "date": "calendar",
              "growth": "chart up", "stocks up": "chart up", "graph up": "chart up", "investing": "chart up",
              "stocks": "chart up", "crash": "chart down", "graph down": "chart down", "loss": "chart down",
              "gold bar": "gold", "gold bars": "gold", "job": "briefcase", "work bag": "briefcase", "shopping": "cart",
              "shopping cart": "cart", "present": "gift", "idea": "lightbulb", "bulb": "lightbulb", "?": "question",
              "question mark": "question", "!": "exclamation", "warning": "exclamation", "love": "heart",
              "burn": "fire", "burning": "fire", "security": "lock", "safe": "lock", "bill paper": "receipt",
              "tax": "receipt", "taxes": "receipt", "invoice": "receipt", "latte": "coffee", "cup": "coffee",
              "raining money": "money rain", "rich": "money rain", "jackpot": "money rain", "lottery": "money rain",
              "person": "friend", "neighbor": "friend", "neighbour": "friend", "boss": "friend", "partner": "friend",
              "up": "arrow up", "rise": "arrow up", "down": "arrow down", "fall": "arrow down", "yes": "check",
              "correct": "check", "no": "cross", "wrong": "cross", "world": "globe", "earth": "globe", "food": "pizza",
              "insurance": "shield", "protection": "shield", "award": "trophy", "winner": "trophy"}

INK = (24, 24, 28)
PAPER = (247, 243, 234)
GREEN = (76, 175, 96)
GOLD = (242, 193, 78)
RED = (226, 82, 72)
BLUE = (80, 140, 220)
GREY = (200, 196, 188)
WHITE = (255, 255, 255)


@dataclass
class Scene:
    pose: str = "stand"
    face: str = ""
    props: list[str] = field(default_factory=list)
    text: str = ""
    bg: str = ""  # vacío = lo elige la app (auto_bg) para que los vídeos no repitan siempre el mismo sitio
    friend: bool = False
    threats: list[str] = field(default_factory=list)  # siluetas de amenaza: zombie, shadow, creature
    dark: bool = False  # escena a oscuras: solo se ve lo que alumbra la linterna
    fx: set = field(default_factory=set)  # clima y luz: fog, storm, snow, flicker


def parse(spec: str) -> Scene:
    """Convierte la marca [VISUAL: ...] en una escena. Tolera mayúsculas, comas, barras y palabras sueltas."""
    sc = Scene()
    quoted = re.findall(r"[\"“”«»]([^\"“”«»]{1,40})[\"“”«»]", spec)
    if quoted:
        sc.text = quoted[0].strip().upper()
    rest = re.sub(r"[\"“”«»][^\"“”«»]*[\"“”«»]", " ", spec).lower()
    parts = [p.strip() for p in re.split(r"[|,;/]+", rest) if p.strip()]
    pose_set = face_set = bg_set = False
    for part in parts:
        part = re.sub(r"^(pose|face|bg|background|props?|text)\s*:\s*", "", part)
        count = 1
        m = re.match(r"^(\d+)\s*x?\s+(.+)$", part)
        if m:
            count, part = min(int(m.group(1)), 5), m.group(2)
        # frase entera primero, después palabra a palabra
        tokens = [part] + ([] if len(part.split()) == 1 else part.split())
        for tok in tokens:
            tok = tok.strip(" .:-")
            if not tok:
                continue
            fxw = FX_WORDS.get(tok)
            if fxw:
                sc.fx.add(fxw)
                if tok == part:
                    break
                continue
            th = THREAT_WORDS.get(tok) or (THREAT_WORDS.get(tok[:-1]) if tok.endswith("s") else None)
            if th:
                if len(sc.threats) < 4:
                    sc.threats += [th] * max(1, min(count, 4 - len(sc.threats)))
                if tok == part:
                    break
                continue
            if tok in DARK_WORDS:  # marca la escena a oscuras y sigue ("dark" también elige el fondo de noche)
                sc.dark = True
            if not pose_set and (tok in POSES or tok in POSE_WORDS):
                sc.pose, pose_set = POSE_WORDS.get(tok, tok), True
                if tok == part:
                    break
                continue
            if not face_set and (tok in FACES or tok in FACE_WORDS):
                sc.face, face_set = FACE_WORDS.get(tok, tok), True
                if tok == part:
                    break
                continue
            if (not bg_set or (sc.dark and sc.bg == "night" and tok not in DARK_WORDS)) and (tok in BACKGROUNDS or tok in BG_WORDS):
                sc.bg, bg_set = BG_WORDS.get(tok, tok), True
                if tok == part:
                    break
                continue
            prop = tok if tok in PROPS else PROP_WORDS.get(tok)
            if prop is None and tok.endswith("s"):
                prop = tok[:-1] if tok[:-1] in PROPS else PROP_WORDS.get(tok[:-1])
            if prop and tok != part and tok in WEAK_WORDS and tok not in PROPS:
                prop = None
            if prop:
                if prop == "friend":
                    sc.friend = True
                elif len(set(sc.props)) < 4:
                    sc.props += [prop] * (count if prop == "coin" or prop == "cash" or prop == "gold" else 1)
                if tok == part:
                    break
    if sc.pose == "hold" and not sc.props:
        sc.props = ["money bag"]
    return sc


DEFAULT_FACE = {"cheer": "happy", "wave": "happy", "point": "happy", "present": "happy", "hold": "happy",
                "shocked": "shocked", "sad": "sad", "facepalm": "sad", "shrug": "worried", "run": "worried"}


def default_face_guess(sc: Scene) -> str:
    return sc.face or DEFAULT_FACE.get(sc.pose, "neutral")


# --------------------------------------------------------------------------- utilidades de dibujo
def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def _back(t: float) -> float:
    """Sale con un pequeño rebote (pop)."""
    t = max(0.0, min(1.0, t))
    c = 1.9
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def _dir(a: float) -> tuple[float, float]:
    r = math.radians(a)
    return math.sin(r), math.cos(r)


def _line(d: ImageDraw.ImageDraw, pts, w: float, fill=INK) -> None:
    pts = [(float(x), float(y)) for x, y in pts]
    d.line(pts, fill=fill, width=max(1, int(w)), joint="curve")
    r = w / 2
    for x, y in (pts[0], pts[-1]):
        d.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def _font(size: int, family: str = "") -> ImageFont.FreeTypeFont:
    if load_font:
        try:
            return load_font(family or "Arial Black", size, bold=True)
        except Exception:
            pass
    for f in ("/System/Library/Fonts/Supplemental/Arial Black.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _rrect(d, box, r, fill=None, outline=INK, width=6):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)


# --------------------------------------------------------------------------- objetos
# --------------------------------------------------------------------------- biblioteca ampliada de objetos e iconos
EXTRA_PROPS = [
    # dinero y finanzas
    "bitcoin", "euro", "coin stack", "percent", "pie chart", "bar chart", "candles", "calculator", "vault", "atm", "price tag", "sale",
    "envelope", "contract", "scale", "hourglass", "target", "key", "magnifier", "scissors", "gavel", "diamond", "crown", "medal",
    "flag", "dice", "umbrella", "ticker", "coupon", "treasure", "money wings", "money tree", "bomb", "chain", "ladder", "stairs",
    "map", "compass", "id card", "dollar", "euro sign", "plus", "minus",
    # casa, transporte y viajes
    "bed", "sofa", "tv", "door", "trash", "box", "truck", "bus", "train", "plane", "bicycle", "boat", "gas pump", "traffic light",
    "suitcase", "passport", "tent", "palm",
    # trabajo y tecnología
    "monitor", "bell", "wifi", "battery", "cloud", "gear", "folder", "document", "pencil", "book", "graduation", "backpack",
    "wrench", "hammer", "clipboard", "megaphone", "camera", "microphone", "headphones", "gamepad", "play", "newspaper",
    # salud y comida
    "pill", "medical", "dumbbell", "apple", "burger", "cake", "ice cream", "groceries", "bread",
    # naturaleza y tiempo
    "sun", "moon", "star", "rain cloud", "lightning", "snowflake", "tree", "flower", "alarm",
    # emojis e iconos
    "thumbs up", "thumbs down", "emoji smile", "emoji cry", "emoji angry", "emoji shock", "emoji love", "emoji cool", "emoji laugh", "skull", "hundred",
    "eyes", "speech", "party", "sparkles", "boom", "stop", "warning", "ban", "infinity", "balloons", "baby", "ring", "broken heart",
]

PROPS.extend(EXTRA_PROPS)
SKIN = (250, 205, 120)
BROWN = (160, 112, 72)
STEEL = (150, 158, 172)
SKY = (130, 196, 240)
ORANGE = (240, 150, 50)
PINK = (246, 160, 180)
PURPLE = (130, 100, 180)


def _extra_prop(name: str, d: ImageDraw.ImageDraw, u: float, w: int, accent) -> bool:
    """Dibuja uno de los objetos extra en el lienzo 0..100. Devuelve True si hay que voltearlo en vertical."""
    B = lambda x0, y0, x1, y1: (x0 * u, y0 * u, x1 * u, y1 * u)
    def P(*xy):
        if xy and isinstance(xy[0], (tuple, list)):
            return [(a * u, b * u) for a, b in xy]
        return [(xy[i] * u, xy[i + 1] * u) for i in range(0, len(xy), 2)]

    def E(x0, y0, x1, y1, f):
        d.ellipse(B(x0, y0, x1, y1), fill=f, outline=INK, width=w)

    def R(x0, y0, x1, y1, f, r=5):
        d.rounded_rectangle(B(x0, y0, x1, y1), radius=r * u, fill=f, outline=INK, width=w)

    def G(pts, f):
        p = P(*pts)
        d.polygon(p, fill=f)
        d.line(p + [p[0]], fill=INK, width=w, joint="curve")

    def L(pts, c=INK, wd=None):
        d.line(P(*pts), fill=c, width=int((wd or 3.2) * u), joint="curve")

    def T(s, x, y, size, c=INK):
        d.text((x * u, y * u), s, font=_font(int(size * u)), fill=c, anchor="mm")

    def face(f=(255, 205, 60)):
        E(8, 8, 92, 92, f)

    if name == "bitcoin":
        E(12, 12, 88, 88, (247, 147, 26))
        T("B", 50, 52, 52, WHITE)
        L([(44, 24), (44, 32)], WHITE, 4)
        L([(56, 24), (56, 32)], WHITE, 4)
        L([(44, 70), (44, 78)], WHITE, 4)
        L([(56, 70), (56, 78)], WHITE, 4)
    elif name in ("euro", "euro sign"):
        if name == "euro":
            E(12, 12, 88, 88, GOLD)
            d.ellipse(B(24, 24, 76, 76), outline=(200, 150, 40), width=max(1, w // 2))
            T("€", 50, 52, 46)
        else:
            T("€", 50, 52, 96, BLUE)
    elif name == "coin stack":
        for k in range(6):
            y = 78 - k * 11
            E(22, y - 8, 78, y + 8, GOLD)
        T("$", 50, 28, 22)
    elif name == "percent":
        E(8, 8, 92, 92, BLUE)
        T("%", 50, 52, 56, WHITE)
    elif name == "pie chart":
        E(10, 10, 90, 90, WHITE)
        for a0, a1, c in ((-90, 40, GREEN), (40, 150, BLUE), (150, 270, GOLD)):
            d.pieslice(B(10, 10, 90, 90), a0, a1, fill=c, outline=INK, width=w)
        L([(50, 50), (50, 10)], INK, 2.4)
    elif name == "bar chart":
        R(6, 6, 94, 94, WHITE, 6)
        for k, (h, c) in enumerate(((30, BLUE), (48, GREEN), (38, GOLD), (66, RED))):
            R(16 + k * 19, 84 - h, 28 + k * 19, 84, c, 2)
        L([(12, 85), (88, 85)], INK, 2.4)
    elif name == "candles":
        R(6, 6, 94, 94, (38, 42, 60), 6)
        for x, top, bot, c, wt, wb in ((20, 52, 72, RED, 44, 80), (36, 40, 60, GREEN, 30, 68), (52, 56, 78, RED, 48, 86), (68, 30, 54, GREEN, 20, 62), (82, 20, 40, GREEN, 12, 46)):
            L([(x, wt), (x, wb)], (230, 230, 236), 2)
            d.rectangle(B(x - 5, top, x + 5, bot), fill=c, outline=INK)
    elif name == "calculator":
        R(20, 6, 80, 94, (70, 76, 92))
        R(27, 13, 73, 32, (186, 232, 196), 3)
        for r_ in range(4):
            for c_ in range(3):
                R(28 + c_ * 16, 40 + r_ * 12, 40 + c_ * 16, 49 + r_ * 12, ORANGE if c_ == 2 else (210, 214, 224), 2)
    elif name == "vault":
        R(8, 10, 92, 90, (130, 140, 156))
        E(22, 22, 78, 78, (176, 184, 196))
        E(38, 38, 62, 62, GOLD)
        for a in range(0, 360, 60):
            dx, dy = _dir(a)
            L([(50 + dx * 12, 50 + dy * 12), (50 + dx * 30, 50 + dy * 30)], INK, 2.4)
        R(84, 40, 94, 60, STEEL, 2)
    elif name == "atm":
        R(20, 6, 80, 94, (200, 204, 212))
        R(27, 14, 73, 40, (40, 80, 120), 3)
        R(30, 50, 70, 56, INK, 2)
        for r_ in range(2):
            for c_ in range(3):
                E(32 + c_ * 14, 62 + r_ * 10, 40 + c_ * 14, 70 + r_ * 10, (120, 126, 140))
        R(34, 80, 66, 88, GREEN, 2)
    elif name in ("price tag", "sale"):
        col = (250, 214, 90) if name == "price tag" else RED
        G([(8, 50), (32, 18), (92, 18), (92, 82), (32, 82)], col)
        E(20, 44, 32, 56, WHITE)
        T("$" if name == "price tag" else "%", 62, 50, 38, INK if name == "price tag" else WHITE)
    elif name == "envelope":
        R(6, 22, 94, 80, WHITE)
        L([(6, 24), (50, 56), (94, 24)], INK, 3)
        E(72, 10, 94, 32, RED)
    elif name == "contract":
        R(20, 6, 80, 94, WHITE)
        for k in range(4):
            L([(30, 22 + k * 11), (70, 22 + k * 11)], (170, 176, 190), 2.4)
        L([(30, 76), (38, 66), (44, 78), (52, 64), (60, 76)], BLUE, 2.4)
        E(60, 68, 76, 88, RED)
    elif name == "scale":
        L([(50, 18), (50, 84)], INK, 4)
        L([(16, 28), (84, 28)], INK, 4)
        R(32, 84, 68, 92, STEEL, 2)
        for x in (16, 84):
            L([(x, 28), (x - 10, 56)], INK, 2)
            L([(x, 28), (x + 10, 56)], INK, 2)
            d.pieslice(B(x - 16, 44, x + 16, 70), 0, 180, fill=GOLD, outline=INK, width=w)
    elif name == "hourglass":
        R(18, 6, 82, 14, BROWN, 2)
        R(18, 86, 82, 94, BROWN, 2)
        G([(24, 14), (76, 14), (52, 50)], (236, 226, 190))
        G([(52, 50), (24, 86), (76, 86)], (236, 214, 150))
        G([(34, 18), (66, 18), (52, 40)], GOLD)
    elif name == "target":
        for r_, c in ((46, RED), (36, WHITE), (26, RED), (16, WHITE), (7, RED)):
            E(50 - r_, 50 - r_, 50 + r_, 50 + r_, c)
        L([(50, 50), (88, 12)], BROWN, 3.4)
        G([(80, 8), (92, 8), (92, 20)], RED)
    elif name == "key":
        E(10, 30, 46, 66, GOLD)
        E(22, 42, 34, 54, (0, 0, 0, 0))
        d.ellipse(B(22, 42, 34, 54), outline=INK, width=w)
        R(44, 42, 92, 54, GOLD, 2)
        R(70, 54, 78, 66, GOLD, 1)
        R(82, 54, 90, 64, GOLD, 1)
    elif name == "magnifier":
        L([(58, 58), (88, 88)], BROWN, 9)
        E(10, 10, 66, 66, (210, 236, 252))
        d.arc(B(18, 18, 58, 58), 200, 260, fill=WHITE, width=int(3 * u))
    elif name == "scissors":
        L([(26, 72), (64, 20)], STEEL, 7)
        L([(26, 28), (64, 80)], STEEL, 7)
        d.ellipse(B(10, 62, 34, 86), outline=RED, width=int(5 * u))
        d.ellipse(B(10, 14, 34, 38), outline=RED, width=int(5 * u))
        E(46, 46, 54, 54, INK)
    elif name == "gavel":
        G([(18, 22), (48, 8), (62, 34), (32, 48)], BROWN)
        L([(48, 36), (84, 80)], (190, 140, 90), 7)
        R(56, 84, 94, 94, STEEL, 2)
    elif name == "diamond":
        G([(16, 36), (32, 14), (68, 14), (84, 36), (50, 88)], (120, 200, 240))
        L([(16, 36), (84, 36)], INK, 2)
        L([(32, 14), (40, 36), (50, 88)], INK, 1.6)
        L([(68, 14), (60, 36), (50, 88)], INK, 1.6)
    elif name == "crown":
        G([(10, 72), (10, 26), (32, 50), (50, 18), (68, 50), (90, 26), (90, 72)], GOLD)
        R(10, 72, 90, 86, (214, 160, 40), 3)
        for x, c in ((30, RED), (50, BLUE), (70, GREEN)):
            E(x - 5, 74, x + 5, 84, c)
    elif name == "medal":
        G([(30, 6), (46, 6), (54, 46), (38, 46)], RED)
        G([(70, 6), (54, 6), (46, 46), (62, 46)], BLUE)
        E(22, 38, 78, 94, GOLD)
        T("1", 50, 66, 34)
    elif name == "flag":
        L([(24, 8), (24, 94)], INK, 4)
        G([(24, 12), (88, 12), (76, 32), (88, 52), (24, 52)], RED)
    elif name == "dice":
        R(14, 14, 86, 86, WHITE, 10)
        for x, y in ((32, 32), (68, 32), (50, 50), (32, 68), (68, 68)):
            E(x - 6, y - 6, x + 6, y + 6, INK)
    elif name == "umbrella":
        for k, c in enumerate((RED, WHITE, RED, WHITE, RED)):
            d.pieslice(B(6, 14, 94, 100), 180 + k * 36, 216 + k * 36, fill=c, outline=INK, width=w)
        L([(50, 58), (50, 84), (60, 90), (66, 84)], INK, 3.4)
    elif name == "ticker":
        R(4, 30, 96, 70, (22, 26, 40), 5)
        for k, c in enumerate((GREEN, RED, GREEN, GREEN, RED)):
            L([(12 + k * 17, 50), (22 + k * 17, 50)], c, 4)
        G([(14, 38), (20, 38), (17, 33)], GREEN)
    elif name == "coupon":
        R(6, 26, 94, 74, (250, 214, 90), 6)
        for y in (26, 74):
            E(44, y - 6, 56, y + 6, (0, 0, 0, 0))
        for k in range(6):
            L([(34, 32 + k * 7), (34, 36 + k * 7)], INK, 2)
        T("%", 66, 50, 36)
    elif name == "treasure":
        R(10, 42, 90, 88, BROWN)
        d.pieslice(B(10, 14, 90, 70), 180, 360, fill=(190, 136, 84), outline=INK, width=w)
        L([(10, 42), (90, 42)], INK, 3)
        R(42, 36, 58, 56, GOLD, 3)
        for x in (20, 36, 52, 66):
            E(x, 28, x + 14, 42, GOLD)
    elif name == "money wings":
        G([(34, 50), (6, 22), (10, 54), (4, 70), (34, 62)], WHITE)
        G([(66, 50), (94, 22), (90, 54), (96, 70), (66, 62)], WHITE)
        R(28, 34, 72, 66, GREEN, 4)
        E(42, 42, 58, 58, (150, 215, 160))
    elif name == "money tree":
        R(44, 56, 56, 94, BROWN, 2)
        E(10, 6, 90, 66, (90, 168, 96))
        for x, y in ((28, 24), (52, 16), (68, 34), (38, 44), (58, 50), (22, 46)):
            E(x - 6, y - 6, x + 6, y + 6, GOLD)
    elif name == "bomb":
        E(16, 30, 80, 94, (44, 48, 60))
        L([(70, 38), (80, 24), (90, 22)], BROWN, 3.4)
        G([(90, 10), (94, 20), (86, 18)], ORANGE)
        d.arc(B(26, 40, 52, 66), 190, 270, fill=(150, 156, 170), width=int(3 * u))
    elif name == "chain":
        for k in range(3):
            x = 8 + k * 26
            d.rounded_rectangle(B(x, 36 + (k % 2) * 4, x + 38, 64 - (k % 2) * 4), radius=14 * u, outline=STEEL, width=int(7 * u))
    elif name == "ladder":
        L([(30, 6), (22, 94)], BROWN, 6)
        L([(70, 6), (78, 94)], BROWN, 6)
        for k in range(6):
            y = 18 + k * 14
            L([(27 - k * 0.5, y), (73 + k * 0.5, y)], (190, 140, 90), 5)
    elif name == "stairs":
        G([(6, 90), (6, 70), (28, 70), (28, 52), (50, 52), (50, 34), (72, 34), (72, 16), (94, 16), (94, 90)], (200, 204, 214))
        L([(14, 60), (80, 6)], GREEN, 4)
        G([(80, 2), (92, 6), (84, 16)], GREEN)
    elif name == "map":
        G([(6, 24), (36, 14), (64, 24), (94, 14), (94, 76), (64, 86), (36, 76), (6, 86)], (240, 226, 190))
        L([(36, 14), (36, 76)], INK, 1.6)
        L([(64, 24), (64, 86)], INK, 1.6)
        L([(14, 66), (30, 50), (50, 58), (70, 36)], RED, 2.4)
        L([(66, 28), (78, 40)], RED, 4)
        L([(78, 28), (66, 40)], RED, 4)
    elif name == "compass":
        E(8, 8, 92, 92, WHITE)
        G([(50, 16), (60, 50), (40, 50)], RED)
        G([(50, 84), (60, 50), (40, 50)], (200, 204, 214))
        E(46, 46, 54, 54, INK)
    elif name == "id card":
        R(6, 20, 94, 80, WHITE, 6)
        E(14, 30, 40, 56, (200, 204, 214))
        for k in range(3):
            L([(48, 34 + k * 10), (86, 34 + k * 10)], (170, 176, 190), 2.6)
    elif name == "dollar":
        T("$", 50, 52, 100, GREEN)
    elif name == "plus":
        E(8, 8, 92, 92, GREEN)
        L([(50, 26), (50, 74)], WHITE, 11)
        L([(26, 50), (74, 50)], WHITE, 11)
    elif name == "minus":
        E(8, 8, 92, 92, RED)
        L([(26, 50), (74, 50)], WHITE, 11)
    # casa, transporte y viajes
    elif name == "bed":
        R(6, 56, 94, 80, (90, 120, 200), 4)
        R(6, 32, 16, 92, BROWN, 2)
        R(84, 44, 94, 92, BROWN, 2)
        R(18, 44, 44, 58, WHITE, 6)
        R(44, 50, 88, 62, (120, 150, 220), 3)
    elif name == "sofa":
        R(10, 30, 90, 66, (200, 110, 100), 10)
        R(4, 46, 24, 80, (180, 90, 84), 8)
        R(76, 46, 96, 80, (180, 90, 84), 8)
        R(22, 52, 78, 78, (214, 126, 116), 6)
        L([(18, 88), (18, 94)], INK, 4)
        L([(82, 88), (82, 94)], INK, 4)
    elif name == "tv":
        R(6, 14, 94, 76, (50, 54, 66), 5)
        R(12, 20, 88, 70, (120, 180, 230), 3)
        L([(34, 90), (66, 90)], INK, 4)
        L([(50, 76), (50, 90)], INK, 4)
    elif name == "door":
        R(24, 6, 76, 94, BROWN, 3)
        R(32, 14, 68, 42, (190, 140, 90), 2)
        R(32, 52, 68, 86, (190, 140, 90), 2)
        E(62, 52, 70, 60, GOLD)
    elif name == "trash":
        R(16, 16, 84, 28, STEEL, 3)
        G([(22, 28), (78, 28), (72, 92), (28, 92)], (130, 140, 150))
        for x in (38, 50, 62):
            L([(x, 38), (x, 82)], (90, 96, 108), 2.4)
    elif name == "box":
        R(10, 26, 90, 88, (200, 160, 110), 3)
        R(40, 26, 60, 88, (232, 204, 150), 0)
        G([(10, 26), (30, 12), (70, 12), (90, 26)], (216, 176, 124))
    elif name == "truck":
        R(4, 28, 62, 70, WHITE, 3)
        G([(62, 40), (80, 40), (94, 56), (94, 70), (62, 70)], BLUE)
        R(70, 46, 84, 56, (200, 226, 245), 2)
        for x in (24, 78):
            E(x - 9, 62, x + 9, 80, (50, 54, 66))
    elif name == "bus":
        R(4, 22, 96, 76, (250, 204, 40), 8)
        for k in range(4):
            R(10 + k * 21, 30, 26 + k * 21, 48, (200, 226, 245), 2)
        for x in (24, 76):
            E(x - 9, 66, x + 9, 84, (50, 54, 66))
    elif name == "train":
        R(10, 14, 90, 78, BLUE, 12)
        R(18, 24, 82, 50, (200, 226, 245), 5)
        E(24, 58, 36, 70, GOLD)
        E(64, 58, 76, 70, GOLD)
        L([(10, 90), (90, 90)], INK, 3)
        E(22, 78, 38, 92, (60, 64, 76))
        E(62, 78, 78, 92, (60, 64, 76))
    elif name == "plane":
        E(4, 38, 96, 62, WHITE)
        G([(46, 46), (24, 6), (40, 6), (66, 46)], (216, 220, 230))
        G([(46, 54), (24, 94), (40, 94), (66, 54)], (216, 220, 230))
        G([(10, 44), (2, 24), (16, 24), (26, 44)], RED)
        for x in (60, 70, 80):
            E(x, 44, x + 6, 50, SKY)
    elif name == "bicycle":
        d.ellipse(B(6, 48, 40, 82), outline=INK, width=int(4 * u))
        d.ellipse(B(60, 48, 94, 82), outline=INK, width=int(4 * u))
        L([(23, 65), (42, 40), (66, 40), (77, 65)], RED, 3.6)
        L([(42, 40), (50, 65), (23, 65)], RED, 3.6)
        L([(62, 40), (66, 28), (76, 28)], INK, 3.6)
        L([(38, 38), (48, 38)], INK, 4.4)
    elif name == "boat":
        G([(8, 66), (92, 66), (78, 86), (22, 86)], (200, 70, 60))
        L([(50, 10), (50, 66)], INK, 3.4)
        G([(52, 12), (86, 58), (52, 58)], WHITE)
        G([(48, 22), (20, 58), (48, 58)], (236, 236, 244))
    elif name == "gas pump":
        R(18, 14, 62, 92, RED, 4)
        R(24, 22, 56, 44, (180, 230, 190), 2)
        L([(62, 36), (78, 36), (82, 58), (82, 72)], INK, 4)
        R(76, 70, 90, 80, INK, 2)
        R(10, 88, 70, 94, STEEL, 2)
    elif name == "traffic light":
        R(32, 4, 68, 96, (60, 64, 76), 8)
        E(40, 10, 60, 30, RED)
        E(40, 40, 60, 60, GOLD)
        E(40, 70, 60, 90, GREEN)
    elif name == "suitcase":
        d.arc(B(34, 6, 66, 40), 180, 360, fill=INK, width=int(4 * u))
        R(8, 26, 92, 88, (190, 90, 70), 8)
        R(20, 26, 28, 88, (150, 64, 50), 0)
        R(72, 26, 80, 88, (150, 64, 50), 0)
        R(44, 52, 56, 62, GOLD, 2)
    elif name == "passport":
        R(20, 6, 80, 94, (40, 70, 130), 4)
        E(32, 24, 68, 60, GOLD)
        L([(32, 42), (68, 42)], (40, 70, 130), 2)
        L([(50, 24), (50, 60)], (40, 70, 130), 2)
        L([(34, 76), (66, 76)], GOLD, 3)
    elif name == "tent":
        G([(6, 88), (50, 14), (94, 88)], ORANGE)
        G([(50, 14), (50, 88), (34, 88)], (214, 120, 30))
        G([(50, 44), (64, 88), (36, 88)], (60, 40, 30))
        L([(4, 90), (96, 90)], INK, 3)
    elif name == "palm":
        L([(50, 94), (46, 60), (54, 36)], BROWN, 8)
        for dx, dy in ((-34, 4), (-24, -16), (0, -24), (24, -16), (36, 6)):
            G([(54, 36), (54 + dx * 0.5, 36 + dy - 8), (54 + dx, 36 + dy), (54 + dx * 0.5, 36 + dy + 6)], (70, 150, 80))
    # trabajo y tecnología
    elif name == "monitor":
        R(6, 12, 94, 70, (60, 64, 76), 5)
        R(12, 18, 88, 64, (120, 190, 240), 3)
        R(42, 70, 58, 82, STEEL, 0)
        R(28, 82, 72, 90, STEEL, 3)
    elif name == "bell":
        G([(22, 70), (28, 42), (38, 24), (62, 24), (72, 42), (78, 70)], GOLD)
        R(16, 68, 84, 76, (214, 160, 40), 3)
        E(42, 74, 58, 90, (214, 160, 40))
        E(44, 14, 56, 26, (214, 160, 40))
    elif name == "wifi":
        for r_ in (42, 30, 18):
            d.arc(B(50 - r_, 74 - r_, 50 + r_, 74 + r_), 225, 315, fill=BLUE, width=int(7 * u))
        E(43, 68, 57, 82, BLUE)
    elif name == "battery":
        R(8, 28, 84, 72, WHITE, 6)
        R(84, 40, 94, 60, WHITE, 2)
        R(14, 34, 40, 66, GREEN, 3)
        R(44, 34, 56, 66, GREEN, 3)
    elif name == "cloud":
        for x0, y0, x1, y1 in ((8, 44, 50, 84), (30, 20, 76, 70), (52, 40, 94, 84), (14, 56, 90, 86)):
            d.ellipse(B(x0, y0, x1, y1), fill=(236, 240, 248), outline=INK, width=w)
        d.rounded_rectangle(B(18, 50, 84, 84), radius=12 * u, fill=(236, 240, 248))
    elif name == "gear":
        pts = []
        for k in range(32):
            a = math.radians(k * 11.25)
            rr = 46 if (k // 2) % 2 == 0 else 36
            pts += [50 + math.cos(a) * rr, 50 + math.sin(a) * rr]
        G(pts, STEEL)
        E(34, 34, 66, 66, WHITE)
    elif name == "folder":
        G([(6, 22), (36, 22), (44, 32), (94, 32), (94, 84), (6, 84)], (250, 204, 80))
        R(6, 38, 94, 84, (252, 220, 120), 4)
    elif name == "document":
        G([(20, 6), (62, 6), (80, 24), (80, 94), (20, 94)], WHITE)
        G([(62, 6), (62, 24), (80, 24)], (200, 204, 214))
        for k in range(5):
            L([(30, 38 + k * 11), (70, 38 + k * 11)], (170, 176, 190), 2.4)
    elif name == "pencil":
        G([(14, 86), (22, 64), (72, 14), (88, 30), (38, 80)], (250, 214, 60))
        G([(14, 86), (22, 64), (38, 80)], (240, 210, 170))
        G([(72, 14), (80, 6), (94, 20), (88, 30)], PINK)
    elif name == "book":
        R(14, 10, 84, 90, (70, 110, 190), 4)
        R(18, 14, 84, 86, (96, 136, 214), 3)
        R(26, 24, 70, 40, WHITE, 2)
        L([(26, 74), (70, 74)], WHITE, 3)
    elif name == "graduation":
        G([(50, 22), (96, 42), (50, 62), (4, 42)], INK)
        G([(24, 54), (24, 74), (50, 84), (76, 74), (76, 54), (50, 66)], (50, 54, 66))
        L([(88, 44), (88, 72)], GOLD, 3)
        E(84, 70, 92, 82, GOLD)
    elif name == "backpack":
        R(24, 20, 76, 94, (210, 100, 70), 12)
        R(34, 58, 66, 84, (236, 140, 100), 4)
        d.arc(B(38, 4, 62, 32), 180, 360, fill=INK, width=int(4 * u))
        L([(24, 40), (14, 70)], INK, 4)
        L([(76, 40), (86, 70)], INK, 4)
    elif name == "wrench":
        L([(24, 78), (64, 38)], STEEL, 12)
        E(52, 10, 90, 48, STEEL)
        d.rectangle(B(66, 8, 100, 28), fill=(0, 0, 0, 0))
        E(14, 68, 34, 88, STEEL)
    elif name == "hammer":
        L([(30, 90), (60, 38)], BROWN, 9)
        R(34, 14, 90, 36, STEEL, 3)
        R(34, 14, 48, 36, (110, 118, 132), 3)
    elif name == "clipboard":
        R(18, 10, 82, 94, BROWN, 5)
        R(24, 20, 76, 88, WHITE, 2)
        R(36, 4, 64, 22, STEEL, 3)
        for k in range(4):
            L([(34, 38 + k * 12), (68, 38 + k * 12)], (170, 176, 190), 2.4)
            L([(28, 38 + k * 12), (31, 41 + k * 12)], GREEN, 2.4)
    elif name == "megaphone":
        G([(10, 38), (50, 24), (50, 76), (10, 62)], RED)
        G([(50, 14), (86, 8), (86, 92), (50, 86)], (240, 120, 100))
        R(18, 62, 36, 92, INK, 3)
        for a in (-24, 0, 24):
            dx, dy = _dir(90 + a)
            L([(90, 50), (90 + dx * 6, 50 + dy * 6)], INK, 2.4)
    elif name == "camera":
        R(6, 28, 94, 84, (70, 74, 86), 8)
        R(30, 18, 52, 30, (70, 74, 86), 3)
        E(30, 36, 70, 76, (170, 200, 230))
        E(40, 46, 60, 66, (60, 100, 150))
        E(78, 36, 88, 46, GOLD)
    elif name == "microphone":
        R(36, 6, 64, 52, STEEL, 14)
        for k in range(3):
            L([(40, 18 + k * 10), (60, 18 + k * 10)], (110, 118, 132), 2)
        d.arc(B(26, 28, 74, 68), 0, 180, fill=INK, width=int(4 * u))
        L([(50, 68), (50, 88)], INK, 4)
        L([(34, 90), (66, 90)], INK, 4)
    elif name == "headphones":
        d.arc(B(14, 12, 86, 84), 180, 360, fill=INK, width=int(7 * u))
        R(8, 46, 30, 84, RED, 8)
        R(70, 46, 92, 84, RED, 8)
    elif name == "gamepad":
        R(4, 28, 96, 76, (70, 74, 96), 20)
        L([(24, 44), (24, 62)], WHITE, 5)
        L([(15, 53), (33, 53)], WHITE, 5)
        E(66, 42, 76, 52, RED)
        E(78, 52, 88, 62, BLUE)
    elif name == "play":
        R(4, 22, 96, 78, RED, 18)
        G([(42, 36), (42, 64), (66, 50)], WHITE)
    elif name == "newspaper":
        R(8, 12, 92, 88, WHITE, 3)
        R(14, 18, 86, 32, INK, 1)
        R(14, 38, 44, 62, (170, 200, 230), 1)
        for k in range(4):
            L([(50, 40 + k * 9), (86, 40 + k * 9)], (170, 176, 190), 2.4)
            L([(14, 68 + k * 5), (86, 68 + k * 5)], (190, 194, 206), 2)
    # salud y comida
    elif name == "pill":
        R(8, 32, 54, 68, RED, 18)
        R(46, 32, 92, 68, WHITE, 18)
        L([(50, 34), (50, 66)], INK, 2.4)
    elif name == "medical":
        R(8, 8, 92, 92, WHITE, 10)
        G([(38, 18), (62, 18), (62, 38), (82, 38), (82, 62), (62, 62), (62, 82), (38, 82), (38, 62), (18, 62), (18, 38), (38, 38)], RED)
    elif name == "dumbbell":
        L([(22, 50), (78, 50)], STEEL, 6)
        R(8, 30, 24, 70, INK, 4)
        R(76, 30, 92, 70, INK, 4)
        R(22, 38, 32, 62, (70, 74, 86), 3)
        R(68, 38, 78, 62, (70, 74, 86), 3)
    elif name == "apple":
        E(14, 26, 54, 90, RED)
        E(46, 26, 86, 90, RED)
        d.ellipse(B(20, 30, 80, 90), fill=RED)
        L([(50, 30), (52, 12)], BROWN, 4)
        G([(54, 16), (76, 8), (68, 28)], GREEN)
    elif name == "burger":
        d.pieslice(B(12, 10, 88, 66), 180, 360, fill=(220, 160, 90), outline=INK, width=w)
        R(8, 40, 92, 52, GREEN, 4)
        R(12, 50, 88, 64, (130, 80, 56), 5)
        R(8, 62, 92, 72, GOLD, 3)
        R(12, 70, 88, 86, (220, 160, 90), 6)
    elif name == "cake":
        R(12, 46, 88, 90, (240, 190, 200), 6)
        R(12, 46, 88, 62, WHITE, 6)
        R(30, 28, 70, 46, (250, 220, 150), 4)
        L([(50, 12), (50, 28)], INK, 2.4)
        G([(50, 4), (55, 12), (45, 12)], ORANGE)
    elif name == "ice cream":
        G([(30, 48), (70, 48), (50, 94)], (220, 170, 100))
        E(24, 18, 76, 58, PINK)
        E(30, 8, 70, 38, (250, 236, 200))
    elif name == "groceries":
        G([(20, 38), (80, 38), (74, 94), (26, 94)], (200, 160, 110))
        G([(30, 40), (36, 10), (44, 40)], GREEN)
        R(46, 14, 60, 40, (250, 214, 90), 2)
        E(60, 18, 78, 40, RED)
        L([(40, 56), (60, 56)], (160, 120, 80), 2.4)
    elif name == "bread":
        R(8, 34, 92, 82, (220, 160, 90), 20)
        for x in (28, 50, 72):
            L([(x - 4, 44), (x + 4, 58)], (250, 214, 150), 4)
    # naturaleza y tiempo
    elif name == "sun":
        for a in range(0, 360, 30):
            dx, dy = _dir(a)
            L([(50 + dx * 34, 50 + dy * 34), (50 + dx * 46, 50 + dy * 46)], (250, 180, 40), 5)
        E(22, 22, 78, 78, (255, 214, 60))
    elif name == "moon":
        E(14, 10, 86, 90, (252, 236, 150))
        d.ellipse(B(40, 4, 106, 84), fill=(0, 0, 0, 0))
        d.arc(B(14, 10, 86, 90), 90, 270, fill=INK, width=w)
    elif name == "star":
        pts = []
        for k in range(10):
            a = math.radians(-90 + k * 36)
            rr = 46 if k % 2 == 0 else 20
            pts += [50 + math.cos(a) * rr, 54 + math.sin(a) * rr]
        G(pts, GOLD)
    elif name == "rain cloud":
        for x0, y0, x1, y1 in ((8, 24, 50, 60), (28, 8, 74, 50), (52, 22, 94, 60)):
            d.ellipse(B(x0, y0, x1, y1), fill=(170, 178, 192), outline=INK, width=w)
        d.rounded_rectangle(B(16, 32, 86, 60), radius=10 * u, fill=(170, 178, 192))
        for x in (24, 44, 64):
            L([(x, 68), (x - 6, 86)], (90, 150, 220), 4)
    elif name == "lightning":
        G([(56, 4), (22, 54), (46, 54), (36, 96), (78, 40), (54, 40)], (255, 214, 40))
    elif name == "snowflake":
        for a in (0, 60, 120):
            dx, dy = _dir(a)
            L([(50 - dx * 42, 50 - dy * 42), (50 + dx * 42, 50 + dy * 42)], (140, 200, 240), 5)
        for a in range(0, 360, 60):
            dx, dy = _dir(a)
            L([(50 + dx * 30, 50 + dy * 30), (50 + dx * 38 + dy * 8, 50 + dy * 38 - dx * 8)], (140, 200, 240), 3.4)
    elif name == "tree":
        R(44, 58, 56, 94, BROWN, 2)
        E(12, 6, 88, 70, (90, 168, 96))
        E(24, 14, 52, 42, (116, 190, 120))
    elif name == "flower":
        L([(50, 52), (50, 94)], (70, 150, 80), 5)
        G([(50, 78), (72, 66), (62, 86)], (70, 150, 80))
        for a in range(0, 360, 60):
            dx, dy = _dir(a)
            E(50 + dx * 20 - 13, 34 + dy * 20 - 13, 50 + dx * 20 + 13, 34 + dy * 20 + 13, PINK)
        E(40, 24, 60, 44, GOLD)
    elif name == "alarm":
        E(16, 22, 84, 90, WHITE)
        L([(50, 56), (50, 38)], INK, 4)
        L([(50, 56), (64, 62)], INK, 4)
        E(10, 10, 36, 34, RED)
        E(64, 10, 90, 34, RED)
        L([(30, 90), (24, 98)], INK, 4)
        L([(70, 90), (76, 98)], INK, 4)
    # emojis e iconos
    elif name == "thumbs up" or name == "thumbs down":
        R(8, 44, 28, 90, BLUE, 4)
        R(32, 46, 88, 90, SKIN, 10)
        R(34, 18, 54, 56, SKIN, 8)
        for k in range(3):
            L([(48, 62 + k * 9), (84, 62 + k * 9)], (210, 160, 90), 2)
        return name == "thumbs down"
    elif name.startswith("emoji "):
        face((255, 120, 90) if name == "emoji angry" else (255, 205, 60))
        if name == "emoji smile":
            E(30, 32, 40, 46, INK)
            E(60, 32, 70, 46, INK)
            d.arc(B(26, 38, 74, 78), 20, 160, fill=INK, width=int(4 * u))
        elif name == "emoji cry":
            L([(26, 36), (40, 40)], INK, 3.4)
            L([(74, 36), (60, 40)], INK, 3.4)
            E(30, 38, 40, 50, INK)
            E(60, 38, 70, 50, INK)
            d.arc(B(30, 60, 70, 90), 200, 340, fill=INK, width=int(4 * u))
            G([(30, 50), (36, 50), (33, 74)], SKY)
            G([(64, 50), (70, 50), (67, 74)], SKY)
        elif name == "emoji angry":
            L([(24, 28), (42, 38)], INK, 4)
            L([(76, 28), (58, 38)], INK, 4)
            E(32, 42, 42, 54, INK)
            E(58, 42, 68, 54, INK)
            d.arc(B(30, 62, 70, 90), 200, 340, fill=INK, width=int(4 * u))
        elif name == "emoji shock":
            E(24, 28, 42, 52, WHITE)
            E(58, 28, 76, 52, WHITE)
            E(30, 38, 36, 46, INK)
            E(64, 38, 70, 46, INK)
            E(40, 62, 60, 86, INK)
        elif name == "emoji love":
            for x in (34, 66):
                E(x - 12, 26, x, 44, RED)
                E(x, 26, x + 12, 44, RED)
                G([(x - 11, 38), (x + 11, 38), (x, 54)], RED)
            d.arc(B(26, 44, 74, 84), 20, 160, fill=INK, width=int(4 * u))
        elif name == "emoji cool":
            R(14, 30, 86, 50, INK, 8)
            L([(14, 36), (6, 34)], INK, 3)
            d.arc(B(26, 52, 74, 86), 20, 160, fill=INK, width=int(4 * u))
        else:  # laugh
            d.arc(B(20, 30, 44, 48), 200, 340, fill=INK, width=int(4 * u))
            d.arc(B(56, 30, 80, 48), 200, 340, fill=INK, width=int(4 * u))
            d.pieslice(B(24, 46, 76, 86), 0, 180, fill=INK)
            d.pieslice(B(34, 66, 66, 86), 0, 180, fill=(240, 100, 100))
            G([(14, 46), (22, 46), (18, 62)], SKY)
            G([(78, 46), (86, 46), (82, 62)], SKY)
    elif name == "skull":
        E(16, 8, 84, 66, (240, 240, 232))
        R(32, 54, 68, 90, (240, 240, 232), 6)
        E(26, 30, 44, 50, INK)
        E(56, 30, 74, 50, INK)
        G([(46, 54), (54, 54), (50, 62)], INK)
        for x in (40, 50, 60):
            L([(x, 74), (x, 88)], INK, 2)
    elif name == "hundred":
        T("100", 50, 46, 44, RED)
        L([(14, 72), (86, 72)], RED, 5)
        L([(24, 84), (76, 84)], RED, 5)
    elif name == "eyes":
        for x in (30, 70):
            E(x - 20, 22, x + 20, 80, WHITE)
            E(x - 8 + 4, 40, x + 8 + 4, 62, INK)
    elif name == "speech":
        R(6, 12, 94, 66, WHITE, 18)
        G([(24, 64), (22, 90), (46, 64)], WHITE)
        d.line(P(24, 64, 46, 64), fill=WHITE, width=w + 2)
        for x in (32, 50, 68):
            E(x - 4, 34, x + 4, 42, INK)
    elif name == "party":
        G([(8, 94), (30, 40), (60, 70)], (250, 190, 70))
        for x, y, c in ((56, 26, RED), (70, 46, BLUE), (44, 14, GREEN), (82, 22, GOLD), (74, 70, PINK), (90, 54, GREEN)):
            d.rectangle(B(x - 3, y - 3, x + 3, y + 3), fill=c)
        L([(36, 36), (50, 10)], RED, 2.4)
        L([(44, 52), (84, 32)], BLUE, 2.4)
    elif name == "sparkles":
        for cx, cy, r_ in ((50, 52, 34), (22, 20, 16), (80, 22, 14)):
            G([(cx, cy - r_), (cx + r_ * 0.28, cy - r_ * 0.28), (cx + r_, cy), (cx + r_ * 0.28, cy + r_ * 0.28),
               (cx, cy + r_), (cx - r_ * 0.28, cy + r_ * 0.28), (cx - r_, cy), (cx - r_ * 0.28, cy - r_ * 0.28)], GOLD)
    elif name == "boom":
        pts = []
        for k in range(24):
            a = math.radians(k * 15)
            rr = 46 if k % 2 == 0 else 26
            pts += [50 + math.cos(a) * rr, 50 + math.sin(a) * rr]
        G(pts, (255, 140, 60))
        G([50 + math.cos(math.radians(k * 15)) * (30 if k % 2 == 0 else 16) if i % 2 == 0 else 50 + math.sin(math.radians(k * 15)) * (30 if k % 2 == 0 else 16)
           for k in range(24) for i in (0, 1)], (255, 224, 80))
    elif name == "stop":
        pts = []
        for k in range(8):
            a = math.radians(22.5 + k * 45)
            pts += [50 + math.cos(a) * 46, 50 + math.sin(a) * 46]
        G(pts, RED)
        T("STOP", 50, 52, 24, WHITE)
    elif name == "warning":
        G([(50, 8), (94, 88), (6, 88)], (255, 214, 40))
        L([(50, 34), (50, 62)], INK, 6)
        E(46, 70, 54, 78, INK)
    elif name == "ban":
        E(8, 8, 92, 92, WHITE)
        d.ellipse(B(14, 14, 86, 86), outline=RED, width=int(10 * u))
        L([(26, 26), (74, 74)], RED, 10)
    elif name == "infinity":
        d.ellipse(B(6, 28, 52, 72), outline=BLUE, width=int(9 * u))
        d.ellipse(B(48, 28, 94, 72), outline=BLUE, width=int(9 * u))
    elif name == "balloons":
        for x, y, c in ((30, 30, RED), (56, 22, BLUE), (72, 38, GOLD)):
            E(x - 16, y - 20, x + 16, y + 20, c)
            L([(x, y + 20), (46 + (x - 50) * 0.2, 94)], INK, 1.6)
    elif name == "baby":
        E(18, 14, 82, 78, SKIN)
        E(32, 36, 40, 46, INK)
        E(60, 36, 68, 46, INK)
        d.arc(B(38, 50, 62, 66), 20, 160, fill=INK, width=int(3 * u))
        d.arc(B(44, 6, 56, 20), 180, 360, fill=INK, width=int(3 * u))
        E(24, 52, 34, 60, PINK)
        E(66, 52, 76, 60, PINK)
    elif name == "ring":
        d.ellipse(B(20, 36, 80, 94), outline=GOLD, width=int(9 * u))
        G([(36, 12), (64, 12), (72, 28), (50, 40), (28, 28)], (140, 210, 245))
    elif name == "broken heart":
        G([(50, 90), (8, 46), (14, 22), (34, 12), (50, 28), (42, 44), (54, 56), (46, 70)], RED)
        G([(50, 90), (92, 46), (86, 22), (66, 12), (50, 28), (60, 44), (48, 56), (56, 72)], (240, 100, 96))
    return False


# --------------------------------------------------------------------------- objetos y emojis, tercera tanda
EXTRA_PROPS2 = [
    "emoji wink", "emoji tongue", "emoji sleep", "emoji dizzy", "emoji scared", "emoji evil", "emoji blush", "emoji money",
    "emoji think", "emoji nerd", "emoji sick", "emoji zip", "emoji sweat", "emoji kiss",
    "fist", "clap hands", "ghost", "robot", "brain", "beer", "wine", "popcorn", "donut", "rainbow", "fish", "dog", "cat", "chair",
    "magnet", "pin", "qr code", "barcode", "printer", "keyboard", "server", "code", "bug", "handshake", "stamp", "paperclip",
    "sticky note", "tie", "shirt", "shoe", "glasses", "casino chip", "slot machine", "cards", "lottery ticket", "planet",
    "telescope", "flask", "whiteboard", "spreadsheet",
]
PROPS.extend(EXTRA_PROPS2)
CYAN = (90, 200, 210)


def _extra_prop2(name: str, d: ImageDraw.ImageDraw, u: float, w: int, accent) -> None:
    B = lambda x0, y0, x1, y1: (x0 * u, y0 * u, x1 * u, y1 * u)

    def P(*xy):
        if xy and isinstance(xy[0], (tuple, list)):
            return [(a * u, b * u) for a, b in xy]
        return [(xy[i] * u, xy[i + 1] * u) for i in range(0, len(xy), 2)]

    def E(x0, y0, x1, y1, f):
        d.ellipse(B(x0, y0, x1, y1), fill=f, outline=INK, width=w)

    def R(x0, y0, x1, y1, f, r=5):
        d.rounded_rectangle(B(x0, y0, x1, y1), radius=r * u, fill=f, outline=INK, width=w)

    def G(pts, f):
        p = P(*pts)
        d.polygon(p, fill=f)
        d.line(p + [p[0]], fill=INK, width=w, joint="curve")

    def L(pts, c=INK, wd=None):
        d.line(P(*pts), fill=c, width=int((wd or 3.2) * u), joint="curve")

    def T(s, x, y, size, c=INK):
        d.text((x * u, y * u), s, font=_font(int(size * u)), fill=c, anchor="mm")

    def A(box, a0, a1, c=INK, wd=4):
        d.arc(B(*box), a0, a1, fill=c, width=int(wd * u))

    if name.startswith("emoji "):
        E(8, 8, 92, 92, (255, 205, 60))
        k = name[6:]
        if k == "wink":
            E(26, 32, 38, 46, INK)
            A((58, 34, 76, 48), 200, 340)
            A((26, 38, 74, 78), 20, 160)
        elif k == "tongue":
            E(28, 32, 40, 46, INK)
            E(60, 32, 72, 46, INK)
            A((26, 38, 74, 74), 20, 160)
            R(42, 62, 62, 86, (240, 110, 120), 8)
        elif k == "sleep":
            A((22, 34, 42, 48), 20, 160)
            A((58, 34, 78, 48), 20, 160)
            E(42, 64, 58, 80, INK)
            T("Z", 80, 18, 24, BLUE)
            T("z", 90, 8, 16, BLUE)
        elif k == "dizzy":
            for x in (32, 68):
                L([(x - 8, 34), (x + 8, 50)], INK, 3.4)
                L([(x - 8, 50), (x + 8, 34)], INK, 3.4)
            L([(34, 70), (42, 64), (50, 72), (58, 64), (66, 70)], INK, 3.4)
        elif k == "scared":
            E(22, 26, 42, 52, WHITE)
            E(58, 26, 78, 52, WHITE)
            E(28, 36, 36, 46, INK)
            E(64, 36, 72, 46, INK)
            E(38, 62, 62, 88, INK)
            G([(78, 40), (86, 56), (70, 56)], SKY)
        elif k == "evil":
            for x in (-1, 1):
                pass
            L([(22, 26), (42, 38)], INK, 4)
            L([(78, 26), (58, 38)], INK, 4)
            E(30, 40, 40, 52, INK)
            E(60, 40, 70, 52, INK)
            d.pieslice(B(24, 52, 76, 88), 0, 180, fill=INK)
            G([(34, 62), (42, 62), (38, 72)], WHITE)
            G([(58, 62), (66, 62), (62, 72)], WHITE)
            G([(8, 22), (22, 6), (26, 24)], PURPLE)
            G([(92, 22), (78, 6), (74, 24)], PURPLE)
        elif k == "blush":
            A((22, 34, 42, 48), 200, 340)
            A((58, 34, 78, 48), 200, 340)
            E(18, 52, 36, 64, PINK)
            E(64, 52, 82, 64, PINK)
            A((34, 52, 66, 80), 20, 160)
        elif k == "money":
            for x in (32, 68):
                T("$", x, 40, 34, GREEN)
            d.pieslice(B(24, 52, 76, 90), 0, 180, fill=INK)
            R(40, 52, 60, 60, WHITE, 2)
        elif k == "think":
            E(28, 32, 38, 44, INK)
            E(62, 32, 72, 44, INK)
            L([(56, 24), (78, 20)], INK, 3.4)
            L([(38, 70), (62, 70)], INK, 3.6)
            E(56, 74, 84, 96, SKIN)
        elif k == "nerd":
            E(18, 28, 44, 54, WHITE)
            E(56, 28, 82, 54, WHITE)
            L([(44, 40), (56, 40)], INK, 3)
            E(29, 37, 35, 45, INK)
            E(65, 37, 71, 45, INK)
            A((28, 52, 72, 82), 20, 160)
            G([(40, 68), (60, 68), (60, 80), (40, 80)], WHITE)
        elif k == "sick":
            d.ellipse(B(8, 8, 92, 92), fill=(170, 210, 120), outline=INK, width=w)
            L([(24, 36), (40, 36)], INK, 3.6)
            L([(60, 36), (76, 36)], INK, 3.6)
            L([(32, 74), (42, 66), (50, 76), (58, 66), (68, 74)], INK, 3.6)
        elif k == "zip":
            E(28, 32, 38, 46, INK)
            E(62, 32, 72, 46, INK)
            R(24, 62, 76, 74, STEEL, 3)
            for x in range(28, 74, 8):
                L([(x, 62), (x, 74)], INK, 1.6)
        elif k == "sweat":
            E(28, 34, 38, 46, INK)
            E(62, 34, 72, 46, INK)
            L([(26, 26), (42, 22)], INK, 3)
            L([(58, 22), (74, 26)], INK, 3)
            L([(36, 72), (64, 68)], INK, 3.6)
            G([(82, 26), (90, 44), (74, 44)], SKY)
        elif k == "kiss":
            L([(24, 34), (40, 40), (24, 46)], INK, 3.6)
            E(62, 34, 72, 46, INK)
            E(42, 62, 56, 78, RED)
            G([(74, 56), (86, 56), (80, 68)], RED)
    elif name == "fist":
        R(24, 28, 76, 76, SKIN, 14)
        for k in range(4):
            L([(34 + k * 12, 30), (34 + k * 12, 46)], INK, 2)
        R(20, 66, 80, 94, (80, 130, 220), 6)
        R(10, 50, 34, 66, SKIN, 8)
    elif name == "clap hands":
        G([(20, 78), (28, 30), (46, 24), (52, 70), (40, 88)], SKIN)
        G([(80, 78), (72, 30), (54, 24), (48, 70), (60, 88)], (240, 190, 100))
        for a, (x, y) in enumerate(((10, 18), (50, 8), (90, 18))):
            L([(x, y), (x + (-1 if a == 0 else 1 if a == 2 else 0) * 6, y - 8)], GOLD, 3)
    elif name == "ghost":
        G([(18, 90), (18, 44), (30, 14), (70, 14), (82, 44), (82, 90), (70, 78), (58, 90), (46, 78), (34, 90)], WHITE)
        E(32, 36, 44, 52, INK)
        E(56, 36, 68, 52, INK)
        E(44, 58, 56, 72, INK)
    elif name == "robot":
        L([(50, 8), (50, 20)], INK, 3)
        E(44, 2, 56, 12, RED)
        R(18, 20, 82, 84, (176, 186, 200), 10)
        E(26, 34, 46, 54, CYAN)
        E(54, 34, 74, 54, CYAN)
        E(33, 41, 39, 47, INK)
        E(61, 41, 67, 47, INK)
        R(32, 64, 68, 76, WHITE, 3)
        for x in (40, 50, 60):
            L([(x, 64), (x, 76)], INK, 1.6)
        R(8, 40, 18, 62, STEEL, 3)
        R(82, 40, 92, 62, STEEL, 3)
    elif name == "brain":
        E(12, 24, 52, 78, PINK)
        E(48, 24, 88, 78, PINK)
        E(26, 12, 74, 56, PINK)
        for pts in (((30, 40), (40, 34), (46, 44)), ((70, 40), (60, 34), (54, 44)), ((34, 62), (44, 56), (50, 66)), ((66, 62), (56, 56), (50, 66))):
            L(list(pts), (200, 100, 130), 2)
        L([(50, 20), (50, 78)], (200, 100, 130), 2)
        R(42, 78, 58, 92, PINK, 4)
    elif name == "beer":
        R(22, 26, 66, 90, (250, 200, 70), 6)
        for k in range(3):
            E(18 + k * 16, 10, 40 + k * 16, 32, WHITE)
        d.arc(B(60, 38, 90, 76), 270, 90, fill=INK, width=int(6 * u))
        for x in (34, 46, 56):
            L([(x, 40), (x, 80)], (240, 170, 40), 2)
    elif name == "wine":
        G([(30, 8), (70, 8), (68, 40), (50, 56), (32, 40)], (210, 230, 235))
        G([(33, 26), (67, 26), (66, 40), (50, 54), (34, 40)], (150, 30, 70))
        L([(50, 56), (50, 86)], INK, 3.4)
        R(32, 86, 68, 94, STEEL, 2)
    elif name == "popcorn":
        for x, y in ((24, 16), (42, 8), (60, 14), (36, 28), (56, 26), (70, 28)):
            E(x - 10, y - 8, x + 10, y + 12, (255, 244, 200))
        G([(20, 38), (80, 38), (72, 94), (28, 94)], WHITE)
        for x in (32, 50, 68):
            L([(x - 4, 38), (x, 94)] if x != 68 else [(66, 38), (62, 94)], RED, 5)
    elif name == "donut":
        E(8, 8, 92, 92, (220, 160, 100))
        E(10, 10, 90, 90, PINK)
        E(36, 36, 64, 64, (236, 232, 224))
        for x, y, c in ((24, 28, WHITE), (66, 22, BLUE), (76, 52, GOLD), (60, 76, WHITE), (26, 62, GREEN)):
            L([(x, y), (x + 6, y + 4)], c, 3)
    elif name == "rainbow":
        for k, c in enumerate((RED, ORANGE, GOLD, GREEN, BLUE)):
            r_ = 46 - k * 7
            d.arc(B(50 - r_, 90 - r_, 50 + r_, 90 + r_), 180, 360, fill=c, width=int(7 * u))
        for cx in (14, 86):
            E(cx - 14, 76, cx + 14, 94, WHITE)
    elif name == "fish":
        G([(10, 50), (28, 30), (60, 26), (80, 50), (60, 74), (28, 70)], (110, 180, 230))
        G([(78, 50), (94, 30), (94, 70)], (110, 180, 230))
        E(24, 42, 34, 52, WHITE)
        E(27, 45, 31, 49, INK)
        A((40, 38, 64, 62), 300, 60, (70, 130, 190), 3)
    elif name == "dog":
        E(22, 30, 78, 86, (220, 180, 130))
        G([(18, 20), (36, 30), (22, 56)], BROWN)
        G([(82, 20), (64, 30), (78, 56)], BROWN)
        E(34, 46, 44, 58, INK)
        E(56, 46, 66, 58, INK)
        E(42, 62, 58, 76, INK)
        L([(50, 76), (50, 82)], INK, 2.4)
    elif name == "cat":
        G([(18, 8), (40, 26), (18, 46)], (230, 170, 100))
        G([(82, 8), (60, 26), (82, 46)], (230, 170, 100))
        E(16, 24, 84, 88, (240, 180, 110))
        E(30, 46, 44, 58, GREEN)
        E(56, 46, 70, 58, GREEN)
        L([(37, 48), (37, 56)], INK, 2.4)
        L([(63, 48), (63, 56)], INK, 2.4)
        G([(46, 62), (54, 62), (50, 68)], PINK)
        for sx in (-1, 1):
            L([(50 + sx * 10, 68), (50 + sx * 30, 62)], INK, 1.6)
            L([(50 + sx * 10, 72), (50 + sx * 30, 74)], INK, 1.6)
    elif name == "chair":
        R(30, 6, 70, 52, BROWN, 4)
        R(22, 50, 78, 62, (200, 150, 100), 3)
        for x in (26, 70):
            L([(x, 62), (x, 94)], INK, 4)
    elif name == "magnet":
        d.arc(B(14, 14, 86, 86), 180, 360, fill=RED, width=int(18 * u))
        for x in (14, 68):
            R(x, 40, x + 18, 80, RED, 2)
            R(x, 66, x + 18, 82, WHITE, 2)
    elif name == "pin":
        G([(50, 94), (24, 50), (24, 30), (36, 14), (64, 14), (76, 30), (76, 50)], RED)
        E(38, 26, 62, 50, WHITE)
    elif name == "qr code":
        R(6, 6, 94, 94, WHITE, 6)
        for x, y in ((14, 14), (62, 14), (14, 62)):
            d.rectangle(B(x, y, x + 24, y + 24), outline=INK, width=int(4 * u))
            d.rectangle(B(x + 8, y + 8, x + 16, y + 16), fill=INK)
        for x, y in ((46, 46), (58, 58), (70, 46), (82, 70), (46, 70), (62, 78), (78, 56), (50, 84), (88, 86)):
            d.rectangle(B(x, y, x + 8, y + 8), fill=INK)
    elif name == "barcode":
        R(6, 18, 94, 82, WHITE, 4)
        x = 14
        for wd in (3, 6, 3, 8, 4, 3, 7, 3, 5, 4, 8, 3, 6):
            if x + wd > 90:
                break
            d.rectangle(B(x, 26, x + wd, 66), fill=INK)
            x += wd + 3
        for k in range(8):
            L([(14 + k * 9, 74), (20 + k * 9, 74)], INK, 2)
    elif name == "printer":
        R(24, 8, 76, 40, WHITE, 2)
        R(8, 36, 92, 76, (190, 196, 206), 8)
        R(24, 62, 76, 94, WHITE, 2)
        for k in range(2):
            L([(32, 72 + k * 9), (68, 72 + k * 9)], (150, 156, 170), 2)
        E(76, 44, 84, 52, GREEN)
    elif name == "keyboard":
        R(4, 24, 96, 78, (64, 68, 84), 8)
        for r_ in range(3):
            for c_ in range(8 if r_ < 2 else 0):
                R(10 + c_ * 10.5, 31 + r_ * 14, 18 + c_ * 10.5, 40 + r_ * 14, (214, 218, 228), 2)
        R(22, 62, 78, 72, (214, 218, 228), 2)
    elif name == "server":
        for k in range(3):
            R(14, 10 + k * 28, 86, 34 + k * 28, (96, 104, 124), 4)
            E(22, 18 + k * 28, 30, 26 + k * 28, GREEN if k != 1 else RED)
            L([(46, 22 + k * 28), (78, 22 + k * 28)], (200, 206, 216), 2.4)
    elif name == "code":
        R(6, 14, 94, 86, (36, 40, 56), 8)
        L([(34, 34), (18, 50), (34, 66)], GREEN, 5)
        L([(66, 34), (82, 50), (66, 66)], GREEN, 5)
        L([(56, 30), (44, 70)], WHITE, 4)
    elif name == "bug":
        E(30, 34, 70, 86, GREEN)
        E(36, 16, 64, 42, INK)
        L([(50, 38), (50, 86)], INK, 2.4)
        for y in (46, 60, 74):
            L([(30, y), (12, y - 8)], INK, 3)
            L([(70, y), (88, y - 8)], INK, 3)
        L([(42, 18), (34, 6)], INK, 2.4)
        L([(58, 18), (66, 6)], INK, 2.4)
    elif name == "handshake":
        G([(6, 38), (34, 30), (50, 40), (66, 30), (94, 38), (94, 66), (70, 74), (50, 88), (30, 74), (6, 66)], SKIN)
        R(0, 30, 14, 70, (80, 130, 220), 3)
        R(86, 30, 100, 70, (230, 100, 90), 3)
        L([(34, 52), (50, 66), (66, 52)], INK, 2.4)
    elif name == "stamp":
        R(32, 52, 68, 66, RED, 3)
        G([(40, 52), (44, 20), (56, 20), (60, 52)], BROWN)
        E(40, 6, 60, 26, BROWN)
        R(10, 70, 90, 90, (230, 232, 238), 3)
        L([(24, 82), (76, 82)], RED, 3)
    elif name == "paperclip":
        pts = [(36, 70), (36, 30), (50, 14), (64, 30), (64, 76), (50, 90), (30, 84), (28, 42)]
        L(pts, STEEL, 6)
        L(pts, (200, 206, 216), 3)
    elif name == "sticky note":
        G([(12, 12), (88, 12), (88, 68), (66, 88), (12, 88)], (252, 232, 100))
        G([(66, 88), (66, 68), (88, 68)], (226, 200, 70))
        for k in range(3):
            L([(24, 32 + k * 14), (68, 32 + k * 14)], (170, 150, 40), 2.4)
    elif name == "tie":
        G([(40, 8), (60, 8), (56, 22), (44, 22)], (150, 30, 40))
        G([(44, 22), (56, 22), (68, 76), (50, 94), (32, 76)], RED)
        L([(42, 40), (58, 52)], (150, 30, 40), 2)
        L([(40, 56), (60, 68)], (150, 30, 40), 2)
    elif name == "shirt":
        G([(32, 12), (68, 12), (92, 30), (80, 48), (70, 40), (70, 90), (30, 90), (30, 40), (20, 48), (8, 30)], accent if isinstance(accent, tuple) else BLUE)
        A((40, 4, 60, 28), 0, 180, INK, 3)
    elif name == "shoe":
        G([(8, 36), (34, 36), (40, 58), (92, 66), (92, 84), (8, 84)], (240, 240, 244))
        R(8, 80, 92, 90, (60, 62, 76), 3)
        for k in range(3):
            L([(40 + k * 8, 52), (48 + k * 8, 62)], INK, 2)
        L([(8, 56), (30, 56)], RED, 4)
    elif name == "glasses":
        E(8, 30, 46, 68, (210, 232, 245))
        E(54, 30, 92, 68, (210, 232, 245))
        L([(46, 44), (54, 44)], INK, 4)
        L([(8, 40), (0, 32)], INK, 3.4)
        L([(92, 40), (100, 32)], INK, 3.4)
    elif name == "casino chip":
        E(8, 8, 92, 92, RED)
        E(24, 24, 76, 76, WHITE)
        for a in range(0, 360, 45):
            dx, dy = _dir(a)
            L([(50 + dx * 34, 50 + dy * 34), (50 + dx * 44, 50 + dy * 44)], WHITE, 6)
        T("$", 50, 52, 34)
    elif name == "slot machine":
        R(14, 6, 86, 94, RED, 8)
        R(22, 22, 78, 56, WHITE, 3)
        for k, s in enumerate(("7", "7", "7")):
            T(s, 33 + k * 17, 40, 24, RED)
        R(36, 66, 64, 78, GOLD, 4)
        L([(90, 24), (90, 54)], INK, 3.4)
        E(84, 14, 96, 26, RED)
    elif name == "cards":
        G([(14, 26), (50, 14), (62, 70), (26, 82)], WHITE)
        G([(36, 14), (80, 18), (76, 82), (32, 80)], WHITE)
        T("A", 46, 32, 22, RED)
        E(46, 46, 66, 66, RED)
    elif name == "lottery ticket":
        G([(6, 24), (94, 24), (94, 44), (88, 50), (94, 56), (94, 76), (6, 76), (6, 56), (12, 50), (6, 44)], (250, 214, 90))
        T("WIN", 50, 40, 22, RED)
        for k in range(5):
            E(14 + k * 16, 56, 26 + k * 16, 68, WHITE)
    elif name == "planet":
        E(24, 24, 76, 76, ORANGE)
        d.arc(B(22, 38, 78, 62), 180, 360, fill=INK, width=int(3 * u))
        d.ellipse(B(2, 40, 98, 60), outline=GOLD, width=int(5 * u))
        d.pieslice(B(24, 24, 76, 76), 20, 160, fill=ORANGE)
    elif name == "telescope":
        G([(12, 30), (74, 8), (82, 26), (20, 50)], (90, 120, 190))
        G([(74, 8), (92, 14), (86, 34), (82, 26)], GOLD)
        L([(48, 44), (30, 92)], INK, 4)
        L([(48, 44), (66, 92)], INK, 4)
    elif name == "flask":
        G([(40, 8), (60, 8), (60, 36), (88, 86), (12, 86), (40, 36)], (220, 240, 245))
        G([(26, 64), (74, 64), (88, 86), (12, 86)], (110, 210, 150))
        E(38, 50, 46, 58, (110, 210, 150))
        E(54, 42, 60, 48, (110, 210, 150))
        R(34, 4, 66, 12, BROWN, 2)
    elif name == "whiteboard":
        R(6, 12, 94, 74, WHITE, 4)
        L([(16, 56), (32, 40), (46, 50), (66, 28), (82, 34)], BLUE, 3)
        L([(16, 26), (50, 26)], RED, 3)
        L([(30, 74), (24, 94)], INK, 3.4)
        L([(70, 74), (76, 94)], INK, 3.4)
    elif name == "spreadsheet":
        R(6, 8, 94, 92, WHITE, 4)
        d.rectangle(B(6, 8, 94, 26), fill=GREEN, outline=INK, width=w)
        for k in range(1, 4):
            L([(6 + k * 22, 8), (6 + k * 22, 92)], (150, 156, 170), 1.6)
        for k in range(1, 5):
            L([(6, 26 + k * 13), (94, 26 + k * 13)], (150, 156, 170), 1.6)


def prop_sprite(name: str, size: int, accent=GOLD) -> Image.Image:
    """Dibuja un objeto en un lienzo cuadrado transparente de `size` px (ya suavizado)."""
    S = size * SS
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = S / 100.0  # unidades: el objeto vive en 0..100
    w = max(2, int(3.2 * u))

    def B(x0, y0, x1, y1):
        return (x0 * u, y0 * u, x1 * u, y1 * u)

    def P(*xy):
        return [(xy[i] * u, xy[i + 1] * u) for i in range(0, len(xy), 2)]

    if name in EXTRA_PROPS3:
        _extra_prop3(name, d, u, w, accent)
        return im.resize((size, size), Image.LANCZOS)
    if name in EXTRA_PROPS2:
        _extra_prop2(name, d, u, w, accent)
        return im.resize((size, size), Image.LANCZOS)
    if name in EXTRA_PROPS:
        flipped = _extra_prop(name, d, u, w, accent)
        if flipped:
            im = im.transpose(Image.FLIP_TOP_BOTTOM)
        return im.resize((size, size), Image.LANCZOS)
    if name == "coin":
        d.ellipse(B(14, 14, 86, 86), fill=GOLD, outline=INK, width=w)
        d.ellipse(B(26, 26, 74, 74), outline=(200, 150, 40), width=max(1, w // 2))
        f = _font(int(46 * u))
        d.text((50 * u, 51 * u), "$", font=f, fill=INK, anchor="mm")
    elif name == "cash":
        d.rounded_rectangle(B(6, 26, 94, 74), radius=6 * u, fill=GREEN, outline=INK, width=w)
        d.ellipse(B(36, 34, 64, 66), fill=(150, 215, 160), outline=INK, width=max(1, w // 2))
        d.text((50 * u, 51 * u), "$", font=_font(int(26 * u)), fill=INK, anchor="mm")
    elif name == "money bag":
        d.polygon(P(38, 22, 62, 22, 56, 32, 44, 32), fill=(196, 150, 90), outline=INK)
        d.ellipse(B(16, 30, 84, 94), fill=(214, 168, 104), outline=INK, width=w)
        _line(d, P(36, 30, 64, 30), w)
        d.text((50 * u, 64 * u), "$", font=_font(int(36 * u)), fill=INK, anchor="mm")
    elif name == "piggy bank":
        pink = (246, 160, 180)
        d.ellipse(B(14, 30, 80, 82), fill=pink, outline=INK, width=w)
        d.ellipse(B(72, 46, 92, 66), fill=pink, outline=INK, width=w)
        d.polygon(P(30, 34, 36, 18, 46, 32), fill=pink, outline=INK)
        for x in (28, 60):
            d.rectangle(B(x, 76, x + 9, 90), fill=pink, outline=INK, width=max(1, w // 2))
        d.ellipse(B(56, 44, 62, 50), fill=INK)
        _line(d, P(40, 34, 54, 34), w)
    elif name == "wallet":
        d.rounded_rectangle(B(10, 28, 90, 80), radius=8 * u, fill=(140, 96, 64), outline=INK, width=w)
        d.rounded_rectangle(B(58, 44, 94, 64), radius=5 * u, fill=(170, 120, 80), outline=INK, width=w)
        d.ellipse(B(66, 50, 74, 58), fill=GOLD)
        d.rectangle(B(18, 20, 52, 30), fill=GREEN, outline=INK, width=max(1, w // 2))
    elif name == "credit card":
        d.rounded_rectangle(B(6, 24, 94, 78), radius=8 * u, fill=BLUE, outline=INK, width=w)
        d.rectangle(B(6, 34, 94, 44), fill=INK)
        d.rounded_rectangle(B(16, 52, 32, 64), radius=2 * u, fill=GOLD)
        _line(d, P(42, 66, 82, 66), max(1, w // 2), WHITE)
    elif name == "bank":
        d.polygon(P(8, 34, 50, 10, 92, 34), fill=GREY, outline=INK)
        _line(d, P(8, 34, 50, 10, 92, 34, 8, 34), w)
        for x in (18, 36, 56, 74):
            d.rectangle(B(x, 38, x + 8, 80), fill=WHITE, outline=INK, width=max(1, w // 2))
        d.rectangle(B(8, 80, 92, 90), fill=GREY, outline=INK, width=w)
        d.text((50 * u, 26 * u), "$", font=_font(int(16 * u)), fill=INK, anchor="mm")
    elif name == "house":
        d.rectangle(B(18, 46, 82, 90), fill=(250, 226, 180), outline=INK, width=w)
        d.polygon(P(8, 50, 50, 12, 92, 50), fill=RED, outline=INK)
        _line(d, P(8, 50, 50, 12, 92, 50), w)
        d.rectangle(B(42, 64, 58, 90), fill=(140, 96, 64), outline=INK, width=max(1, w // 2))
        d.rectangle(B(24, 56, 36, 68), fill=(170, 210, 240), outline=INK, width=max(1, w // 2))
        d.rectangle(B(64, 56, 76, 68), fill=(170, 210, 240), outline=INK, width=max(1, w // 2))
    elif name == "car":
        d.rounded_rectangle(B(6, 46, 94, 74), radius=10 * u, fill=RED, outline=INK, width=w)
        d.polygon(P(24, 48, 34, 28, 68, 28, 80, 48), fill=RED, outline=INK)
        _line(d, P(24, 48, 34, 28, 68, 28, 80, 48), w)
        d.polygon(P(32, 46, 39, 33, 50, 33, 50, 46), fill=(170, 210, 240))
        d.polygon(P(54, 46, 54, 33, 65, 33, 73, 46), fill=(170, 210, 240))
        for x in (26, 74):
            d.ellipse(B(x - 11, 62, x + 11, 84), fill=INK)
            d.ellipse(B(x - 5, 68, x + 5, 78), fill=GREY)
    elif name == "phone":
        d.rounded_rectangle(B(30, 8, 70, 92), radius=8 * u, fill=INK)
        d.rounded_rectangle(B(34, 16, 66, 80), radius=3 * u, fill=(120, 190, 240))
        d.ellipse(B(46, 83, 54, 89), fill=GREY)
    elif name == "laptop":
        d.rounded_rectangle(B(18, 18, 82, 64), radius=4 * u, fill=INK)
        d.rectangle(B(23, 23, 77, 59), fill=(120, 190, 240))
        d.polygon(P(8, 70, 92, 70, 84, 80, 16, 80), fill=GREY, outline=INK)
        _line(d, P(8, 70, 92, 70, 84, 80, 16, 80, 8, 70), w)
    elif name == "clock":
        d.ellipse(B(10, 10, 90, 90), fill=WHITE, outline=INK, width=w)
        for k in range(12):
            x, y = _dir(k * 30)
            _line(d, [(50 * u + x * 33 * u, 50 * u + y * 33 * u), (50 * u + x * 38 * u, 50 * u + y * 38 * u)], max(1, w // 2))
        d.ellipse(B(46, 46, 54, 54), fill=INK)
    elif name == "calendar":
        d.rounded_rectangle(B(12, 16, 88, 90), radius=6 * u, fill=WHITE, outline=INK, width=w)
        d.rectangle(B(12, 16, 88, 36), fill=RED, outline=INK, width=w)
        for x in (30, 70):
            _line(d, P(x, 8, x, 22), w)
        for r in range(3):
            for c in range(4):
                d.rectangle(B(20 + c * 17, 44 + r * 14, 30 + c * 17, 52 + r * 14), fill=GREY)
    elif name in ("chart up", "chart down"):
        d.rounded_rectangle(B(6, 8, 94, 92), radius=6 * u, fill=WHITE, outline=INK, width=w)
        _line(d, P(16, 18, 16, 82, 88, 82), max(1, w // 2))
    elif name == "gold":
        for x0, y0 in ((12, 56), (50, 56), (31, 30)):
            d.polygon(P(x0, y0 + 26, x0 + 38, y0 + 26, x0 + 32, y0, x0 + 6, y0), fill=GOLD, outline=INK)
            _line(d, P(x0, y0 + 26, x0 + 38, y0 + 26, x0 + 32, y0, x0 + 6, y0, x0, y0 + 26), max(1, w * 2 // 3))
    elif name == "briefcase":
        d.rounded_rectangle(B(10, 32, 90, 84), radius=8 * u, fill=(140, 96, 64), outline=INK, width=w)
        d.rounded_rectangle(B(36, 18, 64, 34), radius=4 * u, outline=INK, width=w)
        _line(d, P(10, 52, 90, 52), max(1, w // 2))
        d.rectangle(B(44, 46, 56, 58), fill=GOLD, outline=INK, width=max(1, w // 2))
    elif name == "cart":
        _line(d, P(6, 20, 20, 20, 30, 64, 80, 64, 88, 32, 24, 32), w)
        d.polygon(P(26, 34, 86, 34, 79, 60, 31, 60), fill=(170, 210, 240))
        for x in (36, 74):
            d.ellipse(B(x - 7, 72, x + 7, 86), fill=INK)
    elif name == "gift":
        d.rectangle(B(16, 40, 84, 90), fill=RED, outline=INK, width=w)
        d.rectangle(B(10, 30, 90, 44), fill=RED, outline=INK, width=w)
        d.rectangle(B(44, 30, 56, 90), fill=GOLD)
        d.ellipse(B(30, 16, 50, 32), outline=INK, width=w)
        d.ellipse(B(50, 16, 70, 32), outline=INK, width=w)
    elif name == "rocket":
        d.polygon(P(50, 6, 66, 30, 66, 70, 34, 70, 34, 30), fill=WHITE, outline=INK)
        _line(d, P(50, 6, 66, 30, 66, 70, 34, 70, 34, 30, 50, 6), w)
        d.ellipse(B(42, 30, 58, 46), fill=BLUE, outline=INK, width=max(1, w // 2))
        d.polygon(P(34, 52, 20, 74, 34, 70), fill=RED, outline=INK)
        d.polygon(P(66, 52, 80, 74, 66, 70), fill=RED, outline=INK)
        d.polygon(P(40, 72, 50, 96, 60, 72), fill=(255, 160, 60))
    elif name == "lightbulb":
        d.ellipse(B(24, 8, 76, 60), fill=(255, 226, 110), outline=INK, width=w)
        d.rectangle(B(38, 58, 62, 76), fill=GREY, outline=INK, width=w)
        _line(d, P(38, 66, 62, 66), max(1, w // 2))
        d.rectangle(B(42, 76, 58, 84), fill=INK)
    elif name in ("question", "exclamation"):
        d.text((50 * u, 52 * u), "?" if name == "question" else "!", font=_font(int(92 * u)), fill=accent,
               anchor="mm", stroke_width=w, stroke_fill=INK)
    elif name == "heart":
        d.polygon(P(50, 90, 10, 46, 12, 26, 28, 14, 44, 18, 50, 28, 56, 18, 72, 14, 88, 26, 90, 46), fill=RED)
        d.ellipse(B(8, 12, 52, 56), fill=RED)
        d.ellipse(B(48, 12, 92, 56), fill=RED)
    elif name == "fire":
        d.polygon(P(50, 4, 74, 40, 84, 64, 72, 90, 28, 90, 16, 64, 26, 40, 38, 52), fill=(255, 120, 50), outline=INK)
        d.polygon(P(50, 40, 64, 64, 60, 86, 40, 86, 36, 64), fill=GOLD)
    elif name == "lock":
        d.arc(B(28, 10, 72, 60), 180, 360, fill=INK, width=int(7 * u))
        _line(d, P(30.5, 35, 30.5, 46), int(7 * u))
        _line(d, P(69.5, 35, 69.5, 46), int(7 * u))
        d.rounded_rectangle(B(18, 42, 82, 92), radius=8 * u, fill=GOLD, outline=INK, width=w)
        d.ellipse(B(44, 58, 56, 70), fill=INK)
    elif name == "receipt":
        d.polygon(P(20, 6, 80, 6, 80, 94, 72, 88, 64, 94, 56, 88, 48, 94, 40, 88, 32, 94, 24, 88, 20, 94), fill=WHITE, outline=INK)
        for y in (22, 34, 46, 58):
            _line(d, P(30, y, 70 if y != 58 else 52, y), max(1, w // 2), GREY)
        d.text((62 * u, 74 * u), "$", font=_font(int(18 * u)), fill=INK, anchor="mm")
    elif name == "coffee":
        d.polygon(P(20, 30, 74, 30, 68, 88, 26, 88), fill=WHITE, outline=INK)
        _line(d, P(20, 30, 74, 30, 68, 88, 26, 88, 20, 30), w)
        d.rectangle(B(22, 46, 72, 64), fill=(150, 100, 60))
        d.rounded_rectangle(B(16, 20, 78, 32), radius=4 * u, fill=(150, 100, 60), outline=INK, width=w)
    elif name == "globe":
        d.ellipse(B(10, 10, 90, 90), fill=(120, 190, 240), outline=INK, width=w)
        d.polygon(P(30, 22, 48, 26, 44, 44, 30, 50, 22, 38), fill=GREEN)
        d.polygon(P(56, 50, 76, 46, 80, 64, 62, 80, 54, 66), fill=GREEN)
    elif name == "pizza":
        d.polygon(P(50, 92, 10, 18, 90, 18), fill=(255, 210, 110), outline=INK)
        d.rounded_rectangle(B(6, 10, 94, 24), radius=6 * u, fill=(214, 150, 80), outline=INK, width=w)
        for x, y in ((40, 36), (60, 40), (50, 60)):
            d.ellipse(B(x - 6, y - 6, x + 6, y + 6), fill=RED)
    elif name == "shield":
        d.polygon(P(50, 6, 88, 18, 84, 56, 50, 94, 16, 56, 12, 18), fill=BLUE, outline=INK)
        _line(d, P(50, 6, 88, 18, 84, 56, 50, 94, 16, 56, 12, 18, 50, 6), w)
        _line(d, P(32, 50, 46, 64, 70, 36), int(6 * u), WHITE)
    elif name == "trophy":
        d.polygon(P(24, 10, 76, 10, 70, 50, 30, 50), fill=GOLD, outline=INK)
        d.arc(B(8, 14, 34, 42), 90, 270, fill=INK, width=w)
        d.arc(B(66, 14, 92, 42), 270, 90, fill=INK, width=w)
        d.rectangle(B(44, 50, 56, 74), fill=GOLD, outline=INK, width=max(1, w // 2))
        d.rectangle(B(28, 74, 72, 90), fill=(140, 96, 64), outline=INK, width=w)
    elif name in ("arrow up", "arrow down"):
        pts = P(50, 6, 88, 46, 64, 46, 64, 94, 36, 94, 36, 46, 12, 46)
        if name == "arrow down":
            pts = [(x, S - y) for x, y in pts]
        d.polygon(pts, fill=GREEN if name == "arrow up" else RED, outline=INK)
        _line(d, pts + [pts[0]], w)
    elif name == "check":
        _line(d, P(14, 52, 40, 78, 88, 22), int(14 * u), GREEN)
    elif name == "cross":
        _line(d, P(18, 18, 82, 82), int(14 * u), RED)
        _line(d, P(82, 18, 18, 82), int(14 * u), RED)
    elif name == "money rain":
        pass  # se anima aparte
    return im.resize((size, size), Image.LANCZOS)


# --------------------------------------------------------------------------- fondos
WALLS = [PAPER, (244, 238, 226), (238, 241, 236), (240, 236, 244), (246, 238, 230)]


def _plant(d, x, g, s, line_col, w, rnd):
    pot_w, pot_h = 70 * s, 70 * s
    d.polygon([(x - pot_w / 2, g - pot_h), (x + pot_w / 2, g - pot_h), (x + pot_w * 0.38, g), (x - pot_w * 0.38, g)],
              fill=rnd.choice([(214, 120, 80), (110, 140, 190), (230, 200, 120)]), outline=line_col)
    for k in range(5):
        a = -60 + k * 30
        dx, dy = _dir(180 + a)
        ex, ey = x + dx * 130 * s, g - pot_h + dy * 130 * s
        d.line((x, g - pot_h, ex, ey), fill=(70, 130, 70), width=w)
        d.ellipse((ex - 26 * s, ey - 16 * s, ex + 26 * s, ey + 16 * s), fill=(110, 180, 100), outline=line_col, width=max(1, w // 2))


def _frame_pic(d, x, y, fw, fh, line_col, w, rnd):
    d.rectangle((x, y, x + fw, y + fh), fill=WHITE, outline=line_col, width=w)
    kind = rnd.choice(["chart", "mountain", "sun"])
    if kind == "chart":
        pts = [(x + fw * a, y + fh * b) for a, b in ((0.15, 0.8), (0.35, 0.6), (0.55, 0.68), (0.8, 0.25))]
        d.line(pts, fill=GREEN, width=w)
    elif kind == "mountain":
        d.polygon([(x + fw * 0.1, y + fh * 0.85), (x + fw * 0.45, y + fh * 0.3), (x + fw * 0.9, y + fh * 0.85)], fill=(150, 190, 140))
    else:
        d.ellipse((x + fw * 0.3, y + fh * 0.25, x + fw * 0.7, y + fh * 0.65), fill=GOLD)


def background(name: str, W: int, H: int, ground: int, accent, seed: int = 0, palette=None) -> Image.Image:
    """Fondo fijo de la escena. Cada `seed` cambia detalles (colores, ventanas, cuadros, plantas) para no repetir."""
    rnd = random.Random(seed * 31 + 7)
    night = name == "night"
    wall = (30, 34, 58) if night else rnd.choice(palette or WALLS)
    dark = sum(wall) / 3 < 120
    im = Image.new("RGB", (W * SS, H * SS), wall)
    d = ImageDraw.Draw(im)
    g = ground * SS
    WS = W * SS
    s = SS * min(W, H) / 1080.0  # escala respecto al lado corto
    w = max(2, int(5 * s))
    soft = (92, 98, 130) if dark else (225, 219, 206)
    line_col = (90, 96, 130) if night else ((150, 156, 190) if dark else (60, 60, 66))
    floor_col, post = None, None
    if name in PATTERN_BG:
        _wall_pattern(d, WS, g, s, rnd, wall)
    if name in EXTRA_BG:
        floor_col, post = _bg_extra(name, d, WS, H * SS, g, s, w, line_col, soft, rnd, wall, accent, dark)
    elif name == "plain":  # foco suave detrás del personaje
        r = 520 * s
        cx = WS * rnd.choice([0.34, 0.5, 0.66])
        tint = tuple(int(c * 0.12 + v * 0.88) for c, v in zip(accent, wall))
        d.ellipse((cx - r * 1.4, g - r * 1.6, cx + r * 1.4, g + r * 0.4), fill=tint)
    elif name == "office":
        xs = rnd.sample([0.06, 0.24, 0.62, 0.8], 2)
        for x in xs:
            x0 = int(WS * x)
            d.rectangle((x0, int(g - 540 * s), x0 + int(280 * s), int(g - 260 * s)), fill=(200, 226, 245), outline=line_col, width=w)
            d.line((x0 + int(140 * s), int(g - 540 * s), x0 + int(140 * s), int(g - 260 * s)), fill=line_col, width=w)
            for k in range(3):  # persiana
                yy = int(g - 540 * s + (k + 1) * 40 * s)
                d.line((x0, yy, x0 + int(280 * s), yy), fill=(170, 200, 225), width=max(1, w // 2))
        fx = WS * rnd.choice([0.44, 0.5])
        _frame_pic(d, fx, g - 500 * s, 160 * s, 120 * s, line_col, w, rnd)
        _plant(d, WS * rnd.choice([0.03, 0.97]), g, s, line_col, w, rnd)
        d.rectangle((0, int(g - 120 * s), WS, int(g - 110 * s)), fill=soft)  # zócalo
    elif name == "home":
        d.rectangle((0, 0, WS, int(g - 260 * s)), fill=rnd.choice([(240, 228, 206), (232, 236, 222), (236, 226, 236)]))
        x0 = int(WS * rnd.choice([0.55, 0.62, 0.7]))
        d.rectangle((x0, int(g - 560 * s), x0 + int(260 * s), int(g - 300 * s)), fill=(200, 226, 245), outline=line_col, width=w)
        d.line((x0, int(g - 430 * s), x0 + int(260 * s), int(g - 430 * s)), fill=line_col, width=w)
        d.rectangle((x0 - int(30 * s), int(g - 580 * s), x0 + int(290 * s), int(g - 560 * s)), fill=(214, 120, 80))  # cortina
        sofa = rnd.choice([(214, 168, 104), (120, 150, 200), (200, 110, 100)])
        d.rounded_rectangle((int(-60 * s), int(g - 200 * s), int(260 * s), int(g)), radius=int(30 * s), fill=sofa, outline=line_col, width=w)
        d.rounded_rectangle((int(-60 * s), int(g - 280 * s), int(240 * s), int(g - 170 * s)), radius=int(30 * s), fill=sofa, outline=line_col, width=w)
        lx = WS - int(120 * s)
        d.line((lx, int(g - 330 * s), lx, int(g)), fill=line_col, width=w)
        d.polygon([(lx - int(40 * s), int(g - 330 * s)), (lx + int(40 * s), int(g - 330 * s)), (lx + int(55 * s), int(g - 400 * s)), (lx - int(55 * s), int(g - 400 * s))], fill=GOLD, outline=line_col)
        _frame_pic(d, WS * 0.3, g - 520 * s, 130 * s, 100 * s, line_col, w, rnd)
        d.ellipse((WS * 0.25, g + 20 * s, WS * 0.75, g + 140 * s), fill=rnd.choice([(220, 180, 170), (190, 210, 190), (210, 200, 230)]))  # alfombra
    elif name in ("city", "night"):
        x = -int(rnd.uniform(0, 120) * s)
        col = (52, 58, 92) if night else soft
        while x < WS:
            bw = int(rnd.uniform(120, 240) * s)
            bh = int(rnd.uniform(220, 620) * s)
            bcol = col if night else rnd.choice([soft, (218, 214, 204), (214, 222, 228), (228, 216, 210)])
            d.rectangle((x, g - bh, x + bw - int(16 * s), g), fill=bcol, outline=line_col if not night else None, width=w)
            for wy in range(g - bh + int(30 * s), g - int(40 * s), int(60 * s)):
                for wx in range(x + int(24 * s), x + bw - int(50 * s), int(48 * s)):
                    lit = night and rnd.random() < 0.4
                    d.rectangle((wx, wy, wx + int(20 * s), wy + int(28 * s)), fill=GOLD if lit else ((70, 76, 112) if night else (240, 236, 226)))
            x += bw
        if night:
            mx = WS * rnd.uniform(0.6, 0.9)
            d.ellipse((int(mx), int(80 * s), int(mx + 120 * s), int(200 * s)), fill=(250, 240, 210))
        else:  # farola y árbol
            tx = WS * rnd.uniform(0.05, 0.95)
            d.rectangle((tx - 12 * s, g - 220 * s, tx + 12 * s, g), fill=(140, 96, 64))
            d.ellipse((tx - 110 * s, g - 420 * s, tx + 110 * s, g - 190 * s), fill=(120, 180, 105), outline=line_col, width=w)
    elif name == "bank":
        cx = WS // 2
        for k in range(-3, 4):
            x0 = cx + int(k * 210 * s)
            d.rectangle((x0 - int(40 * s), int(g - 560 * s), x0 + int(40 * s), g), fill=soft)
            d.rectangle((x0 - int(52 * s), int(g - 40 * s), x0 + int(52 * s), g), fill=(214, 208, 196))
        d.rectangle((0, int(g - 600 * s), WS, int(g - 560 * s)), fill=soft)
        d.polygon([(cx - 700 * s, g - 600 * s), (cx, g - 760 * s), (cx + 700 * s, g - 600 * s)], fill=soft)
    elif name == "shop":
        for k in range(3):
            y = int(g - (180 + k * 170) * s)
            d.line((0, y, WS, y), fill=line_col, width=w)
            x = int(20 * s)
            while x < WS:
                bw, bh = int(rnd.uniform(40, 90) * s), int(rnd.uniform(60, 130) * s)
                d.rectangle((x, y - bh, x + bw, y), fill=rnd.choice([RED, GREEN, BLUE, GOLD, (246, 160, 180)]), outline=line_col, width=max(1, w // 2))
                x += bw + int(rnd.uniform(10, 40) * s)
        d.rectangle((0, 0, WS, int(80 * s)), fill=accent)
        for k in range(0, WS, int(120 * s)):  # toldo a rayas
            d.rectangle((k, 0, k + int(60 * s), int(80 * s)), fill=WHITE)
    elif name == "nature":
        d.rectangle((0, 0, WS, g), fill=(214, 236, 248))
        o = rnd.uniform(-0.15, 0.15)
        d.ellipse((int((-0.2 + o) * WS), int(g - 260 * s), int((0.7 + o) * WS), int(g + 400 * s)), fill=(150, 205, 130))
        d.ellipse((int((0.4 + o) * WS), int(g - 200 * s), int((1.3 + o) * WS), int(g + 400 * s)), fill=(130, 190, 115))
        sx = WS * rnd.uniform(0.6, 0.9)
        d.ellipse((int(sx), int(70 * s), int(sx + 140 * s), int(210 * s)), fill=GOLD)
        for _ in range(rnd.randint(2, 4)):  # árboles
            tx = WS * rnd.uniform(0.02, 0.98)
            th = rnd.uniform(160, 260) * s
            d.rectangle((tx - 10 * s, g - th, tx + 10 * s, g), fill=(140, 96, 64))
            d.ellipse((tx - th * 0.4, g - th * 1.6, tx + th * 0.4, g - th * 0.75), fill=(90, 160, 90), outline=line_col, width=w)
        for _ in range(12):  # flores
            fx, fy = WS * rnd.random(), g + rnd.uniform(20, 200) * s
            d.ellipse((fx - 8 * s, fy - 8 * s, fx + 8 * s, fy + 8 * s), fill=rnd.choice([WHITE, GOLD, (246, 160, 180)]))
    # suelo
    if name not in ("nature", "forest"):
        floor = floor_col or ((40, 44, 70) if night else (tuple(int(c * 0.78) for c in wall) if dark else
                                                          rnd.choice([(236, 230, 218), (230, 224, 210), (226, 230, 222)])))
        d.rectangle((0, g, WS, H * SS), fill=floor)
        if name in ("office", "shop", "bank", "station", "airport", "hallway", "mall"):  # baldosas en perspectiva
            for k in range(-12, 13):
                d.line((WS / 2 + k * 90 * s, g, WS / 2 + k * 260 * s, H * SS), fill=tuple(max(0, c - 10) for c in floor), width=max(1, w // 2))
    d.line((0, g, WS, g), fill=line_col, width=w)
    if post:
        post()
    return im.resize((W, H), Image.LANCZOS)


# --------------------------------------------------------------------------- fondos extra y variantes
EXTRA_BG = {"bedroom", "kitchen", "cafe", "beach", "station", "rooftop", "trading", "library", "garage", "mountain", "park",
            "classroom", "street", "airport"}
PATTERN_BG = {"office", "home", "bedroom", "cafe", "classroom", "library"}
PALETTES = [  # colores de pared por vídeo: dentro de un vídeo combinan, de un vídeo a otro cambia el ambiente
    WALLS,
    [(244, 226, 200), (240, 214, 186), (236, 208, 176), (246, 232, 214), (232, 200, 170)],
    [(214, 226, 240), (204, 218, 236), (222, 232, 244), (196, 212, 230), (226, 236, 246)],
    [(214, 228, 208), (204, 222, 200), (224, 236, 216), (196, 214, 192), (232, 240, 224)],
    [(246, 222, 226), (240, 212, 220), (250, 232, 234), (236, 204, 214), (244, 226, 236)],
    [(74, 80, 110), (64, 70, 98), (86, 78, 108), (58, 66, 92), (94, 86, 112)],
    [(228, 200, 120), (222, 190, 110), (236, 214, 150), (214, 176, 96), (240, 222, 170)],
]


def _sky(d, WS, y0, y1, c0, c1, steps=40):
    for k in range(steps):
        t = k / (steps - 1)
        col = tuple(int(a + (b - a) * t) for a, b in zip(c0, c1))
        d.rectangle((0, y0 + (y1 - y0) * k / steps, WS, y0 + (y1 - y0) * (k + 1) / steps + 1), fill=col)


def _books(d, x0, x1, ytop, ybot, s, rnd, w, line_col):
    cols = [RED, GREEN, BLUE, GOLD, (246, 160, 180), (120, 90, 160), (230, 230, 220), (200, 120, 70)]
    x = x0
    while x < x1 - 30 * s:
        bw = rnd.uniform(26, 54) * s
        bh = (ybot - ytop) * rnd.uniform(0.6, 1.0)
        d.rectangle((x, ybot - bh, x + bw, ybot), fill=rnd.choice(cols), outline=line_col, width=max(1, w // 2))
        x += bw


def _wall_pattern(d, WS, g, s, rnd, wall):
    kind = rnd.choice(["none", "none", "stripes", "panel", "dots", "brick"])
    dk = _shade(wall, 0.94)
    if kind == "stripes":
        for x in range(0, int(WS), int(90 * s)):
            d.rectangle((x, 0, x + 40 * s, g), fill=dk)
    elif kind == "panel":
        d.rectangle((0, g - 300 * s, WS, g), fill=dk)
        d.line((0, g - 300 * s, WS, g - 300 * s), fill=_shade(wall, 0.8), width=max(2, int(6 * s)))
    elif kind == "dots":
        for y in range(int(60 * s), int(g), int(80 * s)):
            for x in range(int(40 * s + (y // int(80 * s) % 2) * 40 * s), int(WS), int(80 * s)):
                d.ellipse((x - 6 * s, y - 6 * s, x + 6 * s, y + 6 * s), fill=dk)
    elif kind == "brick":
        bh, bw = int(46 * s), int(110 * s)
        for r, y in enumerate(range(0, int(g), bh)):
            d.line((0, y, WS, y), fill=_shade(wall, 0.88), width=max(1, int(2 * s)))
            for x in range(-(r % 2) * (bw // 2), int(WS), bw):
                d.line((x, y, x, y + bh), fill=_shade(wall, 0.88), width=max(1, int(2 * s)))


def _bg_extra(name, d, WS, HS, g, s, w, line_col, soft, rnd, wall, accent, dark):
    """Dibuja un fondo extra. Devuelve (color del suelo, función para dibujar delante del suelo | None)."""
    I = int
    floor, post = (226, 220, 206), None
    if name in SUSPENSE_BG:
        return _bg_suspense(name, d, WS, HS, g, s, w, line_col, rnd, accent)
    if name == "bedroom":
        side = rnd.choice([0, 1])
        wx, sx = WS * (0.05 if side == 0 else 0.78), WS * (0.8 if side == 0 else 0.08)
        wood = rnd.choice([(190, 150, 110), (150, 110, 80), (220, 200, 170), (120, 130, 150)])
        d.rectangle((wx, g - 820 * s, wx + 330 * s, g), fill=wood, outline=line_col, width=w)
        d.line((wx + 165 * s, g - 820 * s, wx + 165 * s, g), fill=line_col, width=w)
        for hx in (wx + 140 * s, wx + 190 * s):
            d.rectangle((hx - 5 * s, g - 430 * s, hx + 5 * s, g - 340 * s), fill=line_col)
        x0 = WS * rnd.choice([0.4, 0.46, 0.52])
        night = rnd.random() < 0.4
        d.rectangle((x0, g - 640 * s, x0 + 300 * s, g - 330 * s), fill=(40, 46, 90) if night else (200, 226, 245), outline=line_col, width=w)
        d.line((x0 + 150 * s, g - 640 * s, x0 + 150 * s, g - 330 * s), fill=line_col, width=w)
        if night:
            d.ellipse((x0 + 190 * s, g - 600 * s, x0 + 240 * s, g - 550 * s), fill=(250, 240, 210))
        d.rectangle((x0 - 40 * s, g - 670 * s, x0 + 20 * s, g - 320 * s), fill=rnd.choice([(214, 120, 80), (120, 150, 200), (160, 120, 170)]))
        d.rectangle((sx, g - 230 * s, sx + 170 * s, g), fill=wood, outline=line_col, width=w)
        d.line((sx + 85 * s, g - 230 * s, sx + 85 * s, g - 20 * s), fill=line_col, width=max(1, w // 2))
        d.line((sx + 85 * s, g - 230 * s, sx + 85 * s, g - 360 * s), fill=line_col, width=w)
        d.polygon([(sx + 30 * s, g - 360 * s), (sx + 140 * s, g - 360 * s), (sx + 115 * s, g - 450 * s), (sx + 55 * s, g - 450 * s)], fill=GOLD, outline=line_col)
        _frame_pic(d, WS * rnd.choice([0.3, 0.64]), g - 560 * s, 150 * s, 110 * s, line_col, w, rnd)
        d.ellipse((WS * 0.3, g + 20 * s, WS * 0.7, g + 140 * s), fill=rnd.choice([(220, 180, 170), (190, 210, 190), (210, 200, 230)]))
        floor = (214, 184, 148)
    elif name == "kitchen":
        cab = rnd.choice([(236, 230, 214), (120, 150, 130), (90, 110, 150), (214, 170, 120)])
        ct, fx = g - 300 * s, WS - 330 * s
        tile = _shade(wall, 0.85)
        for gx in range(0, I(fx), I(70 * s)):
            d.line((gx, g - 800 * s, gx, ct), fill=tile, width=max(1, w // 3))
        for gy in range(I(g - 800 * s), I(ct), I(70 * s)):
            d.line((0, gy, fx, gy), fill=tile, width=max(1, w // 3))
        x = 40 * s
        while x + 240 * s < fx:
            d.rectangle((x, g - 820 * s, x + 240 * s, g - 600 * s), fill=cab, outline=line_col, width=w)
            d.rectangle((x + 100 * s, g - 620 * s, x + 140 * s, g - 608 * s), fill=line_col)
            x += 250 * s
        d.rectangle((0, ct, fx - 20 * s, g), fill=cab, outline=line_col, width=w)
        for k in range(0, I(fx), I(240 * s)):
            d.line((k, ct, k, g), fill=line_col, width=max(1, w // 2))
        d.rectangle((0, ct - 24 * s, fx - 20 * s, ct), fill=(96, 98, 106), outline=line_col, width=w)
        d.rounded_rectangle((fx, g - 760 * s, fx + 240 * s, g), radius=I(26 * s), fill=(225, 228, 232), outline=line_col, width=w)
        d.line((fx, g - 480 * s, fx + 240 * s, g - 480 * s), fill=line_col, width=w)
        d.line((fx + 205 * s, g - 700 * s, fx + 205 * s, g - 530 * s), fill=line_col, width=I(9 * s))
        d.line((fx + 205 * s, g - 450 * s, fx + 205 * s, g - 330 * s), fill=line_col, width=I(9 * s))
        px = rnd.uniform(0.15, 0.6) * fx
        d.rounded_rectangle((px, ct - 100 * s, px + 130 * s, ct - 24 * s), radius=I(14 * s), fill=rnd.choice([RED, BLUE, (150, 150, 160)]), outline=line_col, width=w)
        d.line((px + 130 * s, ct - 80 * s, px + 180 * s, ct - 80 * s), fill=line_col, width=I(10 * s))
        for k in range(3):
            d.ellipse((px + 260 * s + k * 34 * s, ct - 64 * s, px + 296 * s + k * 34 * s, ct - 26 * s), fill=rnd.choice([RED, GOLD, GREEN]), outline=line_col)
        floor = rnd.choice([(226, 214, 196), (200, 206, 214), (214, 190, 160)])
    elif name == "cafe":
        bx = WS * rnd.choice([0.08, 0.56])
        d.rectangle((bx, g - 720 * s, bx + 520 * s, g - 360 * s), fill=(150, 108, 72), outline=line_col, width=w)
        d.rectangle((bx + 22 * s, g - 698 * s, bx + 498 * s, g - 382 * s), fill=(42, 52, 48))
        for k in range(5):
            d.line((bx + 50 * s, g - 650 * s + k * 52 * s, bx + (50 + rnd.uniform(140, 380)) * s, g - 650 * s + k * 52 * s), fill=(230, 230, 220), width=max(2, w))
        for lx in (0.22, 0.4, 0.76, 0.9):
            x = WS * (lx + rnd.uniform(-0.03, 0.03))
            d.line((x, 0, x, g - 780 * s), fill=line_col, width=max(2, w // 2))
            d.pieslice((x - 60 * s, g - 830 * s, x + 60 * s, g - 730 * s), 180, 360, fill=rnd.choice([GOLD, accent, (230, 120, 90)]), outline=line_col)
        cx = WS * (0.12 if bx > WS * 0.4 else 0.72)
        d.rectangle((cx - 40 * s, g - 330 * s, cx + 500 * s, g), fill=(170, 120, 80), outline=line_col, width=w)
        d.rectangle((cx - 60 * s, g - 350 * s, cx + 520 * s, g - 326 * s), fill=(214, 168, 120), outline=line_col, width=w)
        d.rectangle((cx + 40 * s, g - 500 * s, cx + 240 * s, g - 350 * s), fill=(150, 156, 166), outline=line_col, width=w)
        for k in range(3):
            d.rectangle((cx + 290 * s + k * 55 * s, g - 410 * s, cx + 330 * s + k * 55 * s, g - 350 * s), fill=WHITE, outline=line_col, width=max(1, w // 2))
        _plant(d, WS * rnd.choice([0.03, 0.97]), g, s, line_col, w, rnd)
        floor = rnd.choice([(190, 150, 110), (150, 120, 96), (214, 190, 160)])
    elif name == "beach":
        _sky(d, WS, 0, g - 260 * s, *rnd.choice([((120, 190, 240), (220, 240, 252)), ((250, 170, 110), (255, 226, 170)), ((90, 150, 220), (190, 225, 250))]))
        sx = WS * rnd.uniform(0.15, 0.85)
        d.ellipse((sx, 90 * s, sx + 150 * s, 240 * s), fill=(255, 236, 160))
        d.rectangle((0, g - 260 * s, WS, g), fill=rnd.choice([(70, 160, 210), (60, 150, 190), (90, 180, 205)]))
        d.rectangle((0, g - 260 * s, WS, g - 232 * s), fill=(150, 210, 230))
        for k in range(14):
            wx, wy = rnd.uniform(0, WS), g - rnd.uniform(30, 220) * s
            d.arc((wx, wy, wx + 110 * s, wy + 36 * s), 200, 340, fill=WHITE, width=max(2, w // 2))
        px = WS * rnd.choice([0.06, 0.9])
        pts = [(px, g), (px + 24 * s, g - 150 * s), (px + 10 * s, g - 300 * s), (px + 50 * s, g - 440 * s)]
        d.line(pts, fill=(140, 96, 64), width=I(26 * s), joint="curve")
        tx, ty = pts[-1]
        for a in range(-170, 10, 36):
            ex, ey = math.cos(math.radians(a)), math.sin(math.radians(a))
            d.polygon([(tx, ty), (tx + ex * 150 * s - ey * 22 * s, ty + ey * 150 * s + ex * 22 * s + 30 * s),
                       (tx + ex * 150 * s + ey * 22 * s, ty + ey * 150 * s - ex * 22 * s + 30 * s)], fill=(60, 150, 80), outline=line_col)
        ux = WS * rnd.choice([0.7, 0.78, 0.5])
        d.line((ux, g - 330 * s, ux, g + 30 * s), fill=line_col, width=I(9 * s))
        for k, a in enumerate(range(0, 180, 30)):
            d.pieslice((ux - 190 * s, g - 470 * s, ux + 190 * s, g - 190 * s), 180 + a, 210 + a, fill=RED if k % 2 else WHITE, outline=line_col)
        floor = rnd.choice([(240, 222, 170), (236, 214, 160), (246, 230, 190)])
    elif name == "station":
        train = rnd.choice([(200, 70, 60), (60, 110, 170), (236, 236, 240), (70, 140, 100)])
        d.rectangle((0, g - 540 * s, WS, g - 120 * s), fill=train, outline=line_col, width=w)
        d.rectangle((0, g - 330 * s, WS, g - 290 * s), fill=_shade(train, 0.7))
        for x in range(I(40 * s), I(WS), I(190 * s)):
            d.rounded_rectangle((x, g - 500 * s, x + 130 * s, g - 360 * s), radius=I(16 * s), fill=(200, 226, 245), outline=line_col, width=w)
        for x in range(I(380 * s), I(WS), I(760 * s)):
            d.rectangle((x, g - 520 * s, x + 90 * s, g - 130 * s), fill=_shade(train, 0.82), outline=line_col, width=w)
        d.rectangle((0, g - 120 * s, WS, g), fill=(110, 112, 122))
        for px in (WS * 0.18, WS * 0.84):
            d.rectangle((px, 0, px + 70 * s, g), fill=(176, 178, 186), outline=line_col, width=w)
        cx = WS * 0.18 + 35 * s
        d.ellipse((cx - 50 * s, g - 800 * s, cx + 50 * s, g - 700 * s), fill=WHITE, outline=line_col, width=w)
        d.line((cx, g - 750 * s, cx, g - 790 * s), fill=line_col, width=max(2, w))
        d.line((cx, g - 750 * s, cx + 30 * s, g - 740 * s), fill=line_col, width=max(2, w))
        d.rectangle((WS * 0.4, 0, WS * 0.7, 120 * s), fill=(40, 60, 120))
        for k in range(5):
            d.rectangle((WS * 0.42 + k * 0.05 * WS, 40 * s, WS * 0.44 + k * 0.05 * WS, 80 * s), fill=GOLD)
        floor = (150, 152, 160)

        def post():
            dd = d
            dd.rectangle((0, g + 40 * s, WS, g + 62 * s), fill=GOLD)
    elif name == "rooftop":
        _sky(d, WS, 0, g, *rnd.choice([((40, 30, 80), (250, 160, 100)), ((20, 26, 60), (90, 100, 160)), ((90, 140, 210), (230, 240, 250))]))
        x = -I(rnd.uniform(0, 100) * s)
        while x < WS:
            bw, bh = I(rnd.uniform(100, 220) * s), I(rnd.uniform(200, 640) * s)
            d.rectangle((x, g - bh, x + bw - 12 * s, g), fill=(34, 38, 66))
            for wy in range(I(g - bh + 30 * s), I(g - 40 * s), I(60 * s)):
                for wx in range(I(x + 20 * s), I(x + bw - 44 * s), I(44 * s)):
                    if rnd.random() < 0.35:
                        d.rectangle((wx, wy, wx + 18 * s, wy + 26 * s), fill=GOLD)
            x += bw
        n = 14
        pts = [(WS * (k / n), 150 * s + math.sin(k / n * math.pi) * 90 * s) for k in range(n + 1)]
        d.line(pts, fill=(30, 30, 36), width=max(2, w // 2))
        for (bx, by) in pts[1:-1]:
            d.ellipse((bx - 11 * s, by, bx + 11 * s, by + 28 * s), fill=(255, 236, 160))
        ax = WS * rnd.choice([0.08, 0.8])
        d.rectangle((ax, g - 200 * s, ax + 230 * s, g), fill=(120, 124, 134), outline=line_col, width=w)
        for k in range(3):
            d.line((ax + 20 * s, g - 170 * s + k * 50 * s, ax + 210 * s, g - 170 * s + k * 50 * s), fill=line_col, width=max(1, w // 2))
        floor = (70, 72, 86)

        def post():
            dd = d
            for yy in (g - 140 * s, g - 70 * s):
                dd.line((0, yy, WS, yy), fill=(190, 196, 210), width=I(8 * s))
            for x in range(0, I(WS), I(110 * s)):
                dd.line((x, g - 190 * s, x, g + 20 * s), fill=(190, 196, 210), width=I(10 * s))
    elif name == "trading":
        d.rectangle((0, 0, WS, g), fill=(26, 30, 46))
        cols, rows = rnd.choice([3, 4]), 2
        sw, sh_ = WS / (cols + 0.6), (g - 300 * s) / rows
        for r in range(rows):
            for c in range(cols):
                x0, y0 = WS * 0.05 + c * (sw + 12 * s), 190 * s + r * (sh_ * 0.6 + 14 * s)
                d.rectangle((x0, y0, x0 + sw * 0.96, y0 + sh_ * 0.58), fill=(14, 18, 30), outline=(90, 100, 140), width=w)
                col, y = rnd.choice([GREEN, RED]), y0 + sh_ * 0.4
                pts = []
                for k in range(10):
                    y = min(max(y + rnd.uniform(-28, 24) * s, y0 + 14 * s), y0 + sh_ * 0.54)
                    pts.append((x0 + 14 * s + k * (sw * 0.9) / 10, y))
                d.line(pts, fill=col, width=max(2, I(5 * s)), joint="curve")
        d.rectangle((0, 40 * s, WS, 110 * s), fill=(8, 10, 18))
        for x in range(I(20 * s), I(WS), I(46 * s)):
            d.rectangle((x, 62 * s, x + 28 * s, 88 * s), fill=rnd.choice([GREEN, RED, (230, 230, 230), GOLD]))
        d.rectangle((0, g - 110 * s, WS, g), fill=(70, 52, 42), outline=(120, 100, 90), width=w)
        floor = (34, 38, 56)
    elif name == "library":
        n = 3
        uw = WS / n
        top = max(30 * s, g - 860 * s)
        for k in range(n):
            x0 = k * uw + 14 * s
            d.rectangle((x0, top, x0 + uw - 28 * s, g), fill=(140, 100, 70), outline=line_col, width=w)
            step = (g - top) / 5
            for r in range(5):
                _books(d, x0 + 12 * s, x0 + uw - 40 * s, top + r * step + 10 * s, top + (r + 1) * step - 8 * s, s, rnd, w, line_col)
        lx = WS * rnd.choice([0.1, 0.9])
        d.line((lx, g - 360 * s, lx, g), fill=line_col, width=I(10 * s))
        d.polygon([(lx - 60 * s, g - 360 * s), (lx + 60 * s, g - 360 * s), (lx + 40 * s, g - 440 * s), (lx - 40 * s, g - 440 * s)], fill=GOLD, outline=line_col)
        floor = rnd.choice([(190, 150, 110), (160, 120, 90)])
    elif name == "garage":
        d.rectangle((WS * 0.28, g - 660 * s, WS * 0.72, g), fill=(200, 204, 210), outline=line_col, width=w)
        for y in range(I(g - 660 * s), I(g), I(52 * s)):
            d.line((WS * 0.28, y, WS * 0.72, y), fill=line_col, width=max(1, w // 2))
        d.rectangle((30 * s, g - 720 * s, 440 * s, g - 300 * s), fill=(214, 190, 150), outline=line_col, width=w)
        for y in range(I(g - 700 * s), I(g - 320 * s), I(40 * s)):
            for x in range(I(50 * s), I(430 * s), I(40 * s)):
                d.ellipse((x - 3 * s, y - 3 * s, x + 3 * s, y + 3 * s), fill=_shade((214, 190, 150), 0.7))
        d.line((80 * s, g - 640 * s, 200 * s, g - 560 * s), fill=line_col, width=I(12 * s))
        d.rectangle((180 * s, g - 590 * s, 250 * s, g - 540 * s), fill=(150, 150, 160), outline=line_col, width=w)
        d.ellipse((300 * s, g - 650 * s, 380 * s, g - 570 * s), outline=line_col, width=I(14 * s))
        sx = WS - 460 * s
        for k in range(3):
            d.line((sx, g - 560 * s + k * 160 * s, WS - 30 * s, g - 560 * s + k * 160 * s), fill=line_col, width=w)
            x = sx + 20 * s
            while x < WS - 110 * s:
                bw, bh = rnd.uniform(60, 110) * s, rnd.uniform(60, 110) * s
                d.rectangle((x, g - 560 * s + k * 160 * s - bh, x + bw, g - 560 * s + k * 160 * s), fill=rnd.choice([(196, 160, 110), (180, 140, 96), (150, 170, 190)]), outline=line_col, width=max(1, w // 2))
                x += bw + 12 * s
        floor = (150, 152, 158)
    elif name == "mountain":
        snowy = rnd.random() < 0.3
        _sky(d, WS, 0, g, *rnd.choice([((110, 170, 235), (230, 242, 252)), ((250, 180, 120), (255, 232, 190)), ((150, 170, 220), (240, 232, 244))]))
        sx = WS * rnd.uniform(0.1, 0.9)
        d.ellipse((sx, 90 * s, sx + 130 * s, 220 * s), fill=(255, 238, 180))
        for layer, (col, hmin, hmax) in enumerate([((150, 170, 204), 380, 640), ((110, 134, 176), 260, 460), ((84, 110, 150), 160, 300)]):
            pts, x = [(-40 * s, g)], -40 * s
            while x < WS + 120 * s:
                hh = rnd.uniform(hmin, hmax) * s
                x += rnd.uniform(160, 300) * s
                pts += [(x - 40 * s, g - hh), (x + 60 * s, g - hh * 0.5)]
                if layer < 2:
                    d.polygon([(x - 40 * s, g - hh), (x - 100 * s, g - hh * 0.8), (x - 76 * s, g - hh * 0.84), (x - 40 * s, g - hh * 0.76), (x - 4 * s, g - hh * 0.84), (x + 20 * s, g - hh * 0.8)], fill=WHITE)
            pts.append((WS + 120 * s, g))
            d.polygon(pts, fill=col)
        for _ in range(rnd.randint(4, 8)):
            tx, th = WS * rnd.uniform(0.02, 0.98), rnd.uniform(160, 300) * s
            for k in range(3):
                d.polygon([(tx - th * (0.3 - k * 0.06), g - th * (0.25 + k * 0.28)), (tx + th * (0.3 - k * 0.06), g - th * (0.25 + k * 0.28)), (tx, g - th * (0.7 + k * 0.28))], fill=(50, 110, 80))
        floor = (240, 246, 252) if snowy else (140, 196, 120)
    elif name == "park":
        _sky(d, WS, 0, g, *rnd.choice([((150, 205, 245), (225, 242, 252)), ((250, 200, 150), (255, 236, 200))]))
        for _ in range(7):
            tx = WS * rnd.uniform(0, 1)
            d.ellipse((tx - 150 * s, g - 360 * s, tx + 150 * s, g - 100 * s), fill=(110, 170, 110))
        for tx in sorted(WS * rnd.uniform(0.05, 0.95) for _ in range(rnd.randint(2, 3))):
            th = rnd.uniform(380, 520) * s
            d.rectangle((tx - 18 * s, g - th, tx + 18 * s, g), fill=(130, 90, 60))
            for dx, dy, rr in ((-1, 0.0, 0.34), (1, 0.0, 0.34), (0, -0.25, 0.4)):
                d.ellipse((tx + dx * th * 0.25 - th * rr, g - th * (1.15 + dy) - th * rr * 0.8, tx + dx * th * 0.25 + th * rr, g - th * (1.15 + dy) + th * rr * 0.8), fill=(80, 150, 90), outline=line_col, width=w)
        bx = WS * rnd.choice([0.62, 0.72, 0.8])
        d.rectangle((bx, g - 150 * s, bx + 300 * s, g - 120 * s), fill=(150, 104, 70), outline=line_col, width=w)
        d.rectangle((bx, g - 260 * s, bx + 300 * s, g - 215 * s), fill=(150, 104, 70), outline=line_col, width=w)
        for k in (20, 270):
            d.line((bx + k * s, g - 120 * s, bx + k * s, g), fill=line_col, width=I(12 * s))
        for x in range(0, I(WS), I(46 * s)):
            d.rectangle((x, g - 120 * s, x + 14 * s, g - 20 * s), fill=(236, 230, 214), outline=line_col, width=max(1, w // 2))
        floor = (150, 205, 130)
    elif name == "classroom":
        bx0, bx1 = WS * 0.14, WS * 0.86
        d.rectangle((bx0 - 14 * s, g - 690 * s, bx1 + 14 * s, g - 230 * s), fill=(150, 108, 72), outline=line_col, width=w)
        d.rectangle((bx0, g - 676 * s, bx1, g - 244 * s), fill=(44, 84, 66))
        ch = (236, 236, 226)
        cx0, cy1 = bx0 + 120 * s, g - 330 * s
        d.line((cx0, cy1, cx0, cy1 - 260 * s), fill=ch, width=max(3, w))
        d.line((cx0, cy1, cx0 + 420 * s, cy1), fill=ch, width=max(3, w))
        d.line([(cx0 + 20 * s, cy1 - 20 * s), (cx0 + 120 * s, cy1 - 80 * s), (cx0 + 200 * s, cy1 - 70 * s), (cx0 + 300 * s, cy1 - 190 * s), (cx0 + 400 * s, cy1 - 230 * s)], fill=ch, width=max(3, w), joint="curve")
        d.ellipse((bx1 - 360 * s, g - 620 * s, bx1 - 240 * s, g - 500 * s), outline=ch, width=max(3, w))
        d.rectangle((bx0, g - 230 * s, bx1, g - 210 * s), fill=(120, 84, 56))
        for dx in (0.04, 0.8):
            x = WS * dx
            d.rectangle((x, g - 250 * s, x + 280 * s, g - 220 * s), fill=(214, 170, 120), outline=line_col, width=w)
            d.line((x + 20 * s, g - 220 * s, x + 20 * s, g), fill=line_col, width=I(10 * s))
            d.line((x + 260 * s, g - 220 * s, x + 260 * s, g), fill=line_col, width=I(10 * s))
        floor = (206, 170, 130)
    elif name == "street":
        x = -I(rnd.uniform(0, 80) * s)
        pastel = [(236, 196, 170), (190, 214, 226), (232, 222, 170), (206, 190, 220), (196, 226, 196), (240, 190, 190)]
        while x < WS:
            bw, bh = I(rnd.uniform(250, 340) * s), I(rnd.uniform(520, 720) * s)
            col = rnd.choice(pastel)
            d.rectangle((x, g - bh, x + bw - 8 * s, g), fill=col, outline=line_col, width=w)
            d.rectangle((x + bw * 0.1, g - 280 * s, x + bw * 0.38, g), fill=_shade(col, 0.6), outline=line_col, width=w)
            d.rectangle((x + bw * 0.46, g - 280 * s, x + bw * 0.88, g - 60 * s), fill=(250, 238, 196), outline=line_col, width=w)
            ac = rnd.choice([RED, GREEN, BLUE, accent])
            for k in range(6):
                d.polygon([(x + bw * (0.04 + k * 0.15), g - 300 * s), (x + bw * (0.04 + (k + 1) * 0.15), g - 300 * s), (x + bw * (0.04 + (k + 1) * 0.15) + 6 * s, g - 340 * s), (x + bw * (0.04 + k * 0.15) + 6 * s, g - 340 * s)], fill=ac if k % 2 else WHITE)
            for wy in range(I(g - bh + 60 * s), I(g - 400 * s), I(130 * s)):
                for wx in (x + bw * 0.14, x + bw * 0.58):
                    d.rectangle((wx, wy, wx + 60 * s, wy + 80 * s), fill=(200, 226, 245), outline=line_col, width=max(1, w // 2))
            x += bw
        floor = (190, 190, 198)
    elif name == "airport":
        _sky(d, WS, 0, g - 160 * s, (150, 200, 240), (225, 240, 250))
        d.rectangle((0, g - 330 * s, WS, g - 160 * s), fill=(150, 152, 160))
        px = WS * rnd.uniform(0.25, 0.7)
        d.ellipse((px, g - 520 * s, px + 560 * s, g - 420 * s), fill=WHITE, outline=line_col, width=w)
        d.polygon([(px + 60 * s, g - 470 * s), (px, g - 640 * s), (px + 110 * s, g - 640 * s), (px + 170 * s, g - 480 * s)], fill=WHITE, outline=line_col)
        d.polygon([(px + 220 * s, g - 460 * s), (px + 420 * s, g - 460 * s), (px + 300 * s, g - 340 * s), (px + 250 * s, g - 340 * s)], fill=(236, 238, 244), outline=line_col)
        for x in range(0, I(WS), I(420 * s)):
            d.rectangle((x, 0, x + 26 * s, g - 160 * s), fill=(200, 204, 214))
        d.rectangle((0, g - 160 * s, WS, g - 120 * s), fill=(110, 114, 126))
        d.rectangle((WS * 0.3, 40 * s, WS * 0.7, 150 * s), fill=(22, 30, 52))
        for k in range(6):
            d.rectangle((WS * 0.32, 56 * s + k * 15 * s, WS * (0.4 + rnd.uniform(0.05, 0.25)), 62 * s + k * 15 * s), fill=rnd.choice([GOLD, (230, 230, 230), GREEN]))
        floor = (214, 214, 224)
    return floor, post


# --------------------------------------------------------------------------- ropa y complementos (cambian de un vídeo a otro)
CLOTHES = [(40, 120, 140), (214, 160, 40), (60, 120, 80), (140, 40, 50), (40, 60, 110), (110, 114, 124), (226, 110, 100),
           (110, 120, 60), (110, 70, 150), (90, 150, 210), (226, 214, 190), (50, 52, 60), (236, 140, 170), (200, 90, 40)]
SUITS = [(40, 44, 70), (50, 50, 56), (70, 60, 52), (36, 64, 74)]
PANTS = [(44, 46, 58), (40, 70, 120), (120, 104, 80), (60, 62, 64), (48, 84, 64), (88, 60, 48), (30, 34, 44)]
SHOES = [(24, 24, 28), (24, 24, 28), (236, 236, 240), (120, 80, 50), (200, 60, 50), (60, 90, 160)]


def make_outfit(rnd: random.Random, accent=(255, 159, 67), avoid=None) -> dict:
    """Un conjunto de ropa: prenda, colores y complementos. Se reparte por vídeo para que cada uno tenga su aspecto."""
    kind = rnd.choice(["jacket", "jacket", "hoodie", "hoodie", "tee", "tee", "suit", "sweater"])
    pool = [_shade(accent, 0.62)] * 3 + CLOTHES
    cloth = rnd.choice([c for c in pool if avoid is None or _dist(c, avoid) > 60] or pool)
    pants = rnd.choice(PANTS)
    if kind == "suit":
        cloth = rnd.choice(SUITS)
        pants = cloth
    if _dist(pants, cloth) < 40:
        pants = (30, 34, 44)
    hat = rnd.choice([None, None, None, "cap", "beanie", "headphones"])
    others = [c for c in CLOTHES if _dist(c, cloth) > 50]
    return {"kind": kind, "cloth": cloth, "pants": pants, "shoes": rnd.choice(SHOES), "hat": hat,
            "hat_col": rnd.choice(others), "glasses": rnd.choice([None, None, None, None, (240, 240, 236), accent]),
            "scarf": rnd.choice(others) if kind != "suit" and rnd.random() < 0.15 else None,
            "stripe": _shade(cloth, 1.45), "tie": rnd.choice([RED, accent, BLUE, GOLD])}


def _dist(a, b) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a[:3], b[:3])))


def auto_bg(sc: "Scene", rnd: random.Random) -> str:
    """Fondo cuando el guion no lo indica: según los objetos de la escena, o uno cualquiera para que no se repita."""
    by_prop = {"house": ["home", "bedroom", "kitchen", "street"], "bank": ["bank", "street"], "briefcase": ["office", "trading", "station"],
               "laptop": ["office", "cafe", "library", "bedroom"], "cart": ["shop", "street"], "car": ["street", "city", "garage"],
               "coffee": ["cafe", "kitchen", "office"], "pizza": ["kitchen", "cafe", "park"], "globe": ["airport", "beach", "mountain"],
               "chart up": ["trading", "office", "classroom"], "chart down": ["trading", "office"], "calendar": ["office", "classroom", "home"],
               "piggy bank": ["home", "kitchen", "bedroom"], "rocket": ["rooftop", "mountain", "city"], "trophy": ["classroom", "street", "park"],
               "gift": ["home", "park", "street"], "lock": ["bank", "garage", "office"]}
    pool = [b for p in sc.props for b in by_prop.get(p, [])]
    allbg = sorted((BACKGROUNDS - {"plain"}) | EXTRA_BG)
    if pool and rnd.random() < 0.75:
        return rnd.choice(pool)
    return rnd.choice(allbg + ["plain"])


class Ambient:
    """Vida de fondo: nubes que pasan, coches por la calle, estrellas que titilan, el reloj de la oficina."""

    def __init__(self, name: str, W: int, H: int, ground: int, rnd: random.Random, accent):
        self.items = []
        self.name, self.W, self.H, self.g = name, W, H, ground
        s = min(W, H) / 1080.0
        self.s = s
        if name in ("nature", "city", "plain", "beach", "mountain", "park", "street") and rnd.random() < (0.9 if name != "plain" else 0.0):
            for _ in range(rnd.randint(2, 4)):
                cw = rnd.uniform(160, 300) * s
                sp = Image.new("RGBA", (int(cw * SS), int(cw * 0.55 * SS)), (0, 0, 0, 0))
                dd = ImageDraw.Draw(sp)
                for (a, b, c) in ((0.0, 0.25, 0.55), (0.25, 0.0, 0.5), (0.45, 0.15, 0.55)):
                    dd.ellipse((a * cw * SS, b * cw * SS, (a + c) * cw * SS, (b + c * 0.75) * cw * SS), fill=(255, 255, 255, 235))
                sp = sp.reduce(SS)
                self.items.append(("cloud", sp, rnd.uniform(0, W), rnd.uniform(0.04, 0.3) * H, rnd.uniform(8, 25) * s))
        if name in ("city", "street") and rnd.random() < 0.6:
            car = prop_sprite("car", int(150 * s), accent)
            car2 = car.transpose(Image.FLIP_LEFT_RIGHT)
            self.items.append(("car", car if rnd.random() < 0.5 else car2, rnd.uniform(-0.6, 0.2), 0, rnd.choice([-1, 1]) * rnd.uniform(380, 600) * s))
        if name == "night":
            self.stars = [(rnd.uniform(0, W), rnd.uniform(0, ground * 0.45), rnd.uniform(1.2, 3.2) * s, rnd.uniform(0, 6.28)) for _ in range(60)]
        if name == "office" and rnd.random() < 0.7:
            self.items.append(("clock", prop_sprite("clock", int(110 * s)), W * rnd.choice([0.42, 0.58]), ground - 620 * s, 0))

    def draw(self, frame: Image.Image, t: float) -> None:
        d = None
        for it in self.items:
            kind, sp = it[0], it[1]
            if kind == "cloud":
                x = (it[2] + it[4] * t) % (self.W + sp.width) - sp.width / 2
                frame.paste(sp, (int(x - sp.width / 2), int(it[3])), sp)
            elif kind == "car":
                x = (it[2] * self.W + it[4] * t) if it[4] > 0 else (self.W * (1 - it[2]) + it[4] * t)
                if -sp.width < x < self.W + sp.width:
                    frame.paste(sp, (int(x - sp.width / 2), int(self.g - sp.height * 0.92)), sp)
            elif kind == "clock":
                c = sp.copy()
                _clock_hands(c, t)
                frame.paste(c, (int(it[2] - c.width / 2), int(it[3])), c)
        if self.name == "night":
            d = ImageDraw.Draw(frame)
            for (x, y, r, ph) in self.stars:
                k = 0.5 + 0.5 * math.sin(t * 2.5 + ph)
                rr = r * (0.6 + 0.8 * k)
                d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(250, 240, 210))


# --------------------------------------------------------------------------- monigote: gestos
# Poses clave. Ángulos absolutos: 0 = hacia abajo, 90 = a la derecha de la pantalla, 180 = arriba, -90 = izquierda.
L0 = dict(ll=(-9, -4), rl=(9, 4))
KEY = {
    "stand": dict(la=(-14, -6), ra=(14, 6), **L0),
    "relax": dict(la=(-10, -2), ra=(18, 10), ll=(-6, -2), rl=(14, 2), lean=2),
    "hips": dict(la=(-48, 38), ra=(48, -38), ll=(-12, -6), rl=(12, 6)),
    "cross": dict(la=(-40, 28), ra=(40, -28), **L0),  # manos en la cintura (los brazos cruzados se leían mal)
    "point": dict(la=(-14, -6), ra=(96, 92), ll=(-9, -4), rl=(12, 6), lean=-3, look=0.3),
    "point_up": dict(la=(-14, -6), ra=(150, 172), **L0, look=0.2, tilt=-6),
    "point_you": dict(la=(-14, -6), ra=(40, 10), **L0),
    "present": dict(la=(-14, -6), ra=(58, 112), **L0, lean=-2, look=0.3),
    "present2": dict(la=(-58, -112), ra=(58, 112), **L0),
    "explain": dict(la=(-30, 40), ra=(40, 120), **L0, look=0.15),
    "explain2": dict(la=(-60, -40), ra=(30, -40), **L0, look=-0.1),
    "count": dict(la=(-14, -6), ra=(30, 160), **L0),
    "wave": dict(la=(-14, -6), ra=(118, 165), **L0),
    "think": dict(la=(-22, 52), ra=(28, -158), **L0, tilt=8, look=0.25),
    "scratch": dict(la=(-14, -6), ra=(150, -120), **L0, tilt=-8, look=-0.2),
    "chin2": dict(la=(-28, 158), ra=(12, -82), **L0, tilt=-6, look=-0.25),
    "shrug": dict(la=(-48, -128), ra=(48, 128), **L0, tilt=-8),
    "palms": dict(la=(-30, -100), ra=(30, 100), **L0),
    "cheer": dict(la=(-152, -170), ra=(152, 170), ll=(-14, -6), rl=(14, 6)),
    "fist": dict(la=(-14, -6), ra=(150, 178), ll=(-12, -6), rl=(12, 6)),
    "yes": dict(la=(-30, 150), ra=(30, -150), ll=(-14, -10), rl=(14, 10), lean=-4),
    "clap": dict(la=(-20, 70), ra=(20, -70), **L0),
    "shocked": dict(la=(-62, -112), ra=(62, 112), ll=(-14, -10), rl=(14, 10), lean=4),
    "cheeks": dict(la=(-28, -168), ra=(28, 168), ll=(-12, -6), rl=(12, 6), lean=3),
    "headgrab": dict(la=(-150, 120), ra=(150, -120), ll=(-14, -8), rl=(14, 8)),
    "sad": dict(la=(-4, -2), ra=(4, 2), ll=(-6, -3), rl=(6, 3), lean=-10, tilt=10),
    "sad2": dict(la=(-8, 30), ra=(8, -30), ll=(-6, -3), rl=(6, 3), lean=-14, tilt=14),
    "facepalm": dict(la=(-12, -6), ra=(16, -172), **L0, lean=-6, tilt=12),
    "hold": dict(la=(-14, -6), ra=(104, 142), **L0, look=0.3),
    "hold2": dict(la=(-14, -6), ra=(80, 150), **L0, look=0.35, tilt=-4),
    "lean_in": dict(la=(-20, 20), ra=(70, 90), ll=(-14, -6), rl=(10, 4), lean=-10, look=0.4),
    "sit": dict(la=(30, 80), ra=(40, 90), ll=(88, 0), rl=(84, -4), sit=True),
    "sit_think": dict(la=(30, 80), ra=(30, -150), ll=(88, 0), rl=(84, -4), sit=True, tilt=8),
    "sit_relax": dict(la=(-40, 20), ra=(40, -20), ll=(80, 10), rl=(92, 0), sit=True, lean=4),
    "guard": dict(la=(40, 155), ra=(55, 150), ll=(-16, -8), rl=(14, 6), lean=-4, look=0.3),
    "jab": dict(la=(40, 155), ra=(95, 92), ll=(-16, -8), rl=(18, 8), lean=-9, look=0.35, xra=1.6),
    "cross_p": dict(la=(95, 92), ra=(45, 150), ll=(-18, -8), rl=(16, 6), lean=-14, look=0.35, xla=1.7),
    "prep": dict(la=(-40, -10), ra=(40, 10), ll=(-30, -6), rl=(30, 6), lean=-6),
    "air": dict(la=(-150, -170), ra=(150, 170), ll=(-14, -4), rl=(16, 30), lean=-2),
    "land": dict(la=(-70, -40), ra=(70, 40), ll=(-30, -8), rl=(30, 8), lean=-4),
    "hug": dict(la=(58, 14), ra=(68, 8), ll=(138, 12), rl=(146, 4), floor=True, tilt=14, lean=-10),
    "hug2": dict(la=(62, 10), ra=(72, 4), ll=(138, 12), rl=(146, 4), floor=True, tilt=26, lean=-18),
    "lie": dict(la=(-70, -100), ra=(-110, -80), ll=(-90, -90), rl=(-92, -96), lean=-90, lie=True, tilt=0),
    "lie2": dict(la=(-70, -100), ra=(150, 70), ll=(-90, -90), rl=(-60, -120), lean=-90, lie=True, tilt=-12),
    "walk": dict(la=(-14, -6), ra=(14, 6), **L0, lean=-4),
    "run": dict(la=(-14, -6), ra=(14, 6), **L0, lean=-12),
}
for _k, _v in KEY.items():
    _v.setdefault("lean", 0)
    _v.setdefault("tilt", 0)
    _v.setdefault("look", 0)

# Rutinas por postura del guion: listas de (pose clave, peso de tiempo, cara opcional). Se elige una al azar por escena.
ROUTINES = {
    "stand": [[("stand", 2), ("relax", 2)], [("hips", 2), ("stand", 1), ("hips", 1)], [("relax", 1), ("cross", 2)],
              [("stand", 1), ("explain", 1.5), ("explain2", 1.5)]],
    "wave": [[("wave", 3), ("stand", 1)], [("stand", 0.5), ("wave", 2.5), ("point_you", 1)]],
    "think": [[("think", 3), ("scratch", 2)], [("chin2", 2), ("think", 2)], [("scratch", 2), ("point_up", 1, "happy")],
              [("cross", 1.5), ("think", 2.5)]],
    "point": [[("point", 2.5), ("explain", 1.5)], [("stand", 0.6), ("point", 3)], [("point", 2), ("point_you", 1.5)],
              [("lean_in", 1), ("point", 2.5)]],
    "present": [[("present", 2), ("present2", 1.5)], [("explain", 1), ("present", 2.5)], [("present2", 2), ("count", 1.5)],
                [("present", 1.5), ("explain2", 1), ("present", 1.5)]],
    "shrug": [[("shrug", 2), ("palms", 1.5)], [("palms", 1.5), ("shrug", 2)], [("shrug", 1.5), ("scratch", 1.5)]],
    "cheer": [[("cheer", 3), ("fist", 1)], [("yes", 1.5), ("cheer", 2)], [("fist", 1.5), ("cheer", 2)], [("clap", 1.5), ("cheer", 2)]],
    "shocked": [[("shocked", 2), ("cheeks", 2)], [("cheeks", 1.5), ("headgrab", 2)], [("stand", 0.4), ("shocked", 3)],
                [("headgrab", 2), ("shocked", 1.5)]],
    "sad": [[("sad", 3), ("sad2", 2)], [("sad2", 2), ("facepalm", 1.5)], [("stand", 0.5, "neutral"), ("sad", 3)]],
    "facepalm": [[("facepalm", 3), ("sad", 1)], [("shocked", 0.8, "shocked"), ("facepalm", 3)], [("facepalm", 2), ("headgrab", 1.5)]],
    "hold": [[("hold", 2.5), ("hold2", 1.5)], [("hold2", 2), ("hold", 2)]],
    "punch": [[("guard", 1), ("jab", 0.35), ("guard", 0.7), ("cross_p", 0.35), ("guard", 1)],
              [("guard", 0.8), ("jab", 0.3), ("guard", 0.4), ("jab", 0.3), ("guard", 0.8)]],
    "jump": [[("stand", 0.4), ("prep", 0.35), ("air", 0.55), ("land", 0.3), ("cheer", 1.2)],
             [("prep", 0.35), ("air", 0.55), ("land", 0.3), ("stand", 0.5), ("prep", 0.3), ("air", 0.5), ("land", 0.3), ("fist", 0.8)]],
    "crouch": [[("hug", 2), ("hug2", 2)], [("hug2", 1.5), ("hug", 2.5)]],
    "lie": [[("lie", 3), ("lie2", 1.2), ("lie", 1)], [("lie", 4)]],
    "walk": [[("walk", 1)]],
    "run": [[("run", 1)]],
    "sit": [[("sit", 2), ("sit_think", 2)], [("sit_relax", 2), ("sit", 2)], [("sit", 1.5), ("sit_relax", 2)]],
}
HOLDS = {"hold", "hold2"}
STRIKES = {"jab", "cross_p"}  # golpes: entran muy rápido y dejan un destello de impacto

# --------------------------------------------------------------------------- biblioteca ampliada de gestos
_NEW_KEYS = {
    "clap2": dict(la=(-34, 62), ra=(34, -62), ll=(-9, -4), rl=(9, 4)),
    "bow": dict(la=(-6, 2), ra=(6, -2), ll=(-6, -2), rl=(6, 2), lean=-38, tilt=-6),
    "bow_up": dict(la=(-12, -4), ra=(12, 4), ll=(-8, -3), rl=(8, 3), lean=-6),
    "salute": dict(la=(-14, -6), ra=(128, -148), ll=(-9, -4), rl=(9, 4), look=0.2),
    "thumb": dict(la=(-14, -6), ra=(56, -150), ll=(-9, -4), rl=(9, 4), look=0.2, lean=-2),
    "thumb2": dict(la=(-56, 150), ra=(56, -150), ll=(-9, -4), rl=(9, 4), look=0.2),
    "hands_up": dict(la=(-128, -176), ra=(128, 176), ll=(-9, -4), rl=(9, 4), lean=2),
    "hands_up2": dict(la=(-118, -150), ra=(118, 150), ll=(-11, -5), rl=(11, 5), lean=3),
    "stop": dict(la=(-14, -6), ra=(88, 172), ll=(-9, -4), rl=(9, 4), lean=2, look=0.2),
    "stop2": dict(la=(-70, -172), ra=(70, 172), ll=(-9, -4), rl=(9, 4), lean=3),
    "flex": dict(la=(-92, 158), ra=(92, -158), ll=(-14, -6), rl=(14, 6)),
    "flex2": dict(la=(-14, -6), ra=(92, -158), ll=(-12, -6), rl=(12, 6), tilt=-4),
    "phone": dict(la=(-34, 52), ra=(34, -52), ll=(-9, -4), rl=(9, 4), tilt=14, lean=-6),
    "phone2": dict(la=(-18, 30), ra=(44, -66), ll=(-9, -4), rl=(9, 4), tilt=10, lean=-8),
    "sneak": dict(la=(-18, 16), ra=(18, -16), ll=(-24, -14), rl=(10, 24), lean=-14, tilt=-8, look=0.3),
    "sneak2": dict(la=(-18, 16), ra=(18, -16), ll=(-10, -24), rl=(24, 14), lean=-14, tilt=-8, look=0.3),
    "yawn": dict(la=(-14, -6), ra=(40, -164), ll=(-9, -4), rl=(9, 4), tilt=-10, lean=2),
    "stretch": dict(la=(-170, -178), ra=(170, 178), ll=(-9, -4), rl=(9, 4), lean=8, tilt=-6),
    "no": dict(la=(-38, -158), ra=(38, 158), ll=(-9, -4), rl=(9, 4), lean=2, tilt=-5),
    "no2": dict(la=(-46, -148), ra=(46, 148), ll=(-9, -4), rl=(9, 4), lean=2, tilt=5),
    "wait": dict(la=(-6, 18), ra=(6, -18), ll=(-8, -3), rl=(12, 3), lean=3, look=-0.2),
    "wait2": dict(la=(-6, 18), ra=(6, -18), ll=(-12, -3), rl=(8, 3), lean=-3, look=0.25, tilt=4),
    "rage": dict(la=(-36, 140), ra=(36, -140), ll=(-14, -8), rl=(14, 8), lean=-6),
    "rage2": dict(la=(-30, 150), ra=(30, -150), ll=(-18, -10), rl=(18, 10), lean=-8, tilt=-5),
    "chest": dict(la=(-14, -6), ra=(20, -152), ll=(-9, -4), rl=(9, 4), tilt=8, look=-0.1),
    "swoon": dict(la=(-22, 160), ra=(22, -160), ll=(-9, -4), rl=(9, 4), tilt=14, lean=4),
    "listen": dict(la=(-14, -6), ra=(112, -164), ll=(-9, -4), rl=(9, 4), tilt=-10, look=-0.3),
    "idea": dict(la=(-14, -6), ra=(150, 172), ll=(-9, -4), rl=(9, 4), look=0.2, tilt=-6),
    "pray": dict(la=(-22, 76), ra=(22, -76), ll=(-9, -4), rl=(9, 4), tilt=6, lean=-4),
    "dance1": dict(la=(-150, -110), ra=(38, 52), ll=(-18, -6), rl=(12, 8), lean=3, tilt=6),
    "dance2": dict(la=(-38, -52), ra=(150, 110), ll=(-12, -8), rl=(18, 6), lean=-3, tilt=-6),
    "dance3": dict(la=(-110, -150), ra=(110, 150), ll=(-20, -10), rl=(20, 10), lean=0),
    "calm": dict(la=(-10, -2), ra=(10, 2), ll=(-6, -2), rl=(6, 2), lean=0),
    "count2": dict(la=(-14, -6), ra=(46, 168), ll=(-9, -4), rl=(9, 4), look=0.2),
    "carry": dict(la=(-44, 82), ra=(44, -82), ll=(-9, -4), rl=(9, 4), lean=2),
    "look_up": dict(la=(-14, -6), ra=(14, 6), ll=(-9, -4), rl=(9, 4), tilt=-16, look=-0.3),
    "look_down": dict(la=(-14, -6), ra=(14, 6), ll=(-9, -4), rl=(9, 4), tilt=16, lean=-4, look=0.2),
    "stumble": dict(la=(-110, -40), ra=(120, 60), ll=(-24, -8), rl=(26, 12), lean=-22, tilt=10),
    "toast": dict(la=(-14, -6), ra=(104, 168), ll=(-9, -4), rl=(9, 4), look=0.3),
    "kneel": dict(la=(-20, 30), ra=(22, -30), ll=(96, 4), rl=(-4, -60), sit=True, lean=-4),
}
for _k, _v in _NEW_KEYS.items():
    _v.setdefault("lean", 0)
    _v.setdefault("tilt", 0)
    _v.setdefault("look", 0)
    KEY[_k] = _v
_NEW_NO_CLAMP = {"clap2", "bow", "salute", "thumb", "thumb2", "hands_up", "hands_up2", "stop", "stop2", "flex", "flex2", "phone",
                       "phone2", "yawn", "stretch", "no", "no2", "wait", "wait2", "rage", "rage2", "chest", "swoon", "listen", "pray",
                       "carry", "dance1", "dance2", "dance3", "toast", "stumble", "sneak", "sneak2"}

# postura del guion -> (rutinas, cara por defecto, tiempo mínimo)
_NEW_POSES = {
    "clap": ([[("clap", 0.5), ("clap2", 0.5), ("clap", 0.5), ("clap2", 0.5)], [("clap", 0.4), ("clap2", 0.4), ("cheer", 1.5)]], "happy"),
    "dance": ([[("dance1", 0.7), ("dance2", 0.7), ("dance1", 0.7), ("dance2", 0.7)], [("dance3", 0.8), ("dance1", 0.7), ("dance2", 0.7)]], "happy"),
    "bow": ([[("stand", 0.6), ("bow", 1.6), ("bow_up", 0.8)]], "neutral"),
    "salute": ([[("stand", 0.5), ("salute", 3)]], "smug"),
    "thumbs": ([[("thumb", 2.5), ("thumb2", 1.5)], [("stand", 0.5), ("thumb", 3)]], "happy"),
    "hands up": ([[("hands_up", 2), ("hands_up2", 1.5)], [("hands_up2", 1.5), ("hands_up", 2)]], "worried"),
    "stop": ([[("stop", 2.5), ("stop2", 1.5)], [("stop2", 2), ("stop", 2)]], "angry"),
    "flex": ([[("flex", 2), ("flex2", 1.5)], [("flex2", 1.5), ("flex", 2)]], "smug"),
    "phone": ([[("phone", 2.5), ("phone2", 1.5)], [("phone2", 2), ("phone", 2)]], "neutral"),
    "sneak": ([[("sneak", 0.6), ("sneak2", 0.6)]], "worried"),
    "yawn": ([[("yawn", 3), ("stretch", 1.5)], [("stretch", 1.5), ("yawn", 2.5)]], "sleepy"),
    "stretch": ([[("stand", 0.4), ("stretch", 2.5), ("calm", 1)]], "neutral"),
    "refuse": ([[("no", 0.8), ("no2", 0.8), ("no", 0.8), ("no2", 0.8)], [("stop", 1.2), ("no", 1)]], "worried"),
    "wait": ([[("wait", 2), ("wait2", 2)], [("wait2", 2), ("look_up", 1.5), ("wait", 1.5)]], "neutral"),
    "rage": ([[("rage", 0.6), ("rage2", 0.6), ("rage", 0.6), ("rage2", 0.6)], [("rage", 1), ("fist", 1.2), ("rage2", 1)]], "angry"),
    "swoon": ([[("chest", 2), ("swoon", 2)], [("swoon", 2.5), ("chest", 1.5)]], "happy"),
    "listen": ([[("listen", 3), ("look_up", 1)], [("wait", 1), ("listen", 3)]], "neutral"),
    "idea": ([[("stand", 0.4), ("idea", 2.5), ("count2", 1)], [("scratch", 1.2), ("idea", 2.5)]], "happy"),
    "pray": ([[("pray", 3), ("sad2", 1.5)], [("pray", 2.5), ("pray", 1)]], "worried"),
    "stumble": ([[("stand", 0.3), ("stumble", 1.2), ("shocked", 1.4)]], "shocked"),
    "toast": ([[("toast", 2.5), ("hold2", 1.5)]], "happy"),
    "look up": ([[("look_up", 3), ("stand", 1)]], "neutral"),
    "look down": ([[("look_down", 3), ("sad", 1)]], "neutral"),
    "carry": ([[("carry", 3), ("hold", 1.5)]], "neutral"),
}
for _n, (_r, _f) in _NEW_POSES.items():
    ROUTINES[_n] = _r
    POSES[_n] = dict(la=(-14, -6), ra=(14, 6), ll=(-9, -4), rl=(9, 4), lean=0, face=_f)
POSE_WORDS.update({
    "applause": "clap", "applauding": "clap", "clapping": "clap", "bravo": "clap", "dancing": "dance", "party dance": "dance",
    "groove": "dance", "bowing": "bow", "thank you": "bow", "thanks": "bow", "salute": "salute", "saluting": "salute", "military": "salute",
    "thumbs up pose": "thumbs", "approve": "thumbs", "approving": "thumbs", "like it": "thumbs", "good job": "thumbs",
    "surrender": "hands up", "hands up": "hands up", "robbed": "hands up", "freeze": "hands up", "arrested": "hands up",
    "halt": "stop", "stop sign": "stop", "hold on": "stop", "wait a second": "stop", "flexing": "flex", "strong": "flex",
    "muscle": "flex", "muscles": "flex", "gym": "flex", "swipe": "phone", "scrolling": "phone", "texting": "phone", "on phone": "phone",
    "looking at phone": "phone", "tiptoe": "sneak", "sneaking": "sneak", "stealth": "sneak", "yawning": "yawn", "sleepy": "yawn",
    "bored": "yawn", "stretching": "stretch", "no way": "refuse", "refuse": "refuse", "refusing": "refuse", "decline": "refuse",
    "deny": "refuse", "nope": "refuse", "waiting": "wait", "wait": "wait", "patient": "wait", "impatient": "wait",
    "furious pose": "rage", "tantrum": "rage", "rage": "rage", "raging": "rage", "angry pose": "rage", "in love": "swoon",
    "swoon": "swoon", "crush": "swoon", "romantic": "swoon", "lovestruck pose": "swoon", "listening": "listen", "eavesdrop": "listen", "ear": "listen",
    "eureka": "idea", "aha": "idea", "bright idea": "idea", "got an idea": "idea", "pray": "pray", "praying": "pray", "beg": "pray",
    "begging": "pray", "please": "pray", "hope": "pray", "hoping": "pray", "trip": "stumble", "stumbling": "stumble",
    "slip": "stumble", "slipping": "stumble", "cheers": "toast", "toasting": "toast", "celebrate drink": "toast",
    "look up": "look up", "looking up": "look up", "sky": "look up", "look down": "look down", "looking down": "look down",
    "ashamed": "look down", "carrying": "carry", "kneeling": "crouch", "propose": "crouch", "typing": "sit", "working": "sit",
    "studying": "sit", "driving": "sit", "meeting": "sit", "stand still": "stand", "talk": "present", "talking": "present",
    "lecture": "present", "teach": "present", "teaching": "present", "pitch": "present", "advise": "present",
    "ok": "thumbs", "cool pose": "salute", "relax": "stand", "relaxed": "stand", "calm": "stand", "chill": "stand",
})
AIR = {"air"}


def _blend(p0: dict, p1: dict, t: float) -> dict:
    out = {}
    for k in ("la", "ra", "ll", "rl"):  # por el camino más corto: el brazo nunca da la vuelta entera
        out[k] = tuple(a + (((b - a + 180) % 360) - 180) * t for a, b in zip(p0[k], p1[k]))
    for k in ("lean", "tilt", "look"):
        out[k] = p0.get(k, 0) + (p1.get(k, 0) - p0.get(k, 0)) * t
    for k in ("xla", "xra"):  # brazo estirado (exageración de dibujo animado)
        out[k] = p0.get(k, 1.0) + (p1.get(k, 1.0) - p0.get(k, 1.0)) * t
    for k in ("sit", "floor", "lie"):
        out[k] = p1.get(k, False) if t > 0.5 else p0.get(k, False)
    return out


def _antic(x: float) -> float:
    """Anticipación (un pequeño gesto contrario) y después llegada con rebote."""
    if x <= 0:
        return 0.0
    if x < 0.22:
        return -0.07 * math.sin(math.pi * x / 0.22)
    return _back((x - 0.22) / 0.78)


def _mirror(p: dict) -> dict:
    q = dict(p)
    q["la"] = (-p["ra"][0], -p["ra"][1])
    q["ra"] = (-p["la"][0], -p["la"][1])
    q["ll"] = (-p["rl"][0], -p["rl"][1])
    q["rl"] = (-p["ll"][0], -p["ll"][1])
    q["lean"], q["tilt"], q["look"] = -p["lean"], -p["tilt"], -p["look"]
    q["xla"], q["xra"] = p.get("xra", 1.0), p.get("xla", 1.0)
    return q


# --------------------------------------------------------------------------- gestos, tercera tanda
_NEW_KEYS3 = {
    "pump1": dict(la=(-14, -6), ra=(150, 178), ll=(-12, -6), rl=(12, 6), lean=-3),
    "pump2": dict(la=(-14, -6), ra=(120, 150), ll=(-12, -6), rl=(12, 6), lean=-1),
    "wave_b1": dict(la=(-118, -165), ra=(118, 165), ll=(-9, -4), rl=(9, 4)),
    "wave_b2": dict(la=(-130, -150), ra=(130, 150), ll=(-9, -4), rl=(9, 4)),
    "shiver1": dict(la=(-36, 84), ra=(36, -84), ll=(-8, -3), rl=(8, 3), lean=-4, tilt=4),
    "shiver2": dict(la=(-32, 90), ra=(32, -90), ll=(-10, -5), rl=(10, 5), lean=-6, tilt=-4),
    "throw1": dict(la=(-14, -6), ra=(160, 100), ll=(-14, -6), rl=(14, 6), lean=6),
    "throw2": dict(la=(-14, -6), ra=(70, 40), ll=(-18, -8), rl=(16, 10), lean=-12, look=0.3),
    "push": dict(la=(78, 92), ra=(84, 92), ll=(-22, -8), rl=(18, 8), lean=-18, look=0.3),
    "push2": dict(la=(72, 90), ra=(78, 90), ll=(-18, -6), rl=(14, 6), lean=-14, look=0.3),
    "pull": dict(la=(60, 86), ra=(70, 90), ll=(-16, -8), rl=(14, 6), lean=14, look=0.3),
    "pull2": dict(la=(54, 84), ra=(64, 88), ll=(-14, -6), rl=(12, 6), lean=10, look=0.3),
    "shy1": dict(la=(-8, 28), ra=(8, -28), ll=(-6, -2), rl=(12, 4), lean=4, tilt=14, look=0.2),
    "shy2": dict(la=(-10, 34), ra=(10, -34), ll=(-12, -4), rl=(6, 2), lean=6, tilt=18, look=0.25),
    "proud": dict(la=(-48, 38), ra=(48, -38), ll=(-12, -6), rl=(12, 6), lean=6, tilt=-6),
    "sob1": dict(la=(-24, 168), ra=(24, -168), ll=(-8, -3), rl=(8, 3), lean=-8, tilt=10),
    "sob2": dict(la=(-20, 160), ra=(20, -160), ll=(-8, -3), rl=(8, 3), lean=-12, tilt=14),
    "kick1": dict(la=(-60, -20), ra=(50, 30), ll=(-6, -2), rl=(70, 8), lean=6),
    "kick2": dict(la=(-30, -10), ra=(30, 10), ll=(-10, -4), rl=(16, 8), lean=-4),
    "sitphone": dict(la=(-4, 70), ra=(34, -72), ll=(88, 0), rl=(84, -4), sit=True, tilt=14, lean=-6),
    "sitsad": dict(la=(8, 40), ra=(14, -34), ll=(88, 0), rl=(84, -4), sit=True, tilt=16, lean=-10),
    "sitcheer": dict(la=(-150, -170), ra=(150, 170), ll=(88, 0), rl=(84, -4), sit=True, lean=2),
    "bal1": dict(la=(-92, -8), ra=(88, 10), ll=(-8, -3), rl=(18, 4), lean=2, tilt=4),
    "bal2": dict(la=(-84, -12), ra=(96, 6), ll=(-16, -4), rl=(8, 3), lean=-2, tilt=-4),
    "reach": dict(la=(-14, -6), ra=(130, 44), ll=(-12, -6), rl=(16, 8), lean=-6, look=0.35),
    "reach2": dict(la=(-14, -6), ra=(100, 60), ll=(-12, -6), rl=(16, 8), lean=-10, look=0.35),
    "offer": dict(la=(66, 96), ra=(72, 98), ll=(-9, -4), rl=(9, 4), lean=-2, look=0.3),
    "offer2": dict(la=(54, 90), ra=(62, 92), ll=(-9, -4), rl=(9, 4), lean=-4, look=0.3),
}
for _k, _v in _NEW_KEYS3.items():
    _v.setdefault("lean", 0)
    _v.setdefault("tilt", 0)
    _v.setdefault("look", 0)
    KEY[_k] = _v
_NEW_NO_CLAMP |= set(_NEW_KEYS3) - {"pump1", "pump2", "throw1", "throw2", "kick2", "reach", "reach2"}
_NEW_POSES3 = {
    "fist pump": ([[("pump1", 0.7), ("pump2", 0.5), ("pump1", 0.7), ("pump2", 0.5)], [("stand", 0.3), ("pump1", 1), ("cheer", 1.5)]], "happy"),
    "wave both": ([[("wave_b1", 0.6), ("wave_b2", 0.6), ("wave_b1", 0.6), ("wave_b2", 0.6)]], "happy"),
    "shiver": ([[("shiver1", 0.35), ("shiver2", 0.35), ("shiver1", 0.35), ("shiver2", 0.35)]], "worried"),
    "throw": ([[("stand", 0.4), ("throw1", 0.5), ("throw2", 0.35), ("stand", 1)]], "determined"),
    "push": ([[("push", 0.8), ("push2", 0.8), ("push", 0.8), ("push2", 0.8)]], "determined"),
    "pull": ([[("pull", 0.9), ("pull2", 0.6), ("pull", 0.9), ("pull2", 0.6)]], "determined"),
    "shy": ([[("shy1", 2), ("shy2", 1.5)], [("shy2", 1.5), ("shy1", 2)]], "shy"),
    "proud": ([[("proud", 2.5), ("flex2", 1.5)], [("hips", 1.5), ("proud", 2.5)]], "smug"),
    "scratch": ([[("scratch", 2.5), ("shrug", 1.5)], [("scratch", 1.5), ("palms", 1.5), ("scratch", 1.5)]], "worried"),
    "sob": ([[("sob1", 0.6), ("sob2", 0.6), ("sob1", 0.6), ("sob2", 0.6)]], "sob"),
    "kick": ([[("stand", 0.4), ("kick1", 0.35), ("kick2", 0.6), ("stand", 0.6)]], "angry"),
    "sit phone": ([[("sitphone", 3)]], "neutral"),
    "sit sad": ([[("sitsad", 3), ("sit_think", 1.5)]], "sad"),
    "sit cheer": ([[("sit", 0.6), ("sitcheer", 2.5), ("sit", 1)]], "happy"),
    "balance": ([[("bal1", 0.7), ("bal2", 0.7), ("bal1", 0.7), ("bal2", 0.7)]], "worried"),
    "reach": ([[("reach", 1.2), ("reach2", 1.2), ("reach", 1.2)]], "hopeful"),
    "offer": ([[("offer", 2), ("offer2", 1.5)], [("offer2", 1.5), ("offer", 2)]], "happy"),
}
for _n, (_r, _f) in _NEW_POSES3.items():
    ROUTINES[_n] = _r
    POSES[_n] = dict(la=(-14, -6), ra=(14, 6), ll=(-9, -4), rl=(9, 4), lean=0, face=_f)
    if _n.startswith("sit "):
        POSES[_n]["sit"] = True
POSE_WORDS.update({
    "fist pump": "fist pump", "yes!": "fist pump", "victory": "fist pump", "triumph": "fist pump", "nailed it": "fist pump",
    "waving both": "wave both", "farewell": "wave both", "goodbye": "wave both", "bye": "wave both", "attention wave": "wave both",
    "shivering": "shiver", "freezing": "shiver", "cold pose": "shiver", "trembling": "shiver", "throwing": "throw", "toss": "throw",
    "make it rain": "throw", "pushing": "push", "shove": "push", "pulling": "pull", "tug": "pull", "struggle": "pull",
    "shyly": "shy", "embarrassed pose": "shy", "bashful pose": "shy", "puffed up": "proud", "proud pose": "proud",
    "pride": "proud", "confused scratch": "scratch", "scratching head": "scratch", "puzzled": "scratch", "huh": "scratch",
    "bawling pose": "sob", "sobbing pose": "sob", "weeping pose": "sob", "kicking": "kick", "kick": "kick", "scrolling sitting": "sit phone",
    "sitting phone": "sit phone", "sitting sad": "sit sad", "depressed sitting": "sit sad", "sitting cheer": "sit cheer",
    "balancing": "balance", "tightrope": "balance", "wobble": "balance", "wobbling": "balance", "unstable": "balance",
    "reaching": "reach", "grab": "reach", "grabbing": "reach", "reach out": "reach", "offering": "offer", "give": "offer",
    "giving": "offer", "handing over": "offer", "donate": "offer", "receive": "offer",
})


class Performer:
    """Actuación de un monigote durante un plano: una secuencia de gestos que cambia a lo largo del plano,
    con pequeños movimientos de «hablar», cambios de peso y miradas. Cada `rnd` da una actuación distinta."""

    def __init__(self, pose: str, seconds: float, rnd: random.Random, face: str = "", energy: float = 1.0):
        self.name = pose if pose in ROUTINES else "stand"
        self.rnd = rnd
        routine = list(rnd.choice(ROUTINES[self.name]))
        # escenas largas: la rutina se repite con otra variante para no quedarse quieta
        total_w = sum(r[1] for r in routine)
        while total_w / max(seconds, 0.1) < 0.45 and len(routine) < 8:
            extra = rnd.choice(ROUTINES[self.name])
            routine += list(extra)
            total_w = sum(r[1] for r in routine)
        scale = seconds / total_w
        self.keys = []
        t = 0.0
        for item in routine:
            k, wgt = item[0], item[1]
            self.keys.append((t, KEY[k], item[2] if len(item) > 2 else "", k))
            t += wgt * scale
        start = {"sit": "sit", "crouch": "hug", "lie": "lie", "sit phone": "sit", "sit sad": "sit", "sit cheer": "sit"}.get(self.name, "stand")
        self.start = KEY[start]
        self.face = face
        self.trans = rnd.uniform(0.22, 0.34)
        self.ph = [rnd.uniform(0, 6.28) for _ in range(6)]
        self.fr = [rnd.uniform(0.7, 1.6) for _ in range(6)]
        self.amp = rnd.uniform(4, 9) * energy

    def key_at(self, t: float) -> str:
        cur = self.keys[0][3]
        for t0, _, _, name in self.keys:
            if t >= t0:
                cur = name
        return cur

    NO_CLAMP = {"guard", "jab", "cross_p", "hug", "hug2", "lie", "lie2", "clap", "headgrab", "facepalm", "chin2"} | _NEW_NO_CLAMP

    def pose(self, t: float) -> dict:
        p = self._pose(t)
        p["hands"] = HAND_KINDS.get(self.key_at(t), ("relaxed", "relaxed"))
        if self.key_at(t) in self.NO_CLAMP or p.get("sit") or p.get("lie") or p.get("floor"):
            return p
        # de frente, el antebrazo no debe cruzar el pecho en horizontal: se ve como un brazo roto
        la, ra = p["la"], p["ra"]
        if 35 < la[1] < 140 and la[0] < 60:
            p["la"] = (la[0], 35.0)
        if -140 < ra[1] < -35 and ra[0] > -60:
            p["ra"] = (ra[0], -35.0)
        return p

    def key_start(self, t: float) -> float:
        st = 0.0
        for t0, _, _, _ in self.keys:
            if t >= t0:
                st = t0
        return st

    def air(self, t: float) -> float:
        """Altura del salto (0..1) en el segundo t."""
        if self.key_at(t) != "air":
            return 0.0
        nxt = [t0 for t0, _, _, _ in self.keys if t0 > t]
        st = self.key_start(t)
        dur = (nxt[0] if nxt else st + 0.5) - st
        u = (t - st) / max(dur, 0.05)
        return max(0.0, 4 * u * (1 - u))

    def squash(self, t: float) -> float:
        """Estiramiento vertical (>1) al despegar y aplastamiento (<1) al aterrizar."""
        k = self.key_at(t)
        u = t - self.key_start(t)
        if k == "air" and u < 0.15:
            return 1.12 - u * 0.8
        if k == "land" and u < 0.18:
            return 0.84 + u * 0.9
        if k == "prep":
            return 0.92
        return 1.0

    def face_at(self, t: float, default: str) -> str:
        f = self.face or default
        for t0, _, kf, _ in self.keys:
            if t >= t0 and kf:
                f = kf
        return f

    def _pose(self, t: float) -> dict:
        prev = self.start
        cur = self.keys[0][1]
        t_start = 0.0
        for k, (t0, kp, _, _) in enumerate(self.keys):
            if t >= t0:
                prev = self.keys[k - 1][1] if k > 0 else self.start
                cur, t_start = kp, t0
        key0 = self.key_at(t)
        trans = 0.07 if key0 in STRIKES else (0.16 if key0 in ("air", "land", "prep") else self.trans)
        x = (t - t_start) / trans
        ease = (_back(x) if key0 in STRIKES or key0 in ("air", "land", "prep") else _antic(x)) if x < 1 else 1.0
        p = _blend(prev, cur, ease)
        if key0 not in STRIKES and key0 not in ("air", "land", "prep"):
            # los antebrazos llegan un poco después que los hombros (arrastre) y se asientan con un temblor que se apaga
            x2 = max(0.0, (t - t_start) / trans - 0.28)
            e2 = _antic(x2) if x2 < 1 else 1.0
            pl = _blend(prev, cur, e2)
            p["la"] = (p["la"][0], pl["la"][1])
            p["ra"] = (p["ra"][0], pl["ra"][1])
            if x >= 1:
                su = t - t_start - trans
                mag = min(1.0, max(abs(((cur["ra"][1] - prev["ra"][1] + 180) % 360) - 180),
                                    abs(((cur["la"][1] - prev["la"][1] + 180) % 360) - 180)) / 70.0)
                dmp = math.exp(-5.0 * su) * math.sin(16.0 * su) * 5.0 * mag
                p["la"] = (p["la"][0] - dmp * 0.5, p["la"][1] - dmp)
                p["ra"] = (p["ra"][0] + dmp * 0.5, p["ra"][1] + dmp)
        n = self.name
        if n in ("walk", "run"):
            amp = 28 if n == "walk" else 44
            f = 1.7 if n == "walk" else 2.6
            ph = (t + self.ph[0]) * 2 * math.pi * f
            c, s_ = math.sin(ph), math.cos(ph)
            knee = 26 if n == "walk" else 62
            # la pierna que avanza dobla la rodilla (la espinilla se queda atrás) y la de apoyo va casi recta
            p["ll"] = (-amp * c, -amp * c - knee * max(0.0, -s_) - 6)
            p["rl"] = (amp * c, amp * c - knee * max(0.0, s_) - 6)
            elb = 22 if n == "walk" else 75
            p["la"] = (amp * 0.7 * c, amp * 0.7 * c + elb + 10 * max(0.0, c))
            p["ra"] = (-amp * 0.7 * c, -amp * 0.7 * c + elb + 10 * max(0.0, -c))
            p["tilt"] += 2.5 * s_
            return p
        key = self.key_at(t)
        a = self.amp
        def nz(i):
            return math.sin(t * self.fr[i] * 2 * math.pi + self.ph[i]) * 0.6 + math.sin(t * self.fr[i] * 4.7 + self.ph[i] * 2) * 0.4
        if key == "wave":
            p["ra"] = (p["ra"][0], p["ra"][1] + 26 * math.sin(t * 2 * math.pi * 2.2 + self.ph[0]))
        elif key in ("cheer", "yes", "fist"):
            k = math.sin(t * 2 * math.pi * 1.8 + self.ph[0])
            p["la"] = (p["la"][0] + 12 * k, p["la"][1] + 16 * k)
            p["ra"] = (p["ra"][0] - 12 * k, p["ra"][1] - 16 * k)
        elif key == "clap":
            k = abs(math.sin(t * 2 * math.pi * 2.0))
            p["la"] = (p["la"][0] - 14 * k, p["la"][1] - 30 * k)
            p["ra"] = (p["ra"][0] + 14 * k, p["ra"][1] + 30 * k)
        elif key == "count":
            k = math.sin(t * 2 * math.pi * 1.2)
            p["ra"] = (p["ra"][0] + 6 * k, p["ra"][1] + 12 * k)
        elif key == "guard":  # en guardia: rebota sobre los pies
            k = math.sin(t * 2 * math.pi * 2.4)
            p["la"] = (p["la"][0] + 5 * k, p["la"][1] + 6 * k)
            p["ra"] = (p["ra"][0] + 5 * k, p["ra"][1] + 6 * k)
            p["lean"] += 2 * k
            return p
        elif key in ("hug", "hug2", "lie", "lie2"):  # quieto, solo respira
            p["tilt"] += 2.5 * math.sin(t * 2 * math.pi * 0.3 + self.ph[0])
            return p
        elif key in STRIKES or key in ("prep", "air", "land"):
            return p
        elif key in HOLDS:
            p["ra"] = (p["ra"][0] + a * 0.3 * nz(0), p["ra"][1] + a * 0.4 * nz(1))
        else:  # gesticular mientras «habla»: brazos, cabeza y peso
            p["la"] = (p["la"][0] + a * 0.5 * nz(0), p["la"][1] + a * nz(1))
            p["ra"] = (p["ra"][0] + a * 0.5 * nz(2), p["ra"][1] + a * nz(3))
        p["tilt"] += 4 * nz(4)
        p["lean"] += 1.5 * nz(5)
        w2 = 2 * math.pi
        # respiración y cambios de peso: nadie se queda clavado en el suelo
        if not (p.get("sit") or p.get("lie") or p.get("floor")):
            p["lean"] += 0.8 * math.sin(w2 * 0.27 * t + self.ph[1])
            sh = math.sin(w2 * 0.11 * t + self.ph[2])
            if key in ("stand", "relax", "hips", "cross", "explain", "explain2", "present", "present2", "think", "scratch", "chin2",
                       "shrug", "palms", "wait", "wait2", "calm", "shy1", "shy2", "proud", "listen", "chest", "swoon", "thumb", "thumb2",
                       "idea", "count", "count2", "pray", "carry", "look_up", "look_down", "phone", "phone2", "hold", "hold2", "point", "point_you"):
                p["ll"] = (p["ll"][0] + 2.4 * sh, p["ll"][1])
                p["rl"] = (p["rl"][0] + 2.4 * sh, p["rl"][1])
                p["lean"] += 1.1 * sh
        # movimientos propios de cada gesto
        if key in ("dance1", "dance2", "dance3"):
            p["lean"] += 5 * math.sin(w2 * 1.4 * t)
            p["tilt"] += 6 * math.sin(w2 * 1.4 * t + 1.2)
            p["ll"] = (p["ll"][0] + 7 * math.sin(w2 * 1.4 * t), p["ll"][1] + 8 * max(0.0, math.sin(w2 * 1.4 * t)))
            p["rl"] = (p["rl"][0] - 7 * math.sin(w2 * 1.4 * t), p["rl"][1] + 8 * max(0.0, -math.sin(w2 * 1.4 * t)))
        elif key in ("no", "no2"):
            p["tilt"] += 9 * math.sin(w2 * 2.3 * t)
            p["lean"] += 1.5 * math.sin(w2 * 2.3 * t)
        elif key in ("thumb", "thumb2", "salute"):
            p["tilt"] += 4 * max(0.0, math.sin(w2 * 1.2 * t))
        elif key in ("sob1", "sob2", "shiver1", "shiver2", "rage", "rage2"):
            tr = 2.2 if key.startswith(("sob", "rage")) else 3.5
            p["tilt"] += tr * math.sin(w2 * 8.5 * t)
            p["lean"] += 0.6 * tr * math.sin(w2 * 7.0 * t + 1)
            p["la"] = (p["la"][0] + tr * math.sin(w2 * 9.0 * t), p["la"][1])
            p["ra"] = (p["ra"][0] - tr * math.sin(w2 * 9.0 * t + 0.6), p["ra"][1])
        elif key in ("push", "push2", "pull", "pull2"):
            k = math.sin(w2 * 1.2 * t)
            p["lean"] += 3.5 * k
            p["la"] = (p["la"][0] + 4 * k, p["la"][1])
            p["ra"] = (p["ra"][0] + 4 * k, p["ra"][1])
        elif key in ("bal1", "bal2"):
            k = math.sin(w2 * 1.3 * t)
            p["la"] = (p["la"][0] + 9 * k, p["la"][1])
            p["ra"] = (p["ra"][0] + 9 * k, p["ra"][1])
            p["lean"] += 3 * k
            p["tilt"] += 4 * k
        elif key in ("hands_up", "hands_up2", "stop", "stop2"):
            p["la"] = (p["la"][0], p["la"][1] + 3 * math.sin(w2 * 5 * t))
            p["ra"] = (p["ra"][0], p["ra"][1] - 3 * math.sin(w2 * 5 * t + 1))
        elif key in ("yawn", "stretch"):
            p["lean"] += 3 * math.sin(w2 * 0.5 * t)
        elif key in ("flex", "flex2", "proud"):
            p["lean"] += 2 * math.sin(w2 * 0.9 * t)
        elif key in ("pump1", "pump2", "wave_b1", "wave_b2", "sitcheer"):
            k = math.sin(w2 * 2.0 * t + self.ph[0])
            p["la"] = (p["la"][0] + 10 * k, p["la"][1] + 14 * k)
            p["ra"] = (p["ra"][0] - 10 * k, p["ra"][1] - 14 * k)
        return p


def draw_figure(d: ImageDraw.ImageDraw, foot: tuple[float, float], height: float, pose: dict, face: str,
                blink: bool, look: float = 0.0, color=INK, accent=None, bob: float = 0.0) -> dict:
    """Dibuja el monigote con los pies en `foot` (x, y). Devuelve la mano derecha y la cabeza (centro y radio)."""
    L = height
    lw = max(3, L * 0.04)
    thigh, shin, torso, upper, fore, head_r = 0.21 * L, 0.20 * L, 0.27 * L, 0.15 * L, 0.14 * L, 0.125 * L
    x, y = foot
    sit = pose.get("sit")
    hip_y = y - (thigh + shin) * 0.97 + bob
    if sit:
        hip_y = y - shin * 1.02
    hip = (x, hip_y)
    lx, ly = _dir(180 + pose.get("lean", 0))
    neck = (hip[0] + lx * torso, hip[1] + ly * torso)
    tilt = pose.get("tilt", 0)
    tx, ty = _dir(180 + pose.get("lean", 0) + tilt * 0.6)
    hc = (neck[0] + tx * head_r * 1.15, neck[1] + ty * head_r * 1.15)
    sh = (hip[0] + lx * torso * 0.86, hip[1] + ly * torso * 0.86)
    for key in ("ll", "rl"):
        a1, a2 = pose[key]
        kx, ky = _dir(a1)
        knee = (hip[0] + kx * thigh, hip[1] + ky * thigh)
        fx, fy = _dir(a2)
        ft = (knee[0] + fx * shin, knee[1] + fy * shin)
        if sit:
            ft = (knee[0] + fx * shin, min(knee[1] + fy * shin, y))
        _line(d, [hip, knee, ft], lw, color)
    _line(d, [hip, neck], lw, color)
    hand_r = sh
    hands = []
    for key in ("la", "ra"):
        a1, a2 = pose[key]
        ex, ey = _dir(a1)
        elbow = (sh[0] + ex * upper, sh[1] + ey * upper)
        hx, hy = _dir(a2)
        hand = (elbow[0] + hx * fore, elbow[1] + hy * fore)
        _line(d, [sh, elbow, hand], lw, color)
        hands.append(hand)
        if key == "ra":
            hand_r = hand
    r = head_r
    d.ellipse((hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r), fill=WHITE, outline=color, width=int(lw))
    if accent is not None:  # rasgo propio: un mechón del color de acento
        d.chord((hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r), 220, 320, fill=accent)
        d.arc((hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r), 0, 360, fill=color, width=int(lw))
    # las manos que tapan la cara se dibujan encima
    for hnd in hands:
        if math.hypot(hnd[0] - hc[0], hnd[1] - hc[1]) < r * 1.1:
            d.ellipse((hnd[0] - lw * 0.9, hnd[1] - lw * 0.9, hnd[0] + lw * 0.9, hnd[1] + lw * 0.9), fill=color)
    _face(d, hc, r, face, blink, look + pose.get("look", 0) + tilt * 0.01, color)
    return {"hand": hand_r, "head": hc, "r": r, "hip": hip}


def _shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c[:3])


def _capsule(d, pts, w, fill):
    pts = [(float(x), float(y)) for x, y in pts]
    d.line(pts, fill=fill, width=max(1, int(w)), joint="curve")
    r = w / 2
    for x, y in pts:
        d.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def _hose(a, j, c, n: int = 11) -> list:
    """Miembro «de goma»: curva suave que pasa por el codo o la rodilla en vez de un ángulo recto."""
    cx, cy = 2 * j[0] - (a[0] + c[0]) / 2, 2 * j[1] - (a[1] + c[1]) / 2
    out = []
    for k in range(n):
        u = k / (n - 1)
        out.append(((1 - u) ** 2 * a[0] + 2 * u * (1 - u) * cx + u * u * c[0],
                    (1 - u) ** 2 * a[1] + 2 * u * (1 - u) * cy + u * u * c[1]))
    return out


def draw_figure_cine(d: ImageDraw.ImageDraw, foot: tuple[float, float], height: float, pose: dict, face: str,
                     blink: bool, look: float = 0.0, cloth=(150, 96, 70), pants=(44, 46, 58), light: int = 1,
                     bob: float = 0.0, outfit: dict | None = None) -> dict:
    """Personaje «de cine»: cabeza negra redonda con ojos blancos, ropa con volumen y una luz de borde.
    `outfit` (ver make_outfit) cambia la prenda, los colores y los complementos."""
    ou = outfit or {}
    kind = ou.get("kind", "jacket")
    L = height
    thigh, shin, torso, upper, fore, head_r = 0.21 * L, 0.20 * L, 0.27 * L, 0.15 * L, 0.14 * L, 0.15 * L
    limb = L * 0.075
    x, y = foot
    sit = pose.get("sit")
    reach = max(thigh * _dir(pose[k][0])[1] + shin * _dir(pose[k][1])[1] for k in ("ll", "rl"))
    hip_y = y - min((thigh + shin) * 0.97, reach * 0.99) + bob
    if sit:
        hip_y = y - shin * 1.02
    if pose.get("floor"):
        hip_y = y - limb * 0.6
    if pose.get("lie"):
        hip_y = y - L * 0.25
    hip = (x, hip_y)
    lean = pose.get("lean", 0)
    lx, ly = _dir(180 + lean)
    neck = (hip[0] + lx * torso, hip[1] + ly * torso)
    tilt = pose.get("tilt", 0)
    tx, ty = _dir(180 + lean * 0.85 + tilt * 0.25)
    hc = (neck[0] + tx * head_r * 0.98, neck[1] + ty * head_r * 0.98)
    sh = (hip[0] + lx * torso * 0.84, hip[1] + ly * torso * 0.84)
    px_, py_ = ly, -lx  # perpendicular al tronco
    if pose.get("lie"):
        sit = True  # los pies no bajan del colchón
        y = hip_y + limb * 0.4
    if pose.get("floor"):
        sit = True
    dark_cloth, rim_cloth = _shade(cloth, 0.72), _shade(cloth, 1.35)
    dark_pants = _shade(pants, 0.75)
    shoe = ou.get("shoes", (24, 24, 28))
    skin = (22, 22, 28)
    ol_w = max(2, int(L * 0.0095))
    lsg = 1 if light > 0 else -1
    OL = lambda c: _shade(c, 0.34)
    fdir0 = ou.get("facing", 1)

    def limb_draw(pts, w, col, hl=True):
        """Miembro con contorno oscuro, relleno y un reflejo fino en el lado iluminado."""
        _capsule(d, pts, w + ol_w * 2, OL(col))
        _capsule(d, pts, w, col)
        if hl:
            _capsule(d, [(x + w * 0.2 * lsg, y_ - w * 0.04) for x, y_ in pts], w * 0.22, _shade(col, 1.32))

    def shoe_draw(ft, col):
        """Zapatilla de una pieza: cúpula suave con la puntera hacia delante y una suela fina debajo."""
        f = fdir0
        heel, toe = limb * 0.8, limb * 1.6
        yb = ft[1] + limb * 0.64         # apoyo en el suelo (tapa el final redondo de la pierna)
        top = ft[1] - limb * 0.62
        sole_h = limb * 0.24
        x_heel, x_toe = ft[0] - f * heel, ft[0] + f * toe
        x0, x1 = min(x_heel, x_toe), max(x_heel, x_toe)
        hgt = (yb - sole_h) - top
        # cúpula: media elipse con la parte plana sobre la suela
        d.chord((x0, top, x1, top + hgt * 2), 180, 360, fill=col, outline=OL(col), width=ol_w)
        # suela redondeada de punta a talón
        d.rounded_rectangle((x0 - ol_w * 0.5, yb - sole_h, x1 + ol_w * 0.5, yb), radius=int(sole_h / 2),
                            fill=_shade(col, 0.72) if sum(col) > 500 else (236, 234, 226), outline=OL(col), width=ol_w)
        # brillo suave en la puntera
        bx = x_toe - f * limb * 0.55
        d.arc((bx - limb * 0.35, top + hgt * 0.25, bx + limb * 0.35, top + hgt * 0.95), 200 if f > 0 else 250, 290 if f > 0 else 340,
              fill=_shade(col, 1.25) if sum(col) < 600 else (255, 255, 255), width=max(1, ol_w))

    def leg(key, col):
        a1, a2 = pose[key]
        sg_ = 1 if key == "ll" else -1  # px_ apunta a la izquierda: la pierna izquierda nace a la izquierda de la cadera
        h0 = (hip[0] + px_ * sg_ * limb * 0.42, hip[1] + py_ * sg_ * limb * 0.42)
        kx, ky = _dir(a1)
        knee = (h0[0] + kx * thigh, h0[1] + ky * thigh)
        fx, fy = _dir(a2)
        ft = (knee[0] + fx * shin, knee[1] + fy * shin)
        if sit:
            ft = (knee[0] + fx * shin, min(knee[1] + fy * shin, y))
        pts = _hose(h0, knee, ft)
        limb_draw(pts, limb * 1.1, col)
        kn = pts[len(pts) // 2]
        d.line((kn[0] - limb * 0.35, kn[1] - limb * 0.15, kn[0] + limb * 0.1, kn[1] + limb * 0.05), fill=_shade(col, 0.7), width=max(1, ol_w // 2))
        shoe_draw(ft, shoe)

    def arm(key, col):
        a1, a2 = pose[key]
        ex, ey = _dir(a1)
        side = 1 if key == "la" else -1  # px_ apunta a la izquierda de la pantalla: «la» va al hombro izquierdo
        s0 = (sh[0] + px_ * side * L * 0.075, sh[1] + py_ * side * L * 0.075)
        xs = pose.get("x" + key, 1.0)
        elbow = (s0[0] + ex * upper * xs, s0[1] + ey * upper * xs)
        hx, hy = _dir(a2)
        hand = (elbow[0] + hx * fore * xs, elbow[1] + hy * fore * xs)
        pts = _hose(s0, elbow, hand)
        if kind == "tee":  # manga corta: brazo oscuro y solo la manga del color de la camiseta
            _capsule(d, pts, limb * 0.9 + ol_w * 2, (60, 62, 76))
            _capsule(d, pts, limb * 0.9, skin)
            _capsule(d, pts[:4], limb * 1.3 + ol_w * 2, OL(col))
            _capsule(d, pts[:4], limb * 1.3, col)
            _capsule(d, [(x + limb * 0.26 * lsg, y_) for x, y_ in pts[:3]], limb * 0.26, _shade(col, 1.32))
        else:
            limb_draw(pts, limb * 1.14, col)
            # puño de la manga y pliegue del codo
            _capsule(d, pts[-3:], limb * 1.2, _shade(col, 0.8))
            ej = pts[len(pts) // 2]
            d.line((ej[0] - limb * 0.5, ej[1] + limb * 0.1, ej[0] + limb * 0.4, ej[1] - limb * 0.1), fill=_shade(col, 0.66), width=max(1, ol_w // 2))
        hr = limb * 0.54
        d.ellipse((hand[0] - hr, hand[1] - hr, hand[0] + hr, hand[1] + hr), fill=(66, 68, 84))
        d.ellipse((hand[0] - hr * 0.84, hand[1] - hr * 0.84, hand[0] + hr * 0.84, hand[1] + hr * 0.84), fill=(20, 20, 24))
        tq = (-hy * side, hx * side)  # el pulgar sale hacia un lado de la mano
        tc = (hand[0] + tq[0] * hr * 0.85 - hx * hr * 0.1, hand[1] + tq[1] * hr * 0.85 - hy * hr * 0.1)
        tr_ = hr * 0.42
        d.ellipse((tc[0] - tr_, tc[1] - tr_, tc[0] + tr_, tc[1] + tr_), fill=(66, 68, 84))
        d.ellipse((tc[0] - tr_ * 0.8, tc[1] - tr_ * 0.8, tc[0] + tr_ * 0.8, tc[1] + tr_ * 0.8), fill=(20, 20, 24))
        return hand

    # brazo y pierna del fondo, más oscuros
    back_arm, front_arm = ("la", "ra") if light > 0 else ("ra", "la")
    leg("ll" if light > 0 else "rl", dark_pants)
    leg("rl" if light > 0 else "ll", pants)
    hands = {back_arm: arm(back_arm, dark_cloth)}
    # tronco: chaqueta ensanchada en los hombros
    sw, hw = L * 0.115, L * 0.095
    body = [(sh[0] - px_ * sw, sh[1] - py_ * sw), (sh[0] + px_ * sw, sh[1] + py_ * sw),
            (hip[0] + px_ * hw, hip[1] + py_ * hw + L * 0.02), (hip[0] - px_ * hw, hip[1] - py_ * hw + L * 0.02)]
    up = (lx, ly)

    def at(base, k, side=0.0):  # punto a `k` de torso desde `base` (hacia arriba si k>0) y `side` de lado
        return (base[0] + up[0] * torso * k + px_ * L * side, base[1] + up[1] * torso * k + py_ * L * side)

    r0 = L * 0.06
    d.ellipse((sh[0] - sw - r0 * 0.2, sh[1] - r0, sh[0] + sw + r0 * 0.2, sh[1] + r0 * 1.2), fill=cloth, outline=OL(cloth), width=ol_w)
    d.polygon(body, fill=cloth)
    up = (lx, ly)
    dn = (-lx, -ly)
    # sombra en el lado opuesto a la luz
    if light > 0:
        a0, a1, b0, b1 = body[0], body[3], body[1], body[2]
    else:
        a0, a1, b0, b1 = body[1], body[2], body[0], body[3]
    k_ = 0.3
    i0 = (a0[0] + (b0[0] - a0[0]) * k_, a0[1] + (b0[1] - a0[1]) * k_)
    i1 = (a1[0] + (b1[0] - a1[0]) * k_, a1[1] + (b1[1] - a1[1]) * k_)
    d.polygon([a0, i0, i1, a1], fill=_shade(cloth, 0.84))
    # dobladillo inferior
    hm = L * 0.05
    d.polygon([body[3], body[2], (body[2][0] + up[0] * hm, body[2][1] + up[1] * hm), (body[3][0] + up[0] * hm, body[3][1] + up[1] * hm)],
              fill=_shade(cloth, 0.8))
    d.line((body[3][0] + up[0] * hm, body[3][1] + up[1] * hm, body[2][0] + up[0] * hm, body[2][1] + up[1] * hm), fill=_shade(cloth, 0.6), width=max(1, ol_w // 2))
    # luz de borde en el lado iluminado
    edge = [body[1], body[2]] if light > 0 else [body[0], body[3]]
    d.line(edge, fill=rim_cloth, width=max(2, int(L * 0.018)))
    # contorno: lados y bajo
    d.line([body[0], body[3], body[2], body[1]], fill=OL(cloth), width=ol_w, joint="curve")
    # pliegues de la tela
    for fk, fs in ((0.36, -0.55), (0.52, 0.6)):
        fp = at(hip, fk, hw / L * fs)
        d.line((fp[0], fp[1], fp[0] + px_ * L * 0.03 * lsg + up[0] * L * 0.03, fp[1] + py_ * L * 0.03 * lsg + up[1] * L * 0.03), fill=_shade(cloth, 0.7), width=max(1, ol_w // 2))

    if kind == "jacket":  # pliegue central (cremallera)
        d.line(((sh[0] + hip[0]) / 2 + px_ * 0, sh[1] + L * 0.03, hip[0], hip[1]), fill=dark_cloth, width=max(1, int(L * 0.008)))
    elif kind == "hoodie":  # bolsillo canguro y cordones
        d.polygon([at(hip, 0.36, hw / L * 0.95), at(hip, 0.36, -hw / L * 0.95), at(hip, 0.1, -hw / L), at(hip, 0.1, hw / L)], fill=dark_cloth)
        for sg in (-1, 1):
            d.line((at(sh, 0.04, sg * 0.03), at(sh, -0.16, sg * 0.03)), fill=(236, 236, 230), width=max(1, int(L * 0.008)))
    elif kind == "suit":  # camisa blanca, corbata y solapas
        a0, a1, v = at(sh, 0.12, 0.05), at(sh, 0.12, -0.05), at(sh, -0.34)
        d.polygon([a0, a1, v], fill=(244, 244, 240))
        d.polygon([at(sh, 0.10, 0.016), at(sh, 0.10, -0.016), at(sh, -0.14, -0.03), at(sh, -0.42), at(sh, -0.14, 0.03)], fill=ou.get("tie", RED))
        d.line((at(sh, 0.04, sw / L), v), fill=dark_cloth, width=max(1, int(L * 0.01)))
        d.line((at(sh, 0.04, -sw / L), v), fill=dark_cloth, width=max(1, int(L * 0.01)))
    elif kind == "sweater":  # rayas
        for k in (0.5, 0.62):
            d.line((at(hip, k, hw / L), at(hip, k, -hw / L)), fill=ou.get("stripe", rim_cloth), width=max(2, int(L * 0.026)))
    if kind in ("jacket", "sweater", "tee"):  # cuello de la prenda
        d.polygon([at(sh, 0.02, 0.07), at(sh, 0.02, -0.07), at(sh, 0.15, -0.045), at(sh, 0.15, 0.045)], fill=_shade(cloth, 0.7))
        d.line([at(sh, 0.02, 0.07), at(sh, 0.15, 0.045), at(sh, 0.15, -0.045), at(sh, 0.02, -0.07)], fill=OL(cloth), width=max(1, ol_w // 2 + 1))
    if kind in ("tee", "suit", "sweater"):  # cinturón con hebilla
        bp = [at(hip, 0.09, hw / L * 1.02), at(hip, 0.09, -hw / L * 1.02), at(hip, 0.015, -hw / L * 1.02), at(hip, 0.015, hw / L * 1.02)]
        d.polygon(bp, fill=(46, 36, 30))
        bc = at(hip, 0.052, 0.0)
        bs = L * 0.018
        d.rectangle((bc[0] - bs, bc[1] - bs, bc[0] + bs, bc[1] + bs), outline=GOLD, width=max(1, ol_w // 2))
    if ou.get("scarf"):  # bufanda
        sc_col = ou["scarf"]
        d.line((at(sh, 0.1, 0.075), at(sh, 0.1, -0.075)), fill=sc_col, width=max(3, int(L * 0.06)))
        d.polygon([at(sh, 0.04, 0.03 * -1 + 0.01), at(sh, 0.04, 0.07), at(sh, -0.3, 0.075), at(sh, -0.3, 0.025)], fill=_shade(sc_col, 0.85))
    hands[front_arm] = arm(front_arm, cloth)
    if kind == "hoodie":  # capucha caída sobre los hombros, detrás de la cabeza
        rr = head_r * 0.8
        d.ellipse((neck[0] - rr * 1.2, neck[1] - rr * 0.25, neck[0] + rr * 1.2, neck[1] + rr * 1.05), fill=dark_cloth, outline=OL(cloth), width=ol_w)
    d.line((neck[0], neck[1] + L * 0.01, hc[0], hc[1]), fill=(14, 14, 18), width=max(2, int(L * 0.05)))
    # cabeza negra con brillo
    r = head_r
    ear_x = hc[0] - ou.get("facing", 1) * r * 0.98
    d.ellipse((ear_x - r * 0.17, hc[1] - r * 0.08, ear_x + r * 0.17, hc[1] + r * 0.3), fill=(14, 14, 18), outline=(52, 52, 66), width=max(1, ol_w // 2))
    d.ellipse((hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r), fill=(14, 14, 18), outline=(46, 46, 60), width=max(1, ol_w // 2 + 1))
    d.ellipse((hc[0] - r * 0.7, hc[1] + r * 0.62, hc[0] + r * 0.7, hc[1] + r * 1.0), fill=(10, 10, 13))
    d.arc((hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r), -60 if light > 0 else 150, 30 if light > 0 else 240,
          fill=(78, 78, 92), width=max(2, int(r * 0.06)))
    for hnd in hands.values():  # manos delante de la cara
        if math.hypot(hnd[0] - hc[0], hnd[1] - hc[1]) < r * 1.05:
            d.ellipse((hnd[0] - limb * 0.6, hnd[1] - limb * 0.6, hnd[0] + limb * 0.6, hnd[1] + limb * 0.6), fill=_shade(cloth, 0.5))
    hat, hcol, fdir = ou.get("hat"), ou.get("hat_col", (200, 90, 40)), ou.get("facing", 1)
    box = (hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r)
    if hat == "cap":
        d.chord(box, 221, 319, fill=hcol, outline=OL(hcol), width=ol_w)
        d.line((hc[0] - r * 0.6, hc[1] - r * 0.66, hc[0] + r * 0.6, hc[1] - r * 0.66), fill=_shade(hcol, 0.7), width=max(2, int(r * 0.05)))
        y0 = hc[1] - r * 0.7
        d.polygon([(hc[0] + fdir * r * 0.1, y0), (hc[0] + fdir * r * 1.3, y0 + r * 0.12), (hc[0] + fdir * r * 1.3, y0 + r * 0.28),
                   (hc[0] + fdir * r * 0.1, y0 + r * 0.2)], fill=_shade(hcol, 0.8))
    elif hat == "beanie":
        d.chord(box, 212, 328, fill=hcol, outline=OL(hcol), width=ol_w)
        d.rectangle((hc[0] - r * 0.84, hc[1] - r * 0.6, hc[0] + r * 0.84, hc[1] - r * 0.46), fill=_shade(hcol, 0.78))
        d.ellipse((hc[0] - r * 0.17, hc[1] - r * 1.27, hc[0] + r * 0.17, hc[1] - r * 0.93), fill=_shade(hcol, 1.25))
    elif hat == "headphones":
        d.arc((hc[0] - r * 1.08, hc[1] - r * 1.08, hc[0] + r * 1.08, hc[1] + r * 1.08), 195, 345, fill=hcol, width=max(3, int(r * 0.12)))
        for sg in (-1, 1):
            d.rounded_rectangle((hc[0] + sg * r * 1.02 - r * 0.15, hc[1] - r * 0.28, hc[0] + sg * r * 1.02 + r * 0.15, hc[1] + r * 0.28),
                                radius=int(r * 0.1), fill=_shade(hcol, 0.85))
    if ou.get("bandaid"):  # tirita en la frente (Lucky)
        ang = math.radians(-26 * fdir)
        bcx, bcy = hc[0] + fdir * r * 0.2, hc[1] - r * 0.68
        hl, hw_ = r * 0.46, r * 0.14
        ca, sa = math.cos(ang), math.sin(ang)
        P = lambda u, v: (bcx + u * ca - v * sa, bcy + u * sa + v * ca)
        d.polygon([P(-hl, -hw_), P(hl, -hw_), P(hl, hw_), P(-hl, hw_)], fill=(250, 240, 224), outline=(150, 126, 106))
        d.polygon([P(-hl * 0.32, -hw_), P(hl * 0.32, -hw_), P(hl * 0.32, hw_), P(-hl * 0.32, hw_)], fill=(236, 210, 184))
        for u in (-0.7, -0.5, 0.5, 0.7):
            q = P(hl * u, 0)
            d.ellipse((q[0] - r * 0.02, q[1] - r * 0.02, q[0] + r * 0.02, q[1] + r * 0.02), fill=(190, 170, 150))
    _face(d, hc, r * 0.92, face, blink, look + pose.get("look", 0) + tilt * 0.01, (245, 245, 240))
    if ou.get("glasses"):
        rf = r * 0.92
        gx = hc[0] + (look + pose.get("look", 0) + tilt * 0.01) * rf * 0.9
        gy = hc[1] + rf * 0.05 - rf * 0.12
        gr = rf * 0.27
        wd = max(2, int(r * 0.07))
        for sg in (-1, 1):
            d.ellipse((gx + sg * rf * 0.36 - gr, gy - gr, gx + sg * rf * 0.36 + gr, gy + gr), outline=ou["glasses"], width=wd)
        d.line((gx - rf * 0.36 + gr, gy, gx + rf * 0.36 - gr, gy), fill=ou["glasses"], width=wd)
    return {"hand": hands["ra"], "head": hc, "r": r, "hip": hip}


# --------------------------------------------------------------------------- estilo «toon» (2.5D): cabeza de piel, cuerpo de huevo, trajes por oficio
INKC = (36, 30, 44)
SKIN_TONES = [(255, 224, 189), (246, 205, 160), (232, 180, 120), (205, 140, 80), (160, 100, 56), (112, 72, 48)]
HAIR_TONES = [(34, 28, 26), (74, 48, 30), (146, 98, 52), (214, 170, 92), (128, 128, 134), (168, 62, 42)]
TOON_ROLES = ["casual", "casual", "casual", "business", "worker", "farmer", "scientist", "detective", "pilot", "kid", "teen", "tycoon", "chef"]


def make_outfit_toon(rnd: random.Random, accent=(255, 159, 67), avoid=None) -> dict:
    """Personaje 2.5D de un vídeo: oficio/ropa, piel, pelo y complementos."""
    role = rnd.choice(TOON_ROLES)
    skin = rnd.choice(SKIN_TONES)
    hair = rnd.choice(HAIR_TONES)
    o = {"role": role, "skin": skin, "hair": hair, "style": rnd.choice(["short", "short", "bun", "afro", "long", "bald", "side"]),
         "shoes": rnd.choice(SHOES), "hat": None, "glasses": None, "hat_col": (200, 90, 40), "kind": role}
    pool = [c for c in CLOTHES if avoid is None or _dist(c, avoid) > 60] or CLOTHES
    if role == "casual":
        o["kind"] = rnd.choice(["hoodie", "tee", "jacket", "sweater"])
        o["cloth"] = rnd.choice(pool)
        o["pants"] = rnd.choice(PANTS)
        o["hat"] = rnd.choice([None, None, "cap", "beanie", "headphones"])
        o["hat_col"] = rnd.choice(pool)
        o["glasses"] = rnd.choice([None, None, None, INKC])
    elif role == "business":
        o["cloth"] = rnd.choice([(34, 38, 56), (52, 54, 62), (28, 30, 38), (60, 52, 70)])
        o["pants"] = o["cloth"]
        o["tie"] = rnd.choice([RED, GOLD, BLUE, accent])
        o["style"] = rnd.choice(["short", "side", "bald"])
        o["glasses"] = rnd.choice([None, None, INKC])
    elif role == "worker":
        o["cloth"] = (200, 200, 206)
        o["vest"] = rnd.choice([(255, 140, 30), (240, 200, 30)])
        o["pants"] = (52, 60, 84)
        o["hat"] = "hardhat"
        o["hat_col"] = rnd.choice([(250, 200, 40), (248, 248, 250), (255, 140, 30)])
    elif role == "farmer":
        o["cloth"] = rnd.choice([(190, 60, 52), (210, 120, 50)])
        o["bib"] = (72, 120, 196)
        o["pants"] = o["bib"]
        o["hat"] = "straw"
        o["hat_col"] = (236, 206, 120)
    elif role == "scientist":
        o["cloth"] = (244, 244, 250)
        o["pants"] = (60, 64, 80)
        o["style"] = "wild"
        o["hair"] = (240, 240, 244)
        o["glasses"] = INKC
    elif role == "detective":
        o["cloth"] = rnd.choice([(176, 140, 96), (126, 138, 156), (118, 100, 84)])
        o["pants"] = (60, 54, 52)
        o["hat"] = "fedora"
        o["hat_col"] = _shade(o["cloth"], 0.6)
    elif role == "pilot":
        o["cloth"] = (30, 44, 84)
        o["pants"] = o["cloth"]
        o["hat"] = "pilot"
        o["hat_col"] = (24, 34, 70)
        o["glasses"] = "shades"
    elif role == "kid":
        o["cloth"] = (246, 244, 238)
        o["vest"] = rnd.choice([(235, 130, 50), (80, 130, 210), (200, 70, 80)])
        o["pants"] = (70, 88, 140)
        o["hat"] = "cap"
        o["hat_col"] = rnd.choice([(70, 120, 210), (220, 80, 70)])
    elif role == "teen":
        o["kind"] = "hoodie"
        o["cloth"] = rnd.choice([(70, 150, 96), (130, 90, 190), (210, 90, 120)])
        o["pants"] = (44, 52, 74)
        o["hat"] = rnd.choice(["beanie", None])
        o["hat_col"] = (240, 200, 70)
    elif role == "tycoon":
        o["cloth"] = (28, 28, 34)
        o["pants"] = o["cloth"]
        o["hat"] = "tophat"
        o["hat_col"] = (24, 24, 30)
        o["tie"] = RED
        o["style"] = "short"
    else:  # chef
        o["cloth"] = (248, 248, 250)
        o["pants"] = (70, 70, 84)
        o["hat"] = "toque"
        o["hat_col"] = (250, 250, 252)
    o.setdefault("tie", RED)
    if o.get("hat") and o["hat"] != "headphones" and o["style"] in ("afro", "long", "bun", "wild"):
        o["style"] = rnd.choice(["short", "side", "short"]) if role != "scientist" else "wild"
    return o


LONG_COATS = {"scientist", "detective", "tycoon", "chef"}


def _toon_hat(d, hat, col, hc, r, fdir, ow, L):
    box = (hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r)
    ol = INKC
    if hat == "cap":
        d.chord(box, 198, 342, fill=col, outline=ol, width=ow)
        y0 = hc[1] - r * 0.52
        d.polygon([(hc[0] + fdir * r * 0.2, y0), (hc[0] + fdir * r * 1.35, y0 + r * 0.14), (hc[0] + fdir * r * 1.35, y0 + r * 0.3), (hc[0] + fdir * r * 0.2, y0 + r * 0.2)],
                  fill=_shade(col, 0.78), outline=ol)
    elif hat == "beanie":
        d.chord((box[0] - r * 0.04, box[1] - r * 0.04, box[2] + r * 0.04, box[3] + r * 0.04), 196, 344, fill=col, outline=ol, width=ow)
        d.rounded_rectangle((hc[0] - r * 0.98, hc[1] - r * 0.62, hc[0] + r * 0.98, hc[1] - r * 0.42), radius=int(r * 0.08), fill=_shade(col, 0.82), outline=ol, width=max(1, ow // 2))
        d.ellipse((hc[0] - r * 0.2, hc[1] - r * 1.34, hc[0] + r * 0.2, hc[1] - r * 0.96), fill=_shade(col, 1.2), outline=ol, width=max(1, ow // 2))
    elif hat == "hardhat":
        d.chord((box[0] - r * 0.06, box[1] - r * 0.1, box[2] + r * 0.06, box[3] - r * 0.02), 188, 352, fill=col, outline=ol, width=ow)
        d.rounded_rectangle((hc[0] - r * 1.18, hc[1] - r * 0.52, hc[0] + r * 1.18, hc[1] - r * 0.36), radius=int(r * 0.08), fill=_shade(col, 0.88), outline=ol, width=ow)
        d.rounded_rectangle((hc[0] - r * 0.12, hc[1] - r * 1.04, hc[0] + r * 0.12, hc[1] - r * 0.56), radius=int(r * 0.05), fill=_shade(col, 0.88), outline=ol, width=max(1, ow // 2))
    elif hat == "straw":
        d.ellipse((hc[0] - r * 1.65, hc[1] - r * 0.82, hc[0] + r * 1.65, hc[1] - r * 0.3), fill=col, outline=ol, width=ow)
        d.chord((hc[0] - r * 0.8, hc[1] - r * 1.3, hc[0] + r * 0.8, hc[1] - r * 0.4), 180, 360, fill=col, outline=ol, width=ow)
        d.rectangle((hc[0] - r * 0.76, hc[1] - r * 0.72, hc[0] + r * 0.76, hc[1] - r * 0.56), fill=RED, outline=ol, width=max(1, ow // 2))
    elif hat == "fedora":
        d.ellipse((hc[0] - r * 1.5, hc[1] - r * 0.76, hc[0] + r * 1.5, hc[1] - r * 0.28), fill=col, outline=ol, width=ow)
        d.polygon([(hc[0] - r * 0.78, hc[1] - r * 0.56), (hc[0] - r * 0.62, hc[1] - r * 1.18), (hc[0] + r * 0.62, hc[1] - r * 1.18), (hc[0] + r * 0.78, hc[1] - r * 0.56)],
                  fill=col, outline=ol)
        d.rectangle((hc[0] - r * 0.76, hc[1] - r * 0.72, hc[0] + r * 0.76, hc[1] - r * 0.56), fill=(150, 50, 50), outline=ol, width=max(1, ow // 2))
    elif hat == "tophat":
        d.ellipse((hc[0] - r * 1.35, hc[1] - r * 0.82, hc[0] + r * 1.35, hc[1] - r * 0.34), fill=col, outline=ol, width=ow)
        d.rectangle((hc[0] - r * 0.72, hc[1] - r * 1.95, hc[0] + r * 0.72, hc[1] - r * 0.6), fill=col, outline=ol, width=ow)
        d.rectangle((hc[0] - r * 0.72, hc[1] - r * 0.96, hc[0] + r * 0.72, hc[1] - r * 0.7), fill=RED, outline=ol, width=max(1, ow // 2))
    elif hat == "pilot":
        d.chord(box, 194, 346, fill=col, outline=ol, width=ow)
        d.rectangle((hc[0] - r * 1.0, hc[1] - r * 0.62, hc[0] + r * 1.0, hc[1] - r * 0.4), fill=_shade(col, 0.7), outline=ol, width=max(1, ow // 2))
        d.polygon([(hc[0] - r * 1.05, hc[1] - r * 0.44), (hc[0] + r * 1.05, hc[1] - r * 0.44), (hc[0] + r * 0.95, hc[1] - r * 0.28), (hc[0] - r * 0.95, hc[1] - r * 0.28)],
                  fill=(20, 22, 30), outline=ol)
        d.ellipse((hc[0] - r * 0.12, hc[1] - r * 0.98, hc[0] + r * 0.12, hc[1] - r * 0.74), fill=GOLD, outline=ol)
    elif hat == "toque":
        for dx, dy, rr in ((-0.46, -1.1, 0.5), (0.46, -1.1, 0.5), (0.0, -1.35, 0.55)):
            d.ellipse((hc[0] + (dx - rr) * r, hc[1] + (dy - rr) * r, hc[0] + (dx + rr) * r, hc[1] + (dy + rr) * r), fill=col, outline=ol, width=ow)
        d.rectangle((hc[0] - r * 0.78, hc[1] - r * 0.95, hc[0] + r * 0.78, hc[1] - r * 0.52), fill=col, outline=ol, width=ow)
    elif hat == "headphones":
        d.arc((hc[0] - r * 1.1, hc[1] - r * 1.1, hc[0] + r * 1.1, hc[1] + r * 1.1), 190, 350, fill=_shade(col, 0.8), width=max(3, int(r * 0.14)))
        for sg in (-1, 1):
            d.rounded_rectangle((hc[0] + sg * r * 1.03 - r * 0.16, hc[1] - r * 0.3, hc[0] + sg * r * 1.03 + r * 0.16, hc[1] + r * 0.3), radius=int(r * 0.1), fill=col, outline=ol, width=max(1, ow // 2))


def _toon_hair(d, style, col, hc, r, ow, front: bool):
    ol = INKC
    if style == "bald":
        return
    if not front:  # detrás de la cabeza
        if style == "afro":
            d.ellipse((hc[0] - r * 1.36, hc[1] - r * 1.42, hc[0] + r * 1.36, hc[1] + r * 0.9), fill=col, outline=ol, width=ow)
        elif style == "bun":
            d.ellipse((hc[0] - r * 0.42, hc[1] - r * 1.46, hc[0] + r * 0.42, hc[1] - r * 0.78), fill=col, outline=ol, width=ow)
        elif style == "long":
            d.rounded_rectangle((hc[0] - r * 1.12, hc[1] - r * 0.4, hc[0] + r * 1.12, hc[1] + r * 1.5), radius=int(r * 0.5), fill=col, outline=ol, width=ow)
        elif style == "wild":
            pts = []
            for k in range(14):
                a = math.radians(200 + k * (140 / 13))
                rr = r * (1.5 if k % 2 == 0 else 1.15)
                pts.append((hc[0] + math.cos(a) * rr, hc[1] + math.sin(a) * rr * 1.05))
            d.polygon([(hc[0] - r * 1.1, hc[1] + r * 0.1)] + pts + [(hc[0] + r * 1.1, hc[1] + r * 0.1)], fill=col, outline=ol)
        return
    box = (hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r)
    if style in ("short", "bun", "afro", "long"):
        d.chord(box, 188, 352, fill=col, outline=ol, width=ow)
    elif style == "side":
        d.chord(box, 186, 352, fill=col, outline=ol, width=ow)
        d.polygon([(hc[0] - r * 0.98, hc[1] - r * 0.3), (hc[0] - r * 0.3, hc[1] - r * 0.78), (hc[0] - r * 0.95, hc[1] - r * 0.7)], fill=col)
    elif style == "wild":
        d.chord(box, 192, 348, fill=col, outline=ol, width=ow)



def _toon_limb(d, pts, w0, w1, fill, ow, outline=INKC):
    """Miembro cónico (ancho w0 en el arranque, w1 al final) con contorno: cadena de círculos, sin cruces al doblar el codo."""
    dense = []
    for i in range(len(pts) - 1):
        for k in range(4):
            u = k / 4
            dense.append((pts[i][0] + (pts[i + 1][0] - pts[i][0]) * u, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * u))
    dense.append(pts[-1])
    n = len(dense)
    ws = [(w0 + (w1 - w0) * i / max(1, n - 1)) / 2 for i in range(n)]
    for (x, y), w in zip(dense, ws):
        d.ellipse((x - w - ow, y - w - ow, x + w + ow, y + w + ow), fill=outline)
    for (x, y), w in zip(dense, ws):
        d.ellipse((x - w, y - w, x + w, y + w), fill=fill)


HAND_KINDS = {
    "point": ("relaxed", "point"), "point_up": ("relaxed", "point"), "point_you": ("relaxed", "point"), "count": ("relaxed", "point"),
    "count2": ("relaxed", "point"), "idea": ("relaxed", "point"), "wave": ("relaxed", "open"), "wave_b1": ("open", "open"),
    "wave_b2": ("open", "open"), "stop": ("relaxed", "open"), "stop2": ("open", "open"), "hands_up": ("open", "open"),
    "hands_up2": ("open", "open"), "palms": ("open", "open"), "present": ("relaxed", "open"), "present2": ("open", "open"),
    "explain": ("open", "open"), "explain2": ("open", "open"), "offer": ("open", "open"), "offer2": ("open", "open"),
    "shrug": ("open", "open"), "no": ("open", "open"), "no2": ("open", "open"), "cheer": ("open", "open"), "fist": ("relaxed", "fist"),
    "pump1": ("relaxed", "fist"), "pump2": ("relaxed", "fist"), "yes": ("fist", "fist"), "clap": ("open", "open"), "clap2": ("open", "open"),
    "pray": ("open", "open"), "thumb": ("relaxed", "thumb"), "thumb2": ("thumb", "thumb"), "salute": ("relaxed", "open"),
    "listen": ("relaxed", "open"), "guard": ("fist", "fist"), "jab": ("fist", "fist"), "cross_p": ("fist", "fist"), "rage": ("fist", "fist"),
    "rage2": ("fist", "fist"), "flex": ("fist", "fist"), "flex2": ("relaxed", "fist"), "chest": ("relaxed", "open"), "swoon": ("open", "open"),
    "toast": ("relaxed", "fist"), "reach": ("relaxed", "open"), "reach2": ("relaxed", "open"), "throw1": ("relaxed", "open"),
    "push": ("open", "open"), "push2": ("open", "open"), "pull": ("fist", "fist"), "pull2": ("fist", "fist"), "dance1": ("open", "open"),
    "dance2": ("open", "open"), "dance3": ("open", "open"), "cheeks": ("open", "open"), "headgrab": ("open", "open"), "facepalm": ("relaxed", "open"),
    "sob1": ("open", "open"), "sob2": ("open", "open"), "scratch": ("relaxed", "open"), "think": ("relaxed", "fist"), "chin2": ("relaxed", "fist"),
}


def _toon_hand(d, hand, fdx, fdy, kind, skin, limb, ow, side, fdir):
    r = limb * 1.3
    hx, hy = hand
    px, py = -fdy, fdx  # perpendicular a la dirección del antebrazo
    owh = max(2, ow - 1)

    def cap(a, b, wd):
        _capsule(d, [a, b], wd + owh * 2, INKC)
        _capsule(d, [a, b], wd, skin)

    if kind == "open":  # palma con cuatro dedos abiertos en abanico y pulgar
        for i, off in enumerate((-1.5, -0.5, 0.5, 1.5)):
            base = (hx + fdx * r * 0.5 + px * off * r * 0.45, hy + fdy * r * 0.5 + py * off * r * 0.45)
            ln = r * (1.35 if abs(off) < 1 else 1.1)
            tip = (base[0] + fdx * ln + px * off * r * 0.28, base[1] + fdy * ln + py * off * r * 0.28)
            cap(base, tip, r * 0.42)
        th = side
        cap((hx + px * th * r * 0.7, hy + py * th * r * 0.7), (hx + px * th * r * 1.5 + fdx * r * 0.5, hy + py * th * r * 1.5 + fdy * r * 0.5), r * 0.44)
        d.ellipse((hx - r * 1.05, hy - r * 1.05, hx + r * 1.05, hy + r * 1.05), fill=skin, outline=INKC, width=owh)
        return
    if kind == "point":
        cap((hx, hy), (hx + fdx * r * 2.1, hy + fdy * r * 2.1), r * 0.5)
    if kind == "thumb":
        cap((hx, hy), (hx - r * 0.2 + 0 * px, hy - r * 1.9), r * 0.5)  # pulgar hacia arriba de la pantalla
    rr = r * (1.08 if kind in ("fist", "thumb", "point") else 1.0)
    d.ellipse((hx - rr, hy - rr, hx + rr, hy + rr), fill=skin, outline=INKC, width=owh)
    if kind in ("fist", "thumb", "point"):  # nudillos
        for i in (-1, 0, 1):
            kx, ky = hx + fdx * rr * 0.55 + px * i * rr * 0.42, hy + fdy * rr * 0.55 + py * i * rr * 0.42
            d.ellipse((kx - rr * 0.13, ky - rr * 0.13, kx + rr * 0.13, ky + rr * 0.13), fill=_shade(skin, 0.8))
    else:  # relajada: pulgar suelto
        tc = (hx + px * side * rr * 0.9 + fdx * rr * 0.2, hy + py * side * rr * 0.9 + fdy * rr * 0.2)
        d.ellipse((tc[0] - rr * 0.38, tc[1] - rr * 0.38, tc[0] + rr * 0.38, tc[1] + rr * 0.38), fill=skin, outline=INKC, width=max(1, owh - 1))


def _toon_shoe(d, ft, fdir, u, col, ow, style, cuff=None):
    """Zapato visto de lado: caña, puntera, suela y cordones. style: sneaker, dress, boot, clog."""
    f = fdir
    P = lambda x, y: (ft[0] + f * x * u, ft[1] + y * u)
    sole_col = (240, 238, 230) if style in ("sneaker", "clog") else (44, 36, 34)
    if style == "boot":
        up = [(-1.7, -4.2), (1.5, -4.2), (1.6, -1.6), (3.6, -0.9), (5.3, 0.1), (5.4, 1.0), (-1.9, 1.0)]
    elif style == "dress":
        up = [(-1.5, -1.9), (1.0, -2.0), (1.8, -1.0), (4.2, -0.6), (5.5, 0.2), (5.6, 1.0), (-1.7, 1.0)]
    elif style == "clog":
        up = [(-1.7, -2.2), (1.2, -2.3), (2.6, -1.4), (5.0, -0.8), (5.6, 0.1), (5.6, 1.0), (-1.9, 1.0)]
    else:
        up = [(-1.6, -2.7), (1.1, -2.8), (1.9, -1.7), (4.2, -0.9), (5.4, 0.1), (5.5, 1.0), (-1.8, 1.0)]
    pts = [P(*q) for q in up]
    d.polygon(pts, fill=col)
    d.line(pts + [pts[0]], fill=INKC, width=ow, joint="curve")
    # suela
    sol = [P(-1.9, 0.35), P(5.5, 0.35), P(5.6, 1.15), P(-2.0, 1.15)]
    d.polygon(sol, fill=sole_col)
    d.line(sol + [sol[0]], fill=INKC, width=max(1, ow - 1), joint="curve")
    hl = _shade(col, 1.45)
    if style == "dress":  # brillo en la puntera
        d.line([P(3.4, -0.5), P(4.9, -0.1)], fill=hl, width=max(1, ow - 1))
    else:
        d.line([P(2.4, -1.1), P(3.2, -0.95), P(3.8, -0.55)], fill=hl, width=max(1, ow - 1))  # cordones
        d.line([P(2.0, -1.6), P(2.9, -1.4), P(3.4, -1.0)], fill=hl, width=max(1, ow - 1))
        d.arc(tuple(sorted((P(3.8, -1.5)[0], P(5.7, 0.9)[0]))) and (min(P(3.8, -1.5)[0], P(5.7, 0.9)[0]), P(3.8, -1.5)[1], max(P(3.8, -1.5)[0], P(5.7, 0.9)[0]), P(5.7, 0.9)[1]),
              180 if f > 0 else 270, 270 if f > 0 else 360, fill=_shade(col, 0.7), width=max(1, ow - 1))
    if style in ("boot", "sneaker"):  # franja y talón
        d.line([P(-1.3, -0.3), P(0.8, -0.3)], fill=_shade(col, 0.7), width=max(1, ow - 1))
    if cuff:  # bajo del pantalón
        cf = [P(-1.9, -3.0), P(1.4, -3.0), P(1.4, -1.8), P(-1.9, -1.8)]
        d.polygon(cf, fill=cuff)
        d.line(cf + [cf[0]], fill=INKC, width=max(1, ow - 1))


def draw_figure_toon(d: ImageDraw.ImageDraw, foot: tuple[float, float], height: float, pose: dict, face: str,
                     blink: bool, look: float = 0.0, cloth=(150, 96, 70), pants=(44, 46, 58), light: int = 1,
                     bob: float = 0.0, outfit: dict | None = None, canvas: Image.Image | None = None) -> dict:
    """Personaje 2.5D: cabeza de piel con contorno grueso, cuerpo de huevo con el traje de un oficio y extremidades finas.
    `canvas` es la imagen sobre la que dibuja `d` (hace falta para recortar el traje dentro del cuerpo)."""
    ou = outfit or {}
    role = ou.get("role", "casual")
    kind = ou.get("kind", role)
    L = height
    thigh, shin, torso, upper, fore, head_r = 0.21 * L, 0.20 * L, 0.27 * L, 0.15 * L, 0.14 * L, 0.168 * L
    limb = L * 0.03
    ow = max(2, int(L * 0.011))
    x, y = foot
    sit = pose.get("sit")
    reach = max(thigh * _dir(pose[k][0])[1] + shin * _dir(pose[k][1])[1] for k in ("ll", "rl"))
    hip_y = y - min((thigh + shin) * 0.97, reach * 0.99) + bob
    if sit:
        hip_y = y - shin * 1.02
    if pose.get("floor"):
        hip_y = y - limb * 0.6
    if pose.get("lie"):
        hip_y = y - L * 0.25
    hip = (x, hip_y)
    lean = pose.get("lean", 0)
    lx, ly = _dir(180 + lean)
    neck = (hip[0] + lx * torso, hip[1] + ly * torso)
    tilt = pose.get("tilt", 0)
    tx, ty = _dir(180 + lean * 0.85 + tilt * 0.25)
    hc = (neck[0] + tx * head_r * 0.9, neck[1] + ty * head_r * 0.9)
    sh = (hip[0] + lx * torso * 0.84, hip[1] + ly * torso * 0.84)
    px_, py_ = ly, -lx
    if pose.get("lie"):
        sit = True
        y = hip_y + limb * 0.4
    if pose.get("floor"):
        sit = True
    fdir = ou.get("facing", 1)
    skin, hair = ou.get("skin", SKIN_TONES[1]), ou.get("hair", HAIR_TONES[0])
    shoe = ou.get("shoes", (24, 24, 28))
    lsg = 1 if light > 0 else -1
    up = (lx, ly)
    long_coat = role in LONG_COATS
    wd = L * (0.215 if role != "farmer" else 0.225)

    def at(k, side=0.0):
        return (hip[0] + up[0] * torso * k + px_ * L * side, hip[1] + up[1] * torso * k + py_ * L * side)

    shoe_style = {"worker": "boot", "farmer": "boot", "business": "dress", "tycoon": "dress", "detective": "dress", "pilot": "dress",
                  "scientist": "dress", "chef": "clog"}.get(role, "sneaker")
    cuff_col = {"business": ou.get("cloth"), "pilot": ou.get("cloth"), "worker": ou.get("pants"), "farmer": ou.get("bib")}.get(role)

    def shoe_draw(ft):
        sc_ = shoe if role not in ("worker", "farmer") else (96, 66, 44)
        if shoe_style == "dress" and sum(sc_) > 330:
            sc_ = _shade(sc_, 0.28)
        _toon_shoe(d, ft, fdir, limb, sc_, ow, shoe_style, cuff_col)

    def leg(key):
        a1, a2 = pose[key]
        kx, ky = _dir(a1)
        knee = (hip[0] + kx * thigh, hip[1] + ky * thigh)
        fx, fy = _dir(a2)
        ft = (knee[0] + fx * shin, knee[1] + fy * shin)
        if sit:
            ft = (knee[0] + fx * shin, min(knee[1] + fy * shin, y))
        pts = _hose(hip, knee, ft)
        _capsule(d, pts, limb * 1.1, INKC)
        shoe_draw(ft)

    sleeve = True
    short_sleeve = role == "casual" and kind == "tee"

    def arm(key):
        a1, a2 = pose[key]
        ex, ey = _dir(a1)
        side = 1 if key == "la" else -1
        s0 = (sh[0] + px_ * side * L * 0.086, sh[1] + py_ * side * L * 0.086)
        xs = pose.get("x" + key, 1.0)
        elbow = (s0[0] + ex * upper * xs, s0[1] + ey * upper * xs)
        hx, hy = _dir(a2)
        hand = (elbow[0] + hx * fore * xs, elbow[1] + hy * fore * xs)
        pts = _hose(s0, elbow, hand)
        fl = math.hypot(hand[0] - elbow[0], hand[1] - elbow[1]) or 1.0
        fdx2, fdy2 = (hand[0] - elbow[0]) / fl, (hand[1] - elbow[1]) / fl
        if short_sleeve:  # camiseta: manga corta y antebrazo de piel
            sc = ou.get("cloth", cloth)
            _toon_limb(d, pts[3:], limb * 1.3, limb * 1.1, skin, max(1, ow - 1))
            _toon_limb(d, pts[:5], limb * 2.8, limb * 2.5, sc, ow)
        elif sleeve:
            sc = ou.get("cloth", cloth)
            _toon_limb(d, pts[:-1], limb * 2.7, limb * 2.0, sc, ow)
            # puño de la manga y codo
            cw = limb * 2.15
            if short_sleeve:
                cw = 0
            cx0, cy0 = pts[-2]
            d.ellipse((cx0 - cw / 2, cy0 - cw / 2, cx0 + cw / 2, cy0 + cw / 2), fill=_shade(sc, 0.82), outline=INKC, width=max(1, ow - 1))
            ej = pts[len(pts) // 2]
            d.line((ej[0] - limb * 0.7, ej[1] + limb * 0.2, ej[0] + limb * 0.6, ej[1] - limb * 0.1), fill=_shade(sc, 0.62), width=max(1, ow // 2))
            _capsule(d, [pts[-2], hand], limb * 0.9, INKC)
        else:
            _toon_limb(d, pts, limb * 1.1, limb * 0.95, INKC, 0)
        hk = pose.get("hands", ("relaxed", "relaxed"))[0 if key == "la" else 1]
        _toon_hand(d, hand, fdx2, fdy2, hk, skin, limb, ow, side * (1 if fdir > 0 else -1), fdir)
        return hand

    back_arm, front_arm = ("la", "ra") if light > 0 else ("ra", "la")
    hands = {back_arm: arm(back_arm)}
    leg("ll" if light > 0 else "rl")
    leg("rl" if light > 0 else "ll")

    # ---- cuerpo de huevo con el traje recortado dentro
    # silueta con hombros, cintura y cadera (en vez de un tubo)
    k_bot = -0.42 if long_coat else -0.10
    k_top = 1.12
    ctrl = ([(0.0, 0.112), (0.1, 0.118), (0.3, 0.104), (0.55, 0.090), (0.8, 0.100), (0.93, 0.104), (1.0, 0.06)] if long_coat else
            [(0.0, 0.092), (0.1, 0.100), (0.3, 0.101), (0.55, 0.090), (0.8, 0.100), (0.93, 0.104), (1.0, 0.06)])
    if role == "farmer":
        ctrl = [(a_, b_ * 1.07) for a_, b_ in ctrl]

    def hwf(tt):
        for (t0, w0), (t1, w1) in zip(ctrl, ctrl[1:]):
            if t0 <= tt <= t1:
                e = (1 - math.cos(math.pi * (tt - t0) / (t1 - t0))) / 2
                return w0 + (w1 - w0) * e
        return ctrl[-1][1]

    cap_b, cap_t = 0.075, 0.05
    pts_l, pts_r = [], []
    n = 36
    for i in range(n + 1):
        tt = i / n
        kk = k_bot + (k_top - k_bot) * tt
        ww = hwf(tt)
        pts_l.append(at(kk, -ww))
        pts_r.append(at(kk, ww))
    cap = []
    for j in range(1, 8):  # arco inferior de lado a lado
        a_ = math.pi * j / 8
        cap.append(at(k_bot - cap_b * math.sin(a_), -hwf(0) * math.cos(a_)))
    cap_t_pts = []
    for j in range(1, 8):
        a_ = math.pi * j / 8
        cap_t_pts.append(at(k_top + cap_t * math.sin(a_), hwf(1) * math.cos(a_)))
    body_poly = pts_l + cap_t_pts + pts_r[::-1] + cap[::-1]
    pad = int(L * 0.16 + ow * 3 + 4)
    xs_ = [q[0] for q in body_poly]
    ys_ = [q[1] for q in body_poly]
    bx0, by0 = int(min(xs_) - pad), int(min(ys_) - pad)
    bx1, by1 = int(max(xs_) + pad), int(max(ys_) + pad)
    bw, bh = max(8, bx1 - bx0), max(8, by1 - by0)
    loc = lambda p: (p[0] - bx0, p[1] - by0)
    lp = [loc(q) for q in body_poly]
    mask = Image.new("L", (bw, bh), 0)
    omask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).polygon(lp, fill=255)
    od_ = ImageDraw.Draw(omask)
    od_.polygon(lp, fill=255)
    od_.line(lp + [lp[0]], fill=255, width=ow * 2 + 1, joint="curve")
    tb = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    tb.paste(Image.new("RGBA", (bw, bh), INKC + (255,)), (0, 0), omask)
    base_col = ou.get("cloth", cloth)
    pants_col = ou.get("pants", pants)
    ov = Image.new("RGBA", (bw, bh), base_col + (255,))
    od = ImageDraw.Draw(ov)

    def A(k, s=0.0):
        return loc(at(k, s))

    def poly(pts, col, outline=True):
        od.polygon(pts, fill=col)
        if outline:
            od.line(pts + [pts[0]], fill=INKC, width=max(1, ow - 1), joint="curve")

    hem = -0.5 if long_coat else 0.27
    if not long_coat:  # pantalón bajo el torso
        poly([A(-0.7, -0.3), A(-0.7, 0.3), A(hem, 0.3), A(hem, -0.3)], pants_col)
        od.line([A(hem, -0.3), A(hem, 0.3)], fill=INKC, width=max(1, ow - 1))
    # sombra en el lado opuesto a la luz
    sdw = _shade(base_col, 0.84)
    od.polygon([A(0.0 if long_coat else hem, -lsg * 0.3), A(0.0 if long_coat else hem, -lsg * 0.045), A(1.3, -lsg * 0.045), A(1.3, -lsg * 0.3)], fill=sdw) if False else None
    top = hem + 0.0
    shade_pts = [A(top, -lsg * 0.3), A(top, -lsg * 0.062), A(1.3, -lsg * 0.062), A(1.3, -lsg * 0.3)]
    sh_layer = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(sh_layer).polygon(shade_pts, fill=(0, 0, 0, 38))
    ov.alpha_composite(sh_layer)
    od = ImageDraw.Draw(ov)
    ink_w = max(1, ow - 1)
    if role == "casual":
        if kind == "hoodie":
            poly([A(hem + 0.02, -0.075), A(hem + 0.02, 0.075), A(hem + 0.3, 0.06), A(hem + 0.3, -0.06)], _shade(base_col, 0.86))
            for sg in (-1, 1):
                od.line([A(1.0, sg * 0.03), A(0.72, sg * 0.035)], fill=(240, 240, 234), width=ink_w)
        elif kind == "jacket":
            od.line([A(1.1, 0), A(hem, 0)], fill=INKC, width=ink_w)
            poly([A(1.02, -0.07), A(1.02, 0.07), A(0.9, 0.0)], _shade(base_col, 0.8))
        elif kind == "sweater":
            for k in (0.52, 0.7):
                od.line([A(k, -0.12), A(k, 0.12)], fill=_shade(base_col, 1.5), width=max(2, ow * 2))
        else:
            od.line([A(0.95, -0.05), A(0.88, 0), A(0.95, 0.05)], fill=_shade(base_col, 0.7), width=ink_w)
    elif role == "business":
        poly([A(1.1, -0.06), A(1.1, 0.06), A(0.58, 0.0)], (246, 246, 242))
        poly([A(1.0, -0.018), A(1.0, 0.018), A(0.9, 0.03), A(0.62, 0.0), A(0.9, -0.03)], ou.get("tie", RED), False)
        for sg in (-1, 1):  # solapas
            poly([A(1.12, sg * 0.1), A(1.12, sg * 0.04), A(0.56, 0.0), A(0.66, sg * 0.07)], _shade(base_col, 0.74))
            poly([A(1.1, sg * 0.04), A(1.04, sg * 0.075), A(1.0, sg * 0.03)], (250, 250, 246))  # cuello de la camisa
        pq = A(0.72, -lsg * 0.075)
        od.polygon([pq, (pq[0] + ow * 3, pq[1] - ow * 3), (pq[0] + ow * 6, pq[1])], fill=(250, 250, 246))  # pañuelo de pecho
        for k in (0.44, 0.3):
            od.ellipse((A(k, 0.0)[0] - ow, A(k, 0.0)[1] - ow, A(k, 0.0)[0] + ow, A(k, 0.0)[1] + ow), fill=INKC)
    elif role == "worker":
        poly([A(1.2, -0.12), A(1.2, 0.12), A(hem, 0.12), A(hem, -0.12)], ou.get("vest", (255, 140, 30)))
        poly([A(1.2, -0.02), A(1.2, 0.02), A(hem, 0.02), A(hem, -0.02)], base_col)
        od.line([A(1.2, -0.02), A(hem, -0.02)], fill=INKC, width=ink_w)
        od.line([A(1.2, 0.02), A(hem, 0.02)], fill=INKC, width=ink_w)
        for k in (0.74, 0.5):
            od.line([A(k, -0.12), A(k, 0.12)], fill=(236, 238, 242), width=max(3, ow * 3))
    elif role == "farmer":
        poly([A(0.84, -0.06), A(0.84, 0.06), A(hem + 0.04, 0.095), A(hem + 0.04, -0.095)], ou.get("bib", BLUE))
        for sg in (-1, 1):
            od.line([A(0.84, sg * 0.05), A(1.2, sg * 0.075)], fill=ou.get("bib", BLUE), width=max(3, ow * 3))
            od.ellipse((A(0.84, sg * 0.05)[0] - ow, A(0.84, sg * 0.05)[1] - ow, A(0.84, sg * 0.05)[0] + ow, A(0.84, sg * 0.05)[1] + ow), fill=GOLD)
        od.line([A(0.6, -0.03), A(0.6, 0.03), A(0.48, 0.03), A(0.48, -0.03), A(0.6, -0.03)], fill=INKC, width=max(1, ow // 2))
    elif role == "scientist":
        poly([A(1.15, -0.05), A(1.15, 0.05), A(0.7, 0.0)], (130, 190, 230))
        od.line([A(1.15, -0.055), A(0.4, 0.0)], fill=INKC, width=ink_w)
        od.line([A(1.15, 0.055), A(0.4, 0.0)], fill=INKC, width=ink_w)
        od.line([A(0.66, -lsg * 0.09), A(0.54, -lsg * 0.09)], fill=INKC, width=max(2, ow * 2))
        od.line([A(0.66, -lsg * 0.09), A(0.6, -lsg * 0.09)], fill=RED, width=max(2, ow * 2))
    elif role == "detective":
        od.line([A(1.1, 0), A(-0.4, 0)], fill=INKC, width=ink_w)
        od.line([A(0.48, -0.105), A(0.48, 0.105)], fill=(96, 72, 48), width=max(3, ow * 3))
        poly([A(1.1, -0.1), A(1.1, 0.0), A(0.78, -0.03)], _shade(base_col, 0.78))
        poly([A(1.1, 0.1), A(1.1, 0.0), A(0.78, 0.03)], _shade(base_col, 0.78))
        for k in (0.9, 0.7, 0.2):
            for sg in (-1, 1):
                od.ellipse((A(k, sg * 0.04)[0] - ow, A(k, sg * 0.04)[1] - ow, A(k, sg * 0.04)[0] + ow, A(k, sg * 0.04)[1] + ow), fill=_shade(base_col, 0.55))
    elif role == "pilot":
        poly([A(1.1, -0.05), A(1.1, 0.05), A(0.6, 0.0)], (246, 246, 242))
        poly([A(1.0, -0.014), A(1.0, 0.014), A(0.7, 0.0)], (20, 20, 26), False)
        for k in (0.5, 0.34):
            for sg in (-1, 1):
                od.ellipse((A(k, sg * 0.04)[0] - ow, A(k, sg * 0.04)[1] - ow, A(k, sg * 0.04)[0] + ow, A(k, sg * 0.04)[1] + ow), fill=GOLD)
        for sg in (-1, 1):
            od.line([A(1.08, sg * 0.1), A(1.0, sg * 0.1)], fill=GOLD, width=max(3, ow * 2))
    elif role == "kid":
        poly([A(1.15, -0.12), A(1.15, 0.12), A(hem, 0.12), A(hem, -0.12)], ou.get("vest", ORANGE))
        poly([A(1.15, -0.05), A(1.15, 0.05), A(0.7, 0.0)], base_col)
        od.line([A(1.15, -0.055), A(0.7, 0.0)], fill=INKC, width=ink_w)
        od.line([A(1.15, 0.055), A(0.7, 0.0)], fill=INKC, width=ink_w)
    elif role == "teen":
        poly([A(hem + 0.02, -0.075), A(hem + 0.02, 0.075), A(hem + 0.3, 0.06), A(hem + 0.3, -0.06)], _shade(base_col, 0.86))
        for sg in (-1, 1):
            od.line([A(1.0, sg * 0.03), A(0.7, sg * 0.035)], fill=(240, 240, 234), width=ink_w)
    elif role == "tycoon":
        poly([A(1.1, -0.05), A(1.1, 0.05), A(0.6, 0.0)], (246, 246, 242))
        poly([A(1.0, -0.016), A(1.0, 0.016), A(0.9, 0.028), A(0.62, 0.0), A(0.9, -0.028)], RED, False)
        for sg in (-1, 1):
            poly([A(1.12, sg * 0.1), A(1.12, sg * 0.04), A(0.5, 0.0), A(0.62, sg * 0.07)], _shade(base_col, 1.6))
        od.line([A(1.1, -0.06), A(0.0, 0.0)], fill=INKC, width=ink_w)
        od.line([A(0.55, 0.08), A(0.5, -0.05)], fill=GOLD, width=max(2, ow))
    elif role == "chef":
        for sg in (-1, 1):
            for k in (0.9, 0.7, 0.5, 0.3):
                od.ellipse((A(k, sg * 0.04)[0] - ow, A(k, sg * 0.04)[1] - ow, A(k, sg * 0.04)[0] + ow, A(k, sg * 0.04)[1] + ow), fill=(190, 192, 200), outline=INKC)
        od.line([A(1.12, -0.06), A(1.0, 0.0), A(1.12, 0.06)], fill=RED, width=max(3, ow * 2))
    # el traje se recorta con la silueta del cuerpo
    tb.paste(ov, (0, 0), mask)
    # contorno interior suave en el lado de la luz
    rim = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    ImageDraw.Draw(rim).line([A(0.95, lsg * 0.085), A(0.1 if not long_coat else -0.3, lsg * 0.095)], fill=(255, 255, 255, 46), width=max(2, ow * 2))
    rim.putalpha(ImageChops.multiply(rim.getchannel("A"), mask))
    tb.alpha_composite(rim)
    if canvas is not None:
        canvas.paste(tb, (bx0, by0), tb)
    else:  # sin lienzo: solo el contorno y el color principal
        d.line([p_top, p_bot], fill=base_col, width=int(wd))
    hands[front_arm] = arm(front_arm)
    # ---- cabeza
    r = head_r
    _toon_hair(d, ou.get("style", "short"), hair, hc, r, ow, False)
    for sg in (-1, 1):  # orejas
        ex_ = hc[0] + sg * r * 0.98
        d.ellipse((ex_ - r * 0.16, hc[1] - r * 0.1, ex_ + r * 0.16, hc[1] + r * 0.28), fill=skin, outline=INKC, width=max(1, ow - 1))
    d.ellipse((hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r), fill=skin, outline=INKC, width=ow)
    d.arc((hc[0] - r * 0.86, hc[1] - r * 0.86, hc[0] + r * 0.86, hc[1] + r * 0.86), 20 if lsg < 0 else 120, 70 if lsg < 0 else 170,
          fill=_shade(skin, 0.86), width=max(2, int(r * 0.12)))
    if not (ou.get("hat") and ou["hat"] != "headphones"):
        _toon_hair(d, ou.get("style", "short"), hair, hc, r, ow, True)
    _face(d, hc, r * 0.92, face, blink, look + pose.get("look", 0) + tilt * 0.01, INKC)
    if face in ("happy", "neutral", "grin", "content", "smug", "wink", "hungry", "cheeky", "laugh", "tongue"):
        rf_ = r * 0.92
        bxc = hc[0] + (look + pose.get("look", 0) + tilt * 0.01) * rf_ * 0.9
        byc = hc[1] + rf_ * 0.05 - rf_ * 0.12 - rf_ * 0.34
        for sg in (-1, 1):
            lift = rf_ * (0.07 if face in ("happy", "grin", "laugh", "cheeky") else 0.0)
            if face == "smug" and sg > 0:
                lift = rf_ * 0.12
            bx_ = bxc + sg * rf_ * 0.36
            d.arc((bx_ - rf_ * 0.2, byc - rf_ * 0.12 - lift, bx_ + rf_ * 0.2, byc + rf_ * 0.18 - lift), 205, 335, fill=_shade(hair, 0.7) if sum(hair) < 600 else INKC, width=max(2, int(rf_ * 0.07)))
    gl = ou.get("glasses")
    if gl == "shades":
        rf = r * 0.92
        gx = hc[0] + (look + pose.get("look", 0) + tilt * 0.01) * rf * 0.9
        gy = hc[1] + rf * 0.05 - rf * 0.12
        for sg in (-1, 1):
            d.rounded_rectangle((gx + sg * rf * 0.38 - rf * 0.3, gy - rf * 0.2, gx + sg * rf * 0.38 + rf * 0.3, gy + rf * 0.24), radius=int(rf * 0.12), fill=(24, 24, 30), outline=INKC, width=max(1, ow - 1))
        d.line((gx - rf * 0.08, gy - rf * 0.04, gx + rf * 0.08, gy - rf * 0.04), fill=INKC, width=max(2, ow))
    elif gl:
        rf = r * 0.92
        gx = hc[0] + (look + pose.get("look", 0) + tilt * 0.01) * rf * 0.9
        gy = hc[1] + rf * 0.05 - rf * 0.12
        gr = rf * 0.27
        for sg in (-1, 1):
            d.ellipse((gx + sg * rf * 0.36 - gr, gy - gr, gx + sg * rf * 0.36 + gr, gy + gr), fill=(240, 246, 250), outline=INKC, width=max(2, ow - 1))
        d.line((gx - rf * 0.36 + gr, gy, gx + rf * 0.36 - gr, gy), fill=INKC, width=max(2, ow - 1))
    for hnd in hands.values():
        if math.hypot(hnd[0] - hc[0], hnd[1] - hc[1]) < r * 1.05:
            hr = limb * 1.25
            d.ellipse((hnd[0] - hr, hnd[1] - hr, hnd[0] + hr, hnd[1] + hr), fill=skin, outline=INKC, width=max(2, ow - 1))
    if ou.get("hat"):
        _toon_hat(d, ou["hat"], ou.get("hat_col", (200, 90, 40)), hc, r, fdir, ow, L)
    return {"hand": hands["ra"], "head": hc, "r": r, "hip": hip}


# --------------------------------------------------------------------------- aspecto de cine: color, luz y profundidad
MOODS = {
    #           multiplicar (sombras)   sumar           luz cálida
    "dusk":    ((0.50, 0.46, 0.66), (10, 6, 26), (255, 180, 110)),
    "night":   ((0.32, 0.36, 0.55), (4, 6, 18), (255, 205, 140)),
    "warm":    ((0.68, 0.55, 0.44), (16, 8, 2), (255, 190, 120)),
    "cool":    ((0.56, 0.62, 0.72), (4, 8, 14), (220, 235, 255)),
    "gold":    ((0.76, 0.61, 0.44), (20, 10, 0), (255, 205, 130)),
    "dread":   ((0.26, 0.34, 0.38), (2, 8, 10), (170, 225, 255)),  # suspense: frío, verdoso, casi sin luz
}
BG_MOOD = {"bedroom": ["night", "warm", "dusk"], "kitchen": ["warm", "gold"], "cafe": ["warm", "gold", "dusk"],
           "beach": ["gold", "dusk", "cool"], "station": ["cool", "night", "dusk"], "rooftop": ["dusk", "night", "gold"],
           "trading": ["cool", "night"], "library": ["warm", "gold"], "garage": ["cool", "warm"], "mountain": ["cool", "gold", "dusk"],
           "park": ["gold", "dusk", "cool"], "classroom": ["cool", "warm"], "street": ["dusk", "gold", "warm"], "airport": ["cool", "dusk"],
           "night": ["night"], "home": ["warm", "dusk"], "office": ["cool", "warm"], "city": ["dusk", "gold", "night"],
           "nature": ["gold", "dusk"], "bank": ["cool", "gold"], "shop": ["warm", "cool"], "plain": ["dusk", "night", "warm"]}


def cine_light(W: int, H: int, mood: str, light_xy: tuple[float, float]):
    """Charco de luz y viñeta como dos matrices (multiplicar, sumar) para aplicar a cada fotograma."""
    import numpy as np
    _, _, warm = MOODS.get(mood, MOODS["dusk"])
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    lx, ly = light_xy
    glow = np.exp(-(((xx - lx) / (W * 0.42)) ** 2 + ((yy - ly) / (H * 0.55)) ** 2) * 1.6)[..., None]
    v = np.clip(1.05 - ((xx / W - 0.5) ** 2 * 1.2 + (yy / H - 0.5) ** 2 * 1.6) * 1.1, 0.35, 1.0)[..., None]
    return (1 + glow * 0.55) * v, glow * np.array(warm, np.float32) * 0.10 * v


def cine_background(base: Image.Image, mood: str, light_xy: tuple[float, float], blur: float, light: bool = True) -> Image.Image:
    import numpy as np
    from PIL import ImageFilter
    W, H = base.size
    if blur > 0:
        base = base.filter(ImageFilter.GaussianBlur(blur))
    mul, add, warm = MOODS.get(mood, MOODS["dusk"])
    a = np.asarray(base).astype(np.float32)
    a = a * np.array(mul, np.float32) + np.array(add, np.float32)
    if not light:
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # charco de luz cálida alrededor del personaje
    lx, ly = light_xy
    d2 = ((xx - lx) / (W * 0.42)) ** 2 + ((yy - ly) / (H * 0.55)) ** 2
    glow = np.exp(-d2 * 1.6)[..., None]
    a = a * (1 + glow * 0.32) + glow * np.array(warm, np.float32) * 0.07
    # viñeta
    v = ((xx / W - 0.5) ** 2 * 1.2 + (yy / H - 0.5) ** 2 * 1.6)
    a = a * np.clip(1.05 - v * 1.1, 0.35, 1.0)[..., None]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def cine_tint(sp: Image.Image, mood: str, k: float = 0.45) -> Image.Image:
    """Ajusta un objeto al color de la escena (sin perder su forma ni su transparencia)."""
    mul, add, _ = MOODS.get(mood, MOODS["dusk"])
    r, g, b, al = sp.split()
    out = []
    for ch, m in zip((r, g, b), mul):
        mm = 1 - (1 - m) * k
        out.append(ch.point(lambda v, mm=mm: int(v * mm)))
    return Image.merge("RGBA", (*out, al))


# --------------------------------------------------------------------------- efectos de emoción
def draw_fx(d: ImageDraw.ImageDraw, kind: str, head: tuple[float, float], r: float, t: float, accent) -> None:
    hx, hy = head
    lw = max(2, int(r * 0.12))
    if kind == "sweat":
        k = (t * 0.8) % 1.0
        x, y = hx + r * 1.15, hy - r * 0.5 + k * r * 0.6
        d.polygon([(x, y - r * 0.32), (x - r * 0.16, y), (x + r * 0.16, y)], fill=(120, 190, 240))
        d.ellipse((x - r * 0.16, y - r * 0.12, x + r * 0.16, y + r * 0.2), fill=(120, 190, 240), outline=INK, width=max(1, lw // 2))
    elif kind == "shock":
        k = 1.0 + 0.15 * math.sin(t * 18)
        for a in (-50, -20, 20, 50, 160, 200):
            dx, dy = _dir(180 + a)
            d.line((hx + dx * r * 1.35 * k, hy + dy * r * 1.35 * k, hx + dx * r * 1.85 * k, hy + dy * r * 1.85 * k), fill=INK, width=lw)
    elif kind == "sparkle":
        for k, (ax, ay) in enumerate(((-1.6, -1.2), (1.5, -1.5), (1.8, 0.2))):
            sc = 0.5 + 0.5 * math.sin(t * 5 + k * 2.1)
            if sc < 0.15:
                continue
            x, y, s2 = hx + ax * r, hy + ay * r, r * 0.35 * sc
            d.polygon([(x, y - s2), (x + s2 * 0.3, y - s2 * 0.3), (x + s2, y), (x + s2 * 0.3, y + s2 * 0.3),
                       (x, y + s2), (x - s2 * 0.3, y + s2 * 0.3), (x - s2, y), (x - s2 * 0.3, y - s2 * 0.3)], fill=GOLD, outline=INK)
    elif kind == "rain":
        cx, cy = hx, hy - r * 2.3
        for (a, b, c) in ((-0.9, 0.0, 0.9), (-0.3, -0.35, 1.0), (0.3, 0.0, 0.9)):
            d.ellipse((cx + (a - c / 2) * r, cy + (b - c / 3) * r, cx + (a + c / 2) * r, cy + (b + c / 3) * r), fill=(150, 156, 170))
        for k in range(4):
            ph = (t * 1.6 + k * 0.27) % 1.0
            x = cx + (-0.8 + k * 0.5) * r
            y = cy + r * 0.3 + ph * r * 1.2
            d.line((x, y, x - r * 0.05, y + r * 0.25), fill=(90, 150, 220), width=lw)
    elif kind == "steam":
        for k in (-1, 1):
            ph = (t * 1.2 + (k + 1) * 0.3) % 1.0
            x, y = hx + k * r * 1.1, hy - r * 1.0 - ph * r * 1.2
            rr = r * (0.18 + ph * 0.25)
            d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(235, 235, 235), outline=INK, width=max(1, lw // 2))
    elif kind == "heart":
        ph = (t * 0.9) % 1.0
        x, y = hx + r * 1.4, hy - r * 1.0 - ph * r
        s2 = r * 0.3
        d.ellipse((x - s2, y - s2 * 0.6, x, y + s2 * 0.3), fill=RED)
        d.ellipse((x, y - s2 * 0.6, x + s2, y + s2 * 0.3), fill=RED)
        d.polygon([(x - s2 * 0.95, y), (x + s2 * 0.95, y), (x, y + s2)], fill=RED)
    elif kind == "zzz":
        for k in range(3):
            ph = (t * 0.7 + k * 0.33) % 1.0
            x, y = hx + r * (1.2 + ph * 0.8), hy - r * (0.6 + ph * 1.8)
            s2 = r * (0.22 + 0.2 * ph)
            f = _font(max(10, int(s2 * 2.4)), "")
            d.text((x, y), "Z", font=f, fill=(255, 255, 255), stroke_width=max(1, lw // 2), stroke_fill=INK, anchor="mm")
    elif kind == "dizzy":
        for k in range(4):
            a = t * 4 + k * 1.57
            x, y = hx + math.cos(a) * r * 1.2, hy - r * 1.3 + math.sin(a) * r * 0.28
            s2 = r * 0.2
            d.polygon([(x, y - s2), (x + s2 * 0.3, y - s2 * 0.3), (x + s2, y), (x + s2 * 0.3, y + s2 * 0.3),
                       (x, y + s2), (x - s2 * 0.3, y + s2 * 0.3), (x - s2, y), (x - s2 * 0.3, y - s2 * 0.3)], fill=GOLD, outline=INK)
    elif kind == "blush":
        pass
    elif kind == "evilglow":
        for k in (-1, 1):
            x, y = hx + k * r * 1.25, hy - r * 0.9
            s2 = r * 0.26 * (0.8 + 0.2 * math.sin(t * 6))
            d.polygon([(x - s2, y + s2), (x, y - s2 * 1.4), (x + s2, y + s2)], fill=(150, 60, 190), outline=INK)
    elif kind == "anger":
        x, y = hx + r * 1.0, hy - r * 1.05
        s2 = r * 0.32 * (1 + 0.12 * math.sin(t * 14))
        for a in (0, 90):
            dx, dy = _dir(a + 45)
            d.line((x - dx * s2, y - dy * s2, x + dx * s2, y + dy * s2), fill=RED, width=lw + 1)
        for a in (0, 90):
            dx, dy = _dir(a)
            d.line((x - dx * s2 * 0.9, y - dy * s2 * 0.9, x + dx * s2 * 0.9, y + dy * s2 * 0.9), fill=RED, width=lw + 1)
    elif kind == "notes":
        for k in range(2):
            ph = (t * 0.8 + k * 0.5) % 1.0
            x, y = hx + r * (1.4 + k * 0.4), hy - r * (0.6 + ph * 1.5)
            d.ellipse((x - r * 0.12, y, x + r * 0.12, y + r * 0.18), fill=INK)
            d.line((x + r * 0.11, y + r * 0.08, x + r * 0.11, y - r * 0.4), fill=INK, width=max(2, lw // 2))


def thought_bubble(d: ImageDraw.ImageDraw, head: tuple[float, float], r: float, side: int, k: float) -> tuple[float, float, float]:
    """Nube de pensamiento sobre la cabeza. Devuelve su centro y radio para meter dentro un objeto."""
    hx, hy = head
    cx, cy = hx + side * r * 2.4, hy - r * 2.6
    R = r * 1.6 * k
    lw = max(2, int(r * 0.1))
    for f, rr in ((0.3, 0.16), (0.55, 0.24)):
        x, y = hx + (cx - hx) * f, (hy - r * 1.1) + (cy - (hy - r * 1.1)) * f
        q = r * rr * k
        d.ellipse((x - q, y - q, x + q, y + q), fill=WHITE, outline=INK, width=lw)
    if R > 2:
        for a in range(0, 360, 45):
            dx, dy = _dir(a)
            d.ellipse((cx + dx * R * 0.8 - R * 0.42, cy + dy * R * 0.6 - R * 0.42, cx + dx * R * 0.8 + R * 0.42, cy + dy * R * 0.6 + R * 0.42),
                      fill=WHITE, outline=INK, width=lw)
        d.ellipse((cx - R * 0.95, cy - R * 0.7, cx + R * 0.95, cy + R * 0.7), fill=WHITE)
    return cx, cy, R


EMOTION_FX = {"worried": "sweat", "shocked": "shock", "happy": "sparkle", "sad": "rain", "angry": "steam", "smug": "sparkle"}

# --------------------------------------------------------------------------- biblioteca ampliada: sinónimos, caras, efectos
_ALIASES = {
    # finanzas
    "bitcoin": "bitcoin", "btc": "bitcoin", "crypto": "bitcoin", "cryptocurrency": "bitcoin", "ethereum": "bitcoin", "blockchain": "bitcoin",
    "euro": "euro", "eur": "euro", "euro coin": "euro", "pile of coins": "coin stack", "stack of coins": "coin stack",
    "coin pile": "coin stack", "coins stack": "coin stack", "capital": "coin stack", "interest": "percent", "rate": "percent",
    "percentage": "percent", "apr": "percent", "discount": "percent", "yield": "percent", "inflation": "percent", "pie": "pie chart",
    "portfolio": "pie chart", "allocation": "pie chart", "diversify": "pie chart", "diversification": "pie chart",
    "bar": "bar chart", "bars": "bar chart", "statistics": "bar chart", "stats": "bar chart", "data": "bar chart", "report": "bar chart",
    "candlestick": "candles", "candle": "candles", "trading chart": "candles", "market": "candles", "forex": "candles",
    "math": "calculator", "calculate": "calculator", "calculation": "calculator", "budget": "calculator", "numbers": "calculator",
    "accountant": "calculator", "safe box": "vault", "strongbox": "vault", "vault door": "vault", "treasury": "vault",
    "cash machine": "atm", "cashpoint": "atm", "withdraw": "atm", "withdrawal": "atm", "tag": "price tag", "price": "price tag",
    "label": "price tag", "cost": "price tag", "expensive": "price tag", "cheap": "price tag", "offer": "sale", "deal": "sale",
    "bargain": "sale", "black friday": "sale", "clearance": "sale", "letter": "envelope", "mail": "envelope", "email": "envelope",
    "message": "envelope", "bill in mail": "envelope", "agreement": "contract", "deal signed": "contract", "paper": "contract",
    "signature": "contract", "sign": "contract", "terms": "contract", "legal": "scale", "justice": "scale", "balance": "scale",
    "court": "scale", "lawsuit": "gavel", "judge": "gavel", "auction": "gavel", "verdict": "gavel", "sand clock": "hourglass",
    "deadline": "hourglass", "waiting time": "hourglass", "patience": "hourglass", "goal": "target", "aim": "target",
    "bullseye": "target", "objective": "target", "milestone": "target", "access": "key", "password": "key", "unlock": "key",
    "search": "magnifier", "research": "magnifier", "investigate": "magnifier", "audit": "magnifier", "zoom": "magnifier",
    "cut": "scissors", "cutting": "scissors", "cut costs": "scissors", "coupon cut": "coupon", "voucher": "coupon", "gemstone": "diamond",
    "jewel": "diamond", "gem": "diamond", "luxury": "diamond", "king": "crown", "queen": "crown", "royal": "crown", "top": "crown",
    "number one": "crown", "medal": "medal", "prize": "medal", "second place": "medal", "ranking": "medal", "banner": "flag",
    "milestone flag": "flag", "country": "flag", "finish line": "flag", "game": "dice", "gamble": "dice", "gambling": "dice",
    "casino": "dice", "luck": "dice", "risk": "dice", "chance": "dice", "bet": "dice", "betting": "dice", "parasol": "umbrella",
    "cover": "umbrella", "rain protection": "umbrella", "stock ticker": "ticker", "ticker": "ticker", "quotes": "ticker",
    "prices": "ticker", "news ticker": "ticker", "treasure chest": "treasure", "chest": "treasure", "loot": "treasure",
    "fortune": "treasure", "pirate": "treasure", "flying money": "money wings", "money flies": "money wings", "spend": "money wings",
    "spending": "money wings", "vanish": "money wings", "disappearing money": "money wings", "gone": "money wings",
    "money plant": "money tree", "passive income": "money tree", "dividends": "money tree", "dividend": "money tree",
    "compound": "money tree", "compounding": "money tree", "snowball": "money tree", "explosion": "bomb", "time bomb": "bomb",
    "danger": "bomb", "bubble": "bomb", "bubble pop": "bomb", "shackles": "chain", "chains": "chain", "stuck": "chain",
    "trapped": "chain", "bond": "chain", "link": "chain", "ball and chain": "chain", "climb": "ladder", "career": "ladder",
    "promotion": "ladder", "steps": "stairs", "staircase": "stairs", "step": "stairs", "progress": "stairs", "plan": "map",
    "roadmap": "map", "route": "map", "path": "map", "navigation": "compass", "direction": "compass", "guide": "compass",
    "identity": "id card", "id": "id card", "passport id": "id card", "license": "id card", "kyc": "id card", "$": "dollar",
    "usd": "dollar", "buck": "dollar", "bucks": "dollar", "dollar sign": "dollar", "€": "euro sign", "euro symbol": "euro sign",
    "add": "plus", "more": "plus", "positive": "plus", "gain": "plus", "less": "minus", "subtract": "minus", "negative": "minus",
    # casa, transporte, viajes
    "mattress": "bed", "sleeping": "bed", "couch": "sofa", "lounge": "sofa", "television": "tv", "screen tv": "tv", "netflix": "tv",
    "streaming": "tv", "entrance": "door", "exit": "door", "opportunity": "door", "garbage": "trash", "bin": "trash", "waste": "trash",
    "dustbin": "trash", "throw away": "trash", "cardboard": "box", "package": "box", "parcel": "box", "delivery": "truck",
    "moving": "truck", "lorry": "truck", "van": "truck", "shipping": "truck", "coach": "bus", "commute": "bus", "public transport": "bus",
    "metro": "train", "tram": "train", "railway": "train", "airplane flight": "plane", "flight": "plane", "fly": "plane",
    "flying": "plane", "jet": "plane", "bike": "bicycle", "cycling": "bicycle", "cycle": "bicycle", "ship": "boat", "yacht": "boat",
    "cruise": "boat", "sailing": "boat", "fuel": "gas pump", "gas": "gas pump", "gasoline": "gas pump", "petrol": "gas pump",
    "diesel": "gas pump", "stoplight": "traffic light", "traffic": "traffic light", "semaphore": "traffic light", "luggage": "suitcase",
    "baggage": "suitcase", "trip": "suitcase", "vacation": "suitcase", "holiday": "suitcase", "holidays": "suitcase", "visa": "passport",
    "abroad": "passport", "immigration": "passport", "camping": "tent", "camp": "tent", "tropical": "palm", "island": "palm",
    "paradise": "palm", "retirement": "palm", "retire": "palm",
    # trabajo y tecnología
    "computer screen": "monitor", "display": "monitor", "desktop": "monitor", "pc": "monitor", "notification": "bell",
    "notifications": "bell", "alert": "bell", "reminder": "bell", "internet": "wifi", "connection": "wifi", "online": "wifi",
    "signal": "wifi", "power": "battery", "energy": "battery", "charge": "battery", "low battery": "battery", "burnout": "battery",
    "storage": "cloud", "cloud storage": "cloud", "saas": "cloud", "settings": "gear", "setting": "gear", "system": "gear",
    "machine": "gear", "process": "gear", "automation": "gear", "automate": "gear", "engine": "gear", "files": "folder",
    "file": "folder", "archive": "folder", "docs": "document", "doc": "document", "page": "document", "pdf": "document",
    "form": "document", "note": "pencil", "notes": "pencil", "write": "pencil", "writing": "pencil", "pen": "pencil",
    "ebook": "book", "reading": "book", "read": "book", "learn": "book", "learning": "book", "education": "book", "course": "book",
    "knowledge": "book", "degree": "graduation", "graduate": "graduation", "graduation cap": "graduation", "diploma": "graduation",
    "student": "graduation", "college": "graduation", "bag": "backpack", "school bag": "backpack", "rucksack": "backpack",
    "tool": "wrench", "tools": "wrench", "repair": "wrench", "fix": "wrench", "maintenance": "wrench", "spanner": "wrench",
    "build": "hammer", "construction": "hammer", "hammer": "hammer", "dev": "hammer", "checklist": "clipboard", "todo": "clipboard",
    "to do": "clipboard", "list": "clipboard", "survey": "clipboard", "tasks": "clipboard", "announcement": "megaphone",
    "announce": "megaphone", "marketing": "megaphone", "advertising": "megaphone", "ads": "megaphone", "ad": "megaphone",
    "shout": "megaphone", "photo": "camera", "picture": "camera", "photography": "camera", "selfie": "camera", "mic": "microphone",
    "podcast": "microphone", "interview": "microphone", "speaker": "microphone", "music": "headphones", "audio": "headphones",
    "listen music": "headphones", "videogame": "gamepad", "video game": "gamepad", "gaming": "gamepad", "gamer": "gamepad",
    "controller": "gamepad", "console": "gamepad", "video": "play", "youtube": "play", "watch video": "play", "stream": "play",
    "press": "newspaper", "headline": "newspaper", "headlines": "newspaper", "newspaper": "newspaper", "journal": "newspaper",
    # salud y comida
    "medicine": "pill", "pills": "pill", "drug": "pill", "vitamin": "pill", "supplement": "pill", "hospital": "medical",
    "health": "medical", "doctor": "medical", "medical": "medical", "emergency": "medical", "first aid": "medical", "cross health": "medical",
    "gym weights": "dumbbell", "weights": "dumbbell", "weight": "dumbbell", "fitness": "dumbbell", "workout": "dumbbell",
    "exercise": "dumbbell", "fruit": "apple", "healthy": "apple", "diet": "apple", "hamburger": "burger", "fast food": "burger",
    "junk food": "burger", "lunch": "burger", "dessert": "cake", "birthday cake": "cake", "birthday": "cake", "sweet": "cake",
    "cream": "ice cream", "icecream": "ice cream", "treat": "ice cream", "grocery": "groceries", "supermarket bag": "groceries",
    "food shopping": "groceries", "shopping bag": "groceries", "toast bread": "bread", "bakery": "bread", "baguette": "bread",
    "basic food": "bread", "loaf": "bread",
    # naturaleza y tiempo
    "sunny": "sun", "sunshine": "sun", "daylight": "sun", "morning": "sun", "summer": "sun", "hot": "sun", "lunar": "moon",
    "night sky": "moon", "evening": "moon", "bedtime": "moon", "nighttime": "moon", "favorite": "star", "favourite": "star",
    "rating": "star", "review": "star", "stars": "star", "five stars": "star", "famous": "star", "celebrity": "star", "storm": "rain cloud",
    "rainy": "rain cloud", "cloudy": "rain cloud", "bad weather": "rain cloud", "gloomy": "rain cloud", "thunder": "lightning",
    "bolt": "lightning", "electric": "lightning", "electricity": "lightning", "fast": "lightning", "speed": "lightning",
    "sudden": "lightning", "cold": "snowflake", "winter": "snowflake", "freeze money": "snowflake", "frozen": "snowflake",
    "snowy": "snowflake", "ice": "snowflake", "plant": "tree", "forest": "tree", "wood": "tree", "oak": "tree", "growth tree": "tree",
    "nature tree": "tree", "blossom": "flower", "rose": "flower", "spring": "flower", "bloom": "flower", "garden flower": "flower",
    "wake up": "alarm", "alarm clock": "alarm", "wake": "alarm", "early": "alarm", "snooze": "alarm", "morning alarm": "alarm",
    # emojis e iconos
    "like": "thumbs up", "thumbs-up": "thumbs up", "approval": "thumbs up", "good": "thumbs up", "great": "thumbs up",
    "dislike": "thumbs down", "thumbs-down": "thumbs down", "disapprove": "thumbs down", "bad": "thumbs down", "reject": "thumbs down",
    "rejected": "thumbs down", "smiley": "emoji smile", "emoji": "emoji smile", "happy emoji": "emoji smile", "smile emoji": "emoji smile",
    "sad emoji": "emoji cry", "crying emoji": "emoji cry", "tears": "emoji cry", "angry emoji": "emoji angry", "rage emoji": "emoji angry",
    "shocked emoji": "emoji shock", "surprise emoji": "emoji shock", "love emoji": "emoji love", "heart eyes emoji": "emoji love",
    "cool emoji": "emoji cool", "sunglasses": "emoji cool", "shades": "emoji cool", "laughing emoji": "emoji laugh",
    "lol": "emoji laugh", "haha": "emoji laugh", "joke": "emoji laugh", "funny": "emoji laugh", "death": "skull", "dead": "skull",
    "danger skull": "skull", "poison": "skull", "dying": "skull", "rip": "skull", "100": "hundred", "100%": "hundred",
    "perfect": "hundred", "perfect score": "hundred", "full": "hundred", "watching": "eyes", "look": "eyes", "attention": "eyes",
    "spy": "eyes", "observe": "eyes", "views": "eyes", "visibility": "eyes", "talk bubble": "speech", "chat": "speech",
    "comment": "speech", "comments": "speech", "conversation": "speech", "dialogue": "speech", "say": "speech", "confetti": "party",
    "celebration": "party", "party popper": "party", "tada": "party", "fiesta": "party", "launch party": "party", "shine": "sparkles",
    "magic": "sparkles", "clean": "sparkles", "new": "sparkles", "glitter": "sparkles", "fresh": "sparkles", "pop": "boom",
    "bang": "boom", "kaboom": "boom", "blast": "boom", "impact": "boom", "burst": "boom", "stop sign icon": "stop",
    "stop icon": "stop", "halt sign": "stop", "red light": "stop", "caution": "warning", "hazard": "warning", "triangle": "warning",
    "attention sign": "warning", "forbidden": "ban", "prohibited": "ban", "banned": "ban", "no entry": "ban", "not allowed": "ban",
    "never": "ban", "forever": "infinity", "endless": "infinity", "unlimited": "infinity", "infinite": "infinity", "loop": "infinity",
    "balloon": "balloons", "helium": "balloons", "kid": "baby", "child": "baby", "newborn": "baby", "children": "baby", "family": "baby",
    "wedding": "ring", "marriage": "ring", "engagement": "ring", "married": "ring", "wedding ring": "ring", "breakup": "broken heart",
    "heartbreak": "broken heart", "divorce": "broken heart", "heartbroken": "broken heart", "betrayal": "broken heart",
}
for _w, _p in _ALIASES.items():
    if _p not in PROPS:
        raise SystemExit(f"alias {_w!r} -> {_p!r} no existe")
    if _w not in PROPS and _w not in PROP_WORDS and _w not in POSES and _w not in POSE_WORDS and _w not in FACES and _w not in FACE_WORDS and _w not in BACKGROUNDS and _w not in BG_WORDS:
        PROP_WORDS[_w] = _p

# caras nuevas
_NEW_FACES = {"laugh", "lovestruck", "dizzy", "sleepy", "cool", "cry", "scared", "evil", "wink", "tongue", "bored", "blush", "determined",
              "skeptical", "disgusted"}
FACES |= _NEW_FACES
FACE_WORDS.update({
    "laughing": "laugh", "lol": "laugh", "hilarious": "laugh", "giggle": "laugh", "haha": "laugh", "funny": "laugh",
    "heart eyes": "lovestruck", "smitten": "lovestruck", "adoring": "lovestruck", "infatuated": "lovestruck", "lovestruck": "lovestruck",
    "dizziness": "dizzy", "confusion": "dizzy", "overwhelmed": "dizzy", "knocked out": "dizzy", "drunk": "dizzy", "spinning": "dizzy",
    "sleeping face": "sleepy", "drowsy": "sleepy", "exhausted": "sleepy", "yawning face": "sleepy", "tired face": "sleepy",
    "sunglasses": "cool", "shades": "cool", "swag": "cool", "badass": "cool", "crying": "cry", "sobbing": "cry", "tears": "cry",
    "weeping": "cry", "bawling": "cry", "terrified": "scared", "afraid": "scared", "frightened": "scared", "fear": "scared",
    "horrified": "scared", "evil grin": "evil", "devious": "evil", "villain": "evil", "scheming": "evil", "sinister": "evil",
    "winking": "wink", "flirty": "wink", "joking": "wink", "playful": "tongue", "silly": "tongue", "goofy": "tongue", "teasing": "tongue",
    "tongue out": "tongue", "unamused": "bored", "indifferent": "bored", "deadpan": "bored", "meh": "bored", "embarrassed": "blush",
    "shy": "blush", "blushing": "blush", "ashamed face": "blush", "flustered": "blush", "focused": "determined", "serious": "determined",
    "resolute": "determined", "motivated": "determined", "driven": "determined", "doubtful": "skeptical", "suspicious": "skeptical",
    "unsure": "skeptical", "hmm": "skeptical", "curious": "skeptical", "sceptical": "skeptical", "gross": "disgusted",
    "disgust": "disgusted", "yuck": "disgusted", "nauseous": "disgusted", "sick": "disgusted", "ew": "disgusted",
    "sarcastic": "smug", "cocky": "smug", "satisfied": "smug", "relieved": "happy", "grateful": "happy", "hopeful": "happy",
    "cheerful": "happy", "joyful": "happy", "delighted": "happy", "thrilled": "happy", "calm": "neutral", "serene": "neutral",
    "blank": "neutral", "stoic": "neutral", "depressed face": "sad", "gloomy face": "sad", "disappointed": "sad", "heartbroken face": "sad",
    "lonely face": "sad", "regretful": "sad", "guilty": "worried", "panicked": "worried", "tense": "worried", "uneasy": "worried",
    "annoyed": "angry", "irritated": "angry", "enraged": "angry", "frustrated": "angry", "outraged": "angry", "shocked face": "shocked",
    "stunned": "shocked", "speechless": "shocked", "astonished": "shocked",
})
EMOTION_FX.update({"laugh": "sparkle", "lovestruck": "heart", "dizzy": "dizzy", "sleepy": "zzz", "scared": "sweat", "blush": "blush",
                   "evil": "evilglow", "cool": "sparkle", "disgusted": "sweat", "skeptical": ""})

# palabras demasiado corrientes: solo cuentan si ocupan toda la parte («new» suelto, no «new office»)
WEAK_WORDS = {"new", "good", "great", "bad", "more", "less", "full", "say", "never", "step", "path", "page", "file", "top", "list",
              "look", "fast", "speed", "sudden", "early", "hot", "cold", "ice", "spring", "wood", "game", "paper", "process", "power",
              "energy", "system", "machine", "form", "data", "report", "market", "rate", "interest", "capital", "balance", "legal",
              "bet", "risk", "chance", "luck", "cover", "plan", "cut", "press", "pen", "note", "notes", "write", "read", "learn",
              "guide", "direction", "progress", "link", "bond", "stuck", "gone", "spend", "fix", "build", "tool", "tools", "pop",
              "burst", "impact", "clean", "fresh", "stream", "video", "sign", "terms", "price", "cost", "tag", "label", "offer",
              "deal", "goal", "aim", "add", "positive", "negative", "gain", "growth tree", "family", "kid", "child", "children",
              "morning", "evening", "summer", "winter", "comment", "comments", "chat", "light", "search", "zoom", "moving", "delivery",
              "access", "forever", "famous", "rating", "review", "favorite", "favourite", "watching", "attention", "views", "sweet",
              "treat", "healthy", "exit", "entrance", "storage", "online", "internet", "connection", "signal", "display", "waste",
              "cream", "garbage", "bin", "mail", "letter", "message", "email", "company", "stairs", "trip", "fly", "flying", "flight"}


_NEW_FACES2 = {"grin", "laughcry", "sob", "terrified", "snarl", "grumpy", "pout", "puppy", "sideeye", "content", "sigh", "hopeful", "greedy",
               "starstruck", "smirk", "crazy", "yelling", "whistle", "nervousgrin", "lifeless", "eyeroll", "sly", "awe", "hungry", "dreamy",
               "lazy", "shy", "cheeky"}
FACES |= _NEW_FACES2
for _w in ("terrified", "shy"):
    FACE_WORDS.pop(_w, None)
FACE_WORDS.update({
    "big smile": "grin", "toothy": "grin", "beaming": "grin", "crying laughing": "laughcry", "tears of joy": "laughcry",
    "laughing crying": "laughcry", "weeping hard": "sob", "wailing": "sob", "howling": "sob", "ugly cry": "sob",
    "screaming": "terrified", "horror": "terrified", "petrified": "terrified", "growl": "snarl", "growling": "snarl", "bared teeth": "snarl",
    "grumpy": "grumpy", "cranky": "grumpy", "sulking": "grumpy", "moody": "grumpy", "pouting": "pout", "sulk": "pout",
    "begging face": "puppy", "pleading": "puppy", "puppy eyes": "puppy", "innocent": "puppy", "side eye": "sideeye",
    "sideways look": "sideeye", "looking sideways": "sideeye", "peaceful": "content", "satisfied face": "content",
    "pleased": "content", "at peace": "content", "sighing": "sigh", "resigned": "sigh", "defeated": "sigh", "fingers crossed": "hopeful",
    "wishful": "hopeful", "dollar eyes": "greedy", "money eyes": "greedy", "greedy": "greedy", "avarice": "greedy", "starry eyes": "starstruck",
    "star eyes": "starstruck", "dazzled": "starstruck", "fascinated": "starstruck", "smirking": "smirk", "half smile": "smirk",
    "mad scientist": "crazy", "insane": "crazy", "wild": "crazy", "unhinged": "crazy", "screaming angry": "yelling", "shouting": "yelling",
    "yell": "yelling", "whistling": "whistle", "innocent whistle": "whistle", "forced smile": "nervousgrin", "awkward": "nervousgrin",
    "cringe": "nervousgrin", "awkward smile": "nervousgrin", "x eyes": "lifeless", "lifeless": "lifeless", "empty": "lifeless",
    "burned out": "lifeless", "eye roll": "eyeroll", "rolling eyes": "eyeroll", "whatever": "eyeroll", "slick": "sly", "cunning": "sly",
    "fox": "sly", "mischievous": "sly", "impressed": "awe", "awestruck": "awe", "wonder face": "awe", "admiring": "awe",
    "drooling": "hungry", "starving": "hungry", "craving": "hungry", "tempted": "hungry", "daydream": "dreamy", "dreaming": "dreamy",
    "daydreaming": "dreamy", "imagining": "dreamy", "lazy": "lazy", "slacking": "lazy", "chilled": "lazy", "shy": "shy",
    "timid": "shy", "bashful": "shy", "playful tongue": "cheeky", "cheeky": "cheeky", "naughty": "cheeky",
})
EMOTION_FX.update({"starstruck": "sparkle", "greedy": "sparkle", "sob": "rain", "terrified": "shock", "yelling": "steam", "snarl": "steam",
                   "crazy": "dizzy", "nervousgrin": "sweat", "whistle": "notes", "dreamy": "sparkle", "awe": "sparkle", "laughcry": "sparkle"})


def _face2(d, c, r, face, blink, look, color):
    """Caras ampliadas: ojos y boca sobre la cabeza negra (el color de los rasgos es el blanco habitual)."""
    ex = r * 0.36
    cx, cy = c[0] + look * r * 0.9, c[1] + r * 0.05
    ey = cy - r * 0.12
    er = r * 0.12
    lw = int(max(2, r * 0.11))
    my = cy + r * 0.42
    mw = r * 0.38

    def eyes(rad=er, stretch=1.0):
        if blink:
            for sx in (-1, 1):
                d.line((cx + sx * ex - rad, ey, cx + sx * ex + rad, ey), fill=color, width=lw)
            return
        for sx in (-1, 1):
            px = cx + sx * ex
            d.ellipse((px - rad, ey - rad * stretch, px + rad, ey + rad * stretch), fill=color)

    def brow(sx, a, b):  # ceja: a, b = alturas relativas interior/exterior (en er)
        px = cx + sx * ex
        d.line((px - sx * er * 1.4, ey - er * a, px + sx * er * 1.6, ey - er * b), fill=color, width=lw)

    if face == "laugh":
        for sx in (-1, 1):  # ojos cerrados en «^»
            px = cx + sx * ex
            d.line((px - er * 1.5, ey + er * 0.7, px, ey - er * 0.9), fill=color, width=lw)
            d.line((px, ey - er * 0.9, px + er * 1.5, ey + er * 0.7), fill=color, width=lw)
        d.pieslice((cx - mw * 0.8, my - mw * 0.55, cx + mw * 0.8, my + mw * 0.85), 0, 180, fill=color)
    elif face == "lovestruck":
        for sx in (-1, 1):
            px, py, q = cx + sx * ex, ey, er * 1.7
            d.ellipse((px - q, py - q * 0.9, px, py + q * 0.2), fill=RED)
            d.ellipse((px, py - q * 0.9, px + q, py + q * 0.2), fill=RED)
            d.polygon([(px - q * 0.97, py - q * 0.2), (px + q * 0.97, py - q * 0.2), (px, py + q * 0.95)], fill=RED)
        d.arc((cx - mw, my - mw * 0.9, cx + mw, my + mw * 0.5), 15, 165, fill=color, width=lw)
    elif face == "dizzy":
        for sx in (-1, 1):  # ojos en espiral
            px = cx + sx * ex
            pts = []
            for k in range(0, 40):
                a = k * 0.5
                rr = er * (0.25 + k * 0.055)
                pts.append((px + rr * math.cos(a), ey + rr * math.sin(a)))
            d.line(pts, fill=color, width=max(2, lw // 2))
        d.line([(cx - mw * 0.6 + k * mw * 0.3, my + (mw * 0.14 if k % 2 else -mw * 0.14)) for k in range(5)], fill=color, width=lw)
    elif face == "sleepy":
        for sx in (-1, 1):
            px = cx + sx * ex
            d.arc((px - er * 1.4, ey - er * 1.3, px + er * 1.4, ey + er * 1.3), 20, 160, fill=color, width=lw)
        d.ellipse((cx - mw * 0.28, my - mw * 0.1, cx + mw * 0.28, my + mw * 0.5), outline=color, width=max(2, lw - 1))
    elif face == "cool":
        for sx in (-1, 1):
            px = cx + sx * ex
            d.rounded_rectangle((px - er * 2.1, ey - er * 1.5, px + er * 2.1, ey + er * 1.6), radius=int(er * 1.2), fill=color)
        d.line((cx - ex, ey - er * 0.3, cx + ex, ey - er * 0.3), fill=color, width=lw)
        d.arc((cx - mw * 0.9, my - mw * 0.55, cx + mw * 0.9, my + mw * 0.45), 20, 160, fill=color, width=lw)
    elif face == "cry":
        eyes(er * 1.0, 1.2)
        for sx in (-1, 1):
            brow(sx, 2.9, 1.7)
            px = cx + sx * ex
            d.polygon([(px - er * 0.7, ey + er * 1.3), (px + er * 0.7, ey + er * 1.3), (px + sx * er * 0.9, ey + er * 5.2),
                       (px + sx * er * 0.2, ey + er * 5.6)], fill=(130, 195, 245))
        d.arc((cx - mw * 0.7, my + mw * 0.05, cx + mw * 0.7, my + mw * 0.95), 200, 340, fill=color, width=lw)
        d.ellipse((cx - mw * 0.3, my - mw * 0.05, cx + mw * 0.3, my + mw * 0.45), fill=color)
    elif face == "scared":
        for sx in (-1, 1):
            px = cx + sx * ex
            q = er * 1.8
            d.ellipse((px - q, ey - q, px + q, ey + q), fill=color)
            d.ellipse((px - q * 0.3 + look * q * 0.5, ey - q * 0.3, px + q * 0.3 + look * q * 0.5, ey + q * 0.3), fill=INK)
            brow(sx, 4.0, 2.8)
        d.line([(cx - mw * 0.8 + k * mw * 0.4, my + (mw * 0.16 if k % 2 else -mw * 0.16)) for k in range(5)], fill=color, width=lw)
    elif face == "evil":
        eyes(er * 1.0, 0.8)
        for sx in (-1, 1):
            brow(sx, 1.2, 3.2)
        d.arc((cx - mw * 1.1, my - mw * 0.8, cx + mw * 1.1, my + mw * 0.6), 10, 170, fill=color, width=lw)
        for sx in (-1, 1):
            tx = cx + sx * mw * 0.45
            d.polygon([(tx - mw * 0.14, my + mw * 0.2), (tx + mw * 0.14, my + mw * 0.2), (tx, my + mw * 0.45)], fill=color)
    elif face == "wink":
        px = cx - ex
        d.ellipse((px - er, ey - er, px + er, ey + er), fill=color)
        px = cx + ex
        d.arc((px - er * 1.5, ey - er * 1.2, px + er * 1.5, ey + er * 1.2), 200, 340, fill=color, width=lw)
        d.arc((cx - mw, my - mw * 0.9, cx + mw, my + mw * 0.5), 15, 165, fill=color, width=lw)
    elif face == "tongue":
        eyes()
        d.arc((cx - mw, my - mw * 0.9, cx + mw, my + mw * 0.5), 15, 165, fill=color, width=lw)
        d.rounded_rectangle((cx - mw * 0.25, my + mw * 0.1, cx + mw * 0.45, my + mw * 0.85), radius=int(mw * 0.25), fill=(240, 110, 120))
    elif face == "bored":
        for sx in (-1, 1):
            px = cx + sx * ex
            d.pieslice((px - er * 1.3, ey - er * 1.3, px + er * 1.3, ey + er * 1.3), 0, 180, fill=color)
            d.line((px - er * 1.5, ey, px + er * 1.5, ey), fill=color, width=lw)
        d.line((cx - mw * 0.5, my + mw * 0.1, cx + mw * 0.5, my + mw * 0.1), fill=color, width=lw)
    elif face == "blush":
        eyes()
        for sx in (-1, 1):
            px = cx + sx * ex * 1.6
            d.ellipse((px - er * 1.6, ey + er * 2.0, px + er * 1.6, ey + er * 3.6), fill=(240, 120, 130))
        d.arc((cx - mw * 0.7, my - mw * 0.6, cx + mw * 0.7, my + mw * 0.45), 20, 160, fill=color, width=lw)
    elif face == "determined":
        eyes(er * 1.0, 0.9)
        for sx in (-1, 1):
            brow(sx, 1.9, 3.0)
        d.line((cx - mw * 0.6, my, cx + mw * 0.6, my), fill=color, width=lw + 1)
    elif face == "skeptical":
        eyes()
        brow(-1, 1.8, 1.8)
        px = cx + ex
        d.line((px - er * 1.4, ey - er * 2.6, px + er * 1.6, ey - er * 4.2), fill=color, width=lw)
        d.line((cx - mw * 0.5, my + mw * 0.1, cx + mw * 0.6, my - mw * 0.1), fill=color, width=lw)
    elif face == "disgusted":
        for sx in (-1, 1):
            px = cx + sx * ex
            d.line((px - er * 1.4, ey - er * 0.6, px + er * 1.4, ey + er * 0.6) if sx < 0 else (px - er * 1.4, ey + er * 0.6, px + er * 1.4, ey - er * 0.6),
                   fill=color, width=lw)
        d.line([(cx - mw * 0.8 + k * mw * 0.4, my + mw * 0.15 + (mw * 0.14 if k % 2 else -mw * 0.14)) for k in range(5)], fill=color, width=lw)
    else:
        eyes()
        d.line((cx - mw * 0.6, my, cx + mw * 0.6, my), fill=color, width=lw)


_NEW_FACES2 = {"grin", "laughcry", "sob", "terrified", "snarl", "grumpy", "pout", "puppy", "sideeye", "content", "sigh", "hopeful", "greedy",
               "starstruck", "smirk", "crazy", "yelling", "whistle", "nervousgrin", "lifeless", "eyeroll", "sly", "awe", "hungry", "dreamy",
               "lazy", "shy", "cheeky"}


def _face3(d, c, r, face, blink, look, color):
    ex = r * 0.36
    cx, cy = c[0] + look * r * 0.9, c[1] + r * 0.05
    ey = cy - r * 0.12
    er = r * 0.12
    lw = int(max(2, r * 0.11))
    my = cy + r * 0.42
    mw = r * 0.38
    TEAR = (130, 195, 245)

    def dots(rad=er, dx=0.0, dy=0.0):
        for sx in (-1, 1):
            px = cx + sx * ex + dx * er
            if blink:
                d.line((px - rad, ey, px + rad, ey), fill=color, width=lw)
            else:
                d.ellipse((px - rad, ey + dy * er - rad, px + rad, ey + dy * er + rad), fill=color)

    def brow(sx, a, b):
        px = cx + sx * ex
        d.line((px - sx * er * 1.4, ey - er * a, px + sx * er * 1.6, ey - er * b), fill=color, width=lw)

    def smile(wid=1.0, drop=0.0):
        d.arc((cx - mw * wid, my - mw * 0.9 + drop, cx + mw * wid, my + mw * 0.5 + drop), 15, 165, fill=color, width=lw)

    def frown(wid=0.8):
        d.arc((cx - mw * wid, my - mw * 0.05, cx + mw * wid, my + mw * 0.9), 200, 340, fill=color, width=lw)

    def happy_eyes():
        for sx in (-1, 1):
            px = cx + sx * ex
            d.arc((px - er * 1.5, ey - er * 1.2, px + er * 1.5, ey + er * 1.6), 200, 340, fill=color, width=lw)

    def tear(sx, long=5.0):
        px = cx + sx * ex
        d.polygon([(px - er * 0.7, ey + er * 1.3), (px + er * 0.7, ey + er * 1.3), (px + sx * er * 0.9, ey + er * long), (px + sx * er * 0.2, ey + er * (long + 0.4))], fill=TEAR)

    def teeth_mouth(wid=1.0, h=0.7):
        d.pieslice((cx - mw * wid, my - mw * 0.4, cx + mw * wid, my - mw * 0.4 + 2 * mw * h), 0, 180, fill=color)

    if face == "grin":
        dots()
        d.pieslice((cx - mw * 1.0, my - mw * 0.6, cx + mw * 1.0, my + mw * 0.9), 0, 180, fill=color)
        d.line((cx - mw * 0.9, my - mw * 0.05, cx + mw * 0.9, my - mw * 0.05), fill=INK, width=max(1, lw // 2))
    elif face == "laughcry":
        happy_eyes()
        for sx in (-1, 1):
            tear(sx, 4.0)
        teeth_mouth(0.85, 0.8)
    elif face == "sob":
        for sx in (-1, 1):
            px = cx + sx * ex
            d.line((px - er * 1.4, ey - er * 0.6, px + er * 1.4, ey + er * 0.8) if sx < 0 else (px - er * 1.4, ey + er * 0.8, px + er * 1.4, ey - er * 0.6), fill=color, width=lw)
            brow(sx, 2.9, 1.8)
            tear(sx, 6.0)
        d.pieslice((cx - mw * 0.7, my - mw * 0.2, cx + mw * 0.7, my + mw * 1.0), 180, 360, fill=color)
    elif face == "terrified":
        for sx in (-1, 1):
            px = cx + sx * ex
            q = er * 1.9
            d.ellipse((px - q, ey - q, px + q, ey + q), fill=color)
            d.ellipse((px - q * 0.22, ey - q * 0.22, px + q * 0.22, ey + q * 0.22), fill=INK)
            brow(sx, 4.2, 3.0)
        d.ellipse((cx - mw * 0.55, my - mw * 0.3, cx + mw * 0.55, my + mw * 1.0), fill=color)
    elif face == "snarl":
        dots(er, 0, 0.3)
        for sx in (-1, 1):
            brow(sx, 1.0, 3.0)
        d.rectangle((cx - mw * 0.8, my - mw * 0.1, cx + mw * 0.8, my + mw * 0.55), fill=color)
        for k in range(1, 4):
            x = cx - mw * 0.8 + k * mw * 0.4
            d.line((x, my - mw * 0.1, x, my + mw * 0.55), fill=INK, width=max(1, lw // 2))
    elif face == "grumpy":
        dots(er * 0.9, 0, 0.2)
        for sx in (-1, 1):
            brow(sx, 2.2, 2.9)
        frown(0.7)
    elif face == "pout":
        dots()
        for sx in (-1, 1):
            brow(sx, 2.6, 2.0)
        d.ellipse((cx - mw * 0.35, my - mw * 0.1, cx + mw * 0.35, my + mw * 0.4), outline=color, width=lw)
        d.line((cx - mw * 0.35, my + mw * 0.45, cx + mw * 0.35, my + mw * 0.45), fill=color, width=lw)
    elif face == "puppy":
        for sx in (-1, 1):
            px = cx + sx * ex
            q = er * 1.9
            d.ellipse((px - q, ey - q, px + q, ey + q), fill=color)
            d.ellipse((px - q * 0.55, ey - q * 0.55, px + q * 0.55, ey + q * 0.55), fill=INK)
            d.ellipse((px - q * 0.4, ey - q * 0.5, px - q * 0.05, ey - q * 0.15), fill=color)
            brow(sx, 3.8, 2.8)
        d.arc((cx - mw * 0.4, my + mw * 0.1, cx + mw * 0.4, my + mw * 0.7), 200, 340, fill=color, width=lw)
    elif face == "sideeye":
        for sx in (-1, 1):
            px = cx + sx * ex
            q = er * 1.6
            d.ellipse((px - q, ey - q * 0.8, px + q, ey + q * 0.8), fill=color)
            d.ellipse((px + q * 0.1, ey - q * 0.4, px + q * 0.9, ey + q * 0.4), fill=INK)
            d.line((px - q * 1.1, ey - q * 0.9, px + q * 1.1, ey - q * 0.9), fill=color, width=lw)
        d.line((cx - mw * 0.5, my + mw * 0.1, cx + mw * 0.5, my + mw * 0.1), fill=color, width=lw)
    elif face == "content":
        happy_eyes()
        smile(0.7)
    elif face == "sigh":
        for sx in (-1, 1):
            px = cx + sx * ex
            d.line((px - er * 1.4, ey, px + er * 1.4, ey), fill=color, width=lw)
        d.ellipse((cx - mw * 0.25, my - mw * 0.05, cx + mw * 0.25, my + mw * 0.45), outline=color, width=lw)
    elif face == "hopeful":
        dots(er, 0, -0.9)
        for sx in (-1, 1):
            brow(sx, 3.0, 2.0)
        smile(0.55, mw * 0.1)
    elif face == "greedy":
        if blink:
            dots()
        else:
            f = _font(int(er * 6))
            for sx in (-1, 1):
                d.text((cx + sx * ex, ey), "$", font=f, fill=(110, 220, 120), anchor="mm")
        d.pieslice((cx - mw * 0.9, my - mw * 0.5, cx + mw * 0.9, my + mw * 0.9), 0, 180, fill=color)
    elif face == "starstruck":
        for sx in (-1, 1):
            px = cx + sx * ex
            s2 = er * 2.2
            pts = []
            for k in range(10):
                a = math.radians(-90 + k * 36)
                rr = s2 if k % 2 == 0 else s2 * 0.45
                pts.append((px + math.cos(a) * rr, ey + math.sin(a) * rr))
            d.polygon(pts, fill=GOLD)
        d.pieslice((cx - mw * 0.8, my - mw * 0.5, cx + mw * 0.8, my + mw * 0.8), 0, 180, fill=color)
    elif face == "smirk":
        dots(er, 0.4, 0)
        brow(1, 2.2, 3.4)
        d.arc((cx - mw * 0.2, my - mw * 0.9, cx + mw * 1.1, my + mw * 0.4), 20, 130, fill=color, width=lw)
    elif face == "crazy":
        d.ellipse((cx - ex - er * 1.8, ey - er * 1.8, cx - ex + er * 1.8, ey + er * 1.8), fill=color)
        d.ellipse((cx - ex - er * 0.5, ey - er * 0.5, cx - ex + er * 0.5, ey + er * 0.5), fill=INK)
        d.ellipse((cx + ex - er * 0.8, ey - er * 0.8, cx + ex + er * 0.8, ey + er * 0.8), fill=color)
        d.pieslice((cx - mw, my - mw * 0.5, cx + mw, my + mw * 0.9), 0, 180, fill=color)
        d.line((cx - mw * 0.9, my - mw * 0.05, cx + mw * 0.9, my - mw * 0.05), fill=INK, width=max(1, lw // 2))
    elif face == "yelling":
        dots(er, 0, 0.2)
        for sx in (-1, 1):
            brow(sx, 1.2, 3.2)
        d.ellipse((cx - mw * 0.7, my - mw * 0.3, cx + mw * 0.7, my + mw * 1.0), fill=color)
        d.ellipse((cx - mw * 0.4, my + mw * 0.3, cx + mw * 0.4, my + mw * 0.95), fill=(220, 90, 100))
    elif face == "whistle":
        dots(er, 0.3, -0.6)
        d.ellipse((cx - mw * 0.2, my - mw * 0.05, cx + mw * 0.2, my + mw * 0.4), fill=color)
    elif face == "nervousgrin":
        dots()
        for sx in (-1, 1):
            brow(sx, 2.8, 1.8)
        d.rounded_rectangle((cx - mw * 0.8, my - mw * 0.1, cx + mw * 0.8, my + mw * 0.5), radius=int(mw * 0.2), fill=color)
        for k in range(1, 4):
            x = cx - mw * 0.8 + k * mw * 0.4
            d.line((x, my - mw * 0.1, x, my + mw * 0.5), fill=INK, width=max(1, lw // 2))
        d.line((cx - mw * 0.8, my + mw * 0.2, cx + mw * 0.8, my + mw * 0.2), fill=INK, width=max(1, lw // 2))
    elif face == "lifeless":
        for sx in (-1, 1):
            px = cx + sx * ex
            d.line((px - er * 1.2, ey - er * 1.2, px + er * 1.2, ey + er * 1.2), fill=color, width=lw)
            d.line((px - er * 1.2, ey + er * 1.2, px + er * 1.2, ey - er * 1.2), fill=color, width=lw)
        d.line((cx - mw * 0.5, my + mw * 0.1, cx + mw * 0.5, my + mw * 0.1), fill=color, width=lw)
    elif face == "eyeroll":
        for sx in (-1, 1):
            px = cx + sx * ex
            q = er * 1.6
            d.ellipse((px - q, ey - q, px + q, ey + q), fill=color)
            d.ellipse((px - q * 0.4, ey - q * 0.85, px + q * 0.4, ey - q * 0.1), fill=INK)
        d.line((cx - mw * 0.5, my + mw * 0.1, cx + mw * 0.5, my + mw * 0.1), fill=color, width=lw)
    elif face == "sly":
        for sx in (-1, 1):
            px = cx + sx * ex
            d.pieslice((px - er * 1.4, ey - er * 1.4, px + er * 1.4, ey + er * 1.4), 0, 180, fill=color)
            d.line((px - er * 1.7, ey - er * 0.1, px + er * 1.7, ey - er * 0.1), fill=color, width=lw)
            brow(sx, 2.4, 3.0)
        d.arc((cx - mw * 0.9, my - mw * 0.8, cx + mw * 0.9, my + mw * 0.4), 10, 170, fill=color, width=lw)
    elif face == "awe":
        for sx in (-1, 1):
            px = cx + sx * ex
            q = er * 1.7
            d.ellipse((px - q, ey - q, px + q, ey + q), fill=color)
            d.ellipse((px - q * 0.45, ey - q * 0.45, px + q * 0.45, ey + q * 0.45), fill=INK)
            brow(sx, 3.4, 3.4)
        d.ellipse((cx - mw * 0.3, my - mw * 0.1, cx + mw * 0.3, my + mw * 0.6), fill=color)
    elif face == "hungry":
        dots(er * 1.2, 0, 0.3)
        smile(0.9)
        d.rounded_rectangle((cx + mw * 0.1, my + mw * 0.1, cx + mw * 0.6, my + mw * 0.8), radius=int(mw * 0.2), fill=(240, 110, 120))
        d.ellipse((cx + mw * 0.7, my + mw * 0.7, cx + mw * 0.95, my + mw * 1.1), fill=TEAR)
    elif face == "dreamy":
        dots(er, -0.6, -0.8)
        smile(0.6)
    elif face == "lazy":
        for sx in (-1, 1):
            px = cx + sx * ex
            d.pieslice((px - er * 1.4, ey - er * 1.4, px + er * 1.4, ey + er * 1.4), 0, 180, fill=color)
            d.line((px - er * 1.7, ey, px + er * 1.7, ey), fill=color, width=lw)
        d.arc((cx - mw * 0.5, my - mw * 0.3, cx + mw * 0.5, my + mw * 0.35), 20, 160, fill=color, width=lw)
    elif face == "shy":
        dots(er, 0.4, 1.0)
        for sx in (-1, 1):
            px = cx + sx * ex * 1.6
            d.ellipse((px - er * 1.6, ey + er * 2.0, px + er * 1.6, ey + er * 3.6), fill=(240, 120, 130))
        d.arc((cx - mw * 0.4, my - mw * 0.2, cx + mw * 0.4, my + mw * 0.4), 20, 160, fill=color, width=lw)
    elif face == "cheeky":
        d.ellipse((cx - ex - er, ey - er, cx - ex + er, ey + er), fill=color)
        d.arc((cx + ex - er * 1.5, ey - er * 1.2, cx + ex + er * 1.5, ey + er * 1.2), 200, 340, fill=color, width=lw)
        smile(0.9)
        d.rounded_rectangle((cx - mw * 0.1, my + mw * 0.05, cx + mw * 0.5, my + mw * 0.8), radius=int(mw * 0.25), fill=(240, 110, 120))
    else:
        dots()


def _face(d, c, r, face, blink, look, color):
    if face in _NEW_FACES2:
        return _face3(d, c, r, face, blink, look, color)
    if face in _NEW_FACES:
        return _face2(d, c, r, face, blink, look, color)
    ex = r * 0.36
    cx, cy = c[0] + look * r * 0.9, c[1] + r * 0.05
    ey = cy - r * 0.12
    er = r * (0.17 if face == "shocked" else 0.12)
    lw = max(2, r * 0.11)
    for sx in (-1, 1):
        px = cx + sx * ex
        if blink:
            d.line((px - er, ey, px + er, ey), fill=color, width=int(lw))
        else:
            d.ellipse((px - er, ey - er * (1.2 if face == "shocked" else 1), px + er, ey + er * (1.2 if face == "shocked" else 1)), fill=color)
        if face == "angry":
            d.line((px + sx * er * 2.2, ey - er * 3.2, px - sx * er * 1.2, ey - er * 1.6), fill=color, width=int(lw))
        elif face == "worried":
            d.line((px + sx * er * 1.6, ey - er * 1.8, px - sx * er * 1.6, ey - er * 3.0), fill=color, width=int(lw))
        elif face == "sad":
            d.line((px + sx * er * 1.6, ey - er * 1.6, px - sx * er * 1.4, ey - er * 2.6), fill=color, width=int(lw))
    my = cy + r * 0.42
    mw = r * 0.38
    if face == "happy":
        d.arc((cx - mw, my - mw * 0.9, cx + mw, my + mw * 0.5), 15, 165, fill=color, width=int(lw))
    elif face == "smug":
        d.arc((cx - mw * 0.4, my - mw * 0.8, cx + mw * 1.1, my + mw * 0.3), 20, 120, fill=color, width=int(lw))
    elif face in ("sad", "angry"):
        d.arc((cx - mw * 0.8, my - mw * 0.05, cx + mw * 0.8, my + mw * 0.9), 200, 340, fill=color, width=int(lw))
    elif face == "shocked":
        d.ellipse((cx - mw * 0.35, my - mw * 0.4, cx + mw * 0.35, my + mw * 0.5), fill=color)
    elif face == "worried":
        pts = [(cx - mw * 0.7 + k * mw * 0.35, my + (mw * 0.12 if k % 2 else -mw * 0.12)) for k in range(5)]
        d.line(pts, fill=color, width=int(lw))
    else:
        d.line((cx - mw * 0.6, my, cx + mw * 0.6, my), fill=color, width=int(lw))


# --------------------------------------------------------------------------- texto
def text_sprite(text: str, max_w: int, size: int, accent, family: str = "", boxed: bool = True, color=None) -> Image.Image:
    f = _font(size * SS, family)
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    words, lines, cur = text.split(), [], ""
    for wd in words:
        test = (cur + " " + wd).strip()
        if cur and tmp.textlength(test, font=f) > max_w * SS * 0.9:
            lines.append(cur)
            cur = wd
        else:
            cur = test
    lines.append(cur)
    lh = int(size * SS * 1.12)
    tw = int(max(tmp.textlength(l, font=f) for l in lines))
    pad = int(size * SS * 0.35)
    im = Image.new("RGBA", (tw + pad * 2, lh * len(lines) + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if boxed:
        d.rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius=pad, fill=WHITE + (255,), outline=INK, width=max(3, size * SS // 14))
    for k, l in enumerate(lines):
        if not boxed:  # sombra suave detrás del texto
            d.text((im.width / 2 + size * SS * 0.05, pad + lh * k + lh / 2 + size * SS * 0.07), l, font=f, fill=(0, 0, 0, 150), anchor="mm",
                   stroke_width=max(2, size * SS // 12), stroke_fill=(0, 0, 0, 150))
        d.text((im.width / 2, pad + lh * k + lh / 2), l, font=f, fill=accent if boxed else (color or (250, 248, 240)), anchor="mm",
               stroke_width=max(2, size * SS // (18 if boxed else 14)), stroke_fill=INK)
    return im.resize((max(1, im.width // SS), max(1, im.height // SS)), Image.LANCZOS)

# --------------------------------------------------------------------------- render
def _scale_sprite(sp: Image.Image, k: float) -> Image.Image | None:
    if k <= 0.02:
        return None
    if abs(k - 1) < 0.01:
        return sp
    return sp.resize((max(1, int(sp.width * k)), max(1, int(sp.height * k))), Image.BILINEAR)


def _fade(sp: Image.Image, a: float) -> Image.Image:
    r, g, b, al = sp.split()
    return Image.merge("RGBA", (r, g, b, al.point(lambda v: int(v * max(0.0, min(1.0, a))))))


def _paste_center(frame: Image.Image, sp: Image.Image | None, cx: float, cy: float) -> None:
    if sp is not None:
        frame.paste(sp, (int(cx - sp.width / 2), int(cy - sp.height / 2)), sp)


IDLE = {"coin": "spin", "piggy bank": "wiggle", "money bag": "bounce", "gift": "wiggle", "trophy": "wiggle", "heart": "pulse",
        "lightbulb": "pulse", "fire": "flicker", "rocket": "shake", "phone": "buzz", "exclamation": "pulse", "question": "wiggle",
        "cash": "wiggle", "gold": "bounce", "check": "pulse", "cross": "pulse", "arrow up": "rise", "arrow down": "sink",
        "wallet": "wiggle", "credit card": "wiggle", "globe": "wiggle", "car": "bounce",
        "bitcoin": "spin", "euro": "spin", "coin stack": "bounce", "dice": "wiggle", "bomb": "shake", "boom": "pulse", "sparkles": "pulse",
        "party": "bounce", "balloons": "rise", "bell": "shake", "alarm": "shake", "star": "pulse", "sun": "pulse", "lightning": "flicker",
        "money wings": "rise", "plane": "rise", "truck": "bounce", "bus": "bounce", "train": "bounce", "bicycle": "bounce",
        "emoji smile": "bounce", "emoji laugh": "bounce", "emoji cry": "wiggle", "emoji angry": "shake", "emoji shock": "pulse",
        "emoji love": "pulse", "emoji cool": "wiggle", "thumbs up": "bounce", "thumbs down": "sink", "skull": "wiggle",
        "hundred": "pulse", "eyes": "wiggle", "warning": "pulse", "stop": "pulse", "ban": "pulse", "broken heart": "wiggle",
        "money tree": "wiggle", "treasure": "wiggle", "target": "pulse", "hourglass": "wiggle", "megaphone": "shake", "ticker": "rise",
        "baby": "wiggle", "gear": "spin", "battery": "pulse", "wifi": "pulse", "play": "pulse", "ring": "spin", "diamond": "spin"}


def _idle(sp: Image.Image, kind: str, t: float, ph: float) -> tuple[Image.Image, float, float]:
    """Movimiento propio de cada objeto: (sprite, dx, dy)."""
    h = sp.height
    if kind == "spin":
        k = abs(math.cos(t * 2.4 + ph))
        return sp.resize((max(2, int(sp.width * (0.25 + 0.75 * k))), sp.height), Image.BILINEAR), 0, 0
    if kind == "wiggle":
        return sp.rotate(7 * math.sin(t * 3.2 + ph), resample=Image.BILINEAR, expand=True), 0, 0
    if kind == "bounce":
        return sp, 0, -abs(math.sin(t * 3 + ph)) * h * 0.08
    if kind == "pulse":
        k = 1 + 0.07 * math.sin(t * 5 + ph)
        return _scale_sprite(sp, k) or sp, 0, 0
    if kind == "flicker":
        k = 1 + 0.06 * math.sin(t * 13 + ph) + 0.04 * math.sin(t * 21)
        return sp.resize((sp.width, max(2, int(sp.height * k))), Image.BILINEAR), 0, -(k - 1) * h / 2
    if kind == "shake":
        return sp, math.sin(t * 40) * h * 0.012, -max(0, t - 1.2) * h * 0.25
    if kind == "buzz":
        on = (t % 1.6) < 0.4
        return sp, (math.sin(t * 60) * h * 0.02 if on else 0), 0
    if kind == "rise":
        return sp, 0, -((t * 0.7 + ph) % 1.0) * h * 0.12
    if kind == "sink":
        return sp, 0, ((t * 0.7 + ph) % 1.0) * h * 0.12
    return sp, 0, math.sin(t * 2.2 + ph) * h * 0.03


def _enter(style: str, t: float, t0: float, W: int, H: int, cx: float, cy: float, sp_h: float) -> tuple[float, float, float, float]:
    """Entrada de un objeto: (escala, dx, dy, giro)."""
    x = (t - t0) / 0.45
    if x <= 0:
        return 0, 0, 0, 0
    if style == "drop":
        if x >= 1:
            return 1, 0, 0, 0
        y = -(1 - x) ** 2 * (cy + sp_h)
        if x > 0.75:
            y = -math.sin((x - 0.75) / 0.25 * math.pi) * sp_h * 0.08
        return 1, 0, y, 0
    if style == "slide":
        k = _back(x)
        return 1, (1 - k) * (W - cx + sp_h), 0, 0
    if style == "spin":
        k = _back(x)
        return k, 0, 0, (1 - min(1, x)) * 360
    return _back(x), 0, 0, 0


def render_clip(spec: str, seconds: float, out: Path, size: tuple[int, int] = (1920, 1080), fps: int = 25,
                accent=(255, 159, 67), font_family: str = "", seed: int = 0, enc: list[str] | None = None,
                look: str = "cine", video_seed: int | None = None, character: str = "", ambiente: str = "") -> Path:
    """Renderiza la escena `spec` (texto de [VISUAL: ...]) como MP4 sin audio de `seconds` segundos.
    `look`: «cine» (cabezas negras, luz y color de película, planos variados) o «plano» (monigote clásico).
    `seed` cambia la puesta en escena: gestos, lado, entradas, cámara, fondo y efectos.
    `video_seed` es el mismo para todas las escenas de un vídeo: fija la ropa y la paleta de colores de ese vídeo."""
    sc = parse(spec)
    W, H = size
    vertical = H > W
    vs = seed if video_seed is None else video_seed
    if video_seed is not None:
        seed = seed + video_seed * 131  # la puesta en escena (fondo, lado, cámara...) también cambia de un vídeo a otro
    rnd = random.Random(seed * 7919 + len(spec))
    vr = random.Random(vs * 7 + 13)
    palette = PALETTES[vr.randrange(len(PALETTES))]
    if character in CHARACTERS and look == "cine":
        look = "cine-negro"  # los personajes fijos son de cabeza negra
    toon = look == "cine"  # «cine»: personaje 2.5D (toon) con luz de película; «cine-negro»: el anterior de cabeza negra
    if toon:
        outfit = make_outfit_toon(vr, accent)
        friend_outfit = make_outfit_toon(random.Random(vs * 11 + 5), accent, avoid=outfit["cloth"])
        for _try in range(8):  # el amigo no repite oficio
            if friend_outfit["role"] != outfit["role"]:
                break
            friend_outfit = make_outfit_toon(random.Random(vs * 11 + 5 + _try * 17), accent, avoid=outfit["cloth"])
    else:
        outfit = make_outfit(vr, accent)
        if character in CHARACTERS:  # personaje fijo: siempre la misma ropa en todos los vídeos
            outfit = dict(CHARACTERS[character])
        friend_outfit = make_outfit(random.Random(vs * 11 + 5), accent, avoid=outfit["cloth"])
    if not sc.bg:
        sc.bg = auto_bg(sc, rnd)
    frames = max(2, int(round(seconds * fps)))
    cine = look in ("cine", "cine-negro")
    ground = int(H * (0.625 if vertical else 0.82))  # vertical: los pies quedan sobre la zona de subtítulos (70 %)
    bg_ground = ground
    shot = "wide"
    fig_h = H * (0.40 if vertical else 0.56)
    if cine:
        few = len(set(sc.props)) <= 1 and not sc.friend
        shot = rnd.choices(["wide", "medium", "close"], weights=[4, 4, 3 if (few and seconds >= 2 and not vertical) else 0])[0]
        if sc.pose in ("walk", "run", "sit", "sit phone", "sit sad", "sit cheer", "lie", "jump", "balance", "push", "pull") or "money rain" in sc.props:
            shot = "wide"
        if sc.pose == "crouch" and not vertical:
            shot = "wide"
        if vertical and (sc.friend or sc.pose in ("punch", "jump") or len({p for p in sc.props if p != "money rain"}) >= 2):
            shot = "wide"  # en vertical, con amigo o varios objetos hace falta sitio para todos
        card_pre = ambiente == "suspense" and bool(sc.text) and bool(re.match(CARD_RE, sc.text))
        if sc.threats or (sc.dark and ambiente == "suspense") or (card_pre and (vertical or shot == "close")):
            shot = "wide"  # la amenaza y el personaje tienen que caber en el mismo plano
        if shot == "medium":
            fig_h, ground = (H * 0.46, int(H * 0.62)) if vertical else (H * 0.95, int(H * 1.2))
        elif shot == "close":
            fig_h, ground = H * 1.6, int(H * 1.88)
        if card_pre and vertical:
            fig_h = H * 0.34  # deja sitio arriba para el cartel aunque levante los brazos
    scroll = cine and sc.pose in ("walk", "run") and seconds >= 1.5
    base = background(sc.bg, W, H, bg_ground, accent, seed, palette)
    amb = Ambient(sc.bg, W, H, bg_ground, rnd, accent)
    mood = rnd.choice(BG_MOOD.get(sc.bg, ["dusk"])) if cine else ""
    suspense = ambiente == "suspense"
    if cine and suspense and (sc.dark or sc.threats):
        mood = rnd.choice(["night", "dread"])
    elif cine and suspense:
        mood = rnd.choice(["night", "dread", "dread", "dusk", mood])
    floor_col = base.getpixel((min(W - 1, int(W * 0.5)), min(H - 1, bg_ground + int(H * 0.04))))
    if cine:
        floor_col = _shade(floor_col, MOODS[mood][0][1])
    shadow_col = tuple(max(0, int(c * 0.86)) for c in floor_col)

    # puesta en escena
    has_side = bool(sc.props) or sc.friend or bool(sc.threats)
    flip = (not vertical) and has_side and rnd.random() < 0.45  # personaje a la derecha, objetos a la izquierda
    X = (lambda x: W - x) if flip else (lambda x: x)
    side = -1 if flip else 1
    if vertical:
        n_obj = len({p for p in sc.props if p != "money rain"})
        head_top = ground - fig_h * 1.0
        text_pos = (W * 0.5, H * 0.075)
        friend_x = W * 0.72
        if sc.friend:
            fx = W * 0.30
            psize = int(W * 0.24)
            prop_area = (W * 0.5, max(H * 0.17, head_top - psize * 0.55))
        elif n_obj == 1:  # un objeto: al lado del personaje, a la altura del pecho, nunca encima de la cabeza
            fx = W * 0.30
            psize = int(W * 0.34)
            prop_area = (W * 0.72, ground - fig_h * 0.55)
        elif n_obj >= 2:
            fx = W * 0.5
            psize = int(W * 0.28)
            prop_area = (W * 0.5, max(H * 0.17, head_top - psize * 0.5))
        else:
            fx = W * rnd.choice([0.42, 0.5, 0.58])
            prop_area = (W * 0.5, H * 0.2)
            psize = int(W * 0.30)
    else:
        fx = W * ((0.30 + rnd.uniform(-0.03, 0.04)) if has_side else rnd.choice([0.42, 0.5, 0.58]))
        friend_x = W * 0.72
        prop_area = (W * (0.66 + rnd.uniform(-0.03, 0.03)), H * (0.47 + rnd.uniform(-0.05, 0.03)))
        text_pos = (W * 0.5, H * 0.13)
        psize = int(H * rnd.uniform(0.31, 0.37))
    if sc.friend and sc.props and not vertical:
        prop_area = (W * 0.52, H * 0.27)
        psize = int(H * 0.27)
    if sc.threats:  # la amenaza ocupa el otro lado; los objetos suben al centro
        if vertical:
            fx = W * 0.27
            prop_area = (W * 0.5, H * 0.2)
            psize = int(W * 0.24)
        elif sc.props:
            prop_area = (W * 0.53, H * 0.28)
            psize = int(H * 0.24)
    if shot == "close" and not vertical:
        fx = W * (0.36 if has_side else rnd.choice([0.4, 0.5, 0.6]))
        prop_area = (W * 0.74, H * 0.42)
        psize = int(H * 0.36)
    elif shot == "medium" and not vertical:
        fx = W * (0.32 if has_side else rnd.choice([0.4, 0.5, 0.6]))
    think_bubble = sc.pose == "think" and (not sc.props or rnd.random() < 0.6) and shot != "close"
    if vertical and (shot != "wide" or sc.text):
        think_bubble = False  # en vertical no cabe sobre la cabeza sin tapar el rótulo ni salirse del encuadre
    if scroll:  # corre o camina en el sitio y el mundo pasa por detrás
        fx = W * ((0.3 if sc.threats else 0.5) if vertical else (0.4 if not flip else 0.6))
        if flip:
            fx = W - fx
    enter = (not scroll) and seconds >= 2.6 and shot == "wide" and sc.pose not in ("sit", "sit phone", "sit sad", "sit cheer", "lie", "crouch") and rnd.random() < (0.5 if sc.pose in ("walk", "run") else 0.18)
    cam = rnd.choices(["still", "push", "pull", "pan", "punch"], weights=[3, 4, 2, 2, 3 if sc.pose in ("shocked", "cheer") else 0.5])[0]
    if sc.pose in ("lie", "crouch") or scroll:
        cam = rnd.choice(["push", "push", "still"])  # planos lentos, que respiren
    if seconds < 1.6:
        cam = "still"
    prop_style = rnd.choice(["pop", "pop", "drop", "slide", "spin"])

    if sc.pose in ("sit", "sit phone", "sit sad", "sit cheer"):  # caja o silla donde sentarse
        bd = ImageDraw.Draw(base)
        cx0 = X(fx)
        bd.rounded_rectangle((cx0 - fig_h * 0.16, ground - fig_h * 0.22, cx0 + fig_h * 0.16, ground), radius=int(fig_h * 0.03),
                             fill=rnd.choice([(214, 168, 104), (120, 150, 200), (200, 110, 100)]), outline=INK, width=max(3, int(fig_h * 0.012)))

    if sc.pose == "lie":  # cama
        bd = ImageDraw.Draw(base)
        bx = X(fx) + side * fig_h * 0.1
        bw, top = fig_h * 0.66, ground - fig_h * 0.22
        frame_col = rnd.choice([(120, 84, 60), (90, 96, 120), (150, 110, 80)])
        lw = max(3, int(fig_h * 0.012))
        bd.rectangle((bx - bw, top + fig_h * 0.05, bx + bw, ground), fill=frame_col, outline=INK, width=lw)
        bd.rectangle((bx + side * bw - side * fig_h * 0.05, top - fig_h * 0.2, bx + side * bw, ground), fill=frame_col, outline=INK, width=lw)
        bd.rounded_rectangle((bx - bw, top, bx + bw, top + fig_h * 0.07), radius=int(fig_h * 0.03), fill=(226, 228, 236), outline=INK, width=lw)
        pxl = bx + side * (bw - fig_h * 0.2)
        bd.rounded_rectangle((pxl - fig_h * 0.13, top - fig_h * 0.06, pxl + fig_h * 0.13, top + fig_h * 0.02), radius=int(fig_h * 0.04),
                             fill=(245, 245, 250), outline=INK, width=lw)

    light_side = (1 if not flip else -1) if has_side else rnd.choice([-1, 1])
    strip = light_mul = None
    if cine:
        lxy = (X(fx) + light_side * W * 0.18, min(ground, H) - fig_h * 0.55)
        blur = {"wide": 1.2, "medium": 3.5, "close": 7.0}[shot] * min(W, H) / 1080
        if scroll:
            tile = Image.new("RGB", (W * 2, H))
            tile.paste(base, (0, 0))
            tile.paste(base.transpose(Image.FLIP_LEFT_RIGHT), (W, 0))
            strip = cine_background(tile, mood, lxy, blur * 1.6, light=False)
            light_mul, light_add = cine_light(W, H, mood, lxy)
        else:
            base = cine_background(base, mood, lxy, blur)
    speed = (0.16 if sc.pose == "walk" else 0.42) * W * (-side)  # px/s del fondo
    lamp_gap = W * 0.55
    lamps = sc.bg in ("city", "night", "plain", "bank", "shop", "street", "park")
    lamp_col = _shade(floor_col, 0.45)
    rain_fx = cine and (mood == "night" or default_face_guess(sc) == "sad") and default_face_guess(sc) not in ("happy", "smug") \
        and sc.pose not in ("cheer", "jump", "present", "wave") and rnd.random() < 0.5
    if suspense and sc.bg in INDOOR_BG:
        rain_fx = False  # en suspense la lluvia solo fuera: dentro de un edificio queda raro
    rain_drops = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(0.9, 1.4)) for _ in range(140)] if rain_fx else []

    if cine and suspense and sc.dark:
        sc.props = [p_ for p_ in sc.props if p_ not in ("flashlight", "lantern")]  # ya la lleva en la mano
    # objetos
    uniq: list[tuple[str, int]] = []
    for p in sc.props:
        if uniq and uniq[-1][0] == p:
            uniq[-1] = (p, uniq[-1][1] + 1)
        else:
            uniq.append((p, 1))
    rain = any(p == "money rain" for p, _ in uniq)
    uniq = [(p, n) for p, n in uniq if p != "money rain"]
    held = uniq.pop(0) if sc.pose == "hold" and uniq else None
    bubble_prop = uniq.pop(0) if think_bubble and uniq else None
    items = []  # (sprite, x, y, aparición, nombre, fase)
    n = len(uniq)
    order = list(range(n))
    if rnd.random() < 0.5:
        order.reverse()
    for k, (p, cnt) in enumerate(uniq):
        sz = psize if n == 1 else int(psize * (0.8 if n == 2 else 0.66))
        sp = prop_sprite(p, sz, accent)
        if cine:
            sp = cine_tint(sp, mood, 0.35)
        if n == 1:
            cx, cy = prop_area
        elif vertical:
            cx, cy = W * (0.5 + (k - (n - 1) / 2) * 0.32), prop_area[1]
        elif n == 2:
            cx, cy = prop_area[0] + (k - 0.5) * psize * 1.05, prop_area[1] + rnd.uniform(-0.08, 0.08) * psize
        else:
            ang = (k - (n - 1) / 2) * 1.0
            cx, cy = prop_area[0] + math.sin(ang) * psize * 0.9, prop_area[1] + (abs(k - (n - 1) / 2)) * psize * 0.35 - psize * 0.1
        if flip and not vertical:
            cx = W - cx
            sp = sp if p in ("question", "exclamation", "coin", "cash", "chart up", "chart down", "clock", "calendar", "receipt", "rules note", "canned food", "fire extinguisher", "keycard") else sp.transpose(Image.FLIP_LEFT_RIGHT)
        delay = 0.25 + order.index(k) * rnd.uniform(0.25, 0.6)
        for c in range(cnt):  # montones: monedas, billetes, lingotes
            items.append((sp, cx + (c - (cnt - 1) / 2) * sz * 0.42, cy - c * sz * 0.08, delay + c * 0.12, p, rnd.uniform(0, 6.28)))
    held_sp = prop_sprite(held[0], int(min(fig_h * 0.34, H * 0.26)), accent) if held else None
    if held_sp is not None and cine:
        held_sp = cine_tint(held_sp, mood, 0.35)
    bub_sp = prop_sprite(bubble_prop[0] if bubble_prop else "question", int(fig_h * 0.26), accent)

    threat_items = []  # (sprite, x, ojos, tipo, fase)
    nth = len(sc.threats)
    for k, th in enumerate(sc.threats):
        tsp_, eyes = threat_sprite(th, fig_h * THREAT_SCALE.get(th, 1.0), rnd)
        if vertical:
            tx = W * 0.8 + (k - (nth - 1) / 2) * W * 0.15
        else:
            tx = W * 0.80 + (k - (nth - 1) / 2) * fig_h * 0.42
        if flip:
            tsp_ = tsp_.transpose(Image.FLIP_LEFT_RIGHT)
            eyes = [(tsp_.width - ex, ey) for ex, ey in eyes]
        threat_items.append((tsp_, X(tx), eyes, th, rnd.uniform(0, 6.28)))
    dark_on = cine and suspense and sc.dark
    dark_cache = {}
    fx_state = fx_setup(sc.fx, W, H, rnd, seconds) if sc.fx else None

    tsp = None
    text_mode = "box"
    voice = []  # voz interior: palabras rojas que aparecen una a una
    inner = sc.pose in ("crouch", "lie", "punch", "think", "sad") or default_face_guess(sc) in ("sad", "worried", "angry")
    card = suspense and bool(sc.text) and bool(re.match(CARD_RE, sc.text))
    if card:
        text_mode = "card"
        tsp = text_sprite(sc.text, int(W * 0.86), int(H * (0.065 if vertical else 0.11)), accent, font_family, boxed=False, color=accent)
    elif sc.text and cine and inner and len(sc.text.split()) <= 7 and rnd.random() < 0.6:
        text_mode = "voice"
        vs = int(H * (0.05 if vertical else 0.075))
        voice = [text_sprite(wd, W, vs, accent, font_family, boxed=False, color=(232, 64, 56)) for wd in sc.text.split()]
    elif sc.text:
        text_mode = rnd.choice(["box", "box", "tilt", "bubble"]) if len(sc.text) <= 16 else "box"
        if (think_bubble or shot == "close") and text_mode == "bubble":
            text_mode = "box"
    if sc.text and text_mode not in ("voice", "card"):
        tsp = text_sprite(sc.text, int(W * (0.5 if text_mode == "bubble" else (0.92 if vertical else 0.8))),
                          int(H * (0.05 if vertical else (0.07 if text_mode == "bubble" else 0.085))), accent, font_family,
                          boxed=not cine or text_mode == "bubble")
        if text_mode == "tilt":
            tsp = tsp.rotate(rnd.choice([-5, -3, 3, 5]), resample=Image.BICUBIC, expand=True)
            text_pos = (W * rnd.uniform(0.42, 0.58), text_pos[1])
    cash_sp = prop_sprite("cash", int(H * 0.09), accent) if rain else None
    coin_sp = prop_sprite("coin", int(H * 0.07), accent) if rain else None
    rain_items = [(rnd.uniform(0, W), rnd.uniform(-H, 0), rnd.uniform(0.35, 0.6) * H, rnd.random() < 0.5, rnd.uniform(0, 6.28)) for _ in range(30)]

    default_face = sc.face or {"cheer": "happy", "wave": "happy", "point": "happy", "present": "happy", "hold": "happy",
                               "shocked": "shocked", "sad": "sad", "facepalm": "sad", "shrug": "worried", "run": "worried"}.get(sc.pose, "neutral")
    actor = Performer(sc.pose, seconds, rnd, sc.face)
    friend_pose = sc.pose if sc.pose in ("cheer", "shocked", "sad", "shrug") else rnd.choice(["stand", "stand", "shrug", "present"])
    friend = Performer(friend_pose, seconds, random.Random(rnd.random()), "") if sc.friend else None
    friend_face = rnd.choice(["neutral", "happy", "smug", "worried"]) if friend_pose == "stand" else ""
    fx_kind = EMOTION_FX.get(default_face) if rnd.random() < 0.75 and sc.pose not in ("punch", "jump", "lie") and not voice else None
    blinks = set()
    tb = rnd.uniform(0.8, 2.0)
    while tb < seconds:
        blinks.update(range(int(tb * fps), int(tb * fps) + 3))
        tb += rnd.uniform(2.2, 4.0)
    jump_keys = {"cheer", "shocked", "yes", "fist", "headgrab"}
    # cámara
    zoom0, zoom1, pan = 1.0, 1.0, 0.0
    if cam == "push":
        zoom0, zoom1 = 1.0, rnd.uniform(1.05, 1.1)
    elif cam == "pull":
        zoom0, zoom1 = rnd.uniform(1.06, 1.1), 1.0
    elif cam == "pan":
        zoom0 = zoom1 = 1.07
        pan = rnd.choice([-1, 1])
    if vertical:
        zoom0, zoom1 = 1 + (zoom0 - 1) * 0.45, 1 + (zoom1 - 1) * 0.45
        if cam == "pan":
            pan = 0.0
    focus = (X(fx), ground - fig_h * 0.6)

    from .media import FFMPEG  # ruta del ffmpeg encontrado (en Windows suele ser el incluido, que no está en el PATH)
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", *(enc or ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]), "-an", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for fi in range(frames):
            t = fi / fps
            if strip is not None:  # fondo que se desplaza (paralaje) con farolas delante
                import numpy as np
                off = int(-speed * 0.5 * t) % (W * 2)
                if off + W <= W * 2:
                    frame = strip.crop((off, 0, off + W, H))
                else:
                    frame = Image.new("RGB", (W, H))
                    frame.paste(strip.crop((off, 0, W * 2, H)), (0, 0))
                    frame.paste(strip.crop((0, 0, off + W - W * 2, H)), (W * 2 - off, 0))
                dfl = ImageDraw.Draw(frame, "RGBA")
                lo = (speed * t) % lamp_gap
                k0 = -1
                while lamps and k0 * lamp_gap + lo < W + lamp_gap:
                    lxp = k0 * lamp_gap + lo
                    top = bg_ground - H * 0.62
                    dfl.rectangle((lxp - H * 0.007, top, lxp + H * 0.007, bg_ground), fill=lamp_col)
                    dfl.line((lxp, top, lxp + H * 0.06, top - H * 0.015), fill=lamp_col, width=max(2, int(H * 0.012)))
                    dfl.ellipse((lxp + H * 0.045, top - H * 0.02, lxp + H * 0.085, top + H * 0.012), fill=(255, 226, 160))
                    dfl.polygon([(lxp + H * 0.05, top), (lxp + H * 0.08, top), (lxp + H * 0.2, bg_ground), (lxp - H * 0.07, bg_ground)],
                                fill=(255, 226, 160, 34))
                    k0 += 1
                a = np.asarray(frame).astype(np.float32) * light_mul + light_add
                frame = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
            else:
                frame = base.copy()
            amb.draw(frame, t)
            # objetos: entrada y movimiento propio
            for k, (sp, cx, cy, t0, name, ph) in enumerate(items):
                kk, dx, dy, rot = _enter(prop_style, t, t0, W, H, cx, cy, sp.height)
                if kk <= 0.02:
                    continue
                if flip:
                    dx = -dx
                s2 = _scale_sprite(sp, kk)
                if s2 is None:
                    continue
                if name in ("chart up", "chart down"):
                    s2 = s2.copy()
                    _chart(s2, name == "chart up", (t - t0 - 0.3) / 1.4, accent)
                elif name == "clock":
                    s2 = s2.copy()
                    _clock_hands(s2, t)
                elif t - t0 > 0.45:
                    s2, ix, iy = _idle(s2, IDLE.get(name, "float"), t - t0, ph)
                    dx, dy = dx + ix, dy + iy
                if rot:
                    s2 = s2.rotate(rot, resample=Image.BILINEAR, expand=True)
                _paste_center(frame, s2, cx + dx, cy + dy)
            # amenazas: siluetas que se acercan despacio
            threat_eyes = []
            for (tsp_, tx, eyes, th, ph) in threat_items:
                sp2, dx, dy, alpha = threat_motion(tsp_, th, t, ph, side, fig_h)
                if sp2 is None:
                    continue
                ox_ = int(tx + dx - sp2.width / 2)
                oy_ = int(ground + dy - sp2.height * 0.985)
                frame.paste(sp2, (ox_, oy_), sp2)
                sx, sy = sp2.width / tsp_.width, sp2.height / tsp_.height
                threat_eyes += [(ox_ + ex * sx, oy_ + ey * sy, alpha, th) for ex, ey in eyes]
            # personajes
            figs = []
            px = X(fx)
            if enter and t < 1.0:
                e = _ease(t / 1.0)
                start_x = -fig_h * 0.6 if not flip else W + fig_h * 0.6
                px = start_x + (px - start_x) * e
            figs.append((px, actor, default_face, INK, accent, 0.0, 1))
            if friend is not None:
                figs.append((X(friend_x), friend, friend_face, (60, 70, 120), None, 0.0, -1))
            dfr = ImageDraw.Draw(frame)
            info0 = None
            for idx, (pxx, perf, fdef, col, acc, lk, facing) in enumerate(figs):
                pose = perf.pose(t)
                if enter and idx == 0 and t < 1.0:  # entra caminando
                    c = math.sin(t * 2 * math.pi * 1.7)
                    pose["ll"], pose["rl"] = (-28 * c, -28 * c), (28 * c, 28 * c)
                    pose["la"], pose["ra"] = (22 * c, 22 * c), (-22 * c, -22 * c)
                if perf.name not in FREE_LEGS and not (enter and idx == 0 and t < 1.0) \
                        and not (pose.get("sit") or pose.get("lie") or pose.get("floor")):
                    pose = {**pose, "ll": (min(pose["ll"][0], -6), min(pose["ll"][1], -2)),
                            "rl": (max(pose["rl"][0], 6), max(pose["rl"][1], 2))}  # de pie, las piernas nunca se cruzan
                face_flip = flip if idx == 0 else not flip
                if face_flip:
                    pose = _mirror(pose)
                pose["_mir"] = face_flip
                key = perf.key_at(t)
                bob = 0.0
                if perf.name == "jump":
                    bob = -perf.air(t) * fig_h * 0.42
                elif pose.get("lie") or pose.get("floor"):
                    bob = 0.0
                elif key in jump_keys and perf.name in ("cheer", "shocked"):
                    bob = -abs(math.sin(t * 2 * math.pi * 1.1 + idx)) * fig_h * 0.05
                elif perf.name in ("walk", "run"):
                    bob = -abs(math.sin(t * 2 * math.pi * (1.7 if perf.name == "walk" else 2.6))) * fig_h * 0.025
                elif not pose.get("sit"):
                    bob = math.sin(t * 2 * math.pi * 0.5 + idx) * fig_h * 0.006
                # sombra en el suelo
                if ground < H and not pose.get("lie"):
                    sw = fig_h * (0.22 + bob / fig_h * (1.0 if perf.name != "jump" else 0.35))
                    dfr.ellipse((pxx - sw, ground - fig_h * 0.025, pxx + sw, ground + fig_h * 0.03), fill=shadow_col)
                # solo se dibuja la parte del personaje que cae dentro del encuadre
                bx0, by0 = max(0, int(pxx - fig_h * 0.85)), max(0, int(ground - fig_h * (1.95 if perf.name == "jump" else 1.4)))
                bx1, by1 = min(W, int(pxx + fig_h * 0.85)), min(H, int(ground + fig_h * 0.06))
                if bx1 - bx0 < 4 or by1 - by0 < 4:
                    continue
                layer = Image.new("RGBA", ((bx1 - bx0) * SS, (by1 - by0) * SS), (0, 0, 0, 0))
                dl = ImageDraw.Draw(layer)
                face = perf.face_at(t, fdef or default_face)
                foot = ((pxx - bx0) * SS, (ground - by0) * SS)
                if cine:
                    oc = {**(outfit if idx == 0 else friend_outfit), "facing": -1 if face_flip else 1}
                    lit = light_side if idx == 0 else -light_side
                    if toon:
                        info = draw_figure_toon(dl, foot, fig_h * SS, pose, face, fi in blinks, lk, oc["cloth"], oc["pants"], lit, bob * SS, oc, canvas=layer)
                    elif oc.get("style") == "lucky":
                        info = draw_figure_lucky(dl, foot, fig_h * SS, pose, face, fi in blinks, lk, oc["cloth"], oc["pants"], lit, bob * SS, oc)
                    else:
                        info = draw_figure_cine(dl, foot, fig_h * SS, pose, face, fi in blinks, lk, oc["cloth"], oc["pants"], lit, bob * SS, oc)
                else:
                    info = draw_figure(dl, foot, fig_h * SS, pose, face, fi in blinks, lk, col, acc, bob * SS)
                layer = layer.reduce(SS)
                ox, oy = bx0, by0
                sq = perf.squash(t) if perf.name == "jump" else 1.0
                if abs(sq - 1) > 0.01:  # estirar al despegar, aplastar al caer (con el pie como ancla)
                    lw0, lh0 = layer.size
                    nw, nh = max(1, int(lw0 / math.sqrt(sq))), max(1, int(lh0 * sq))
                    layer = layer.resize((nw, nh), Image.BILINEAR)
                    ax, ay = pxx - bx0, ground - by0 + bob
                    ox = int(pxx - ax * nw / lw0)
                    oy = int(ground + bob - ay * nh / lh0)
                    info = {**info, "hand": (info["hand"][0] * nw / lw0 + (bx0 - ox) * 0 , info["hand"][1] * nh / lh0),
                            "head": (info["head"][0] * nw / lw0, info["head"][1] * nh / lh0)}
                frame.paste(layer, (ox, oy), layer)
                if idx == 0:
                    info0 = {"hand": (ox + info["hand"][0] / SS, oy + info["hand"][1] / SS),
                             "head": (ox + info["head"][0] / SS, oy + info["head"][1] / SS), "r": info["r"] / SS, "face": face}
            if info0 and actor.key_at(t) in STRIKES and t - actor.key_start(t) < 0.16:  # destello del golpe
                hx, hy = info0["hand"]
                u = (t - actor.key_start(t)) / 0.16
                R = fig_h * (0.06 + 0.1 * u)
                pts = []
                for k in range(16):
                    ang = k * math.pi / 8
                    rr = R if k % 2 == 0 else R * 0.45
                    pts.append((hx + side * R * 0.3 + math.cos(ang) * rr, hy + math.sin(ang) * rr))
                dfr.polygon(pts, fill=(255, 244, 200), outline=accent)
                for k in range(5):  # líneas de velocidad
                    yy = hy + (k - 2) * fig_h * 0.03
                    dfr.line((hx - side * fig_h * (0.12 + 0.05 * (k % 2)), yy, hx - side * fig_h * 0.32, yy), fill=(250, 250, 250), width=max(2, int(H / 400)))
            if info0:
                if held_sp is not None:
                    hs = held_sp.transpose(Image.FLIP_LEFT_RIGHT) if flip else held_sp
                    _paste_center(frame, _scale_sprite(hs, _back(t / 0.4)), info0["hand"][0] + side * hs.width * 0.15, info0["hand"][1] - hs.height * 0.45)
                fxk = EMOTION_FX.get(info0["face"]) if fx_kind else None
                if fxk == "rain" and (shot != "wide" or rain_drops):
                    fxk = None
                if fxk and not (think_bubble and fxk == "rain"):
                    draw_fx(dfr, fxk, info0["head"], min(info0["r"], H * 0.09), t, accent)
                if think_bubble:
                    kb = _back((t - 0.3) / 0.4)
                    if kb > 0.05:
                        bx, by, R = thought_bubble(dfr, info0["head"], info0["r"], side if not vertical else (1 if info0["head"][0] < W / 2 else -1), kb)
                        _paste_center(frame, _scale_sprite(bub_sp, kb * 0.9), bx, by)
                if tsp is not None and text_mode == "bubble":  # bocadillo de diálogo
                    kb = _back((t - 0.2) / 0.35)
                    s3 = _scale_sprite(tsp, kb)
                    if s3 is not None:
                        hx, hy = info0["head"]
                        bx = hx + side * (info0["r"] * 1.6 + s3.width / 2)
                        mg = W * 0.07 + s3.width / 2
                        bx = min(max(bx, mg), W - mg)
                        by = hy - info0["r"] * 2.2
                        dfr.polygon([(hx + side * info0["r"] * 0.9, hy - info0["r"] * 0.9), (bx - side * s3.width * 0.2, by + s3.height * 0.3),
                                     (bx - side * s3.width * 0.05, by + s3.height * 0.3)], fill=WHITE, outline=INK)
                        _paste_center(frame, s3, bx, by)
            if rain_drops:
                for (rx, ry, sp_) in rain_drops:
                    yy = (ry + H * 1.6 * sp_ * t) % H
                    xx = (rx - yy * 0.12) % W
                    dfr.line((xx, yy, xx - H * 0.006, yy + H * 0.035 * sp_), fill=(190, 200, 220), width=max(1, int(H / 700)))
            if rain:
                for (rx, ry, sp_, kind, ph) in rain_items:
                    yy = (ry + sp_ * t) % (H * 1.2) - H * 0.1
                    spr = cash_sp if kind else coin_sp
                    rot = spr.rotate(math.degrees(math.sin(t * 3 + ph)) * 0.4, expand=True, resample=Image.BILINEAR)
                    _paste_center(frame, rot, rx + math.sin(t * 2 + ph) * 20, yy)
            if fx_state is not None:
                frame = fx_apply(frame, fx_state, t)
            if dark_on and info0:
                frame = darkness(frame, info0["hand"], info0["head"], info0["r"], side, t, fig_h, dark_cache)
            if threat_eyes:  # los ojos brillan también a oscuras
                dfe = ImageDraw.Draw(frame, "RGBA")
                for (ex, ey, al, th) in threat_eyes:
                    col = THREAT_EYES.get(th, (255, 240, 160))
                    er = fig_h * 0.012
                    blink_ = (math.sin(t * 2.3 + ex * 0.01) > 0.97)
                    if blink_:
                        continue
                    dfe.ellipse((ex - er * 2.6, ey - er * 2.6, ex + er * 2.6, ey + er * 2.6), fill=col + (int(60 * al),))
                    dfe.ellipse((ex - er, ey - er, ex + er, ey + er), fill=col + (int(255 * al),))
            # cámara
            z = zoom0 + (zoom1 - zoom0) * _ease(t / seconds)
            ox_cam = 0.0
            if cam == "punch":
                z = 1.0 + 0.12 * _back((t - 0.25) / 0.3) if t > 0.25 else 1.0
            if cam == "pan":
                ox_cam = pan * (_ease(t / seconds) - 0.5) * W * (1 - 1 / z)
            if z > 1.001:
                cw, ch = W / z, H / z
                cx = min(max(focus[0] * 0.4 + W * 0.3 + ox_cam, cw / 2), W - cw / 2) if cam != "pan" else W / 2 + ox_cam
                cy = min(max(focus[1] * 0.3 + H * 0.35, ch / 2), H - ch / 2)
                frame = frame.resize((W, H), Image.BILINEAR, box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))
            if voice and info0:  # voz interior: palabras que aparecen una a una junto a la cabeza
                hx, hy = info0["head"]
                n = len(voice)
                step = min(0.45, max(0.2, (seconds - 0.8) / max(1, n)))
                gap = H * 0.012
                maxw = W * (0.84 if vertical else 0.5)
                rows, cur, cw_ = [], [], 0.0
                for k, v in enumerate(voice):
                    if cur and cw_ + gap + v.width > maxw:
                        rows.append((cur, cw_))
                        cur, cw_ = [], 0.0
                    cw_ += (gap if cur else 0) + v.width
                    cur.append(k)
                rows.append((cur, cw_))
                lh = max(v.height for v in voice) * 0.95
                if vertical:
                    y_top = H * 0.115
                else:
                    y_top = max(H * 0.08, hy - info0["r"] * 0.9 - lh * (len(rows) - 1) / 2)
                for ri, (idxs, rw) in enumerate(rows):
                    if vertical:
                        x0 = W / 2 - rw / 2
                    else:
                        x0 = hx + info0["r"] * 2.0 if side > 0 else hx - info0["r"] * 2.0 - rw
                        x0 = min(max(x0, W * 0.04), W * 0.96 - rw)
                    yv = y_top + ri * lh
                    for k in idxs:
                        v = voice[k]
                        a = (t - 0.3 - k * step) / 0.18
                        if a > 0:
                            sp = v if a >= 1 else _fade(v, a)
                            frame.paste(sp, (int(x0), int(yv - v.height / 2 + (1 - min(1, a)) * H * 0.012)), sp)
                        x0 += v.width + gap
            if tsp is not None and text_mode == "card":  # cartel: se escribe de izquierda a derecha y parpadea al final
                rv = min(1.0, max(0.0, (t - 0.1) / 0.55))
                if rv > 0:
                    cw_ = max(1, int(tsp.width * rv))
                    piece = tsp.crop((0, 0, cw_, tsp.height))
                    x0c = int(W / 2 - tsp.width / 2) if vertical else int(W * 0.055)
                    y0c = int(H * (0.085 if vertical else 0.07))
                    if not (0.7 < t < 0.78 or 0.86 < t < 0.9):
                        frame.paste(piece, (x0c, y0c), piece)
                    dcl = ImageDraw.Draw(frame)
                    uy = y0c + tsp.height - int(tsp.height * 0.12)
                    dcl.line((x0c + tsp.width * 0.06, uy, x0c + tsp.width * 0.06 + (tsp.width * 0.88) * rv, uy), fill=accent, width=max(3, int(H / 180)))
            elif tsp is not None and text_mode != "bubble":  # el rótulo no se mueve con la cámara
                _paste_center(frame, _scale_sprite(tsp, _back((t - 0.15) / 0.35)), *text_pos)
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        code = proc.wait()
    if code != 0:
        raise RuntimeError(f"ffmpeg falló al renderizar la escena «{spec}»")
    return out


def _chart(sp: Image.Image, up: bool, t: float, accent) -> None:
    """Dibuja la línea del gráfico creciendo (o cayendo) a medida que avanza `t` (0..1)."""
    t = _ease(t)
    if t <= 0:
        return
    d = ImageDraw.Draw(sp)
    W, H = sp.size
    pts_up = [(0.18, 0.74), (0.32, 0.62), (0.44, 0.66), (0.58, 0.48), (0.70, 0.52), (0.86, 0.24)]
    pts_down = [(0.18, 0.26), (0.32, 0.36), (0.44, 0.32), (0.58, 0.52), (0.70, 0.48), (0.86, 0.76)]
    pts = pts_up if up else pts_down
    total = len(pts) - 1
    upto = t * total
    draw = [pts[0]]
    for k in range(1, len(pts)):
        if k <= upto:
            draw.append(pts[k])
        else:
            f = upto - (k - 1)
            if f > 0:
                a, b = pts[k - 1], pts[k]
                draw.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
            break
    col = GREEN if up else RED
    _line(d, [(x * W, y * H) for x, y in draw], max(2, W * 0.05), col)


def _clock_hands(sp: Image.Image, t: float) -> None:
    d = ImageDraw.Draw(sp)
    W = sp.width
    c = W / 2
    for length, speed, wd in ((0.22, 40, 0.05), (0.32, 400, 0.035)):
        x, y = _dir(180 + t * speed)
        _line(d, [(c, c), (c + x * W * length, c + y * W * length)], max(2, W * wd))



def preview(spec: str, out: Path, size: tuple[int, int] = (1920, 1080), t: float = 1.2, accent=(255, 159, 67)) -> Path:
    """Fotograma suelto (para la vista previa de la plantilla y las miniaturas)."""
    tmp = out.with_suffix(".tmp.mp4")
    render_clip(spec, t + 0.1, tmp, size, accent=accent)
    from .media import FFMPEG
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-sseof", "-0.04", "-i", str(tmp), "-frames:v", "1", str(out)], check=True)
    tmp.unlink(missing_ok=True)
    return out

_ALIASES3 = {
    "winking emoji": "emoji wink", "wink emoji": "emoji wink", "tongue emoji": "emoji tongue", "silly emoji": "emoji tongue",
    "sleeping emoji": "emoji sleep", "sleep emoji": "emoji sleep", "zzz": "emoji sleep", "dizzy emoji": "emoji dizzy", "knocked out emoji": "emoji dizzy",
    "scared emoji": "emoji scared", "fear emoji": "emoji scared", "evil emoji": "emoji evil", "devil": "emoji evil", "demon": "emoji evil",
    "blush emoji": "emoji blush", "shy emoji": "emoji blush", "money face": "emoji money", "money emoji": "emoji money", "greedy emoji": "emoji money",
    "thinking emoji": "emoji think", "hmm emoji": "emoji think", "nerd emoji": "emoji nerd", "geek": "emoji nerd", "nerd": "emoji nerd",
    "sick emoji": "emoji sick", "nauseous emoji": "emoji sick", "zip emoji": "emoji zip", "secret": "emoji zip", "silence": "emoji zip",
    "sweat emoji": "emoji sweat", "nervous emoji": "emoji sweat", "kiss emoji": "emoji kiss", "kiss": "emoji kiss", "fist bump": "fist",
    "punch icon": "fist", "power": "fist", "applause": "clap hands", "clapping hands": "clap hands", "praise": "clap hands", "spooky": "ghost",
    "halloween": "ghost", "ai": "robot", "bot": "robot", "automation robot": "robot", "chatbot": "robot", "android": "robot",
    "mind": "brain", "intelligence": "brain", "smart": "brain", "think tank": "brain", "iq": "brain", "memory": "brain", "psychology": "brain",
    "pint": "beer", "bar": "beer", "alcohol": "beer", "pub": "beer", "drink": "beer", "drinks": "beer", "champagne": "wine", "cocktail": "wine",
    "dinner": "wine", "movie": "popcorn", "cinema": "popcorn", "snack": "popcorn", "snacks": "popcorn", "doughnut": "donut", "sugar": "donut",
    "hope rainbow": "rainbow", "pride": "rainbow", "good luck": "rainbow", "seafood": "fish", "ocean life": "fish", "fishing": "fish",
    "puppy": "dog", "pet": "dog", "pets": "dog", "doggo": "dog", "kitten": "cat", "kitty": "cat", "furniture": "chair", "seat": "chair",
    "attract": "magnet", "attraction": "magnet", "location": "pin", "address": "pin", "pinpoint": "pin", "scan": "qr code", "qr": "qr code",
    "payment code": "qr code", "barcode scan": "barcode", "product": "barcode", "sku": "barcode", "print": "printer", "printing": "printer",
    "type": "keyboard", "typing keyboard": "keyboard", "keys": "keyboard", "datacenter": "server", "hosting": "server", "database": "server",
    "backend": "server", "programming": "code", "coding": "code", "developer": "code", "software": "code", "script": "code", "glitch": "bug",
    "error": "bug", "virus": "bug", "insect": "bug", "partnership": "handshake", "agree": "handshake", "agreement made": "handshake",
    "negotiation": "handshake", "deal made": "handshake", "approved": "stamp", "approve stamp": "stamp", "official": "stamp", "bureaucracy": "stamp",
    "attach": "paperclip", "attachment": "paperclip", "post-it": "sticky note", "postit": "sticky note", "reminder note": "sticky note",
    "necktie": "tie", "formal": "tie", "business": "tie", "corporate": "tie", "clothes": "shirt", "clothing": "shirt", "t-shirt": "shirt",
    "fashion": "shirt", "sneaker": "shoe", "sneakers": "shoe", "shoes": "shoe", "footwear": "shoe", "specs": "glasses", "eyewear": "glasses",
    "reading glasses": "glasses", "poker chip": "casino chip", "chip": "casino chip", "poker": "casino chip", "slots": "slot machine",
    "slot": "slot machine", "one-armed bandit": "slot machine", "playing cards": "cards", "blackjack": "cards", "card game": "cards",
    "scratch card": "lottery ticket", "lotto": "lottery ticket", "raffle": "lottery ticket", "ticket": "lottery ticket", "space": "planet",
    "saturn": "planet", "galaxy": "planet", "universe": "planet", "future": "telescope", "vision": "telescope", "forecast": "telescope",
    "foresee": "telescope", "science": "flask", "experiment": "flask", "lab": "flask", "chemistry": "flask", "test": "flask",
    "presentation board": "whiteboard", "strategy": "whiteboard", "brainstorm": "whiteboard", "board": "whiteboard", "excel": "spreadsheet",
    "table": "spreadsheet", "sheet": "spreadsheet", "sheets": "spreadsheet", "cells": "spreadsheet", "accounting": "spreadsheet",
}
for _w, _p in _ALIASES3.items():
    if _p not in PROPS:
        raise SystemExit(f"alias {_w!r} -> {_p!r} no existe")
    if _w not in PROPS and _w not in PROP_WORDS and _w not in POSES and _w not in POSE_WORDS and _w not in FACES and _w not in FACE_WORDS and _w not in BACKGROUNDS and _w not in BG_WORDS:
        PROP_WORDS[_w] = _p
WEAK_WORDS |= {"power", "kiss", "type", "keys", "test", "table", "sheet", "sheets", "cells", "board", "bar", "drink", "drinks", "space", "future",
               "vision", "official", "business", "formal", "secret", "silence", "ticket", "chip", "script", "error", "science", "memory",
               "mind", "smart", "ai", "pride", "attract", "location", "address", "print", "product", "approved", "attach", "fashion", "pet", "pets",
               "chip", "slot", "scan", "qr", "agree", "praise", "glitch", "nerd", "bot"}


# --------------------------------------------------------------------------- suspense: personaje fijo, amenazas y oscuridad
# Personajes fijos: la misma ropa en todos los vídeos del canal (el canal lo elige con estilo.personaje).
CHARACTERS = {
    "lucky": {"style": "lucky", "kind": "hoodie", "cloth": (248, 176, 34), "pants": (44, 46, 58), "shoes": (236, 236, 240), "hat": None,
              "hat_col": (200, 90, 40), "glasses": None, "scarf": None, "stripe": (240, 200, 90), "tie": RED, "bandaid": True},
}

THREAT_WORDS = {"zombie": "zombie", "undead": "zombie", "walker": "zombie", "horde": "zombie", "infected": "zombie",
                "shadow": "shadow", "shadow figure": "shadow", "shadow man": "shadow", "silhouette": "shadow", "stranger": "shadow",
                "tall man": "shadow", "figure": "shadow", "intruder": "shadow", "watcher": "shadow",
                "creature": "creature", "monster": "creature", "beast": "creature", "thing": "creature", "mutant": "creature"}
INDOOR_BG = {"office", "home", "bank", "shop", "bedroom", "kitchen", "cafe", "library", "classroom", "garage", "trading", "airport"}
DARK_WORDS = {"dark", "darkness", "flashlight", "torch", "blackout", "lights out", "pitch black", "power out", "no light"}
THREAT_SCALE = {"zombie": 0.98, "shadow": 1.3, "creature": 0.8}
THREAT_EYES = {"zombie": (214, 255, 150), "shadow": (255, 255, 255), "creature": (255, 70, 50)}
CARD_RE = r"^(DAY|NIGHT|RULE|HOUR|WEEK|MONTH|PART|CHAPTER|MINUTE|YEAR|ROOM|FLOOR|LEVEL)\b"


def threat_sprite(kind: str, h: float, rnd: random.Random) -> tuple[Image.Image, list[tuple[float, float]]]:
    """Silueta de amenaza mirando a la izquierda. Devuelve la imagen y la posición de sus ojos (para que brillen en la oscuridad)."""
    from PIL import ImageFilter
    S = SS
    H_ = h * S
    if kind == "creature":
        w, hh = int(H_ * 1.35), int(H_ * 0.95)
    elif kind == "shadow":
        w, hh = int(H_ * 0.6), int(H_ * 1.04)
    else:
        w, hh = int(H_ * 0.95), int(H_ * 1.04)
    im = Image.new("RGBA", (w, hh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    eyes = []

    def limb(pts, wd, col):
        d.line(pts, fill=col, width=int(wd), joint="curve")
        for (x, y) in (pts[0], pts[-1]):
            d.ellipse((x - wd / 2, y - wd / 2, x + wd / 2, y + wd / 2), fill=col)

    if kind == "zombie":
        body, dark_ = (64, 82, 66), (38, 48, 40)
        L = H_
        fx_, fy = w * 0.55, hh * 0.985
        lw = L * 0.07
        hip = (fx_ + L * 0.02, fy - L * 0.42)
        limb([(fx_ - L * 0.08, fy), (fx_ - L * 0.04, fy - L * 0.2), hip], lw, dark_)
        limb([(fx_ + L * 0.13, fy), (fx_ + L * 0.1, fy - L * 0.21), hip], lw, body)
        neck = (hip[0] - L * 0.08, hip[1] - L * 0.27)
        sh = (hip[0] - L * 0.07, hip[1] - L * 0.23)
        limb([sh, (sh[0] - L * 0.2, sh[1] + L * 0.02), (sh[0] - L * 0.38, sh[1] + L * 0.04)], lw * 0.9, dark_)
        # torso con camisa rota
        tw = L * 0.11
        d.polygon([(hip[0] - tw, hip[1] + L * 0.03), (hip[0] + tw, hip[1] + L * 0.03), (sh[0] + tw * 1.05, sh[1]), (sh[0] - tw * 1.05, sh[1])],
                  fill=(92, 84, 76))
        for k in range(4):  # jirones
            xk = hip[0] - tw + k * tw * 0.66
            d.polygon([(xk, hip[1] + L * 0.03), (xk + tw * 0.33, hip[1] + L * 0.09), (xk + tw * 0.66, hip[1] + L * 0.03)], fill=(92, 84, 76))
        d.line([(sh[0] - tw * 0.3, sh[1] + L * 0.06), (sh[0] + tw * 0.2, sh[1] + L * 0.12)], fill=(60, 54, 48), width=int(L * 0.012))
        limb([sh, (sh[0] - L * 0.19, sh[1] - L * 0.02), (sh[0] - L * 0.37, sh[1] - L * 0.01)], lw * 0.9, body)
        r = L * 0.135
        hc = (neck[0] - L * 0.03, neck[1] - r * 0.85)
        d.ellipse((hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r), fill=body)
        d.chord((hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r), 200, 300, fill=dark_)  # pelo ralo
        d.line([(hc[0] - r * 0.8, hc[1] + r * 0.45), (hc[0] - r * 0.15, hc[1] + r * 0.55)], fill=(30, 30, 30), width=int(r * 0.12))
        eyes = [(hc[0] - r * 0.62, hc[1] - r * 0.05), (hc[0] - r * 0.12, hc[1] - r * 0.1)]
    elif kind == "shadow":
        col = (8, 8, 12)
        L = H_ / 1.3
        cx = w * 0.5
        fy = hh * 0.99
        lw = L * 0.06
        hip = (cx, fy - L * 0.62)
        limb([(cx - L * 0.07, fy), (cx - L * 0.05, fy - L * 0.3), hip], lw, col)
        limb([(cx + L * 0.07, fy), (cx + L * 0.05, fy - L * 0.3), hip], lw, col)
        sh = (cx - L * 0.02, hip[1] - L * 0.36)
        d.polygon([(hip[0] - L * 0.09, hip[1] + L * 0.02), (hip[0] + L * 0.09, hip[1] + L * 0.02), (sh[0] + L * 0.12, sh[1]), (sh[0] - L * 0.12, sh[1])], fill=col)
        for sg in (-1, 1):
            limb([(sh[0] + sg * L * 0.11, sh[1] + L * 0.02), (sh[0] + sg * L * 0.15, sh[1] + L * 0.32), (sh[0] + sg * L * 0.13, sh[1] + L * 0.62)], lw * 0.8, col)
        r = L * 0.12
        hc = (sh[0] - L * 0.01, sh[1] - r * 1.2)
        d.ellipse((hc[0] - r * 0.85, hc[1] - r * 1.1, hc[0] + r * 0.85, hc[1] + r), fill=col)
        im = im.filter(ImageFilter.GaussianBlur(H_ * 0.006))
        eyes = [(hc[0] - r * 0.42, hc[1] - r * 0.05), (hc[0] + r * 0.05, hc[1] - r * 0.05)]
    else:  # criatura encorvada
        col, dark_ = (40, 34, 46), (24, 20, 28)
        L = H_
        gy = hh * 0.985
        bx, by = w * 0.56, gy - L * 0.42
        for k, (lx, ln) in enumerate(((0.3, 1.0), (0.15, 0.95), (-0.18, 1.0), (-0.3, 0.95))):
            x0 = bx - lx * w * 0.9
            limb([(x0, by + L * 0.05), (x0 - L * 0.06, by + L * 0.22), (x0 - L * 0.02, gy)], L * 0.065, dark_ if k % 2 else col)
        d.ellipse((bx - w * 0.36, by - L * 0.2, bx + w * 0.34, by + L * 0.17), fill=col)
        for k in range(6):  # púas del lomo
            ax = bx - w * 0.28 + k * w * 0.1
            ay = by - L * 0.17 + abs(k - 2.5) * L * 0.02
            d.polygon([(ax - L * 0.035, ay + L * 0.03), (ax + L * 0.035, ay + L * 0.03), (ax + L * 0.01, ay - L * 0.11)], fill=dark_)
        hc = (bx - w * 0.38, by + L * 0.02)
        r = L * 0.13
        d.ellipse((hc[0] - r * 1.1, hc[1] - r * 0.8, hc[0] + r * 1.0, hc[1] + r * 0.8), fill=col)
        d.polygon([(hc[0] - r * 1.05, hc[1] + r * 0.1), (hc[0] - r * 0.1, hc[1] + r * 0.25), (hc[0] - r * 0.95, hc[1] + r * 0.62)], fill=(20, 16, 22))
        for k in range(3):  # dientes
            tx = hc[0] - r * (0.9 - k * 0.25)
            d.polygon([(tx, hc[1] + r * 0.15), (tx + r * 0.1, hc[1] + r * 0.15), (tx + r * 0.05, hc[1] + r * 0.35)], fill=(230, 226, 210))
        eyes = [(hc[0] - r * 0.55, hc[1] - r * 0.3), (hc[0] - r * 0.1, hc[1] - r * 0.35)]
    im = im.resize((max(1, w // S), max(1, hh // S)), Image.LANCZOS)
    return im, [(ex / S, ey / S) for ex, ey in eyes]


def threat_motion(sp: Image.Image, kind: str, t: float, ph: float, side: int, fig_h: float):
    """Movimiento propio de cada amenaza: el zombi se tambalea, la sombra aparece despacio, la criatura respira."""
    dx = -side * fig_h * 0.05 * t  # se acerca al personaje
    dy, alpha = 0.0, 1.0
    out = sp
    if kind == "zombie":
        out = sp.rotate(math.sin(t * 2.2 + ph) * 3.5, resample=Image.BILINEAR, center=(sp.width / 2, sp.height))
        dy = -abs(math.sin(t * 2.2 + ph)) * fig_h * 0.012
    elif kind == "shadow":
        alpha = min(1.0, max(0.0, t / 1.4))
        if alpha < 0.03:
            return None, 0, 0, 0
        dx = -side * fig_h * 0.02 * t + math.sin(t * 0.9 + ph) * fig_h * 0.01
        if alpha < 1:
            out = sp.copy()
            out.putalpha(out.getchannel("A").point(lambda v: int(v * alpha)))
    elif kind == "creature":
        k = 1 + 0.035 * math.sin(t * 3.1 + ph)
        out = sp.resize((sp.width, max(1, int(sp.height * k))), Image.BILINEAR)
    return out, dx, dy, alpha


def darkness(frame: Image.Image, hand, head, r: float, side: int, t: float, fig_h: float, cache: dict) -> Image.Image:
    """Escena a oscuras: un cono de linterna desde la mano del personaje y un halo tenue sobre él; el resto, casi negro."""
    import numpy as np
    W, H = frame.size
    q = 4
    if "grid" not in cache:
        yy, xx = np.mgrid[0:H // q, 0:W // q].astype(np.float32)
        cache["grid"] = (xx * q, yy * q)
    xx, yy = cache["grid"]
    hx, hy = hand
    dxv, dyv = side * 0.985, 0.17
    # linterna en la mano
    dfl = ImageDraw.Draw(frame)
    ln, wd = fig_h * 0.1, fig_h * 0.035
    ex, ey = hx + dxv * ln, hy + dyv * ln
    dfl.line((hx, hy, ex, ey), fill=(70, 72, 80), width=max(3, int(wd)))
    px, py = xx - hx, yy - hy
    dist = np.sqrt(px * px + py * py) + 1e-3
    cosang = (px * dxv + py * dyv) / dist
    c0 = math.cos(math.radians(23))
    cone = np.clip((cosang - c0) / (1 - c0), 0, 1) ** 0.7 * np.exp(-dist / (W * 0.8))
    flick = 0.88 + 0.12 * math.sin(t * 37.0) * math.sin(t * 11.3)
    gx, gy = head
    glow = np.exp(-(((xx - gx) ** 2 + (yy - gy - fig_h * 0.3) ** 2) / (fig_h * 0.6) ** 2))
    light = np.clip(0.1 + cone * 1.7 * flick + glow * 0.4, 0, 1.2)
    lm = Image.fromarray((light / 1.2 * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)
    a = np.asarray(frame).astype(np.float32)
    lv = np.asarray(lm).astype(np.float32)[..., None] * (1.2 / 255.0)
    a = a * lv + np.array([3, 6, 14], np.float32) * np.clip(1 - lv, 0, 1)
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d2 = ImageDraw.Draw(out, "RGBA")
    d2.ellipse((ex - wd * 1.6, ey - wd * 1.6, ex + wd * 1.6, ey + wd * 1.6), fill=(255, 244, 200, 90))
    d2.ellipse((ex - wd * 0.6, ey - wd * 0.6, ex + wd * 0.6, ey + wd * 0.6), fill=(255, 250, 225, 255))
    return out


# --------------------------------------------------------------------------- suspense, segunda tanda: fondos, objetos y amenazas
FREE_LEGS = {"walk", "run", "jump", "kick", "dance", "stumble", "balance", "sneak", "push", "pull", "throw", "carry"}

SUSPENSE_BG = {"hallway", "forest", "mall", "ship", "basement", "cabin"}
BACKGROUNDS |= SUSPENSE_BG
EXTRA_BG |= SUSPENSE_BG
BG_WORDS.pop("mall", None)  # ahora «mall» es un fondo propio
BG_MOOD.update({"hallway": ["cool", "night", "dread"], "forest": ["night", "dread", "dusk"], "mall": ["cool", "night", "warm"],
                "ship": ["dusk", "night", "cool"], "basement": ["warm", "dread", "night"], "cabin": ["warm", "night", "dusk"]})
INDOOR_BG |= {"hallway", "mall", "basement", "cabin"}


def _bg_suspense(name, d, WS, HS, g, s, w, line_col, rnd, accent):
    """Fondos de suspense: pasillo, bosque, centro comercial, cubierta de barco, sótano y cabaña. Devuelve (suelo, post)."""
    I = int
    floor, post = (200, 200, 200), None
    if name == "hallway":  # pasillo en perspectiva con puertas numeradas
        wall = rnd.choice([(196, 206, 186), (214, 204, 182), (180, 196, 204), (206, 190, 190)])
        cx = WS * rnd.uniform(0.42, 0.58)
        vy = g - 330 * s
        bw, bh = 300 * s, 420 * s
        bx0, by0, bx1, by1 = cx - bw / 2, vy - bh * 0.62, cx + bw / 2, vy + bh * 0.38
        d.rectangle((0, 0, WS, g), fill=_shade(wall, 0.9))
        d.polygon([(0, 0), (bx0, by0), (bx0, by1), (0, g)], fill=wall)                       # pared izquierda
        d.polygon([(WS, 0), (bx1, by0), (bx1, by1), (WS, g)], fill=_shade(wall, 0.8))         # pared derecha
        d.polygon([(0, 0), (WS, 0), (bx1, by0), (bx0, by0)], fill=_shade(wall, 1.12))         # techo
        d.rectangle((bx0, by0, bx1, by1), fill=_shade(wall, 0.7), outline=line_col, width=w)  # fondo
        d.rectangle((cx - 50 * s, by1 - 190 * s, cx + 50 * s, by1), fill=(60, 52, 48), outline=line_col, width=w)
        for k in range(4):  # luces del techo
            u_ = (k + 0.5) / 4.5
            ly = by0 * u_
            lx0, lx1 = bx0 * u_ + 0 * (1 - u_) + WS * 0.32 * (1 - u_), bx1 * u_ + WS * 0.68 * (1 - u_)
            d.rectangle((lx0, ly + 6 * s, lx1, ly + 6 * s + 18 * s * (1 - u_ * 0.7)), fill=(250, 248, 230))
        for side in (0, 1):  # puertas en las paredes laterales
            for k in range(2):
                u0, u1 = 0.18 + k * 0.38, 0.32 + k * 0.38
                def at(u, yy):
                    x = (bx0 * u) if side == 0 else (WS - (WS - bx1) * u)
                    top = by0 * u
                    bot = g + (by1 - g) * u
                    return (x, top + (bot - top) * yy)
                pts = [at(u0, 0.38), at(u1, 0.38), at(u1, 1.0), at(u0, 1.0)]
                col = rnd.choice([(120, 84, 60), (90, 96, 120), (150, 70, 60), (70, 90, 80)])
                d.polygon(pts, fill=col, outline=line_col)
                kn = at(u0 + (u1 - u0) * (0.8 if side == 0 else 0.2), 0.7)
                d.ellipse((kn[0] - 7 * s, kn[1] - 7 * s, kn[0] + 7 * s, kn[1] + 7 * s), fill=GOLD)
                pl = at(u0 + (u1 - u0) * 0.5, 0.48)
                d.rectangle((pl[0] - 16 * s, pl[1] - 9 * s, pl[0] + 16 * s, pl[1] + 9 * s), fill=(236, 232, 214))
        sx = WS * rnd.choice([0.12, 0.86])  # cartel de salida
        d.rectangle((sx - 60 * s, 60 * s, sx + 60 * s, 110 * s), fill=(40, 150, 80), outline=line_col, width=w)
        d.rectangle((sx - 40 * s, 80 * s, sx + 10 * s, 90 * s), fill=WHITE)  # flecha de salida (sin texto: el fondo se refleja al desplazarse)
        d.polygon([(sx + 10 * s, 70 * s), (sx + 40 * s, 85 * s), (sx + 10 * s, 100 * s)], fill=WHITE)
        floor = rnd.choice([(150, 150, 140), (120, 110, 100), (170, 166, 150)])
    elif name == "forest":  # bosque por capas con niebla
        _sky(d, WS, 0, g, (70, 90, 110), (150, 170, 170))
        for layer, (col, n, wmin, wmax) in enumerate((((120, 140, 140), 14, 30, 50), ((80, 100, 96), 10, 50, 80), ((44, 58, 52), 7, 80, 130))):
            for _ in range(n):
                tx = WS * rnd.uniform(-0.05, 1.05)
                tw = rnd.uniform(wmin, wmax) * s
                d.rectangle((tx - tw / 2, 0, tx + tw / 2, g + 20 * s * layer), fill=col)
                for _b in range(2):  # ramas
                    by = rnd.uniform(0.1, 0.5) * g
                    sd = rnd.choice([-1, 1])
                    d.line((tx, by + 60 * s, tx + sd * tw * 2.2, by), fill=col, width=max(2, I(tw * 0.25)))
            if layer == 0:
                d.rectangle((0, g - 260 * s, WS, g), fill=(150, 168, 166))  # niebla
        floor = (54, 76, 52)
        def _post():
            for _ in range(30):  # hierba y hojas
                fx = WS * rnd.random()
                d.line((fx, g, fx + rnd.uniform(-10, 10) * s, g - rnd.uniform(18, 40) * s), fill=(80, 110, 66), width=max(2, I(5 * s)))
        d.rectangle((0, g, WS, HS), fill=floor)
        post = _post
    elif name == "mall":  # pasillo de centro comercial con escaparates y persianas
        d.rectangle((0, 0, WS, g), fill=(214, 212, 206))
        d.rectangle((0, 0, WS, 120 * s), fill=(236, 236, 232))
        for k in range(0, I(WS), I(260 * s)):  # luces de techo
            d.ellipse((k + 100 * s, 40 * s, k + 160 * s, 70 * s), fill=(255, 250, 225))
        d.rectangle((0, g - 760 * s, WS, g - 730 * s), fill=(150, 150, 156))  # piso de arriba
        d.rectangle((0, g - 730 * s, WS, g - 700 * s), fill=(200, 210, 220))
        for k in range(0, I(WS), I(90 * s)):
            d.line((k, g - 730 * s, k, g - 700 * s), fill=(150, 150, 156), width=max(1, w // 2))
        x = rnd.uniform(-120, 0) * s
        signs = [(214, 90, 70), (70, 120, 200), (240, 190, 60), (90, 160, 110), (160, 90, 170), (60, 170, 180)]
        while x < WS:
            sw = rnd.uniform(380, 520) * s
            sc_ = rnd.choice(signs)
            d.rectangle((x + 20 * s, g - 640 * s, x + sw - 20 * s, g - 560 * s), fill=sc_, outline=line_col, width=w)
            for t_ in range(3):  # letras del cartel (rayas, sin marcas reales)
                d.rectangle((x + sw * (0.25 + t_ * 0.18), g - 612 * s, x + sw * (0.37 + t_ * 0.18), g - 588 * s), fill=WHITE)
            d.rectangle((x + 20 * s, g - 540 * s, x + sw - 20 * s, g), fill=(170, 200, 214), outline=line_col, width=w)
            shut = rnd.choice([0.0, 0.35, 0.7, 1.0])
            if shut:
                sh_y = g - 540 * s + 540 * s * shut
                d.rectangle((x + 20 * s, g - 540 * s, x + sw - 20 * s, sh_y), fill=(150, 152, 158))
                for yy in range(I(g - 540 * s), I(sh_y), I(22 * s)):
                    d.line((x + 20 * s, yy, x + sw - 20 * s, yy), fill=(120, 122, 130), width=max(1, w // 2))
            if shut < 1:
                for _ in range(3):  # cosas en el escaparate
                    mx = x + rnd.uniform(0.2, 0.8) * sw
                    d.rectangle((mx - 26 * s, g - 150 * s, mx + 26 * s, g - 20 * s), fill=rnd.choice(signs))
            x += sw
        px_ = WS * rnd.uniform(0.1, 0.9)  # macetero
        d.rectangle((px_ - 70 * s, g - 120 * s, px_ + 70 * s, g), fill=(150, 120, 90), outline=line_col, width=w)
        d.ellipse((px_ - 110 * s, g - 330 * s, px_ + 110 * s, g - 100 * s), fill=(80, 140, 90), outline=line_col, width=w)
        floor = (226, 222, 214)
    elif name == "ship":  # cubierta de un barco con barandilla y mar
        _sky(d, WS, 0, g - 300 * s, (80, 120, 170), (200, 214, 226))
        d.rectangle((0, g - 300 * s, WS, g - 120 * s), fill=(40, 90, 130))
        for _ in range(16):  # olas
            wx, wy = WS * rnd.random(), g - rnd.uniform(140, 290) * s
            d.arc((wx, wy, wx + 60 * s, wy + 20 * s), 200, 340, fill=(150, 190, 214), width=max(2, I(4 * s)))
        fx = WS * rnd.choice([0.2, 0.75])  # chimenea
        d.polygon([(fx - 90 * s, g - 120 * s), (fx + 90 * s, g - 120 * s), (fx + 70 * s, g - 760 * s), (fx - 70 * s, g - 760 * s)], fill=(236, 236, 232), outline=line_col)
        d.polygon([(fx - 72 * s, g - 760 * s), (fx + 72 * s, g - 760 * s), (fx + 74 * s, g - 680 * s), (fx - 74 * s, g - 680 * s)], fill=(200, 60, 50))
        d.rectangle((0, g - 160 * s, WS, g - 150 * s), fill=(236, 236, 232))  # barandilla
        d.rectangle((0, g - 80 * s, WS, g - 72 * s), fill=(236, 236, 232))
        for k in range(0, I(WS), I(120 * s)):
            d.rectangle((k, g - 160 * s, k + 10 * s, g), fill=(236, 236, 232))
        rx = WS * rnd.uniform(0.4, 0.6)  # salvavidas
        d.ellipse((rx - 50 * s, g - 175 * s, rx + 50 * s, g - 75 * s), fill=(240, 120, 60), outline=line_col, width=w)
        d.ellipse((rx - 24 * s, g - 149 * s, rx + 24 * s, g - 101 * s), fill=(40, 90, 130))
        floor = (176, 130, 90)
        def _post():
            for k in range(0, I(WS), I(110 * s)):  # tablas de la cubierta
                d.line((k, g, k - 60 * s, HS), fill=(150, 108, 74), width=max(1, w // 2))
        post = _post
    elif name == "basement":  # sótano: ladrillo, tuberías, bombilla y escalera
        brick = rnd.choice([(150, 90, 70), (120, 110, 100), (140, 120, 96)])
        d.rectangle((0, 0, WS, g), fill=brick)
        bh_, bw_ = 46 * s, 120 * s
        for r_, yy in enumerate(range(0, I(g), I(bh_))):
            off = (bw_ / 2) * (r_ % 2)
            d.line((0, yy, WS, yy), fill=_shade(brick, 0.7), width=max(1, I(4 * s)))
            for xx in range(I(-off), I(WS), I(bw_)):
                d.line((xx, yy, xx, yy + bh_), fill=_shade(brick, 0.7), width=max(1, I(4 * s)))
        for k, yy in enumerate((70 * s, 120 * s)):  # tuberías
            d.rectangle((0, yy, WS, yy + 30 * s), fill=(120, 124, 130) if k else (170, 110, 70), outline=line_col)
        bx = WS * rnd.uniform(0.35, 0.65)  # bombilla
        d.line((bx, 150 * s, bx, 320 * s), fill=(30, 30, 30), width=max(2, I(4 * s)))
        d.ellipse((bx - 26 * s, 316 * s, bx + 26 * s, 372 * s), fill=(255, 236, 160), outline=line_col)
        sx = WS * rnd.choice([0.08, 0.72])  # caldera
        d.rounded_rectangle((sx, g - 520 * s, sx + 220 * s, g), radius=I(40 * s), fill=(190, 194, 200), outline=line_col, width=w)
        d.ellipse((sx + 80 * s, g - 360 * s, sx + 140 * s, g - 300 * s), fill=(250, 140, 60), outline=line_col)
        tx = WS * (0.86 if sx < WS / 2 else 0.04)  # escalera
        for k in range(7):
            d.rectangle((tx + k * 0 * s, g - (k + 1) * 80 * s, tx + 260 * s - k * 30 * s, g - k * 80 * s), fill=(130, 100, 70), outline=line_col, width=max(1, w // 2))
        floor = (110, 108, 104)
    elif name == "cabin":  # cabaña de troncos con ventana y estufa
        wood = rnd.choice([(150, 100, 60), (130, 86, 54), (170, 120, 76)])
        d.rectangle((0, 0, WS, g), fill=wood)
        for yy in range(0, I(g), I(70 * s)):
            d.rounded_rectangle((-20 * s, yy, WS + 20 * s, yy + 66 * s), radius=I(30 * s), fill=wood, outline=_shade(wood, 0.65), width=max(2, I(4 * s)))
        wx = WS * rnd.uniform(0.35, 0.6)
        d.rectangle((wx, g - 640 * s, wx + 300 * s, g - 340 * s), fill=(30, 40, 80), outline=(90, 60, 40), width=I(14 * s))
        d.line((wx + 150 * s, g - 640 * s, wx + 150 * s, g - 340 * s), fill=(90, 60, 40), width=I(10 * s))
        d.ellipse((wx + 200 * s, g - 600 * s, wx + 250 * s, g - 550 * s), fill=(250, 240, 210))
        sx = WS * rnd.choice([0.08, 0.76])
        d.rectangle((sx + 60 * s, 0, sx + 100 * s, g - 380 * s), fill=(40, 40, 44))
        d.rounded_rectangle((sx, g - 380 * s, sx + 160 * s, g), radius=I(20 * s), fill=(44, 44, 50), outline=line_col, width=w)
        d.rectangle((sx + 30 * s, g - 260 * s, sx + 130 * s, g - 150 * s), fill=(250, 150, 60))
        floor = _shade(wood, 0.8)
    return floor, post


# objetos de supervivencia y suspense
EXTRA_PROPS3 = ["flashlight", "lantern", "walkie talkie", "radio", "crowbar", "rope", "first aid", "water bottle", "canned food",
                "gas mask", "fuse box", "cctv", "rules note", "matches", "life ring", "keycard", "fire extinguisher", "lighter", "generator"]
PROPS.extend(EXTRA_PROPS3)
for _w, _p in {"walkie": "walkie talkie", "walkie-talkie": "walkie talkie", "medkit": "first aid", "first aid kit": "first aid",
               "bandages": "first aid", "water": "water bottle", "bottle": "water bottle", "can": "canned food", "beans": "canned food",
               "tin can": "canned food", "mask": "gas mask", "fuse": "fuse box", "breaker": "fuse box", "power box": "fuse box",
               "security camera": "cctv", "surveillance": "cctv", "rules": "rules note", "list of rules": "rules note",
               "match": "matches", "lifebuoy": "life ring", "life buoy": "life ring", "key card": "keycard", "badge": "keycard",
               "extinguisher": "fire extinguisher", "lamp": "lantern", "oil lamp": "lantern", "torch": "flashlight", "crow bar": "crowbar"}.items():
    PROP_WORDS.setdefault(_w, _p)
PROP_WORDS["first aid"] = "first aid"


def _extra_prop3(name: str, d: ImageDraw.ImageDraw, u: float, w: int, accent) -> None:
    B = lambda x0, y0, x1, y1: (x0 * u, y0 * u, x1 * u, y1 * u)
    P = lambda pts: [(a * u, b * u) for a, b in pts]

    def R(x0, y0, x1, y1, f, r=5):
        d.rounded_rectangle(B(x0, y0, x1, y1), radius=r * u, fill=f, outline=INK, width=w)

    def E(x0, y0, x1, y1, f):
        d.ellipse(B(x0, y0, x1, y1), fill=f, outline=INK, width=w)

    def G(pts, f):
        p = P(pts)
        d.polygon(p, fill=f)
        d.line(p + [p[0]], fill=INK, width=w, joint="curve")

    def L(pts, c=INK, wd=3.2):
        d.line(P(pts), fill=c, width=int(wd * u), joint="curve")

    def T(s_, x, y, size, c=INK):
        d.text((x * u, y * u), s_, font=_font(int(size * u)), fill=c, anchor="mm")

    if name == "flashlight":
        G([(60, 30), (90, 18), (90, 62), (60, 50)], (255, 244, 190))
        R(14, 32, 64, 48, (70, 74, 86), 6)
        R(54, 28, 68, 52, (110, 114, 126), 4)
        R(28, 36, 38, 44, accent, 2)
    elif name == "lantern":
        L([(38, 18), (50, 8), (62, 18)])
        R(30, 18, 70, 28, (60, 60, 66), 3)
        R(34, 28, 66, 78, (255, 214, 120), 6)
        E(42, 40, 58, 66, (255, 170, 60))
        R(28, 78, 72, 88, (60, 60, 66), 3)
    elif name == "walkie talkie":
        L([(62, 30), (66, 6)], INK, 5)
        R(30, 26, 70, 92, (50, 54, 62), 8)
        R(37, 34, 63, 56, (140, 200, 170), 3)
        for yy in (64, 72, 80):
            L([(40, yy), (60, yy)], (120, 124, 136), 3)
        E(56, 20, 64, 28, (220, 60, 50))
    elif name == "radio":
        L([(28, 30), (16, 8)], INK, 4)
        R(10, 30, 90, 82, (170, 110, 70), 8)
        E(18, 40, 50, 72, (60, 50, 44))
        R(56, 40, 82, 54, (240, 220, 160), 3)
        E(60, 60, 70, 70, (230, 230, 230))
        E(72, 60, 82, 70, (230, 230, 230))
    elif name == "crowbar":
        L([(22, 86), (70, 20)], (80, 84, 96), 9)
        L([(70, 20), (78, 12), (88, 16)], (80, 84, 96), 9)
        L([(22, 86), (14, 90), (12, 82)], (80, 84, 96), 9)
        L([(30, 76), (60, 34)], (200, 60, 50), 9)
    elif name == "rope":
        for k in range(4):
            d.ellipse(B(20 + k * 3, 24 + k * 4, 80 - k * 3, 84 - k * 4), outline=(190, 150, 90), width=int(7 * u))
        L([(74, 70), (88, 92)], (190, 150, 90), 7)
    elif name == "first aid":
        R(12, 26, 88, 86, WHITE, 8)
        R(38, 14, 62, 28, (200, 60, 50), 4)
        R(42, 38, 58, 76, (220, 50, 50), 2)
        R(31, 49, 69, 65, (220, 50, 50), 2)
    elif name == "water bottle":
        R(40, 6, 60, 18, (60, 120, 200), 3)
        G([(36, 22), (64, 22), (70, 34), (70, 92), (30, 92), (30, 34)], (170, 215, 245))
        d.rectangle(B(32, 50, 68, 72), fill=(60, 120, 200))
    elif name == "canned food":
        R(24, 20, 76, 88, (190, 196, 204), 6)
        d.rectangle(B(26, 36, 74, 72), fill=accent)
        T("BEANS", 50, 54, 11)
        E(24, 14, 76, 28, (210, 214, 220))
    elif name == "gas mask":
        E(18, 18, 82, 80, (70, 76, 70))
        E(26, 30, 46, 50, (170, 210, 220))
        E(54, 30, 74, 50, (170, 210, 220))
        E(36, 60, 64, 90, (50, 54, 50))
        for xx in (42, 50, 58):
            L([(xx, 66), (xx, 84)], (30, 30, 30), 2.5)
    elif name == "fuse box":
        R(18, 10, 82, 90, (150, 154, 162), 4)
        for row in range(3):
            for col in range(3):
                x0, y0 = 26 + col * 18, 20 + row * 22
                R(x0, y0, x0 + 12, y0 + 16, (40, 40, 44), 2)
                d.rectangle(B(x0 + 3, y0 + (2 if (row + col) % 2 else 9), x0 + 9, y0 + (7 if (row + col) % 2 else 14)), fill=WHITE)
        G([(56, 70), (48, 82), (54, 82), (46, 94), (62, 78), (55, 78), (62, 70)], GOLD)
    elif name == "cctv":
        L([(14, 20), (14, 50), (34, 50)], (90, 94, 104), 5)
        G([(30, 34), (78, 24), (88, 46), (40, 58)], (230, 232, 236))
        E(74, 30, 90, 46, (40, 40, 44))
        E(40, 40, 48, 48, (230, 50, 50))
    elif name == "rules note":
        G([(18, 8), (76, 8), (86, 18), (86, 92), (18, 92)], (250, 244, 220))
        T("RULES", 52, 20, 13, (200, 50, 50))
        for k in range(6):
            L([(28, 34 + k * 9), (28 + (8 if k % 2 else 0) + 48 - (k * 3) % 14, 34 + k * 9)], (90, 90, 96), 2.5)
            d.text((24 * u, (34 + k * 9) * u), str(k + 1), font=_font(int(7 * u)), fill=INK, anchor="mm")
    elif name == "matches":
        R(14, 40, 86, 86, (220, 70, 50), 4)
        d.rectangle(B(20, 46, 80, 58), fill=(240, 210, 120))
        for k in range(3):
            L([(36 + k * 12, 40), (40 + k * 14, 12)], (220, 190, 140), 4)
            E(37 + k * 14, 6, 45 + k * 14, 16, (200, 60, 50))
    elif name == "life ring":
        E(10, 10, 90, 90, (240, 120, 60))
        for a in (0, 90, 180, 270):
            d.pieslice(B(10, 10, 90, 90), a + 30, a + 60, fill=WHITE)
        d.ellipse(B(10, 10, 90, 90), outline=INK, width=w)
        E(32, 32, 68, 68, (0, 0, 0, 0))
        d.ellipse(B(32, 32, 68, 68), fill=(0, 0, 0, 0))
    elif name == "keycard":
        R(14, 26, 86, 76, WHITE, 6)
        d.rectangle(B(14, 26, 86, 40), fill=accent)
        E(22, 46, 42, 66, (200, 210, 230))
        L([(50, 52), (78, 52)], (90, 90, 96), 3)
        L([(50, 62), (70, 62)], (90, 90, 96), 3)
    elif name == "fire extinguisher":
        R(32, 26, 68, 92, (220, 50, 50), 12)
        R(42, 14, 58, 26, (40, 40, 44), 3)
        L([(58, 18), (80, 14), (84, 40)], INK, 5)
        d.rectangle(B(36, 50, 64, 66), fill=WHITE)
    elif name == "lighter":
        R(30, 40, 70, 92, accent, 6)
        R(30, 28, 70, 42, (180, 184, 192), 3)
        G([(50, 4), (60, 22), (50, 28), (40, 22)], (255, 170, 60))
    elif name == "generator":
        R(10, 34, 90, 84, (240, 190, 60), 6)
        d.rectangle(B(18, 44, 52, 74), fill=(60, 60, 66))
        E(60, 46, 80, 66, (90, 94, 104))
        L([(16, 34), (16, 22), (84, 22), (84, 34)], INK, 5)


# amenazas nuevas
THREAT_WORDS.update({"ghost": "ghost", "phantom": "ghost", "spirit": "ghost", "apparition": "ghost", "spider": "spider",
                     "giant spider": "spider", "crawler": "spider", "glowing eyes": "eyes", "eyes in the dark": "eyes",
                     "something watching": "eyes", "red eyes": "eyes"})
THREAT_SCALE.update({"ghost": 1.0, "spider": 0.62, "eyes": 1.0})
THREAT_EYES.update({"ghost": (190, 225, 255), "spider": (255, 60, 50), "eyes": (255, 226, 110)})
_threat_sprite_base, _threat_motion_base = threat_sprite, threat_motion


def threat_sprite(kind: str, h: float, rnd: random.Random):
    if kind not in ("ghost", "spider", "eyes"):
        return _threat_sprite_base(kind, h, rnd)
    S = SS
    H_ = h * S
    if kind == "eyes":  # solo ojos en la oscuridad, a distintas alturas
        w, hh = int(H_ * 0.7), int(H_)
        im = Image.new("RGBA", (w, hh), (0, 0, 0, 0))
        eyes = []
        for k in range(rnd.randint(2, 4)):
            ex, ey = rnd.uniform(0.15, 0.85) * w, rnd.uniform(0.25, 0.8) * hh
            gap = H_ * rnd.uniform(0.035, 0.05)
            eyes += [(ex - gap, ey), (ex + gap, ey)]
        return im.resize((max(1, w // S), max(1, hh // S))), [(x / S, y / S) for x, y in eyes]
    if kind == "ghost":
        w, hh = int(H_ * 0.62), int(H_ * 1.02)
        im = Image.new("RGBA", (w, hh), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        top, bot = hh * 0.05, hh * 0.82
        pts = [(w * 0.1, bot)]
        for k in range(7):
            pts.append((w * (0.1 + 0.8 * (k + 0.5) / 7), bot + (hh * 0.06 if k % 2 == 0 else 0)))
        pts += [(w * 0.9, bot), (w * 0.9, hh * 0.35)]
        d.pieslice((w * 0.1, top, w * 0.9, top + w * 0.8), 180, 360, fill=(228, 236, 248, 210))
        d.polygon([(w * 0.1, top + w * 0.4), (w * 0.9, top + w * 0.4)] + pts[::-1], fill=(228, 236, 248, 210))
        r = w * 0.07
        eyes = [(w * 0.38, top + w * 0.34), (w * 0.6, top + w * 0.34)]
        for ex, ey in eyes:
            d.ellipse((ex - r, ey - r * 1.4, ex + r, ey + r * 1.4), fill=(30, 34, 50, 255))
        d.ellipse((w * 0.44, top + w * 0.5, w * 0.56, top + w * 0.66), fill=(30, 34, 50, 255))
        return im.resize((max(1, w // S), max(1, hh // S)), Image.LANCZOS), [(x / S, y / S) for x, y in eyes]
    # araña gigante
    w, hh = int(H_ * 1.5), int(H_ * 1.0)
    im = Image.new("RGBA", (w, hh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = (30, 26, 34)
    bx, by = w * 0.55, hh * 0.45
    for sg in (-1, 1):
        for k in range(4):
            a0 = bx + sg * w * 0.08
            kx = bx + sg * w * (0.22 + k * 0.05)
            ky = by - hh * (0.3 - k * 0.08)
            fx_ = bx + sg * w * (0.3 + k * 0.05)
            d.line([(a0, by), (kx, ky), (fx_, hh * 0.98)], fill=col, width=int(H_ * 0.035), joint="curve")
    d.ellipse((bx - w * 0.07, by - hh * 0.2, bx + w * 0.28, by + hh * 0.18), fill=col)
    d.ellipse((bx - w * 0.2, by - hh * 0.12, bx + w * 0.02, by + hh * 0.1), fill=(44, 38, 50))
    eyes = [(bx - w * 0.16, by - hh * 0.04), (bx - w * 0.11, by - hh * 0.06), (bx - w * 0.13, by + hh * 0.01)]
    return im.resize((max(1, w // S), max(1, hh // S)), Image.LANCZOS), [(x / S, y / S) for x, y in eyes]


def threat_motion(sp: Image.Image, kind: str, t: float, ph: float, side: int, fig_h: float):
    if kind == "ghost":
        alpha = 0.55 + 0.35 * (0.5 + 0.5 * math.sin(t * 1.7 + ph))
        out = sp.copy()
        out.putalpha(out.getchannel("A").point(lambda v: int(v * alpha)))
        return out, -side * fig_h * 0.04 * t, -fig_h * (0.12 + 0.03 * math.sin(t * 2 + ph)), alpha
    if kind == "eyes":
        return sp, 0.0, 0.0, min(1.0, t / 0.6)
    if kind == "spider":
        return sp, -side * fig_h * 0.09 * t, -abs(math.sin(t * 9 + ph)) * fig_h * 0.008, 1.0
    return _threat_motion_base(sp, kind, t, ph, side, fig_h)


# --------------------------------------------------------------------------- Lucky: dibujo de dibujos animados igual que el logo
LK_INK = (12, 12, 14)
LK_WHITE = (250, 250, 246)
F_CLOSED = {"laugh", "laughcry", "content", "dreamy"}
F_BIG = {"shocked", "terrified", "scared", "starstruck", "awe", "yelling"}
F_UPBROW = {"sad", "cry", "sob", "worried", "nervousgrin", "puppy", "hopeful", "sigh", "shy", "nervous", "terrified", "scared"}
F_DOWNBROW = {"angry", "rage", "grumpy", "snarl", "yelling", "determined", "evil", "greedy"}
F_LIDS = {"sleepy", "bored", "lazy", "lifeless", "skeptical", "sideeye", "smirk", "sly", "smug", "eyeroll", "cool"}
M_GRIN = {"nervousgrin", "grin", "cheeky", "crazy", "evil", "greedy", "determined"}
M_SMILE = {"happy", "content", "hopeful", "dreamy", "starstruck", "lovestruck", "wink", "blush", "proud", "cool"}
M_LAUGH = {"laugh", "laughcry", "tongue"}
M_OPEN = {"shocked", "terrified", "scared", "awe", "yelling"}
M_FROWN = {"sad", "cry", "sob", "grumpy", "pout", "disgusted", "puppy"}
M_WAVY = {"worried", "nervous", "dizzy", "sick", "sigh"}
M_CLENCH = {"angry", "rage", "snarl"}
M_SMIRK = {"smirk", "sly", "smug", "sideeye", "skeptical", "eyeroll", "whistle"}


def _lucky_face(d, hc, r, face, blink, look, f):
    """Cara del logo: ojos grandes blancos con pupila negra, cejas blancas y boca blanca."""
    face = face or "neutral"
    W_ = LK_WHITE
    lw = max(2, int(r * 0.07))
    gx = hc[0] + look * r * 0.18 + f * r * 0.06
    ey = hc[1] - r * 0.02
    big = 1.14 if face in F_BIG else 1.0
    erx, ery = r * 0.225 * big, r * 0.33 * big
    eyes = [(gx - r * 0.34, ey), (gx + r * 0.34, ey)]
    for k, (ex, eyy) in enumerate(eyes):
        if blink or (face == "wink" and k == 1):
            d.line((ex - erx, eyy, ex + erx, eyy), fill=W_, width=lw)
            continue
        if face in F_CLOSED or face == "happy" and False:
            d.arc((ex - erx, eyy - ery * 0.6, ex + erx, eyy + ery * 0.9), 200, 340, fill=W_, width=int(lw * 1.3))
            continue
        if face == "dizzy":
            for q in range(3):
                rr = erx * (1 - q * 0.3)
                d.arc((ex - rr, eyy - rr, ex + rr, eyy + rr), q * 60, q * 60 + 250, fill=W_, width=max(1, lw // 1))
            continue
        d.ellipse((ex - erx, eyy - ery, ex + erx, eyy + ery), fill=W_)
        pr = 0.4 if face in F_BIG else 0.56
        px = ex + (look * 0.35 + f * 0.18) * erx
        py = eyy + ery * 0.08
        d.ellipse((px - erx * pr, py - ery * pr * 1.25, px + erx * pr, py + ery * pr * 1.25), fill=LK_INK)
        d.ellipse((px - erx * pr * 0.35 - erx * 0.12, py - ery * pr * 0.9, px - erx * 0.12 + erx * pr * 0.25, py - ery * pr * 0.35), fill=W_)
        if face in F_LIDS:  # párpado: tapa la parte de arriba del ojo
            cut = 0.45 if face in ("sleepy", "bored", "lazy", "lifeless") else 0.32
            d.rectangle((ex - erx * 1.2, eyy - ery * 1.2, ex + erx * 1.2, eyy - ery + ery * 2 * cut), fill=LK_INK)
            d.line((ex - erx, eyy - ery + ery * 2 * cut, ex + erx, eyy - ery + ery * 2 * cut), fill=W_, width=max(1, lw // 2))
    # cejas
    by = ey - ery - r * 0.12
    for k, (ex, _) in enumerate(eyes):
        inner = 1 if k == 0 else -1  # hacia el centro de la cara
        x0, x1 = ex - erx * 0.95, ex + erx * 0.95
        if face in F_UPBROW:
            ya, yb = (by + r * 0.04, by - r * 0.08) if k == 0 else (by - r * 0.08, by + r * 0.04)
        elif face in F_DOWNBROW:
            ya, yb = (by - r * 0.06, by + r * 0.07) if k == 0 else (by + r * 0.07, by - r * 0.06)
        elif face in ("skeptical", "sideeye", "smirk", "sly", "eyeroll") and k == 1:
            ya, yb = by - r * 0.1, by - r * 0.12
        elif face in F_CLOSED or face in ("happy", "starstruck", "lovestruck"):
            ya = yb = by - r * 0.05
        else:
            continue
        d.line((x0, ya, x1, yb), fill=W_, width=int(lw * 1.1))
        for (xx, yy) in ((x0, ya), (x1, yb)):
            d.ellipse((xx - lw * 0.55, yy - lw * 0.55, xx + lw * 0.55, yy + lw * 0.55), fill=W_)
    # boca
    mx, my = gx, hc[1] + r * 0.54
    mw = r * 0.44
    if face in M_GRIN:
        h = r * 0.2
        d.rounded_rectangle((mx - mw, my - h * 0.5, mx + mw, my + h * 0.6), radius=int(h * 0.45), fill=W_)
        for q in (-1, 0, 1):
            d.line((mx + q * mw * 0.42, my - h * 0.5, mx + q * mw * 0.42, my + h * 0.6), fill=LK_INK, width=max(1, lw // 2))
        d.line((mx - mw * 0.95, my + h * 0.05, mx + mw * 0.95, my + h * 0.05), fill=LK_INK, width=max(1, lw // 2))
    elif face in M_LAUGH:
        d.chord((mx - mw, my - r * 0.22, mx + mw, my + r * 0.3), 0, 180, fill=W_)
        d.chord((mx - mw * 0.55, my + r * 0.06, mx + mw * 0.55, my + r * 0.3), 180, 360, fill=(230, 90, 100))
    elif face in M_OPEN:
        ow, oh = mw * (0.55 if face != "yelling" else 0.75), r * (0.2 if face != "yelling" else 0.26)
        d.ellipse((mx - ow, my - oh * 0.6, mx + ow, my + oh * 1.2), fill=W_)
        d.ellipse((mx - ow * 0.62, my - oh * 0.25, mx + ow * 0.62, my + oh * 0.9), fill=(60, 20, 28))
    elif face in M_FROWN:
        d.arc((mx - mw * 0.7, my + r * 0.02, mx + mw * 0.7, my + r * 0.36), 200, 340, fill=W_, width=int(lw * 1.2))
    elif face in M_WAVY:
        pts = [(mx - mw * 0.7 + i * mw * 0.35, my + (r * 0.05 if i % 2 else -r * 0.03)) for i in range(5)]
        d.line(pts, fill=W_, width=int(lw * 1.1), joint="curve")
    elif face in M_CLENCH:
        h = r * 0.16
        d.rectangle((mx - mw * 0.8, my - h * 0.5, mx + mw * 0.8, my + h * 0.5), fill=W_)
        for q in (-2, -1, 0, 1, 2):
            d.line((mx + q * mw * 0.3, my - h * 0.5, mx + q * mw * 0.3, my + h * 0.5), fill=LK_INK, width=max(1, lw // 2))
    elif face in M_SMIRK:
        d.arc((mx - mw * 0.3 * 1, my - r * 0.18, mx + mw * 0.8, my + r * 0.12), 20 if f > 0 else 30, 110, fill=W_, width=int(lw * 1.2))
    elif face in M_SMILE:
        d.chord((mx - mw * 0.75, my - r * 0.16, mx + mw * 0.75, my + r * 0.22), 0, 180, fill=W_)
        if face == "tongue":
            d.ellipse((mx - mw * 0.25, my + r * 0.05, mx + mw * 0.25, my + r * 0.3), fill=(230, 90, 100))
    else:
        d.line((mx - mw * 0.35, my + r * 0.04, mx + mw * 0.35, my + r * 0.04), fill=W_, width=int(lw * 1.1))
    if face in ("cry", "sob", "laughcry"):
        for ex, eyy in eyes:
            d.ellipse((ex - r * 0.06, eyy + ery * 0.9, ex + r * 0.06, eyy + ery * 0.9 + r * 0.18), fill=(110, 180, 245))
    if face in ("blush", "lovestruck", "shy"):
        for ex, eyy in eyes:
            d.ellipse((ex - r * 0.12, eyy + ery * 1.05, ex + r * 0.12, eyy + ery * 1.05 + r * 0.08), fill=(220, 90, 110))


def draw_figure_lucky(d: ImageDraw.ImageDraw, foot: tuple[float, float], height: float, pose: dict, face: str,
                      blink: bool, look: float = 0.0, cloth=(247, 178, 40), pants=LK_INK, light: int = 1,
                      bob: float = 0.0, outfit: dict | None = None) -> dict:
    """Lucky como en el logo: cabeza negra enorme, ojos con pupila, sudadera amarilla con capucha, cordones y bolsillo,
    piernas finas de palo y pies negros redondeados. Contorno negro grueso y colores planos."""
    ou = outfit or {}
    L = height
    thigh, shin, torso, upper, fore, head_r = 0.20 * L, 0.19 * L, 0.25 * L, 0.135 * L, 0.125 * L, 0.18 * L
    leg_w = max(3.0, L * 0.04)
    sleeve = L * 0.082
    olw = max(2, int(L * 0.011))
    Y = cloth
    Yd = _shade(Y, 0.82)
    f = ou.get("facing", 1)
    x, y = foot
    sit = pose.get("sit")
    foot_h = L * 0.05
    reach = max(thigh * _dir(pose[k][0])[1] + shin * _dir(pose[k][1])[1] for k in ("ll", "rl"))
    hip_y = y - foot_h * 0.6 - min((thigh + shin) * 0.97, reach * 0.99) + bob
    if sit:
        hip_y = y - shin * 1.02
    if pose.get("floor"):
        hip_y = y - L * 0.06
    if pose.get("lie"):
        hip_y = y - L * 0.25
        sit = True
    hip = (x, hip_y)
    lean = pose.get("lean", 0)
    lx, ly = _dir(180 + lean)
    up = (lx, ly)
    px_, py_ = ly, -lx  # perpendicular: apunta a la izquierda de la pantalla
    neck = (hip[0] + lx * torso, hip[1] + ly * torso)
    tilt = pose.get("tilt", 0)
    tx, ty = _dir(180 + lean * 0.85 + tilt * 0.3)
    hc = (neck[0] + tx * head_r * 0.82, neck[1] + ty * head_r * 0.82)

    def at(base, k, side=0.0):  # punto a lo largo del tronco (k en unidades de L) y hacia un lado (side en L)
        return (base[0] + up[0] * k * L + px_ * side * L, base[1] + up[1] * k * L + py_ * side * L)

    # piernas de palo y pies
    def leg(key):
        a1, a2 = pose[key]
        sg = 1 if key == "ll" else -1
        h0 = at(hip, 0.02, sg * 0.055)
        kx, ky = _dir(a1)
        knee = (h0[0] + kx * thigh, h0[1] + ky * thigh)
        fx, fy = _dir(a2)
        ft = (knee[0] + fx * shin, knee[1] + fy * shin)
        if sit:
            ft = (ft[0], min(ft[1], y - foot_h * 0.6))
        pts = _hose(h0, knee, ft)
        _capsule(d, pts, leg_w, LK_INK)
        _lucky_foot(d, ft, f, L, foot_h, olw)

    leg("ll")
    leg("rl")

    sh = at(hip, torso / L * 0.9)
    hands = {}
    hand_dirs = {}

    def arm(key):
        a1, a2 = pose[key]
        side = 1 if key == "la" else -1
        _kk = pose.get("hands", ("relaxed", "relaxed"))
        _kk = _kk[(0 if key == "la" else 1) ^ (1 if pose.get("_mir") else 0)]
        if _kk == "thumb" and abs(a2) > 90 and a2 * side > 0:  # pulgar arriba por fuera de la cabeza, que se vea
            a2 = -a2
            a1 = -abs(a1) * side if abs(a1) < 90 else a1
        s0 = at(sh, -0.01, side * 0.115)
        xs = pose.get("x" + key, 1.0)
        ex, ey_ = _dir(a1)
        elbow = (s0[0] + ex * upper * xs, s0[1] + ey_ * upper * xs)
        hx, hy = _dir(a2)
        hand = (elbow[0] + hx * fore * xs, elbow[1] + hy * fore * xs)
        pts = _hose(s0, elbow, hand)
        sl = pts[:-2]
        _capsule(d, sl, sleeve + olw * 2, LK_INK)
        _capsule(d, sl, sleeve, Y)
        _capsule(d, pts[-4:-2], sleeve * 0.98, Yd)  # puño
        kinds = pose.get("hands", ("relaxed", "relaxed"))
        if pose.get("_mir"):
            kinds = (kinds[1], kinds[0])
        hand_dirs[key] = (hx, hy)
        _lucky_hand(d, hand, (hx, hy), kinds[0] if key == "la" else kinds[1], side, L, olw, pose)
        return hand

    back_arm, front_arm = ("la", "ra") if f > 0 else ("ra", "la")
    _hk = pose.get("hands", ("relaxed", "relaxed"))
    if pose.get("_mir"):
        _hk = (_hk[1], _hk[0])
    hidden_back = _hk[0 if back_arm == "la" else 1] == "hidden"
    if not hidden_back:
        hands[back_arm] = arm(back_arm)

    # sudadera: cuerpo con hombros redondeados y bajo ancho
    body = [at(hip, -0.035, 0.155), at(hip, 0.06, 0.158), at(sh, -0.07, 0.158), at(sh, -0.015, 0.145), at(sh, 0.02, 0.1),
            at(sh, 0.02, -0.1), at(sh, -0.015, -0.145), at(sh, -0.07, -0.158), at(hip, 0.06, -0.158), at(hip, -0.035, -0.155)]
    d.polygon(body, fill=Y)
    # sombra suave del lado sin luz
    sgn = -1 if light > 0 else 1
    shade = [at(hip, -0.035, sgn * 0.155), at(hip, 0.06, sgn * 0.158), at(sh, -0.07, sgn * 0.158), at(sh, -0.015, sgn * 0.145),
             at(sh, -0.02, sgn * 0.115), at(hip, -0.035, sgn * 0.12)]
    d.polygon(shade, fill=_shade(Y, 0.9))
    # banda del bajo
    d.polygon([at(hip, -0.035, 0.155), at(hip, 0.005, 0.156), at(hip, 0.005, -0.156), at(hip, -0.035, -0.155)], fill=Yd)
    d.line(body + [body[0]], fill=LK_INK, width=olw, joint="curve")
    d.line((at(hip, 0.005, 0.155), at(hip, 0.005, -0.155)), fill=LK_INK, width=max(1, olw // 2))
    # bolsillo canguro
    pk = [at(hip, 0.02, 0.1), at(hip, 0.11, 0.07), at(hip, 0.11, -0.07), at(hip, 0.02, -0.1)]
    d.polygon(pk, fill=Yd)
    d.line([pk[1], pk[0], pk[3], pk[2]], fill=LK_INK, width=max(1, int(olw * 0.8)), joint="curve")
    d.line((pk[1], pk[2]), fill=LK_INK, width=max(1, int(olw * 0.8)))
    # capucha alrededor del cuello
    hd = [at(sh, -0.01, 0.125), at(sh, 0.05, 0.158), at(sh, 0.115, 0.135), at(sh, 0.14, 0.06), at(sh, 0.14, -0.06),
          at(sh, 0.115, -0.135), at(sh, 0.05, -0.158), at(sh, -0.01, -0.125), at(sh, -0.035, -0.05), at(sh, -0.035, 0.05)]
    d.polygon(hd, fill=Y)
    d.line(hd + [hd[0]], fill=LK_INK, width=olw, joint="curve")
    d.polygon([at(sh, 0.0, 0.09), at(sh, 0.07, 0.1), at(sh, 0.1, 0.0), at(sh, 0.07, -0.1), at(sh, 0.0, -0.09), at(sh, -0.02, 0.0)], fill=Yd)
    # cordones
    for sg in (1, -1):
        a = at(sh, -0.02, sg * 0.035)
        b = at(sh, -0.12, sg * 0.04)
        d.line((a, b), fill=LK_INK, width=max(1, int(olw * 0.8)))
        rr = L * 0.011
        d.ellipse((b[0] - rr, b[1] - rr, b[0] + rr, b[1] + rr), fill=LK_INK)
    if hidden_back:
        hands[back_arm] = arm(back_arm)
    hands[front_arm] = arm(front_arm)
    if "hidden" in _hk:  # manos en el bolsillo: el bolsillo tapa los puños
        d.polygon(pk, fill=Yd)
        d.line([pk[1], pk[0], pk[3], pk[2]], fill=LK_INK, width=max(1, int(olw * 0.8)), joint="curve")
        d.line((pk[1], pk[2]), fill=LK_INK, width=max(1, int(olw * 0.8)))

    # cabeza
    r = head_r
    d.ellipse((hc[0] - r, hc[1] - r, hc[0] + r, hc[1] + r), fill=LK_INK)
    d.arc((hc[0] - r * 0.86, hc[1] - r * 0.86, hc[0] + r * 0.86, hc[1] + r * 0.86), 200 if light > 0 else 290, 250 if light > 0 else 340,
          fill=(58, 58, 68), width=max(2, int(r * 0.06)))
    _lucky_face(d, hc, r, face, blink, look + pose.get("look", 0) + tilt * 0.01, f)
    # tirita blanca arriba, inclinada
    ang = math.radians(-28 * f)
    bcx, bcy = hc[0] + f * r * 0.3, hc[1] - r * 0.6
    hl, hw_ = r * 0.46, r * 0.155
    ca, sa = math.cos(ang), math.sin(ang)
    P = lambda uu, vv: (bcx + uu * ca - vv * sa, bcy + uu * sa + vv * ca)
    d.rounded_rectangle  # (forma girada: polígono con esquinas)
    poly = [P(-hl, -hw_ * 0.7), P(-hl * 0.92, -hw_), P(hl * 0.92, -hw_), P(hl, -hw_ * 0.7), P(hl, hw_ * 0.7), P(hl * 0.92, hw_),
            P(-hl * 0.92, hw_), P(-hl, hw_ * 0.7)]
    d.polygon([(q[0] + r * 0.03, q[1] + r * 0.04) for q in poly], fill=(0, 0, 0))  # sombra para despegarla de la cabeza
    d.polygon(poly, fill=LK_WHITE)
    d.line(poly + [poly[0]], fill=(176, 176, 182), width=max(1, olw // 2))
    pad = [P(-hl * 0.32, -hw_ * 0.78), P(hl * 0.32, -hw_ * 0.78), P(hl * 0.32, hw_ * 0.78), P(-hl * 0.32, hw_ * 0.78)]
    d.polygon(pad, fill=(236, 226, 206))
    d.line(pad + [pad[0]], fill=(196, 186, 168), width=max(1, olw // 3))
    for uu, vv in ((-0.68, -0.35), (-0.68, 0.35), (-0.52, 0), (0.52, 0), (0.68, -0.35), (0.68, 0.35)):
        q = P(hl * uu, hw_ * vv)
        d.ellipse((q[0] - r * 0.022, q[1] - r * 0.022, q[0] + r * 0.022, q[1] + r * 0.022), fill=(150, 150, 158))
    for key_, hnd in hands.items():  # manos delante de la cara: encima, con su gesto
        if math.hypot(hnd[0] - hc[0], hnd[1] - hc[1]) < r * 1.1:
            _lucky_hand(d, hnd, hand_dirs.get(key_, (0, 1)), _hk[0 if key_ == "la" else 1], 1 if key_ == "la" else -1, L, olw, pose)
    return {"hand": hands["ra"], "head": hc, "r": r, "hip": hip}


# --------------------------------------------------------------------------- Lucky v5: pies del logo, manos con gesto y biblioteca ampliada
def _chaikin(pts, n=2):
    for _ in range(n):
        out = []
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            out += [(a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25), (a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75)]
        pts = out
    return pts


_FOOT_SHAPE = _chaikin([(-0.042, 0.0), (0.084, 0.0), (0.110, 0.012), (0.118, 0.032), (0.106, 0.052), (0.080, 0.062),
                        (0.046, 0.066), (0.020, 0.080), (-0.024, 0.078), (-0.052, 0.058), (-0.058, 0.028), (-0.052, 0.006)], 3)


def _lucky_foot(d, ft, f, L, foot_h, olw):
    """Zapato negro de dibujo animado como el del logo: talón redondo, puntera grande y redonda, suela plana y brillo."""
    yb = ft[1] + L * 0.024
    x0 = ft[0] - f * L * 0.004
    P = lambda u, v: (x0 + f * u * L, yb - v * L)
    pts = [P(u, v) for u, v in _FOOT_SHAPE]
    d.polygon(pts, fill=LK_INK)
    d.line(pts + [pts[0]], fill=(58, 58, 68), width=max(1, olw // 2), joint="curve")
    d.line((P(-0.04, 0.011), P(0.09, 0.011)), fill=(66, 66, 78), width=max(1, int(olw * 0.8)))  # suela
    sw = max(2, int(L * 0.01))
    d.line((P(0.052, 0.052), P(0.084, 0.047), P(0.102, 0.034)), fill=(226, 226, 232), width=sw, joint="curve")  # brillo


def _lucky_hand(d, hand, dirv, kind, side, L, olw, pose):
    """Mano negra con forma según el gesto: puño, pulgar arriba, señalar, abierta o escondida (en el bolsillo)."""
    if kind == "hidden":
        return
    hx, hy = dirv
    hr = L * 0.046
    G = (70, 70, 80)
    shapes = []  # (tipo, datos, grosor)
    if kind == "thumb":
        shapes.append(("c", hand, hr * 1.02))
        shapes.append(("l", ((hand[0], hand[1] - hr * 0.3), (hand[0] + side * hr * 0.1, hand[1] - hr * 1.95)), hr * 0.66))
    elif kind == "visor":  # mano plana sobre las cejas, como haciendo visera
        shapes.append(("l", (hand, (hand[0] + side * hr * 2.3, hand[1] + hr * 0.25)), hr * 0.95))
        shapes.append(("l", ((hand[0] + side * hr * 0.6, hand[1] - hr * 0.1), (hand[0] + side * hr * 0.2, hand[1] - hr * 1.0)), hr * 0.45))
    elif kind == "point":
        shapes.append(("c", hand, hr * 0.92))
        shapes.append(("l", (hand, (hand[0] + hx * hr * 2.2, hand[1] + hy * hr * 2.2)), hr * 0.5))
    elif kind == "open":
        shapes.append(("c", (hand[0] + hx * hr * 0.15, hand[1] + hy * hr * 0.15), hr * 1.06))
        for da in (-34, 0, 34):
            ca, sa = math.cos(math.radians(da)), math.sin(math.radians(da))
            vx, vy = hx * ca - hy * sa, hx * sa + hy * ca
            shapes.append(("l", ((hand[0] + vx * hr * 0.6, hand[1] + vy * hr * 0.6), (hand[0] + vx * hr * 1.62, hand[1] + vy * hr * 1.62)), hr * 0.44))
        tq = (-hy * side, hx * side)
        shapes.append(("l", (hand, (hand[0] + tq[0] * hr * 1.35, hand[1] + tq[1] * hr * 1.35)), hr * 0.46))
    else:  # relajada o puño
        tq = (-hy * side, hx * side)
        shapes.append(("c", hand, hr))
        shapes.append(("c", (hand[0] + tq[0] * hr * 0.95, hand[1] + tq[1] * hr * 0.95 - hr * 0.2), hr * 0.42))
    for col, extra in ((G, olw * 1.2), (LK_INK, 0)):
        for kind_, dat, wd in shapes:
            if kind_ == "c":
                rr = wd + extra / 2
                d.ellipse((dat[0] - rr, dat[1] - rr, dat[0] + rr, dat[1] + rr), fill=col)
            else:
                _capsule(d, dat, wd + extra, col)


# gestos nuevos: manos en los bolsillos y mirar a lo lejos
_NEW_KEYS5 = {
    "pocket": dict(la=(-15, 55), ra=(15, -55), **L0),
    "pocket2": dict(la=(-12, 58), ra=(18, -52), ll=(-6, -2), rl=(14, 4), lean=3, look=-0.3),
    "scan": dict(la=(-180, 166), ra=(14, 6), **L0, look=-0.5, tilt=4),
    "scan2": dict(la=(-178, 162), ra=(14, 6), **L0, look=0.4, tilt=-4, lean=2),
}
for _k, _v in _NEW_KEYS5.items():
    KEY[_k] = _v
ROUTINES["pocket"] = [[("pocket", 3), ("pocket2", 1.5)], [("stand", 1), ("pocket", 3)], [("pocket2", 2), ("pocket", 2)]]
ROUTINES["scan"] = [[("scan", 2), ("scan2", 2)], [("stand", 1), ("scan", 2), ("scan2", 1.5)]]
POSES["pocket"] = dict(_NEW_KEYS5["pocket"], lean=0, face="neutral")
POSES["scan"] = dict(_NEW_KEYS5["scan"], lean=0, face="worried")
POSE_WORDS.update({"hands in pockets": "pocket", "hand in pocket": "pocket", "hands in pocket": "pocket", "pockets": "pocket",
                   "casual": "pocket", "looking around": "scan", "look around": "scan", "lookout": "scan", "scanning": "scan",
                   "searching": "scan", "peering": "scan"})
HAND_KINDS.update({"pocket": ("hidden", "hidden"), "pocket2": ("hidden", "hidden"), "scan": ("visor", "relaxed"), "scan2": ("visor", "relaxed")})
Performer.NO_CLAMP = Performer.NO_CLAMP | {"pocket", "pocket2"}


# --------------------------------------------------------------------------- 8 lugares nuevos
MORE_BG = {"elevator", "cave", "island", "campsite", "subway", "gas station", "hospital", "attic"}
SUSPENSE_BG |= MORE_BG
BACKGROUNDS |= MORE_BG
EXTRA_BG |= MORE_BG
for _b in ("elevator", "cave", "island", "subway", "hospital"):
    BG_WORDS.pop(_b, None)
BG_WORDS.update({"lift": "elevator", "cavern": "cave", "mine": "cave", "desert island": "island", "stranded": "island",
                 "camp": "campsite", "camping": "campsite", "tent site": "campsite", "metro": "subway", "underground": "subway",
                 "subway train": "subway", "gas": "gas station", "petrol station": "gas station", "motel": "gas station",
                 "hospital ward": "hospital", "ward": "hospital", "loft": "attic"})
BG_MOOD.update({"elevator": ["cool", "dread"], "cave": ["dread", "night", "warm"], "island": ["gold", "dusk", "cool"],
                "campsite": ["night", "dusk", "warm"], "subway": ["cool", "night", "dread"], "gas station": ["night", "dusk", "dread"],
                "hospital": ["cool", "dread", "night"], "attic": ["warm", "dread", "dusk"]})
INDOOR_BG |= {"elevator", "cave", "subway", "hospital", "attic"}
_bg_suspense_base = _bg_suspense


def _bg_suspense(name, d, WS, HS, g, s, w, line_col, rnd, accent):
    if name not in MORE_BG:
        return _bg_suspense_base(name, d, WS, HS, g, s, w, line_col, rnd, accent)
    I = int
    floor, post = (180, 180, 180), None
    if name == "elevator":  # cabina de ascensor de metal con botonera y luz de techo
        steel = rnd.choice([(170, 176, 182), (150, 156, 166), (184, 170, 150)])
        d.rectangle((0, 0, WS, g), fill=steel)
        for k in range(7):
            x = WS * k / 6
            d.line((x, 0, x, g), fill=_shade(steel, 0.86), width=max(2, I(5 * s)))
        d.rectangle((0, 0, WS, 70 * s), fill=_shade(steel, 0.7))
        for k in range(3):
            x = WS * (0.25 + 0.25 * k)
            d.rectangle((x - 80 * s, 20 * s, x + 80 * s, 46 * s), fill=(250, 248, 226))
        bx = WS * rnd.choice([0.1, 0.84])
        d.rounded_rectangle((bx, g - 520 * s, bx + 110 * s, g - 200 * s), radius=I(10 * s), fill=(90, 94, 104), outline=line_col, width=w)
        for r_ in range(5):
            for c_ in range(2):
                cx, cy = bx + (30 + 50 * c_) * s, g - (480 - 55 * r_) * s
                d.ellipse((cx - 15 * s, cy - 15 * s, cx + 15 * s, cy + 15 * s), fill=(240, 200, 90) if (r_ + c_) % 4 == 0 else (220, 222, 228))
        d.rectangle((WS * 0.42, 90 * s, WS * 0.58, 150 * s), fill=(30, 30, 34))
        d.rectangle((WS * 0.47, 102 * s, WS * 0.53, 138 * s), fill=(230, 70, 50))
        floor = (110, 104, 98)
    elif name == "cave":  # cueva con estalactitas y entrada de luz al fondo
        rock = rnd.choice([(96, 84, 76), (80, 80, 88), (104, 92, 70)])
        d.rectangle((0, 0, WS, g), fill=_shade(rock, 0.7))
        ox = WS * rnd.uniform(0.3, 0.7)
        d.ellipse((ox - 260 * s, g - 520 * s, ox + 260 * s, g + 120 * s), fill=(180, 196, 200))
        d.ellipse((ox - 200 * s, g - 460 * s, ox + 200 * s, g + 80 * s), fill=(220, 230, 226))
        pts = [(0, 0)]
        x = 0
        while x < WS:
            x2 = x + rnd.uniform(60, 140) * s
            pts += [((x + x2) / 2, rnd.uniform(80, 260) * s), (x2, rnd.uniform(10, 50) * s)]
            x = x2
        pts += [(WS, 0)]
        d.polygon(pts, fill=rock)
        for side_ in (0, 1):
            xs = 0 if side_ == 0 else WS
            d.polygon([(xs, 0), (xs + (1 - 2 * side_) * WS * rnd.uniform(0.18, 0.26), g * 0.5), (xs + (1 - 2 * side_) * WS * 0.12, g), (xs, g)],
                      fill=_shade(rock, 0.9))
        for _ in range(10):
            rx = rnd.uniform(0, WS)
            d.ellipse((rx - 40 * s, g - 30 * s, rx + 40 * s, g + 20 * s), fill=_shade(rock, 0.8))
        floor = _shade(rock, 0.85)
    elif name == "island":  # isla desierta: mar, arena y palmera
        _sky(d, WS, 0, g, (110, 190, 240), (200, 236, 250))
        sea = g - 160 * s
        d.rectangle((0, sea, WS, g), fill=(40, 150, 200))
        for k in range(6):
            y = sea + 20 * s + k * 22 * s
            d.line((rnd.uniform(0, WS * 0.4), y, rnd.uniform(WS * 0.5, WS), y), fill=(120, 200, 230), width=max(2, I(4 * s)))
        d.ellipse((WS * 0.8, 70 * s, WS * 0.8 + 130 * s, 200 * s), fill=(255, 230, 120))
        px = WS * rnd.choice([0.12, 0.85])
        tr = [(px - 20 * s, g), (px + 20 * s, g)]
        for k in range(1, 7):
            tr = [(px - 18 * s + k * 9 * s, g - k * 90 * s)] + tr + [(px + 18 * s + k * 9 * s, g - k * 90 * s)]
        d.polygon(tr, fill=(150, 104, 60), outline=line_col)
        top = (px + 60 * s, g - 560 * s)
        for a in (-160, -120, -60, -20, 20, 60):
            ex, ey = top[0] + math.cos(math.radians(a)) * 220 * s, top[1] + math.sin(math.radians(a)) * 90 * s + 70 * s
            d.polygon([top, ((top[0] + ex) / 2, (top[1] + ey) / 2 - 50 * s), (ex, ey), ((top[0] + ex) / 2, (top[1] + ey) / 2 + 10 * s)],
                      fill=(60, 160, 80), outline=line_col)
        floor = (238, 214, 160)
    elif name == "campsite":  # campamento: árboles, tienda y hoguera
        _sky(d, WS, 0, g, (40, 50, 90), (120, 110, 130))
        for k in range(30):  # estrellas
            sx_, sy_ = rnd.uniform(0, WS), rnd.uniform(0, g * 0.4)
            d.ellipse((sx_ - 3 * s, sy_ - 3 * s, sx_ + 3 * s, sy_ + 3 * s), fill=(240, 240, 220))
        for _ in range(14):
            tx = rnd.uniform(-0.05, 1.05) * WS
            th = rnd.uniform(380, 620) * s
            d.polygon([(tx, g - th), (tx - 110 * s, g - 60 * s), (tx + 110 * s, g - 60 * s)], fill=rnd.choice([(30, 60, 50), (40, 70, 56), (26, 50, 44)]))
        tx = WS * rnd.choice([0.14, 0.78])
        d.polygon([(tx, g - 300 * s), (tx - 200 * s, g), (tx + 200 * s, g)], fill=(230, 120, 50), outline=line_col)
        d.polygon([(tx, g - 300 * s), (tx - 50 * s, g), (tx + 50 * s, g)], fill=(120, 60, 30))
        fx_ = WS * 0.5 + (tx - WS * 0.5) * -0.6
        for k in range(4):
            d.line((fx_ - 70 * s, g - 10 * s + k * 4 * s, fx_ + 70 * s, g - 30 * s + k * 8 * s), fill=(110, 70, 40), width=max(3, I(14 * s)))
        d.polygon([(fx_ - 50 * s, g - 20 * s), (fx_, g - 150 * s), (fx_ + 50 * s, g - 20 * s)], fill=(250, 150, 40))
        d.polygon([(fx_ - 25 * s, g - 20 * s), (fx_, g - 90 * s), (fx_ + 25 * s, g - 20 * s)], fill=(255, 230, 110))
        floor = (70, 90, 60)
    elif name == "subway":  # andén de metro con tren, azulejos y vía
        tile = rnd.choice([(220, 222, 214), (200, 214, 220), (226, 214, 190)])
        d.rectangle((0, 0, WS, g), fill=tile)
        for y in range(0, I(g), I(36 * s)):
            d.line((0, y, WS, y), fill=_shade(tile, 0.9), width=max(1, I(2 * s)))
        d.rectangle((0, g * 0.18, WS, g * 0.24), fill=rnd.choice([(40, 120, 70), (200, 70, 50), (40, 80, 160)]))
        ty0 = g - 420 * s
        d.rounded_rectangle((-40 * s, ty0, WS + 40 * s, g - 60 * s), radius=I(40 * s), fill=(176, 184, 192), outline=line_col, width=w)
        d.rectangle((-40 * s, ty0 + 220 * s, WS + 40 * s, ty0 + 250 * s), fill=(220, 160, 40))
        for k in range(6):
            x = WS * (k + 0.2) / 6
            d.rounded_rectangle((x, ty0 + 40 * s, x + 150 * s, ty0 + 160 * s), radius=I(12 * s), fill=(40, 50, 64), outline=line_col)
        d.rectangle((0, g - 60 * s, WS, g), fill=(60, 60, 64))
        d.rectangle((0, g - 70 * s, WS, g - 58 * s), fill=(240, 200, 60))
        floor = (150, 150, 146)
    elif name == "gas station":  # gasolinera de carretera de noche con marquesina
        _sky(d, WS, 0, g, (20, 24, 50), (70, 60, 90))
        d.rectangle((0, g - 140 * s, WS, g), fill=(40, 40, 46))
        d.rectangle((WS * 0.05, 90 * s, WS * 0.95, 160 * s), fill=(240, 240, 244), outline=line_col, width=w)
        d.rectangle((WS * 0.05, 150 * s, WS * 0.95, 168 * s), fill=(220, 60, 50))
        for x in (WS * 0.15, WS * 0.85):
            d.rectangle((x - 20 * s, 168 * s, x + 20 * s, g), fill=(200, 200, 206))
        for x in (WS * 0.3, WS * 0.7):
            d.rounded_rectangle((x - 50 * s, g - 260 * s, x + 50 * s, g), radius=I(10 * s), fill=(220, 60, 50), outline=line_col, width=w)
            d.rectangle((x - 34 * s, g - 230 * s, x + 34 * s, g - 180 * s), fill=(30, 40, 40))
            d.line((x + 50 * s, g - 200 * s, x + 80 * s, g - 120 * s), fill=INK, width=max(2, I(8 * s)))
        d.rectangle((WS * 0.42, g - 300 * s, WS * 0.58, g - 140 * s), fill=(250, 240, 180), outline=line_col, width=w)
        for y in (110, 125, 140):
            d.line((WS * 0.1, y * s, WS * 0.9, y * s), fill=(255, 255, 240), width=max(1, I(3 * s)))
        floor = (90, 90, 96)
    elif name == "hospital":  # pasillo de hospital: camilla, cortina, luces verdes
        wall = rnd.choice([(196, 222, 210), (214, 224, 230), (226, 226, 214)])
        d.rectangle((0, 0, WS, g), fill=wall)
        d.rectangle((0, g - 160 * s, WS, g - 130 * s), fill=_shade(wall, 0.8))
        for k in range(3):
            x = WS * (0.2 + 0.3 * k)
            d.rectangle((x - 90 * s, 30 * s, x + 90 * s, 56 * s), fill=(240, 250, 236))
        cx = WS * rnd.choice([0.15, 0.7])
        d.rectangle((cx, 80 * s, cx + 260 * s, g - 40 * s), fill=(150, 196, 200))
        for k in range(6):
            d.line((cx + k * 44 * s, 80 * s, cx + k * 44 * s, g - 40 * s), fill=(120, 170, 176), width=max(2, I(5 * s)))
        d.line((cx - 20 * s, 76 * s, cx + 280 * s, 76 * s), fill=(150, 150, 160), width=max(2, I(8 * s)))
        bx = WS * 0.5 + (cx - WS * 0.5) * -0.8
        d.rounded_rectangle((bx - 170 * s, g - 170 * s, bx + 170 * s, g - 130 * s), radius=I(14 * s), fill=WHITE, outline=line_col, width=w)
        for x in (bx - 150 * s, bx + 150 * s):
            d.line((x, g - 130 * s, x, g - 20 * s), fill=(140, 140, 150), width=max(2, I(8 * s)))
            d.ellipse((x - 14 * s, g - 30 * s, x + 14 * s, g - 2 * s), fill=INK)
        d.rectangle((WS * 0.46, 70 * s, WS * 0.54, 110 * s), fill=(40, 150, 80))
        floor = (176, 190, 186)
    elif name == "attic":  # desván: techo a dos aguas, viga, ventana redonda y cajas
        wood = rnd.choice([(150, 110, 76), (130, 100, 80), (160, 124, 90)])
        d.rectangle((0, 0, WS, g), fill=_shade(wood, 0.6))
        d.polygon([(0, g * 0.75), (WS / 2, 0), (WS, g * 0.75), (WS, g), (0, g)], fill=wood)
        for k in range(1, 8):
            u = k / 8
            d.line((WS / 2, 0, WS * u, g), fill=_shade(wood, 0.85), width=max(2, I(5 * s)))
        d.rectangle((0, g * 0.36, WS, g * 0.36 + 40 * s), fill=_shade(wood, 0.7), outline=line_col)
        wx = WS * 0.5
        d.ellipse((wx - 70 * s, g * 0.12 - 70 * s, wx + 70 * s, g * 0.12 + 70 * s), fill=(170, 190, 220), outline=line_col, width=w)
        d.line((wx - 70 * s, g * 0.12, wx + 70 * s, g * 0.12), fill=line_col, width=w)
        d.line((wx, g * 0.12 - 70 * s, wx, g * 0.12 + 70 * s), fill=line_col, width=w)
        bx = WS * rnd.choice([0.08, 0.72])
        for (a, b_, c_, e_) in ((0, 0, 180, 140), (30, 140, 160, 250), (190, 0, 330, 110)):
            d.rectangle((bx + a * s, g - e_ * s, bx + c_ * s, g - b_ * s), fill=(200, 160, 100), outline=line_col, width=w)
            d.line((bx + (a + c_) / 2 * s, g - e_ * s, bx + (a + c_) / 2 * s, g - b_ * s), fill=(170, 130, 80), width=max(2, I(6 * s)))
        d.line((WS * 0.6, g * 0.36 + 40 * s, WS * 0.62, g * 0.36 + 130 * s), fill=(230, 230, 230), width=max(1, I(2 * s)))  # telaraña
        floor = _shade(wood, 0.9)
    return floor, post


# --------------------------------------------------------------------------- objetos, cuarta tanda
EXTRA_PROPS4 = ["banana peel", "toilet paper", "teddy bear", "doll", "music box", "cassette", "binoculars", "whistle", "flare",
                "sleeping bag", "campfire", "raft", "paddle", "fishing rod", "coconut", "mushroom", "bone", "footprints", "mirror",
                "hotel key", "snack bar", "soda can", "shovel", "duct tape", "dead phone", "old photo", "bucket", "axe",
                "warning sign", "plank"]
EXTRA_PROPS3.extend(EXTRA_PROPS4)
PROPS.extend(EXTRA_PROPS4)
for _w, _p in {"banana": "banana peel", "toilet roll": "toilet paper", "tp": "toilet paper", "teddy": "teddy bear",
               "stuffed bear": "teddy bear", "creepy doll": "doll", "porcelain doll": "doll", "tape": "cassette", "cassette tape": "cassette",
               "mixtape": "cassette", "field glasses": "binoculars", "signal flare": "flare", "flare gun": "flare", "sleepingbag": "sleeping bag",
               "bonfire": "campfire", "camp fire": "campfire", "life raft": "raft", "oar": "paddle", "fishing pole": "fishing rod",
               "rod": "fishing rod", "toadstool": "mushroom", "mushrooms": "mushroom", "footprint": "footprints", "tracks": "footprints",
               "room key": "hotel key", "old key": "hotel key", "candy bar": "snack bar", "chocolate bar": "snack bar", "snack": "snack bar",
               "soda": "soda can", "cola": "soda can", "spade": "shovel", "tape roll": "duct tape", "broken phone": "dead phone",
               "dead battery": "dead phone", "no signal": "dead phone", "photo of": "old photo", "photograph": "old photo",
               "polaroid": "old photo", "pail": "bucket", "hatchet": "axe", "danger sign": "warning sign", "keep out": "warning sign",
               "do not enter": "warning sign", "board": "plank", "wooden plank": "plank"}.items():
    PROP_WORDS.setdefault(_w, _p)
_extra_prop3_base = _extra_prop3


def _extra_prop3(name: str, d: ImageDraw.ImageDraw, u: float, w: int, accent) -> None:
    if name not in EXTRA_PROPS4:
        return _extra_prop3_base(name, d, u, w, accent)
    B = lambda x0, y0, x1, y1: (x0 * u, y0 * u, x1 * u, y1 * u)
    P = lambda pts: [(a * u, b * u) for a, b in pts]

    def R(x0, y0, x1, y1, f, r=5):
        d.rounded_rectangle(B(x0, y0, x1, y1), radius=r * u, fill=f, outline=INK, width=w)

    def E(x0, y0, x1, y1, f):
        d.ellipse(B(x0, y0, x1, y1), fill=f, outline=INK, width=w)

    def G(pts, f):
        p = P(pts)
        d.polygon(p, fill=f)
        d.line(p + [p[0]], fill=INK, width=w, joint="curve")

    def L(pts, c=INK, wd=3.2):
        d.line(P(pts), fill=c, width=max(1, int(wd * u)), joint="curve")

    Y, BR, GR = (250, 214, 60), (150, 100, 60), (150, 154, 164)
    if name == "banana peel":
        G([(46, 34), (40, 60), (16, 84), (26, 88), (46, 70), (50, 90), (58, 70), (80, 90), (88, 82), (62, 58), (56, 34)], Y)
        G([(44, 66), (50, 52), (58, 66), (50, 80)], (246, 236, 190))
        R(46, 22, 56, 36, (120, 90, 40), 2)
    elif name == "toilet paper":
        R(22, 30, 70, 84, WHITE, 6)
        E(52, 26, 84, 88, WHITE)
        E(62, 46, 74, 68, (190, 190, 196))
        G([(22, 84), (40, 84), (36, 96), (20, 94)], WHITE)
    elif name == "teddy bear":
        for x0, y0 in ((22, 14), (60, 14)):
            E(x0, y0, x0 + 20, y0 + 20, BR)
        E(28, 18, 74, 58, BR)
        E(24, 52, 78, 94, BR)
        E(40, 62, 62, 84, (210, 170, 120))
        E(38, 32, 44, 38, INK)
        E(58, 32, 64, 38, INK)
        E(46, 42, 56, 50, INK)
    elif name == "doll":
        G([(30, 56), (70, 56), (80, 94), (20, 94)], (200, 80, 110))
        E(30, 14, 70, 58, (250, 228, 210))
        G([(28, 30), (50, 8), (72, 30), (74, 50), (66, 30), (34, 30), (26, 50)], (110, 70, 40))
        E(38, 32, 46, 42, (40, 40, 60))
        E(54, 32, 62, 42, (40, 40, 60))
        L([(44, 50), (50, 47), (56, 50)], (190, 60, 60), 2.4)
    elif name == "music box":
        R(14, 50, 86, 90, (170, 90, 120), 6)
        G([(14, 50), (86, 50), (80, 22), (20, 22)], (200, 120, 150))
        L([(50, 50), (50, 30)], GOLD, 3)
        E(42, 16, 58, 32, (250, 228, 210))
        L([(86, 70), (96, 70), (96, 60)], INK, 3)
    elif name == "cassette":
        R(10, 26, 90, 76, (40, 44, 52), 6)
        R(20, 34, 80, 56, (240, 230, 200), 3)
        E(28, 40, 42, 54, WHITE)
        E(58, 40, 72, 54, WHITE)
        G([(26, 76), (32, 64), (68, 64), (74, 76)], (70, 74, 84))
    elif name == "binoculars":
        R(14, 40, 44, 88, (50, 54, 64), 10)
        R(56, 40, 86, 88, (50, 54, 64), 10)
        R(40, 46, 60, 62, (80, 84, 94), 4)
        E(18, 72, 40, 92, (120, 170, 220))
        E(60, 72, 82, 92, (120, 170, 220))
    elif name == "whistle":
        L([(70, 40), (86, 20), (70, 8), (54, 22)], (200, 60, 60), 3)
        R(14, 40, 62, 60, GR, 4)
        E(40, 34, 88, 82, GR)
        R(44, 38, 56, 46, INK, 2)
        E(56, 50, 72, 66, (110, 114, 124))
    elif name == "flare":
        R(36, 30, 64, 92, (220, 50, 50), 5)
        R(36, 30, 64, 40, WHITE, 2)
        G([(50, 2), (62, 22), (50, 30), (38, 22)], (255, 120, 80))
        E(44, 10, 56, 24, (255, 230, 160))
    elif name == "sleeping bag":
        R(8, 40, 92, 86, (60, 110, 170), 22)
        E(10, 40, 40, 86, (90, 140, 200))
        L([(40, 44), (88, 44)], (240, 200, 60), 3)
    elif name == "campfire":
        L([(16, 86), (84, 70)], BR, 12)
        L([(16, 70), (84, 86)], _shade(BR, 0.8), 12)
        G([(28, 76), (36, 40), (46, 56), (52, 14), (64, 52), (70, 36), (74, 76)], (250, 140, 40))
        G([(40, 76), (48, 54), (54, 64), (60, 50), (64, 76)], (255, 230, 110))
    elif name == "raft":
        for k in range(5):
            R(10 + k * 16, 40, 24 + k * 16, 90, BR, 4)
        L([(8, 54), (92, 54)], (220, 200, 150), 4)
        L([(8, 76), (92, 76)], (220, 200, 150), 4)
    elif name == "paddle":
        L([(20, 90), (66, 30)], BR, 7)
        G([(60, 36), (72, 6), (92, 10), (82, 42), (70, 46)], (170, 120, 70))
    elif name == "fishing rod":
        L([(10, 94), (86, 8)], (90, 70, 50), 4)
        E(18, 72, 34, 88, GR)
        L([(86, 8), (90, 60)], (120, 120, 130), 1.2)
        E(84, 58, 96, 70, (220, 60, 50))
    elif name == "coconut":
        E(16, 24, 84, 90, (120, 80, 50))
        E(36, 40, 44, 48, (60, 40, 30))
        E(54, 40, 62, 48, (60, 40, 30))
        E(45, 54, 53, 62, (60, 40, 30))
    elif name == "mushroom":
        R(40, 50, 60, 90, (245, 236, 220), 6)
        G([(10, 56), (20, 26), (50, 12), (80, 26), (90, 56)], (220, 50, 50))
        for x0, y0 in ((26, 30), (52, 20), (68, 38), (40, 42)):
            E(x0, y0, x0 + 10, y0 + 9, WHITE)
    elif name == "bone":
        L([(26, 70), (74, 30)], (244, 240, 226), 14)
        for cx, cy in ((18, 70), (30, 82), (70, 18), (82, 30)):
            E(cx - 9, cy - 9, cx + 9, cy + 9, (244, 240, 226))
        L([(26, 70), (74, 30)], (244, 240, 226), 11)
    elif name == "footprints":
        for k, (cx, cy) in enumerate(((24, 82), (44, 62), (62, 42), (80, 20))):
            dx = -6 if k % 2 else 6
            d.ellipse(B(cx + dx - 7, cy - 10, cx + dx + 7, cy + 8), fill=(60, 54, 50))
            d.ellipse(B(cx + dx - 5, cy - 18, cx + dx + 5, cy - 11), fill=(60, 54, 50))
    elif name == "mirror":
        E(22, 6, 78, 86, (200, 170, 90))
        E(28, 12, 72, 80, (190, 214, 230))
        L([(36, 30), (48, 22)], WHITE, 4)
        L([(40, 56), (60, 40), (52, 66)], (120, 140, 160), 1.6)  # grieta
        R(42, 84, 58, 96, (200, 170, 90), 3)
    elif name == "hotel key":
        L([(30, 60), (80, 60)], GOLD, 6)
        L([(70, 60), (70, 72)], GOLD, 5)
        L([(80, 60), (80, 70)], GOLD, 5)
        E(10, 44, 38, 76, GOLD)
        E(18, 52, 30, 68, WHITE)
        R(20, 74, 46, 96, (180, 40, 50), 4)
    elif name == "snack bar":
        G([(10, 40), (20, 34), (80, 34), (90, 40), (90, 64), (80, 70), (20, 70), (10, 64)], (200, 50, 60))
        R(30, 42, 70, 62, Y, 3)
    elif name == "soda can":
        R(30, 18, 70, 90, (210, 40, 40), 8)
        R(30, 18, 70, 26, GR, 4)
        L([(36, 50), (64, 44)], WHITE, 4)
    elif name == "shovel":
        L([(50, 6), (50, 60)], BR, 6)
        L([(40, 6), (60, 6)], INK, 6)
        G([(32, 58), (68, 58), (66, 84), (50, 96), (34, 84)], GR)
    elif name == "duct tape":
        E(14, 24, 86, 90, (176, 180, 186))
        E(36, 44, 64, 70, WHITE)
        G([(80, 64), (96, 74), (92, 90), (74, 78)], (176, 180, 186))
    elif name == "dead phone":
        R(30, 8, 70, 92, (40, 40, 46), 8)
        R(35, 16, 65, 80, (20, 22, 28), 3)
        R(40, 42, 56, 54, WHITE, 2)
        d.rectangle(B(56, 45, 59, 51), fill=WHITE)
        d.rectangle(B(42, 44, 45, 52), fill=(230, 60, 50))
    elif name == "old photo":
        G([(18, 20), (82, 14), (86, 86), (22, 90)], (244, 236, 214))
        G([(26, 26), (76, 22), (78, 70), (28, 74)], (150, 130, 100))
        E(40, 34, 52, 46, (90, 76, 60))
        E(56, 34, 68, 46, (90, 76, 60))
        L([(36, 70), (46, 50), (56, 70)], (90, 76, 60), 4)
    elif name == "bucket":
        G([(18, 30), (82, 30), (74, 90), (26, 90)], (150, 160, 176))
        E(18, 24, 82, 38, (110, 120, 136))
        d.arc(B(18, 4, 82, 56), 180, 360, fill=INK, width=max(1, int(3 * u)))
    elif name == "axe":
        L([(30, 94), (62, 16)], BR, 7)
        G([(54, 10), (86, 18), (90, 44), (70, 40), (60, 30)], GR)
    elif name == "warning sign":
        L([(50, 60), (50, 96)], GR, 6)
        G([(50, 6), (90, 70), (10, 70)], (250, 200, 40))
        L([(50, 26), (50, 50)], INK, 7)
        E(46, 56, 54, 64, INK)
    elif name == "plank":
        G([(6, 44), (94, 34), (96, 54), (8, 64)], (190, 140, 90))
        for x in (22, 78):
            E(x - 3, 44, x + 3, 50, INK)


# --------------------------------------------------------------------------- amenazas, tercera tanda
THREAT_WORDS.update({"mannequin": "mannequin", "mannequins": "mannequin", "dummy": "mannequin", "shark": "shark", "fin": "shark",
                     "shark fin": "shark", "bats": "bats", "bat": "bats", "swarm of bats": "bats"})
THREAT_SCALE.update({"mannequin": 1.0, "shark": 0.55, "bats": 0.9})
THREAT_EYES.update({"mannequin": (255, 255, 255), "shark": (255, 255, 255), "bats": (255, 80, 60)})
_threat_sprite_base2, _threat_motion_base2 = threat_sprite, threat_motion


def threat_sprite(kind: str, h: float, rnd: random.Random):
    if kind not in ("mannequin", "shark", "bats"):
        return _threat_sprite_base2(kind, h, rnd)
    S = SS
    H_ = h * S
    if kind == "mannequin":
        w, hh = int(H_ * 0.5), int(H_)
        im = Image.new("RGBA", (w, hh), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        col, ln = (232, 220, 200, 255), (120, 110, 100, 255)
        lw = max(2, int(H_ * 0.012))
        cx = w / 2
        d.ellipse((cx - hh * 0.07, hh * 0.02, cx + hh * 0.07, hh * 0.17), fill=col, outline=ln, width=lw)
        d.rectangle((cx - hh * 0.02, hh * 0.16, cx + hh * 0.02, hh * 0.2), fill=col)
        d.polygon([(cx - hh * 0.11, hh * 0.2), (cx + hh * 0.11, hh * 0.2), (cx + hh * 0.08, hh * 0.52), (cx - hh * 0.08, hh * 0.52)], fill=col, outline=ln)
        for sg in (-1, 1):
            d.line([(cx + sg * hh * 0.11, hh * 0.22), (cx + sg * hh * 0.15, hh * 0.38), (cx + sg * hh * 0.13, hh * 0.52)], fill=col, width=int(hh * 0.04))
            d.line([(cx + sg * hh * 0.05, hh * 0.52), (cx + sg * hh * 0.06, hh * 0.98)], fill=col, width=int(hh * 0.05))
        d.line([(cx - hh * 0.08, hh * 0.98), (cx + hh * 0.08, hh * 0.98)], fill=ln, width=lw)
        return im.resize((max(1, w // S), max(1, hh // S)), Image.LANCZOS), []
    if kind == "shark":
        w, hh = int(H_ * 1.6), int(H_ * 0.7)
        im = Image.new("RGBA", (w, hh), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.polygon([(w * 0.3, hh * 0.8), (w * 0.52, hh * 0.05), (w * 0.62, hh * 0.3), (w * 0.7, hh * 0.8)], fill=(70, 84, 100, 255))
        for k in range(3):
            y = hh * (0.8 + k * 0.06)
            d.line([(w * (0.15 + k * 0.05), y), (w * (0.85 - k * 0.05), y)], fill=(220, 240, 250, 220), width=max(2, int(H_ * 0.02)))
        return im.resize((max(1, w // S), max(1, hh // S)), Image.LANCZOS), []
    w, hh = int(H_ * 1.2), int(H_ * 0.7)  # murciélagos
    im = Image.new("RGBA", (w, hh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    eyes = []
    for _ in range(rnd.randint(3, 5)):
        bx, by, sz = rnd.uniform(0.15, 0.85) * w, rnd.uniform(0.15, 0.7) * hh, H_ * rnd.uniform(0.08, 0.13)
        d.polygon([(bx - sz, by - sz * 0.3), (bx - sz * 0.6, by), (bx - sz * 0.3, by - sz * 0.1), (bx, by + sz * 0.25),
                   (bx + sz * 0.3, by - sz * 0.1), (bx + sz * 0.6, by), (bx + sz, by - sz * 0.3), (bx + sz * 0.2, by - sz * 0.15),
                   (bx, by - sz * 0.35), (bx - sz * 0.2, by - sz * 0.15)], fill=(26, 22, 34, 255))
        eyes += [(bx - sz * 0.08, by - sz * 0.12), (bx + sz * 0.08, by - sz * 0.12)]
    return im.resize((max(1, w // S), max(1, hh // S)), Image.LANCZOS), [(x / S, y / S) for x, y in eyes]


def threat_motion(sp: Image.Image, kind: str, t: float, ph: float, side: int, fig_h: float):
    if kind == "mannequin":  # quieto... y de repente un paso más cerca
        step = math.floor(t / 1.6 + ph)
        return sp, -side * fig_h * 0.12 * step, 0.0, 1.0
    if kind == "shark":
        return sp, -side * fig_h * 0.15 * t + math.sin(t * 1.3 + ph) * fig_h * 0.1, fig_h * 0.02 * math.sin(t * 2 + ph), 1.0
    if kind == "bats":
        return sp, -side * fig_h * 0.2 * t, -fig_h * (0.55 + 0.05 * math.sin(t * 7 + ph)), 1.0
    return _threat_motion_base2(sp, kind, t, ph, side, fig_h)


# --------------------------------------------------------------------------- clima y luz: niebla, tormenta, nieve y luces que parpadean
FX_WORDS = {"fog": "fog", "foggy": "fog", "mist": "fog", "misty": "fog", "haze": "fog", "storm": "storm", "stormy": "storm",
            "thunder": "storm", "thunderstorm": "storm", "lightning storm": "storm", "snowing": "snow", "snowfall": "snow",
            "blizzard": "snow", "snowstorm": "snow", "flicker": "flicker", "flickering": "flicker", "flickering lights": "flicker",
            "lights flicker": "flicker", "power cut": "flicker", "blackout": "flicker"}


def fx_setup(fx: set, W: int, H: int, rnd: random.Random, seconds: float) -> dict:
    from PIL import ImageFilter
    st = {"fx": set(fx), "W": W, "H": H}
    if "fog" in fx:
        lw = int(W * 2)
        fog = Image.new("RGBA", (lw, H), (0, 0, 0, 0))
        fd = ImageDraw.Draw(fog)
        for _ in range(26):
            cx, cy = rnd.uniform(0, lw), rnd.uniform(H * 0.45, H * 1.05)
            rx, ry = rnd.uniform(W * 0.15, W * 0.35), rnd.uniform(H * 0.06, H * 0.14)
            fd.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(214, 220, 226, rnd.randint(70, 120)))
        st["fog"] = fog.filter(ImageFilter.GaussianBlur(H * 0.04))
        st["fog_v"] = W * rnd.uniform(0.04, 0.08)
    if "storm" in fx:
        st["drops"] = [(rnd.uniform(0, W * 1.3), rnd.uniform(0, H), rnd.uniform(0.8, 1.3)) for _ in range(160)]
        st["flash"] = sorted(rnd.uniform(0.4, max(0.5, seconds - 0.3)) for _ in range(max(1, int(seconds / 3))))
        st["bolt"] = [(rnd.uniform(0.2, 0.8) * W, 0)]
        for k in range(1, 7):
            st["bolt"].append((st["bolt"][-1][0] + rnd.uniform(-0.05, 0.05) * W, H * 0.06 * k))
    if "snow" in fx:
        st["flakes"] = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(0.5, 1.2), rnd.uniform(0, 6.28)) for _ in range(130)]
    if "flicker" in fx:
        offs, t = [], rnd.uniform(0.3, 1.0)
        while t < seconds:
            n = rnd.randint(1, 3)
            for _ in range(n):
                dur = rnd.uniform(0.05, 0.14)
                offs.append((t, t + dur, rnd.uniform(0.25, 0.5)))
                t += dur + rnd.uniform(0.05, 0.12)
            t += rnd.uniform(1.2, 2.6)
        st["off"] = offs
    return st


def fx_apply(frame: Image.Image, st: dict, t: float) -> Image.Image:
    W, H = st["W"], st["H"]
    fx = st["fx"]
    mode = frame.mode
    if "storm" in fx:
        frame = Image.blend(frame, Image.new(mode, frame.size, (20, 26, 44)), 0.28)
        d = ImageDraw.Draw(frame)
        wd = max(1, int(H / 600))
        for (rx, ry, sp_) in st["drops"]:
            yy = (ry + H * 2.2 * sp_ * t) % H
            xx = (rx - yy * 0.25) % (W * 1.3) - W * 0.15
            d.line((xx, yy, xx - H * 0.012, yy + H * 0.045 * sp_), fill=(180, 190, 214), width=wd)
        for ft in st["flash"]:
            dt = t - ft
            if 0 <= dt < 0.22:
                k = 0.75 if dt < 0.06 or 0.11 < dt < 0.15 else 0.25
                frame = Image.blend(frame, Image.new(mode, frame.size, (236, 240, 255)), k)
                if dt < 0.15:
                    ImageDraw.Draw(frame).line(st["bolt"], fill=(255, 255, 240), width=max(2, int(H / 180)), joint="curve")
    if "snow" in fx:
        d = ImageDraw.Draw(frame)
        for (sx, sy, sp_, ph) in st["flakes"]:
            yy = (sy + H * 0.12 * sp_ * t) % H
            xx = (sx + math.sin(t * 1.4 + ph) * W * 0.012) % W
            r = H * 0.004 * sp_
            d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=(250, 252, 255))
    if "fog" in fx:
        fog = st["fog"]
        ox = int((st["fog_v"] * t) % (fog.width - W))
        layer = fog.crop((ox, 0, ox + W, H))
        base = frame.convert("RGBA")
        base.alpha_composite(layer)
        frame = base.convert(mode)
    if "flicker" in fx:
        for (a, b, k) in st["off"]:
            if a <= t < b:
                frame = Image.blend(frame, Image.new(mode, frame.size, (0, 0, 0)), 1 - k)
                break
    return frame
for _w in ("thumb", "thumbs up", "thumbs-up", "thumb up"):
    POSE_WORDS.setdefault(_w, "thumbs")
