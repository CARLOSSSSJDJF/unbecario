"""Qué ha pasado con cada reel: enviado, programado, publicado, descartado…

Cada reel enviado tiene su ficha en reels/lotes/<lote>/<id>.json (la escribe el envío de la noche,
con el file_id del vídeo en Telegram). Lo que TÚ decides con los botones se guarda aparte, en
reels/estado.json, que solo toca el trabajo de los botones; así nunca chocan al guardar.
"""

import datetime as dt
import glob
import json
import os

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETA_LOTES = os.path.join(RAIZ, "reels", "lotes")
RUTA_ESTADO = os.path.join(RAIZ, "reels", "estado.json")
ZONA = "Europe/Madrid"
FRANJAS = {"16": "16:00", "19": "19:00"}
DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def ahora():
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo(ZONA))


def fecha_bonita(fecha):
    if isinstance(fecha, str):
        fecha = dt.date.fromisoformat(fecha)
    return f"{DIAS[fecha.weekday()]} {fecha:%d/%m}"


def proximo_dia_con_reels(desde):
    """Los domingos no salen reels: si cae en domingo, pasa al lunes."""
    return desde + dt.timedelta(days=1) if desde.weekday() == 6 else desde


def fecha_para(franja, momento=None):
    """Primer día en que esa franja aún no ha pasado (hoy si llega a tiempo, si no mañana)."""
    momento = momento or ahora()
    h, m = map(int, FRANJAS[franja].split(":"))
    dia = momento.date()
    if (momento.hour, momento.minute) >= (h, m):
        dia += dt.timedelta(days=1)
    return proximo_dia_con_reels(dia)


# --- Fichas de los reels ------------------------------------------------------------

def ruta_ficha(reel_id):
    rutas = glob.glob(os.path.join(CARPETA_LOTES, "*", f"{reel_id}.json"))
    return rutas[0] if rutas else None


def ficha(reel_id):
    ruta = ruta_ficha(reel_id)
    if not ruta:
        return None
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def guardar_ficha(meta, ruta):
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)


def todas_las_fichas():
    fichas = []
    for ruta in sorted(glob.glob(os.path.join(CARPETA_LOTES, "*", "*.json"))):
        with open(ruta, encoding="utf-8") as f:
            meta = json.load(f)
        meta["_ruta"] = ruta
        fichas.append(meta)
    return fichas


# --- Estado (lo que decides con los botones) -----------------------------------------

def cargar_estado():
    try:
        with open(RUTA_ESTADO, encoding="utf-8") as f:
            datos = json.load(f)
    except (FileNotFoundError, ValueError):
        datos = {}
    datos.setdefault("ultimo_update", 0)
    datos.setdefault("reels", {})
    return datos


def guardar_estado(estado):
    temporal = RUTA_ESTADO + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=1)
    os.replace(temporal, RUTA_ESTADO)


def situacion(estado, reel_id):
    return estado["reels"].get(reel_id, {}).get("estado", "pendiente")


def sin_publicar(estado=None, antes_de=None):
    """Reels ya enviados a Telegram que no has programado, publicado ni descartado.
    Son los que vuelven a llegarte la noche siguiente. `antes_de`: excluye los del lote de hoy."""
    estado = estado or cargar_estado()
    quedan = []
    for meta in todas_las_fichas():
        if not meta.get("file_id"):          # pruebas antiguas sin vídeo guardado en Telegram
            continue
        if antes_de and meta.get("enviado", "9999") >= antes_de:
            continue
        if situacion(estado, meta["id"]) == "pendiente":
            quedan.append(meta)
    return quedan


# --- Botones -----------------------------------------------------------------------

def teclado_pendiente(reel_id):
    return {"inline_keyboard": [
        [{"text": "✅ Publicar 16:00", "callback_data": f"rp16:{reel_id}"},
         {"text": "✅ Publicar 19:00", "callback_data": f"rp19:{reel_id}"}],
        [{"text": "🔄 Rehacer", "callback_data": f"rreh:{reel_id}"},
         {"text": "❌ Descartar", "callback_data": f"rdes:{reel_id}"}],
    ]}
