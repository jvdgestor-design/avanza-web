"""R3 en los trabajos que solo leen (revisión del motor y BOE): cada POST dentro de la plaza reservada antes; solo se
repite tras un rechazo seguro (429/529); un tiempo agotado o un 5xx dejan la plaza incierta y no se reintenta."""
import datetime
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import boe_revisor  # noqa: E402
import gasto  # noqa: E402
import revisor_motor  # noqa: E402


class Respuesta:
    def __init__(self, dato):
        self.dato = dato

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.dato).encode()


def ok(modelo="claude-opus-5-6"):
    return Respuesta({"model": modelo, "content": [{"type": "text", "text": "VEREDICTO: LIMPIO"}],
                      "stop_reason": "end_turn", "usage": {"input_tokens": 50_000, "output_tokens": 2000}})


def http(codigo):
    return urllib.error.HTTPError("https://api.anthropic.com/v1/messages", codigo, "x", {}, io.BytesIO(b"{}"))


class Revisores(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.salida = os.path.join(self.tmp.name, "gasto", "r.json")
        self.plaza = {"id": "revision-motor-1-1-reserva-1-abcd", "usd": 0, "dia": gasto.hoy_madrid().isoformat()}
        self.p_sleep = mock.patch("time.sleep")
        self.p_sleep.start()

    def tearDown(self):
        self.p_sleep.stop()
        self.tmp.cleanup()

    def resultado(self):
        with open(self.salida, encoding="utf-8") as f:
            return json.load(f)

    def casos(self, modulo, llamar):
        self.plaza["usd"] = modulo.cota_plaza()
        env = {"AVANZA_GASTO_PLAZA": json.dumps(self.plaza), "AVANZA_GASTO_SALIDA": self.salida}
        with mock.patch.dict(os.environ, env):
            # tiempo agotado: un POST, sin reintento, plaza incierta
            with mock.patch("urllib.request.urlopen", side_effect=TimeoutError()) as post:
                r, msg = llamar("k", "contenido")
            self.assertIsNone(r)
            self.assertEqual(post.call_count, 1)
            self.assertEqual(self.resultado()["estado"], "incierto")
            # 500: lo mismo
            with mock.patch("urllib.request.urlopen", side_effect=http(500)) as post:
                self.assertIsNone(llamar("k", "contenido")[0])
            self.assertEqual((post.call_count, self.resultado()["estado"]), (1, "incierto"))
            # 429 y luego bien: dos POST en la misma plaza (el primero no se procesó), usado con su usage
            with mock.patch("urllib.request.urlopen", side_effect=[http(429), ok()]) as post:
                self.assertIsNotNone(llamar("k", "contenido")[0])
            self.assertEqual(post.call_count, 2)
            res = self.resultado()
            self.assertEqual((res["estado"], res["uso"]["input_tokens"]), ("usado", 50_000))
            # 400: no usado
            with mock.patch("urllib.request.urlopen", side_effect=http(400)) as post:
                self.assertIsNone(llamar("k", "contenido")[0])
            self.assertEqual((post.call_count, self.resultado()["estado"]), (1, "no-usado"))
            # contenido que no cabe en la plaza: no se llama
            with mock.patch("urllib.request.urlopen") as post:
                self.assertIsNone(llamar("k", "x" * 2_000_000)[0])
            post.assert_not_called()
            self.assertEqual(self.resultado()["estado"], "no-usado")
        # sin plaza: no se llama
        with mock.patch.dict(os.environ, {"AVANZA_GASTO_PLAZA": "", "AVANZA_GASTO_SALIDA": ""}), \
                mock.patch("urllib.request.urlopen") as post:
            r, msg = llamar("k", "contenido")
        self.assertIsNone(r)
        self.assertIn("sin presupuesto", msg)
        post.assert_not_called()

    def test_revisor_motor(self):
        self.casos(revisor_motor, lambda clave, c: revisor_motor.llamar(clave, c))

    def test_boe(self):
        def llama(clave, c):
            datos, msg = boe_revisor.llama(clave, c)
            return datos, msg
        self.casos(boe_revisor, llama)

    def cruce(self, llamar, modulo, codigo, dia, siguiente):
        """Rechazo seguro, espera que cruza la medianoche de Madrid: no hay segundo POST y la plaza queda sin usar."""
        self.plaza.update(usd=modulo.cota_plaza(), dia=dia)
        env = {"AVANZA_GASTO_PLAZA": json.dumps(self.plaza), "AVANZA_GASTO_SALIDA": self.salida}
        reloj = {"hoy": datetime.date.fromisoformat(dia)}

        def duerme(_):
            reloj["hoy"] = datetime.date.fromisoformat(siguiente)
        with mock.patch.dict(os.environ, env), mock.patch("time.sleep", side_effect=duerme), \
                mock.patch.object(gasto, "hoy_madrid", side_effect=lambda: reloj["hoy"]), \
                mock.patch("urllib.request.urlopen", side_effect=[http(codigo), ok()]) as post:
            r, msg = llamar("k", "contenido")
        self.assertIsNone(r)
        self.assertIn("sin presupuesto", msg)
        self.assertEqual((post.call_count, self.resultado()["estado"]), (1, "no-usado"))

    def test_el_reintento_no_cruza_de_dia(self):
        for modulo, llamar in ((revisor_motor, revisor_motor.llamar), (boe_revisor, boe_revisor.llama)):
            for codigo in (429, 529):
                for dia, siguiente in (("2026-12-14", "2026-12-15"), ("2027-01-11", "2027-01-12")):
                    with self.subTest(modulo=modulo.__name__, codigo=codigo, dia=dia):
                        self.cruce(llamar, modulo, codigo, dia, siguiente)

    def test_el_boe_va_con_opus_5_6_y_tiene_precio(self):
        self.assertEqual(boe_revisor.MODELO, "claude-opus-5-6")   # Jose, 27/12/2026
        self.assertIn(boe_revisor.MODELO, gasto.PRECIOS)
        self.assertIn(boe_revisor.MODELO, gasto.CONTEXTO)

    def test_plazas_caben_en_el_dia(self):
        self.assertLess(revisor_motor.cota_plaza(), gasto.TOPE_DIA)
        self.assertGreaterEqual(int(gasto.TOPE_DIA // boe_revisor.cota_plaza()), 3)   # tres normas en paralelo


if __name__ == "__main__":
    unittest.main()
