"""Genera la guía del paquete: quita los bloques del otro sistema (<!-- mac --> … <!-- /mac -->) y la convierte
en una página HTML (si está markdown-it; si no, texto). Uso: guia.py GUIA.md salida_sin_extension windows|mac"""
import re
import sys
from pathlib import Path

PAGE = """<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Canal Central · Guía</title><style>
body{{font:16px/1.65 'Segoe UI',system-ui,sans-serif;max-width:760px;margin:40px auto;padding:0 22px;color:#1d1d24}}
h1{{font-size:28px}}h2{{margin-top:38px;border-top:1px solid #e4e4ee;padding-top:22px}}
code{{background:#f1f0f8;padding:1px 5px;border-radius:4px}}a{{color:#5b46d6}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #e4e4ee;padding:7px 10px;text-align:left;vertical-align:top}}
blockquote{{margin:0;padding:2px 16px;border-left:3px solid #8b7cff;background:#f7f6fd}}
</style><body>{body}</body></html>"""

src, out, system = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
other = "mac" if system == "windows" else "windows"
text = re.sub(rf"<!-- {other} -->.*?<!-- /{other} -->\n?", "", src.read_text(encoding="utf-8"), flags=re.S)
text = re.sub(r"<!-- /?(mac|windows) -->\n?", "", text)
try:
    from markdown_it import MarkdownIt
    body = MarkdownIt("commonmark").enable("table").render(text)
    out.with_suffix(".html").write_text(PAGE.format(body=body), encoding="utf-8")
except ImportError:
    out.with_suffix(".txt").write_text(text, encoding="utf-8-sig", newline="\r\n")
