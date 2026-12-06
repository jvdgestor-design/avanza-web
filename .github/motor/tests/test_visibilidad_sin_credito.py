"""Pruebas de «sin crédito» en el motor de visibilidad: sin reintentos, verde con aviso y una línea al día."""
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

spec = importlib.util.spec_from_file_location("visibilidad", Path(__file__).resolve().parents[1] / "visibilidad.py")
vis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vis)

CUERPO = ('{"type":"error","error":{"type":"invalid_request_error","message":"Your credit balance is too low to '
          'access the Anthropic API. Please go to Plans & Billing to upgrade or purchase credits."}}')
URGENTE = "# Cola de trabajo del motor\n\n## {hoy}\n\n(nada nuevo)\n"


def error_http(codigo, cuerpo):
    return urllib.error.HTTPError("https://api.anthropic.com/v1/messages", codigo, "x", {}, io.BytesIO(cuerpo.encode()))


def sin_credito(*a, **k):
    raise error_http(400, CUERPO)


class SinCredito(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.motor = os.path.join(self.tmp.name, "motor")
        self.carpeta = os.path.join(self.motor, "visibilidad")
        os.makedirs(self.carpeta)
        self.hoy = vis.ahora().strftime("%Y-%m-%d")
        with open(os.path.join(self.motor, "urgente.md"), "w", encoding="utf-8") as f:
            f.write(URGENTE.format(hoy=self.hoy))
        with open(os.path.join(self.motor, "web.json"), "w", encoding="utf-8") as f:
            json.dump({"avisos": {}, "cola": {self.hoy: []}, "piezas": {}}, f)
        self.consultas = os.path.join(self.tmp.name, "consultas.json")
        with open(self.consultas, "w", encoding="utf-8") as f:
            json.dump({"consultas": [{"id": "X07", "idioma": "es", "pregunta": "p"},
                                     {"id": "X08", "idioma": "en", "pregunta": "q"}]}, f)
        self.aviso = os.path.join(self.tmp.name, "aviso.txt")
        self.p_env = mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x", "AVANZA_AVISO_FICHERO": self.aviso})
        self.p_env.start()
        self.p_sleep = mock.patch.object(vis.time, "sleep")
        self.sleep = self.p_sleep.start()

    def tearDown(self):
        self.p_sleep.stop()
        self.p_env.stop()
        self.tmp.cleanup()

    def corre(self, tarea="auto"):
        argv = ["visibilidad.py", "--datos", self.carpeta, "--consultas", self.consultas, "--tarea", tarea]
        with mock.patch.object(sys, "argv", argv), mock.patch.object(vis, "vigila_gasto"):
            return vis.main()

    def urgente(self):
        return open(os.path.join(self.motor, "urgente.md"), encoding="utf-8").read()

    def estado(self):
        return json.load(open(os.path.join(self.carpeta, "estado.json"), encoding="utf-8"))

    def test_post_no_reintenta(self):
        e = vis.Estado(os.path.join(self.carpeta, "estado.json"))
        with mock.patch.object(vis.urllib.request, "urlopen", side_effect=sin_credito) as u:
            with self.assertRaises(vis.SinCredito):
                vis.Claude("x", e).pide("m", "s", "u")
        self.assertEqual(u.call_count, 1)
        self.sleep.assert_not_called()

    def test_otro_400_sigue_siendo_error(self):
        e = vis.Estado(os.path.join(self.carpeta, "estado.json"))
        with mock.patch.object(vis.urllib.request, "urlopen", side_effect=error_http(400, '{"error":"otro"}')):
            with self.assertRaises(RuntimeError) as cm:
                vis.Claude("x", e).pide("m", "s", "u")
        self.assertNotIsInstance(cm.exception, vis.SinSaldo)

    def test_main_verde_con_aviso_una_vez_al_dia(self):
        with mock.patch.object(vis.urllib.request, "urlopen", side_effect=sin_credito) as u:
            self.assertEqual(self.corre("radar"), 0)
            self.assertEqual(u.call_count, 1)          # la primera consulta para la ejecución entera
            self.assertEqual(self.corre("radar"), 0)
        st = self.estado()
        self.assertIn("desde", st["sin_credito"])
        self.assertEqual(st["sin_credito"]["aviso"], self.hoy)
        self.assertEqual(self.urgente().count(vis.AVISO_SIN_CREDITO), 1)
        cola = json.load(open(os.path.join(self.motor, "web.json"), encoding="utf-8"))["cola"][self.hoy]
        self.assertEqual(len(cola), 1)
        self.assertIn("SIN CRÉDITO", open(os.path.join(self.carpeta, "INDICE.md"), encoding="utf-8").read())
        partes = open(self.aviso, encoding="utf-8").read().split("\n")
        self.assertEqual(partes[0], self.hoy)
        self.assertTrue(partes[1].startswith(vis.AVISO_SIN_CREDITO))

    def test_convive_con_aviso_de_gasto(self):
        gasto = f"{vis.AVISO_PREFIJO}: prueba · {self.hoy}"
        vis.deja_aviso(self.carpeta, self.hoy, gasto)
        with mock.patch.object(vis.urllib.request, "urlopen", side_effect=sin_credito):
            self.assertEqual(self.corre("radar"), 0)
        self.assertEqual(self.urgente().count(vis.AVISO_PREFIJO), 1)
        self.assertEqual(self.urgente().count(vis.AVISO_SIN_CREDITO), 1)
        lineas = [l for l in open(self.aviso, encoding="utf-8").read().split("\n")[1:] if l]
        self.assertEqual(len(lineas), 2)
        # el paso «Aviso de gasto» del flujo reaplica las dos sobre la versión remota sin duplicarlas
        with mock.patch.object(sys, "argv", ["visibilidad.py", "--datos", self.carpeta, "--aplica-aviso", self.aviso]):
            self.assertEqual(vis.main(), 0)
        self.assertEqual(self.urgente().count(vis.AVISO_PREFIJO), 1)
        self.assertEqual(self.urgente().count(vis.AVISO_SIN_CREDITO), 1)

    def test_401_con_la_frase_no_es_sin_credito(self):
        # B1 del repaso del 02/12: solo un 400 invalid_request_error cuyo mensaje empieza por la frase es «sin crédito»
        e = vis.Estado(os.path.join(self.carpeta, "estado.json"))
        cuerpo = '{"type":"error","error":{"type":"authentication_error","message":"x: your credit balance is too low"}}'
        with mock.patch.object(vis.urllib.request, "urlopen", side_effect=error_http(401, cuerpo)):
            with self.assertRaises(RuntimeError) as cm:
                vis.Claude("x", e).pide("m", "s", "u")
        self.assertNotIsInstance(cm.exception, vis.SinSaldo)

    def test_fallo_previo_no_se_oculta(self):
        # B2: X07 falla por otro motivo y X08 por crédito, sin ninguna consulta buena: la ejecución sigue en rojo
        llamadas = []

        def respuesta(*a, **k):
            llamadas.append(1)
            if len(llamadas) == 1:
                raise error_http(400, '{"type":"error","error":{"type":"invalid_request_error","message":"web search disabled"}}')
            raise error_http(400, CUERPO)
        with mock.patch.object(vis.urllib.request, "urlopen", side_effect=respuesta):
            self.assertEqual(self.corre("radar"), 1)
        self.assertIn("sin_credito", self.estado())

    def test_aviso_se_reexporta_en_cada_ejecucion(self):
        # B3: si el aviso de la primera ejecución no llegó a la rama, la segunda del mismo día vuelve a exportarlo
        with mock.patch.object(vis.urllib.request, "urlopen", side_effect=sin_credito):
            self.assertEqual(self.corre("radar"), 0)
            os.remove(self.aviso)
            self.assertEqual(self.corre("radar"), 0)
        partes = open(self.aviso, encoding="utf-8").read().split("\n")
        self.assertTrue(partes[1].startswith(vis.AVISO_SIN_CREDITO))
        self.assertEqual(self.urgente().count(vis.AVISO_SIN_CREDITO), 1)

    def test_vuelve_el_credito_quita_la_marca(self):
        e = vis.Estado(os.path.join(self.carpeta, "estado.json"))
        e.d["sin_credito"] = {"desde": "2026-11-30 23:00"}
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = json.dumps(
            {"content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn", "usage": {}}).encode()
        with mock.patch.object(vis.urllib.request, "urlopen", return_value=resp):
            vis.Claude("x", e).pide("m", "s", "u")
        self.assertNotIn("sin_credito", e.d)


if __name__ == "__main__":
    unittest.main()
