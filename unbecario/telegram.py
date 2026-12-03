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


def teclado_secciones(noticia_id):
    filas, fila = [], []
    for clave, sec in config.SECCIONES.items():
        fila.append({"text": sec["nombre"], "callback_data": f"set:{noticia_id}:{clave}"})
        if len(fila) == 2:
            filas.append(fila)
            fila = []
    if fila:
        filas.append(fila)
    return {"inline_keyboard": filas}


def texto_aviso(noticia):
    sec = config.SECCIONES[noticia["seccion"]]["nombre"]
    resumen = noticia.get("descripcion") or noticia.get("resumen") or "(sin resumen)"
    if len(resumen) > 600:
        resumen = resumen[:600].rsplit(" ", 1)[0] + "…"
    return (f"{sec.upper()} · {noticia['fuente']}\n\n"
            f"{noticia['titulo']}\n\n{resumen}\n\n{noticia['enlace']}")


def enviar_aviso(noticia, ruta_tarjeta):
    """Te manda la tarjeta ya hecha con los botones. Devuelve el message_id."""
    msg = _llamar("sendPhoto", {
        "chat_id": config.TELEGRAM_ADMIN,
        "caption": texto_aviso(noticia)[:1024],
        "reply_markup": teclado(noticia["id"]),
    }, {"photo": ruta_tarjeta})
    return msg["message_id"]


def mensaje(texto, responder_a=None, forzar_respuesta=False, sin_vista_previa=True):
    datos = {"chat_id": config.TELEGRAM_ADMIN, "text": texto[:4096],
             "disable_web_page_preview": "true" if sin_vista_previa else None,
             "reply_to_message_id": responder_a}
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


def responder_boton(callback_id, texto=""):
    try:
        _llamar("answerCallbackQuery", {"callback_query_id": callback_id, "text": texto})
    except ErrorTelegram:
        pass


def publicar_en_canal(ruta_tarjeta, pie):
    msg = _llamar("sendPhoto", {"chat_id": config.TELEGRAM_CANAL, "caption": pie[:1024]},
                  {"photo": ruta_tarjeta})
    return msg["message_id"]
