"""Genera app/fuentes/PixelQuest.ttf a partir de la fuente de píxeles de pixel_art.py (necesita fontTools solo aquí).
Uso: python3 herramientas/fuente_pixel.py"""
import sys
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import pixel_art as art  # noqa: E402

U = 100  # unidades por píxel; 7 de mayúscula + 2 de descendente
names = {".notdef": None}
cmap, glyphs, metrics = {}, {}, {}
for ch, rows in sorted(art.FONT.items()):
    gname = f"uni{ord(ch):04X}"
    pen = TTGlyphPen(None)
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            if v == "#":
                x0, y0 = c * U, (6 - r) * U
                pen.moveTo((x0, y0)); pen.lineTo((x0, y0 + U)); pen.lineTo((x0 + U, y0 + U)); pen.lineTo((x0 + U, y0)); pen.closePath()
    glyphs[gname] = pen.glyph()
    metrics[gname] = ((len(rows[0]) + 1) * U, 0)
    cmap[ord(ch)] = gname
pen = TTGlyphPen(None)
glyphs[".notdef"] = pen.glyph()
metrics[".notdef"] = (400, 0)
order = [".notdef"] + [g for g in glyphs if g != ".notdef"]
fb = FontBuilder(1000, isTTF=True)
fb.setupGlyphOrder(order)
fb.setupCharacterMap(cmap)
fb.setupGlyf(glyphs)
fb.setupHorizontalMetrics(metrics)
fb.setupHorizontalHeader(ascent=800, descent=-200)
fb.setupNameTable({"familyName": "Pixel Quest", "styleName": "Regular"})
fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=900, usWinDescent=250)
fb.setupPost()
out = Path(__file__).resolve().parents[1] / "app" / "fuentes" / "PixelQuest.ttf"
fb.save(str(out))
print(out)
