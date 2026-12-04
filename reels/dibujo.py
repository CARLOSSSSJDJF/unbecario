"""Biblioteca visual de los Reels de UnBecario: todo dibujado por código, con la paleta del medio.

Cada escena es una función escena(c, t, dur, datos) donde t son los segundos desde el corte.
Las entradas son rápidas (≤0,35 s) porque en redes cada idea dura 2-3 segundos.
"""

import math
import os
import random

from PIL import Image, ImageChops, ImageDraw, ImageFont

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIPOS = os.path.join(RAIZ, "tipografias")

W, H = 1080, 1920
SS = 2

CREMA = (237, 228, 208)
PAPEL = (250, 246, 236)
TINTA = (43, 38, 32)
TEAL = (47, 93, 90)
ROJO = (168, 71, 58)
OCRE = (192, 138, 46)
AZUL = (63, 88, 115)
OLIVA = (94, 106, 60)
MALVA = (107, 78, 110)
ROSA = (201, 144, 127)
GRIS = (196, 186, 164)
PIEL = (226, 196, 160)

COLORES = {"azul": AZUL, "rojo": ROJO, "teal": TEAL, "verde": TEAL, "ocre": OCRE, "amarillo": OCRE,
           "oliva": OLIVA, "malva": MALVA, "morado": MALVA, "rosa": ROSA, "gris": GRIS, "tinta": TINTA,
           "negro": TINTA}
CICLO = [AZUL, ROJO, OCRE, TEAL, MALVA, OLIVA, ROSA]


def color(nombre, defecto=AZUL):
    return COLORES.get(str(nombre or "").lower().strip(), defecto)


# --- Utilidades -------------------------------------------------------------------

_cache_fuentes = {}


def fuente(nombre, t):
    clave = (nombre, max(2, int(t * SS)))
    if clave not in _cache_fuentes:
        _cache_fuentes[clave] = ImageFont.truetype(os.path.join(TIPOS, nombre), clave[1])
    return _cache_fuentes[clave]


def ANTON(t):
    return fuente("Anton-Regular.ttf", t)


def MONO(t):
    return fuente("IBMPlexMono-Bold.ttf", t)


def limitar(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def tramo(t, inicio, dur):
    return limitar((t - inicio) / dur) if dur > 0 else float(t >= inicio)


def salida(x):
    return 1 - (1 - x) ** 3


def rebote(x):
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def mezcla(c1, c2, k):
    return tuple(int(a + (b - a) * k) for a, b in zip(c1, c2))


PERMITIDOS = set("ABCDEFGHIJKLMNÑOPQRSTUVWXYZÁÉÍÓÚÜabcdefghijklmnñopqrstuvwxyzáéíóúü0123456789 "
                 ".,:;¿?¡!%€$-–'\"«»º/&+()…")
SUSTITUTOS = {"≠": " NO ES ", "→": " ", "←": " ", "=": " ES ", "≈": " CASI ", "·": " ", "“": "\"", "”": "\"",
              "’": "'", "‘": "'", "—": "-", "×": "X"}


def limpio(txt):
    """Quita símbolos que la tipografía no tiene, para que nunca salga un cuadradito."""
    txt = str(txt or "")
    for a, b in SUSTITUTOS.items():
        txt = txt.replace(a, b)
    nucleo = " ".join("".join(ch for ch in txt if ch in PERMITIDOS).split())
    # conserva un espacio al principio/final: se usa para medir la separación entre palabras
    return (" " if txt[:1].isspace() else "") + nucleo + (" " if txt[-1:].isspace() and nucleo else "")


def formatear(n):
    return f"{int(n):,}".replace(",", ".")


class Lienzo:
    def __init__(self, fondo=CREMA):
        self.img = Image.new("RGB", (W * SS, H * SS), fondo)
        self.d = ImageDraw.Draw(self.img)

    @staticmethod
    def p(v):
        return v * SS

    def _g(self, grosor):
        return max(1, int(grosor * SS))

    def circulo(self, x, y, r, relleno=None, borde=TINTA, grosor=6):
        p = self.p
        r = max(r, .5)
        self.d.ellipse((p(x - r), p(y - r), p(x + r), p(y + r)), fill=relleno,
                       outline=borde, width=self._g(grosor) if borde else 0)

    def caja(self, x0, y0, x1, y1, relleno=None, borde=TINTA, grosor=6, radio=14):
        if x1 <= x0 or y1 <= y0:
            return
        p = self.p
        self.d.rounded_rectangle((p(x0), p(y0), p(x1), p(y1)), radius=p(min(radio, (x1 - x0) / 2, (y1 - y0) / 2)),
                                 fill=relleno, outline=borde, width=self._g(grosor) if borde else 0)

    def linea(self, puntos, color=TINTA, grosor=6):
        self.d.line([(self.p(x), self.p(y)) for x, y in puntos], fill=color, width=self._g(grosor), joint="curve")
        for x, y in (puntos[0], puntos[-1]):
            self.circulo(x, y, grosor / 2, relleno=color, borde=None)

    def poligono(self, puntos, relleno=None, borde=TINTA, grosor=6):
        self.d.polygon([(self.p(x), self.p(y)) for x, y in puntos], fill=relleno,
                       outline=borde, width=self._g(grosor) if borde else 0)

    def arco(self, x, y, r, inicio, fin, color=TINTA, grosor=6):
        p = self.p
        self.d.arc((p(x - r), p(y - r), p(x + r), p(y + r)), start=inicio, end=fin, fill=color, width=self._g(grosor))

    def texto(self, x, y, txt, f, color=TINTA, ancla="mm"):
        txt = limpio(txt).strip()
        self.d.text((self.p(x), self.p(y)), txt, font=f, fill=color, anchor=ancla)

    def ancho(self, txt, f):
        return self.d.textlength(limpio(txt), font=f) / SS

    def ajustar(self, txt, grande, ancho_max, minimo=40, mono=False):
        hace = MONO if mono else ANTON
        t = grande
        while t > minimo and self.ancho(txt, hace(t)) > ancho_max:
            t -= 4
        return hace(t)


def grano():
    random.seed(7)
    ruido = Image.effect_noise((W // 2, H // 2), 40).resize((W, H), Image.BILINEAR)
    return ruido.point(lambda v: int(232 + v * 23 / 255)).convert("RGB")


def componer(c, granulado, zoom=1.0, dx=0.0, dy=0.0):
    """Reduce al tamaño final aplicando el «golpe de cámara» (zoom y temblor)."""
    if zoom != 1.0 or dx or dy:
        ancho, alto = W * SS / zoom, H * SS / zoom
        cx, cy = W * SS / 2 + dx * SS, H * SS / 2 + dy * SS
        cx = min(max(cx, ancho / 2), W * SS - ancho / 2)
        cy = min(max(cy, alto / 2), H * SS - alto / 2)
        caja = (cx - ancho / 2, cy - alto / 2, cx + ancho / 2, cy + alto / 2)
        img = c.img.resize((W, H), Image.LANCZOS, box=caja)
    else:
        img = c.img.resize((W, H), Image.LANCZOS)
    return ImageChops.multiply(img, granulado)


# --- Personajes y objetos -----------------------------------------------------------

def monigote(c, x, y, s=1.0, col=AZUL, gesto="normal", t=0.0, aparicion=1.0, nombre=None, cartel=None,
             color_cartel=OCRE):
    """(x, y) = pies. gesto: normal, saluda, senala, contento, triste, piensa."""
    if aparicion <= 0:
        return
    if aparicion < 1:
        s *= rebote(aparicion)
    g = 6 * max(s, .6)
    triste = gesto == "triste"
    caida = 12 * s if triste else 0
    cab = (x, y - 205 * s + caida)
    c.linea([(x - 22 * s, y - 70 * s), (x - 26 * s, y)], grosor=g * 2.4)
    c.linea([(x + 22 * s, y - 70 * s), (x + 26 * s, y)], grosor=g * 2.4)
    hi, hd = (x - 48 * s, y - 145 * s + caida), (x + 48 * s, y - 145 * s + caida)

    def brazo(hombro, angulo_grados, lado):
        a = math.radians(angulo_grados)
        mano = (hombro[0] + lado * 72 * s * math.cos(a), hombro[1] - 72 * s * math.sin(a))
        c.linea([hombro, mano], grosor=g * 2)
        return mano

    osc = math.sin(t * 9)
    if gesto == "saluda":
        brazo(hi, -70, -1)
        brazo(hd, 70 + 22 * osc, 1)
    elif gesto == "senala":
        brazo(hi, -70, -1)
        brazo(hd, 25, 1)
    elif gesto == "contento":
        brazo(hi, 60 + 10 * osc, -1)
        brazo(hd, 60 - 10 * osc, 1)
    elif gesto == "piensa":
        brazo(hi, -70, -1)
        c.linea([hd, (x + 30 * s, y - 175 * s)], grosor=g * 2)
    elif triste:
        brazo(hi, -85, -1)
        brazo(hd, -85, 1)
    else:
        brazo(hi, -72, -1)
        brazo(hd, -72, 1)
    c.caja(x - 55 * s, y - 165 * s + caida, x + 55 * s, y - 60 * s, relleno=col, radio=34 * s)
    c.circulo(*cab, 42 * s, relleno=PIEL)
    ojo_y = cab[1] - 6 * s
    c.circulo(cab[0] - 14 * s, ojo_y, 5 * s, relleno=TINTA, borde=None)
    c.circulo(cab[0] + 14 * s, ojo_y, 5 * s, relleno=TINTA, borde=None)
    if gesto in ("contento", "saluda"):
        c.arco(cab[0], cab[1] + 6 * s, 16 * s, 20, 160, grosor=4 * max(s, .6))
    elif triste:
        c.arco(cab[0], cab[1] + 28 * s, 14 * s, 200, 340, grosor=4 * max(s, .6))
    if gesto == "piensa":
        for i, r in enumerate((10, 16, 24)):
            c.circulo(x + (70 + i * 34) * s, y - (250 + i * 40) * s, r * s, relleno=PAPEL, grosor=4)
    if cartel:
        f = c.ajustar(cartel, 34 * s, 520, minimo=20, mono=True)
        ancho = c.ancho(cartel, f) + 40 * s
        cy = cab[1] - 100 * s
        c.caja(x - ancho / 2, cy - 32 * s, x + ancho / 2, cy + 32 * s, relleno=color_cartel, radio=8)
        c.texto(x, cy, cartel, f, CREMA)
    if nombre:
        f = c.ajustar(nombre, 40 * max(s, .8), 460, minimo=22)
        ancho = c.ancho(nombre, f) + 36
        c.caja(x - ancho / 2, y + 22, x + ancho / 2, y + 22 + f.size / SS * 1.35, relleno=TINTA, borde=None, radio=8)
        c.texto(x, y + 22 + f.size / SS * .68, nombre, f, CREMA)


def urna(c, x, y, s=1.0):
    c.caja(x - 170 * s, y - 220 * s, x + 170 * s, y, relleno=PAPEL, radio=18 * s)
    c.caja(x - 190 * s, y - 250 * s, x + 190 * s, y - 210 * s, relleno=TEAL, radio=10 * s)
    c.caja(x - 70 * s, y - 238 * s, x + 70 * s, y - 222 * s, relleno=TINTA, borde=None, radio=6)


def papeleta(c, x, y, ang=0.0, s=1.0):
    w, h = 64 * s, 86 * s
    ca, sa = math.cos(ang), math.sin(ang)
    pts = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
    c.poligono([(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in pts], relleno=PAPEL)
    c.linea([(x - 14 * s, y), (x - 2 * s, y + 14 * s), (x + 18 * s, y - 16 * s)], color=ROJO, grosor=6 * s)


def icono(c, nombre, x, y, s, t):
    """Objetos de la biblioteca. Los que no existan se dibujan como un documento."""
    n = (nombre or "").lower()
    if n in ("balanza", "justicia"):
        incl = .12 * math.sin(t * 3)
        c.linea([(x, y - 230 * s), (x, y + 150 * s)], grosor=14 * s)
        c.caja(x - 120 * s, y + 150 * s, x + 120 * s, y + 185 * s, relleno=TINTA, borde=None)
        brazo_i = (x - 230 * s, y - 200 * s + 230 * s * incl)
        brazo_d = (x + 230 * s, y - 200 * s - 230 * s * incl)
        c.linea([brazo_i, brazo_d], grosor=12 * s)
        for bx, by in (brazo_i, brazo_d):
            c.linea([(bx, by), (bx - 70 * s, by + 120 * s)], grosor=5 * s)
            c.linea([(bx, by), (bx + 70 * s, by + 120 * s)], grosor=5 * s)
            c.caja(bx - 95 * s, by + 115 * s, bx + 95 * s, by + 150 * s, relleno=OCRE, radio=16 * s)
        c.circulo(x, y - 240 * s, 22 * s, relleno=OCRE)
    elif n in ("billetes", "dinero", "euros"):
        for i in range(4):
            dy = -i * 46 * s + 8 * math.sin(t * 5 + i)
            c.caja(x - 230 * s + i * 14 * s, y + dy - 120 * s, x + 230 * s + i * 14 * s, y + dy + 120 * s,
                   relleno=mezcla(OLIVA, CREMA, .35), radio=14 * s)
            c.circulo(x + i * 14 * s, y + dy, 62 * s, relleno=mezcla(OLIVA, CREMA, .6), grosor=5)
            c.texto(x + i * 14 * s, y + dy, "€", ANTON(90 * s), TINTA)
    elif n in ("casa", "vivienda"):
        c.caja(x - 200 * s, y - 120 * s, x + 200 * s, y + 200 * s, relleno=PAPEL, radio=8)
        c.poligono([(x - 250 * s, y - 110 * s), (x, y - 330 * s), (x + 250 * s, y - 110 * s)], relleno=ROJO)
        c.caja(x - 50 * s, y + 40 * s, x + 50 * s, y + 200 * s, relleno=OCRE, radio=6)
        c.caja(x - 160 * s, y - 60 * s, x - 80 * s, y + 20 * s, relleno=AZUL, radio=6)
        c.caja(x + 80 * s, y - 60 * s, x + 160 * s, y + 20 * s, relleno=AZUL, radio=6)
    elif n in ("reloj", "tiempo"):
        r = 260 * s
        c.circulo(x, y, r, relleno=PAPEL, grosor=10)
        for i in range(12):
            a = math.radians(i * 30)
            c.linea([(x + (r - 30) * math.sin(a), y - (r - 30) * math.cos(a)),
                     (x + (r - 12) * math.sin(a), y - (r - 12) * math.cos(a))], grosor=6)
        a1, a2 = t * 2 * math.pi * 1.5, t * 2 * math.pi / 8
        c.linea([(x, y), (x + (r - 50) * math.sin(a1), y - (r - 50) * math.cos(a1))], grosor=10, color=ROJO)
        c.linea([(x, y), (x + (r - 100) * math.sin(a2), y - (r - 100) * math.cos(a2))], grosor=14)
    elif n in ("calendario", "fecha"):
        c.caja(x - 260 * s, y - 260 * s, x + 260 * s, y + 260 * s, relleno=PAPEL, grosor=10, radio=24)
        c.caja(x - 260 * s, y - 260 * s, x + 260 * s, y - 130 * s, relleno=ROJO, grosor=10, radio=24)
        for fila in range(3):
            for col in range(5):
                c.caja(x - 210 * s + col * 88 * s, y - 90 * s + fila * 100 * s,
                       x - 150 * s + col * 88 * s, y - 30 * s + fila * 100 * s, relleno=GRIS, borde=None, radio=6)
    elif n in ("corona", "rey"):
        pts = [(-170, 85), (-170, -55), (-85, 15), (0, -100), (85, 15), (170, -55), (170, 85)]
        c.poligono([(x + px * s, y + py * s) for px, py in pts], relleno=OCRE)
        for px, py in [(-170, -55), (0, -100), (170, -55)]:
            c.circulo(x + px * s, y + py * s, 22 * s, relleno=ROJO)
    elif n in ("mazo", "juez", "tribunal"):
        golpe = abs(math.sin(t * 6))
        a = math.radians(-35 + 35 * golpe)
        cx, cy = x + 60 * s, y - 40 * s
        fin = (cx - 260 * s * math.cos(a), cy - 260 * s * math.sin(a))
        c.linea([(cx, cy), fin], grosor=24 * s, color=mezcla(OCRE, TINTA, .3))
        c.caja(fin[0] - 90 * s, fin[1] - 60 * s, fin[0] + 90 * s, fin[1] + 60 * s, relleno=mezcla(OCRE, TINTA, .45),
               radio=20 * s)
        c.caja(x - 230 * s, y + 160 * s, x + 230 * s, y + 220 * s, relleno=mezcla(OCRE, TINTA, .45), radio=12)
    elif n in ("congreso", "parlamento"):
        c.poligono([(x - 330 * s, y - 120 * s), (x, y - 300 * s), (x + 330 * s, y - 120 * s)], relleno=OCRE)
        for i in range(6):
            cx = x - 250 * s + i * 100 * s
            c.caja(cx - 26 * s, y - 110 * s, cx + 26 * s, y + 170 * s, relleno=PAPEL, radio=4)
        c.caja(x - 340 * s, y + 170 * s, x + 340 * s, y + 230 * s, relleno=TINTA, borde=None, radio=6)
        c.caja(x - 380 * s, y + 230 * s, x + 380 * s, y + 270 * s, relleno=mezcla(TINTA, CREMA, .3), borde=None, radio=6)
    elif n in ("grafico", "bolsa", "economia"):
        c.caja(x - 300 * s, y - 250 * s, x + 300 * s, y + 220 * s, relleno=PAPEL, radio=16)
        k = tramo(t, 0, .6)
        pts = [(x - 260 * s + i * 104 * s, y + 160 * s - v * s) for i, v in
               enumerate([40, 120, 80, 200, 150, 330])]
        n_pts = max(2, int(2 + k * (len(pts) - 2)))
        c.linea(pts[:n_pts], color=ROJO, grosor=14)
    else:  # documento
        c.caja(x - 200 * s, y - 270 * s, x + 200 * s, y + 270 * s, relleno=PAPEL, radio=10)
        for i in range(6):
            c.linea([(x - 140 * s, y - 180 * s + i * 70 * s), (x + (140 - 60 * (i % 2)) * s, y - 180 * s + i * 70 * s)],
                    grosor=10, color=GRIS)
        c.circulo(x + 110 * s, y + 190 * s, 50 * s, relleno=None, borde=ROJO, grosor=8)


def hemiciclo_asientos(cx, cy):
    filas, radio0, paso = 10, 205, 35
    radios = [radio0 + i * paso for i in range(filas)]
    cuentas = [round(350 * r / sum(radios)) for r in radios]
    cuentas[-1] += 350 - sum(cuentas)
    asientos = []
    for r, n in zip(radios, cuentas):
        for k in range(n):
            ang = math.pi - math.pi * (k + 0.5) / n
            asientos.append((ang, cx + r * math.cos(ang), cy - r * math.sin(ang)))
    asientos.sort(key=lambda a: -a[0])
    return asientos


ASIENTOS = hemiciclo_asientos(540, 1130)


# --- Escenas ----------------------------------------------------------------------

def _num(v, defecto=0):
    try:
        return float(str(v).replace(".", "").replace(",", "."))
    except (TypeError, ValueError):
        return defecto


def esc_titular(c, t, dur, d):
    palabras = str(d.get("texto", "")).upper().split()[:8]
    resalta = str(d.get("resalta", "")).upper().strip()
    col = color(d.get("color"), TINTA)
    # Reparte en líneas que quepan
    lineas, actual = [], []
    f = ANTON(170)
    for p in palabras:
        prueba = " ".join(actual + [p])
        if actual and c.ancho(prueba, f) > 940:
            lineas.append(actual)
            actual = [p]
        else:
            actual.append(p)
    if actual:
        lineas.append(actual)
    alto_linea = 175
    y0 = 860 - (len(lineas) - 1) * alto_linea / 2
    n = 0
    for i, linea in enumerate(lineas):
        texto_linea = " ".join(linea)
        fl = c.ajustar(texto_linea, 170, 960)
        x = 540 - c.ancho(texto_linea, fl) / 2
        for p in linea:
            k = tramo(t, n * .09, .18)
            n += 1
            if k <= 0:
                x += c.ancho(p + " ", fl)
                continue
            escala = 1 + .5 * (1 - salida(k))
            fp = ANTON(fl.size / SS * escala)
            ancho_p = c.ancho(p, fl)
            pcol = ROJO if (resalta and resalta in p) else col
            c.texto(x + ancho_p / 2, y0 + i * alto_linea, p, fp, pcol)
            x += c.ancho(p + " ", fl)


def esc_cifra(c, t, dur, d):
    valor = _num(d.get("valor"))
    k = salida(tramo(t, 0, min(.8, dur * .5)))
    sufijo = str(d.get('sufijo', '') or '').strip()
    if sufijo[:1].isalpha():
        sufijo = " " + sufijo   # «176 escaños», pero «45%» y «300€» pegados
    texto = f"{d.get('prefijo', '')}{formatear(valor * k)}{sufijo}"
    col = color(d.get("color"), TEAL)
    # onda de impacto
    onda = tramo(t, .0, .5)
    if onda < 1:
        c.circulo(540, 760, 150 + 420 * salida(onda), relleno=None, borde=mezcla(col, CREMA, onda), grosor=14 * (1 - onda) + 1)
    f = c.ajustar(texto, 330, 980)
    c.texto(540, 760, texto, f, col)
    etiqueta = str(d.get("etiqueta", "")).upper()
    if etiqueta:
        fe = c.ajustar(etiqueta, 56, 960, mono=True)
        c.texto(540, 990, etiqueta, fe, TINTA)


def esc_personaje(c, t, dur, d):
    monigote(c, 540, 1300, 2.25, color(d.get("color")), gesto=str(d.get("gesto", "normal")).lower(), t=t,
             aparicion=tramo(t, 0, .3), nombre=str(d.get("nombre", "")).upper() or None,
             cartel=str(d.get("cartel", "")).upper() or None)


def esc_duelo(c, t, dur, d):
    lados = [d.get("izq") or {}, d.get("der") or {}]
    valores = [_num(x.get("valor")) for x in lados]
    ganador = max(range(2), key=lambda i: valores[i]) if any(valores) else None
    etiqueta = str(d.get("etiqueta", "")).upper()
    if etiqueta:
        c.texto(540, 330, etiqueta, c.ajustar(etiqueta, 54, 960, mono=True), TINTA)
    for i, (x, lado) in enumerate(zip((290, 790), lados)):
        k = salida(tramo(t, .1 + i * .12, .6))
        col = color(lado.get("color"), (AZUL, ROJO)[i])
        val = valores[i]
        if val:
            c.texto(x, 560, formatear(val * k), ANTON(190), col)
        gesto = "normal"
        if ganador is not None and t > .8:
            gesto = "contento" if i == ganador else "triste"
        monigote(c, x, 1300, 1.55, col, gesto=gesto, t=t, aparicion=tramo(t, i * .1, .3),
                 nombre=str(lado.get("nombre", "")).upper() or None)
    c.texto(540, 1000, "VS", ANTON(90), mezcla(TINTA, CREMA, .4))


def esc_hemiciclo(c, t, dur, d):
    grupos = d.get("grupos") or [{"nombre": "", "escaños": d.get("escaños", 176), "color": "teal"}]
    cortes, acumulado = [], 0
    for g in grupos:
        acumulado += int(_num(g.get("escaños") or g.get("escanos") or 0))
        cortes.append((acumulado, color(g.get("color"), TEAL)))
    total = min(350, acumulado)
    lleno = int(total * salida(tramo(t, .15, max(dur * .65, .6))))
    for i, (_, x, y) in enumerate(ASIENTOS):
        col = GRIS
        if i < lleno:
            col = next((cc for corte, cc in cortes if i < corte), GRIS)
        c.circulo(x, y, 13.5, relleno=col, borde=None)
    marca = int(_num(d.get("marca"), 0))
    if marca:
        c.linea([(540, 1150), (540, 560)], color=ROJO, grosor=7)
    c.texto(540, 420, formatear(lleno), ANTON(250), ROJO if marca and lleno >= marca else TEAL)
    etiqueta = str(d.get("etiqueta", "")).upper()
    if etiqueta:
        c.texto(540, 1215, etiqueta, c.ajustar(etiqueta, 50, 960, mono=True), TINTA)


def esc_lista(c, t, dur, d):
    titulo = str(d.get("titulo", "")).upper()
    elementos = [str(e).upper() for e in (d.get("elementos") or [])][:8]
    if titulo:
        c.texto(540, 380, titulo, c.ajustar(titulo, 80, 960), TINTA)
    paso = min(.22, (dur * .6) / max(len(elementos), 1))
    columnas = 2 if len(elementos) > 4 else 1
    for i, e in enumerate(elementos):
        k = tramo(t, .1 + i * paso, .25)
        if k <= 0:
            continue
        col_i, fila = (i % columnas, i // columnas) if columnas == 2 else (0, i)
        cx = 540 if columnas == 1 else (300 + col_i * 480)
        cy = 600 + fila * 175
        s = rebote(k)
        w2, h2 = (420 if columnas == 2 else 720) / 2 * s, 70 * s
        c.caja(cx - w2, cy - h2, cx + w2, cy + h2, relleno=CICLO[i % len(CICLO)], radio=14)
        c.texto(cx, cy, e, c.ajustar(e, 64 * s, w2 * 1.8), CREMA)


def esc_urna(c, t, dur, d):
    urna(c, 540, 1350, 1.6)
    for i in range(6):
        k = tramo(t, .05 + i * .18, .4)
        if 0 < k < 1:
            papeleta(c, 540 + (i - 2.5) * 60 * (1 - k), 600 + k * 370, ang=(1 - k) * (.6 if i % 2 else -.6), s=1.6)
    etiqueta = str(d.get("etiqueta", "")).upper()
    if etiqueta:
        c.texto(540, 420, etiqueta, c.ajustar(etiqueta, 110, 960), TEAL)


def esc_pregunta(c, t, dur, d):
    late = 1 + .06 * math.sin(t * 8)
    c.texto(540, 620, "?", ANTON(420 * late * rebote(tramo(t, 0, .35)) + 1), OCRE)
    texto = str(d.get("texto", "")).upper()
    if texto:
        c.texto(540, 1050, texto, c.ajustar(texto, 96, 960), TINTA)


def esc_icono(c, t, dur, d):
    k = rebote(tramo(t, 0, .3))
    icono(c, d.get("icono"), 540, 800, 1.25 * k + .001, t)
    texto = str(d.get("texto", "")).upper()
    if texto:
        c.texto(540, 1260, texto, c.ajustar(texto, 90, 960), TINTA)


ESCENAS = {"titular": esc_titular, "cifra": esc_cifra, "personaje": esc_personaje, "duelo": esc_duelo,
           "hemiciclo": esc_hemiciclo, "lista": esc_lista, "urna": esc_urna, "pregunta": esc_pregunta,
           "icono": esc_icono}
GOLPE = {"titular", "cifra"}   # escenas con sacudida de cámara


# --- Subtítulos -------------------------------------------------------------------

def subtitulo(c, palabras, t):
    """palabras: [(inicio, fin, texto)] relativas al corte. Grupos de hasta 3, resaltando la que suena."""
    if not palabras:
        return
    actual = 0
    for i, (ini, _, _) in enumerate(palabras):
        if t >= ini:
            actual = i
    grupo_ini = actual - actual % 3
    grupo = palabras[grupo_ini:grupo_ini + 3]
    textos = [p[2].upper() for p in grupo]
    f = c.ajustar(" ".join(textos), 92, 940)
    total = c.ancho(" ".join(textos), f)
    y = 1640
    c.caja(540 - total / 2 - 30, y - 74, 540 + total / 2 + 30, y + 66, relleno=TINTA, borde=None, radio=12)
    x = 540 - total / 2
    for j, palabra in enumerate(textos):
        col = OCRE if grupo_ini + j == actual else CREMA
        ancho_p = c.ancho(palabra, f)
        c.texto(x + ancho_p / 2, y, palabra, f, col)
        x += c.ancho(palabra + " ", f)


def marca(c):
    c.texto(540, 150, "UNBECARIO", ANTON(44), mezcla(TINTA, CREMA, .4))


def fotograma(escena, datos, t, dur, palabras, granulado):
    c = Lienzo()
    marca(c)
    ESCENAS.get(escena, esc_titular)(c, t, dur, datos or {})
    subtitulo(c, palabras, t)
    k = tramo(t, 0, .28)
    zoom = 1 + .07 * (1 - salida(k))
    dx = dy = 0.0
    if escena in GOLPE and t < .25:
        fuerza = 12 * (1 - t / .25)
        dx, dy = random.uniform(-fuerza, fuerza), random.uniform(-fuerza, fuerza)
    return componer(c, granulado, zoom, dx, dy)
