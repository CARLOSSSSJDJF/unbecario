"""Peticiones HTTP sencillas, sin dependencias externas."""

import json
import mimetypes
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

AGENTE = "UnBecario/1.0 (+https://github.com)"
TIEMPO_MAX = 30


class ErrorRed(Exception):
    pass


def _abrir(peticion, intentos=2):
    ultimo = None
    for intento in range(intentos):
        try:
            with urllib.request.urlopen(peticion, timeout=TIEMPO_MAX) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            cuerpo = e.read()
            return e.code, cuerpo
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            ultimo = e
            time.sleep(2 * (intento + 1))
    raise ErrorRed(f"No se pudo conectar: {ultimo}")


def get(url, cabeceras=None, params=None):
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    cab = {"User-Agent": AGENTE}
    cab.update(cabeceras or {})
    return _abrir(urllib.request.Request(url, headers=cab))


def get_json(url, params=None, cabeceras=None):
    cab = {"Accept": "application/json"}
    cab.update(cabeceras or {})
    estado, cuerpo = get(url, cab, params)
    return estado, _json(cuerpo)


def post_form(url, datos):
    cuerpo = urllib.parse.urlencode(datos).encode()
    peticion = urllib.request.Request(
        url, data=cuerpo, method="POST",
        headers={"User-Agent": AGENTE, "Content-Type": "application/x-www-form-urlencoded"},
    )
    estado, resp = _abrir(peticion)
    return estado, _json(resp)


def post_json(url, datos):
    peticion = urllib.request.Request(
        url, data=json.dumps(datos).encode(), method="POST",
        headers={"User-Agent": AGENTE, "Content-Type": "application/json"},
    )
    estado, resp = _abrir(peticion)
    return estado, _json(resp)


def post_multipart(url, campos, archivos):
    """archivos: {nombre_campo: ruta_archivo}"""
    limite = uuid.uuid4().hex
    partes = []
    for clave, valor in campos.items():
        partes.append(
            f"--{limite}\r\nContent-Disposition: form-data; name=\"{clave}\"\r\n\r\n{valor}\r\n".encode()
        )
    for clave, ruta in archivos.items():
        tipo = mimetypes.guess_type(ruta)[0] or "application/octet-stream"
        nombre = ruta.rsplit("/", 1)[-1]
        with open(ruta, "rb") as f:
            contenido = f.read()
        partes.append(
            f"--{limite}\r\nContent-Disposition: form-data; name=\"{clave}\"; filename=\"{nombre}\"\r\n"
            f"Content-Type: {tipo}\r\n\r\n".encode() + contenido + b"\r\n"
        )
    partes.append(f"--{limite}--\r\n".encode())
    peticion = urllib.request.Request(
        url, data=b"".join(partes), method="POST",
        headers={"User-Agent": AGENTE, "Content-Type": f"multipart/form-data; boundary={limite}"},
    )
    estado, resp = _abrir(peticion)
    return estado, _json(resp)


def _json(cuerpo):
    try:
        return json.loads(cuerpo.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {"_texto": cuerpo[:500].decode("utf-8", "replace")}
