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
# Días que se guardan las tarjetas y el registro de noticias vistas.
DIAS_CONSERVAR = 30

# --- Colores ----------------------------------------------------------------
CREMA = "#EDE4D0"
TINTA = "#2B2620"

# Cada sección: nombre visible, etiqueta de la tarjeta, color, color del texto
# y palabras clave (en minúsculas y sin tildes) para clasificar las noticias.
SECCIONES = {
    "politica": {
        "nombre": "Política", "etiqueta": "POLÍTICA", "color": "#2F5D5A", "texto": CREMA,
        "palabras": ["gobierno", "sanchez", "psoe", "pp", "feijoo", "vox", "sumar", "podemos",
                     "congreso", "senado", "ministro", "ministra", "moncloa", "elecciones",
                     "presupuestos", "parlamento", "diputado", "partido", "coalicion", "investidura"],
    },
    "economia": {
        "nombre": "Economía", "etiqueta": "ECONOMÍA", "color": "#C08A2E", "texto": TINTA,
        "palabras": ["impuesto", "hacienda", "fiscal", "deuda", "deficit", "pib", "inflacion",
                     "empleo", "paro", "salario", "pensiones", "vivienda", "alquiler", "ibex",
                     "empresa", "banco", "economia", "precio", "irpf", "iva", "cotizacion"],
    },
    "sucesos": {
        "nombre": "Sucesos", "etiqueta": "SUCESOS", "color": "#A8473A", "texto": CREMA,
        "palabras": ["detenido", "asesinato", "muerto", "fallecido", "herido", "incendio",
                     "accidente", "robo", "guardia civil", "policia nacional", "agresion", "okupa"],
    },
    "justicia": {
        "nombre": "Justicia", "etiqueta": "JUSTICIA", "color": "#6B4E6E", "texto": CREMA,
        "palabras": ["juez", "jueza", "tribunal", "supremo", "constitucional", "fiscalia", "fiscal general",
                     "imputado", "investigado", "juicio", "sentencia", "audiencia nacional", "cgpj",
                     "querella", "condena", "uco"],
    },
    "datos": {
        "nombre": "Datos INE", "etiqueta": "DATOS · INE", "color": "#3F5873", "texto": CREMA,
        "palabras": [],
    },
    "boe": {
        "nombre": "BOE", "etiqueta": "PUBLICADO EN EL BOE", "color": "#7A5C3E", "texto": CREMA,
        "palabras": [],
    },
    "internacional": {
        "nombre": "Internacional", "etiqueta": "INTERNACIONAL", "color": "#5E6A3C", "texto": CREMA,
        "palabras": ["trump", "estados unidos", "eeuu", "rusia", "ucrania", "china", "israel",
                     "gaza", "iran", "venezuela", "maduro", "milei", "argentina", "francia",
                     "alemania", "bruselas", "union europea", "otan", "onu", "marruecos"],
    },
    "sociedad": {
        "nombre": "Sociedad", "etiqueta": "SOCIEDAD", "color": "#C9907F", "texto": TINTA,
        "palabras": ["educacion", "sanidad", "universidad", "colegio", "inmigracion", "okupacion",
                     "huelga", "manifestacion", "religion", "iglesia", "familia", "jovenes"],
    },
}

# Orden en que se prueban las secciones al clasificar (la primera que encaja gana).
ORDEN_CLASIFICACION = ["justicia", "sucesos", "economia", "internacional", "politica", "sociedad"]

# --- Fuentes ----------------------------------------------------------------
# tipo: "rss" o "boe". seccion: la que se usa si ninguna palabra clave encaja.
# solo_con_palabras: si es True, solo se avisa de noticias que encajen con alguna sección.
# Las direcciones marcadas "verificar" se comprueban con:  python -m unbecario probar-fuentes
FUENTES = [
    {"nombre": "INE", "tipo": "rss", "url": "https://www.ine.es/dyngs/Prensa/es/rssNovedades.xml",
     "seccion": "datos", "solo_con_palabras": False, "forzar_seccion": True},
    {"nombre": "BOE", "tipo": "boe", "url": "https://boe.es/datosabiertos/api/boe/sumario/{fecha}",
     "seccion": "boe", "solo_con_palabras": True, "forzar_seccion": True},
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

# --- Publicación --------------------------------------------------------------
API_INSTAGRAM = "https://graph.facebook.com/v25.0"   # con el token del usuario del sistema de Meta Business
API_THREADS = "https://graph.threads.net/v1.0"
HASHTAGS = {
    "politica": "#política #España", "economia": "#economía #España", "sucesos": "#sucesos",
    "justicia": "#justicia", "datos": "#INE #datos", "boe": "#BOE", "internacional": "#internacional",
    "sociedad": "#sociedad",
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
