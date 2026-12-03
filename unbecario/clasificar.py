"""Decide la sección de cada noticia y si merece avisarte."""

import functools
import re

from . import config
from .fuentes import normalizar


@functools.lru_cache(maxsize=None)
def _patron(palabra):
    p = re.escape(normalizar(palabra).strip())
    # Palabras cortas (pp, iva, pib, onu...) tienen que ir sueltas; las largas valen como raíz
    # ("impuesto" encaja con "impuestos").
    return re.compile(rf"\b{p}\b" if len(palabra.strip()) <= 4 else rf"\b{p}")


def contiene(texto_normalizado, palabra):
    return _patron(palabra).search(texto_normalizado) is not None


def seccion_por_palabras(noticia):
    """Primero mira solo el titular (es lo que manda); si no encaja nada, también el resumen."""
    titular = normalizar(noticia["titulo"])
    completo = normalizar(f"{noticia['titulo']} {noticia.get('resumen', '')}")
    for texto in (titular, completo):
        for clave in config.ORDEN_CLASIFICACION:
            if any(contiene(texto, p) for p in config.SECCIONES[clave]["palabras"]):
                return clave
    return None


def boe_interesa(noticia):
    texto = normalizar(noticia["titulo"])
    if noticia.get("boe_seccion") == "2A":
        return texto.strip().startswith("real decreto")
    return any(contiene(texto, p) for p in config.BOE_PALABRAS)


def clasificar(noticia, fuente):
    """Devuelve la sección o None si la noticia no interesa."""
    if fuente["tipo"] == "boe":
        if not boe_interesa(noticia):
            return None
        return seccion_por_palabras(noticia) or fuente["seccion"]
    if fuente.get("forzar_seccion"):
        return fuente["seccion"]
    seccion = seccion_por_palabras(noticia)
    if seccion:
        return seccion
    return None if fuente.get("solo_con_palabras") else fuente["seccion"]
