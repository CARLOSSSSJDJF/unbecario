"""Lo que hace el sistema en cada pasada."""

import datetime as dt
import os
import time
from zoneinfo import ZoneInfo

from . import clasificar, config, estado as est, fuentes, ia, pagina, redes, tarjetas, telegram

AYUDA = (
    "Cómo funciona UnBecario:\n\n"
    "Cada noticia te llega con su tarjeta y cuatro botones:\n"
    "✅ Publicar: sale en Instagram, Threads y el canal en la próxima pasada.\n"
    "✏️ Editar: te pido el texto nuevo. Respóndeme con el titular en la primera línea "
    "y el resumen extenso debajo. Si solo quieres cambiar el resumen, pon un guion (-) en la primera línea.\n"
    "🎨 Sección: cambia el color y la etiqueta.\n"
    "❌ Descartar: no se publica.\n\n"
    "Cada post sale como carrusel: el titular y, detrás, la diapositiva de «síguenos».\n\n"
    "☀️ Actualidad Exprés: cada mañana te mando el briefing con lo que aprobaste ayer. "
    "Con Editar cambias el titular de la portada (línea 1) y el texto del cierre (debajo).\n\n"
    "Comandos: /estado para ver qué hay pendiente, /ayuda para ver esto."
)


def ahora():
    return dt.datetime.now(ZoneInfo(config.ZONA_HORARIA))


def _log(texto):
    print(f"[{ahora():%H:%M:%S}] {texto}", flush=True)


# --- Botones y mensajes ---------------------------------------------------------

def _es_admin(chat):
    return str((chat or {}).get("id")) == str(config.TELEGRAM_ADMIN)


def _cambiar(n, texto, mensaje=None):
    """Cambia el texto del aviso: pie de foto en las noticias, mensaje normal en el briefing."""
    mensaje = mensaje or n.get("mensaje")
    if not mensaje:
        return
    if n.get("tipo") == "briefing":
        telegram.cambiar_texto(mensaje, texto)
    else:
        telegram.cambiar_pie(mensaje, texto)


def _enviar(n, rutas):
    if n.get("tipo") == "briefing":
        return telegram.enviar_aviso_briefing(n, rutas)
    return telegram.enviar_aviso(n, rutas[0])


def _reenviar_aviso(estado, n, motivo):
    n["version"] = n.get("version", 1) + 1
    rutas = tarjetas.diapositivas(n, fecha=ahora().date(), rehacer=True)
    viejo = n.get("mensaje")
    n["mensaje"] = _enviar(n, rutas)
    if viejo:
        _cambiar(n, f"{motivo}: mira la versión nueva más abajo.", mensaje=viejo)


def procesar_botones(estado):
    updates = telegram.actualizaciones(estado["ultimo_update"])
    for u in updates:
        estado["ultimo_update"] = u["update_id"] + 1
        try:
            if "callback_query" in u:
                _boton(estado, u["callback_query"])
            elif "message" in u:
                _mensaje(estado, u["message"])
        except telegram.ErrorTelegram as e:
            _log(f"Telegram: {e}")
    if updates:
        _log(f"{len(updates)} acciones tuyas procesadas")


def _boton(estado, cb):
    if not _es_admin(cb.get("message", {}).get("chat")):
        return
    partes = cb.get("data", "").split(":")
    accion, nid = partes[0], partes[1] if len(partes) > 1 else ""
    n = estado["noticias"].get(nid)
    if not n:
        telegram.responder_boton(cb["id"], "Esta noticia ya no está en la lista.")
        return
    if n["estado"] in ("publicada", "descartada", "fallida") and accion != "set":
        telegram.responder_boton(cb["id"], f"Ya está {n['estado']}.")
        return
    if accion == "pub":
        n["estado"] = "aprobada"
        n["aprobada"] = time.time()
        _cambiar(n, telegram.texto_aviso(n)[:900] + "\n\n⏳ Aprobada. Sale en la próxima pasada.")
        telegram.responder_boton(cb["id"], "Aprobada")
    elif accion == "des":
        n["estado"] = "descartada"
        _cambiar(n, f"❌ Descartada: {n['titulo']}")
        telegram.responder_boton(cb["id"], "Descartada")
    elif accion == "edi":
        pedido = telegram.mensaje(
            "Respóndeme a ESTE mensaje con el texto nuevo:\n"
            "• Línea 1: el titular (o un guion - para dejar el actual).\n"
            + ("• Debajo: el texto del cierre (pregunta, dato curioso o agenda de hoy)."
               if n.get("tipo") == "briefing" else "• Debajo: el resumen extenso para la descripción."),
            responder_a=n["mensaje"], forzar_respuesta=True)
        estado["esperando_edicion"][str(pedido)] = nid
        telegram.responder_boton(cb["id"])
    elif accion == "sec":
        telegram.cambiar_botones(n["mensaje"], telegram.teclado_secciones(nid))
        telegram.responder_boton(cb["id"], "Elige la sección")
    elif accion in ("sec", "set") and n.get("tipo") == "briefing":
        telegram.responder_boton(cb["id"])
    elif accion == "set" and len(partes) == 3 and partes[2] in config.SECCIONES:
        n["seccion"] = partes[2]
        n["estado"] = "pendiente"
        _reenviar_aviso(estado, n, "Sección cambiada")
        telegram.responder_boton(cb["id"], config.SECCIONES[partes[2]]["nombre"])


def _mensaje(estado, msg):
    if not _es_admin(msg.get("chat")):
        return
    texto = (msg.get("text") or "").strip()
    respuesta_a = str((msg.get("reply_to_message") or {}).get("message_id", ""))
    if respuesta_a in estado["esperando_edicion"]:
        nid = estado["esperando_edicion"].pop(respuesta_a)
        n = estado["noticias"].get(nid)
        if not n or not texto:
            return
        lineas = texto.split("\n")
        titular, resto = lineas[0].strip(), "\n".join(lineas[1:]).strip()
        if titular and titular != "-":
            n["titulo"] = titular
        if resto:
            n["cierre" if n.get("tipo") == "briefing" else "descripcion"] = resto
            n["resumen_ia"] = False  # ahora el texto es tuyo
        n["estado"] = "pendiente"
        _reenviar_aviso(estado, n, "Texto editado")
    elif texto.startswith("/estado"):
        cuenta = {}
        for n in estado["noticias"].values():
            cuenta[n["estado"]] = cuenta.get(n["estado"], 0) + 1
        resumen = "\n".join(f"• {k}: {v}" for k, v in sorted(cuenta.items())) or "• nada todavía"
        modo = "PRUEBA (no publica en redes)" if config.MODO_PRUEBA else "REAL"
        telegram.mensaje(f"Modo: {modo}\n\nNoticias de los últimos días:\n{resumen}")
    elif texto.startswith("/start") or texto.startswith("/ayuda"):
        telegram.mensaje(AYUDA)


def _avisar(texto):
    """Un aviso que falla no debe parar la pasada."""
    try:
        telegram.mensaje(texto)
    except (telegram.ErrorTelegram, fuentes.red.ErrorRed) as e:
        _log(f"No se pudo avisar por Telegram: {e}")


# --- Buscar noticias nuevas ----------------------------------------------------

def buscar_noticias(estado):
    limite_antiguedad = time.time() - config.ANTIGUEDAD_MAX_HORAS * 3600
    candidatas = []
    estado.setdefault("fuentes_con_error", {})
    for fuente in config.FUENTES:
        try:
            noticias = fuentes.leer(fuente, hoy=ahora().date())
        except (ValueError, fuentes.red.ErrorRed) as e:
            _log(f"{fuente['nombre']}: {e}")
            if fuente["nombre"] not in estado["fuentes_con_error"]:
                estado["fuentes_con_error"][fuente["nombre"]] = time.time()
                _avisar(f"⚠️ No consigo leer {fuente['nombre']}: {e}\n"
                        "Te aviso cuando vuelva a funcionar.")
            continue
        if estado["fuentes_con_error"].pop(fuente["nombre"], None):
            _avisar(f"✅ {fuente['nombre']} vuelve a funcionar.")
        elegidas = 0
        for n in noticias:
            if n["id"] in estado["vistos"]:
                continue
            estado["vistos"][n["id"]] = time.time()
            if n["fecha"] and n["fecha"] < limite_antiguedad:
                continue
            seccion = clasificar.clasificar(n, fuente)
            if not seccion or elegidas >= config.MAX_POR_FUENTE:
                continue
            n["seccion"] = seccion
            candidatas.append(n)
            elegidas += 1
        _log(f"{fuente['nombre']}: {len(noticias)} leídas, {elegidas} nuevas para ti")

    for n in candidatas[: config.MAX_AVISOS_POR_PASADA]:
        n.update({"estado": "pendiente", "creada": time.time()})
        _resumen_ia(estado, n)
        try:
            rutas = tarjetas.diapositivas(n, fecha=ahora().date())
            n["mensaje"] = telegram.enviar_aviso(n, rutas[0])
            estado["noticias"][n["id"]] = n
        except telegram.ErrorTelegram as e:
            _log(f"No se pudo avisar de {n['id']}: {e}")
            estado["vistos"].pop(n["id"], None)


def _resumen_ia(estado, n):
    """Pone el resumen de la IA como descripción. Si no se puede, se queda el del RSS."""
    hoy = ahora().date().isoformat()
    uso = estado.setdefault("ia_uso", {})
    if uso.get("fecha") != hoy:
        uso.clear()
        uso.update({"fecha": hoy, "peticiones": 0})
    if not ia.disponible() or uso["peticiones"] >= config.IA_MAX_DIA:
        return
    uso["peticiones"] += 1
    resumen = ia.resumir(n)
    if resumen:
        n["descripcion"] = resumen
        n["resumen_ia"] = True


# --- Publicar lo aprobado ---------------------------------------------------------

def publicar_aprobadas(estado):
    for n in list(estado["noticias"].values()):
        if n["estado"] != "aprobada":
            continue
        rutas = tarjetas.diapositivas(n, fecha=ahora().date())
        resultado = redes.publicar_todo(n, rutas)
        n["redes"] = resultado
        n["intentos"] = n.get("intentos", 0) + 1
        bien = all(v in ("ok", "simulado") for v in resultado.values())
        if bien:
            n["estado"] = "publicada"
            n["publicada"] = time.time()
            estado["publicadas"].insert(0, n["id"])
            prueba = " (SIMULADO: estás en modo prueba)" if config.MODO_PRUEBA else ""
            _cambiar(n, f"✅ Publicada{prueba}: {n['titulo']}")
            if n.get("tipo") != "briefing":
                telegram.mensaje("Para X (cópialo en Buffer):\n\n" + redes.texto_x(n))
            _log(f"Publicada {n['id']}")
        elif n["intentos"] >= 3:
            n["estado"] = "fallida"
            detalle = "\n".join(f"• {k}: {v}" for k, v in resultado.items())
            telegram.mensaje(f"⚠️ No pude publicar «{n['titulo']}» tras 3 intentos:\n{detalle}")
            _log(f"Fallida {n['id']}: {resultado}")
        else:
            _log(f"Reintento pendiente {n['id']}: {resultado}")


# --- Actualidad Exprés --------------------------------------------------------------

def _dia(marca):
    return dt.datetime.fromtimestamp(marca, ZoneInfo(config.ZONA_HORARIA)).date()


def elegir_para_briefing(estado, ayer):
    """Lo que aprobaste ayer (en el orden en que lo aprobaste). Si fue poco, se completa
    con lo que quedó pendiente ayer, del más antiguo al más nuevo. Nunca entra lo descartado."""
    de_ayer = [n for n in estado["noticias"].values()
               if n.get("tipo") != "briefing" and n.get("creada") and _dia(n["creada"]) == ayer]
    aprobadas = sorted((n for n in de_ayer if n["estado"] in ("aprobada", "publicada", "fallida")),
                       key=lambda n: n.get("aprobada", n["creada"]))
    elegidas = aprobadas[: config.BRIEFING_MAX_NOTICIAS]
    if len(elegidas) < config.BRIEFING_MIN_NOTICIAS:
        pendientes = sorted((n for n in de_ayer if n["estado"] == "pendiente"), key=lambda n: n["creada"])
        elegidas += pendientes[: config.BRIEFING_MIN_NOTICIAS - len(elegidas)]
    return elegidas


def crear_briefing(estado):
    hoy = ahora()
    if hoy.hour < config.BRIEFING_HORA or estado.get("briefing_hecho") == hoy.date().isoformat():
        return
    estado["briefing_hecho"] = hoy.date().isoformat()
    elegidas = elegir_para_briefing(estado, hoy.date() - dt.timedelta(days=1))
    if len(elegidas) < config.BRIEFING_MIN_NOTICIAS:
        _avisar(f"☀️ Hoy no hay Actualidad Exprés: ayer solo hubo {len(elegidas)} noticias "
                f"y hacen falta {config.BRIEFING_MIN_NOTICIAS} como mínimo.")
        return
    b = {
        "id": f"briefing-{hoy:%Y%m%d}", "tipo": "briefing", "seccion": "expres",
        "titulo": elegidas[0]["titulo"], "fuente": "Varios medios",
        "enlace": f"https://{config.REPOSITORIO.split('/')[0].lower()}.github.io/{config.REPOSITORIO.split('/')[-1]}/",
        "fecha_edicion": hoy.date().isoformat(), "estado": "pendiente", "creada": time.time(),
        "items": [{"titulo": n["titulo"], "texto": n.get("descripcion") or n.get("resumen") or "",
                   "fuente": n["fuente"], "seccion": n["seccion"], "enlace": n["enlace"],
                   "boe_id": n.get("boe_id")} for n in elegidas],
    }
    try:
        rutas = tarjetas.diapositivas(b)
        b["mensaje"] = _enviar(b, rutas)
        estado["noticias"][b["id"]] = b
        _log(f"Briefing con {len(elegidas)} noticias enviado")
    except telegram.ErrorTelegram as e:
        estado.pop("briefing_hecho", None)
        _log(f"No se pudo mandar el briefing: {e}")


def avisar_tokens(estado):
    hoy = ahora().date().isoformat()
    if estado.get("aviso_tokens") == hoy:
        return
    for nombre, fecha in (("Instagram", config.INSTAGRAM_TOKEN_FECHA), ("Threads", config.THREADS_TOKEN_FECHA)):
        if not fecha:
            continue
        try:
            dias = (ahora().date() - dt.date.fromisoformat(fecha)).days
        except ValueError:
            continue
        if dias >= 50:
            telegram.mensaje(f"🔑 El token de {nombre} tiene {dias} días y caduca a los 60. "
                             "Renuévalo siguiendo la guía (apartado «Renovar tokens»).")
            estado["aviso_tokens"] = hoy


# --- Pasadas completas --------------------------------------------------------------

def _comprobar_telegram():
    if not (config.TELEGRAM_TOKEN and config.TELEGRAM_ADMIN):
        raise SystemExit("Faltan los secretos TELEGRAM_TOKEN y/o TELEGRAM_ADMIN (mira el paso 5 de la guía).")


def recoger():
    _comprobar_telegram()
    estado = est.cargar()
    try:
        procesar_botones(estado)
    except (telegram.ErrorTelegram, fuentes.red.ErrorRed) as e:
        _log(f"No se pudieron leer tus botones esta vez: {e}")
    crear_briefing(estado)
    # El reloj llama cada pocos minutos para que lo que apruebas salga rápido,
    # pero las noticias nuevas (y la IA) solo se buscan cada MINUTOS_ENTRE_BUSQUEDAS.
    if time.time() - estado.get("ultima_busqueda", 0) >= config.MINUTOS_ENTRE_BUSQUEDAS * 60 - 90:
        buscar_noticias(estado)
        estado["ultima_busqueda"] = time.time()
    avisar_tokens(estado)
    est.limpiar(estado, config.DIAS_CONSERVAR)
    tarjetas.borrar_viejas(config.DIAS_CONSERVAR)
    est.guardar(estado)


def publicar():
    _comprobar_telegram()
    estado = est.cargar()
    publicar_aprobadas(estado)
    pagina.generar(estado)
    est.guardar(estado)
