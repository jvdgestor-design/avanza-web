"""Pruebas de gasto.py: precios oficiales, cota de peor caso (R2), ventanas, topes, contador estricto (R4), reserva
atómica entre procesos (R1), cierre de cada plaza (R3) y órdenes del flujo. Sin GitHub ni API: un origin git local."""
from datetime import date
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gasto  # noqa: E402
from libro_prueba import Origen  # noqa: E402

HOY = date(2026, 12, 14)


class Precios(unittest.TestCase):
    def test_los_revisores_y_la_mejora_van_con_opus_5_6(self):
        # Jose, 27/12/2026: Opus 5.6 por defecto en todo
        import boe_revisor, mejora, revisor_motor  # noqa: E401
        for modelo in (boe_revisor.MODELO, mejora.ESCRIBE, revisor_motor.MODELO):
            self.assertEqual(modelo, "claude-opus-5-6")

    def test_tabla_oficial(self):
        # platform.claude.com/docs/en/about-claude/pricing, leída el 27/12/2026
        self.assertEqual(gasto.PRECIOS["claude-opus-5-6"], (4, 5, 8, 0.20, 20))
        self.assertEqual(gasto.PRECIOS["claude-opus-5-5"], (4, 5, 8, 0.20, 20))
        self.assertEqual(gasto.PRECIOS["claude-sonnet-5-5"], (2, 2.5, 4, 0.10, 10))
        self.assertEqual(gasto.PRECIOS["claude-haiku-5-5"], (0.10, 0.125, 0.20, 0.01, 0.50))
        self.assertEqual(gasto.PRECIOS_LARGO["claude-haiku-5-5"], (0.50, 0.625, 1, 0.05, 2.50))
        self.assertAlmostEqual(gasto.USD_BUSQUEDA, 0.01)
        self.assertFalse(any("fable" in m or "mythos" in m for m in gasto.PRECIOS))
        self.assertEqual(set(gasto.CONTEXTO), set(gasto.PRECIOS))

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

    def test_modelo_desconocido(self):
        for m in ("claude-fable-5-2", "claude-opus-5-5-20260401", ""):
            with self.assertRaises(ValueError):
                gasto.coste(m, {"input_tokens": 1})
            with self.assertRaises(ValueError):
                gasto.cota(m, {"max_tokens": 10, "messages": []})
        usd, nombre = gasto.coste_seguro("claude-raro", {"input_tokens": 1_000_000})
        self.assertAlmostEqual(usd, 4)          # al precio más caro de la tabla
        self.assertIn("claude-raro", nombre)


def cuerpo(modelo="claude-opus-5-5", usuario="hola", sistema="s", max_tokens=1000, tools=None):
    c = {"model": modelo, "max_tokens": max_tokens, "system": sistema,
         "messages": [{"role": "user", "content": usuario}]}
    if tools is not None:
        c["tools"] = tools
    return c


class Cota(unittest.TestCase):
    """R2: cota de peor caso, no estimación."""

    def test_sin_herramientas(self):
        c = cuerpo(usuario="x" * 300_000, max_tokens=16_000)
        entrada = gasto.bytes_texto(c) + gasto.MARGEN_ENTRADA
        self.assertGreater(entrada, 300_000)                     # nunca menos tokens que bytes del texto
        self.assertAlmostEqual(gasto.cota("claude-opus-5-5", c), (entrada * 4 + 16_000 * 20) / 1e6)

    def test_multibyte_cuenta_bytes_no_caracteres(self):
        a = gasto.cota("claude-opus-5-5", cuerpo(usuario="a" * 10_000))
        b = gasto.cota("claude-opus-5-5", cuerpo(usuario="€" * 10_000))     # 3 bytes por carácter
        self.assertAlmostEqual(b - a, 20_000 * 4 / 1e6)

    def test_herramientas_cuentan_en_el_cuerpo(self):
        sin = gasto.cota("claude-sonnet-5-5", cuerpo("claude-sonnet-5-5"))
        con = gasto.cota("claude-sonnet-5-5", cuerpo("claude-sonnet-5-5", tools=[
            {"name": "f", "description": "d" * 5000, "input_schema": {"type": "object"}}]))
        self.assertGreater(con - sin, 5000 * 2 / 1e6)

    def test_busqueda_web_acotada_por_el_contexto(self):
        c = cuerpo("claude-haiku-5-5", max_tokens=8000,
                   tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 4}])
        entrada = gasto.bytes_texto(c) + gasto.MARGEN_ENTRADA + 4 * gasto.CONTEXTO["claude-haiku-5-5"]
        # tramo largo de Haiku (más de 100.000 tokens), 5 muestreos de salida, 4 búsquedas
        self.assertAlmostEqual(gasto.cota("claude-haiku-5-5", c), (entrada * 0.50 + 5 * 8000 * 2.50) / 1e6 + 0.04)

    def test_sin_cota_no_se_llama(self):
        for tools in ([{"type": "web_search_20250305", "name": "web_search"}],
                      [{"type": "web_search_20250305", "name": "web_search", "max_uses": 99}],
                      [{"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 1}],
                      [{"type": "code_execution_20260521", "name": "code_execution"}]):
            with self.assertRaises(ValueError, msg=tools):
                gasto.cota("claude-haiku-5-5", cuerpo("claude-haiku-5-5", tools=tools))
        with self.assertRaises(ValueError):
            gasto.cota("claude-opus-5-5", {"model": "claude-opus-5-5", "messages": []})   # sin max_tokens
        with self.assertRaises(ValueError):
            gasto.cota("claude-opus-5-5", cuerpo("claude-haiku-5-5"))                       # otro modelo

    def test_cache_como_clave_no_como_texto(self):
        texto = cuerpo(usuario="hablo de cache_control en un diff")
        self.assertAlmostEqual(gasto.cota("claude-opus-5-5", texto),
                               ((gasto.bytes_texto(texto) + gasto.MARGEN_ENTRADA) * 4 + 1000 * 20) / 1e6)
        c = cuerpo()
        c["messages"][0]["content"] = [{"type": "text", "text": "hablo de cache_control en un diff",
                                        "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
        self.assertAlmostEqual(gasto.cota("claude-opus-5-5", c),     # al precio de escritura de 1 h
                               ((gasto.bytes_texto(c) + gasto.MARGEN_ENTRADA) * 8 + 1000 * 20) / 1e6)

    def test_cuerpo_maximo_cubre_cualquier_contenido_de_esos_bytes(self):
        tope = 50_000
        maximo = gasto.cota("claude-opus-5-5", gasto.cuerpo_maximo("claude-opus-5-5", "ENCARGO", tope, 16_000))
        for relleno in ('"\\\n\t' * 20_000, "ñ€😀" * 10_000, "\x00\x01" * 30_000):
            texto, _ = gasto.recorta_bytes(relleno, tope, "\n[RECORTADO]")
            self.assertLessEqual(len(texto.encode()), tope)
            c = {"model": "claude-opus-5-5", "max_tokens": 16_000, "system": "ENCARGO",
                 "messages": [{"role": "user", "content": texto}]}
            self.assertLessEqual(gasto.cota("claude-opus-5-5", c), maximo + 1e-12)

    def test_recorta_bytes(self):
        self.assertEqual(gasto.recorta_bytes("abc", 10, "!"), ("abc", False))
        t, r = gasto.recorta_bytes("ñ" * 10, 9, "!")
        self.assertTrue(r)
        self.assertLessEqual(len(t.encode()), 9)
        self.assertTrue(t.endswith("!"))


class Ventanas(unittest.TestCase):
    def test_inicio_mes(self):
        self.assertEqual(gasto.inicio_mes(date(2026, 12, 14)), date(2026, 12, 12))
        self.assertEqual(gasto.inicio_mes(date(2026, 12, 12)), date(2026, 12, 12))
        self.assertEqual(gasto.inicio_mes(date(2026, 12, 11)), date(2026, 11, 12))
        self.assertEqual(gasto.inicio_mes(date(2027, 1, 3)), date(2026, 12, 12))

    def test_registros_y_reservas(self):
        f = lambda usd: json.dumps({"usd": usd})  # noqa: E731
        r = lambda usd, dia, estado="abierta": json.dumps({"usd": usd, "dia": dia, "estado": estado})  # noqa: E731
        dia, mes, vivas = gasto.totales([
            ("2026-12-11/a.json", f(50)), ("2026-12-12/b.json", f(2)), ("2026-12-14/c.json", f(1.5)),
            ("2026-12-14/d.json", f(0.25)), ("2026-12-15/e.json", f(9)), ("LEEME.md", "no cuenta"),
            ("2026-12-14/notas.txt", "{roto"), ("otra/x.json", "{roto"),
            ("reservas/r1.json", r(1.0, "2026-12-14")), ("reservas/r2.json", r(0.5, "2026-12-13", "incierta")),
        ], HOY)
        self.assertAlmostEqual(dia, 1.75 + 1.0)
        self.assertAlmostEqual(mes, 2 + 1.75 + 1.0 + 0.5)
        self.assertEqual(vivas, 2)

    def test_R4_un_fichero_roto_bloquea(self):
        # el repaso: «un registro {roto devuelve cero en la reproducción». Ahora bloquea.
        for ruta, contenido in (("2026-12-14/a.json", "{roto"), ("2026-12-14/a.json", json.dumps({"usd": -9})),
                                ("2026-12-14/a.json", json.dumps({"usd": "1"})), ("2026-12-14/a.json", "[]"),
                                ("2026-12-14/a.json", json.dumps({"usd": True})),
                                ("2026-12-14/a.json", json.dumps({"usd": 1000})),
                                ("reservas/r.json", json.dumps({"usd": 1, "dia": "14/12/2026", "estado": "abierta"})),
                                ("reservas/r.json", json.dumps({"usd": 1, "dia": "2026-12-14", "estado": "rara"}))):
            with self.assertRaises(gasto.ContadorRoto, msg=contenido):
                gasto.totales([(ruta, contenido)], HOY)


class Topes(unittest.TestCase):
    def test_cifras(self):
        self.assertEqual((gasto.TOPE_DIA, gasto.AVISO_DIA, gasto.TOPE_MES, gasto.DIA_CREDITO), (6.0, 0.8, 185.0, 12))

    def test_comprueba(self):
        gasto.comprueba(4.7, 10, "redaccion", 0.01, HOY)
        with self.assertRaises(gasto.SinPresupuesto) as cm:
            gasto.comprueba(4.8, 10, "mecanica", 0.01, HOY)
        self.assertEqual(cm.exception.tipo, "solo-revision")
        gasto.comprueba(4.8, 10, "revision", 1.2, HOY)
        with self.assertRaises(gasto.SinPresupuesto) as cm:
            gasto.comprueba(4.8, 10, "revision", 1.21, HOY)
        self.assertEqual(cm.exception.tipo, "dia")
        with self.assertRaises(gasto.SinPresupuesto) as cm:
            gasto.comprueba(0, 184.5, "revision", 0.6, HOY)
        self.assertEqual(cm.exception.tipo, "mes")
        with self.assertRaises(ValueError):
            gasto.comprueba(0, 0, "otra", 0, HOY)

    def test_refuerzo_de_fin_de_credito(self):
        dentro, fuera = (date(2026, 12, 27), date(2027, 1, 11)), (date(2026, 12, 26), date(2027, 1, 12))
        self.assertEqual([gasto.tope_dia(d) for d in dentro + fuera], [10.0, 10.0, 6.0, 6.0])
        for d in dentro:
            gasto.comprueba(7.99, 20, "redaccion", 2.01, d)
            with self.assertRaises(gasto.SinPresupuesto) as cm:
                gasto.comprueba(8.0, 20, "redaccion", 0.01, d)
            self.assertEqual(cm.exception.tipo, "solo-revision")
            gasto.comprueba(8.0, 20, "revision", 2.0, d)
            with self.assertRaises(gasto.SinPresupuesto) as cm:
                gasto.comprueba(8.0, 20, "revision", 2.01, d)
            self.assertEqual(cm.exception.tipo, "dia")
            with self.assertRaises(gasto.SinPresupuesto) as cm:   # el tope del periodo no se mueve
                gasto.comprueba(0, 184.5, "revision", 0.6, d)
            self.assertEqual(cm.exception.tipo, "mes")
            self.assertIn("de 10.00 US$", gasto.resumen_de(1, 20, d))
        for d in fuera:
            with self.assertRaises(gasto.SinPresupuesto):
                gasto.comprueba(4.8, 20, "redaccion", 0.01, d)
            with self.assertRaises(gasto.SinPresupuesto):
                gasto.comprueba(0, 20, "revision", 6.01, d)


class Libro(unittest.TestCase):
    """R1 y R3 sobre un origin local: reserva atómica, cierre, incierta, fallo al guardar."""

    def setUp(self):
        self.o = Origen({"2026-12-14/visibilidad-1-1-visibilidad.json": 5.50,
                         "2026-12-12/boe-revision-2-1-revisa.json": 89.5,
                         "2026-12-13/boe-revision-3-1-revisa.json": 89.5})
        self.hoy = HOY

    def tearDown(self):
        self.o.cierra()

    def libro(self, flujo="visibilidad"):
        return gasto.Libro(self.o.clon(), flujo, espera=None, hoy=lambda: self.hoy)

    def test_R1_dos_procesos_no_pasan_del_tope(self):
        # El repaso: con 5,50 del día y 184,50 del periodo, dos procesos admitían 0,40 cada uno (6,30 y 185,30).
        a, b = self.libro("boe-revision"), self.libro("revision-motor")
        plazas_b = []
        a.antes_de_empujar = lambda: (setattr(a, "antes_de_empujar", None), plazas_b.extend(b.reserva("revision", 0.40)))
        with self.assertRaises(gasto.SinPresupuesto) as cm:
            a.reserva("revision", 0.40)
        self.assertIn(cm.exception.tipo, ("dia", "mes"))   # los dos se pasarían: 6,30 y 185,30
        self.assertEqual(len(plazas_b), 1)
        dia, mes, vivas = gasto.totales(list(self.o.ficheros().items()), HOY)
        self.assertAlmostEqual(dia, 5.90)
        self.assertAlmostEqual(mes, 184.90)
        self.assertEqual(vivas, 1)
        self.assertLessEqual(dia, gasto.TOPE_DIA)
        self.assertLessEqual(mes, gasto.TOPE_MES)

    def test_R1_choque_sin_tope_reintenta_y_entra(self):
        a, b = self.libro(), self.libro("boe-revision")
        a.antes_de_empujar = lambda: (setattr(a, "antes_de_empujar", None), b.reserva("revision", 0.10))
        (p,) = a.reserva("revision", 0.10)
        self.assertIn(f"reservas/{p['id']}.json", self.o.ficheros())
        dia, _, vivas = gasto.totales(list(self.o.ficheros().items()), HOY)
        self.assertAlmostEqual(dia, 5.70)
        self.assertEqual(vivas, 2)

    def test_fecha_de_cada_reserva(self):
        lib = self.libro()
        with self.assertRaises(gasto.SinPresupuesto):
            lib.reserva("redaccion", 0.10)       # 5,50 hoy: pasado el 80 %, solo revisión
        (p,) = lib.reserva("revision", 0.10)
        self.assertEqual(p["dia"], "2026-12-14")
        self.hoy = date(2026, 12, 15)            # el proceso sigue vivo al cambiar el día de Madrid
        (q,) = lib.reserva("redaccion", 0.10)    # día nuevo: vuelve a caber la redacción
        self.assertEqual(q["dia"], "2026-12-15")
        self.assertAlmostEqual(lib.dia(), 0.10)  # el día nuevo empieza de cero (más su propia reserva)

    def test_varias_plazas_hasta_el_tope(self):
        o = Origen({})
        try:
            lib = gasto.Libro(o.clon(), "boe-revision", espera=None, hoy=lambda: HOY)
            plazas = lib.reserva("revision", 1.56, n=14)
            self.assertEqual(len(plazas), 3)     # 3 × 1,56 = 4,68; la cuarta pasaría de 6
            self.assertEqual(len({p["id"] for p in plazas}), 3)
        finally:
            o.cierra()

    def test_cierre_usado_no_usado_incierto(self):
        lib = self.libro()
        p1, p2, p3 = lib.reserva("revision", 0.1, n=3)
        uso = {"input_tokens": 1000, "output_tokens": 500}
        lib.cierra([(p1, "usado", "claude-sonnet-5-5", uso, ""), (p2, "no-usado", None, None, "429"),
                    (p3, "incierto", None, None, "TimeoutError")])
        f = self.o.ficheros()
        self.assertNotIn(f"reservas/{p1['id']}.json", f)
        self.assertNotIn(f"reservas/{p2['id']}.json", f)
        viva = json.loads(f[f"reservas/{p3['id']}.json"])
        self.assertEqual((viva["estado"], viva["usd"]), ("incierta", 0.1))
        reg = json.loads(f[f"2026-12-14/{p1['id']}.json"])
        self.assertAlmostEqual(reg["usd"], (1000 * 2 + 500 * 10) / 1e6)
        dia, _, vivas = gasto.totales(list(f.items()), HOY)
        self.assertAlmostEqual(dia, 5.50 + reg["usd"] + 0.1)   # la incierta cuenta entera
        self.assertEqual(vivas, 1)
        self.assertAlmostEqual(lib.propio, reg["usd"])
        # cerrar dos veces no duplica nada
        lib.cierra([(p1, "usado", "claude-sonnet-5-5", uso, "")])
        self.assertEqual(self.o.ficheros(), f)

    def test_un_consumo_que_no_se_conoce_no_libera_dinero(self):
        """Repaso de ChatGPT del 281 (22/12/2026): una respuesta sin contadores se cerraba como gasto 0."""
        malos = [{}, None, {"input_tokens": 1000}, {"output_tokens": 5}, {"input_tokens": -1000, "output_tokens": 0},
                 {"input_tokens": 1000, "output_tokens": 100, "cache_creation": {"ephemeral_5m_input_tokens": 100000}},
                 {"input_tokens": 10, "output_tokens": 5, "server_tool_use": {"web_search_requests": -1}},
                 {"input_tokens": 10, "output_tokens": 5, "server_tool_use": {"web_search_requests": 0.5}},
                 {"input_tokens": 10, "output_tokens": True}, {"input_tokens": 10, "output_tokens": 5, "cache_creation": {"x": -1}},
                 {"input_tokens": 10, "output_tokens": 5, "cache_creation": 7}]
        for uso in malos:
            self.assertFalse(gasto.uso_valido(uso), uso)
        for uso in ({"input_tokens": 10, "output_tokens": 0, "cache_read_input_tokens": None, "server_tool_use": {
                        "web_search_requests": 1}},
                    {"input_tokens": 9, "output_tokens": 9, "cache_creation": None, "server_tool_use": None},
                    {"input_tokens": 9, "output_tokens": 9, "cache_creation_input_tokens": 30, "cache_read_input_tokens": 2,
                     "cache_creation": {"ephemeral_5m_input_tokens": 10, "ephemeral_1h_input_tokens": 20}}):
            self.assertTrue(gasto.uso_valido(uso), uso)
        origen = Origen({})
        self.addCleanup(origen.cierra)
        libro = gasto.Libro(origen.clon(), "auditoria")
        for uso in malos:
            plaza = libro.reserva("redaccion", 0.1)[0]
            self.assertEqual(libro.liquida(plaza, "claude-opus-5-5", uso)[0][:2], ("incierto", 0.1), uso)
        dia, mes, vivas = gasto.totales(origen.ficheros().items(), gasto.hoy_madrid())
        n = len(malos)
        self.assertEqual((round(dia, 6), round(mes, 6), vivas), (round(n / 10, 6), round(n / 10, 6), n))   # cuentan enteras

    def test_concilia(self):
        lib = self.libro()
        (p,) = lib.reserva("revision", 0.5)
        lib.incierta(p, "timeout")
        self.assertEqual(gasto.main(["concilia", "--repo", lib.repo, "--reserva", p["id"], "--usd", "0.12",
                                     "--motivo", "panel 14/12"]), 0)
        f = self.o.ficheros()
        self.assertNotIn(f"reservas/{p['id']}.json", f)
        self.assertAlmostEqual(json.loads(f[f"{p['dia']}/{p['id']}.json"])["usd"], 0.12)

    def test_R4_sin_poder_guardar_para(self):
        lib = self.libro()
        (p,) = lib.reserva("revision", 0.5)
        os.rename(self.o.desnudo, self.o.desnudo + ".fuera")      # origin inaccesible
        with self.assertRaises(gasto.ContadorRoto):
            lib.liquida(p, "claude-opus-5-5", {"input_tokens": 1})
        with self.assertRaises(gasto.ContadorRoto):
            lib.reserva("revision", 0.1)
        os.rename(self.o.desnudo + ".fuera", self.o.desnudo)
        self.assertIn(f"reservas/{p['id']}.json", self.o.ficheros())  # la reserva sigue contando

    def test_R4_contador_roto_no_reserva(self):
        o = Origen({"2026-12-14/x.json": "{roto"})
        try:
            lib = gasto.Libro(o.clon(), "visibilidad", espera=None, hoy=lambda: HOY)
            with self.assertRaises(gasto.ContadorRoto):
                lib.reserva("revision", 0.1)
            self.assertEqual(gasto.main(["estado", "--git", o.desnudo, "--ref", "datos-motor"]), 5)
        finally:
            o.cierra()


class Plazas(unittest.TestCase):
    """R3 en los trabajos que solo leen: la plaza autoriza un POST y su resultado se deja antes de llamar."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.salida = os.path.join(self.tmp.name, "g", "r.json")
        self.dato = {"id": "boe-revision-1-1-reserva-1-abcd", "usd": 1.0, "dia": gasto.hoy_madrid().isoformat()}

    def tearDown(self):
        self.tmp.cleanup()

    def env(self, dato=None):
        return mock.patch.dict(os.environ, {"AVANZA_GASTO_PLAZA": json.dumps(dato or self.dato),
                                            "AVANZA_GASTO_SALIDA": self.salida})

    def leido(self):
        return json.load(open(self.salida, encoding="utf-8"))

    def test_sin_plaza_no_se_llama(self):
        with mock.patch.dict(os.environ, {"AVANZA_GASTO_PLAZA": "", "AVANZA_GASTO_SALIDA": ""}), \
                self.assertRaises(gasto.SinPresupuesto):
            gasto.Plaza.desde_entorno()

    def test_autoriza(self):
        with self.env():
            gasto.Plaza.sin_llamar()
            self.assertEqual(self.leido()["estado"], "no-usado")
            p = gasto.Plaza.desde_entorno()
            p.autoriza("claude-opus-5-5", cuerpo(usuario="x" * 1000))
            self.assertEqual(self.leido()["estado"], "incierto")          # antes de llamar
            with self.assertRaises(gasto.SinPresupuesto):
                p.autoriza("claude-opus-5-5", cuerpo(usuario="x" * 300_000, max_tokens=16_000))   # no cabe
            self.assertEqual(self.leido()["estado"], "no-usado")
        with self.env(dict(self.dato, dia="2026-01-01")), self.assertRaises(gasto.SinPresupuesto):
            gasto.Plaza.desde_entorno().autoriza("claude-opus-5-5", cuerpo())

    def test_liquida_desde_el_flujo(self):
        o = Origen({})
        try:
            lib = gasto.Libro(o.clon(), "boe-revision", espera=None)
            p1, p2, p3, p4 = lib.reserva("revision", 1.0, n=4)
            d = self.tmp.name
            for nombre, dato in (("a.json", {"reserva": p1["id"], "estado": "usado", "modelo": "claude-opus-5-5",
                                             "uso": {"input_tokens": 100_000, "output_tokens": 5000}}),
                                 ("b.json", {"reserva": p2["id"], "estado": "no-usado"}),
                                 ("c.json", {"reserva": p3["id"], "estado": "incierto"}),
                                 ("roto.json", "{roto")):
                with open(os.path.join(d, nombre), "w") as f:
                    f.write(dato if isinstance(dato, str) else json.dumps(dato))
            with open(os.path.join(d, "plazas.json"), "w") as f:
                json.dump([p1, p2, p3, p4], f)
            r = gasto.main(["liquida", "--repo", lib.repo, "--flujo", "boe-revision", "--reservas",
                            os.path.join(d, "plazas.json"), "--resultados"]
                           + [os.path.join(d, n) for n in ("a.json", "b.json", "c.json", "roto.json")])
            self.assertEqual(r, 0)
            f = o.ficheros()
            hoy = gasto.hoy_madrid().isoformat()
            self.assertAlmostEqual(json.loads(f[f"{hoy}/{p1['id']}.json"])["usd"], 0.5)
            self.assertNotIn(f"reservas/{p2['id']}.json", f)
            self.assertEqual(json.loads(f[f"reservas/{p3['id']}.json"])["estado"], "incierta")
            self.assertEqual(json.loads(f[f"reservas/{p4['id']}.json"])["estado"], "incierta")  # sin resultado
            os.rename(o.desnudo, o.desnudo + ".fuera")
            self.assertEqual(gasto.main(["liquida", "--repo", lib.repo, "--flujo", "boe-revision", "--reservas",
                                         os.path.join(d, "plazas.json")]), 1)        # no puede guardar: falla
            os.rename(o.desnudo + ".fuera", o.desnudo)
        finally:
            o.cierra()

    def test_orden_reserva(self):
        o = Origen({})
        try:
            clon, salida = o.clon(), os.path.join(self.tmp.name, "p.json")
            self.assertEqual(gasto.main(["reserva", "--repo", clon, "--flujo", "boe-revision", "--clase", "revision",
                                         "--usd", "2.5", "--n", "5", "--salida", salida]), 0)
            self.assertEqual(len(json.load(open(salida))), int(gasto.tope_dia(gasto.hoy_madrid()) // 2.5))   # 2, o 4 con refuerzo
            self.assertEqual(gasto.main(["reserva", "--repo", clon, "--flujo", "boe-revision", "--clase", "revision",
                                         "--usd", "2.5", "--salida", salida]), 0)
            self.assertEqual(json.load(open(salida)), [])                   # tope: ninguna, sin fallo
        finally:
            o.cierra()


if __name__ == "__main__":
    unittest.main()
