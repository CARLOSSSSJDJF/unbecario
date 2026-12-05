"""Botones de los reels en Telegram y publicación en Instagram a su hora.

    python -m reels.publicar                 # una pasada: escucha botones un rato y publica lo que toque
    python -m reels.publicar probar <id>     # sube el vídeo a Instagram SIN publicarlo (comprueba la clave)

Botones (en el mensaje del guion):
  ✅ Publicar 16:00 / 19:00  -> se programa para la próxima vez que llegue esa hora (los domingos no hay reels)
  ❌ Descartar               -> no se publica ni vuelve a llegarte (con «Recuperar» por si te equivocas)
  🔄 Rehacer                 -> se fabrica otra versión del mismo tema y te llega en unos minutos
  ↩️ Deshacer                -> quita la programación y vuelve a estar pendiente
Los que no programes ni descartes te vuelven a llegar la noche siguiente.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from reels import registro

RAIZ = registro.RAIZ
sys.path.insert(0, RAIZ)
from unbecario import config, red, telegram  # noqa: E402

API = config.API_INSTAGRAM
ESCUCHA = int(os.environ.get("REELS_ESCUCHA", "210"))   # segundos que se queda atento a los botones
SIMULAR = os.environ.get("REELS_SIMULAR", "0") == "1"
AVISADO_PRUEBA = []


def _log(texto):
    print(f"[{registro.ahora():%H:%M:%S}] {texto}", flush=True)


# --- Guardar en GitHub ------------------------------------------------------------------

def subir_estado(estado, motivo):
    registro.guardar_estado(estado)
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    git = lambda *a: subprocess.run(["git", *a], cwd=RAIZ, capture_output=True, text=True)
    git("add", "reels/estado.json")
    if git("diff", "--cached", "--quiet").returncode == 0:
        return
    git("commit", "-m", f"Reels: {motivo}")
    for _ in range(5):
        git("pull", "--rebase", "--autostash")
        if git("push").returncode == 0:
            return
        time.sleep(3)
    _log("⚠️ No se pudo guardar el estado en GitHub")


# --- Textos y teclados ------------------------------------------------------------------

def titulo(meta):
    return meta.get("titulo") or meta.get("tema", "reel")


def nop(texto):
    return {"text": texto, "callback_data": "rnop:"}


def teclado_programado(reel_id, info):
    return {"inline_keyboard": [
        [nop(f"🗓️ Sale el {registro.fecha_bonita(info['fecha'])} a las {info['hora']}")],
        [{"text": "↩️ Deshacer", "callback_data": f"rdeh:{reel_id}"},
         {"text": "❌ Descartar", "callback_data": f"rdes:{reel_id}"}],
    ]}


def teclado_descartado(reel_id):
    return {"inline_keyboard": [[nop("❌ Descartado")],
                                [{"text": "↩️ Recuperar", "callback_data": f"rdeh:{reel_id}"}]]}


def teclado_publicado(enlace):
    if enlace:
        return {"inline_keyboard": [[{"text": "✅ Publicado · verlo en Instagram", "url": enlace}]]}
    return {"inline_keyboard": [[nop("✅ Publicado en Instagram")]]}


def poner_botones(meta, teclado):
    if meta.get("msg_texto"):
        telegram.cambiar_botones(meta["msg_texto"], teclado)


def avisar(texto, meta=None):
    try:
        telegram.mensaje(texto, responder_a=(meta or {}).get("msg_texto"))
    except telegram.ErrorTelegram:
        try:
            telegram.mensaje(texto)
        except telegram.ErrorTelegram as e:
            _log(f"Telegram: {e}")


# --- Separador de días --------------------------------------------------------------------

DIAS_LARGOS = ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"]
MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE",
         "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]


def separador_dia(estado):
    """Lo primero de cada día en Telegram: un mensaje con la fecha, para que no se mezclen los días."""
    hoy = registro.ahora().date()
    if estado.get("separador") == hoy.isoformat():
        return
    raya = "━━━━━━━━━━━━━━━━"
    texto = f"{raya}\n📅 {DIAS_LARGOS[hoy.weekday()]} {hoy.day} DE {MESES[hoy.month - 1]}\n{raya}"
    try:
        telegram.mensaje(texto)
    except telegram.ErrorTelegram as e:
        _log(f"Telegram: {e}")
        return
    estado["separador"] = hoy.isoformat()
    subir_estado(estado, f"separador {hoy.isoformat()}")


# --- Botones ----------------------------------------------------------------------------

def _es_admin(cb):
    chat = (cb.get("message") or {}).get("chat") or cb.get("from") or {}
    return str(chat.get("id")) == str(config.TELEGRAM_ADMIN)


def boton(estado, cb):
    if not _es_admin(cb):
        return False
    accion, _, reel_id = (cb.get("data") or "").partition(":")
    if accion == "rnop":
        telegram.responder_boton(cb["id"])
        return False
    if not accion.startswith("r"):
        telegram.responder_boton(cb["id"], "Ese botón es del sistema de noticias antiguo, que está apagado.")
        return False
    meta = registro.ficha(reel_id)
    if not meta or not meta.get("file_id"):
        telegram.responder_boton(cb["id"], "Este reel era de prueba y no se puede publicar desde aquí.")
        if AVISADO_PRUEBA:
            return False
        AVISADO_PRUEBA.append(1)
        avisar("Ese reel es de las pruebas de antes y no tiene el vídeo guardado para Instagram. "
               "Los que te lleguen a partir de ahora sí funcionan.")
        return False
    info = estado["reels"].setdefault(reel_id, {"estado": "pendiente"})
    actual = info.get("estado", "pendiente")
    if actual == "publicado":
        telegram.responder_boton(cb["id"], "Este ya está publicado.")
        return False

    if accion in ("rp16", "rp19"):
        franja = accion[2:]
        hora = registro.FRANJAS[franja]
        fecha = registro.fecha_para(franja).isoformat()
        aviso_extra = ""
        for otro_id, otro in estado["reels"].items():
            if otro_id != reel_id and otro.get("estado") == "programado" \
                    and otro.get("fecha") == fecha and otro.get("hora") == hora:
                otro.update(estado="pendiente")
                otro.pop("fecha", None), otro.pop("hora", None)
                otro_meta = registro.ficha(otro_id) or {}
                poner_botones(otro_meta, registro.teclado_pendiente(otro_id))
                aviso_extra = (f"\n\nEsa franja la tenía «{titulo(otro_meta)}»: lo he dejado pendiente "
                               "(elige otra hora para él o te volverá a llegar esta noche).")
        info.update(estado="programado", fecha=fecha, hora=hora, elegido=registro.ahora().isoformat())
        info.pop("error", None)
        poner_botones(meta, teclado_programado(reel_id, info))
        telegram.responder_boton(cb["id"], f"Programado: {registro.fecha_bonita(fecha)} a las {hora}")
        avisar(f"🗓️ «{titulo(meta)}» saldrá en Instagram el {registro.fecha_bonita(fecha)} a las {hora}."
               f"{aviso_extra}", meta)
        return f"programado {reel_id}"

    if accion == "rdes":
        info.update(estado="descartado")
        info.pop("fecha", None), info.pop("hora", None)
        poner_botones(meta, teclado_descartado(reel_id))
        telegram.responder_boton(cb["id"], "Descartado: no volverá a llegarte")
        return f"descartado {reel_id}"

    if accion == "rdeh":
        info.update(estado="pendiente")
        info.pop("fecha", None), info.pop("hora", None)
        poner_botones(meta, registro.teclado_pendiente(reel_id))
        telegram.responder_boton(cb["id"], "Vuelve a estar pendiente")
        avisar(f"↩️ «{titulo(meta)}» vuelve a estar pendiente: elige hora o te llegará otra vez esta noche.", meta)
        return f"pendiente {reel_id}"

    if accion == "rreh":
        try:
            rehacer(meta)
        except Exception as e:  # noqa: BLE001
            telegram.responder_boton(cb["id"], "No se pudo pedir otra versión")
            avisar(f"⚠️ No pude pedir otra versión de «{titulo(meta)}»: {str(e)[:200]}", meta)
            return False
        info.update(estado="rehecho")
        info.pop("fecha", None), info.pop("hora", None)
        poner_botones(meta, {"inline_keyboard": [[nop("🔄 Rehaciendo: la versión nueva llega en unos minutos")]]})
        telegram.responder_boton(cb["id"], "Haciendo otra versión")
        avisar(f"🔄 Fabricando otra versión de «{titulo(meta)}». Te llega en unos 5-10 minutos con sus botones.",
               meta)
        return f"rehacer {reel_id}"
    return False


def rehacer(meta):
    """Lanza en GitHub una versión nueva del mismo tema (modo «suelto»)."""
    lanzar_reel({"modo": "suelto", "serie": meta["serie"], "tema": meta["tema"], "esperar": "false"})


def lanzar_reel(entradas):
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not (token and repo):
        raise RuntimeError("falta GITHUB_TOKEN")
    cuerpo = json.dumps({"ref": "main", "inputs": entradas}).encode()
    peticion = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/workflows/reel.yml/dispatches", data=cuerpo, method="POST",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "User-Agent": red.AGENTE, "Content-Type": "application/json"})
    with urllib.request.urlopen(peticion, timeout=30) as r:
        if r.status not in (200, 204):
            raise RuntimeError(f"GitHub respondió {r.status}")


def escuchar(estado, segundos):
    """Atiende los botones durante un rato (Telegram avisa al instante con la espera larga)."""
    limite = time.time() + segundos
    while True:
        separador_dia(estado)
        queda = int(limite - time.time())
        espera = max(0, min(25, queda))
        try:
            updates = telegram._llamar("getUpdates", {"offset": estado["ultimo_update"], "timeout": espera,
                                                       "allowed_updates": ["callback_query", "message"]})
        except (telegram.ErrorTelegram, red.ErrorRed) as e:
            _log(f"Telegram: {e}")
            updates = []
            time.sleep(min(10, max(queda, 0)))
        hechos = []
        for u in updates:
            estado["ultimo_update"] = u["update_id"] + 1
            if "callback_query" in u:
                try:
                    hecho = boton(estado, u["callback_query"])
                    if hecho:
                        hechos.append(hecho)
                        _log(hecho)
                except telegram.ErrorTelegram as e:
                    _log(f"Telegram: {e}")
        if updates:
            subir_estado(estado, ", ".join(hechos) or "botones leídos")
        publicar_lo_que_toque(estado)
        if time.time() >= limite:
            return


# --- Publicar en Instagram ---------------------------------------------------------------

def descargar_de_telegram(file_id, destino):
    archivo = telegram._llamar("getFile", {"file_id": file_id})
    url = f"https://api.telegram.org/file/bot{config.TELEGRAM_TOKEN}/{archivo['file_path']}"
    with urllib.request.urlopen(url, timeout=120) as r, open(destino, "wb") as f:
        f.write(r.read())
    return destino


def descripcion(meta):
    partes = [meta.get("descripcion", "").strip(), f"{meta.get('hashtags', '').strip()} #UnBecario".strip()]
    return "\n\n".join(p for p in partes if p)[:2200]


def _graph(metodo, ruta, datos=None):
    url = f"{API}/{ruta}"
    datos = {**(datos or {}), "access_token": config.INSTAGRAM_TOKEN}
    if metodo == "GET":
        _, r = red.get_json(url, datos)
    else:
        _, r = red.post_form(url, datos)
    if "error" in r:
        raise RuntimeError(f"Instagram: {r['error'].get('message', r['error'])}")
    return r


def enlace_publico(meta, ruta_video):
    """Deja el vídeo en una rama aparte del proyecto («videos-ig», sin historial: cada vez la
    sustituye) y devuelve enlaces públicos para que Instagram lo descargue."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        raise RuntimeError("solo funciona dentro de GitHub Actions")
    nombre = f"{meta['id']}.mp4"
    quien = {"GIT_AUTHOR_NAME": "UnBecario bot", "GIT_AUTHOR_EMAIL": "bot@users.noreply.github.com",
             "GIT_COMMITTER_NAME": "UnBecario bot", "GIT_COMMITTER_EMAIL": "bot@users.noreply.github.com"}
    git = lambda *a, entrada=None: subprocess.run(["git", *a], cwd=RAIZ, capture_output=True, text=True,
                                                  input=entrada, check=True,
                                                  env={**os.environ, **quien}).stdout.strip()
    blob = git("hash-object", "-w", ruta_video)
    arbol = git("mktree", entrada=f"100644 blob {blob}\t{nombre}\n")
    commit = git("commit-tree", arbol, "-m", f"Vídeo para Instagram: {meta['id']}")
    git("push", "-f", "origin", f"{commit}:refs/heads/videos-ig")
    cdn = f"https://cdn.jsdelivr.net/gh/{repo}@{commit}/{nombre}"
    crudo = f"https://raw.githubusercontent.com/{repo}/{commit}/{nombre}"
    for _ in range(6):                        # que el CDN ya lo tenga antes de pedírselo a Instagram
        try:
            with urllib.request.urlopen(urllib.request.Request(cdn, headers={"User-Agent": red.AGENTE}),
                                        timeout=60) as r:
                if r.status == 200 and len(r.read()) == os.path.getsize(ruta_video):
                    break
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(10)
    return [cdn, crudo]


def _esperar_contenedor(contenedor):
    for _ in range(60):                       # hasta 10 minutos procesando
        r = _graph("GET", contenedor, {"fields": "status_code,status"})
        if r.get("status_code") == "FINISHED":
            return None
        if r.get("status_code") in ("ERROR", "EXPIRED"):
            return r.get("status") or r.get("status_code")
        time.sleep(10)
    return "Instagram tardó demasiado en procesar el vídeo"


def subir_a_instagram(meta, ruta_video):
    """Crea el contenedor del reel a partir de un enlace público al vídeo y espera a que Instagram
    lo procese. Devuelve el id del contenedor, listo para publicar."""
    if not (config.INSTAGRAM_TOKEN and config.INSTAGRAM_USER_ID):
        raise RuntimeError("faltan INSTAGRAM_TOKEN o INSTAGRAM_USER_ID en GitHub")
    fallos = []
    for url in enlace_publico(meta, ruta_video):
        _log(f"Instagram descarga el vídeo de {url}")
        r = _graph("POST", f"{config.INSTAGRAM_USER_ID}/media", {
            "media_type": "REELS", "video_url": url, "caption": descripcion(meta), "share_to_feed": "true"})
        fallo = _esperar_contenedor(r["id"])
        if not fallo:
            return r["id"]
        fallos.append(str(fallo))
        _log(f"Falló: {fallo}")
    raise RuntimeError(f"Instagram no pudo procesar el vídeo: {' / '.join(fallos)}")


def publicar_reel(meta):
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = descargar_de_telegram(meta["file_id"], os.path.join(carpeta, "reel.mp4"))
        if SIMULAR:
            return "simulado", ""
        contenedor = subir_a_instagram(meta, ruta)
    r = _graph("POST", f"{config.INSTAGRAM_USER_ID}/media_publish", {"creation_id": contenedor})
    media = r["id"]
    try:
        enlace = _graph("GET", media, {"fields": "permalink"}).get("permalink", "")
    except RuntimeError:
        enlace = ""
    return media, enlace


def publicar_lo_que_toque(estado):
    momento = registro.ahora()
    hoy = momento.date().isoformat()
    for reel_id, info in list(estado["reels"].items()):
        if info.get("estado") != "programado":
            continue
        meta = registro.ficha(reel_id) or {}
        if info["fecha"] < hoy:            # no se llegó a publicar ese día (no hubo pasada)
            info.update(estado="pendiente", error="se pasó el día sin publicarse")
            info.pop("fecha", None), info.pop("hora", None)
            poner_botones(meta, registro.teclado_pendiente(reel_id))
            avisar(f"⚠️ «{titulo(meta)}» no llegó a publicarse en su día. Elige otra hora o te llega esta noche.", meta)
            subir_estado(estado, f"caducado {reel_id}")
            continue
        if info["fecha"] > hoy or momento.strftime("%H:%M") < info["hora"]:
            continue
        _log(f"Publicando {reel_id}…")
        try:
            media, enlace = publicar_reel(meta)
        except Exception as e:  # noqa: BLE001 - cualquier fallo se te cuenta por Telegram
            info.update(estado="pendiente", error=str(e)[:300])
            info.pop("fecha", None), info.pop("hora", None)
            poner_botones(meta, registro.teclado_pendiente(reel_id))
            avisar(f"⚠️ No se pudo publicar «{titulo(meta)}»:\n{str(e)[:300]}\n\n"
                   "Sigue pendiente: elige otra hora, descártalo o te volverá a llegar esta noche.", meta)
            subir_estado(estado, f"fallo al publicar {reel_id}")
            _log(f"Fallo: {e}")
            continue
        info.update(estado="publicado", publicado=registro.ahora().isoformat(), media=media, enlace=enlace)
        poner_botones(meta, teclado_publicado(enlace))
        avisar(f"✅ Publicado en Instagram: «{titulo(meta)}»" + (f"\n{enlace}" if enlace else ""), meta)
        subir_estado(estado, f"publicado {reel_id}")
        _log(f"Publicado {reel_id} {enlace}")


# --- Prueba sin publicar -------------------------------------------------------------------

def probar(reel_id=None):
    """Descarga un reel de Telegram y lo sube a Instagram hasta dejarlo listo, pero NO lo publica."""
    metas = [registro.ficha(reel_id)] if reel_id else [m for m in registro.todas_las_fichas() if m.get("file_id")]
    if not metas or not metas[-1]:
        print("No hay ningún reel con el vídeo guardado en Telegram todavía.")
        return 1
    meta = metas[-1]
    print(f"Probando con {meta['id']}…")
    perfil = _graph("GET", config.INSTAGRAM_USER_ID, {"fields": "username"})
    print(f"Cuenta de Instagram: @{perfil.get('username')}")
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = descargar_de_telegram(meta["file_id"], os.path.join(carpeta, "reel.mp4"))
        print(f"Vídeo descargado de Telegram: {os.path.getsize(ruta) / 1e6:.1f} MB")
        contenedor = subir_a_instagram(meta, ruta)
    print(f"OK: Instagram ha procesado el vídeo (contenedor {contenedor}). NO se ha publicado.")
    return 0


def lanzar_noche(estado):
    """De domingo a viernes, a partir de las 20:00, arranca la fabricación de los reels de la noche
    (una sola vez). Así no depende del reloj de GitHub, que a veces se retrasa o no salta."""
    momento = registro.ahora()
    hoy = momento.date().isoformat()
    if momento.weekday() == 5 or not ("20:00" <= momento.strftime("%H:%M") < "21:30"):
        return
    if estado.get("noche_lanzada") == hoy or \
            os.path.isdir(os.path.join(registro.CARPETA_LOTES, f"noche-{momento:%Y%m%d}")):
        return
    try:
        lanzar_reel({"modo": "noche", "esperar": "true"})
    except Exception as e:  # noqa: BLE001
        _log(f"No pude lanzar los reels de la noche: {e}")
        return
    estado["noche_lanzada"] = hoy
    subir_estado(estado, "lanzados los reels de la noche")
    _log("Lanzados los reels de la noche")


def main(args):
    if args and args[0] == "probar":
        return probar(args[1] if len(args) > 1 else None)
    estado = registro.cargar_estado()
    separador_dia(estado)
    lanzar_noche(estado)
    publicar_lo_que_toque(estado)
    escuchar(estado, ESCUCHA)
    subir_estado(estado, "pasada")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
