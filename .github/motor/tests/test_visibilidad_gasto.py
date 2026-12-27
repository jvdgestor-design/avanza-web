"""Pruebas del motor de visibilidad por la API con el tope común en US$ (gasto.py, 13/12/2026; reserva por POST desde
el 14/12/2026): aviso al topar, modelo y clase de cada llamada, «solo revisión» desde el 80 %, cada POST con su
reserva (R3) y que lo gastado queda en el contador común de un origin git local."""
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error

MOTOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MOTOR))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from libro_prueba import Origen  # noqa: E402
spec = importlib.util.spec_from_file_location("visibilidad", MOTOR / "visibilidad.py")
vis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vis)
gasto = vis.gasto

URGENTE = ("# Cola de trabajo del motor\n\nCabecera.\n\n## {hoy}\n\n(nada nuevo)\n\n## 2026-11-13\n\n(nada nuevo)\n")


def respuesta(texto, modelo, entrada=1000, salida=500, busquedas=0):
    uso = {"input_tokens": entrada, "output_tokens": salida}
    if busquedas:
        uso["server_tool_use"] = {"web_search_requests": busquedas}
    return {"model": modelo, "content": [{"type": "text", "text": texto}], "stop_reason": "end_turn", "usage": uso}


class AvisoTope(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.motor = self.tmp.name
        self.carpeta = os.path.join(self.motor, "visibilidad")
        os.makedirs(self.carpeta)
        self.p_env = mock.patch.dict(os.environ, {}, clear=False)
        self.p_env.start()
        os.environ.pop("AVANZA_AVISO_FICHERO", None)

    def tearDown(self):
        self.p_env.stop()
        self.tmp.cleanup()

    def prepara(self, hoy):
        with open(os.path.join(self.motor, "urgente.md"), "w", encoding="utf-8") as f:
            f.write(URGENTE.format(hoy=hoy))
        with open(os.path.join(self.motor, "web.json"), "w", encoding="utf-8") as f:
            json.dump({"avisos": {}, "cola": {hoy: []}, "piezas": {}}, f)
        with mock.patch.object(vis, "ahora", return_value=vis.datetime.strptime(hoy, "%Y-%m-%d")):
            return vis.Estado(os.path.join(self.carpeta, "estado.json"))

    def urgente(self):
        with open(os.path.join(self.motor, "urgente.md"), encoding="utf-8") as f:
            return f.read()

    def cola(self, hoy):
        with open(os.path.join(self.motor, "web.json"), encoding="utf-8") as f:
            return json.load(f)["cola"][hoy]

    def test_tope_de_dia_y_de_mes_avisan_una_vez(self):
        e = self.prepara("2026-12-14")
        vis.avisa_tope(e, self.carpeta, gasto.SinPresupuesto("tope de día: 6,01 US$", "dia"))
        vis.avisa_tope(e, self.carpeta, gasto.SinPresupuesto("tope de mes: 185,2 US$", "mes"))
        self.assertEqual(self.urgente().count("AVISO GASTO MOTOR"), 1)
        self.assertIn("tope de día", self.urgente())
        self.assertNotIn("## 2026-12-14\n\n(nada nuevo)", self.urgente())
        self.assertEqual(len(self.cola("2026-12-14")), 1)
        self.assertEqual(e.d["aviso_gasto"], "2026-12-14")

    def test_solo_revision_y_otros_no_avisan(self):
        e = self.prepara("2026-12-14")
        vis.avisa_tope(e, self.carpeta, gasto.SinPresupuesto("80 %", "solo-revision"))
        vis.avisa_tope(e, self.carpeta, vis.SinSaldo("plazo de la ejecución agotado"))
        self.assertNotIn("AVISO GASTO MOTOR", self.urgente())

    def test_sin_estado_guardado_no_duplica_con_otra_cifra(self):
        e = self.prepara("2026-12-14")
        vis.avisa_tope(e, self.carpeta, gasto.SinPresupuesto("tope de día: 6,01 US$", "dia"))
        primera = self.urgente()
        e.d.pop("aviso_gasto")            # el estado.json no llegó a guardarse
        vis.avisa_tope(e, self.carpeta, gasto.SinPresupuesto("tope de día: 6,30 US$", "dia"))
        self.assertEqual(self.urgente(), primera)
        self.assertEqual(len(self.cola("2026-12-14")), 1)

    def test_web_json_con_formato_de_vigia(self):
        hoy = "2026-11-14"
        estado = {"avisos": {"WEB|x": {"primera": "2026-11-01", "que": "ñandú «x»", "visto": hoy}},
                  "cola": {"2026-11-13": ["- WEB · algo · 2026-11-13"], hoy: []}, "piezas": {"web": hoy}}
        ruta = os.path.join(self.motor, "web.json")
        with open(ruta, "w", encoding="utf-8") as f:   # igual que Cola.cierra() en vigia.py
            json.dump(estado, f, ensure_ascii=False, indent=1, sort_keys=True)
        linea = "- AVISO GASTO MOTOR: prueba · " + hoy
        vis.aplica_aviso(self.motor, hoy, linea)
        estado["cola"][hoy].append(linea)
        self.assertEqual(open(ruta, encoding="utf-8").read(),
                         json.dumps(estado, ensure_ascii=False, indent=1, sort_keys=True))

    def test_fichero_para_el_flujo_y_reaplicar(self):
        fichero = os.path.join(self.motor, "aviso.txt")
        os.environ["AVANZA_AVISO_FICHERO"] = fichero
        e = self.prepara("2026-12-14")
        vis.avisa_tope(e, self.carpeta, gasto.SinPresupuesto("tope de mes", "mes"))
        hoy, linea = open(fichero, encoding="utf-8").read().split("\n")[:2]
        self.assertEqual(hoy, "2026-12-14")
        self.assertTrue(linea.startswith(vis.AVISO_PREFIJO))
        self.prepara("2026-12-14")    # versión remota sin el aviso (vigia la rehízo)
        vis.aplica_aviso(self.motor, hoy, linea)
        vis.aplica_aviso(self.motor, hoy, linea)
        self.assertEqual(self.urgente().count("AVISO GASTO MOTOR"), 1)
        self.assertEqual(len(self.cola("2026-12-14")), 1)


class Respuesta:
    def __init__(self, dato):
        self.dato = dato

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.dato).encode()


def http(codigo):
    return urllib.error.HTTPError("https://api.anthropic.com/v1/messages", codigo, "x", {}, io.BytesIO(b"{}"))


class PorLaAPI(unittest.TestCase):
    """Claude.pide por la API: cada POST reserva su cota en el contador común (origin local) y la cierra después."""

    def setUp(self):
        self.estado = vis.Estado("/no/existe/estado.json")
        self.origenes = []
        self.p_sleep = mock.patch.object(vis.time, "sleep")
        self.p_sleep.start()

    def tearDown(self):
        self.p_sleep.stop()
        for o in self.origenes:
            o.cierra()

    def claude(self, previo_dia=0.0, previo_mes=0.0):
        hoy = gasto.hoy_madrid()
        fich = {}
        if previo_dia:
            fich[f"{hoy.isoformat()}/previo.json"] = previo_dia
        resto = previo_mes - previo_dia
        n = 0
        while resto > 1e-9:            # lo del mes en ficheros de hasta 90 US$, el día 12 (siempre dentro del mes)
            n += 1
            fich[f"{gasto.inicio_mes(hoy).isoformat()}/mes-{n}.json"] = min(resto, 90.0)
            resto -= min(resto, 90.0)
        o = Origen(fich)
        self.origenes.append(o)
        self.origen = o
        libro = gasto.Libro(o.clon(), "visibilidad", espera=None)
        libro.estado()
        return vis.Claude("k", self.estado, presupuesto=libro), libro

    def reservas(self):
        return {r: json.loads(c) for r, c in self.origen.ficheros().items() if r.startswith("reservas/")}

    def registros(self):
        return {r: json.loads(c) for r, c in self.origen.ficheros().items()
                if r.endswith(".json") and not r.startswith("reservas/") and "previo" not in r and "mes-" not in r}

    def test_sin_presupuesto_no_se_construye(self):
        with self.assertRaises(ValueError):
            vis.Claude("k", self.estado)

    def test_suma_lo_que_dice_la_api(self):
        c, p = self.claude()
        with mock.patch.object(vis.urllib.request, "urlopen",
                               return_value=Respuesta(respuesta("hola", "claude-sonnet-5-5"))):
            c.pide(vis.REDACTOR, "s", "u", max_tokens=1000)
        self.assertAlmostEqual(p.propio, (1000 * 2 + 500 * 10) / 1e6)
        (reg,) = self.registros().values()
        self.assertEqual((reg["clase"], reg["flujo"]), ("redaccion", "visibilidad"))
        self.assertEqual(self.reservas(), {})               # cerrada
        self.assertEqual(self.estado.d["tokens"], 1500)

    def test_R3_cada_post_su_reserva(self):
        # El repaso: tiempo agotado y luego respuesta correcta daban dos intentos, una comprobación y un usage.
        c, p = self.claude()
        with mock.patch.object(vis.urllib.request, "urlopen",
                               side_effect=[TimeoutError(), Respuesta(respuesta("hola", vis.REDACTOR))]) as post:
            c.pide(vis.REDACTOR, "s", "u", max_tokens=1000)
        self.assertEqual(post.call_count, 2)
        (viva,) = self.reservas().values()                  # la del tiempo agotado sigue, entera
        self.assertEqual(viva["estado"], "incierta")
        self.assertAlmostEqual(viva["usd"], gasto.cota(vis.REDACTOR, {
            "model": vis.REDACTOR, "max_tokens": 1000, "system": "s", "messages": [{"role": "user", "content": "u"}]}),
            places=6)
        self.assertEqual(len(self.registros()), 1)          # la buena, con su usage
        dia, _, _ = gasto.totales(list(self.origen.ficheros().items()), gasto.hoy_madrid())
        self.assertAlmostEqual(dia, viva["usd"] + p.propio, places=6)

    def test_rechazo_seguro_libera_y_5xx_queda_incierta(self):
        c, _ = self.claude()
        with mock.patch.object(vis.urllib.request, "urlopen",
                               side_effect=[http(429), http(500), Respuesta(respuesta("hola", vis.REDACTOR))]):
            c.pide(vis.REDACTOR, "s", "u", max_tokens=1000)
        self.assertEqual([r["estado"] for r in self.reservas().values()], ["incierta"])   # solo la del 500
        with mock.patch.object(vis.urllib.request, "urlopen", side_effect=http(400)), self.assertRaises(RuntimeError):
            c.pide(vis.REDACTOR, "s", "u", max_tokens=1000)
        self.assertEqual(len(self.reservas()), 1)

    def test_R4_sin_poder_guardar_para(self):
        c, _ = self.claude()
        os.rename(self.origen.desnudo, self.origen.desnudo + ".fuera")
        try:
            with mock.patch.object(vis.urllib.request, "urlopen") as post, self.assertRaises(vis.SinSaldo) as cm:
                c.pide(vis.REDACTOR, "s", "u", max_tokens=1000)
            self.assertEqual(cm.exception.tipo, "contador")
            post.assert_not_called()
        finally:
            os.rename(self.origen.desnudo + ".fuera", self.origen.desnudo)

    def test_por_la_api_no_manda_el_tope_de_tokens(self):
        # prueba real del 14/12/2026: el radar gastó 202.350 tokens (0,10 US$) y el tope viejo de tokens paró el motor
        c, _ = self.claude()
        self.estado.d["tokens"] = vis.TOPE_TOKENS * 5
        with mock.patch.object(vis.urllib.request, "urlopen",
                               return_value=Respuesta(respuesta("hola", vis.REDACTOR))) as post:
            c.pide(vis.REDACTOR, "s", "u", max_tokens=1000)
        post.assert_called_once()
        self.estado.d["busquedas"] = vis.TOPE_BUSQUEDAS     # el de búsquedas sí sigue
        with self.assertRaises(vis.SinSaldo):
            c.pide(vis.MECANICO, "s", "u", max_tokens=1000, busquedas=4, clase="mecanica")

    def test_la_reserva_de_ayer_no_llama(self):
        c, _ = self.claude()
        real, dias = c.presupuesto.reserva, []

        def reserva(*a, **k):
            plazas = real(*a, **k)
            if not dias:      # la primera se queda en el día anterior
                plazas[0]["dia"] = "2000-01-01"
            dias.append(plazas[0]["dia"])
            return plazas
        with mock.patch.object(c.presupuesto, "reserva", side_effect=reserva), \
                mock.patch.object(c.presupuesto, "libera") as libera, \
                mock.patch.object(vis.urllib.request, "urlopen",
                                  side_effect=lambda *a, **k: Respuesta(respuesta("hola", vis.MECANICO))) as post:
            c.pide(vis.MECANICO, "s", "u", max_tokens=1000, clase="mecanica")
        self.assertEqual((len(dias), libera.call_count, post.call_count), (2, 1, 1))
        self.assertEqual(dias[1], gasto.hoy_madrid().isoformat())

    def test_radar_con_el_tope_del_dia(self):
        yo = Path(vis.__file__).read_text(encoding="utf-8")
        self.assertIn("gasto.tope_dia(gasto.hoy_madrid()) * RADAR_HASTA", yo)
        self.assertNotIn("gasto.TOPE_DIA", yo)

    def test_al_80_solo_revision(self):
        c, _ = self.claude(previo_dia=gasto.tope_dia(gasto.hoy_madrid()) * 0.8, previo_mes=gasto.tope_dia(gasto.hoy_madrid()) * 0.8)
        with mock.patch.object(vis.urllib.request, "urlopen",
                               return_value=Respuesta(respuesta("VEREDICTO: LIMPIO", vis.REVISOR))) as post:
            for clase in ("redaccion", "mecanica"):
                with self.assertRaises(vis.SinSaldo) as cm:
                    c.pide(vis.MECANICO, "s", "u", max_tokens=1000, clase=clase)
                self.assertEqual(cm.exception.tipo, "solo-revision")
            self.assertEqual(post.call_count, 0)
            c.pide(vis.REVISOR, "s", "u", max_tokens=1000, clase="revision")
            self.assertEqual(post.call_count, 1)

    def test_al_100_nada_y_tope_de_mes(self):
        c, _ = self.claude(previo_dia=gasto.tope_dia(gasto.hoy_madrid()) - 0.01, previo_mes=gasto.tope_dia(gasto.hoy_madrid()) - 0.01)
        with mock.patch.object(vis.urllib.request, "urlopen") as post:
            with self.assertRaises(vis.SinSaldo) as cm:
                c.pide(vis.REVISOR, "s", "u", max_tokens=16000, clase="revision")
            self.assertEqual(cm.exception.tipo, "dia")
            c, _ = self.claude(previo_dia=0, previo_mes=gasto.TOPE_MES - 0.01)
            with self.assertRaises(vis.SinSaldo) as cm:
                c.pide(vis.REVISOR, "s", "u", max_tokens=16000, clase="revision")
            self.assertEqual(cm.exception.tipo, "mes")
            post.assert_not_called()

    def test_ciclo_al_80_guarda_sin_corregir(self):
        c, p = self.claude(previo_dia=gasto.tope_dia(gasto.hoy_madrid()) * 0.8, previo_mes=gasto.tope_dia(gasto.hoy_madrid()) * 0.8)
        with mock.patch.object(vis.urllib.request, "urlopen",
                               return_value=Respuesta(respuesta("1. falta algo\nVEREDICTO: REPAROS 1", vis.REVISOR))), \
                mock.patch.object(vis, "filtro", return_value=""):
            limpio, informe, vueltas = vis._ciclo(c, "s", "contexto", "texto", "foro")
        self.assertFalse(limpio)
        self.assertIn("No se corrige", informe)
        self.assertEqual(vis._ciclo.ultimo, "texto")
        self.assertEqual([x["clase"] for x in p.llamadas], ["revision"])

    def test_modelos_por_clase_y_nada_de_fable(self):
        self.assertEqual((vis.REDACTOR, vis.MECANICO, vis.REVISOR),
                         ("claude-sonnet-5-5", "claude-haiku-5-5", "claude-opus-5-5"))
        c, _ = self.claude()
        with mock.patch.object(vis.urllib.request, "urlopen") as post, self.assertRaises(ValueError):
            c.pide("claude-fable-5-2", "s", "u", max_tokens=1000)
        post.assert_not_called()
        self.assertEqual(self.reservas(), {})

    def test_main_apunta_el_gasto(self):
        o = Origen({})
        self.origenes.append(o)
        self.origen = o
        clon = o.clon()
        with tempfile.TemporaryDirectory() as raiz:
            datos = os.path.join(raiz, "motor", "visibilidad")
            consultas = os.path.join(raiz, "c.json")
            with open(consultas, "w", encoding="utf-8") as f:
                json.dump({"consultas": [{"id": "q1", "idioma": "es", "pregunta": "¿?", "pagina": ""}]}, f)
            env = {"ANTHROPIC_API_KEY": "k", "GITHUB_RUN_ID": "7", "GITHUB_RUN_ATTEMPT": "1",
                   "GITHUB_JOB": "visibilidad", "AVANZA_GASTO_REPO": clon}
            with mock.patch.dict(os.environ, env), mock.patch.object(sys, "argv", [
                    "v", "--datos", datos, "--consultas", consultas, "--tarea", "radar"]), \
                    mock.patch.object(vis.urllib.request, "urlopen",
                                      return_value=Respuesta(respuesta("sin cita", vis.MECANICO, busquedas=2))), \
                    mock.patch.object(vis, "resumen"):
                self.assertEqual(vis.main(), 0)
            self.assertFalse(os.path.exists(os.path.join(raiz, "motor", "gasto")))   # nada en la copia de trabajo
            self.assertTrue(os.path.exists(os.path.join(datos, "radar-api.csv")))
        (ruta, reg), = self.registros().items()
        self.assertTrue(ruta.startswith(gasto.hoy_madrid().isoformat() + "/visibilidad-7-1-visibilidad-"))
        self.assertAlmostEqual(reg["usd"], (1000 * 0.10 + 500 * 0.50) / 1e6 + 2 * 0.01)
        self.assertEqual(reg["modelo"], "claude-haiku-5-5")
        self.assertEqual(self.reservas(), {})

    def test_main_con_contador_roto_no_llama(self):
        o = Origen({f"{gasto.hoy_madrid().isoformat()}/x.json": "{roto"})
        self.origenes.append(o)
        with tempfile.TemporaryDirectory() as raiz:
            datos = os.path.join(raiz, "motor", "visibilidad")
            consultas = os.path.join(raiz, "c.json")
            with open(consultas, "w", encoding="utf-8") as f:
                json.dump({"consultas": [{"id": "q1", "idioma": "es", "pregunta": "¿?", "pagina": ""}]}, f)
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k", "AVANZA_GASTO_REPO": o.clon()}), \
                    mock.patch.object(sys, "argv", ["v", "--datos", datos, "--consultas", consultas,
                                                    "--tarea", "radar"]), \
                    mock.patch.object(vis.urllib.request, "urlopen") as post, mock.patch.object(vis, "resumen"):
                self.assertEqual(vis.main(), 1)
            post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
