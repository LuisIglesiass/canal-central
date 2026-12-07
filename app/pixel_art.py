"""Datos del estilo «Pixel RPG»: paleta limitada, fuente de píxeles propia (5x7) y sprites de objetos dibujados a mano
como texto. Cada carácter es un píxel; «.» es transparente. Los sprites se dibujan sin contorno: el motor
(pixel.py) les añade el contorno oscuro de 1 px al cargarlos, como en los juegos de 16 bits.

Teclas «1» «2» «3» «4» = rampa de color recoloreable (claro, medio, oscuro, brillo): así un mismo dibujo sirve
para la poción roja, azul o verde, o para las gemas de cada color."""
from __future__ import annotations

# --------------------------------------------------------------------------- paleta
PAL = {
    "k": (14, 10, 22),     # contorno
    "K": (34, 26, 46),     # casi negro
    "w": (250, 246, 236),  # blanco cálido
    "W": (196, 190, 210),  # gris claro
    "g": (132, 126, 152),  # gris
    "G": (80, 74, 100),    # gris oscuro
    "y": (255, 230, 120),  # oro claro
    "Y": (246, 182, 52),   # oro
    "o": (190, 112, 36),   # oro oscuro
    "O": (112, 62, 30),    # bronce
    "r": (244, 92, 82),    # rojo claro
    "R": (190, 38, 58),    # rojo
    "m": (112, 24, 50),    # granate
    "p": (248, 156, 176),  # rosa
    "P": (212, 98, 136),   # rosa oscuro
    "v": (170, 112, 214),  # morado claro
    "V": (108, 60, 150),   # morado
    "u": (62, 34, 94),     # morado profundo
    "b": (110, 176, 246),  # azul claro
    "B": (56, 100, 206),   # azul
    "n": (34, 48, 112),    # azul marino
    "c": (120, 236, 232),  # cian
    "C": (40, 152, 164),   # verde azulado
    "l": (140, 226, 104),  # verde claro
    "L": (60, 164, 76),    # verde
    "e": (30, 92, 62),     # verde oscuro
    "s": (252, 214, 170),  # piel clara
    "S": (222, 160, 118),  # piel
    "d": (150, 96, 70),    # piel oscura
    "t": (200, 136, 78),   # madera clara
    "T": (136, 82, 48),    # madera
    "h": (84, 50, 36),     # madera oscura
    "f": (255, 246, 176),  # fuego claro
    "F": (255, 164, 50),   # fuego
    "x": (228, 72, 32),    # fuego rojo
    "z": (238, 230, 206),  # hueso / pergamino
    "Z": (176, 164, 142),  # hueso en sombra
    "i": (214, 238, 255),  # hielo
}
OUTLINE = PAL["k"]
DARK = (10, 7, 18)  # hacia donde oscurece la luz (morado casi negro, nunca negro puro)

RAMPS = {  # (claro, medio, oscuro, brillo)
    "red": ((244, 92, 82), (190, 38, 58), (112, 24, 50), (255, 200, 190)),
    "blue": ((110, 176, 246), (56, 100, 206), (34, 48, 112), (220, 240, 255)),
    "green": ((140, 226, 104), (60, 164, 76), (30, 92, 62), (220, 255, 200)),
    "purple": ((170, 112, 214), (108, 60, 150), (62, 34, 94), (232, 210, 255)),
    "gold": ((255, 230, 120), (246, 182, 52), (190, 112, 36), (255, 252, 220)),
    "cyan": ((150, 246, 240), (40, 170, 180), (24, 92, 110), (240, 255, 255)),
    "pink": ((252, 186, 200), (232, 112, 150), (150, 54, 96), (255, 236, 242)),
    "orange": ((255, 188, 96), (230, 116, 40), (140, 58, 30), (255, 236, 200)),
    "grey": ((206, 200, 220), (132, 126, 152), (72, 66, 92), (250, 250, 255)),
    "white": ((250, 246, 236), (206, 198, 214), (130, 122, 150), (255, 255, 255)),
    "brown": ((200, 136, 78), (136, 82, 48), (84, 50, 36), (236, 190, 140)),
    "black": ((84, 76, 104), (46, 38, 62), (24, 18, 34), (150, 140, 170)),
    "bone": ((238, 230, 206), (176, 164, 142), (110, 100, 86), (255, 255, 240)),
    "teal": ((110, 220, 190), (40, 150, 130), (20, 84, 80), (220, 255, 245)),
}

# --------------------------------------------------------------------------- fuente de píxeles 5x7 (+2 de descendente)
_U = """
A .###. #...# #...# ##### #...# #...# #...#
B ####. #...# #...# ####. #...# #...# ####.
C .###. #...# #.... #.... #.... #...# .###.
D ####. #...# #...# #...# #...# #...# ####.
E ##### #.... #.... ####. #.... #.... #####
F ##### #.... #.... ####. #.... #.... #....
G .###. #...# #.... #.### #...# #...# .####
H #...# #...# #...# ##### #...# #...# #...#
I ### .#. .#. .#. .#. .#. ###
J ..### ...#. ...#. ...#. #..#. #..#. .##..
K #...# #..#. #.#.. ##... #.#.. #..#. #...#
L #.... #.... #.... #.... #.... #.... #####
M #...# ##.## #.#.# #.#.# #...# #...# #...#
N #...# ##..# #.#.# #..## #...# #...# #...#
O .###. #...# #...# #...# #...# #...# .###.
P ####. #...# #...# ####. #.... #.... #....
Q .###. #...# #...# #...# #.#.# #..#. .##.#
R ####. #...# #...# ####. #.#.. #..#. #...#
S .#### #.... #.... .###. ....# ....# ####.
T ##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..
U #...# #...# #...# #...# #...# #...# .###.
V #...# #...# #...# #...# #...# .#.#. ..#..
W #...# #...# #...# #.#.# #.#.# #.#.# .#.#.
X #...# #...# .#.#. ..#.. .#.#. #...# #...#
Y #...# #...# .#.#. ..#.. ..#.. ..#.. ..#..
Z ##### ....# ...#. ..#.. .#... #.... #####
0 .###. #...# #..## #.#.# ##..# #...# .###.
1 .#. ##. .#. .#. .#. .#. ###
2 .###. #...# ....# ...#. ..#.. .#... #####
3 ####. ....# ....# .###. ....# ....# ####.
4 ...#. ..##. .#.#. #..#. ##### ...#. ...#.
5 ##### #.... ####. ....# ....# #...# .###.
6 .###. #.... #.... ####. #...# #...# .###.
7 ##### ....# ...#. ..#.. .#... .#... .#...
8 .###. #...# #...# .###. #...# #...# .###.
9 .###. #...# #...# .#### ....# ....# .###.
. . . . . . . #
! # # # # # . #
? .###. #...# ....# ...#. ..#.. ..... ..#..
: . . # . . # .
' # # . . . . .
" #.# #.# ... ... ... ... ...
- .... .... .... #### .... .... ....
+ ..... ..#.. ..#.. ##### ..#.. ..#.. .....
= .... .... #### .... #### .... ....
/ ....# ...#. ...#. ..#.. .#... .#... #....
% ##..# ##..# ...#. ..#.. .#... #..## #..##
$ ..#.. .#### #.#.. .###. ..#.# ####. ..#..
€ ..### .#... ####. .#... ####. .#... ..###
£ ..##. .#..# .#... ###.. .#... .#... #####
# .#.#. ##### .#.#. .#.#. .#.#. ##### .#.#.
& .##.. #..#. #.#.. .#... #.#.# #..#. .##.#
( .# #. #. #. #. #. .#
) #. .# .# .# .# .# #.
* ..... #.#.# .###. ##### .###. #.#.# .....
@ .###. #...# #.### #.#.# #.### #.... .###.
< ...# ..#. .#.. #... .#.. ..#. ...#
> #... .#.. ..#. ...# ..#. .#.. #...
_ .... .... .... .... .... .... ####
x ..... ..... #...# .#.#. ..#.. .#.#. #...#
"""
_L = """
a ..... ..... .###. ....# .#### #...# .####
b #.... #.... ####. #...# #...# #...# ####.
c .... .... .### #... #... #... .###
d ....# ....# .#### #...# #...# #...# .####
e ..... ..... .###. #...# ##### #.... .###.
f .## #.. ### #.. #.. #.. #..
g ..... ..... .#### #...# #...# #...# .#### ....# .###.
h #.... #.... ####. #...# #...# #...# #...#
i # . # # # # #
j ..# ... ..# ..# ..# ..# ..# #.# .#.
k #... #... #..# #.#. ##.. #.#. #..#
l #. #. #. #. #. #. .#
m ..... ..... ##.#. #.#.# #.#.# #.#.# #.#.#
n ..... ..... ####. #...# #...# #...# #...#
o ..... ..... .###. #...# #...# #...# .###.
p ..... ..... ####. #...# #...# #...# ####. #.... #....
q ..... ..... .#### #...# #...# #...# .#### ....# ....#
r .... .... #.## ##.. #... #... #...
s ..... ..... .#### #.... .###. ....# ####.
t .#.. .#.. #### .#.. .#.. .#.. ..##
u ..... ..... #...# #...# #...# #...# .####
v ..... ..... #...# #...# #...# .#.#. ..#..
w ..... ..... #...# #...# #.#.# #.#.# .#.#.
y ..... ..... #...# #...# #...# #...# .#### ....# .###.
z ..... ..... ##### ...#. ..#.. .#... #####
, .. .. .. .. .. .# .# #.
; . . # . . # # #
"""


def _parse_font() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for block in (_U, _L):
        for line in block.strip().splitlines():
            ch, *rows = line.split(" ")
            rows = [r for r in rows if r]
            w = max(len(r) for r in rows)
            rows = [r.ljust(w, ".") for r in rows] + ["." * w] * (9 - len(rows))
            out[ch] = rows[:9]
    up = dict(out)
    out["x"] = up["x"]  # «x» minúscula = la del bloque de mayúsculas (sirve también como signo de multiplicar)
    # acentos (el canal es en inglés, pero los títulos pueden traer nombres)
    for base, acc in (("a", "á"), ("e", "é"), ("o", "ó"), ("u", "ú"), ("n", "ñ"), ("u", "ü"), ("a", "à"), ("e", "è")):
        rows = [list(r) for r in out[base]]
        w = len(rows[0])
        mid = w // 2
        if acc == "ñ":
            rows[0] = list((".##.#" + "." * w)[:w])
        elif acc == "ü":
            rows[0] = ["#" if x in (1, w - 2) else "." for x in range(w)]
        elif acc in ("à", "è"):
            rows[0] = ["#" if x == mid - 1 else "." for x in range(w)]
        else:
            rows[0] = ["#" if x == mid + 1 else "." for x in range(w)]
        out[acc] = ["".join(r) for r in rows]
    out["í"] = [".#", "#.", ".#", ".#", ".#", ".#", ".#", "..", ".."]
    out["ç"] = out["c"][:7] + ["..#.", ".#.."]
    out[" "] = ["..."] * 9
    for a, b in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'), ("–", "-"), ("—", "-"), ("×", "x")):
        out[a] = out[b]
    return out


FONT = _parse_font()
FONT_UPPER_ONLY = {k: v for k, v in FONT.items()}


def text_width(s: str, scale: int = 1) -> int:
    w = 0
    for ch in s:
        g = FONT.get(ch) or FONT.get(ch.upper()) or FONT["?"]
        w += (len(g[0]) + 1) * scale
    return max(0, w - scale)


# --------------------------------------------------------------------------- objetos
# Cada entrada: (dibujo, rampa por defecto para las teclas 1-4 o None)
SPR: dict[str, tuple[str, str | None]] = {}


def _s(name: str, art: str, ramp: str | None = None) -> None:
    SPR[name] = (art.strip("\n"), ramp)


_s("chest", """
..TTTTTTTTTT..
.TttttttttttT.
TttYttttttYttT
TttYttttttYttT
YYYYYYYYYYYYYY
ThhYhhyyhhYhhT
ThhYhhooyhYhhT
ThhYhhhhhhYhhT
ThhYhhhhhhYhhT
TTTYTTTTTTYTTT
""")
_s("chest open", """
..TTTTTTTTTT..
.ThhhhhhhhhhT.
ThhhhhhhhhhhhT
YYYYYYYYYYYYYY
.y.Y.yY.y.Y.y.
YyYyYYyYyyYYyY
YYYYYYYYYYYYYY
ThhYhhooyhYhhT
ThhYhhhhhhYhhT
ThhYhhhhhhYhhT
TTTYTTTTTTYTTT
""")
_s("mimic", """
..TTTTTTTTTT..
.TttttttttttT.
TtYtrrttrrtYtT
TtYtrkttrktYtT
YYYYYYYYYYYYYY
w.w.w.w.w.w.w.
mmmmrrrrrmmmmm
mmmrrrrrrrmmmm
w.w.w.w.w.w.w.
YYYYYYYYYYYYYY
ThhYhhhhhhYhhT
TTTYTTTTTTYTTT
""")
_s("money bag", """
....O..O....
.....OO.....
....tTTt....
.....TT.....
...tttttt...
..ttttttTT..
.tttyyytttT.
.ttyttttttT.
tttyyyttttTT
ttttttytttTT
tttyyyttttTT
.ttttttttTT.
..TTTTTTTT..
""")
_s("piggy bank", """
.....kkk.......
..pppppppp.....
.pppppppppppPP.
ppppppppppkpPPp
pppppppppppppPP
pppppppppppPPPP
.pppppppppppPP.
..PppppppppPP..
..PP.PP..PP.PP.
""")
_s("sword", """
..w..
.wWg.
.wWg.
.wWg.
.wWg.
.wWg.
.wWg.
.wWg.
oYyYo
..T..
..T..
.yYy.
""")
_s("shield", """
YYYYYYYYYY
Y11111122Y
Y11yyy122Y
Y1yYoYy22Y
Y11yyy122Y
Y11111222Y
.Y111122Y.
.Y112222Y.
..Y1222Y..
...Y22Y...
....YY....
""", "blue")
_s("key", """
.YYYY.......
YY..YYYYYYYY
YY..YYoooYoY
.YYYY....Y.Y
""")
_s("scroll", """
TttttttttttT
.zzzzzzzzzz.
.zGGGGGzzzz.
.zzzzzzzzzz.
.zGGGGGGGzz.
.zzzzzzzzzz.
.zGGGGzzRRz.
.zzzzzzzRRz.
TttttttttttT
""")
_s("map", """
zzzzzzzzzzzzz
zZzzzzzzzzzZz
zzGzGzzzzzzzz
zzzzzzGzzRzRz
zzLLzzzGzzRzz
zLLLLzzzzRzRz
zzLLzzzzzzzzz
zzzzzzzBBBzzz
zZzzzzBBBBBZz
zzzzzzzzzzzzz
""")
_s("book", """
.111111111.
1222222223w
1222yy2223w
122y22y223w
1222yy2223w
1222222223w
1222222223w
1222222223w
.33333333ww
..wwwwwwww.
""", "red")
_s("potion", """
...TT...
...TT...
..wiiw..
...ii...
..i11i..
.i1411i.
i114111i
i111112i
i122222i
.i2222i.
..iiii..
""", "red")
_s("gem", """
..44122..
.4112223.
411122233
.3122233.
..31223..
...323...
....3....
""", "red")
_s("crown", """
.Y...Y...Y.
.YY.YYY.YY.
.YYYYYYYYY.
.YyYrYbYyY.
.YYYYYYYYY.
.ooooooooo.
""")
_s("ring", """
...cc...
..cwcc..
...cc...
..YYYY..
.Y....Y.
Y......Y
Y......Y
.Y....Y.
..YYYY..
""")
_s("hourglass", """
TTTTTTTT
.i.....i
.iyyyyi.
..iyyi..
...iy...
...yi...
..iyyi..
.iyyyyi.
.iyyyyyi
TTTTTTTT
""")
_s("scale", """
.....Y.....
..YYYYYYY..
.Y...Y...Y.
.Y...Y...Y.
Y.Y..Y..Y.Y
YYY..Y..YYY
.....Y.....
.....Y.....
...YYYYY...
..ooooooo..
""")
_s("candle", """
..f..
.fFf.
..x..
..K..
.www.
.wwW.
.wwW.
.wwW.
.wwW.
YYYYY
""")
_s("lantern", """
..YY..
.Y..Y.
YYYYYY
YfffFY
YfffFY
YFFFxY
YYYYYY
.oooo.
""")
_s("torch", """
.f.
fFf
FxF
.h.
.T.
.T.
.T.
.T.
""")
_s("skull", """
..zzzzzz..
.zzzzzzzz.
zzzzzzzzzZ
zkkzzzkkzZ
zkkzzzkkzZ
zzzzkzzzzZ
.zzzzzzzZ.
..zwzwzZ..
..zZzZzZ..
""")
_s("heart", """
.rR..rR.
rrrRrrrR
rwrrrrrR
rrrrrrRR
.rrrrRR.
..rrRR..
...RR...
""")
_s("heart empty", """
.GG..GG.
GKKGGKKG
GKKKKKKG
GKKKKKKG
.GKKKKG.
..GKKG..
...GG...
""")
_s("broken heart", """
.rR..rR.
rrrR.rrR
rwrr.rRR
rrr.rrRR
.rrr.RR.
..r.RR..
...RR...
""")
_s("star", """
....y....
....y....
...yYy...
yyyyYyyyy
.yYYYYYo.
..yYYYo..
..yYoYo..
.yYo.oYo.
.yo...oo.
""")
_s("fire", """
....f.....
...fF..f..
..fFF.fF..
.fFFxFFF..
.FFxxxFFf.
fFxxfxxFF.
FFxffFxxF.
FxxfffxxF.
.Fxxffxx..
..FFxxF...
""")
_s("bomb", """
.......f.
......fF.
.....T...
....T....
..KKKK...
.KKKKKK..
KKwKKKKK.
KwKKKKKK.
KKKKKKKK.
.KKKKKK..
..KKKK...
""")
_s("lightning", """
.....yyY
....yyY.
...yyY..
..yyYYYY
.yyyyyY.
....yY..
...yY...
..yY....
.yY.....
""")
_s("dice", """
wwwwwwww
wKwwwwKW
wwwwwwwW
wwwKwwwW
wwwwwwwW
wKwwwwKW
wWWWWWWW
""")
_s("cards", """
...wwwwww
..wwrwwwW
.wwwwwwwW
wwwwww.wW
wwKwwwwwW
wKKKwwwW.
wwKwwwwW.
wwwwwwwW.
.WWWWWW..
""")
_s("trophy", """
YYYYYYYYYY
YyyyYYYYoY
YyYYYYYYoY
.yYYYYYYo.
.YYYYYYYo.
..YYYYYo..
....Yo....
....Yo....
...YYYo...
..TTTTTT..
..TTTTTT..
""")
_s("medal", """
.R....b.
..R..b..
...Rb...
...YY...
..YyYY..
.YyYYYo.
.YYYYYo.
..YYoo..
""")
_s("flag", """
T1111111
T1112111
T1122211
T1112111
T1111111
T.......
T.......
T.......
T.......
T.......
""", "red")
_s("house", """
......RR......
.....RRRR..hh.
....RRRRRR.hh.
...RRRRRRRRRh.
..RRRRRRRRRRR.
.RRRRRRRRRRRRR
mmmmmmmmmmmmmm
.tttttttttttt.
.ttbbttttbbtt.
.ttbbtTTtbbtt.
.tttttThtttt..
.tttttTTtttt..
.TTTTTTTTTTTT.
""")
_s("castle", """
.g.g......g.g.....
.ggg......ggg.....
.gWg.g.g.gWWg.g.g.
.gWgggggggWWggggg.
.gWgWWWWWWWWgWWWg.
.gggWKWWKWWWgWKWg.
.gWgWKWWKWWWgWKWg.
.gWgWWWWWWWWgWWWg.
.gWgWWWKKWWWgWWWg.
.gWgWWKKKKWWgWWWg.
.gWgWWKKKKWWgWWWg.
GGGGGGGGGGGGGGGGGG
""")
_s("tent", """
......R.......
.....RrR......
....RrrrR.....
...RrrrrrR....
..RrrrKrrrR...
.RrrrKKKrrrR..
RrrrKKKKKrrrR.
""")
_s("cart", """
tttttttttt...
tTTTTTTTTt...
tTyYyYyYTt...
tTTTTTTTTt...
ttttttttttTTT
.hh....hh....
hTTh..hTTh...
.hh....hh....
""")
_s("mushroom", """
..rrrrrr..
.rrwrrrrr.
rrwwrrrwrr
rrrrrrwwrr
RRRRRRRRRR
...zzzz...
...zzzz...
...zzzZ...
""")
_s("apple", """
....T.L.
....TL..
..rrTrr.
.rwrrrrR
.rrrrrrR
.rrrrrRR
..rrrRR.
...RRR..
""")
_s("bread", """
..tttttt..
.ttytytytT
ttttttttTT
tTTTTTTTTT
.hhhhhhhh.
""")
_s("ham", """
...rrrrr...
..rrprrrr..
.rrrrrrrR..
.rrrrrrRR..
..rrrrRR...
...RRRzz...
.......zzz.
........zz.
""")
_s("beer", """
.wwwwww..
wwwwwwww.
yyYYYYYTT
yYYYYYYT.T
yYYYYYYT.T
yYYYYYYTTT
yYYYYYYT..
TTTTTTTT..
""")
_s("spikes", """
.w...w...w...w.
.W...W...W...W.
wWg.wWg.wWg.wWg
wWg.wWg.wWg.wWg
GGGGGGGGGGGGGGG
""")
_s("ladder", """
T....T
TTTTTT
T....T
T....T
TTTTTT
T....T
T....T
TTTTTT
T....T
T....T
TTTTTT
T....T
""")
_s("door", """
..TTTTTT..
.TttttttT.
TtthttthtT
TtthttthtT
TtthttthtT
TtthttthYT
TtthttthtT
TtthttthtT
TtthttthtT
TTTTTTTTTT
""")
_s("bed", """
T.............
Tww...........
Twwwbbbbbbbbbb
Twwbbbbbbbbbbb
TTTTTTTTTTTTTT
TT..........TT
""")
_s("anvil", """
GGGGGGGGGGG.
gWWWWWWWWWgGG
.gggggggggG..
...gggggG....
...ggggG.....
..gggggggG...
.GGGGGGGGGG..
""")
_s("hammer", """
GGGGGG
gWWWWG
gWWWWG
GGTTGG
..Th..
..Th..
..Th..
..Th..
..Th..
""")
_s("pickaxe", """
.GGGGGGG.
GWW.T..WG
G...T...G
....T....
....T....
....T....
....T....
....T....
""")
_s("axe", """
..GGGG.
.GWWWWG
GWWWTWG
GWWWTG.
.GG.T..
....T..
....T..
....T..
....T..
""")
_s("staff", """
.ccc.
cwccC
ccccC
.CCC.
..T..
..T..
..T..
..T..
..T..
..T..
..T..
..T..
""")
_s("orb", """
..cccc..
.cwwcccC
cwwcccCC
cwcccCCC
cccccCCC
.ccCCCC.
..CCCC..
.TTTTTT.
TTttttTT
""")
_s("calculator", """
GGGGGGGG
GLLLLLLG
GLeeLeLG
GLLLLLLG
GGGGGGGG
GWgWgWgG
GGGGGGGG
GWgWgWgG
GGGGGGGG
GWgWgrgG
GGGGGGGG
""")
_s("phone", """
KKKKKK
KbbbbK
KbwbbK
KbbbbK
KbbbbK
KbbbbK
KbbbbK
KKKKKK
KKgKKK
""")
_s("laptop", """
..GGGGGGGG..
..GbbbbbbG..
..GbwbbbbG..
..GbbbbbbG..
..GbbbbbbG..
..GGGGGGGG..
WWWWWWWWWWWW
gggggggggggg
""")
_s("receipt", """
wwwwwww
wGGGGww
wwwwwww
wGGwGGw
wwwwwww
wGGwGGw
wwwwwww
wGGGwRw
wwwwwww
w.w.w.w
""")
_s("credit card", """
YYYYYYYYYYYY
YyyyyyyyyyyY
YyoyyyyyyyyY
YyooyyyyyyyY
YyyyyyyyyyyY
YyOOyOOyOOyY
YYYYYYYYYYYY
""")
_s("cash", """
LLLLLLLLLLLL
LlllllllllLL
LlLlllLLlLlL
LlllLLyLlllL
LlllLyLLlllL
LlLllLLllLlL
LlllllllllLL
LLLLLLLLLLLL
""")
_s("wallet", """
.hhhhhhhhhh.
hTTTTTTTTTTh
hTTTTTTTTTTh
hTTTTTTYYYYh
hTTTTTTYooYh
hTTTTTTYYYYh
hTTTTTTTTTTh
.hhhhhhhhhh.
""")
_s("bank", """
......Y......
....YYYYY....
..YYYYyYYYY..
YYYYYYYYYYYYY
.wwwwwwwwwww.
.wW.wW.wW.wW.
.wW.wW.wW.wW.
.wW.wW.wW.wW.
.wW.wW.wW.wW.
WWWWWWWWWWWWW
ggggggggggggg
""")
_s("shop", """
RwRwRwRwRwRw
RwRwRwRwRwRw
.RRwwRRwwRR.
.T........T.
.T.Y.y.L..T.
.TttttttttT.
.TtTTTTTTtT.
.TtttttttttT
""")
_s("price tag", """
.YYYYYYY.
YYYYYYYYY
YkkYYYYYY
YkkYYYYYY
YYYYYYYYY
.YYYYYYYY
..YYYYYYY
...YYYYYY
""")
_s("percent", """
yy....yy
yy...yy.
....yy..
...yy...
..yy....
.yy...yy
yy....yy
""")
_s("arrow up", """
....l....
...lll...
..lllll..
.lllllll.
lllLlLlll
...lll...
...lll...
...lll...
...LLL...
""")
_s("arrow down", """
...rrr...
...rrr...
...rrr...
...rrr...
rrrRrRrrr
.rrrrrrR.
..rrrrR..
...rrR...
....R....
""")
_s("check", """
.......ll
......llL
.....llL.
ll..llL..
lllllL...
.lllL....
..lL.....
""")
_s("cross", """
rr....rr
rrr..rrR
.rrrrrR.
..rrrR..
..rrrR..
.rrRRrR.
rrR..rrR
rR....RR
""")
_s("question", """
.yyyyy.
yyYYYyy
YY...yy
....yyY
...yyY.
...yY..
.......
...yy..
...YY..
""")
_s("exclamation", """
.yyy.
.yyY.
.yyY.
.yyY.
.yYY.
..Y..
.....
.yyY.
.YYY.
""")
_s("clock", """
..YYYYY..
.YwwwwwY.
YwwwKwwwY
YwwwKwwwY
YwwwKKKwY
YwwwwwwwY
YwwwwwwwY
.YwwwwwY.
..YYYYY..
""")
_s("calendar", """
.R.....R.
RRRRRRRRR
RRRRRRRRR
wwwwwwwww
wGwGwGwGw
wwwwwwwww
wGwGwRRww
wwwwwRRww
wGwGwwwww
""")
_s("lightbulb", """
..yyyy..
.yffffy.
yffwfffy
yfwffffy
yffffffy
.yffffy.
..yYYy..
..gWWg..
..gWWg..
...gg...
""")
_s("lock", """
..gggg..
.g....g.
.g....g.
.g....g.
YYYYYYYY
YyyyyyyY
YyyKKyyo
YyyKKyyo
YyyyKyyo
YyyyyyyO
.oooooo.
""")
_s("chain", """
.gg...gg...gg.
g..g.gWWg.g..g
g..gggWWggg..g
.gg...gg...gg.
""")
_s("coin stack", """
.yyyyyy.
YYYYYYYo
.yyyyyy.
YYYYYYYo
.yyyyyy.
YYYYYYYo
.yyyyyy.
YYYYYYYo
.oooooo.
""")
_s("gold pile", """
.......yy.......
.....yyYYyy.....
....yYYyYYYy....
...yYyYYYYyYy...
..yYYYYyYYYYYo..
.yYyYYYYYYyYYYo.
yYYYYyYYYYYYyYYo
oooooooooooooooo
""")
_s("bat", """
k..........k
kk..V..V..kk
kVk.VVVV.kVk
kVVkVyVyVkVk
.kVVVVVVVVk.
..kkVVVVkk..
.....VV.....
""")
_s("bat2", """
............
....V..V....
....VVVV....
kkkkVyVyVkkk
kVVVVVVVVVVk
.kkVVVVVVkk.
...k.VV.k...
""")
_s("rat", """
...........
.gg........
gWgggggg...
ggkgggggg..
pgggggggggG
.gggggggG.G
..g.g..g..G
""")
_s("ghost", """
...wwwww...
..wwwwwwwW.
.wwwwwwwwwW
.wwkwwkwwwW
.wwkwwkwwwW
.wwwwwwwwwW
.wwwwkkwwwW
.wwwwwwwwwW
.wwwwwwwwWW
.wW.wwW.wW.
.W...W...W.
""")
_s("envelope", """
wwwwwwwwwwww
wWwwwwwwwwWw
wwWwwwwwwWww
wwwWwwwwWwww
wwwwWRRWwwww
wwwwwRRwwwww
wwwwwwwwwwww
WWWWWWWWWWWW
""")
_s("hp bar", """
rR.rR.rR.GG.
rrRrrRrrRGKG
.rR.rR.rR.G.
""")
_s("signpost", """
TTTTTTTTT.
TtttttttTT
TtGGGGGtTTT
TtttttttTT
TTTTTTTTT.
....T.....
....T.....
....T.....
...TTT....
""")
_s("barrel", """
.hTTTTTh.
hTtttttTh
GGGGGGGGG
hTtttttTh
hTtttttTh
GGGGGGGGG
hTtttttTh
.hTTTTTh.
""")
_s("crate", """
TTTTTTTTT
TttttthtT
TtTttttTT
TttTthtTT
TtttTttTT
TtthtTtTT
TtTttttTT
TTTTTTTTT
""")
_s("tombstone", """
..gggggg..
.gWWWWWWg.
gWWWWWWWWG
gWWGWWGWWG
gWWWWWWWWG
gWWGGGGWWG
gWWWWWWWWG
gWWWWWWWWG
GGGGGGGGGG
""")
_s("crystal", """
...c...
..ccC..
..cwC..
.ccwCC.
.cccCC.
cccCCCC
.CCCCC.
""")
_s("cauldron", """
..l.ll.l...
.lllllllll.
KKKKKKKKKKK
KGGKKKKKKGK
KGKKKKKKKKK
KKKKKKKKKKK
.KKKKKKKKK.
..KK...KK..
""")
_s("contract", """
zzzzzzzzz
zGGGGGGzz
zzzzzzzzz
zGGGGGzzz
zzzzzzzzz
zGGGGGGGz
zzzzzzzzz
zzzzzRRzz
zGGGzRRzz
zzzzzzzzz
""")
_s("banner", """
1111111
1222221
12y2y21
12yyy21
122y221
1222221
1222221
12.2.21
1.....1
""", "purple")
_s("chart up", """
GGGGGGGGGGGGG
GKKKKKKKKKKlG
GKKKKKKKKKlKG
GKKKKKKKKlKKG
GKKKKlKKlKKKG
GKKKlKlKlKKKG
GKKlKKKlKKKKG
GKlKKKKKKKKKG
GlKKKKKKKKKKG
GGGGGGGGGGGGG
""")
_s("chart down", """
GGGGGGGGGGGGG
GrKKKKKKKKKKG
GKrKKKKKKKKKG
GKKrKKKrKKKKG
GKKKrKrKrKKKG
GKKKKrKKKrKKG
GKKKKKKKKKrKG
GKKKKKKKKKKrG
GKKKKKKKKKKKr
GGGGGGGGGGGGG
""")
_s("thumbs up", """
....yY...
...yyY...
...yYY...
yyyyyyyy.
YyyyyyyyY
YyyyyyyYY
YyyyyyyY.
YyyyyyYY.
.YYYYYY..
""")
_s("thumbs down", """
.YYYYYY..
YyyyyyYY.
YyyyyyyY.
YyyyyyyYY
YyyyyyyyY
yyyyyyyy.
...yYY...
...yyY...
....yY...
""")
_s("sparkles", """
...y.......
...y.......
.yyfyy..y..
...y....y..
...y..yyfyy
........y..
..y.....y..
.yfy.......
..y........
""")
_s("boom", """
.y...y..y...
..yy.yy.y.y.
.yyFFyyFyy..
..yFFxxFFyy.
yyFxxwwxFFy.
.yFxwwwwxFy.
..yFxwwxFFyy
.yyFFxxFFy..
..y.yFFyy.y.
.y..y..y..y.
""")
_s("warning", """
.....y.....
....yyY....
....yKY....
...yyKYY...
...yyKYY...
..yyyyyYY..
..yyyKyyY..
.yyyyyyyYY.
YYYYYYYYYYY
""")
_s("hundred", """
.r..rrr..rrr.
rr.r...rr...r
.r.r...rr...r
.r.r...rr...r
.r.r...rr...r
rrr.rrr..rrr.
.............
rrrrrrrrrrrr.
.rrrrrrrrrrr.
""")
_s("zzz", """
.....bbbb
.......b.
......b..
.....bbbb
bbb......
..b......
.b.......
bbb......
""")
_s("speech", """
.wwwwwwwww.
wwwwwwwwwwW
wwKwwKwwKwW
wwwwwwwwwwW
.wwwwwwwwW.
..ww..WWW..
..w........
""")
_s("dragon egg", """
...vvvv...
..vvvwvv..
.vvvvvwvV.
.vVvvvvvV.
vvvvVvvvvV
vvvvvvVvvV
vVvvvvvvVV
.vvvVvvvV.
..VVVVVV..
""")
_s("portal", """
...vvvvv...
.vvVVVVVvv.
vvVuuuuuVvv
vVuuKKKuuVv
vVuKKvKKuVv
vVuKvKvKuVv
vVuKKvKKuVv
vVuuKKKuuVv
vvVuuuuuVvv
.vvVVVVVvv.
...vvvvv...
""")

# objetos dibujados por código en pixel.py (no aparecen arriba): coin, emoji *, money rain, gem/potion de colores
PROC_PROPS = {"coin"}


# --------------------------------------------------------------------------- ampliación: más objetos
_s("gold bar", """
...yyyyyyyy.
..yyyyyyyyY.
.yYYYYYYYYoo
YYYYYYYYYYoo
YYYYYYYYYYo.
oooooooooo..
""")
_s("pearl", """
..www..
.wwwWW.
wwiwWWg
wwwwWWg
.wWWWg.
..ggg..
""")
_s("bell", """
...YY...
..yYYo..
.yYYYYo.
.yYYYYo.
.yYYYYo.
yYYYYYYo
oooooooo
...oo...
""")
_s("lute", """
.....hh..
....hTh..
...hT....
..TT.....
.tttt....
tttKtT...
ttKKtT...
tttttT...
.tTTT....
""")
_s("bow", """
..TT....
.T..w...
T....w..
T.....w.
T.....w.
T....w..
.T..w...
..TT....
""")
_s("arrow", """
.........gW
TTTTTTTTgWW
.........gW
r.r........
.r.........
""")
_s("amulet", """
Y.......Y
.Y.....Y.
..Y...Y..
...YYY...
..YcccY..
..YcwcY..
..YcccY..
...YYY...
""")
_s("rune", """
.gggggg.
gGGGGGGg
gGcGGcGg
gGGcGGGg
gGcGcGGg
gGGGGcGg
gGGGGGGg
.gggggg.
""")
_s("scepter", """
...r...
..rwr..
..yYy..
...Y...
...Y...
...o...
...Y...
...o...
...Y...
..yYo..
""")
_s("goblet", """
YyyyyyY
YyrrrrY
.YyyyY.
..YYo..
...Y...
...Y...
..YYY..
.ooooo.
""")
_s("quill", """
.......ww
......wwW
.....wwW.
....wwW..
...wwW...
..wWW....
.KW......
K........
""")
_s("abacus", """
TTTTTTTTTT
T.r.r.....
TgggggggggT
T.b.b.b...
TgggggggggT
T.y.......
TgggggggggT
TTTTTTTTTT
""")
_s("safe", """
GGGGGGGGGGG
GgggggggggG
GgWWWWWWWgG
GgW.YYY.WgG
GgW.YKY.WgG
GgW.YYY.WgG
GgWWWWWWWgG
GgggggggggG
GGGGGGGGGGG
.G.......G.
""")
_s("ledger", """
.RRRRRRRRR.
RRYYYYYYYRw
RRYmmmmmYRw
RRYYYYYYYRw
RRRRRRRRRRw
RRRRYYRRRRw
RRRRRRRRRRw
.wwwwwwwwww
""")
_s("wanted", """
zzzzzzzzzz
zKKKKKKKKz
zzzzzzzzzz
zzZsssZzzz
zzZsKsZzzz
zzzSSSzzzz
zzzzzzzzzz
zKKKzKKKKz
zzzzyyyzzz
zzzzzzzzzz
""")
_s("notice", """
TTTTTTTTTTTT
TzzzTzzzzzzT
TzKzTzKKKKzT
TzzzTzzzzzzT
TzKzTzKKKzzT
TTTTTzzzzzzT
TzzzzTTTTTTT
TzKKzTzzzzzT
TzzzzTzKKKzT
TTTTTTTTTTTT
..T......T..
""")
_s("anchor", """
...gg...
..g..g..
...gg...
gggggggg
...gg...
...gg...
g..gg..g
gg.gg.gg
.gggggg.
""")
_s("ship", """
.......w......
......ww......
.....www.R....
....wwwwRR....
...wwwwwww....
......T.......
hhhhhhhhhhhhh.
.TTTTTTTTTTTh.
..ttttttttth..
...bbbbbbbb...
""")
_s("fish", """
.....bb....
..bbbbbb..b
.bbwbbbbbbb
bbbbbbbbbB.
.BbbbbbbBBb
..BBBBBB..B
""")
_s("cheese", """
......yy
....yyYY
..yyYoYY
yyYYYYYY
YYoYYYoY
YYYYYYYY
oooooooo
""")
_s("wine", """
...gg...
...LL...
...LL...
..LLLL..
.LLLLLL.
.LwwwwL.
.LwRRwL.
.LwwwwL.
.LLLLLL.
""")
_s("cake", """
....f.....
....r.....
.wwwwwwww.
wrwwrwwrww
pppppppppp
pPPPPPPPPp
wwwwwwwwww
pppppppppp
PPPPPPPPPP
""")
_s("pie", """
..tttttt..
.tTtTtTtt.
ttttttttTt
tRRRRRRRRT
.TTTTTTTT.
""")
_s("egg", """
..ww..
.wwww.
wwwwwW
wwwwwW
wwwwWW
.wWWW.
""")
_s("carrot", """
.L.L..
..LL..
.FFF..
.FxF..
.FFF..
..Fx..
..F...
..x...
""")
_s("wheat", """
.y.y.y.
yYyYyYy
.YyYyY.
.yYyYy.
..YyY..
...L...
...L...
...L...
""")
_s("seed bag", """
...tt...
..tTTt..
...TT...
..tttt..
.ttLLtt.
ttLlLLtT
ttLLLLtT
.tttttT.
""")
_s("sapling", """
...L....
..lLl.L.
.lLLlLl.
..lL.L..
....T...
....T...
..hhhhh.
.hTTTTTh
""")
_s("money tree", """
...lyLl....
..lLlyLLl..
.lyLlLLyLl.
lLLyLlLlyLl
.lLlLyLLLl.
..lyLLlyl..
....TTT....
....TTT....
...hTTTh...
..hhhhhhh..
""")
_s("rocket", """
....w....
...wwW...
...wbW...
..wwwWW..
..wwwWW..
..wRRRW..
.RwwwWWR.
R.wwwWW.R
...FFF...
....x....
""")
_s("moon", """
..iiii..
.iiiiW..
iiiW....
iiiW....
iiiW....
iiiiW...
.iiiiiW.
..iiii..
""")
_s("sun", """
y...y...y
.y.yyy.y.
..yfffy..
.yfffffy.
yyfffffyy
.yfffffy.
..yfffy..
.y.yyy.y.
y...y...y
""")
_s("cloud", """
...www......
..wwwww.ww..
.wwwwwwwwwww
wwwwwwwwwwwW
.WWWWWWWWWW.
""")
_s("storm cloud", """
...ggg......
..ggggg.gg..
.gggggggggGg
gggggggggggG
.GGGGyGGGGG.
.....yy.....
....yy......
.....y......
""")
_s("rainbow", """
..rrrrrrrr..
.rFFFFFFFFr.
rFyyyyyyyyFr
FyllllllllyF
yl.bbbbbb.ly
lb.v....v.bl
b.v......v.b
""")
_s("snowflake", """
....i....
..i.i.i..
...iii...
i.iiwii.i
.iiwwwii.
i.iiwii.i
...iii...
..i.i.i..
....i....
""")
_s("umbrella", """
....B....
..BBbBB..
.BbbbbBB.
BBBBBBBBB
B.B.T.B.B
....T....
....T....
..T.T....
...T.....
""")
_s("bull", """
w.......w
ww.....ww
.wTTTTTw.
.TTTTTTT.
TTkTTTkTT
TTTTTTTTT
.TTpppTT.
..TpkpT..
...ppp...
""")
_s("bear", """
.hh...hh.
hTTh.hTTh
.TTTTTTT.
TTkTTTkTT
TTTTTTTTT
TTTzzzTTT
.TTzkzTT.
..TTTTT..
""")
_s("snail", """
....TTT.....
...TtttT....
..TtTTttT...
..TtTttT.g.g
..TtttT..g.g
gggTTTgggggg
gggggggggggg
""")
_s("turtle", """
....LLLL....
...LeLLeL...
..LLLeLLLL.l
..LeLLLeLLll
.LLLLLLLLLLl
..l.l..l.l..
""")
_s("rabbit", """
..w.w...
..w.w...
..wwww..
.wwkwwp.
.wwwwww.
wwwwwww.
wwwwwwW.
.w..w...
""")
_s("gift", """
..R...R..
...R.R...
YYYYRYYYY
YyyyRyyyY
RRRRRRRRR
YyyyRyyyY
YyyyRyyyY
YYYYRYYYY
""")
_s("balloon", """
.rrrr.
rrwrrR
rwrrrR
rrrrRR
.rrRR.
..RR..
...g..
..g...
...g..
""")
_s("medkit", """
wwwwwwwwww
wwwwRRwwwW
wwwwRRwwwW
wRRRRRRRRW
wRRRRRRRRW
wwwwRRwwwW
wwwwRRwwwW
WWWWWWWWWW
""")
_s("pill", """
..rrww..
.rrrwwW.
rrrrwwWW
.rrrwwW.
..rrww..
""")
_s("carriage", """
..TTTTTTTT...
.TtttttttT...
.TtbbtbbtT...
.TtbbtbbtT...
TTTTTTTTTTTT.
.hh......hh..
hTTh....hTTh.
.hh......hh..
""")
_s("backpack", """
...hhhh...
..h....h..
.TTTTTTTT.
TttttttttT
TtYYYYYYtT
TtYooooYtT
TttttttttT
TttttttttT
.TTTTTTTT.
""")
_s("boots", """
.TT.......
.TT..TT...
.TT..TT...
.TT..TT...
.TTT.TT...
TTTTTTTT..
hhhhTTTTT.
.....hhhh.
""")
_s("helmet", """
..gggg..
.gWWWWg.
gWWWWWWg
gWWWWWWg
gWkkkkWg
gWWWWWWg
.g....g.
""")
_s("armor", """
.gg...gg.
gWWg.gWWg
gWWWWWWWg
.gWWWWWg.
.gWWWWWg.
.gWWYWWg.
.gWWWWWg.
..ggggg..
""")
_s("dynamite", """
......f.
.....fF.
....T...
..rrr...
.rRRrr..
.rRRrr..
.rYYrr..
.rRRrr..
.rRRrr..
..rrr...
""")
_s("gamepad", """
.GGGGGGGGGG.
GgggggggggrG
GgKgggggrgrG
GKKKggggggrG
GgKgggggbgGG
GggggGGgggGG
.GgggG.GgggG
..GGG...GGG.
""")
_s("xp bar", """
KKKKKKKKKKKK
KyyyyyyyGGGK
KYYYYYYYGGGK
KKKKKKKKKKKK
""")
_s("mp bar", """
KKKKKKKKKKKK
KbbbbbGGGGGK
KBBBBBGGGGGK
KKKKKKKKKKKK
""")
_s("floppy", """
nnnnnnnnnn.
nnWWWWWWnnn
nnWWWKWWnnn
nnWWWWWWnnn
nnnnnnnnnnn
nnwwwwwwwnn
nnwGGGGGwnn
nnwwwwwwwnn
nnnnnnnnnnn
""")
_s("battery", """
..WW..
GGGGGG
GllllG
GllllG
GllllG
GKKKKG
GKKKKG
GGGGGG
""")
_s("music note", """
....yyY
....yYY
....y.Y
....y..
....y..
.yyyy..
yyyyY..
.YYY...
""")
_s("bone", """
zz....zz
zzzzzzzz
.zzzzzz.
zzzzzzzz
zZ....Zz
""")
_s("cage", """
...gg...
..gggg..
.gggggg.
g.g.g.g.
g.g.g.g.
g.g.g.g.
g.g.g.g.
gggggggg
""")
_s("bear trap", """
..g.g.g.g..
.gWgWgWgWg.
gW.......Wg
gGGGGGGGGGg
.gggggggg..
""")
_s("thought", """
..wwwwwww.
.wwwwwwwwW
wwwwwwwwwW
.wwwwwwwW.
..WWWWWW..
...ww.....
.ww.......
w.........
""")
_s("cursor", """
w.......
ww......
wkw.....
wkkw....
wkkkw...
wkkkkw..
wkkww...
ww.kw...
....kw..
""")
_s("horseshoe", """
.gg..gg.
gWg..gWg
gWg..gWg
gWg..gWg
gWWggWWg
.gWWWWg.
..gggg..
""")
_s("clover", """
..ll.ll..
.lLLlLLl.
.lLLLLLl.
..lLLLl..
.lLLlLLl.
.lLL.LLl.
..ll.Ll..
.....L...
....L....
""")
_s("dagger", """
....w
...wW
..wW.
.wW..
yY...
TY...
""")
_s("trumpet", """
........Y
YYYYYYYYyY
yyyYyyyyyY
YYYYYYYYyY
..o.o...Y
""")

# monstruos nuevos (2 fotogramas cuando se mueven)
_s("spider", """
g..........g
.g..KKKK..g.
..gKKKKKKg..
ggKrKKrKKKgg
..gKKKKKKg..
.g..KKKK..g.
g..........g
""")
_s("spider2", """
.g........g.
g...KKKK...g
.ggKKKKKKgg.
..KrKKrKKK..
.ggKKKKKKgg.
g...KKKK...g
.g........g.
""")
_s("snake", """
......llll..
.....lLklLl.
.....lLLLLl.r
..llllLLll..
.lLLLLLll...
lLLlllLLl...
lLL...lLLL..
.lLLLLLLL...
""")
_s("snake2", """
......llll..
.....lLklLl.
.....lLLLLl..
...lllLLll..
..lLLLLll...
.lLLlllLLl..
.lLL...lLLL.
..lLLLLLLL..
""")
_s("wolf", """
.g..............
gWg.............
gWWgggg.........
.gkWWWWWWWWWWg..
gWWWWWWWWWWWWWgg
.WWWWWWWWWWWWWg.
..WWg....gWWg...
..Wg.....Wg.Wg..
""")
_s("wolf2", """
.g..............
gWg.............
gWWgggg.........
.gkWWWWWWWWWWg..
gWWWWWWWWWWWWWgg
.WWWWWWWWWWWWWg.
...gWWg..WWg....
...Wg.Wg..Wg....
""")
_s("imp", """
.r......r.
..r....r..
R..RRRR..R
RR.RyRy.RR
RRRRRRRRRR
.R.RwwR.R.
...RRRR...
...R..R...
..RR..RR..
""")
_s("imp2", """
.r......r.
..r....r..
...RRRR...
RRRRyRyRRR
RRRRRRRRRR
.RRRwwRRR.
...RRRR...
...R..R...
..RR..RR..
""")
_s("eye", """
V.........V
VV..www..VV
VVVwwwwwVVV
.VwwwkkwwV.
..wwwkkww..
..wwwwwww..
...wwwww...
....rrr....
""")
_s("eye2", """
...........
....www....
VVVwwwwwVVV
VVwwkkwwwVV
V.wwkkwwww.
..wwwwwww..
...wwwww...
....rrr....
""")
_s("shroom", """
...rrrrrr...
..rrwrrrwrr.
.rrrrrrrrrrr
.RRRRRRRRRRR
...zkzzkz...
...zzzzzz...
...zzzzzz...
...z....z...
""")
_s("shroom2", """
...rrrrrr...
..rrwrrrwrr.
.rrrrrrrrrrr
.RRRRRRRRRRR
...zkzzkz...
...zzzzzz...
...zzzzzz...
....z..z....
""")
_s("cat", """
g...g.....
gg.gg.....
gggggg....
gkggkg....
ggpggg...g
.gggggggg.
.gggggggg.
.g.g..g.g.
""")
_s("cat2", """
g...g.....
gg.gg....g
gggggg..g.
gkggkg..g.
ggpggggg..
.gggggggg.
.gggggggg.
..g.g.g.g.
""")

_s("magnifier", """
..gggg....
.giiiwg...
giiiiiWg..
giiiiiWg..
giiiiWWg..
.gWWWWg...
..gggg T..
.......TT.
........TT
""")
