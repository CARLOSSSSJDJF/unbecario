"""Lectura de fuentes: RSS de medios e INE, y sumario diario del BOE."""

import datetime as dt
import email.utils
import hashlib
import html
import re
import unicodedata
import xml.etree.ElementTree as ET

from . import config, red

ETIQUETAS_HTML = re.compile(r"<[^>]+>")
ESPACIOS = re.compile(r"\s+")
# El INE empieza sus titulares con la fecha ("2 Diciembre 26. Encuesta..."): se quita.
FECHA_INICIAL = re.compile(r"^\d{1,2} [A-Za-zÁÉÍÓÚáéíóú]+ \d{2}\. ")


def id_de(url):
    return hashlib.sha1(url.strip().encode("utf-8")).hexdigest()[:12]


def limpiar_texto(texto):
    if not texto:
        return ""
    texto = html.unescape(ETIQUETAS_HTML.sub(" ", texto))
    return ESPACIOS.sub(" ", texto).strip()


def normalizar(texto):
    """minúsculas y sin tildes, con espacios a los lados para buscar palabras sueltas."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return f" {texto} "


def _fecha(texto):
    if not texto:
        return None
    texto = texto.strip()
    try:
        return email.utils.parsedate_to_datetime(texto).timestamp()
    except (TypeError, ValueError, IndexError):
        pass
    try:
        return dt.datetime.fromisoformat(texto.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _hijo(elemento, *nombres):
    for nombre in nombres:
        for hijo in elemento:
            etiqueta = hijo.tag.rsplit("}", 1)[-1]
            if etiqueta == nombre:
                return hijo
    return None


def _texto(elemento, *nombres):
    hijo = _hijo(elemento, *nombres)
    return (hijo.text or "").strip() if hijo is not None else ""


def parsear_rss(xml_bytes, fuente):
    """Devuelve una lista de noticias de un RSS 2.0 o un Atom."""
    raiz = ET.fromstring(xml_bytes)
    elementos = [e for e in raiz.iter() if e.tag.rsplit("}", 1)[-1] in ("item", "entry")]
    noticias = []
    for e in elementos:
        titulo = FECHA_INICIAL.sub("", limpiar_texto(_texto(e, "title")))
        enlace = _texto(e, "link")
        if not enlace:
            link = _hijo(e, "link")
            if link is not None:
                enlace = link.get("href", "")
        if not titulo or not enlace:
            continue
        resumen = limpiar_texto(_texto(e, "description", "summary", "encoded", "content"))
        fecha = _fecha(_texto(e, "pubDate", "published", "updated", "date"))
        noticias.append({
            "id": id_de(enlace),
            "titulo": titulo,
            "resumen": resumen[:1500],
            "enlace": enlace.strip(),
            "fuente": fuente["nombre"],
            "fecha": fecha,
            "seccion_defecto": fuente["seccion"],
        })
    return noticias


def parsear_boe(datos):
    """Recorre el sumario del BOE (JSON) y devuelve los apuntes de las secciones elegidas."""
    noticias = []
    sumario = (datos or {}).get("data", {}).get("sumario", {})
    diarios = sumario.get("diario", [])
    if isinstance(diarios, dict):
        diarios = [diarios]
    for diario in diarios:
        for seccion in _lista(diario.get("seccion")):
            if str(seccion.get("codigo", "")) not in config.BOE_SECCIONES:
                continue
            for depto in _lista(seccion.get("departamento")):
                nombre_depto = depto.get("nombre", "")
                items = list(_lista(depto.get("item")))
                for epigrafe in _lista(depto.get("epigrafe")):
                    items.extend(_lista(epigrafe.get("item")))
                for item in items:
                    url = item.get("url_html") or ""
                    if isinstance(url, dict):
                        url = url.get("texto", "")
                    titulo = limpiar_texto(item.get("titulo", ""))
                    if not titulo or not url:
                        continue
                    noticias.append({
                        "id": id_de(url),
                        "titulo": titulo,
                        "boe_seccion": str(seccion.get("codigo", "")),
                        "resumen": nombre_depto.title(),
                        "enlace": url,
                        "fuente": "BOE",
                        "fecha": None,
                        "seccion_defecto": "politica",
                        "boe_id": item.get("identificador", ""),
                    })
    return noticias


def _lista(valor):
    if valor is None:
        return []
    return valor if isinstance(valor, list) else [valor]


def leer(fuente, hoy=None):
    """Descarga y parsea una fuente. Lanza red.ErrorRed o ValueError si falla."""
    if fuente["tipo"] == "boe":
        hoy = hoy or dt.date.today()
        url = fuente["url"].format(fecha=hoy.strftime("%Y%m%d"))
        estado, datos = red.get_json(url)
        if estado == 404:
            return []  # domingo o día sin BOE
        if estado != 200:
            raise ValueError(f"BOE respondió {estado}")
        return parsear_boe(datos)
    estado, cuerpo = red.get(fuente["url"])
    if estado != 200:
        raise ValueError(f"respondió {estado}")
    try:
        return parsear_rss(cuerpo, fuente)
    except ET.ParseError as e:
        raise ValueError(f"no es un RSS válido ({e})")
