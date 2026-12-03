"""Pruebas sin conexión: python -m unittest discover tests"""

import os
import tempfile
import time
import unittest
from unittest import mock

from unbecario import ciclo, clasificar, config, estado as est, fuentes, redes, tarjetas, telegram

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Medio</title>
<item><title>El Gobierno aprueba &lt;b&gt;los presupuestos&lt;/b&gt;</title>
<link>https://medio.es/a</link><description>&lt;p&gt;Texto del resumen.&lt;/p&gt;</description>
<pubDate>Wed, 02 Dec 2026 10:00:00 +0100</pubDate></item>
<item><title>Receta de croquetas</title><link>https://medio.es/b</link></item>
<item><title>Detenido un hombre tras un robo en Madrid</title><link>https://medio.es/c</link></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>INE</title>
<entry><title>Indice de Precios de Consumo. Noviembre 2026</title>
<link href="https://www.ine.es/prensa/ipc.pdf"/><updated>2026-12-02T09:00:00Z</updated>
<summary>Datos provisionales</summary></entry></feed>"""

BOE = {"data": {"sumario": {"diario": [{"seccion": [
    {"codigo": "1", "nombre": "I. Disposiciones generales", "departamento": [
        {"nombre": "MINISTERIO DE HACIENDA", "epigrafe": [
            {"nombre": "Impuestos", "item": [
                {"identificador": "BOE-A-2026-1", "titulo": "Real Decreto 1/2026 por el que se modifica el Impuesto sobre Sociedades.",
                 "url_html": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-1"}]}]},
        {"nombre": "MINISTERIO DE CULTURA", "item": {
            "identificador": "BOE-A-2026-2", "titulo": "Correccion de errores de una orden sobre museos.",
            "url_html": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-2"}}]},
    {"codigo": "5A", "nombre": "Anuncios", "departamento": []},
]}]}}}

FUENTE_MEDIO = {"nombre": "Medio", "tipo": "rss", "url": "x", "seccion": "politica", "solo_con_palabras": True}
FUENTE_INE = {"nombre": "INE", "tipo": "rss", "url": "x", "seccion": "datos", "solo_con_palabras": False,
              "forzar_seccion": True}
FUENTE_BOE = {"nombre": "BOE", "tipo": "boe", "url": "x", "seccion": "boe"}


class Lectura(unittest.TestCase):
    def test_rss(self):
        n = fuentes.parsear_rss(RSS, FUENTE_MEDIO)
        self.assertEqual(len(n), 3)
        self.assertEqual(n[0]["titulo"], "El Gobierno aprueba los presupuestos")
        self.assertEqual(n[0]["resumen"], "Texto del resumen.")
        self.assertIsNotNone(n[0]["fecha"])

    def test_atom(self):
        n = fuentes.parsear_rss(ATOM, FUENTE_INE)
        self.assertEqual(n[0]["enlace"], "https://www.ine.es/prensa/ipc.pdf")

    def test_boe(self):
        n = fuentes.parsear_boe(BOE)
        self.assertEqual(len(n), 2)
        self.assertEqual(n[0]["boe_id"], "BOE-A-2026-1")


class Clasificacion(unittest.TestCase):
    def test_medio(self):
        n = fuentes.parsear_rss(RSS, FUENTE_MEDIO)
        self.assertEqual(clasificar.clasificar(n[0], FUENTE_MEDIO), "politica")
        self.assertIsNone(clasificar.clasificar(n[1], FUENTE_MEDIO))
        self.assertEqual(clasificar.clasificar(n[2], FUENTE_MEDIO), "sucesos")

    def test_palabras_cortas(self):
        self.assertFalse(clasificar.contiene(fuentes.normalizar("Las apps de moda"), "pp"))
        self.assertTrue(clasificar.contiene(fuentes.normalizar("El PP pide elecciones"), "pp"))
        self.assertTrue(clasificar.contiene(fuentes.normalizar("Suben los impuestos"), "impuesto"))

    def test_boe(self):
        n = fuentes.parsear_boe(BOE)
        self.assertEqual(clasificar.clasificar(n[0], FUENTE_BOE), "boe")
        self.assertIsNone(clasificar.clasificar(n[1], FUENTE_BOE))

    def test_ine_siempre(self):
        n = fuentes.parsear_rss(ATOM, FUENTE_INE)
        self.assertEqual(clasificar.clasificar(n[0], FUENTE_INE), "datos")


class Textos(unittest.TestCase):
    n = {"id": "x", "titulo": "T" * 300, "descripcion": "D " * 400, "fuente": "COPE",
         "enlace": "https://cope.es/noticia", "seccion": "politica"}

    def test_limites(self):
        self.assertLessEqual(len(redes.texto_threads(self.n)), 500)
        self.assertLessEqual(len(redes.texto_canal(self.n)), 1024)
        self.assertLessEqual(len(redes.descripcion_instagram(self.n)), 2200)
        x = redes.texto_x(self.n)
        self.assertLessEqual(len(x) - len(self.n["enlace"]) + 23, 280)


class Tarjetas(unittest.TestCase):
    def test_todas_las_secciones(self):
        with tempfile.TemporaryDirectory() as d:
            for clave in config.SECCIONES:
                ruta = tarjetas.generar({"id": clave, "seccion": clave, "fuente": "Prueba",
                                         "titulo": "Un titular de prueba bastante largo para ver cómo se parte en varias líneas"},
                                        ruta=os.path.join(d, f"{clave}.jpg"))
                self.assertTrue(os.path.getsize(ruta) > 10000)


class FlujoCompleto(unittest.TestCase):
    """Simula Telegram: llega una noticia, la editas, cambias la sección, la apruebas y se publica."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ruta_estado = os.path.join(self.dir.name, "estado.json")
        self.enviados, self.mensajes, self.updates = [], [], []
        self.parches = [
            mock.patch.object(tarjetas, "CARPETA", self.dir.name),
            mock.patch.object(config, "TELEGRAM_ADMIN", "42"),
            mock.patch.object(config, "MODO_PRUEBA", True),
            mock.patch.object(config, "ANTIGUEDAD_MAX_HORAS", 10**6),
            mock.patch.object(config, "FUENTES", [dict(FUENTE_MEDIO, url="medio")]),
            mock.patch.object(fuentes, "leer", lambda f, hoy=None: fuentes.parsear_rss(RSS, f)),
            mock.patch.object(telegram, "enviar_aviso", self._aviso),
            mock.patch.object(telegram, "mensaje", self._mensaje),
            mock.patch.object(telegram, "actualizaciones", lambda desde: [u for u in self.updates if u["update_id"] >= desde]),
            mock.patch.object(telegram, "cambiar_pie", lambda *a, **k: None),
            mock.patch.object(telegram, "cambiar_botones", lambda *a, **k: None),
            mock.patch.object(telegram, "responder_boton", lambda *a, **k: None),
            mock.patch.object(est, "RUTA", self.ruta_estado),
        ]
        for p in self.parches:
            p.start()

    def tearDown(self):
        for p in self.parches:
            p.stop()
        self.dir.cleanup()

    def _aviso(self, n, ruta):
        self.assertTrue(os.path.exists(ruta))
        self.enviados.append((n["id"], n["seccion"], n["titulo"], os.path.basename(ruta)))
        return 100 + len(self.enviados)

    def _mensaje(self, texto, **k):
        self.mensajes.append(texto)
        return 900 + len(self.mensajes)

    def _boton(self, uid, data, msg_id):
        self.updates.append({"update_id": uid, "callback_query": {
            "id": str(uid), "data": data, "message": {"message_id": msg_id, "chat": {"id": 42}}}})

    def _pasada(self):
        e = est.cargar(self.ruta_estado)
        ciclo.procesar_botones(e)
        ciclo.buscar_noticias(e)
        ciclo.publicar_aprobadas(e)
        est.guardar(e, self.ruta_estado)
        return e

    def test_flujo(self):
        e = self._pasada()
        self.assertEqual(len(self.enviados), 2)          # la receta no interesa
        nid = self.enviados[0][0]
        self.assertEqual(e["noticias"][nid]["estado"], "pendiente")

        # Pulsas Editar y respondes con un texto nuevo.
        self._boton(1, f"edi:{nid}", 101)
        e = self._pasada()
        pedido = next(k for k, v in e["esperando_edicion"].items() if v == nid)
        self.updates.append({"update_id": 2, "message": {
            "chat": {"id": 42}, "text": "Titular nuevo\nResumen extenso escrito por mí.",
            "reply_to_message": {"message_id": int(pedido)}}})
        e = self._pasada()
        n = e["noticias"][nid]
        self.assertEqual(n["titulo"], "Titular nuevo")
        self.assertEqual(n["descripcion"], "Resumen extenso escrito por mí.")
        self.assertEqual(n["version"], 2)

        # Cambias la sección y apruebas.
        self._boton(3, f"set:{nid}:economia", n["mensaje"])
        self._boton(4, f"pub:{nid}", n["mensaje"])
        e = self._pasada()
        n = e["noticias"][nid]
        self.assertEqual(n["seccion"], "economia")
        self.assertEqual(n["estado"], "publicada")
        self.assertIn(nid, e["publicadas"])
        self.assertTrue(any(m.startswith("Para X") for m in self.mensajes))

        # Un mensaje de otra persona no hace nada.
        otro = self.enviados[1][0]
        self.updates.append({"update_id": 5, "callback_query": {
            "id": "5", "data": f"pub:{otro}", "message": {"message_id": 1, "chat": {"id": 7}}}})
        e = self._pasada()
        self.assertEqual(e["noticias"][otro]["estado"], "pendiente")

        # Y no se vuelve a avisar de lo ya visto.
        self.assertEqual(sum(1 for x in self.enviados if x[0] == otro), 1)


if __name__ == "__main__":
    unittest.main()
