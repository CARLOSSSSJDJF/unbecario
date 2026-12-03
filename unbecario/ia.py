"""Resumen automático de cada noticia con IA (GitHub Models: gratis, con límite diario).

Lee el texto de la noticia en la web del medio (si se deja) y pide a la IA un resumen
neutro, con sus propias palabras. Si algo falla, se usa el resumen del RSS como antes.
Tú siempre lo revisas en Telegram antes de publicar.
"""

import html
import json
import os
import re
import urllib.request

from . import config, red

URL = "https://models.github.ai/inference/chat/completions"
PARRAFOS = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S | re.I)
ETIQUETAS = re.compile(r"<[^>]+>")
NAVEGADOR = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

INSTRUCCIONES = (
    "Eres redactor de UnBecario, un medio informativo español. Resume la noticia que te paso "
    "en español, en {frases} frases y como máximo {caracteres} caracteres. Reglas:\n"
    "- Tono neutro e informativo: sin opiniones, sin adjetivos valorativos, sin tomar partido.\n"
    "- Usa SOLO datos que aparezcan en el texto. No inventes cifras, nombres ni fechas.\n"
    "- Escribe con tus propias palabras: no copies frases literales del medio.\n"
    "- Empieza por lo más importante (qué ha pasado) y luego el dato clave o el contexto.\n"
    "- Si es una ley o una norma, explica qué cambia en la práctica.\n"
    "- Devuelve solo el resumen, sin título, sin comillas y sin hashtags."
)


def _token():
    return os.environ.get("GITHUB_TOKEN", "").strip() or None


def disponible():
    return bool(config.IA_ACTIVA and _token())


def texto_de_la_web(url, maximo=7000):
    """Párrafos de la página de la noticia. Devuelve '' si el medio no deja leerla."""
    try:
        estado, cuerpo = red.get(url, {"User-Agent": NAVEGADOR, "Accept-Language": "es-ES,es;q=0.9"})
    except red.ErrorRed:
        return ""
    if estado != 200 or not cuerpo:
        return ""
    pagina = cuerpo.decode("utf-8", "replace")
    parrafos = []
    for p in PARRAFOS.findall(pagina):
        limpio = " ".join(html.unescape(ETIQUETAS.sub(" ", p)).split())
        if len(limpio) >= 60:  # fuera pies de foto, botones y avisos de cookies
            parrafos.append(limpio)
    return "\n".join(parrafos)[:maximo]


def _pedir(mensajes):
    datos = json.dumps({"model": config.IA_MODELO, "messages": mensajes,
                        "temperature": 0.2, "max_tokens": 400}).encode()
    peticion = urllib.request.Request(URL, data=datos, method="POST", headers={
        "Authorization": f"Bearer {_token()}", "Content-Type": "application/json",
        "Accept": "application/json", "User-Agent": red.AGENTE,
    })
    estado, cuerpo = red._abrir(peticion)
    respuesta = red._json(cuerpo)
    if estado != 200 or "choices" not in respuesta:
        error = respuesta.get("error", respuesta)
        raise red.ErrorRed(f"IA respondió {estado}: {str(error)[:300]}")
    return respuesta["choices"][0]["message"]["content"].strip()


def resumir(noticia, frases="3 a 5", caracteres=700):
    """Devuelve el resumen o None si no se ha podido (sin token, límite diario, error...)."""
    if not disponible():
        return None
    cuerpo = texto_de_la_web(noticia["enlace"]) if noticia.get("fuente") != "BOE" else ""
    if len(cuerpo) < 300:
        cuerpo = noticia.get("resumen", "") or ""
    if len(cuerpo) < 40:
        return None  # sin texto no hay nada que resumir: mejor no inventar
    mensajes = [
        {"role": "system", "content": INSTRUCCIONES.format(frases=frases, caracteres=caracteres)},
        {"role": "user", "content": f"Medio: {noticia.get('fuente', '')}\nTitular: {noticia['titulo']}\n\n"
                                    f"Texto de la noticia:\n{cuerpo}"},
    ]
    try:
        resumen = _pedir(mensajes)
    except (red.ErrorRed, KeyError, IndexError, TypeError) as e:
        print(f"IA: no se pudo resumir {noticia.get('id')}: {e}", flush=True)
        return None
    resumen = resumen.strip().strip('"«»').strip()
    if len(resumen) > caracteres + 200:
        resumen = resumen[:caracteres].rsplit(". ", 1)[0] + "."
    return resumen or None
