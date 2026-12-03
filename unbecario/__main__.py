"""Uso:
    python -m unbecario recoger         lee tus botones en Telegram y busca noticias nuevas
    python -m unbecario publicar        publica lo que has aprobado
    python -m unbecario probar-fuentes  comprueba que cada fuente se puede leer
    python -m unbecario probar-instagram  comprueba la clave de Instagram (no publica nada)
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
