"""Sonido de los Reels: música y efectos sintetizados aquí mismo (sin derechos de nadie) y mezcla con la voz."""

import subprocess
import wave

import numpy as np

SR = 44100


def leer(ruta):
    """Cualquier audio -> numpy float32 mono a 44,1 kHz."""
    datos = subprocess.run(["ffmpeg", "-v", "error", "-i", ruta, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                           capture_output=True, check=True).stdout
    return np.frombuffer(datos, dtype=np.float32).copy()


def guardar(ruta, x):
    x = np.clip(x, -1, 1)
    with wave.open(ruta, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((x * 32767).astype(np.int16).tobytes())


def recortar_silencio(x, umbral=.015, margen=.03):
    """Quita el silencio del principio y el final. Devuelve (audio, segundos quitados al inicio)."""
    activo = np.where(np.abs(x) > umbral)[0]
    if not len(activo):
        return x, 0.0
    m = int(margen * SR)
    ini, fin = max(0, activo[0] - m), min(len(x), activo[-1] + m)
    return x[ini:fin], ini / SR


def _suavizar(x, n):
    if n <= 1:
        return x
    return np.convolve(x, np.ones(n) / n, mode="same")


def _env(n, ataque, caida):
    t = np.arange(n) / SR
    e = np.exp(-t / caida)
    a = int(ataque * SR)
    if a > 0:
        e[:a] *= np.linspace(0, 1, a)
    return e


def _poner(destino, sonido, inicio, ganancia=1.0):
    i = int(inicio * SR)
    if i >= len(destino):
        return
    fin = min(len(destino), i + len(sonido))
    destino[i:fin] += sonido[:fin - i] * ganancia


rng = np.random.default_rng(3)


def bombo():
    n = int(.35 * SR)
    t = np.arange(n) / SR
    frec = 45 + 85 * np.exp(-t / .03)
    return np.sin(2 * np.pi * np.cumsum(frec) / SR) * _env(n, .002, .14)


def palmada():
    n = int(.2 * SR)
    ruido = rng.standard_normal(n)
    ruido = ruido - _suavizar(ruido, 12)
    return ruido * _env(n, .001, .06) * .5


def charles():
    n = int(.06 * SR)
    ruido = rng.standard_normal(n)
    ruido = np.diff(np.diff(ruido, prepend=0), prepend=0)
    return ruido * _env(n, .0005, .012) * .25


def bajo(frec, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    onda = np.tanh(3 * np.sin(2 * np.pi * frec * t)) + .4 * np.sin(2 * np.pi * frec * 2 * t)
    return _suavizar(onda, 18) * _env(n, .005, dur * .6) * .5


def musica(duracion, bpm=124):
    """Base con pulso: bombo a negras, palmas en 2 y 4, charles a corcheas, bajo en La menor."""
    n = int((duracion + 1) * SR)
    x = np.zeros(n, dtype=np.float64)
    negra = 60 / bpm
    notas = [55.0, 43.65, 65.41, 49.0]  # La, Fa, Do, Sol
    k, t = 0, 0.0
    while t < duracion + .5:
        _poner(x, bombo(), t, .9)
        if k % 2 == 1:
            _poner(x, palmada(), t, .55)
        _poner(x, charles(), t + negra / 2, .6)
        nota = notas[(k // 4) % 4]
        _poner(x, bajo(nota, negra * .45), t, .7)
        _poner(x, bajo(nota, negra * .4), t + negra / 2, .45)
        k += 1
        t += negra
    x = np.tanh(x * 1.2)
    # entrada y salida suaves
    f = int(.4 * SR)
    x[:f] *= np.linspace(0, 1, f)
    fin = int(duracion * SR)
    x[fin - f:fin] *= np.linspace(1, 0, f)
    x[fin:] = 0
    return x[:fin]


def whoosh(dur=.32):
    n = int(dur * SR)
    ruido = rng.standard_normal(n)
    t = np.linspace(0, 1, n)
    agudo = ruido - _suavizar(ruido, 6)
    grave = _suavizar(ruido, 40)
    mezcla = agudo * t + grave * (1 - t) * 2
    env = np.sin(np.pi * t) ** 2
    return mezcla * env * .35


def golpe():
    n = int(.6 * SR)
    t = np.arange(n) / SR
    grave = np.sin(2 * np.pi * (40 + 60 * np.exp(-t / .05)) * t) * _env(n, .001, .25)
    chasquido = rng.standard_normal(n) * _env(n, .0005, .02) * .4
    return (grave + chasquido) * .8


def pop():
    n = int(.09 * SR)
    t = np.arange(n) / SR
    return np.sin(2 * np.pi * (900 - 4000 * t) * t) * _env(n, .001, .03) * .35


def mezclar(voz, cortes, extras, duracion):
    """voz: numpy; cortes: [(segundo, escena)]; extras: [(segundo, 'pop'|'golpe')]."""
    n = int(duracion * SR)
    pista_voz = np.zeros(n)
    pista_voz[:min(n, len(voz))] = voz[:n]
    pico = np.max(np.abs(pista_voz)) or 1
    pista_voz *= .92 / pico

    fx = np.zeros(n)
    for segundo, escena in cortes:
        _poner(fx, whoosh(), max(0, segundo - .12), .55)
        if escena in ("cifra", "titular"):
            _poner(fx, golpe(), segundo, .45)
    for segundo, tipo in extras:
        _poner(fx, pop() if tipo == "pop" else golpe(), segundo, .5)

    base = musica(duracion)
    env_voz = _suavizar(np.abs(pista_voz), int(.08 * SR))
    ducking = .2 - .11 * np.clip(env_voz / .12, 0, 1)
    final = pista_voz + base * ducking + fx
    return np.tanh(final * 1.05) * .97
