"""Pruebas de gasto.py: precios oficiales, ventanas de día y de mes, topes, contador en git y en carpeta, registro."""
from datetime import date
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gasto  # noqa: E402


class Precios(unittest.TestCase):
    def test_tabla_oficial(self):
        # platform.claude.com/docs/en/about-claude/pricing, leída el 14/12/2026
        self.assertEqual(gasto.PRECIOS["claude-opus-5-5"], (4, 5, 8, 0.20, 20))
        self.assertEqual(gasto.PRECIOS["claude-sonnet-5-5"], (2, 2.5, 4, 0.10, 10))
        self.assertEqual(gasto.PRECIOS["claude-haiku-5-5"], (0.10, 0.125, 0.20, 0.01, 0.50))
        self.assertEqual(gasto.PRECIOS_LARGO["claude-haiku-5-5"], (0.50, 0.625, 1, 0.05, 2.50))
        self.assertAlmostEqual(gasto.USD_BUSQUEDA, 0.01)
        self.assertFalse(any("fable" in m or "mythos" in m for m in gasto.PRECIOS))

    def test_coste(self):
        uso = {"input_tokens": 1_000_000, "output_tokens": 100_000}
        self.assertAlmostEqual(gasto.coste("claude-opus-5-5", uso), 4 + 2)
        uso = {"input_tokens": 10_000, "output_tokens": 0, "cache_creation_input_tokens": 3000,
               "cache_creation": {"ephemeral_1h_input_tokens": 1000, "ephemeral_5m_input_tokens": 2000},
               "cache_read_input_tokens": 50_000, "server_tool_use": {"web_search_requests": 3}}
        self.assertAlmostEqual(gasto.coste("claude-sonnet-5-5", uso),
                               (10_000 * 2 + 2000 * 2.5 + 1000 * 4 + 50_000 * 0.10) / 1e6 + 0.03)

    def test_haiku_largo_cuenta_la_cache(self):
        corto = {"input_tokens": 100_000, "output_tokens": 1000}
        largo = {"input_tokens": 60_000, "cache_read_input_tokens": 40_001, "output_tokens": 1000}
        self.assertAlmostEqual(gasto.coste("claude-haiku-5-5", corto), (100_000 * 0.10 + 1000 * 0.50) / 1e6)
        self.assertAlmostEqual(gasto.coste("claude-haiku-5-5", largo), (60_000 * 0.50 + 40_001 * 0.05 + 1000 * 2.50) / 1e6)

    def test_modelo_desconocido_no(self):
        for m in ("claude-fable-5-2", "claude-opus-5-5-20260401", ""):
            with self.assertRaises(ValueError):
                gasto.coste(m, {"input_tokens": 1})
            with self.assertRaises(ValueError):
                gasto.reserva(m, 10, 10)

    def test_reserva_por_lo_alto(self):
        r = gasto.reserva("claude-opus-5-5", 300_000, 16_000)
        self.assertAlmostEqual(r, ((100_001) * 4 + 16_000 * 20) / 1e6)
        self.assertGreater(gasto.reserva("claude-haiku-5-5", 100, 8000, busquedas=4), 0.04)

    def test_respuesta_con_modelo_sin_precio_se_cuenta_a_opus(self):
        p = gasto.Presupuesto("visibilidad", 0, 0)
        p.suma("claude-raro", {"input_tokens": 1_000_000}, "revision")
        self.assertAlmostEqual(p.propio, 4)


class Ventanas(unittest.TestCase):
    def test_inicio_mes(self):
        self.assertEqual(gasto.inicio_mes(date(2026, 12, 14)), date(2026, 12, 12))
        self.assertEqual(gasto.inicio_mes(date(2026, 12, 12)), date(2026, 12, 12))
        self.assertEqual(gasto.inicio_mes(date(2026, 12, 11)), date(2026, 11, 12))
        self.assertEqual(gasto.inicio_mes(date(2027, 1, 3)), date(2026, 12, 12))

    def test_suma_por_dia_y_mes(self):
        f = lambda usd: json.dumps({"usd": usd})  # noqa: E731
        dia, mes = gasto.Presupuesto._suma([("2026-12-11", f(50)), ("2026-12-12", f(2)), ("2026-12-14", f(1.5)),
                                            ("2026-12-14", f(0.25)), ("2026-12-14", "{roto"),
                                            ("2026-12-14", f(-9)), ("2026-12-15", f(9))], date(2026, 12, 14))
        self.assertAlmostEqual(dia, 1.75)
        self.assertAlmostEqual(mes, 3.75)


class Topes(unittest.TestCase):
    def test_cifras(self):
        self.assertEqual((gasto.TOPE_DIA, gasto.AVISO_DIA, gasto.TOPE_MES, gasto.DIA_CREDITO), (6.0, 0.8, 185.0, 12))

    def test_comprueba(self):
        p = gasto.Presupuesto("visibilidad", 4.7, 10)
        p.comprueba("redaccion", 0.01)
        p.propio = 0.1
        with self.assertRaises(gasto.SinPresupuesto) as cm:
            p.comprueba("mecanica", 0.01)
        self.assertEqual(cm.exception.tipo, "solo-revision")
        p.comprueba("revision", 1.19)
        with self.assertRaises(gasto.SinPresupuesto) as cm:
            p.comprueba("revision", 1.21)
        self.assertEqual(cm.exception.tipo, "dia")
        p = gasto.Presupuesto("boe-revision", 0, 184.5)
        with self.assertRaises(gasto.SinPresupuesto) as cm:
            p.comprueba("revision", 0.6)
        self.assertEqual(cm.exception.tipo, "mes")
        with self.assertRaises(ValueError):
            p.comprueba("otra", 0)

    def test_cuantas(self):
        self.assertEqual(gasto.Presupuesto("boe-revision", 0, 0).cuantas("revision", 1.0), 6)
        self.assertEqual(gasto.Presupuesto("boe-revision", 4.5, 0).cuantas("revision", 1.0), 1)
        self.assertEqual(gasto.Presupuesto("boe-revision", 0, 183.5).cuantas("revision", 1.0), 1)
        self.assertEqual(gasto.Presupuesto("visibilidad", 4.0, 0).cuantas("redaccion", 0.5), 2)

    def test_flujo_desconocido(self):
        with self.assertRaises(ValueError):
            gasto.Presupuesto("otro", 0, 0)


class Contador(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.g = lambda *a: subprocess.run(["git", "-C", self.d, "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                           check=True, capture_output=True, text=True).stdout.strip()
        self.g("init", "-q")
        self.hoy = date(2026, 12, 14)
        for dia, nombre, usd in (("2026-12-14", "visibilidad-1-1-visibilidad.json", 1.25),
                                 ("2026-12-14", "boe-revision-2-1-revisa-LIVA.json", 0.5),
                                 ("2026-12-13", "revision-motor-3-1-revision.json", 2.0),
                                 ("2026-11-30", "visibilidad-4-1-visibilidad.json", 99.0)):
            os.makedirs(os.path.join(self.d, "motor", "gasto", dia), exist_ok=True)
            with open(os.path.join(self.d, "motor", "gasto", dia, nombre), "w") as f:
                json.dump({"usd": usd}, f)
        with open(os.path.join(self.d, "motor", "gasto", "LEEME.md"), "w") as f:
            f.write("no cuenta")
        self.g("add", "-A")
        self.g("commit", "-qm", "gasto")

    def tearDown(self):
        self.tmp.cleanup()

    def test_git_y_carpeta_igual(self):
        a = gasto.Presupuesto.desde_git("revision-motor", self.d, "HEAD", hoy=self.hoy)
        b = gasto.Presupuesto.desde_carpeta("revision-motor", os.path.join(self.d, "motor", "gasto"), hoy=self.hoy)
        for p in (a, b):
            self.assertAlmostEqual(p.dia(), 1.75)
            self.assertAlmostEqual(p.mes(), 3.75)

    def test_sin_carpeta_es_cero(self):
        with tempfile.TemporaryDirectory() as vacio:
            p = gasto.Presupuesto.desde_carpeta("visibilidad", os.path.join(vacio, "motor", "gasto"))
        self.assertEqual((p.dia(), p.mes()), (0, 0))

    def test_desde_entorno(self):
        with mock.patch.dict(os.environ, {"AVANZA_GASTO_REPO": self.d, "AVANZA_GASTO_REF": "HEAD"}):
            self.assertGreaterEqual(gasto.Presupuesto.desde_entorno("boe-revision").mes(), 0)
        with mock.patch.dict(os.environ, {"AVANZA_GASTO_REPO": self.d, "AVANZA_GASTO_REF": "no-existe"}), \
                self.assertRaises(gasto.SinPresupuesto):
            gasto.Presupuesto.desde_entorno("boe-revision")
        with mock.patch.dict(os.environ, {"AVANZA_GASTO_REPO": "", "AVANZA_GASTO_REF": ""}), \
                self.assertRaises(gasto.SinPresupuesto):
            gasto.Presupuesto.desde_entorno("boe-revision")


class Registro(unittest.TestCase):
    def test_salida_y_apunta(self):
        with tempfile.TemporaryDirectory() as d:
            salida = os.path.join(d, "s", "gasto.json")
            env = {"AVANZA_GASTO_SALIDA": salida, "GITHUB_RUN_ID": "99", "GITHUB_RUN_ATTEMPT": "2",
                   "GITHUB_JOB": "revisa"}
            with mock.patch.dict(os.environ, env):
                p = gasto.Presupuesto("boe-revision", 0, 0, hoy=date(2026, 12, 14))
                self.assertEqual(p.guarda_salida(), "")      # sin llamadas no se deja nada
                p.suma("claude-opus-5-5", {"input_tokens": 100_000, "output_tokens": 5000}, "revision")
                self.assertEqual(p.guarda_salida("-LIVA"), salida)
            datos = os.path.join(d, "datos")
            self.assertEqual(gasto.main(["apunta", "--datos", datos, "--fichero", salida]), 0)
            ruta = os.path.join(datos, "motor", "gasto", "2026-12-14", "boe-revision-99-2-revisa-LIVA.json")
            self.assertAlmostEqual(json.load(open(ruta))["usd"], 0.5)
            self.assertEqual(gasto.main(["apunta", "--datos", datos, "--fichero", salida]), 1)   # no sobrescribe

    def test_valida(self):
        bueno = {"flujo": "revision-motor", "dia": "2026-12-14", "usd": 0.4, "ejecucion": "1", "intento": "1",
                 "trabajo": "revision"}
        self.assertEqual(gasto.valida(bueno), "revision-motor-1-1-revision.json")
        for cambio in ({"flujo": "otro"}, {"dia": "14/12/2026"}, {"dia": "2026-02-30"}, {"usd": -1}, {"usd": 1000},
                       {"usd": "1"}, {"trabajo": "../../x"}, {"ejecucion": "1/2"}):
            with self.assertRaises(ValueError, msg=cambio):
                gasto.valida(dict(bueno, **cambio))


if __name__ == "__main__":
    unittest.main()
