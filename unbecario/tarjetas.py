"""Genera las diapositivas de cada post (1080x1350).

- Post normal: carrusel de 2 → titular + «síguenos».
- Actualidad Exprés: portada con fecha + una noticia por diapositiva + cierre con «síguenos».
"""

import datetime as dt
import hashlib
import os
import random

from PIL import Image, ImageChops, ImageDraw, ImageFont

from . import config

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIPOS = os.path.join(RAIZ, "tipografias")
CARPETA = os.path.join(RAIZ, "tarjetas")
LOGO = os.path.join(RAIZ, "marca", "logo.png")

ANCHO, ALTO = 1080, 1350
MARGEN = 80

DIAS = ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"]
MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO",
         "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]


# --- Utilidades de dibujo -------------------------------------------------------

def _fuente(nombre, tamano):
    return ImageFont.truetype(os.path.join(TIPOS, nombre), tamano)


def _anton(t):
    return _fuente("Anton-Regular.ttf", t)


def _mono(t, negrita=False):
    return _fuente("IBMPlexMono-Bold.ttf" if negrita else "IBMPlexMono-Regular.ttf", t)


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


def _recortar(lineas, maximo):
    if len(lineas) <= maximo:
        return lineas
    lineas = lineas[:maximo]
    lineas[-1] = lineas[-1].rstrip(".,;:") + "…"
    return lineas


def _ajustar(texto, dibujo, ancho, alto, grande=132, pequeno=60, max_lineas=None):
    """Busca el tamaño de Anton más grande con el que el texto cabe en el hueco."""
    for tamano in range(grande, pequeno - 1, -4):
        fuente = _anton(tamano)
        lineas = _partir(texto, fuente, ancho, dibujo)
        interlinea = int(tamano * 1.06)
        if max_lineas and len(lineas) > max_lineas:
            continue
        if len(lineas) * interlinea <= alto and all(dibujo.textlength(l, font=fuente) <= ancho for l in lineas):
            return fuente, lineas, interlinea
    fuente = _anton(pequeno)
    interlinea = int(pequeno * 1.06)
    tope = max(1, min(max_lineas or 99, alto // interlinea))
    return fuente, _recortar(_partir(texto, fuente, ancho, dibujo), tope), interlinea


def _espaciado(d, xy, texto, fuente, color, sep=4, anchor="lm"):
    """Texto con letras separadas (para etiquetas). Devuelve el ancho."""
    ancho = sum(d.textlength(c, font=fuente) + sep for c in texto) - sep
    x, y = xy
    if anchor == "mm":
        x -= ancho / 2
    elif anchor == "rm":
        x -= ancho
    for c in texto:
        d.text((x, y), c, font=fuente, fill=color, anchor="lm")
        x += d.textlength(c, font=fuente) + sep
    return ancho


def _grano(imagen, fuerza=0.16, semilla=None):
    """Textura de papel: ruido suave multiplicado sobre la imagen."""
    rnd = random.Random(semilla)
    pequeno = Image.effect_noise((ANCHO // 2, ALTO // 2), 48)
    pequeno = pequeno.rotate(rnd.choice([0, 90, 180, 270]), expand=False)
    ruido = pequeno.resize((ANCHO, ALTO), Image.BILINEAR).convert("RGB")
    ruido = ruido.point(lambda v: int(200 + v * 55 / 255))
    multiplicada = ImageChops.multiply(imagen, ruido)
    return Image.blend(imagen, multiplicada, fuerza)


def _lienzo(color):
    img = Image.new("RGB", (ANCHO, ALTO), _hex(color))
    return img, ImageDraw.Draw(img)


def _cabecera(d, etiqueta, texto, relleno=None, color_etiqueta=None):
    """Etiqueta de sección (con borde o rellena) a la izquierda y UNBECARIO a la derecha."""
    f = _mono(26, negrita=True)
    ancho = sum(d.textlength(c, font=f) + 4 for c in etiqueta) - 4
    caja = (MARGEN, MARGEN, MARGEN + ancho + 44, MARGEN + 58)
    if relleno:
        d.rounded_rectangle(caja, radius=3, fill=_hex(relleno))
    else:
        d.rounded_rectangle(caja, radius=3, outline=texto, width=2)
    _espaciado(d, (MARGEN + 22, MARGEN + 29), etiqueta, f, color_etiqueta or texto)
    d.text((ANCHO - MARGEN, MARGEN + 29), config.NOMBRE_MEDIO.upper(), font=_anton(38), fill=texto, anchor="rm")
    return MARGEN + 58


def _pie(d, texto, izquierda_suave, izquierda_fuerte, derecha):
    y = ALTO - MARGEN - 30
    d.line((MARGEN, y - 24, ANCHO - MARGEN, y - 24), fill=texto, width=3)
    f, fb = _mono(22), _mono(22, negrita=True)
    d.text((MARGEN, y), izquierda_suave, font=f, fill=texto, anchor="lm")
    d.text((MARGEN + d.textlength(izquierda_suave, font=f), y), izquierda_fuerte.upper(), font=fb,
           fill=texto, anchor="lm")
    d.text((ANCHO - MARGEN, y), derecha, font=f, fill=texto, anchor="rm")
    return y - 24


def _guardar(img, nombre, semilla):
    img = _grano(img, semilla=semilla)
    os.makedirs(CARPETA, exist_ok=True)
    ruta = os.path.join(CARPETA, nombre)
    img.save(ruta, "JPEG", quality=90, optimize=True)
    return ruta


def _fecha_corta(fecha):
    return fecha.strftime("%d · %m · %Y")


def _origen(n):
    if n.get("fuente") == "BOE" and n.get("boe_id"):
        return f"BOE · {n['boe_id']}"
    return n.get("fuente", "")


def _marca(img, d, centro_y, texto, ancho_max=760, alto_max=210):
    """El logo si existe (marca/logo.png); si no, el nombre en grande. Devuelve el borde inferior."""
    if os.path.exists(LOGO):
        logo = Image.open(LOGO).convert("RGBA")
        logo.thumbnail((ancho_max, alto_max))
        x = (ANCHO - logo.width) // 2
        y = int(centro_y - logo.height / 2)
        img.paste(logo, (x, y), logo)
        return y + logo.height
    fuente, _, _ = _ajustar(config.NOMBRE_MEDIO.upper(), d, ancho_max, alto_max, grande=190, pequeno=80)
    d.text((ANCHO / 2, centro_y), config.NOMBRE_MEDIO.upper(), font=fuente, fill=texto, anchor="mm")
    return centro_y + fuente.size * 0.55


def _caja_siguenos(d, y, texto, tamano=32):
    f = _mono(tamano, negrita=True)
    rotulo = f"{config.SIGUENOS_TITULO} EN {config.CUENTA.upper()}"
    ancho = sum(d.textlength(c, font=f) + 3 for c in rotulo) - 3
    alto = tamano * 2.3
    d.rounded_rectangle((ANCHO / 2 - ancho / 2 - 36, y, ANCHO / 2 + ancho / 2 + 36, y + alto),
                        radius=4, outline=texto, width=3)
    _espaciado(d, (ANCHO / 2, y + alto / 2), rotulo, f, texto, sep=3, anchor="mm")
    return y + alto


def _parrafo(d, texto, fuente, color, x, y, ancho, alto, interlinea, centrado=False):
    lineas = _recortar(_partir(texto, fuente, ancho, d), max(1, int(alto // interlinea)))
    for linea in lineas:
        if centrado:
            d.text((ANCHO / 2, y), linea, font=fuente, fill=color, anchor="ma")
        else:
            d.text((x, y), linea, font=fuente, fill=color)
        y += interlinea
    return y


# --- Post normal: diapositiva 1 (titular) -----------------------------------------

def generar(noticia, ruta=None, fecha=None):
    """Crea la diapositiva del titular y devuelve la ruta del JPG."""
    sec = config.SECCIONES[noticia["seccion"]]
    img, d = _lienzo(sec["color"])
    texto = _hex(sec["texto"])
    alto_cab = _cabecera(d, sec["etiqueta"], texto)
    fecha = fecha or dt.date.today()
    y_linea = _pie(d, texto, "FUENTE: ", _origen(noticia), _fecha_corta(fecha))

    arriba, abajo = alto_cab + 60, y_linea - 60
    fuente, lineas, interlinea = _ajustar(noticia["titulo"].upper(), d, ANCHO - 2 * MARGEN, abajo - arriba)
    y = arriba + (abajo - arriba - len(lineas) * interlinea) // 2
    for linea in lineas:
        d.text((MARGEN, y), linea, font=fuente, fill=texto)
        y += interlinea

    # El nombre lleva la versión: si editas la noticia, sale un archivo nuevo y
    # Instagram no puede quedarse con la imagen antigua en caché.
    if ruta:
        img = _grano(img, semilla=noticia["id"])
        img.save(ruta, "JPEG", quality=90, optimize=True)
        return ruta
    return _guardar(img, nombre_archivo(noticia), noticia["id"])


def nombre_archivo(noticia):
    return f"{noticia['id']}-v{noticia.get('version', 1)}.jpg"


# --- Post normal: diapositiva 2 («síguenos») -----------------------------------

def _huella_siguenos():
    partes = [config.CUENTA, config.SIGUENOS_TITULO, config.SIGUENOS_TEXTO, config.SIGUENOS_PIE,
              str(os.path.getsize(LOGO)) if os.path.exists(LOGO) else "sin-logo", "2"]
    return hashlib.md5("|".join(partes).encode()).hexdigest()[:8]


def nombre_siguenos(seccion):
    """Cambia de nombre si cambias el texto o pones el logo, para que Instagram no use la vieja."""
    return f"siguenos-{seccion}-{_huella_siguenos()}.jpg"


def siguenos(seccion):
    """Diapositiva de cierre con el logo y la llamada a seguirnos, en el color de la sección."""
    nombre = nombre_siguenos(seccion)
    ruta = os.path.join(CARPETA, nombre)
    if os.path.exists(ruta):
        return ruta
    sec = config.SECCIONES[seccion]
    img, d = _lienzo(sec["color"])
    texto = _hex(sec["texto"])

    abajo_marca = _marca(img, d, 470, texto)
    d.line((ANCHO / 2 - 140, abajo_marca + 50, ANCHO / 2 + 140, abajo_marca + 50), fill=texto, width=3)
    y = _parrafo(d, config.SIGUENOS_TEXTO, _mono(34), texto, MARGEN, abajo_marca + 100,
                 ANCHO - 2 * MARGEN - 80, 200, 50, centrado=True)
    _caja_siguenos(d, y + 50, texto)
    d.text((ANCHO / 2, ALTO - MARGEN - 20), config.SIGUENOS_PIE.upper(), font=_mono(22),
           fill=texto, anchor="mm")
    return _guardar(img, nombre, f"siguenos-{seccion}")


# --- Actualidad Exprés ----------------------------------------------------------

def _fecha_larga(fecha):
    return f"{fecha.day} DE {MESES[fecha.month - 1]}"


def _portada(b, fecha, total):
    sec = config.SECCIONES["expres"]
    img, d = _lienzo(sec["color"])
    texto = _hex(sec["texto"])
    alto_cab = _cabecera(d, sec["etiqueta"], texto, relleno=config.TINTA, color_etiqueta=_hex(config.CREMA))

    y = alto_cab + 70
    _espaciado(d, (MARGEN, y), DIAS[fecha.weekday()], _mono(30, negrita=True), texto, sep=6)
    fecha_txt = _fecha_larga(fecha)
    fuente_fecha, _, _ = _ajustar(fecha_txt, d, ANCHO - 2 * MARGEN, 140, grande=150, pequeno=80)
    d.text((MARGEN - 4, y + 40), fecha_txt, font=fuente_fecha, fill=texto)
    y = d.textbbox((MARGEN - 4, y + 40), fecha_txt, font=fuente_fecha)[3] + 36
    d.line((MARGEN, y, ANCHO - MARGEN, y), fill=texto, width=6)
    y += 44
    _espaciado(d, (MARGEN, y), "LO QUE PASÓ AYER", _mono(26, negrita=True), texto, sep=4)

    y_linea = _pie(d, texto, "", f"{total} NOTICIAS", "DESLIZA  →")
    arriba, abajo = y + 50, y_linea - 50
    fuente, lineas, interlinea = _ajustar(b["titulo"].upper(), d, ANCHO - 2 * MARGEN, abajo - arriba, grande=112)
    yy = arriba + (abajo - arriba - len(lineas) * interlinea) // 2
    for linea in lineas:
        d.text((MARGEN, yy), linea, font=fuente, fill=texto)
        yy += interlinea
    return img


def resumen_corto(texto, maximo=330):
    """Frases enteras hasta ~330 caracteres: el dato clave, no la noticia entera."""
    texto = " ".join((texto or "").split())
    if len(texto) <= maximo:
        return texto
    trozo, cuenta = [], 0
    for frase in texto.replace(". ", ".|").split("|"):
        if cuenta + len(frase) > maximo:
            break
        trozo.append(frase)
        cuenta += len(frase) + 1
    if trozo:
        return " ".join(trozo)
    return texto[:maximo].rsplit(" ", 1)[0] + "…"


def _diapositiva_noticia(item, numero, total, fecha):
    base = config.SECCIONES["expres"]
    img, d = _lienzo(base["color"])
    texto = _hex(base["texto"])
    sec = config.SECCIONES.get(item.get("seccion"), base)
    alto_cab = _cabecera(d, sec["etiqueta"], texto, relleno=sec["color"], color_etiqueta=_hex(sec["texto"]))
    y_linea = _pie(d, texto, "FUENTE: ", _origen(item), f"{numero:02d} / {total:02d}")

    y = alto_cab + 90
    d.text((MARGEN - 4, y), f"{numero:02d}", font=_anton(150), fill=_hex(sec["color"]))
    y += 200
    fuente, lineas, interlinea = _ajustar(item["titulo"].upper(), d, ANCHO - 2 * MARGEN, 260,
                                          grande=100, pequeno=56, max_lineas=2)
    if len(lineas) > 2:
        lineas = _recortar(lineas, 2)
    for linea in lineas:
        d.text((MARGEN, y), linea, font=fuente, fill=texto)
        y += interlinea
    y += 40
    d.line((MARGEN, y, MARGEN + 120, y), fill=_hex(sec["color"]), width=8)
    y += 44
    _parrafo(d, resumen_corto(item.get("texto")), _mono(32), texto, MARGEN, y,
             ANCHO - 2 * MARGEN, y_linea - 40 - y, 47)
    return img


def _cierre(b):
    img, d = _lienzo(config.TINTA)
    texto = _hex(config.CREMA)
    alto_cab = _cabecera(d, config.SECCIONES["expres"]["etiqueta"], texto)
    pregunta = b.get("cierre") or config.BRIEFING_CIERRE
    fuente, lineas, interlinea = _ajustar(pregunta.upper(), d, ANCHO - 2 * MARGEN, 420, grande=96, pequeno=52)
    y = alto_cab + 110
    for linea in lineas:
        d.text((MARGEN, y), linea, font=fuente, fill=texto)
        y += interlinea
    d.line((MARGEN, ALTO - 520, ANCHO - MARGEN, ALTO - 520), fill=texto, width=3)
    abajo = _marca(img, d, ALTO - 390, texto, ancho_max=560, alto_max=150)
    _caja_siguenos(d, abajo + 50, texto, tamano=28)
    return img


def nombres_briefing(b):
    base = f"{b['id']}-v{b.get('version', 1)}"
    return [f"{base}-{i:02d}.jpg" for i in range(len(b["items"]) + 2)]


def generar_briefing(b):
    """Devuelve las rutas de todas las diapositivas del briefing, en orden."""
    fecha = dt.date.fromisoformat(b["fecha_edicion"])
    total = len(b["items"])
    nombres = nombres_briefing(b)
    imagenes = [_portada(b, fecha, total)]
    imagenes += [_diapositiva_noticia(it, i + 1, total, fecha) for i, it in enumerate(b["items"])]
    imagenes.append(_cierre(b))
    return [_guardar(img, nombre, f"{b['id']}-{i}") for i, (img, nombre) in enumerate(zip(imagenes, nombres))]


# --- Todas las diapositivas de un post --------------------------------------------

def diapositivas(n, fecha=None, rehacer=False):
    """Rutas de todas las diapositivas del post, generando solo las que falten
    (o todas si rehacer=True). La primera es la que te llega a Telegram con los botones."""
    if n.get("tipo") == "briefing":
        rutas = [os.path.join(CARPETA, x) for x in nombres_briefing(n)]
        if rehacer or not all(os.path.exists(r) for r in rutas):
            rutas = generar_briefing(n)
        return rutas
    primera = os.path.join(CARPETA, nombre_archivo(n))
    if rehacer or not os.path.exists(primera):
        primera = generar(n, fecha=fecha)
    return [primera, siguenos(n["seccion"])]


def borrar_viejas(dias):
    if not os.path.isdir(CARPETA):
        return
    limite = dt.datetime.now().timestamp() - dias * 86400
    for nombre in os.listdir(CARPETA):
        ruta = os.path.join(CARPETA, nombre)
        if nombre.endswith(".jpg") and not nombre.startswith("siguenos-") and os.path.getmtime(ruta) < limite:
            os.remove(ruta)
