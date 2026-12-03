"""Uso:
    python -m unbecario recoger         lee tus botones en Telegram y busca noticias nuevas
    python -m unbecario publicar        publica lo que has aprobado
    python -m unbecario probar-fuentes  comprueba que cada fuente se puede leer
    python -m unbecario tarjeta "Titular" seccion   genera una tarjeta de prueba en tarjetas/prueba.jpg
"""

import sys

from . import ciclo, config, fuentes, tarjetas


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
