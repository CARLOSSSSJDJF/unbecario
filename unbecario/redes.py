"""Publicación en Instagram, Threads y el canal de Telegram, y texto listo para X."""

import os
import time

from . import config, red, telegram


class ErrorPublicar(Exception):
    pass


# --- Textos -----------------------------------------------------------------

def descripcion_briefing(b):
    cabecera = [f"☀️ Actualidad Exprés · {b['fecha_edicion'][8:10]}/{b['fecha_edicion'][5:7]}",
                f"Lo que pasó ayer, en {len(b['items'])} noticias:"]
    final = [b.get("cierre") or config.BRIEFING_CIERRE,
             f"#{config.NOMBRE_MEDIO} {config.HASHTAGS.get('expres', '')}".strip()]
    con_enlace = "\n\n".join(f"{i}. {it['titulo']}\nFuente: {it['fuente']} · {it['enlace']}"
                               for i, it in enumerate(b["items"], 1))
    sin_enlace = "\n".join(f"{i}. {it['titulo']} ({it['fuente']})" for i, it in enumerate(b["items"], 1))
    texto = "\n\n".join(cabecera + [con_enlace] + final)
    if len(texto) > 2200:  # si no caben los enlaces, al menos el nombre de cada fuente
        texto = "\n\n".join(cabecera + [sin_enlace] + final)
    return texto[:2200]


def descripcion_instagram(n):
    if n.get("tipo") == "briefing":
        return descripcion_briefing(n)
    cuerpo = n.get("descripcion") or n.get("resumen") or ""
    partes = [n["titulo"], cuerpo, f"Fuente: {n['fuente']}\n{n.get('enlace', '')}".strip(),
              f"#{config.NOMBRE_MEDIO} {config.HASHTAGS.get(n['seccion'], '')}".strip()]
    texto = "\n\n".join(p for p in partes if p)
    return texto[:2200]


def texto_threads(n):
    pie = f"\n\nFuente: {n['fuente']}\n{n['enlace']}"
    cuerpo = n["titulo"]
    extra = n.get("descripcion") or ""
    disponible = 500 - len(pie) - len(cuerpo) - 2
    if extra and disponible > 60:
        extra = extra if len(extra) <= disponible else extra[:disponible - 1].rsplit(" ", 1)[0] + "…"
        cuerpo = f"{cuerpo}\n\n{extra}"
    return (cuerpo + pie)[:500]


def texto_canal(n):
    cuerpo = n.get("descripcion") or n.get("resumen") or ""
    texto = f"{n['titulo']}\n\n{cuerpo}\n\nFuente: {n['fuente']}\n{n['enlace']}"
    if len(texto) > 1024:
        sobra = len(texto) - 1024 + 1
        cuerpo = cuerpo[:-sobra].rsplit(" ", 1)[0] + "…"
        texto = f"{n['titulo']}\n\n{cuerpo}\n\nFuente: {n['fuente']}\n{n['enlace']}"
    return texto


def texto_x(n):
    """X cuenta cada enlace como 23 caracteres."""
    pie = f"\n\nFuente: {n['fuente']}"
    disponible = 280 - 23 - 2 - len(pie)
    titulo = n["titulo"] if len(n["titulo"]) <= disponible else n["titulo"][:disponible - 1] + "…"
    return f"{titulo}{pie}\n{n['enlace']}"


# --- Instagram ----------------------------------------------------------------

def _esperar_contenedor(base, contenedor, token, intentos=12):
    for _ in range(intentos):
        _, r = red.get_json(f"{base}/{contenedor}", {"fields": "status_code", "access_token": token})
        estado = r.get("status_code")
        if estado == "FINISHED":
            return
        if estado in ("ERROR", "EXPIRED"):
            raise ErrorPublicar(f"el contenedor falló: {estado}")
        time.sleep(5)
    raise ErrorPublicar("el contenedor no terminó a tiempo")


def _crear(base, datos):
    _, r = red.post_form(f"{base}/{config.INSTAGRAM_USER_ID}/media",
                         {**datos, "access_token": config.INSTAGRAM_TOKEN})
    if "id" not in r:
        raise ErrorPublicar(f"Instagram: {r.get('error', r)}")
    return r["id"]


def publicar_instagram(n, urls):
    """Una imagen sola o un carrusel (2 a 10 imágenes)."""
    if not (config.INSTAGRAM_TOKEN and config.INSTAGRAM_USER_ID):
        raise ErrorPublicar("faltan INSTAGRAM_TOKEN o INSTAGRAM_USER_ID")
    if isinstance(urls, str):
        urls = [urls]
    base = config.API_INSTAGRAM
    pie = descripcion_instagram(n)
    if len(urls) == 1:
        contenedor = _crear(base, {"image_url": urls[0], "caption": pie})
    else:
        hijos = []
        for url in urls[:10]:
            hijo = _crear(base, {"image_url": url, "is_carousel_item": "true"})
            _esperar_contenedor(base, hijo, config.INSTAGRAM_TOKEN)
            hijos.append(hijo)
        contenedor = _crear(base, {"media_type": "CAROUSEL", "children": ",".join(hijos), "caption": pie})
    _esperar_contenedor(base, contenedor, config.INSTAGRAM_TOKEN)
    _, p = red.post_form(f"{base}/{config.INSTAGRAM_USER_ID}/media_publish", {
        "creation_id": contenedor, "access_token": config.INSTAGRAM_TOKEN,
    })
    if "id" not in p:
        raise ErrorPublicar(f"Instagram: {p.get('error', p)}")
    return p["id"]


# --- Threads ------------------------------------------------------------------

def publicar_threads(n, url_imagen):
    if not (config.THREADS_TOKEN and config.THREADS_USER_ID):
        raise ErrorPublicar("faltan THREADS_TOKEN o THREADS_USER_ID")
    base = config.API_THREADS
    _, r = red.post_form(f"{base}/{config.THREADS_USER_ID}/threads", {
        "media_type": "IMAGE", "image_url": url_imagen, "text": texto_threads(n),
        "access_token": config.THREADS_TOKEN,
    })
    if "id" not in r:
        raise ErrorPublicar(f"Threads: {r.get('error', r)}")
    _esperar_contenedor(base, r["id"], config.THREADS_TOKEN)
    _, p = red.post_form(f"{base}/{config.THREADS_USER_ID}/threads_publish", {
        "creation_id": r["id"], "access_token": config.THREADS_TOKEN,
    })
    if "id" not in p:
        raise ErrorPublicar(f"Threads: {p.get('error', p)}")
    return p["id"]


# --- Canal de Telegram --------------------------------------------------------

def publicar_canal(n, ruta_tarjeta):
    if not config.TELEGRAM_CANAL:
        raise ErrorPublicar("falta TELEGRAM_CANAL")
    return telegram.publicar_en_canal(ruta_tarjeta, texto_canal(n))


# --- Todo junto ---------------------------------------------------------------

def url_publica(nombre_archivo):
    return (f"https://raw.githubusercontent.com/{config.REPOSITORIO}/{config.RAMA}"
            f"/tarjetas/{nombre_archivo}")


def imagen_disponible(url, intentos=6):
    for _ in range(intentos):
        try:
            estado, _ = red.get(url)
            if estado == 200:
                return True
        except red.ErrorRed:
            pass
        time.sleep(10)
    return False


def redes_activas():
    """Solo se publica en las redes que tienen sus claves puestas en GitHub."""
    activas = []
    if config.INSTAGRAM_TOKEN and config.INSTAGRAM_USER_ID:
        activas.append("instagram")
    if config.THREADS_TOKEN and config.THREADS_USER_ID:
        activas.append("threads")
    if config.TELEGRAM_CANAL:
        activas.append("canal")
    return activas


def publicar_todo(n, rutas):
    """Publica en cada red activa que falte y devuelve {red: 'ok' o el error}.
    Instagram recibe el carrusel entero; Threads y el canal, la primera diapositiva.
    Las redes que ya salieron bien en una pasada anterior no se repiten."""
    if isinstance(rutas, str):
        rutas = [rutas]
    activas = redes_activas()
    if config.MODO_PRUEBA:
        return {red: "simulado" for red in activas} or {"ninguna red configurada": "simulado"}
    resultado = {k: v for k, v in n.get("redes", {}).items() if k in activas}
    urls = [url_publica(os.path.basename(r)) for r in rutas]
    necesita_url = "instagram" in activas or "threads" in activas
    lista = all(imagen_disponible(u) for u in urls) if necesita_url else True
    funciones = {"instagram": (publicar_instagram, urls), "threads": (publicar_threads, urls[0]),
                 "canal": (publicar_canal, rutas[0])}
    for nombre in activas:
        if resultado.get(nombre) == "ok":
            continue
        if nombre != "canal" and not lista:
            resultado[nombre] = "las imágenes aún no están en GitHub; se reintentará"
            continue
        funcion, arg = funciones[nombre]
        try:
            funcion(n, arg)
            resultado[nombre] = "ok"
        except (ErrorPublicar, red.ErrorRed, telegram.ErrorTelegram) as e:
            resultado[nombre] = str(e)[:200]
    return resultado or {"ninguna red configurada": "sin publicar"}
