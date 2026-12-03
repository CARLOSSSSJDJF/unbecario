"""Memoria del sistema entre pasadas: qué se ha visto, qué está pendiente y qué se ha publicado.
Se guarda en datos/estado.json y GitHub Actions lo sube al repositorio en cada pasada."""

import json
import os
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUTA = os.path.join(RAIZ, "datos", "estado.json")

# Secciones antiguas -> temas nuevos (para las noticias que ya estaban guardadas).
SECCIONES_ANTIGUAS = {"datos": "economia", "boe": "politica", "justicia": "sucesos",
                      "internacional": "europa", "sociedad": "historias"}


def vacio():
    return {
        "vistos": {},          # id -> marca de tiempo
        "noticias": {},        # id -> noticia con su estado
        "esperando_edicion": {},  # message_id del aviso de edición -> id de noticia
        "ultimo_update": 0,
        "publicadas": [],      # ids publicados, del más nuevo al más viejo
    }


def cargar(ruta=RUTA):
    if not os.path.exists(ruta):
        return vacio()
    with open(ruta, encoding="utf-8") as f:
        datos = json.load(f)
    base = vacio()
    base.update(datos)
    for n in base["noticias"].values():
        n["seccion"] = SECCIONES_ANTIGUAS.get(n.get("seccion"), n.get("seccion"))
    return base


def guardar(estado, ruta=RUTA):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=1)
    os.replace(temporal, ruta)


def limpiar(estado, dias):
    """Olvida lo que tiene más de `dias` días para que el archivo no crezca sin fin."""
    limite = time.time() - dias * 86400
    estado["vistos"] = {k: v for k, v in estado["vistos"].items() if v >= limite}
    estado["noticias"] = {
        k: v for k, v in estado["noticias"].items()
        if v.get("creada", 0) >= limite or v.get("estado") == "aprobada"
    }
    estado["publicadas"] = [i for i in estado["publicadas"] if i in estado["noticias"]][:200]
    vivos = set(estado["noticias"])
    estado["esperando_edicion"] = {
        k: v for k, v in estado["esperando_edicion"].items() if v in vivos
    }
