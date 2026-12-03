"""Uso:
    python -m unbecario recoger         lee tus botones en Telegram y busca noticias nuevas
    python -m unbecario publicar        publica lo que has aprobado
    python -m unbecario probar-fuentes  comprueba que cada fuente se puede leer
    python -m unbecario probar-instagram  comprueba la clave de Instagram (no publica nada)
    python -m unbecario probar-carrusel   prepara un carrusel en Instagram SIN publicarlo
    python -m unbecario tarjeta "Titular" seccion   genera una tarjeta de prueba en tarjetas/prueba.jpg
"""

import sys

from . import ciclo, config, fuentes, red, tarjetas


def probar_fuentes():
    fallos = 0
    for f in config.FUENTES:
        try:
            noticias = fuentes.leer(f, hoy=ciclo.ahora().date())
            ejemplo = noticias[0]["titulo"][:70] if noticias else "(sin noticias hoy)"
            print(f"OK    {f['nombre']:<18} {len(noticias):>3} noticias · {ejemplo}")
        except Exception as e:  # noqa: BLE001 - queremos ver cualquier fallo
            fallos += 1
            print(f"FALLA {f['nombre']:<18} {e}")
    return 1 if fallos == len(config.FUENTES) else 0


def probar_instagram():
    """Solo lee datos de la cuenta: no publica nada."""
    if not (config.INSTAGRAM_TOKEN and config.INSTAGRAM_USER_ID):
        print("FALTA  INSTAGRAM_TOKEN o INSTAGRAM_USER_ID en los secretos de GitHub")
        return 1
    base = f"{config.API_INSTAGRAM}/{config.INSTAGRAM_USER_ID}"
    clave = {"access_token": config.INSTAGRAM_TOKEN}
    _, cuenta = red.get_json(base, {"fields": "username,media_count", **clave})
    if "error" in cuenta:
        e = cuenta["error"]
        print(f"FALLA  cuenta: {e.get('message')} (codigo {e.get('code')}, tipo {e.get('type')})")
        return 1
    print(f"OK     cuenta @{cuenta.get('username')} · {cuenta.get('media_count')} publicaciones")
    _, limite = red.get_json(f"{base}/content_publishing_limit", {"fields": "quota_usage,config", **clave})
    if "error" in limite:
        e = limite["error"]
        print(f"FALLA  permiso de publicar: {e.get('message')} (codigo {e.get('code')})")
        return 1
    datos = (limite.get("data") or [{}])[0]
    total = (datos.get("config") or {}).get("quota_total", "?")
    print(f"OK     permiso de publicar · usadas {datos.get('quota_usage', 0)} de {total} en 24 h")
    return 0


def probar_carrusel():
    """Prepara un carrusel real en Instagram con dos tarjetas ya subidas, pero NO lo publica
    (no llama a media_publish). El borrador caduca solo en 24 h."""
    import os
    from . import redes
    if not (config.INSTAGRAM_TOKEN and config.INSTAGRAM_USER_ID):
        print("FALTA  INSTAGRAM_TOKEN o INSTAGRAM_USER_ID")
        return 1
    carpeta = tarjetas.CARPETA
    titular = sorted((f for f in os.listdir(carpeta) if f.endswith(".jpg") and not f.startswith("siguenos-")),
                     key=lambda f: os.path.getmtime(os.path.join(carpeta, f)))[-1]
    siguenos = sorted(f for f in os.listdir(carpeta) if f.startswith("siguenos-"))[0]
    urls = [redes.url_publica(titular), redes.url_publica(siguenos)]
    base = config.API_INSTAGRAM
    try:
        hijos = []
        for url in urls:
            print(f"...    preparando {url.rsplit('/', 1)[-1]}")
            hijo = redes._crear(base, {"image_url": url, "is_carousel_item": "true"})
            redes._esperar_contenedor(base, hijo, config.INSTAGRAM_TOKEN)
            hijos.append(hijo)
        print(f"OK     {len(hijos)} diapositivas aceptadas por Instagram")
        padre = redes._crear(base, {"media_type": "CAROUSEL", "children": ",".join(hijos),
                                    "caption": "Prueba de UnBecario (no se publica)"})
        redes._esperar_contenedor(base, padre, config.INSTAGRAM_TOKEN)
        _, info = red.get_json(f"{base}/{padre}", {"fields": "status_code",
                                                    "access_token": config.INSTAGRAM_TOKEN})
        print(f"OK     carrusel preparado y listo para publicar (estado: {info.get('status_code')}). "
              "NO se ha publicado.")
        return 0
    except (redes.ErrorPublicar, red.ErrorRed) as e:
        print(f"FALLA  {e}")
        return 1


def probar_ia():
    """Pide a la IA el resumen de un texto de ejemplo y enseña lo que responde."""
    from . import ia
    if not ia.disponible():
        print("FALTA  el secreto GEMINI_API_KEY (o IA_ACTIVA = False)")
        return 1
    mensajes = [{"role": "system", "content": "Resume en una frase, en español."},
                {"role": "user", "content": "El Consejo de Ministros ha aprobado hoy la subida del salario "
                                            "mínimo un 3 % para 2027, hasta 1.230 euros al mes en 14 pagas."}]
    try:
        print("OK     IA:", ia._pedir(mensajes))
        return 0
    except red.ErrorRed as e:
        print("FALLA ", e)
        return 1


def main(args):
    if not args:
        print(__doc__)
        return 0
    orden = args[0]
    if orden == "recoger":
        ciclo.recoger()
    elif orden == "publicar":
        ciclo.publicar()
    elif orden == "probar-fuentes":
        return probar_fuentes()
    elif orden == "probar-instagram":
        return probar_instagram()
    elif orden == "probar-ia":
        return probar_ia()
    elif orden == "probar-carrusel":
        return probar_carrusel()
    elif orden == "tarjeta":
        titulo = args[1] if len(args) > 1 else "Titular de prueba para ver la tarjeta"
        seccion = args[2] if len(args) > 2 else "politica"
        ruta = tarjetas.generar({"id": "prueba", "titulo": titulo, "seccion": seccion,
                                 "fuente": "Prueba"}, fecha=ciclo.ahora().date())
        print(ruta)
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
