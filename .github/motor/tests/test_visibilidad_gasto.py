"""Pruebas del motor de visibilidad por la API con el tope común en US$ (gasto.py, 13/12/2026): aviso al topar, modelo
y clase de cada llamada, «solo revisión» desde el 80 % y que lo gastado se apunta."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

MOTOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MOTOR))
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


class PorLaAPI(unittest.TestCase):
    """Claude.pide por la API: comprueba el presupuesto antes, suma después, con el modelo de cada clase."""

    def setUp(self):
        self.estado = vis.Estado("/no/existe/estado.json")

    def claude(self, previo_dia=0.0, previo_mes=0.0):
        p = gasto.Presupuesto("visibilidad", previo_dia, previo_mes)
        return vis.Claude("k", self.estado, presupuesto=p), p

    def test_sin_presupuesto_no_se_construye(self):
        with self.assertRaises(ValueError):
            vis.Claude("k", self.estado)

    def test_suma_lo_que_dice_la_api(self):
        c, p = self.claude()
        with mock.patch.object(vis.Claude, "_post", return_value=respuesta("hola", "claude-sonnet-5-5")):
            c.pide(vis.REDACTOR, "s", "u", max_tokens=1000)
        self.assertAlmostEqual(p.propio, (1000 * 2 + 500 * 10) / 1e6)
        self.assertEqual(p.llamadas[0]["clase"], "redaccion")
        self.assertEqual(self.estado.d["tokens"], 1500)

    def test_por_la_api_no_manda_el_tope_de_tokens(self):
        # prueba real del 14/12/2026: el radar gastó 202.350 tokens (0,10 US$) y el tope viejo de tokens paró el motor
        c, _ = self.claude()
        self.estado.d["tokens"] = vis.TOPE_TOKENS * 5
        with mock.patch.object(vis.Claude, "_post", return_value=respuesta("hola", vis.REDACTOR)) as post:
            c.pide(vis.REDACTOR, "s", "u", max_tokens=1000)
        post.assert_called_once()
        self.estado.d["busquedas"] = vis.TOPE_BUSQUEDAS     # el de búsquedas sí sigue
        with self.assertRaises(vis.SinSaldo):
            c.pide(vis.MECANICO, "s", "u", max_tokens=1000, busquedas=4, clase="mecanica")

    def test_al_80_solo_revision(self):
        c, p = self.claude(previo_dia=gasto.TOPE_DIA * 0.8)
        with mock.patch.object(vis.Claude, "_post", return_value=respuesta("VEREDICTO: LIMPIO", vis.REVISOR)) as post:
            for clase in ("redaccion", "mecanica"):
                with self.assertRaises(vis.SinSaldo) as cm:
                    c.pide(vis.MECANICO, "s", "u", max_tokens=1000, clase=clase)
                self.assertEqual(cm.exception.tipo, "solo-revision")
            self.assertEqual(post.call_count, 0)
            c.pide(vis.REVISOR, "s", "u", max_tokens=1000, clase="revision")
            self.assertEqual(post.call_count, 1)

    def test_al_100_nada_y_tope_de_mes(self):
        c, _ = self.claude(previo_dia=gasto.TOPE_DIA - 0.01)
        with mock.patch.object(vis.Claude, "_post") as post:
            with self.assertRaises(vis.SinSaldo) as cm:
                c.pide(vis.REVISOR, "s", "u", max_tokens=16000, clase="revision")
            self.assertEqual(cm.exception.tipo, "dia")
            c, _ = self.claude(previo_dia=0, previo_mes=gasto.TOPE_MES - 0.01)
            with self.assertRaises(vis.SinSaldo) as cm:
                c.pide(vis.REVISOR, "s", "u", max_tokens=16000, clase="revision")
            self.assertEqual(cm.exception.tipo, "mes")
            post.assert_not_called()

    def test_ciclo_al_80_guarda_sin_corregir(self):
        c, p = self.claude(previo_dia=gasto.TOPE_DIA * 0.8)
        with mock.patch.object(vis.Claude, "_post",
                               return_value=respuesta("1. falta algo\nVEREDICTO: REPAROS 1", vis.REVISOR)), \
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
        with mock.patch.object(vis.Claude, "_post") as post, self.assertRaises(ValueError):
            c.pide("claude-fable-5-2", "s", "u", max_tokens=1000)
        post.assert_not_called()

    def test_main_apunta_el_gasto(self):
        with tempfile.TemporaryDirectory() as raiz:
            datos = os.path.join(raiz, "motor", "visibilidad")
            consultas = os.path.join(raiz, "c.json")
            with open(consultas, "w", encoding="utf-8") as f:
                json.dump({"consultas": [{"id": "q1", "idioma": "es", "pregunta": "¿?", "pagina": ""}]}, f)
            env = {"ANTHROPIC_API_KEY": "k", "GITHUB_RUN_ID": "7", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_JOB": "visibilidad"}
            with mock.patch.dict(os.environ, env), mock.patch.object(sys, "argv", [
                    "v", "--datos", datos, "--consultas", consultas, "--tarea", "radar"]), \
                    mock.patch.object(vis.Claude, "_post",
                                      return_value=respuesta("sin cita", vis.MECANICO, busquedas=2)), \
                    mock.patch.object(vis, "resumen"):
                self.assertEqual(vis.main(), 0)
            dia = gasto.hoy_madrid().isoformat()
            carpeta = os.path.join(raiz, "motor", "gasto", dia)
            (nombre,) = os.listdir(carpeta)
            self.assertEqual(nombre, "visibilidad-7-1-visibilidad.json")
            reg = json.load(open(os.path.join(carpeta, nombre), encoding="utf-8"))
            self.assertAlmostEqual(reg["usd"], (1000 * 0.10 + 500 * 0.50) / 1e6 + 2 * 0.01)
            self.assertEqual(reg["llamadas"][0]["modelo"], "claude-haiku-5-5")
            self.assertTrue(os.path.exists(os.path.join(datos, "radar-api.csv")))
            # la segunda pasada del día ve lo gastado por la primera
            p = gasto.Presupuesto.desde_carpeta("visibilidad", os.path.join(raiz, "motor", "gasto"))
            self.assertAlmostEqual(p.dia(), reg["usd"])


if __name__ == "__main__":
    unittest.main()
