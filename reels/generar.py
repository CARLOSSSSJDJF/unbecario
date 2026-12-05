"""Genera un Reel completo de UnBecario y te lo manda a Telegram para que lo apruebes.

    python -m reels.generar                      # siguiente tema del banco (política)
    python -m reels.generar --tema investidura-2023
    python -m reels.generar --local guion.json   # prueba sin red: guion fijo, voz simulada, sin Telegram

Pasos: guion (Gemini, con datos verificados) -> voz frase a frase con tiempos de cada palabra ->
animación (reels/dibujo.py) -> música y efectos (reels/audio.py) -> MP4 vertical -> Telegram.
"""

import asyncio
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

import numpy as np

from reels import audio, dibujo, registro

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOZ = "es-ES-AlvaroNeural"
VELOCIDAD = "+3%"
HUECO = .28          # respiro entre frases para que dé tiempo a entenderlas
COLA = .5            # el último plano aguanta medio segundo
FPS = 30
MODELOS = ["gemini-flash-latest", "gemini-flash-lite-latest"]
URL_IA = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


# --- 0. Investigación (para temas sin datos preparados) ---------------------------

URL_NATIVA = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"

INVESTIGAR = """Eres documentalista de UnBecario, un medio informativo español. Busca en Google información actual y
fiable (hoy es {hoy}) sobre este tema y prepara los datos con los que otro redactor escribirá un reel de 50 segundos.

TEMA: {tema}
IDEA: {idea}

Reglas:
- Entre 5 y 7 datos concretos y comprobables: fechas, cifras, nombres, cargos, normas. Cada dato, una frase.
- Prioriza fuentes oficiales (BOE, tribunales, CGPJ, INE, Banco de España, CNMV, Congreso) y medios serios.
- Si un dato no lo encuentras confirmado en la búsqueda, no lo pongas.
- Si hay un ejemplo con números inventados, empieza la frase por «Ejemplo inventado:».
{extra}
Devuelve SOLO un JSON válido, sin explicaciones ni ```:
{{"tema": "titular del reel, máx. 10 palabras", "angulo": "qué debe entender quien lo vea",
  "datos": ["...", "..."], "fuentes": ["organismo o medio, documento"], "aviso": "matiz que debe decirse o vacío"}}"""

JUDICIAL = """- CASO JUDICIAL: di en qué punto está HOY (investigación/instrucción, procesamiento, juicio, sentencia
  recurrida, sentencia firme, archivo o absolución) con la fecha de la última novedad.
- Usa los términos exactos: investigado, procesado, acusado, condenado (y si la condena es firme o no).
- Nadie es culpable sin sentencia firme: no lo insinúes. Si hay absueltos o piezas archivadas, dilo.
- Atribuye las acusaciones a quien las hace (la Fiscalía, el juez, la UCO, una acusación popular…).
- Ninguna opinión ni adjetivo valorativo; los mismos criterios para cualquier partido.
- En "aviso" escribe siempre el estado judicial y la presunción de inocencia si hay personas sin condena firme.
"""

JUDICIAL_IDS = {"p56","p58","p59","p60","p61","p62","p63","p64","p65","p66","p67","p68","p69","p70","p71",
                "p72","p73","p74","p75","p76","p78","p79","p80","p81","p84","p85","p86","p89","p90"}


def investigar(tema):
    """Gemini con búsqueda de Google prepara los datos de un tema que aún no los tiene."""
    clave = os.environ.get("GEMINI_API_KEY", "").strip()
    if not clave:
        raise RuntimeError("Falta GEMINI_API_KEY")
    judicial = tema["id"] in JUDICIAL_IDS or tema.get("judicial")
    texto = INVESTIGAR.format(hoy=f"{ahora_madrid():%d/%m/%Y}", tema=tema.get("tema", ""),
                              idea=tema.get("idea", tema.get("tema", "")), extra=JUDICIAL if judicial else "")
    cuerpo = json.dumps({"contents": [{"role": "user", "parts": [{"text": texto}]}],
                         "tools": [{"google_search": {}}],
                         "generationConfig": {"temperature": .3, "maxOutputTokens": 4000}}).encode()
    errores = []
    for vuelta in range(3):
        for modelo in ["gemini-flash-latest", "gemini-2.5-flash"]:
            peticion = urllib.request.Request(URL_NATIVA.format(modelo=modelo), data=cuerpo, method="POST",
                                              headers={"x-goog-api-key": clave, "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(peticion, timeout=240) as r:
                    resp = json.loads(r.read())
                cand = resp["candidates"][0]
                salida = "".join(p.get("text", "") for p in cand["content"]["parts"])
                nuevo = extraer_json(salida)
                datos = [str(d).strip() for d in nuevo.get("datos") or [] if str(d).strip()]
                if len(datos) < 4:
                    raise ValueError(f"solo {len(datos)} datos")
                webs = [c["web"].get("title", "") for c in (cand.get("groundingMetadata") or {}).get("groundingChunks", [])
                        if c.get("web")]
                fuentes = list(dict.fromkeys([f for f in nuevo.get("fuentes") or [] if f] + [w for w in webs if w]))[:6]
                aviso = (nuevo.get("aviso") or "").strip()
                if judicial and "inocencia" not in aviso.lower():
                    aviso = (aviso + " Recuerda que toda persona sin condena firme es inocente.").strip()
                tema = {**tema, "datos": datos, "fuentes": fuentes or ["Búsqueda de Google (Gemini)"],
                        "angulo": nuevo.get("angulo") or tema.get("angulo", ""),
                        "tema": nuevo.get("tema") or tema.get("tema", "")}
                if aviso:
                    tema["aviso"] = aviso
                print(f"Investigado con {modelo}: {len(datos)} datos, {len(fuentes)} fuentes", flush=True)
                return tema
            except urllib.error.HTTPError as e:
                errores.append(f"{modelo}: {e.code} {e.read().decode('utf-8', 'replace')[:200]}")
            except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as e:
                errores.append(f"{modelo}: {e}")
        if vuelta < 2:
            time.sleep(30)
    raise RuntimeError("No se pudo investigar el tema: " + " | ".join(errores))


# --- 1. Guion ---------------------------------------------------------------------

CATALOGO = """ESCENAS DISPONIBLES (elige una por frase; "datos" con estos campos exactos):
- "titular": frase corta en letras gigantes que entran palabra a palabra. datos: {"texto": "máx. 6 palabras", "resalta": "una palabra en rojo", "color": "tinta|teal|rojo"}
- "cifra": un número que se dispara contando. datos: {"valor": 176, "etiqueta": "qué es", "prefijo": "", "sufijo": "€ o % si toca", "color": "teal|rojo|azul|ocre"}
- "personaje": un monigote grande con su nombre debajo. datos: {"nombre": "FEIJÓO", "color": "azul|rojo|ocre|teal|malva|oliva", "gesto": "normal|saluda|senala|contento|triste|piensa", "cartel": "texto corto encima (opcional)"}
- "duelo": dos monigotes con una cifra cada uno; el que tiene más sonríe y el otro se entristece. datos: {"etiqueta": "qué se compara", "izq": {"nombre": "...", "valor": 172, "color": "azul"}, "der": {"nombre": "...", "valor": 177, "color": "rojo"}}
- "hemiciclo": los 350 escaños del Congreso llenándose. datos: {"grupos": [{"nombre": "PP", "escaños": 137, "color": "azul"}], "marca": 176, "etiqueta": "texto"}
- "lista": etiquetas de colores que aparecen una tras otra (partidos, requisitos, pasos). datos: {"titulo": "...", "elementos": ["...", "..."]} (máx. 8)
- "urna": papeletas cayendo en una urna. datos: {"etiqueta": "texto corto"}
- "pregunta": un interrogante enorme. datos: {"texto": "pregunta corta"}
- "icono": un objeto grande. datos: {"icono": "balanza|billetes|casa|reloj|calendario|corona|mazo|congreso|grafico|documento", "texto": "rótulo corto"}"""

def cargar_formula():
    """La fórmula de estilo vive en reels/FORMULA.md: es la única fuente y no se toca desde el código."""
    with open(os.path.join(RAIZ, "reels", "FORMULA.md"), encoding="utf-8") as f:
        return f.read()


TECNICO = """{catalogo}

Elige la escena que MEJOR ilustre cada frase y varíalas: no repitas la misma escena dos veces seguidas.
TODAS las frases llevan "datos" completos. En "personaje" el "nombre" es obligatorio (apellido en mayúsculas).
Los rótulos de las escenas son de 1 a 5 palabras y deben reforzar lo que dice la voz, no repetirlo entero.
En temas de economía, los personajes pueden ser genéricos: «TÚ», «HACIENDA», «AYUNTAMIENTO», «HEREDERO», «CASERO».
La escena "lista" solo si hay 2-8 cosas concretas que enumerar (partidos, pasos); nunca para ideas abstractas.

Devuelve SOLO un JSON válido, sin explicaciones ni ```:
{{"titulo": "título interno corto",
  "beats": [{{"texto": "frase que dice la voz", "escena": "nombre", "datos": {{...}}}}],
  "descripcion": "texto para la descripción de Instagram: 2-4 frases que resumen el tema + una línea 'Fuentes: …'",
  "hashtags": "#política #España …(4-6)"}}"""


def pedir_ia(mensajes):
    clave = os.environ.get("GEMINI_API_KEY", "").strip()
    if not clave:
        raise RuntimeError("Falta GEMINI_API_KEY")
    errores = []
    for vuelta in range(3):
        for modelo in MODELOS:
            cuerpo = json.dumps({"model": modelo, "messages": mensajes, "temperature": .8,
                                 "max_tokens": 8000}).encode()
            peticion = urllib.request.Request(URL_IA, data=cuerpo, method="POST", headers={
                "Authorization": f"Bearer {clave}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(peticion, timeout=180) as r:
                    respuesta = json.loads(r.read())
                if isinstance(respuesta, list):
                    respuesta = respuesta[0]
                return respuesta["choices"][0]["message"]["content"], modelo
            except urllib.error.HTTPError as e:
                detalle = e.read().decode("utf-8", "replace")
                quota = re.findall(r'"quotaId":\s*"([^"]+)"', detalle)
                errores.append(f"{modelo}: {e.code} {quota or detalle[:200]}")
                print(f"  {modelo}: {e.code} {quota or ''}", flush=True)
            except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as e:
                errores.append(f"{modelo}: {e}")
        if vuelta < 2:
            print("  La IA está saturada; espero 40 s y lo vuelvo a intentar…", flush=True)
            time.sleep(40)
    raise RuntimeError("La IA no respondió: " + " | ".join(errores))


def extraer_json(texto):
    texto = re.sub(r"^```(json)?|```$", "", texto.strip(), flags=re.M).strip()
    ini, fin = texto.find("{"), texto.rfind("}")
    return json.loads(texto[ini:fin + 1])


def numeros(texto):
    return {n.replace(".", "") for n in re.findall(r"\d[\d.]*", str(texto)) if n.strip(".")}


def validar(guion, tema):
    """Devuelve la lista de problemas (vacía = guion bueno)."""
    problemas = []
    beats = guion.get("beats") or []
    if not 9 <= len(beats) <= 18:
        problemas.append(f"tiene {len(beats)} frases; deben ser entre 10 y 16")
    palabras = sum(len(str(b.get("texto", "")).split()) for b in beats)
    if not 90 <= palabras <= 175:
        problemas.append(f"tiene {palabras} palabras; deben ser entre 100 y 160")
    permitidos = set()
    for d in tema["datos"]:
        permitidos |= numeros(d)
    for i, b in enumerate(beats, 1):
        texto = str(b.get("texto", "")).strip()
        if not texto:
            problemas.append(f"la frase {i} está vacía")
        if len(texto.split()) > 19:
            problemas.append(f"la frase {i} es demasiado larga")
        if b.get("escena") not in dibujo.ESCENAS:
            problemas.append(f"la frase {i} usa una escena que no existe ({b.get('escena')})")
        inventados = (numeros(texto) | numeros(json.dumps(b.get("datos", {}), ensure_ascii=False))) - permitidos
        inventados = {n for n in inventados if len(n) > 1}  # pasos y cantidades sueltas (1-9) se permiten
        if inventados:
            problemas.append(f"la frase {i} usa cifras que no están en los datos: {', '.join(sorted(inventados))}")
        datos = b.get("datos")
        if not isinstance(datos, dict) or not datos:
            problemas.append(f"la frase {i} no tiene datos para su escena")
            datos = {}
        if b.get("escena") == "personaje" and not str(datos.get("nombre", "")).strip():
            problemas.append(f"la frase {i} (personaje) no tiene nombre")
        if b.get("escena") == "lista" and len(datos.get("elementos") or []) < 2:
            problemas.append(f"la frase {i} (lista) necesita al menos 2 elementos")
        if b.get("escena") == "titular" and len(str(datos.get("texto", "")).split()) > 7:
            problemas.append(f"el rótulo de la frase {i} es demasiado largo (máx. 6 palabras)")
        if i > 1 and b.get("escena") == beats[i - 2].get("escena"):
            problemas.append(f"las frases {i - 1} y {i} repiten escena")
    return problemas


def escribir_guion(tema):
    sistema = cargar_formula() + "\n\n" + TECNICO.format(catalogo=CATALOGO)
    usuario = (f"TEMA: {tema['tema']}\nENFOQUE: {tema.get('angulo', '')}\n\nDATOS VERIFICADOS:\n- "
               + "\n- ".join(tema["datos"]) + "\n\nFUENTES: " + "; ".join(tema.get("fuentes", []))
               + (f"\n\nAVISO: {tema['aviso']}" if tema.get("aviso") else ""))
    mensajes = [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]
    ultimo = None
    for intento in range(1, 6):
        texto, modelo = pedir_ia(mensajes)
        try:
            guion = extraer_json(texto)
        except ValueError:
            problemas = ["no es un JSON válido"]
            guion = None
        else:
            problemas = validar(guion, tema)
        print(f"Guion intento {intento} ({modelo}): {'OK' if not problemas else '; '.join(problemas)}", flush=True)
        if not problemas:
            guion["modelo"] = modelo
            return guion
        ultimo = guion
        mensajes += [{"role": "assistant", "content": texto},
                     {"role": "user", "content": "Corrige estos problemas y devuelve el JSON completo otra vez: "
                                                 + "; ".join(problemas)}]
    raise RuntimeError(f"No salió un guion válido tras 5 intentos. Último: {json.dumps(ultimo, ensure_ascii=False)[:500]}")


# --- 2. Voz -----------------------------------------------------------------------

async def _voz_frase(texto, ruta):
    import edge_tts
    try:
        com = edge_tts.Communicate(texto, VOZ, rate=VELOCIDAD, boundary="WordBoundary")
    except TypeError:
        com = edge_tts.Communicate(texto, VOZ, rate=VELOCIDAD)
    palabras = []
    with open(ruta, "wb") as f:
        async for trozo in com.stream():
            if trozo["type"] == "audio":
                f.write(trozo["data"])
            elif trozo["type"] == "WordBoundary":
                palabras.append((trozo["offset"] / 1e7, (trozo["offset"] + trozo["duration"]) / 1e7, trozo["text"]))
    return palabras


def repartir(texto, dur):
    """Tiempos aproximados por palabra si el servicio de voz no los da."""
    pal = texto.split()
    pesos = [len(p) + 2 for p in pal]
    total, t, salida = sum(pesos), 0.0, []
    for p, peso in zip(pal, pesos):
        d = dur * peso / total
        salida.append((t, t + d, p))
        t += d
    return salida


def voz(beats, carpeta, simulada=False):
    """Devuelve (audio_numpy, [(inicio_beat, dur_beat, palabras_relativas)])."""
    pistas, tiempos, t = [], [], 0.0
    for i, b in enumerate(beats):
        texto = b["texto"].strip()
        if simulada:
            dur = max(1.4, len(texto) * .058)
            sonido = np.zeros(int(dur * audio.SR), dtype=np.float32)
            palabras = repartir(texto, dur)
        else:
            ruta = os.path.join(carpeta, f"frase{i}.mp3")
            palabras = asyncio.run(_voz_frase(texto, ruta))
            sonido, quitado = audio.recortar_silencio(audio.leer(ruta))
            dur = len(sonido) / audio.SR
            palabras = [(max(0, a - quitado), max(0, z - quitado), p) for a, z, p in palabras] or repartir(texto, dur)
        dur_beat = dur + HUECO
        pistas.append(np.concatenate([sonido, np.zeros(int(HUECO * audio.SR), dtype=np.float32)]))
        tiempos.append((t, dur_beat, palabras))
        t += dur_beat
    return np.concatenate(pistas), tiempos


# --- 3. Montaje -------------------------------------------------------------------

def extras_sonido(beats, tiempos):
    extras = []
    for b, (ini, dur, _) in zip(beats, tiempos):
        if b["escena"] == "lista":
            n = len((b.get("datos") or {}).get("elementos") or [])
            paso = min(.22, (dur * .6) / max(n, 1))
            extras += [(ini + .1 + k * paso, "pop") for k in range(min(n, 8))]
    return extras


def render(guion, salida, simulada=False):
    beats = guion["beats"]
    carpeta = tempfile.mkdtemp()
    voz_audio, tiempos = voz(beats, carpeta, simulada)
    total = tiempos[-1][0] + tiempos[-1][1] + COLA
    tiempos[-1] = (tiempos[-1][0], tiempos[-1][1] + COLA, tiempos[-1][2])

    pista = audio.mezclar(voz_audio, [(ini, b["escena"]) for b, (ini, _, _) in zip(beats, tiempos)],
                          extras_sonido(beats, tiempos), total)
    ruta_audio = os.path.join(carpeta, "audio.wav")
    audio.guardar(ruta_audio, pista)

    granulado = dibujo.grano()
    video = os.path.join(carpeta, "video.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{dibujo.W}x{dibujo.H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                           "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", video], stdin=subprocess.PIPE)
    fotogramas = int(round(total * FPS))
    for k in range(fotogramas):
        t = k / FPS
        idx = max(i for i, (ini, _, _) in enumerate(tiempos) if ini <= t + 1e-6)
        ini, dur, palabras = tiempos[idx]
        b = beats[idx]
        img = dibujo.fotograma(b["escena"], b.get("datos") or {}, t - ini, dur, palabras, granulado)
        ff.stdin.write(img.tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg falló al crear el vídeo")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", ruta_audio, "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", salida], check=True)
    return total


# --- 4. Telegram --------------------------------------------------------------------

SERIES = {
    "politica": {"rotulo": "POLÍTICA", "franja": "16:00"},
    "economia": {"rotulo": "ECONOMÍA", "franja": "19:00"},
}
CARPETA_LOTES = os.path.join(RAIZ, "reels", "lotes")
USADOS = os.path.join(RAIZ, "reels", "usados.json")
ZONA = "Europe/Madrid"


def ahora_madrid():
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo(ZONA))


def enviar_telegram(meta, video, cabecera="", dia=None):
    """Manda el vídeo y, debajo, el guion con los botones. `video` es la ruta del MP4 o el file_id
    de Telegram (para volver a mandar uno que ya se envió). Devuelve lo que hay que guardar en la ficha."""
    sys.path.insert(0, RAIZ)
    from unbecario import telegram
    info = SERIES[meta["serie"]]
    if dia == "proxima":
        cuando = "Elige la hora: sale en la próxima franja de las 16:00 o de las 19:00."
    else:
        dia = dia or registro.proximo_dia_con_reels((ahora_madrid() + dt.timedelta(days=1)).date())
        cuando = f"Elige si sale el {registro.fecha_bonita(dia)} a las 16:00 o a las 19:00."
    pie = f"{cabecera}🎬 REEL · {info['rotulo']}\n«{meta.get('titulo', meta['tema'])}»\n\n{cuando}"
    datos = {"chat_id": telegram.config.TELEGRAM_ADMIN, "caption": pie[:1024], "supports_streaming": "true",
             "width": 1080, "height": 1920, "duration": int(round(meta["duracion"]))}
    if os.path.exists(str(video)):
        msg = telegram._llamar("sendVideo", datos, {"video": video})
    else:
        msg = telegram._llamar("sendVideo", {**datos, "video": video})
    lineas = "\n".join(f"{i}. {b['texto']}" for i, b in enumerate(meta["beats"], 1))
    texto = (f"📝 GUION\n{lineas}\n\n📲 DESCRIPCIÓN PARA INSTAGRAM\n{meta.get('descripcion', '')}\n\n"
             f"{meta.get('hashtags', '')}")
    msg_texto = telegram.mensaje(texto, teclado_botones=registro.teclado_pendiente(meta["id"]))
    archivo = msg.get("video") or msg.get("document") or {}
    return {"file_id": archivo.get("file_id"), "msg_video": msg["message_id"], "msg_texto": msg_texto}


# --- Banco de temas -------------------------------------------------------------------

def cargar_banco():
    with open(os.path.join(RAIZ, "reels", "temas.json"), encoding="utf-8") as f:
        return json.load(f)


def cargar_usados():
    try:
        with open(USADOS, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {}


def elegir_tema(serie="politica", tema_id=None, n=0):
    """El n-ésimo tema de la serie (en el orden mezclado de temas.json) que tenga datos y no se haya usado.
    Si se acaban, vuelve a los más antiguos."""
    temas = cargar_banco()[serie]
    if tema_id:
        return next(t for t in temas if t["id"] == tema_id)
    listos = temas                      # los que no tienen datos los investiga Gemini al fabricarlos
    usados = cargar_usados()
    frescos = [t for t in listos if t["id"] not in usados]
    frescos.sort(key=lambda t: -int(t.get("prioridad", 0)))   # estable: dentro de cada nivel, orden del banco
    viejos = sorted((t for t in listos if t["id"] in usados), key=lambda t: usados[t["id"]])
    cola = frescos + viejos
    return cola[n % len(cola)]


def temas_restantes():
    usados = cargar_usados()
    return {s: sum(1 for t in v if t["id"] not in usados)
            for s, v in cargar_banco().items() if isinstance(v, list)}


def plan_noche(fecha):
    """Los reels que hay que fabricar esta noche: uno de política y uno de economía, más una reserva
    que alterna de serie cada día. Si ya hay reels sin publicar de otras noches, la reserva no se hace:
    te vuelven a llegar esos y no se gasta un tema nuevo."""
    carpeta = os.path.join(CARPETA_LOTES, f"noche-{fecha:%Y%m%d}")
    if any(m.get("enviado") for m in registro.todas_las_fichas() if os.path.dirname(m["_ruta"]) == carpeta):
        return []                       # esta noche ya se mandó (aviso repetido)
    plan = [("politica", 0, False), ("economia", 0, False)]
    if not registro.sin_publicar():
        plan.append(("politica" if fecha.toordinal() % 2 == 0 else "economia", 1, True))
    return plan


# --- Órdenes ------------------------------------------------------------------------

def fabricar(serie, n, reserva, lote, tema_id=None):
    """Hace un reel y lo deja en la carpeta del lote, sin mandarlo."""
    os.makedirs(lote, exist_ok=True)
    tema = elegir_tema(serie, tema_id, n)
    if not tema.get("datos"):
        try:
            tema = investigar(tema)
        except Exception as e:         # si la búsqueda falla, que no se pierda la noche: tema ya preparado
            print(f"No pude investigar {tema['id']} ({e}); uso un tema con datos ya preparados.", flush=True)
            usados = cargar_usados()
            listos = [t for t in cargar_banco()[serie] if t.get("datos")]
            tema = sorted(listos, key=lambda t: (t["id"] in usados, usados.get(t["id"], "")))[n % len(listos)]
    guion = escribir_guion(tema)
    guion["beats"].append(cierre(guion["beats"]))
    reel_id = f"{ahora_madrid():%Y%m%d%H%M}-{tema['id']}"
    salida = os.path.join(lote, f"{reel_id}.mp4")
    dur = render(guion, salida)
    meta = {"id": reel_id, "tema": tema["id"], "serie": serie, "datos_usados": tema["datos"], "reserva": reserva, "estado": "pendiente",
            "duracion": dur, **guion}
    with open(os.path.join(lote, f"{reel_id}.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(f"Reel listo: {salida} · {dur:.1f} s · tema {tema['id']}")
    return meta, salida


CIERRE = "Y ya sabes: si necesitas soluciones web con inteligencia artificial, escríbenos por mensaje directo."


def cierre(beats):
    """La frase fija con la que acaban todos los reels (no la escribe la IA)."""
    if beats and beats[-1].get("escena") == "titular":
        return {"texto": CIERRE, "escena": "icono", "datos": {"icono": "documento", "texto": "Escríbenos por DM"}}
    return {"texto": CIERRE, "escena": "titular",
            "datos": {"texto": "¿Web con IA? Hablemos", "resalta": "IA", "color": "teal"}}


def esperar_hasta(hora):
    h, m = map(int, hora.split(":"))
    ahora = ahora_madrid()
    objetivo = ahora.replace(hour=h, minute=m, second=0, microsecond=0)
    falta = (objetivo - ahora).total_seconds()
    if falta > 0:
        print(f"Reels listos a las {ahora:%H:%M}. Espero {falta / 60:.0f} min hasta las {hora}…", flush=True)
        time.sleep(falta)


def enviar_lote(lote, hora=None, con_pendientes=False):
    """Manda juntos los reels nuevos del lote y, detrás, los de noches anteriores que sigan sin
    programar ni descartar. Apunta los temas como usados y guarda en cada ficha cómo encontrar el vídeo."""
    sys.path.insert(0, RAIZ)
    from unbecario import telegram
    nuevos = []
    os.makedirs(lote, exist_ok=True)
    for nombre in sorted(os.listdir(lote)):
        if nombre.endswith(".json") and os.path.exists(os.path.join(lote, nombre[:-5] + ".mp4")):
            ruta = os.path.join(lote, nombre)   # solo los fabricados ahora (con su vídeo)
            with open(ruta, encoding="utf-8") as f:
                nuevos.append((json.load(f), ruta))
    nuevos.sort(key=lambda par: (par[0].get("reserva", False), par[0]["serie"] != "politica"))
    if hora:
        esperar_hasta(hora)
    hoy = f"{ahora_madrid():%Y-%m-%d}"
    viejos = [(m, m.pop("_ruta")) for m in registro.sin_publicar()
              if os.path.dirname(m["_ruta"]) != os.path.abspath(lote)] if con_pendientes else []
    if not nuevos and not viejos:
        raise RuntimeError("No hay ningún reel en el lote: falló la fabricación")
    usados = cargar_usados()
    total = len(nuevos) + len(viejos)
    for i, (m, ruta) in enumerate(nuevos + viejos):
        reenvio = i >= len(nuevos)
        cabecera = ""
        if i == 0 and con_pendientes:
            quedan = temas_restantes()
            aviso = ""
            if min(quedan.values()) < 8:
                aviso = (f"\n⚠️ Quedan temas preparados para pocos días (política {quedan.get('politica', 0)}, "
                         f"economía {quedan.get('economia', 0)}). Hay que rellenar más.")
            recuperados = f"\n♻️ {len(viejos)} de ellos son de días anteriores y siguen sin publicar." if viejos else ""
            cabecera = (f"🗓️ REELS PARA MAÑANA ({total})\nElige uno para las 16:00 y otro para las 19:00."
                        f"{recuperados}{aviso}\n\n")
        if reenvio:
            cabecera += "♻️ SIN PUBLICAR TODAVÍA\n"
            for clave in ("msg_texto",):
                if m.get(clave):           # quita los botones del mensaje viejo para no liarte
                    telegram.cambiar_botones(m[clave], {"inline_keyboard": [[
                        {"text": "↪️ Te lo he vuelto a mandar más abajo", "callback_data": "rnop:"}]]})
            video = m["file_id"]
        else:
            video = os.path.join(lote, f"{m['id']}.mp4")
        datos = enviar_telegram(m, video, cabecera, None if con_pendientes else "proxima")
        m.update({k: v for k, v in datos.items() if v})
        m["enviado"] = m.get("enviado") or hoy
        if reenvio:
            m["reenvios"] = m.get("reenvios", 0) + 1
        registro.guardar_ficha(m, ruta)
        usados.setdefault(m["tema"], hoy)
    with open(USADOS, "w", encoding="utf-8") as f:
        json.dump(usados, f, ensure_ascii=False, indent=1)
    print(f"Enviados {len(nuevos)} reels nuevos y {len(viejos)} de días anteriores")


def avisar_fallo(serie, ruta_log):
    """Te avisa por Telegram de que un reel no se pudo fabricar, y de si parece falta de saldo en Gemini."""
    sys.path.insert(0, RAIZ)
    from unbecario import telegram
    try:
        with open(ruta_log, encoding="utf-8", errors="replace") as f:
            log = f.read()
    except FileNotFoundError:
        log = ""
    ultima = next((l.strip() for l in reversed(log.splitlines()) if l.strip()), "sin detalles")
    saldo = re.search(r"credit|billing|prepay|insufficient|balance|RESOURCE_EXHAUSTED|quota|\b429\b|\b402\b",
                      log, re.I)
    rotulo = SERIES.get(serie, {}).get("rotulo", serie.upper())
    texto = f"⚠️ No se pudo fabricar el reel de {rotulo}."
    if saldo:
        texto += ("\n\nParece que Gemini se ha quedado sin saldo o sin cupo. Recarga en Google AI Studio "
                  "(aistudio.google.com → Facturación) y, si quieres, relánzalo desde GitHub.")
    texto += f"\n\nÚltimo mensaje: {ultima[:300]}"
    telegram.mensaje(texto)


def main(args):
    opcion = lambda nombre, defecto=None: args[args.index(nombre) + 1] if nombre in args else defecto
    if args and args[0] == "avisar-fallo":
        avisar_fallo(opcion("--serie", "?"), opcion("--log", "fallo.log"))
        return 0
    if args and args[0] == "--local":
        with open(args[1], encoding="utf-8") as f:
            guion = json.load(f)
        salida = os.path.join(RAIZ, "reels", "prueba-local.mp4")
        dur = render(guion, salida, simulada=True)
        print(f"Vídeo de prueba (sin voz): {salida} · {dur:.1f} s")
        return 0
    if args and args[0] == "plan":
        # imprime la matriz de la noche para GitHub Actions
        print(json.dumps([{"serie": s, "n": n, "reserva": r} for s, n, r in plan_noche(ahora_madrid().date())]))
        return 0
    if args and args[0] == "fabricar":
        fabricar(opcion("--serie", "politica"), int(opcion("--n", "0")), opcion("--reserva", "no") == "si",
                 opcion("--lote"), opcion("--tema"))
        return 0
    if args and args[0] == "esperar":
        esperar_hasta(opcion("--hora", "22:30"))
        return 0
    if args and args[0] == "enviar":
        enviar_lote(opcion("--lote"), opcion("--hora"), opcion("--pendientes", "no") == "si")
        return 0
    # un reel suelto, ya: python -m reels.generar --serie economia [--tema id]
    lote = os.path.join(CARPETA_LOTES, f"suelto-{ahora_madrid():%Y%m%d-%H%M}")
    fabricar(opcion("--serie", "politica"), 0, False, lote, opcion("--tema"))
    enviar_lote(lote)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
