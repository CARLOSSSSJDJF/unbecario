"""Genera la imagen de cada post (1080x1350) con la plantilla de su sección."""

import datetime as dt
import os
import random

from PIL import Image, ImageChops, ImageDraw, ImageFont

from . import config

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIPOS = os.path.join(RAIZ, "tipografias")
CARPETA = os.path.join(RAIZ, "tarjetas")

ANCHO, ALTO = 1080, 1350
MARGEN = 80


def _fuente(nombre, tamano):
    return ImageFont.truetype(os.path.join(TIPOS, nombre), tamano)


def _hex(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def _partir(texto, fuente, ancho_max, dibujo):
    palabras = texto.split()
    lineas, actual = [], ""
    for palabra in palabras:
        prueba = f"{actual} {palabra}".strip()
        if dibujo.textlength(prueba, font=fuente) <= ancho_max:
            actual = prueba
        else:
            if actual:
                lineas.append(actual)
            actual = palabra
    if actual:
        lineas.append(actual)
    return lineas


def _ajustar_titular(texto, dibujo, ancho, alto):
    """Busca el tamaño más grande con el que el titular cabe en el hueco."""
    for tamano in range(132, 59, -4):
        fuente = _fuente("Anton-Regular.ttf", tamano)
        lineas = _partir(texto, fuente, ancho, dibujo)
        interlinea = int(tamano * 1.06)
        if len(lineas) * interlinea <= alto and all(
            dibujo.textlength(l, font=fuente) <= ancho for l in lineas
        ):
            return fuente, lineas, interlinea
    fuente = _fuente("Anton-Regular.ttf", 60)
    lineas = _partir(texto, fuente, ancho, dibujo)
    interlinea = 64
    maximo = alto // interlinea
    if len(lineas) > maximo:
        lineas = lineas[:maximo]
        lineas[-1] = lineas[-1].rstrip(".,;:") + "…"
    return fuente, lineas, interlinea


def _grano(imagen, fuerza=0.16, semilla=None):
    """Textura de papel: ruido suave multiplicado sobre la imagen."""
    rnd = random.Random(semilla)
    pequeno = Image.effect_noise((ANCHO // 2, ALTO // 2), 48)
    pequeno = pequeno.rotate(rnd.choice([0, 90, 180, 270]), expand=False)
    ruido = pequeno.resize((ANCHO, ALTO), Image.BILINEAR).convert("RGB")
    ruido = ruido.point(lambda v: int(200 + v * 55 / 255))
    multiplicada = ImageChops.multiply(imagen, ruido)
    return Image.blend(imagen, multiplicada, fuerza)


def generar(noticia, ruta=None, fecha=None):
    """Crea la tarjeta y devuelve la ruta del JPG."""
    sec = config.SECCIONES[noticia["seccion"]]
    fondo, texto = _hex(sec["color"]), _hex(sec["texto"])
    img = Image.new("RGB", (ANCHO, ALTO), fondo)
    d = ImageDraw.Draw(img)

    # Cabecera: etiqueta de sección con borde y nombre del medio.
    f_etiqueta = _fuente("IBMPlexMono-Bold.ttf", 26)
    etiqueta = sec["etiqueta"]
    espaciado = 4
    ancho_etq = sum(d.textlength(c, font=f_etiqueta) + espaciado for c in etiqueta) - espaciado
    caja = (MARGEN, MARGEN, MARGEN + ancho_etq + 44, MARGEN + 58)
    d.rounded_rectangle(caja, radius=3, outline=texto, width=2)
    x = MARGEN + 22
    for c in etiqueta:
        d.text((x, MARGEN + 29), c, font=f_etiqueta, fill=texto, anchor="lm")
        x += d.textlength(c, font=f_etiqueta) + espaciado
    f_marca = _fuente("Anton-Regular.ttf", 38)
    d.text((ANCHO - MARGEN, MARGEN + 29), config.NOMBRE_MEDIO.upper(), font=f_marca, fill=texto, anchor="rm")

    # Pie: línea, fuente y fecha.
    y_pie = ALTO - MARGEN - 30
    d.line((MARGEN, y_pie - 24, ANCHO - MARGEN, y_pie - 24), fill=texto, width=3)
    f_pie = _fuente("IBMPlexMono-Regular.ttf", 22)
    f_pie_b = _fuente("IBMPlexMono-Bold.ttf", 22)
    origen = "BOE" if noticia["seccion"] == "boe" else noticia["fuente"]
    if noticia["seccion"] == "boe" and noticia.get("boe_id"):
        origen = f"BOE · {noticia['boe_id']}"
    d.text((MARGEN, y_pie), "FUENTE: ", font=f_pie, fill=texto, anchor="lm")
    d.text((MARGEN + d.textlength("FUENTE: ", font=f_pie), y_pie), origen.upper(),
           font=f_pie_b, fill=texto, anchor="lm")
    fecha = fecha or dt.date.today()
    d.text((ANCHO - MARGEN, y_pie), fecha.strftime("%d · %m · %Y"), font=f_pie, fill=texto, anchor="rm")

    # Titular centrado en el hueco libre.
    arriba, abajo = MARGEN + 58 + 60, y_pie - 24 - 60
    fuente, lineas, interlinea = _ajustar_titular(
        noticia["titulo"].upper(), d, ANCHO - 2 * MARGEN, abajo - arriba
    )
    alto_bloque = len(lineas) * interlinea
    y = arriba + (abajo - arriba - alto_bloque) // 2
    for linea in lineas:
        d.text((MARGEN, y), linea, font=fuente, fill=texto)
        y += interlinea

    img = _grano(img, semilla=noticia["id"])
    os.makedirs(CARPETA, exist_ok=True)
    # El nombre lleva la versión: si editas la noticia, sale un archivo nuevo y
    # Instagram no puede quedarse con la imagen antigua en caché.
    ruta = ruta or os.path.join(CARPETA, nombre_archivo(noticia))
    img.save(ruta, "JPEG", quality=90, optimize=True)
    return ruta


def nombre_archivo(noticia):
    return f"{noticia['id']}-v{noticia.get('version', 1)}.jpg"


def borrar_viejas(dias):
    if not os.path.isdir(CARPETA):
        return
    limite = dt.datetime.now().timestamp() - dias * 86400
    for nombre in os.listdir(CARPETA):
        ruta = os.path.join(CARPETA, nombre)
        if nombre.endswith(".jpg") and os.path.getmtime(ruta) < limite:
            os.remove(ruta)
