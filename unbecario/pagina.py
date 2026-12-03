"""Página del "enlace en la bio": lista de las últimas noticias publicadas con su enlace original.
Se guarda en docs/index.html y GitHub Pages la sirve gratis."""

import datetime as dt
import html
import os

from . import config

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUTA = os.path.join(RAIZ, "docs", "index.html")

PLANTILLA = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{medio} · Noticias</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Anton&family=IBM+Plex+Mono:wght@400;600&display=swap" rel="stylesheet">
<style>
body{{margin:0;background:{crema};color:{tinta};font-family:'IBM Plex Mono',monospace}}
main{{max-width:640px;margin:0 auto;padding:32px 20px 64px}}
h1{{font-family:'Anton',sans-serif;font-weight:400;font-size:48px;margin:0 0 4px;letter-spacing:1px}}
p.lema{{margin:0 0 28px;font-size:14px}}
a.noticia{{display:block;text-decoration:none;color:inherit;border-top:2px solid {tinta};padding:16px 0}}
.meta{{display:flex;gap:10px;align-items:center;font-size:12px;letter-spacing:2px;text-transform:uppercase}}
.chip{{display:inline-block;width:14px;height:14px;border-radius:2px}}
.titular{{font-family:'Anton',sans-serif;font-size:24px;line-height:1.15;margin-top:8px}}
a.noticia:hover .titular{{text-decoration:underline}}
</style>
</head>
<body>
<main>
<h1>{medio_mayus}</h1>
<p class="lema">Las noticias de nuestros posts, con su enlace original.</p>
{filas}
</main>
</body>
</html>
"""

FILA = """<a class="noticia" href="{enlace}" rel="noopener">
<div class="meta"><span class="chip" style="background:{color}"></span><span>{seccion} · {fuente} · {fecha}</span></div>
<div class="titular">{titulo}</div>
</a>"""


def generar(estado, cuantas=40):
    filas = []
    for nid in estado["publicadas"][:cuantas]:
        n = estado["noticias"].get(nid)
        if not n:
            continue
        fecha = dt.datetime.fromtimestamp(n.get("publicada", n.get("creada", 0))).strftime("%d/%m")
        # El briefing se despliega: una fila por noticia, cada una con su enlace original.
        for x in (n["items"] if n.get("tipo") == "briefing" else [n]):
            sec = config.SECCIONES.get(x["seccion"], config.SECCIONES["expres"])
            filas.append(FILA.format(
                enlace=html.escape(x["enlace"], quote=True), color=sec["color"],
                seccion=html.escape(sec["nombre"]), fuente=html.escape(x["fuente"]),
                fecha=fecha, titulo=html.escape(x["titulo"]),
            ))
    if not filas:
        filas.append('<p>Todavía no hay noticias publicadas.</p>')
    contenido = PLANTILLA.format(
        medio=config.NOMBRE_MEDIO, medio_mayus=config.NOMBRE_MEDIO.upper(),
        crema=config.CREMA, tinta=config.TINTA, filas="\n".join(filas),
    )
    os.makedirs(os.path.dirname(RUTA), exist_ok=True)
    with open(RUTA, "w", encoding="utf-8") as f:
        f.write(contenido)
    return RUTA
