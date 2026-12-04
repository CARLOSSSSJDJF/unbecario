"""Prototipo de Reel animado de UnBecario: «Cómo se elige al presidente del Gobierno».

Todo se dibuja con código (monigotes, urna, hemiciclo, reloj...), la voz es sintética
(edge-tts, voz masculina) y el vídeo se monta con ffmpeg. Sin cortinilla: empieza directo.

Uso:
    python prototipos/reel_investidura.py salida.mp4            # con voz (necesita edge-tts)
    python prototipos/reel_investidura.py salida.mp4 --sin-voz  # solo imagen, tiempos estimados
    python prototipos/reel_investidura.py --fotogramas carpeta  # PNG de muestra de cada escena
"""

import math
import os
import random
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFont

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIPOS = os.path.join(RAIZ, "tipografias")

W, H = 1080, 1920
SS = 2            # se dibuja al doble y se reduce: bordes suaves
FPS = 30
VOZ = "es-ES-AlvaroNeural"

CREMA = (237, 228, 208)
TINTA = (43, 38, 32)
TEAL = (47, 93, 90)
ROJO = (168, 71, 58)
OCRE = (192, 138, 46)
AZUL = (63, 88, 115)
OLIVA = (94, 106, 60)
MALVA = (107, 78, 110)
GRIS = (196, 186, 164)
PIEL = (226, 196, 160)

GUION = [
    ("pregunta", "¿Cómo se elige al presidente del Gobierno en España?"),
    ("urna", "Primero votamos: los españoles elegimos a trescientos cincuenta diputados."),
    ("rey", "Después, el Rey habla con los partidos y propone a un candidato."),
    ("hemiciclo", "En la primera votación necesita mayoría absoluta: ciento setenta y seis votos a favor."),
    ("reloj", "Si no la consigue, cuarenta y ocho horas después le basta con más síes que noes."),
    ("calendario", "Y si en dos meses nadie lo logra, se repiten las elecciones."),
]
# Lo que se lee en pantalla (con cifras), frase a frase.
SUBTITULOS = [
    "¿Cómo se elige al presidente del Gobierno en España?",
    "Primero votamos: elegimos a 350 diputados.",
    "Después, el Rey habla con los partidos y propone a un candidato.",
    "En la primera votación necesita mayoría absoluta: 176 votos a favor.",
    "Si no la consigue, 48 horas después le basta con más síes que noes.",
    "Y si en dos meses nadie lo logra, se repiten las elecciones.",
]


# --- Utilidades -------------------------------------------------------------------

def fuente(nombre, t):
    return ImageFont.truetype(os.path.join(TIPOS, nombre), max(2, int(t * SS)))


ANTON = lambda t: fuente("Anton-Regular.ttf", t)  # noqa: E731
MONO = lambda t: fuente("IBMPlexMono-Bold.ttf", t)  # noqa: E731


def limitar(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def tramo(t, inicio, dur):
    return limitar((t - inicio) / dur) if dur > 0 else float(t >= inicio)


def salida_cubica(x):
    return 1 - (1 - x) ** 3


def salida_rebote(x):
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def mezcla(c1, c2, k):
    return tuple(int(a + (b - a) * k) for a, b in zip(c1, c2))


class Lienzo:
    def __init__(self):
        self.img = Image.new("RGB", (W * SS, H * SS), CREMA)
        self.d = ImageDraw.Draw(self.img)

    @staticmethod
    def p(v):
        return v * SS

    def circulo(self, x, y, r, relleno=None, borde=TINTA, grosor=6):
        p = self.p
        self.d.ellipse((p(x - r), p(y - r), p(x + r), p(y + r)), fill=relleno,
                       outline=borde, width=max(1, int(p(grosor))) if borde else 0)

    def caja(self, x0, y0, x1, y1, relleno=None, borde=TINTA, grosor=6, radio=14):
        p = self.p
        self.d.rounded_rectangle((p(x0), p(y0), p(x1), p(y1)), radius=p(radio), fill=relleno,
                                 outline=borde, width=max(1, int(p(grosor))) if borde else 0)

    def linea(self, puntos, color=TINTA, grosor=6):
        self.d.line([(self.p(x), self.p(y)) for x, y in puntos], fill=color, width=max(1, int(self.p(grosor))),
                    joint="curve")
        for x, y in (puntos[0], puntos[-1]):  # puntas redondeadas
            self.circulo(x, y, grosor / 2, relleno=color, borde=None)

    def poligono(self, puntos, relleno=None, borde=TINTA, grosor=6):
        self.d.polygon([(self.p(x), self.p(y)) for x, y in puntos], fill=relleno,
                       outline=borde, width=max(1, int(self.p(grosor))) if borde else 0)

    def texto(self, x, y, txt, f, color=TINTA, ancla="mm"):
        self.d.text((self.p(x), self.p(y)), txt, font=f, fill=color, anchor=ancla)

    def final(self, grano):
        img = self.img.resize((W, H), Image.LANCZOS)
        return ImageChops.multiply(img, grano)


def hacer_grano():
    random.seed(7)
    ruido = Image.effect_noise((W // 2, H // 2), 40).resize((W, H), Image.BILINEAR)
    ruido = ruido.point(lambda v: int(232 + v * 23 / 255)).convert("RGB")
    return ruido


# --- Personajes y objetos -----------------------------------------------------------

def monigote(c, x, y, s=1.0, color=AZUL, brazo=0.0, aparicion=1.0, cartel=None, color_cartel=OCRE):
    """Muñeco plano: (x, y) son los pies. brazo: 0 abajo, 1 arriba. aparicion: 0..1 (escala)."""
    if aparicion <= 0:
        return
    s *= salida_rebote(aparicion) if aparicion < 1 else 1
    g = 6
    cabeza = (x, y - 205 * s)
    # piernas
    c.linea([(x - 22 * s, y - 70 * s), (x - 26 * s, y)], grosor=g * 2.4 * max(s, .6), color=TINTA)
    c.linea([(x + 22 * s, y - 70 * s), (x + 26 * s, y)], grosor=g * 2.4 * max(s, .6), color=TINTA)
    # brazos
    hombro_i, hombro_d = (x - 48 * s, y - 145 * s), (x + 48 * s, y - 145 * s)
    ang = math.radians(-75 - 150 * brazo)
    mano_d = (hombro_d[0] + 70 * s * math.cos(ang), hombro_d[1] - 70 * s * math.sin(ang))
    c.linea([hombro_i, (x - 66 * s, y - 78 * s)], grosor=g * 2 * max(s, .6), color=TINTA)
    c.linea([hombro_d, mano_d], grosor=g * 2 * max(s, .6), color=TINTA)
    # cuerpo
    c.caja(x - 55 * s, y - 165 * s, x + 55 * s, y - 60 * s, relleno=color, radio=34 * s)
    # cabeza
    c.circulo(*cabeza, 42 * s, relleno=PIEL)
    c.circulo(cabeza[0] - 14 * s, cabeza[1] - 4 * s, 5 * s, relleno=TINTA, borde=None)
    c.circulo(cabeza[0] + 14 * s, cabeza[1] - 4 * s, 5 * s, relleno=TINTA, borde=None)
    if cartel:
        f = MONO(30 * s)
        ancho = c.d.textlength(cartel, font=f) / SS + 40 * s
        cy = cabeza[1] - 95 * s
        c.caja(x - ancho / 2, cy - 30 * s, x + ancho / 2, cy + 30 * s, relleno=color_cartel, radio=8)
        c.texto(x, cy, cartel, f, CREMA)
    return mano_d


def urna(c, x, y, s=1.0, aparicion=1.0):
    if aparicion <= 0:
        return
    s *= salida_rebote(aparicion) if aparicion < 1 else 1
    c.caja(x - 170 * s, y - 220 * s, x + 170 * s, y, relleno=(250, 246, 236), radio=18 * s)
    c.caja(x - 190 * s, y - 250 * s, x + 190 * s, y - 210 * s, relleno=TEAL, radio=10 * s)
    c.caja(x - 70 * s, y - 238 * s, x + 70 * s, y - 222 * s, relleno=TINTA, borde=None, radio=6)
    c.texto(x, y - 105 * s, "URNA", ANTON(64 * s), TEAL)


def papeleta(c, x, y, ang=0.0, s=1.0):
    w, h = 64 * s, 86 * s
    pts = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
    ca, sa = math.cos(ang), math.sin(ang)
    c.poligono([(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in pts], relleno=(250, 246, 236))
    c.linea([(x - 14 * s, y), (x - 2 * s, y + 14 * s), (x + 18 * s, y - 16 * s)], color=ROJO, grosor=6 * s)


def corona(c, x, y, s=1.0):
    pts = [(-120, 60), (-120, -40), (-60, 10), (0, -70), (60, 10), (120, -40), (120, 60)]
    c.poligono([(x + px * s, y + py * s) for px, py in pts], relleno=OCRE)
    for px, py in [(-120, -40), (0, -70), (120, -40)]:
        c.circulo(x + px * s, y + py * s, 16 * s, relleno=ROJO)


def asientos_hemiciclo(cx, cy):
    """350 escaños en filas semicirculares, ordenados de izquierda a derecha."""
    filas, radio0, paso = 10, 205, 35
    radios = [radio0 + i * paso for i in range(filas)]
    total_long = sum(radios)
    cuentas = [round(350 * r / total_long) for r in radios]
    cuentas[-1] += 350 - sum(cuentas)
    asientos = []
    for r, n in zip(radios, cuentas):
        for k in range(n):
            ang = math.pi - math.pi * (k + 0.5) / n
            asientos.append((ang, cx + r * math.cos(ang), cy - r * math.sin(ang)))
    asientos.sort(key=lambda a: -a[0])
    return asientos


ASIENTOS = asientos_hemiciclo(540, 1120)


def reloj(c, x, y, r, giro):
    c.circulo(x, y, r, relleno=(250, 246, 236), grosor=10)
    for i in range(12):
        a = math.radians(i * 30)
        c.linea([(x + (r - 30) * math.sin(a), y - (r - 30) * math.cos(a)),
                 (x + (r - 12) * math.sin(a), y - (r - 12) * math.cos(a))], grosor=6)
    a1, a2 = giro * 2 * math.pi * 4, giro * 2 * math.pi / 3
    c.linea([(x, y), (x + (r - 50) * math.sin(a1), y - (r - 50) * math.cos(a1))], grosor=10, color=ROJO)
    c.linea([(x, y), (x + (r - 95) * math.sin(a2), y - (r - 95) * math.cos(a2))], grosor=14)
    c.circulo(x, y, 14, relleno=TINTA, borde=None)


def flecha_circular(c, x, y, r, giro, color=TEAL):
    inicio = giro * 360
    p = c.p
    c.d.arc((p(x - r), p(y - r), p(x + r), p(y + r)), start=inicio, end=inicio + 280, fill=color, width=int(p(18)))
    a = math.radians(inicio + 280)
    px, py = x + r * math.cos(a), y + r * math.sin(a)
    t = (-math.sin(a), math.cos(a))
    n = (math.cos(a), math.sin(a))
    c.poligono([(px + n[0] * 36, py + n[1] * 36), (px - n[0] * 36, py - n[1] * 36),
                (px + t[0] * 46, py + t[1] * 46)], relleno=color, borde=None)


# --- Escenas (t: segundos desde el inicio de la escena) ---------------------------

def escena_pregunta(c, t, dur):
    # Sillón vacío de la Moncloa con un interrogante que late.
    k = salida_cubica(tramo(t, 0, .5))
    y0 = 1300 + (1 - k) * 300
    c.caja(400, y0 - 330, 680, y0 - 120, relleno=ROJO, radio=40)
    c.caja(360, y0 - 160, 720, y0 - 40, relleno=ROJO, radio=30)
    c.caja(340, y0 - 260, 400, y0 - 40, relleno=mezcla(ROJO, TINTA, .2), radio=26)
    c.caja(680, y0 - 260, 740, y0 - 40, relleno=mezcla(ROJO, TINTA, .2), radio=26)
    c.linea([(390, y0 - 40), (380, y0 + 40)], grosor=14)
    c.linea([(690, y0 - 40), (700, y0 + 40)], grosor=14)
    late = 1 + .08 * math.sin(t * 6)
    if t > .4:
        c.texto(540, 640, "?", ANTON(380 * late * salida_rebote(tramo(t, .4, .5))), OCRE)
    for i, (x, col) in enumerate([(165, AZUL), (915, OLIVA)]):
        monigote(c, x, 1400, 1.35, col, brazo=.1 + .1 * math.sin(t * 4 + i), aparicion=tramo(t, .8 + i * .25, .45))


def escena_urna(c, t, dur):
    urna(c, 540, 1400, 1.55, aparicion=tramo(t, 0, .4))
    for i in range(7):
        ini = .45 + i * .32
        k = tramo(t, ini, .55)
        if 0 < k < 1:
            x = 540 + (i - 3) * 70 * (1 - k)
            papeleta(c, x, 760 + k * 300, ang=(1 - k) * (.6 if i % 2 else -.6), s=1.6)
    n = int(350 * salida_cubica(tramo(t, .5, max(dur - 1.2, 1))))
    c.texto(540, 420, f"{n}", ANTON(260), TEAL)
    c.texto(540, 580, "DIPUTADOS", MONO(52), TINTA)
    for i, (x, col) in enumerate([(130, AZUL), (950, MALVA)]):
        monigote(c, x, 1400, 1.15, col, brazo=.5 + .4 * math.sin(t * 5 + i * 2), aparicion=tramo(t, .2 + i * .2, .4))


def escena_rey(c, t, dur):
    corona(c, 540, 400 + 10 * math.sin(t * 3), 1.5 * salida_rebote(tramo(t, 0, .5)) + .001)
    colores = [AZUL, ROJO, OLIVA, MALVA, OCRE]
    for i, col in enumerate(colores):
        x = 120 + i * 210
        sube = salida_cubica(tramo(t, dur * .55, .6)) if i == 2 else 0
        monigote(c, x, 1420 - sube * 230, 1.05 + .45 * sube, col, brazo=.9 * sube,
                 aparicion=tramo(t, .3 + i * .12, .4), cartel="CANDIDATO" if sube > .5 else None)
    # «bocadillos» de consultas
    for i in range(3):
        k = tramo(t, .9 + i * .35, .3)
        if k > 0 and t < dur * .55:
            x = 240 + i * 300
            c.caja(x - 95, 680, x + 95, 790, relleno=(250, 246, 236), radio=40)
            c.texto(x, 735, "· · ·", ANTON(64), TINTA)


def escena_hemiciclo(c, t, dur):
    lleno = int(176 * salida_cubica(tramo(t, .3, max(dur * .7, 1))))
    for i, (_, x, y) in enumerate(ASIENTOS):
        aparece = tramo(t, i / 350 * .4, .15)
        if aparece <= 0:
            continue
        col = TEAL if i < lleno else GRIS
        c.circulo(x, y, 13.5 * salida_cubica(aparece), relleno=col, borde=None)
    # marca de la mitad
    c.linea([(540, 1140), (540, 560)], color=ROJO, grosor=7)
    c.texto(540, 400, f"{lleno}", ANTON(260), TEAL if lleno < 176 else ROJO)
    c.texto(540, 1200, "MAYORÍA ABSOLUTA", MONO(52), TINTA)
    if lleno >= 176:
        monigote(c, 900, 1480, .95, AZUL, brazo=1, aparicion=tramo(t, .3 + dur * .7, .4), cartel="¡SÍ!", color_cartel=TEAL)


def escena_reloj(c, t, dur):
    mitad = dur * .45
    if t < mitad + .4:
        k = salida_rebote(tramo(t, 0, .45))
        reloj(c, 540, 820, 330 * k + 1, giro=tramo(t, .3, mitad))
        c.texto(540, 1260, "48 HORAS DESPUÉS", MONO(54), TINTA)
    else:
        tb = t - mitad - .4
        base = 1340
        for i, (lab, col, alto, x) in enumerate([("SÍ", TEAL, 680, 350), ("NO", ROJO, 560, 730)]):
            h = alto * salida_cubica(tramo(tb, .1 + i * .15, 1.0))
            c.caja(x - 150, base - h, x + 150, base, relleno=col, radio=16)
            c.texto(x, base + 70, lab, ANTON(90), col)
        if tb > 1.2:
            c.texto(540, 470, "MÁS SÍES QUE NOES", MONO(54), TINTA)


def escena_calendario(c, t, dur):
    mitad = dur * .5
    if t < mitad:
        k = salida_rebote(tramo(t, 0, .4))
        x0, y0, w, h = 540 - 330 * k, 480, 660 * k + 1, 660 * k + 1
        c.caja(x0, y0, x0 + w, y0 + h, relleno=(250, 246, 236), grosor=10, radio=24)
        c.caja(x0, y0, x0 + w, y0 + 120 * k, relleno=ROJO, grosor=10, radio=24)
        hojas = int(tramo(t, .4, mitad - .5) * 60)
        c.caja(x0, y0, x0 + w, y0 + 150 * k, relleno=ROJO, grosor=10, radio=24)
        c.texto(540, y0 + 410 * k, f"{hojas}", ANTON(300 * k + 1), TINTA)
        c.texto(540, y0 + 75 * k, "DÍAS", MONO(56 * k + 1), CREMA)
        if hojas >= 60:
            c.texto(540, 1270, "2 MESES", ANTON(90), ROJO)
    else:
        tb = t - mitad
        urna(c, 540, 1420, 1.5, aparicion=tramo(tb, 0, .4))
        flecha_circular(c, 540, 640, 230, giro=tb * .6)
        c.texto(540, 640, "OTRA VEZ", ANTON(96), TEAL)
        for i, (x, col) in enumerate([(130, OLIVA), (950, AZUL)]):
            monigote(c, x, 1420, 1.15, col, brazo=.3, aparicion=tramo(tb, .3 + i * .2, .4))


ESCENAS = {"pregunta": escena_pregunta, "urna": escena_urna, "rey": escena_rey,
           "hemiciclo": escena_hemiciclo, "reloj": escena_reloj, "calendario": escena_calendario}


# --- Subtítulos y marca -------------------------------------------------------------

def trozos(frase, max_palabras=4):
    palabras = frase.split()
    return [" ".join(palabras[i:i + max_palabras]) for i in range(0, len(palabras), max_palabras)]


def subtitulo(c, frase, t, dur):
    partes = trozos(frase)
    pesos = [len(p) + 4 for p in partes]
    total, acumulado = sum(pesos), 0
    actual = partes[-1]
    for p, peso in zip(partes, pesos):
        acumulado += peso
        if t <= dur * acumulado / total:
            actual = p
            break
    f = ANTON(84)
    ancho = c.d.textlength(actual.upper(), font=f) / SS
    while ancho > 960 and f.size > 40 * SS:
        f = ANTON(f.size / SS - 4)
        ancho = c.d.textlength(actual.upper(), font=f) / SS
    y = 1620
    c.caja(540 - ancho / 2 - 34, y - 70, 540 + ancho / 2 + 34, y + 62, relleno=TINTA, borde=None, radio=12)
    c.texto(540, y, actual.upper(), f, CREMA)


def marca(c):
    c.texto(540, 150, "UNBECARIO", ANTON(46), mezcla(TINTA, CREMA, .35))


# --- Voz y montaje ------------------------------------------------------------------

def duracion(ruta):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                        "default=nw=1:nk=1", ruta], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def generar_voz(carpeta):
    rutas, durs = [], []
    for i, (_, texto) in enumerate(GUION):
        ruta = os.path.join(carpeta, f"voz{i}.mp3")
        subprocess.run(["edge-tts", "--voice", VOZ, "--rate", "+8%", "--text", texto,
                        "--write-media", ruta], check=True)
        rutas.append(ruta)
        durs.append(duracion(ruta) + .35)
    return rutas, durs


def montar_audio(rutas, durs, carpeta):
    trozos_audio = []
    for i, (r, d) in enumerate(zip(rutas, durs)):
        salida = os.path.join(carpeta, f"pad{i}.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", r, "-af", "apad", "-t", f"{d:.3f}",
                        "-ar", "44100", "-ac", "2", salida], check=True)
        trozos_audio.append(salida)
    lista = os.path.join(carpeta, "lista.txt")
    with open(lista, "w") as f:
        f.writelines(f"file '{p}'\n" for p in trozos_audio)
    final = os.path.join(carpeta, "voz.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lista,
                    "-c", "copy", final], check=True)
    return final


def fotograma(nombre, t, dur, frase, grano):
    c = Lienzo()
    marca(c)
    ESCENAS[nombre](c, t, dur)
    subtitulo(c, frase, t, dur)
    return c.final(grano)


def render(salida, con_voz=True):
    carpeta = tempfile.mkdtemp()
    if con_voz:
        rutas, durs = generar_voz(carpeta)
        audio = montar_audio(rutas, durs, carpeta)
    else:
        durs = [max(2.2, len(t) * .068) + .35 for _, t in GUION]
        audio = None
    grano = hacer_grano()
    video = os.path.join(carpeta, "video.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset",
                           "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", video], stdin=subprocess.PIPE)
    for (nombre, _), frase, dur in zip(GUION, SUBTITULOS, durs):
        for k in range(int(dur * FPS)):
            ff.stdin.write(fotograma(nombre, k / FPS, dur, frase, grano).tobytes())
    ff.stdin.close()
    ff.wait()
    if audio:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", audio, "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "160k", "-shortest", salida], check=True)
    else:
        shutil.copy(video, salida)
    print(f"Listo: {salida} ({sum(durs):.1f} s)")


def muestras(carpeta):
    os.makedirs(carpeta, exist_ok=True)
    grano = hacer_grano()
    for (nombre, texto), frase in zip(GUION, SUBTITULOS):
        dur = max(2.2, len(texto) * .068) + .35
        for momento in (.35, .75, .98):
            fotograma(nombre, dur * momento, dur, frase, grano).save(
                os.path.join(carpeta, f"{nombre}-{int(momento * 100)}.png"))


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--fotogramas":
        muestras(args[1])
    else:
        render(args[0] if args else "reel.mp4", con_voz="--sin-voz" not in args)
