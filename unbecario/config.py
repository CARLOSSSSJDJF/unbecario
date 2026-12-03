"""Configuración de UnBecario. Todo lo que se puede ajustar sin tocar el resto del código está aquí."""

import os
import re

NOMBRE_MEDIO = "UnBecario"
ZONA_HORARIA = "Europe/Madrid"

# --- Ritmo ----------------------------------------------------------------
# Cuántas noticias nuevas como máximo te manda el bot en cada pasada (cada 15-30 min).
MAX_AVISOS_POR_PASADA = 8
# Cuántas noticias como máximo se cogen de cada fuente en cada pasada.
MAX_POR_FUENTE = 3
# Noticias más antiguas que esto (horas) se ignoran.
ANTIGUEDAD_MAX_HORAS = 12
# El reloj (cron-job.org) llama cada 2 minutos para publicar rápido lo que apruebas;
# las noticias nuevas solo se buscan cada tantos minutos.
MINUTOS_ENTRE_BUSQUEDAS = 15
# Días que se guardan las tarjetas y el registro de noticias vistas.
DIAS_CONSERVAR = 30

# --- Colores ----------------------------------------------------------------
CREMA = "#EDE4D0"
TINTA = "#2B2620"

# Cada sección: nombre visible, etiqueta de la tarjeta, color, color del texto
# y palabras clave (en minúsculas y sin tildes) para clasificar las noticias.
# "manual": True = el sistema no la asigna solo (la eliges tú con el botón 🎨 o la hace el briefing).
SECCIONES = {
    "expres": {
        "nombre": "Actualidad Exprés", "etiqueta": "ACTUALIDAD EXPRÉS", "color": CREMA, "texto": TINTA,
        "palabras": [], "manual": True,
    },
    "politica": {
        "nombre": "Política", "etiqueta": "POLÍTICA", "color": "#2F5D5A", "texto": CREMA,
        "palabras": ["gobierno", "sanchez", "psoe", "pp", "feijoo", "vox", "abascal", "sumar", "podemos",
                     "congreso", "senado", "ministro", "ministra", "moncloa", "elecciones",
                     "presupuestos", "parlamento", "diputado", "partido", "coalicion", "investidura",
                     "ley", "real decreto", "decreto ley", "comunidad autonoma", "junta de", "generalitat",
                     "xunta", "ayuso", "puigdemont", "junts", "pnv", "bildu", "erc", "pacto", "mocion",
                     "fiscal general", "begona gomez", "uco", "amnistia", "tribunal constitucional"],
    },
    "europa": {
        "nombre": "Europa", "etiqueta": "EUROPA", "color": "#3F5873", "texto": CREMA,
        "palabras": ["union europea", "comision europea", "parlamento europeo", "von der leyen", "bruselas",
                     "eurocamara", "francia", "macron", "alemania", "merz", "italia", "meloni",
                     "reino unido", "starmer", "portugal", "polonia", "hungria", "orban", "paises bajos",
                     "ucrania", "zelenski", "rusia", "putin", "otan", "elecciones europeas"],
    },
    "sucesos": {
        "nombre": "Sucesos", "etiqueta": "SUCESOS", "color": "#A8473A", "texto": CREMA,
        "palabras": ["detenido", "detenida", "asesinato", "asesinada", "muerto", "fallecido", "herido",
                     "incendio", "accidente", "robo", "guardia civil", "policia nacional", "mossos",
                     "ertzaintza", "agresion", "okupa", "operacion policial", "desarticula", "juez", "jueza",
                     "tribunal", "sentencia", "condena", "juicio", "huelga", "emergencias", "rescate",
                     "desaparecido", "narcotrafico", "estafa", "droga", "incauta", "intervien"],
    },
    "economia": {
        "nombre": "Economía y Mercados", "etiqueta": "ECONOMÍA", "color": "#C08A2E", "texto": TINTA,
        "palabras": ["impuesto", "hacienda", "fiscal", "deuda", "deficit", "pib", "inflacion", "ipc",
                     "empleo", "paro", "salario", "pensiones", "vivienda", "alquiler", "hipoteca", "euribor",
                     "bce", "tipos de interes", "ibex", "bolsa", "empresa", "banco", "economia", "precio",
                     "irpf", "iva", "cotizacion", "autonomos", "factura", "luz", "gasolina", "afiliados"],
    },
    "deportes": {
        "nombre": "Deportes", "etiqueta": "DEPORTES", "color": "#5E6A3C", "texto": CREMA,
        "palabras": ["futbol", "laliga", "champions", "mundial", "olimpic", "medalla", "record mundial",
                     "real madrid", "fc barcelona", "barca", "atletico de madrid", "seleccion espanola",
                     "la roja", "nadal", "alcaraz", "tenis", "baloncesto", "nba", "formula 1", "fernando alonso",
                     "carlos sainz", "motogp", "marc marquez", "tour de francia", "vuelta a espana",
                     "rfef", "federacion espanola", "copa del rey", "eurocopa", "campeon del mundo", "campeona del mundo"],
    },
    "ciencia": {
        "nombre": "Ciencia, Salud y Clima", "etiqueta": "CIENCIA · SALUD · CLIMA", "color": "#7E9C8F",
        "texto": TINTA,
        "palabras": ["estudio", "cientific", "investigador", "nature", "the lancet", "sanidad", "salud",
                     "vacuna", "virus", "gripe", "cancer", "medicamento", "hospital", "enfermedad",
                     "salud mental", "cambio climatico", "clima", "sequia", "ola de calor", "temperatura",
                     "aemet", "dana", "embalse", "renovable", "nasa", "csic"],
    },
    "tecnologia": {
        "nombre": "Tecnología e IA", "etiqueta": "TECNOLOGÍA · IA", "color": "#6B4E6E", "texto": CREMA,
        "palabras": ["inteligencia artificial", "ia", "chatgpt", "openai", "gemini", "claude", "google",
                     "apple", "microsoft", "nvidia", "algoritmo", "ciberataque", "ciberseguridad", "hacker",
                     "phishing", "deepfake", "redes sociales", "tiktok", "instagram", "whatsapp", "musk",
                     "robot", "privacidad", "datos personales", "movil", "smartphone", "app", "internet"],
    },
    "historias": {
        "nombre": "Historias", "etiqueta": "HISTORIAS", "color": "#C9907F", "texto": TINTA,
        "palabras": ["oficio", "solidari", "centenari", "testimonio", "artesan"],
    },
}

# Orden en que se prueban las secciones al clasificar (la primera que encaja gana).
# Las temáticas concretas van antes que Política para que, por ejemplo, una noticia de la
# selección no acabe en Política solo porque sale un ministro.
ORDEN_CLASIFICACION = ["deportes", "tecnologia", "ciencia", "europa", "economia", "politica",
                       "sucesos", "historias"]

# --- Carrusel -------------------------------------------------------------
# Cada post es un carrusel: 1) el titular y 2) la diapositiva de «síguenos».
# Cuando haya logo, guárdalo como marca/logo.png (fondo transparente) y saldrá solo.
CUENTA = "@unbecario"
SIGUENOS_TITULO = "SÍGUENOS"
SIGUENOS_TEXTO = "Las noticias que importan, sin ruido y con la fuente siempre a la vista."
SIGUENOS_PIE = "Activa las notificaciones para no perderte nada"

# --- Actualidad Exprés (el briefing de cada mañana) -------------------------
# A partir de esta hora (Madrid) el bot te manda el briefing con lo de ayer para que lo apruebes.
BRIEFING_HORA = 7
BRIEFING_MIN_NOTICIAS = 3     # con portada y cierre salen 5 diapositivas como mínimo
BRIEFING_MAX_NOTICIAS = 8     # con portada y cierre salen 10 como máximo
BRIEFING_CIERRE = "¿Cuál te parece la noticia más importante de ayer? Te leemos en comentarios."

# --- Fuentes ----------------------------------------------------------------
# tipo: "rss" o "boe". seccion: la que se usa si ninguna palabra clave encaja.
# solo_con_palabras: si es True, solo se avisa de noticias que encajen con alguna sección.
# Las direcciones marcadas "verificar" se comprueban con:  python -m unbecario probar-fuentes
FUENTES = [
    {"nombre": "INE", "tipo": "rss", "url": "https://www.ine.es/dyngs/Prensa/es/rssNovedades.xml",
     "seccion": "economia", "solo_con_palabras": False, "forzar_seccion": True},
    {"nombre": "BOE", "tipo": "boe", "url": "https://boe.es/datosabiertos/api/boe/sumario/{fecha}",
     "seccion": "politica", "solo_con_palabras": True},
    {"nombre": "COPE", "tipo": "rss", "url": "https://www.cope.es/api/es/news/rss.xml",
     "seccion": "politica", "solo_con_palabras": True},
    # Vozpópuli bloquea la lectura automática de su RSS (responde "Access Denied"), así que queda fuera.
    {"nombre": "The Objective", "tipo": "rss", "url": "https://theobjective.com/feed/",
     "seccion": "politica", "solo_con_palabras": True},
    {"nombre": "Libertad Digital", "tipo": "rss", "url": "https://www.libertaddigital.com/rss.xml",
     "seccion": "politica", "solo_con_palabras": True},
    {"nombre": "El Español", "tipo": "rss", "url": "https://www.elespanol.com/rss/",
     "seccion": "politica", "solo_con_palabras": True},
    {"nombre": "El Mundo", "tipo": "rss", "url": "https://e00-elmundo.uecdn.es/elmundo/rss/espana.xml",
     "seccion": "politica", "solo_con_palabras": True},
    {"nombre": "Expansión", "tipo": "rss", "url": "https://e00-expansion.uecdn.es/rss/portada.xml",
     "seccion": "economia", "solo_con_palabras": True},
]

# Palabras que hacen que un apunte del BOE te llegue. Sin tildes y en minúsculas.
BOE_PALABRAS = [
    "real decreto", "ley organica", "ley", "impuesto", "tributo", "subvencion",
    "presidencia del gobierno", "consejo de ministros", "indulto", "cese", "nombra",
    "tasa", "cotizacion", "salario minimo", "pensiones", "vivienda",
]
# Secciones del BOE que se revisan: "1" disposiciones generales, "2A" nombramientos y ceses.
# De la 2A solo llegan los nombramientos y ceses por Real Decreto (los de alto nivel).
BOE_SECCIONES = ["1", "2A"]

# --- Resumen con IA ----------------------------------------------------------
# Gratis con Gemini (Google AI Studio). Necesita el secreto GEMINI_API_KEY en GitHub;
# sin él, se usa el resumen del RSS como siempre. El límite gratuito es por día: nos quedamos por debajo.
IA_ACTIVA = True
IA_MODELOS = ["gemini-flash-latest", "gemini-flash-lite-latest"]
IA_MAX_DIA = 120

# --- Publicación --------------------------------------------------------------
API_INSTAGRAM = "https://graph.facebook.com/v25.0"   # con el token del usuario del sistema de Meta Business
API_THREADS = "https://graph.threads.net/v1.0"
HASHTAGS = {
    "expres": "#actualidad #noticias #España", "politica": "#política #España", "europa": "#Europa",
    "sucesos": "#sucesos #España", "economia": "#economía #bolsillo", "deportes": "#deportes",
    "ciencia": "#ciencia #salud #clima", "tecnologia": "#tecnología #IA", "historias": "#historias",
}

# --- Secretos (se leen de GitHub Secrets) -------------------------------------
def secreto(nombre):
    valor = os.environ.get(nombre, "").strip()
    return valor or None


def _extraer(nombre, patron):
    """Si al pegar se coló texto de más (saltos de línea, frases), se queda solo con lo que importa."""
    valor = secreto(nombre)
    if not valor:
        return None
    encontrado = re.search(patron, valor)
    return encontrado.group(0) if encontrado else valor


TELEGRAM_TOKEN = _extraer("TELEGRAM_TOKEN", r"\d{6,}:[A-Za-z0-9_-]{30,}")
TELEGRAM_ADMIN = _extraer("TELEGRAM_ADMIN", r"-?\d{5,}")   # tu chat privado con el bot (número)
TELEGRAM_CANAL = secreto("TELEGRAM_CANAL")          # @nombre_del_canal
INSTAGRAM_TOKEN = secreto("INSTAGRAM_TOKEN")
INSTAGRAM_USER_ID = secreto("INSTAGRAM_USER_ID")
INSTAGRAM_TOKEN_FECHA = secreto("INSTAGRAM_TOKEN_FECHA")  # AAAA-MM-DD, para avisarte antes de que caduque
THREADS_TOKEN = secreto("THREADS_TOKEN")
THREADS_USER_ID = secreto("THREADS_USER_ID")
THREADS_TOKEN_FECHA = secreto("THREADS_TOKEN_FECHA")
MODO_PRUEBA = os.environ.get("MODO_PRUEBA", "1") == "1"   # "1" = no publica en redes, solo simula

# Repositorio (lo rellena GitHub Actions solo).
REPOSITORIO = os.environ.get("GITHUB_REPOSITORY", "usuario/unbecario")
RAMA = os.environ.get("GITHUB_REF_NAME", "main")
