"""Bot de Telegram: te avisa de cada noticia, recoge tus botones y publica en el canal."""

import json

from . import config, red

API = "https://api.telegram.org/bot{token}/{metodo}"


class ErrorTelegram(Exception):
    pass


def _llamar(metodo, datos=None, archivos=None):
    if not config.TELEGRAM_TOKEN:
        raise ErrorTelegram("Falta el secreto TELEGRAM_TOKEN")
    url = API.format(token=config.TELEGRAM_TOKEN, metodo=metodo)
    datos = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v)
             for k, v in (datos or {}).items() if v is not None}
    if archivos:
        _, resp = red.post_multipart(url, datos, archivos)
    else:
        _, resp = red.post_form(url, datos)
    if not resp.get("ok"):
        raise ErrorTelegram(f"{metodo}: {resp.get('description', resp)}")
    return resp["result"]


def actualizaciones(desde):
    return _llamar("getUpdates", {"offset": desde, "timeout": 0,
                                  "allowed_updates": ["message", "callback_query"]})


def teclado(noticia_id):
    return {"inline_keyboard": [
        [{"text": "✅ Publicar", "callback_data": f"pub:{noticia_id}"},
         {"text": "✏️ Editar", "callback_data": f"edi:{noticia_id}"}],
        [{"text": "🎨 Sección", "callback_data": f"sec:{noticia_id}"},
         {"text": "❌ Descartar", "callback_data": f"des:{noticia_id}"}],
    ]}


def teclado_briefing(briefing_id):
    return {"inline_keyboard": [
        [{"text": "✅ Publicar", "callback_data": f"pub:{briefing_id}"},
         {"text": "✏️ Editar portada y cierre", "callback_data": f"edi:{briefing_id}"}],
        [{"text": "❌ Descartar", "callback_data": f"des:{briefing_id}"}],
    ]}


def teclado_secciones(noticia_id):
    filas, fila = [], []
    for clave, sec in config.SECCIONES.items():
        if sec.get("manual") and clave == "expres":
            continue
        fila.append({"text": sec["nombre"], "callback_data": f"set:{noticia_id}:{clave}"})
        if len(fila) == 2:
            filas.append(fila)
            fila = []
    if fila:
        filas.append(fila)
    return {"inline_keyboard": filas}


def texto_aviso(noticia):
    if noticia.get("tipo") == "briefing":
        lineas = "\n".join(f"{i}. {it['titulo']} ({it['fuente']})" for i, it in enumerate(noticia["items"], 1))
        return (f"☀️ ACTUALIDAD EXPRÉS · {noticia['fecha_edicion']}\n\n"
                f"Portada: {noticia['titulo']}\n\n{lineas}\n\n"
                f"Cierre: {noticia.get('cierre') or config.BRIEFING_CIERRE}")
    sec = config.SECCIONES[noticia["seccion"]]["nombre"]
    resumen = noticia.get("descripcion") or noticia.get("resumen") or "(sin resumen)"
    if len(resumen) > 600:
        resumen = resumen[:600].rsplit(" ", 1)[0] + "…"
    aviso_ia = "🤖 Resumen hecho con IA: revísalo antes de publicar.\n" if noticia.get("resumen_ia") else ""
    return (f"{sec.upper()} · {noticia['fuente']}\n\n"
            f"{noticia['titulo']}\n\n{aviso_ia}{resumen}\n\n{noticia['enlace']}")


def enviar_aviso(noticia, ruta_tarjeta):
    """Te manda la tarjeta ya hecha con los botones. Devuelve el message_id."""
    msg = _llamar("sendPhoto", {
        "chat_id": config.TELEGRAM_ADMIN,
        "caption": texto_aviso(noticia)[:1024],
        "reply_markup": teclado(noticia["id"]),
    }, {"photo": ruta_tarjeta})
    return msg["message_id"]


def enviar_album(rutas, pie=""):
    """Manda las diapositivas juntas (máximo 10) como álbum."""
    media, archivos = [], {}
    for i, ruta in enumerate(rutas[:10]):
        media.append({"type": "photo", "media": f"attach://f{i}"})
        archivos[f"f{i}"] = ruta
    if pie:
        media[0]["caption"] = pie[:1024]
    return _llamar("sendMediaGroup", {"chat_id": config.TELEGRAM_ADMIN, "media": media}, archivos)


def enviar_aviso_briefing(briefing, rutas):
    """Álbum con todas las diapositivas y, debajo, el mensaje con los botones. Devuelve su id."""
    enviar_album(rutas)
    return mensaje(texto_aviso(briefing), teclado_botones=teclado_briefing(briefing["id"]))


def mensaje(texto, responder_a=None, forzar_respuesta=False, sin_vista_previa=True, teclado_botones=None):
    datos = {"chat_id": config.TELEGRAM_ADMIN, "text": texto[:4096],
             "disable_web_page_preview": "true" if sin_vista_previa else None,
             "reply_to_message_id": responder_a, "reply_markup": teclado_botones}
    if forzar_respuesta:
        datos["reply_markup"] = {"force_reply": True, "input_field_placeholder": "Titular en la 1.ª línea"}
    return _llamar("sendMessage", datos)["message_id"]


def cambiar_botones(message_id, teclado_nuevo):
    try:
        _llamar("editMessageReplyMarkup", {"chat_id": config.TELEGRAM_ADMIN,
                                           "message_id": message_id, "reply_markup": teclado_nuevo})
    except ErrorTelegram:
        pass


def cambiar_pie(message_id, texto, quitar_botones=True):
    try:
        datos = {"chat_id": config.TELEGRAM_ADMIN, "message_id": message_id, "caption": texto[:1024]}
        if quitar_botones:
            datos["reply_markup"] = {"inline_keyboard": []}
        _llamar("editMessageCaption", datos)
    except ErrorTelegram:
        pass


def cambiar_texto(message_id, texto, quitar_botones=True):
    try:
        datos = {"chat_id": config.TELEGRAM_ADMIN, "message_id": message_id, "text": texto[:4096],
                 "disable_web_page_preview": "true"}
        if quitar_botones:
            datos["reply_markup"] = {"inline_keyboard": []}
        _llamar("editMessageText", datos)
    except ErrorTelegram:
        pass


def responder_boton(callback_id, texto=""):
    try:
        _llamar("answerCallbackQuery", {"callback_query_id": callback_id, "text": texto})
    except ErrorTelegram:
        pass


def publicar_en_canal(ruta_tarjeta, pie):
    msg = _llamar("sendPhoto", {"chat_id": config.TELEGRAM_CANAL, "caption": pie[:1024]},
                  {"photo": ruta_tarjeta})
    return msg["message_id"]
