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

from reels import audio, dibujo

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOZ = "es-ES-AlvaroNeural"
VELOCIDAD = "+3%"
HUECO = .28          # respiro entre frases para que dé tiempo a entenderlas
COLA = .5            # el último plano aguanta medio segundo
FPS = 30
MODELOS = ["gemini-flash-latest", "gemini-flash-lite-latest"]
URL_IA = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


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

INSTRUCCIONES = """Eres el guionista de UnBecario, un medio informativo español en Instagram. Escribes guiones de Reels
de 40-60 segundos que EXPLICAN política y economía a gente joven que no sabe nada del tema. Eres profesor antes que
showman: el gancho atrapa, pero lo que importa es que al final lo hayan ENTENDIDO.

FÓRMULA OBLIGATORIA (estilo shorts de historias que enganchan):
1. GANCHO (frase 1): una contradicción o un hecho que parece imposible, que deja una pregunta abierta en la cabeza.
   Formas que funcionan: «Ganó las elecciones… y no pudo gobernar.» / «No ganó nada vendiendo su casa. Y aun así le cobraron.» /
   «Dos personas heredan la misma casa. Una paga 0. La otra, miles.» Nunca empieces explicando contexto, definiendo
   un concepto ni con «¿Sabías que…?».
2. CONTEXTO MÍNIMO (1-2 frases): solo lo justo para entender. Nombres, fechas y cifras concretas.
3. TENSIÓN: cada frase añade UN dato nuevo y empuja a la siguiente («Pero…», «Y entonces…», «Aquí viene lo bueno.»).
   Cuenta una historia en orden, no una lista de datos.
4. GIRO o REVELACIÓN: el dato que resuelve el gancho.
5. REMATE (última frase): corta y redonda, que cierre la pregunta del gancho. Si es de economía, un consejo práctico.
   Sin «síguenos», sin despedidas.
- Una idea por frase. Frases de 5 a 16 palabras. Lenguaje de calle, como se lo contarías a un amigo; si usas un término
  técnico, explícalo en la misma frase.
- Entre 10 y 16 frases; entre 100 y 160 palabras en total.

MODO DIDÁCTICO (obligatorio):
- No des NADA por sabido. Imagina que quien lo ve tiene 18 años y nunca ha oído hablar del tema.
- Cada concepto (investidura, moción de censura, valor catastral, base imponible, título lucrativo…) se explica
  con palabras sencillas LA PRIMERA VEZ que aparece, en esa misma frase o en la siguiente.
- Explica el PORQUÉ, no solo el qué: por qué existe esa norma, por qué pasó lo que pasó.
- Usa al menos un ejemplo cotidiano o una comparación («es como…») y, en economía, un ejemplo con números de los datos.
- Sin saltos: cada frase se entiende gracias a la anterior. Nada de frases de relleno o genéricas
  («todo cambió rápido», «según los registros…»): si una frase no enseña algo, sobra.
- Termina dejando claro qué significa para quien lo ve (en política: cómo funciona el sistema; en economía: qué hacer).
- Sé fiel al matiz de cada dato: si un dato dice «denunció que la normativa de 17 capitales incumple la ley», no lo
  resumas como «denunció a 17 capitales».
- Si el tema trae un AVISO (p. ej. «Depende de tu ayuntamiento»), mételo con naturalidad en una frase.

REGLAS DE VERDAD (las más importantes):
- Usa SOLO los datos verificados que te paso. No añadas cifras, fechas, nombres ni hechos que no estén ahí.
- Tono neutro: ni a favor ni en contra de ningún partido. Nada de adjetivos valorativos.
- Si algo es una acusación o un proceso abierto, dilo así («investigado», «según el auto…»).
- Escribe los números con cifras (172, 2023), nunca con letras.
- Sin símbolos raros (≠, →, =). Solo letras, números y puntuación normal.

{catalogo}

Elige la escena que MEJOR ilustre cada frase y varíalas: no repitas la misma escena dos veces seguidas.
TODAS las frases llevan "datos" completos. En "personaje" el "nombre" es obligatorio (apellido en mayúsculas).
Los rótulos de las escenas son de 1 a 5 palabras y deben reforzar lo que dice la voz, no repetirlo entero.
En temas de economía, los personajes pueden ser genéricos: «TÚ», «HACIENDA», «AYUNTAMIENTO», «HEREDERO», «CASERO».
La escena "lista" solo si hay 2-8 cosas concretas que enumerar (partidos, pasos); nunca para ideas abstractas.

EJEMPLO DE ESTILO (OTRO TEMA; copia el tono y el ritmo, no el contenido):
1. «Rajoy era presidente un jueves. El viernes ya no.» (titular)
2. «¿Cómo se echa a un presidente sin votar unas elecciones? Con una moción de censura.» (pregunta)
3. «Es una votación en el Congreso para retirarle la confianza al Gobierno.» (icono congreso)
4. «Pero en España tiene truco: tienes que proponer a otro presidente a la vez.» (personaje «CANDIDATO»)
5. «Así el país nunca se queda sin Gobierno. Es como cambiar de capitán sin parar el barco.» (icono)
6. «Y ese candidato necesita mayoría absoluta: 176 de los 350 diputados.» (cifra 176)
7. «En 2018, el PSOE propuso a Pedro Sánchez tras la sentencia de Gürtel.» (personaje SÁNCHEZ)
8. «Votaron 180 diputados a favor y 169 en contra.» (duelo)
9. «Era la primera vez que una moción de censura salía adelante desde 1978.» (icono)
10. «La clave: en España un presidente solo cae si hay una mayoría dispuesta a poner a otro.» (titular)
Fíjate: gancho que choca, cada concepto explicado al aparecer, una comparación cotidiana, y un final que enseña.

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
    sistema = INSTRUCCIONES.format(catalogo=CATALOGO)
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
                    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", salida], check=True)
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


def enviar_telegram(guion, tema, ruta_video, duracion, reel_id, serie="politica", reserva=False, cabecera=""):
    sys.path.insert(0, RAIZ)
    from unbecario import telegram
    info = SERIES[serie]
    manana = (ahora_madrid() + dt.timedelta(days=1)).date()
    franja = info["franja"]
    etiqueta = f"REEL · {info['rotulo']}" + (" · RESERVA" if reserva else "")
    pie = (f"{cabecera}🎬 {etiqueta}\n«{guion.get('titulo', tema['tema'])}»\n\n"
           f"Si lo apruebas, sale el {manana:%d/%m} a las {franja}.")
    telegram._llamar("sendVideo", {"chat_id": telegram.config.TELEGRAM_ADMIN, "caption": pie,
                                   "supports_streaming": "true", "width": 1080, "height": 1920,
                                   "duration": int(round(duracion))}, {"video": ruta_video})
    lineas = "\n".join(f"{i}. {b['texto']}" for i, b in enumerate(guion["beats"], 1))
    texto = (f"📝 GUION\n{lineas}\n\n📲 DESCRIPCIÓN PARA INSTAGRAM\n{guion.get('descripcion', '')}\n\n"
             f"{guion.get('hashtags', '')}")
    botones = {"inline_keyboard": [
        [{"text": f"✅ Publicar ({franja})", "callback_data": f"rpub:{reel_id}"},
         {"text": "🔄 Rehacer", "callback_data": f"rreh:{reel_id}"}],
        [{"text": "❌ Descartar", "callback_data": f"rdes:{reel_id}"}],
    ]}
    telegram.mensaje(texto, teclado_botones=botones)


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
    """El n-ésimo tema de la serie que aún no se ha mandado (si se acaban, vuelve a los más antiguos)."""
    temas = cargar_banco()[serie]
    if tema_id:
        return next(t for t in temas if t["id"] == tema_id)
    usados = cargar_usados()
    frescos = [t for t in temas if t["id"] not in usados]
    viejos = sorted((t for t in temas if t["id"] in usados), key=lambda t: usados[t["id"]])
    cola = frescos + viejos
    return cola[n % len(cola)]


def plan_noche(fecha):
    """Los 3 reels de la noche: uno de política, uno de economía y una reserva que alterna de serie cada día."""
    extra = "politica" if fecha.toordinal() % 2 == 0 else "economia"
    return [("politica", 0, False), ("economia", 0, False), (extra, 1, True)]


# --- Órdenes ------------------------------------------------------------------------

def fabricar(serie, n, reserva, lote, tema_id=None):
    """Hace un reel y lo deja en la carpeta del lote, sin mandarlo."""
    os.makedirs(lote, exist_ok=True)
    tema = elegir_tema(serie, tema_id, n)
    guion = escribir_guion(tema)
    reel_id = f"{ahora_madrid():%Y%m%d}-{tema['id']}"
    salida = os.path.join(lote, f"{reel_id}.mp4")
    dur = render(guion, salida)
    meta = {"id": reel_id, "tema": tema["id"], "serie": serie, "reserva": reserva, "estado": "pendiente",
            "duracion": dur, **guion}
    with open(os.path.join(lote, f"{reel_id}.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print(f"Reel listo: {salida} · {dur:.1f} s · tema {tema['id']}")
    return meta, salida


def esperar_hasta(hora):
    h, m = map(int, hora.split(":"))
    ahora = ahora_madrid()
    objetivo = ahora.replace(hour=h, minute=m, second=0, microsecond=0)
    falta = (objetivo - ahora).total_seconds()
    if falta > 0:
        print(f"Reels listos a las {ahora:%H:%M}. Espero {falta / 60:.0f} min hasta las {hora}…", flush=True)
        time.sleep(falta)


def enviar_lote(lote, hora=None):
    """Manda juntos todos los reels del lote (política, economía y reserva) y apunta los temas como usados."""
    metas = []
    for nombre in sorted(os.listdir(lote)):
        if nombre.endswith(".json"):
            with open(os.path.join(lote, nombre), encoding="utf-8") as f:
                metas.append(json.load(f))
    if not metas:
        raise RuntimeError("No hay ningún reel en el lote: falló la fabricación de los tres")
    metas.sort(key=lambda m: (m.get("reserva", False), m["serie"] != "politica"))
    if hora:
        esperar_hasta(hora)
    banco = cargar_banco()
    usados = cargar_usados()
    for i, m in enumerate(metas):
        tema = next(t for t in banco[m["serie"]] if t["id"] == m["tema"])
        cabecera = f"🗓️ REELS PARA MAÑANA ({len(metas)})\nElige uno para las 16:00 y otro para las 19:00.\n\n" if i == 0 else ""
        enviar_telegram(m, tema, os.path.join(lote, f"{m['id']}.mp4"), m["duracion"], m["id"],
                        m["serie"], m.get("reserva", False), cabecera)
        usados[m["tema"]] = f"{ahora_madrid():%Y-%m-%d}"
    with open(USADOS, "w", encoding="utf-8") as f:
        json.dump(usados, f, ensure_ascii=False, indent=1)
    print(f"Enviados {len(metas)} reels a Telegram")


def main(args):
    opcion = lambda nombre, defecto=None: args[args.index(nombre) + 1] if nombre in args else defecto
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
    if args and args[0] == "enviar":
        enviar_lote(opcion("--lote"), opcion("--hora"))
        return 0
    # un reel suelto, ya: python -m reels.generar --serie economia [--tema id]
    lote = os.path.join(CARPETA_LOTES, f"suelto-{ahora_madrid():%Y%m%d-%H%M}")
    fabricar(opcion("--serie", "politica"), 0, False, lote, opcion("--tema"))
    enviar_lote(lote)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
