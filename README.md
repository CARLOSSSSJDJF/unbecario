# UnBecario: guía de instalación

Este programa lee cada 15 minutos el INE, el BOE y los medios elegidos, te manda las noticias a Telegram con su tarjeta ya hecha y, cuando pulsas **Publicar**, las sube a Instagram, Threads y tu canal de Telegram. Para X te deja el texto listo para pegar en Buffer.

Todo es gratis: funciona en GitHub Actions, sin tu ordenador encendido.

> **Importante:** las claves (tokens) no se las pases a nadie, tampoco por chat. Van directamente a GitHub, en el paso 5.

---

## Qué necesitas tener antes

- Cuenta de **GitHub** (gratis).
- **Telegram** en el móvil.
- Cuenta de **Instagram** profesional (creador o empresa) y **Threads** con la misma cuenta.
- Cuenta de **Facebook** para entrar en Meta for Developers (no hace falta página de Facebook).

Tiempo total: unas 2 horas la primera vez.

---

## Paso 1 · Subir el programa a GitHub

1. Entra en GitHub y pulsa **New repository**.
2. Nombre: `unbecario`. Marca **Public** (así GitHub Actions es gratis e ilimitado y Instagram puede leer las tarjetas). No marques nada más y pulsa **Create repository**.
3. Pulsa **uploading an existing file** y arrastra **todo el contenido** de la carpeta `unbecario` que te he dado (no la carpeta en sí, sino lo que hay dentro).
   - La carpeta `.github` está oculta en Mac. En Finder pulsa **Cmd + Mayús + .** para verla y arrástrala también.
   - Si no se sube, créala a mano: **Add file → Create new file**, escribe como nombre `.github/workflows/unbecario.yml` y pega el contenido de ese archivo. Repite con `probar-fuentes.yml`.
4. Pulsa **Commit changes**.

## Paso 2 · Crear el bot de Telegram

1. En Telegram busca **@BotFather** y escríbele `/newbot`.
2. Nombre: `UnBecario`. Usuario: algo como `unbecario_editor_bot` (tiene que acabar en `bot`).
3. BotFather te da un **token** del tipo `123456:ABC-DEF...`. Guárdalo para el paso 5 → secreto `TELEGRAM_TOKEN`.
4. Abre tu bot y pulsa **Iniciar** (o escribe `/start`). Si no lo haces, el bot no puede escribirte.
5. Busca **@userinfobot**, pulsa Iniciar y te dirá tu **Id** (un número). Ese número → secreto `TELEGRAM_ADMIN`.

## Paso 3 · Crear el canal de Telegram

1. En Telegram: **Nuevo canal** → nombre `UnBecario` → **Público** → enlace, por ejemplo `t.me/unbecario`.
2. En el canal: **Administradores → Añadir administrador** → busca tu bot → deja activado **Publicar mensajes**.
3. El nombre con @ (por ejemplo `@unbecario`) → secreto `TELEGRAM_CANAL`.

## Paso 4 · Permisos de Instagram y Threads (Meta for Developers)

Meta cambia a menudo los nombres de los menús. Si algo no coincide, dime qué ves y te guío.

**Instagram**

1. En la app de Instagram: **Configuración → Tipo de cuenta → Cambiar a cuenta profesional** (creador o empresa).
2. Entra en **developers.facebook.com** con tu Facebook → **Mis apps → Crear app**.
3. Caso de uso: **Gestionar mensajes y contenido en Instagram**. Tipo de app: **Empresa**. Nombre: `UnBecario`.
4. En la app, entra en **API de Instagram → Configuración de la API con inicio de sesión de Instagram**.
5. En **Generar tokens de acceso**, pulsa **Añadir cuenta** e inicia sesión con la cuenta de Instagram de UnBecario. Si te pide añadirla como evaluador, acéptalo desde Instagram (Configuración → Sitios web y apps → Invitaciones de evaluador).
6. Pulsa **Generar token**. Copia:
   - el **token** → secreto `INSTAGRAM_TOKEN`
   - el **ID de la cuenta** (número que aparece junto al nombre) → secreto `INSTAGRAM_USER_ID`
   - la fecha de hoy en formato `2026-12-03` → secreto `INSTAGRAM_TOKEN_FECHA` (para que el bot te avise antes de que caduque).

**Threads**

1. En la misma app: **Casos de uso → Añadir caso de uso → Acceder a la API de Threads**.
2. Activa los permisos `threads_basic` y `threads_content_publish`.
3. En **Roles → Evaluadores de Threads**, añade tu cuenta y acepta la invitación desde Threads (Configuración → Cuenta → Permisos de sitios web).
4. Genera el token de usuario desde el **Explorador de la API de Graph** eligiendo la app y `threads.net`, o desde el generador de tokens del caso de uso.
5. Copia el **token** → `THREADS_TOKEN`, tu **ID de usuario de Threads** → `THREADS_USER_ID` y la fecha de hoy → `THREADS_TOKEN_FECHA`.

## Paso 5 · Guardar las claves en GitHub

En tu repositorio: **Settings → Secrets and variables → Actions**.

Pestaña **Secrets** → **New repository secret**, uno por uno:

| Nombre | Qué es |
| --- | --- |
| `TELEGRAM_TOKEN` | Token de BotFather |
| `TELEGRAM_ADMIN` | Tu Id de Telegram (número) |
| `TELEGRAM_CANAL` | `@nombre_del_canal` |
| `INSTAGRAM_TOKEN` | Token de Instagram |
| `INSTAGRAM_USER_ID` | ID de la cuenta de Instagram |
| `INSTAGRAM_TOKEN_FECHA` | Fecha en que lo creaste, `AAAA-MM-DD` |
| `THREADS_TOKEN` | Token de Threads |
| `THREADS_USER_ID` | ID de usuario de Threads |
| `THREADS_TOKEN_FECHA` | Fecha en que lo creaste |

Pestaña **Variables** → **New repository variable**: nombre `MODO_PRUEBA`, valor `1`.

Con `MODO_PRUEBA = 1` todo funciona igual, pero **no publica en las redes**: solo simula. Así haces la semana de pruebas sin riesgo.

## Paso 6 · Página del "enlace en la bio"

1. **Settings → Pages**.
2. En **Branch** elige `main` y la carpeta `/docs` → **Save**.
3. En unos minutos tendrás una página tipo `https://tuusuario.github.io/unbecario/` con las últimas noticias y su enlace. Pon esa dirección en la bio de Instagram y Threads.

(La página aparece tras la primera publicación.)

## Paso 7 · Encenderlo

1. Pestaña **Actions** → si pide permiso, pulsa **I understand… enable them**.
2. Elige **Probar fuentes** → **Run workflow**. En el resultado verás `OK` o `FALLA` por cada medio. Pásame la lista de los que fallen y te corrijo las direcciones.
3. Elige **UnBecario** → **Run workflow**. En un par de minutos te llegarán las primeras noticias a Telegram.
4. A partir de ahí se ejecuta solo cada 15 minutos, de 6:00 a 00:00.

---

## Uso diario (desde Telegram)

Cada noticia te llega con su tarjeta y cuatro botones:

- **✅ Publicar**: sale en la próxima pasada (máximo unos 15-20 minutos).
- **✏️ Editar**: el bot te pide el texto. Respóndele con el **titular en la primera línea** y el **resumen extenso debajo**. Si solo quieres cambiar el resumen, pon un guion `-` en la primera línea.
- **🎨 Sección**: cambia el color y la etiqueta.
- **❌ Descartar**.

Cuando se publica, el bot te manda el **texto para X** listo para pegar en Buffer.

Comandos: `/estado` (qué hay pendiente) y `/ayuda`.

Consejo: escribe siempre el resumen con tus palabras usando **Editar** antes de publicar. El resumen que trae el RSS es corto y es del medio.

## Pasar a publicar de verdad

Cuando la semana de pruebas vaya bien: **Settings → Secrets and variables → Actions → Variables** → cambia `MODO_PRUEBA` a `0`.

## Renovar tokens (cada 60 días)

Los tokens de Instagram y Threads caducan a los 60 días. El bot te avisa a partir del día 50. Para renovarlos repite el paso 4 (Generar token) y actualiza en GitHub los secretos del token y de la fecha.

## Ajustes

Todo se cambia en `unbecario/config.py` (en GitHub, abre el archivo y pulsa el lápiz):

- `FUENTES`: añadir o quitar medios.
- `SECCIONES`: colores y palabras clave de cada sección.
- `BOE_PALABRAS`: qué apuntes del BOE te interesan.
- `MAX_AVISOS_POR_PASADA`: cuántas noticias te llegan como máximo cada 15 minutos.

## Si algo falla

- **No me llega nada a Telegram**: comprueba que pulsaste Iniciar en el bot y que `TELEGRAM_ADMIN` es tu número.
- **Una fuente no funciona**: el bot te avisa por Telegram. Lanza **Probar fuentes** y pásame el resultado.
- **Error en Actions**: pestaña Actions → pulsa la ejecución en rojo → copia el error y pásamelo.

## Cómo está hecho (por si te interesa)

| Archivo | Qué hace |
| --- | --- |
| `unbecario/fuentes.py` | Lee los RSS y el sumario del BOE |
| `unbecario/clasificar.py` | Decide la sección por palabras clave |
| `unbecario/tarjetas.py` | Dibuja la tarjeta de 1080×1350 |
| `unbecario/telegram.py` | Bot de aprobación y canal |
| `unbecario/redes.py` | Publica en Instagram y Threads; textos para cada red |
| `unbecario/pagina.py` | Página del enlace en la bio |
| `unbecario/ciclo.py` | Une todo en cada pasada |
| `.github/workflows/` | Programación cada 15 minutos |
| `tipografias/` | Anton e IBM Plex Mono (licencia libre OFL) |

Pruebas sin conexión: `python -m unittest discover tests`.
