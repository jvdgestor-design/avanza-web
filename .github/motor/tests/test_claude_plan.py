"""Pruebas de claude_plan.py (Claude con el plan, sin API; 25/11/2026) y de su uso en el motor."""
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
import claude_plan  # noqa: E402

spec = importlib.util.spec_from_file_location("visibilidad", MOTOR / "visibilidad.py")
vis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vis)


def flujo(*eventos):
    return "\n".join(json.dumps(e) for e in eventos) + "\n"


BUSQUEDA = flujo(
    {"type": "system", "subtype": "init", "tools": ["WebSearch"]},
    {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "WebSearch",
                                                   "input": {"query": "modelo 210"}}], "stop_reason": None}},
    {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content":
        'Web search results\n\nLinks: [{"title":"AEAT","url":"https://sede.agenciatributaria.gob.es/a.html"},'
        '{"title":"Foro","url":"https://foro.example.com/t/1"}]\n\nResumen'}]}},
    {"type": "assistant", "message": {"content": [{"type": "text", "text":
        "Respuesta. Fuente: [AEAT](https://sede.agenciatributaria.gob.es/a.html) y https://grupoavanzaconsultores.es/x.html."}],
        "stop_reason": None}},
    {"type": "result", "subtype": "success", "is_error": False, "stop_reason": "end_turn", "num_turns": 2,
     "result": "Respuesta. Fuente: [AEAT](https://sede.agenciatributaria.gob.es/a.html) y "
               "https://grupoavanzaconsultores.es/x.html.", "usage": {"input_tokens": 4, "output_tokens": 600, "server_tool_use": {"web_search_requests": 0}},
     "modelUsage": {"claude-sonnet-5-5": {"inputTokens": 4, "outputTokens": 600, "cacheReadInputTokens": 1000,
                                          "cacheCreationInputTokens": 3000, "webSearchRequests": 0},
                    "claude-haiku-5-5": {"inputTokens": 15000, "outputTokens": 1100, "webSearchRequests": 1}}})


class Interpreta(unittest.TestCase):
    def test_busqueda_como_la_api(self):
        r = claude_plan.interpreta(BUSQUEDA)
        self.assertEqual(r["stop_reason"], "end_turn")
        self.assertEqual(r["usage"]["server_tool_use"]["web_search_requests"], 1)
        self.assertEqual(r["usage"]["input_tokens"], 15004)
        self.assertEqual(r["usage"]["cache_read_input_tokens"], 1000)
        urls = vis.urls_de(r["content"])
        self.assertEqual(urls, ["https://sede.agenciatributaria.gob.es/a.html", "https://foro.example.com/t/1"])
        self.assertEqual([u for b in r["content"] for u in b.get("urls_sin_respaldo", [])],
                         ["https://grupoavanzaconsultores.es/x.html"])
        self.assertIn("Respuesta.", vis.texto_de(r["content"]))

    def test_error_y_limite(self):
        mal = flujo({"type": "result", "subtype": "success", "is_error": True, "result": "Claude AI usage limit reached"})
        with self.assertRaises(claude_plan.FalloPlan) as cm:
            claude_plan.interpreta(mal)
        self.assertIn("usage limit", str(cm.exception))
        with self.assertRaises(claude_plan.FalloPlan):
            claude_plan.interpreta("no es json\n")

    def test_cortada(self):
        r = claude_plan.interpreta(flujo(
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "VEREDICTO: LIMPIO"}],
                                              "stop_reason": "max_tokens"}},
            {"type": "result", "subtype": "success", "is_error": False, "result": "VEREDICTO: LIMPIO", "usage": {}}))
        self.assertEqual(r["stop_reason"], "max_tokens")
        r = claude_plan.interpreta(flujo({"type": "result", "subtype": "error_max_turns", "is_error": False,
                                          "result": "", "usage": {}}))
        self.assertEqual(r["stop_reason"], "max_turns")


def resultado(texto="Hola.", stop="end_turn", stop_msg=None, **kw):
    fin = {"type": "result", "subtype": "success", "is_error": False, "result": texto,
           "usage": {"input_tokens": 7, "output_tokens": 3}}
    if stop:
        fin["stop_reason"] = stop
    fin.update(kw)
    return flujo({"type": "system", "subtype": "init", "tools": [], "mcp_servers": []},
                 {"type": "assistant", "message": {"content": [{"type": "text", "text": texto}],
                                                   "stop_reason": stop_msg}}, fin)


class Cierre(unittest.TestCase):
    def _pide(self, *salidas):
        res = [mock.Mock(stdout=s.encode(), stderr=err.encode(), returncode=c) for s, c, err in salidas]
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "t"}), \
                mock.patch.object(claude_plan.time, "sleep"), \
                mock.patch.object(claude_plan.subprocess, "run", side_effect=res):
            return claude_plan.pide("m", "s", "u")

    def test_salida_no_exitosa_no_vale(self):
        with self.assertRaises(claude_plan.FalloPlan) as cm:
            self._pide((resultado("VEREDICTO: LIMPIO"), 1, ""))
        self.assertEqual(cm.exception.uso["input_tokens"], 7)
        self.assertEqual(self._pide((resultado(), 0, ""))["stop_reason"], "end_turn")

    def test_herramienta_o_mcp_de_mas_no_vale(self):
        limpia = resultado("VEREDICTO: LIMPIO")
        for mal in (limpia.replace('"tools": []', '"tools": ["Bash"]'),
                    limpia.replace('"mcp_servers": []', '"mcp_servers": [{"name": "x"}]'),
                    limpia.replace('"subtype": "init"', '"subtype": "otro"')):
            with self.assertRaises(claude_plan.FalloPlan) as cm:
                self._pide((mal, 0, ""))
            self.assertEqual(cm.exception.uso["input_tokens"], 7)
        self.assertEqual(claude_plan.de_mas(BUSQUEDA, ("WebSearch",)), "")
        self.assertIn("WebSearch", claude_plan.de_mas(BUSQUEDA))

    def test_uso_de_herramienta_no_pedida_no_vale(self):
        limpia = resultado("VEREDICTO: LIMPIO").splitlines()
        usa = json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "z", "name": "Bash", "input": {}}]}})
        dado = json.dumps({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "z", "content": "x"}]}})
        otro_init = json.dumps({"type": "system", "subtype": "init", "tools": ["Bash"], "mcp_servers": []})
        for extra in ([usa, dado], [otro_init]):
            with self.assertRaises(claude_plan.FalloPlan) as cm:
                self._pide(("\n".join(limpia[:1] + extra + limpia[1:]) + "\n", 0, ""))
            self.assertEqual(cm.exception.uso["input_tokens"], 7)
        self.assertEqual(self._pide(("\n".join(limpia) + "\n", 0, ""))["stop_reason"], "end_turn")

    def test_herramienta_sin_resultado_no_vale(self):
        lineas = BUSQUEDA.splitlines()
        usa = json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "t9", "name": "WebSearch", "input": {}}]}})
        with self.assertRaises(claude_plan.FalloPlan) as cm:
            claude_plan.interpreta("\n".join(lineas[:3] + [usa] + lineas[3:]))
        self.assertIn("sin resultado", str(cm.exception))
        self.assertEqual(cm.exception.uso["input_tokens"], 15004)

    def test_turnos_agotados_con_codigo_1(self):
        s = resultado("parcial", None, subtype="error_max_turns", is_error=True)
        self.assertEqual(self._pide((s, 1, ""))["stop_reason"], "max_turns")

    def test_cierre_contradictorio_no_vale(self):
        for ultimo in ("refusal", "pause_turn"):
            with self.assertRaises(claude_plan.FalloPlan) as cm:
                self._pide((resultado("VEREDICTO: LIMPIO", stop="end_turn", stop_msg=ultimo), 0, ""))
            self.assertEqual(cm.exception.uso["input_tokens"], 7)
            evs = [json.loads(l) for l in BUSQUEDA.splitlines()]
            evs[3]["message"]["stop_reason"] = ultimo
            with self.assertRaises(claude_plan.FalloPlan) as cm:
                claude_plan.interpreta(flujo(*evs))
            self.assertEqual(cm.exception.uso["input_tokens"], 15004)
        for ultimo in (None, "end_turn"):
            self.assertEqual(self._pide((resultado(stop="end_turn", stop_msg=ultimo), 0, ""))["stop_reason"], "end_turn")

    def test_texto_fuera_del_resultado_no_vale(self):
        s = resultado("VEREDICTO: LIMPIO").splitlines()
        antes = json.dumps({"type": "assistant", "message": {"id": "a", "content": [
            {"type": "text", "text": "1. Reparo."}], "stop_reason": None}})
        with self.assertRaises(claude_plan.FalloPlan) as cm:
            claude_plan.interpreta("\n".join(s[:1] + [antes] + s[1:]))
        self.assertEqual(cm.exception.uso["input_tokens"], 7)
        r = claude_plan.interpreta(resultado("VEREDICTO: LIMPIO"))
        self.assertEqual(vis.texto_de(r["content"]), "VEREDICTO: LIMPIO")

    def test_sin_motivo_final(self):
        self.assertEqual(claude_plan.interpreta(resultado(stop=None, stop_msg="end_turn"))["stop_reason"], "end_turn")
        self.assertEqual(claude_plan.interpreta(resultado(stop=None, stop_msg="refusal"))["stop_reason"], "refusal")
        self.assertIsNone(claude_plan.interpreta(resultado(stop=None))["stop_reason"])

    def test_reintento_suma_el_gasto(self):
        r = self._pide((resultado("overloaded", is_error=True), 1, "529"), (resultado(), 0, ""))
        self.assertEqual(r["usage"]["input_tokens"], 14)


class Seguridad(unittest.TestCase):
    def test_sin_herramientas_y_restringido(self):
        o = claude_plan.orden("claude-sonnet-5-5", "S")
        self.assertEqual(o[o.index("--tools") + 1], "")
        for marca in ("--restricted", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
            self.assertIn(marca, o)
        self.assertEqual(o[o.index("--permission-mode") + 1], "dontAsk")
        self.assertNotIn("--allowedTools", o)
        self.assertFalse(any("dangerously" in x or "bypass" in x.lower() for x in o))
        o = claude_plan.orden("m", "S", ("WebSearch",), 6)
        self.assertEqual(o[o.index("--tools") + 1], "WebSearch")
        self.assertEqual(o[o.index("--allowedTools") + 1], "WebSearch")

    def test_entorno_sin_otras_claves(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k", "GH_TOKEN": "g", "GITHUB_TOKEN": "g", "OTRO_SECRETO": "s",
                                          "ANTHROPIC_BASE_URL": "u",
                                          "CLAUDE_CODE_OAUTH_TOKEN": "t"}):
            env = claude_plan._entorno(16000)
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertNotIn("GH_TOKEN", env)
        self.assertNotIn("GITHUB_TOKEN", env)
        self.assertNotIn("OTRO_SECRETO", env)
        self.assertNotIn("ANTHROPIC_BASE_URL", env)
        self.assertEqual(env["CLAUDE_CODE_OAUTH_TOKEN"], "t")
        self.assertEqual(env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"], "16000")

    def test_sin_token_no_llama(self):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_OAUTH_TOKEN"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(claude_plan.subprocess, "run") as run:
            with self.assertRaises(claude_plan.FalloPlan):
                claude_plan.pide("m", "s", "u")
            run.assert_not_called()


class Visibilidad(unittest.TestCase):
    def test_radar_por_el_plan(self):
        estado = vis.Estado("/no/existe/estado.json")
        c = vis.Claude("", estado, plan=True)
        visto = {}

        def falso(modelo, sistema, usuario, **kw):
            visto.update(kw)
            return claude_plan.interpreta(BUSQUEDA)
        with mock.patch.object(claude_plan, "pide", falso):
            bloques = c.pide("claude-sonnet-5-5", "s", "u", herramientas=[
                {"type": "web_search_20250305", "name": "web_search", "max_uses": 4}], busquedas=4)
        self.assertEqual(visto["herramientas"], ("WebSearch",))
        self.assertEqual(visto["max_turnos"], 6)
        self.assertEqual(estado.d["busquedas"], 1)
        self.assertGreater(estado.d["tokens"], 15000)
        self.assertIn("https://foro.example.com/t/1", vis.urls_de(bloques))

    def test_limite_del_plan_para_el_motor(self):
        c = vis.Claude("", vis.Estado("/no/existe/estado.json"), plan=True)
        with mock.patch.object(claude_plan, "pide", side_effect=claude_plan.FalloPlan("Claude AI usage limit reached")):
            with self.assertRaises(vis.SinSaldo):
                c.pide("m", "s", "u")
        with mock.patch.object(claude_plan, "pide", side_effect=claude_plan.FalloPlan("success: algo raro")):
            with self.assertRaises(RuntimeError):
                c.pide("m", "s", "u")


    def _con(self, respuesta):
        estado = vis.Estado("/no/existe/estado.json")
        return estado, vis.Claude("", estado, plan=True), mock.patch.object(claude_plan, "pide", lambda *a, **k: respuesta)

    def test_incompleta_no_clasifica_y_cuenta_el_gasto(self):
        for stop in ("max_turns", "refusal", None):
            estado, c, parche = self._con({"content": [{"type": "text", "text": "VEREDICTO: LIMPIO"}],
                                           "stop_reason": stop, "usage": {"input_tokens": 50, "output_tokens": 5}})
            with parche, self.assertRaises(RuntimeError):
                vis.revisa(c, "contexto", "texto")
            self.assertGreaterEqual(estado.d["tokens"], 55)
        estado, c, parche = self._con({"content": [{"type": "text", "text": "VEREDICTO: LIMPIO"}],
                                       "stop_reason": "end_turn", "usage": {}})
        with parche:
            self.assertTrue(vis.revisa(c, "contexto", "texto")[0])

    def test_radar_incompleto_no_guarda(self):
        estado, c, parche = self._con(dict(claude_plan.interpreta(BUSQUEDA), stop_reason="max_turns"))
        with tempfile.TemporaryDirectory() as d, parche:
            with self.assertRaises(RuntimeError):
                vis.radar(c, estado, [{"id": "X", "idioma": "es", "pregunta": "p"}], d)
            self.assertEqual(os.listdir(d), [])

    def test_url_sin_respaldo_no_es_cita(self):
        estado, c, parche = self._con(claude_plan.interpreta(BUSQUEDA))
        with tempfile.TemporaryDirectory() as d, parche:
            vis.radar(c, estado, [{"id": "X", "idioma": "es", "pregunta": "p"}], d)
            self.assertFalse(os.path.exists(os.path.join(d, "radar.csv")))
            fila = vis.lee_radar(d)[0][0]
        self.assertEqual((fila["citada"], fila["mencion"], fila["en_resultados"], fila["sin_respaldo"]),
                         ("no", "no", "no", "sí"))
        respaldada = BUSQUEDA.replace("https://foro.example.com/t/1", "https://www.grupoavanzaconsultores.es/x.html") \
            .replace("y https://grupoavanzaconsultores.es", "y https://www.grupoavanzaconsultores.es")
        r = claude_plan.interpreta(respaldada)
        self.assertTrue(vis.medida_plan(vis.texto_de(r["content"]), r["content"])["citada"])

    def test_enlace_intermedio_no_es_cita(self):
        nuestra = "https://grupoavanzaconsultores.es/x.html"
        s = flujo(
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "t1", "name": "WebSearch", "input": {}}], "stop_reason": None}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content":
                'Links: [{"title":"A","url":"' + nuestra + '"}]'}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": f"Veo {nuestra}, sigo. Grupo Avanza."},
                {"type": "tool_use", "id": "t2", "name": "WebSearch", "input": {}}], "stop_reason": None}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t2", "content": "Links: []"}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Respuesta final."}],
                                              "stop_reason": None}},
            {"type": "result", "subtype": "success", "is_error": False, "stop_reason": "end_turn",
             "result": "Respuesta final.", "usage": {}})
        r = claude_plan.interpreta(s)
        self.assertEqual(vis.texto_de(r["content"]), "Respuesta final.")
        m = vis.medida_plan(vis.texto_de(r["content"]), r["content"])
        self.assertEqual((m["citada"], m["mencion"], m["en_resultados"]), (False, False, True))
        self.assertEqual(r["busquedas_ok"], 2)

    def test_texto_junto_o_tras_la_herramienta_no_es_respuesta(self):
        nuestra = "https://grupoavanzaconsultores.es/x.html"
        usa = {"type": "tool_use", "id": "t2", "name": "WebSearch", "input": {}}
        texto = {"type": "text", "text": f"Veo {nuestra}."}
        for partes in ([[usa, texto]], [[usa], [texto]], [[texto, usa]]):
            s = flujo(
                {"type": "assistant", "message": {"content": [dict(usa, id="t1")]}},
                {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content":
                    'Links: [{"title":"A","url":"' + nuestra + '"}]'}]}},
                *[{"type": "assistant", "message": {"content": p}} for p in partes],
                {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t2", "content": "[]"}]}},
                {"type": "assistant", "message": {"content": [{"type": "text", "text": "Final."}]}},
                {"type": "result", "subtype": "success", "is_error": False, "stop_reason": "end_turn", "result": "Final.",
                 "usage": {}})
            r = claude_plan.interpreta(s)
            self.assertEqual(vis.texto_de(r["content"]), "Final.")
            self.assertFalse(vis.medida_plan("Final.", r["content"])["citada"])

    def test_un_solo_proceso_por_comprobacion_del_tope(self):
        mal = mock.Mock(stdout=resultado("", stop=None, subtype="error_during_execution", is_error=True).encode(),
                        stderr=b"overloaded_error 529", returncode=1)
        estado = vis.Estado("/no/existe/estado.json")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "t"}),                 mock.patch.object(claude_plan.time, "sleep"), mock.patch.object(vis, "TOPE_TOKENS", 200000),                 mock.patch.object(claude_plan.subprocess, "run", return_value=mal) as run:
            estado.d["tokens"] = 170000
            with self.assertRaises(RuntimeError):
                vis.Claude("", estado, plan=True).pide("m", "s", "u")
            self.assertEqual(run.call_count, 1)
            self.assertGreater(estado.d["tokens"], 170000)
            with self.assertRaises(vis.SinSaldo):
                vis.Claude("", estado, plan=True).pide("m", "s", "u")
            self.assertEqual(run.call_count, 1)

    def test_a_mitad_del_tope_el_radar_deja_sitio_a_la_produccion(self):
        for antes, llamadas in ((100000, 0), (99999, 1)):
            estado, c, parche = self._con({})
            estado.d["tokens"] = antes
            with tempfile.TemporaryDirectory() as d, mock.patch.object(vis, "TOPE_TOKENS", 200000),                     mock.patch.object(c, "pide", side_effect=vis.SinSaldo("x")) as pide:
                try:
                    vis.radar(c, estado, [{"id": "X", "idioma": "es", "pregunta": "p"}], d)
                except vis.SinSaldo:
                    pass
            self.assertEqual(pide.call_count, llamadas)

    def test_respuesta_vacia_no_guarda_y_cuenta_el_gasto(self):
        for texto in ("", "  \n "):
            evs = [json.loads(l) for l in BUSQUEDA.splitlines()]
            evs[3]["message"]["content"] = [{"type": "text", "text": texto}] if texto else []
            evs[4]["result"] = texto
            estado, c, parche = self._con(claude_plan.interpreta(flujo(*evs)))
            with tempfile.TemporaryDirectory() as d, parche:
                with self.assertRaises(RuntimeError):
                    vis.radar(c, estado, [{"id": "X", "idioma": "es", "pregunta": "p"}], d)
                self.assertEqual(os.listdir(d), [])
            self.assertGreater(estado.d["tokens"], 15000)

    def test_texto_anterior_no_suple_a_la_respuesta_terminal(self):
        nuestra = "https://grupoavanzaconsultores.es/x.html"
        for final in ("", "Final sin enlaces."):
            evs = [json.loads(l) for l in BUSQUEDA.splitlines()]
            res = evs[2]["message"]["content"][0]
            res["content"] = res["content"].replace("https://foro.example.com/t/1", nuestra)
            evs[3]["message"]["id"] = "anterior"
            evs.insert(4, {"type": "assistant", "message": {
                "id": "ultima", "stop_reason": "end_turn", "content": [{"type": "text", "text": final}] if final else []}})
            evs[-1]["result"] = final
            estado, c, parche = self._con(claude_plan.interpreta(flujo(*evs)))
            with tempfile.TemporaryDirectory() as d, parche:
                if final:
                    vis.radar(c, estado, [{"id": "X", "idioma": "es", "pregunta": "p"}], d)
                    fila = vis.lee_radar(d)[0][0]
                    self.assertEqual((fila["citada"], fila["en_resultados"]), ("no", "sí"))
                else:
                    with self.assertRaises(RuntimeError):
                        vis.radar(c, estado, [{"id": "X", "idioma": "es", "pregunta": "p"}], d)
                    self.assertEqual(os.listdir(d), [])
            self.assertGreater(estado.d["tokens"], 15000)

    def _fallida(self, texto):
        return flujo(
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "t1", "name": "WebSearch", "input": {}}], "stop_reason": None}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": True,
                "content": 'error {"url":"https://grupoavanzaconsultores.es/x.html"}'}]}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": texto}], "stop_reason": None}},
            {"type": "result", "subtype": "success", "is_error": False, "stop_reason": "end_turn", "result": texto,
             "usage": {"input_tokens": 50, "output_tokens": 5}})

    def test_busqueda_fallida_no_guarda_y_cuenta_el_gasto(self):
        for texto in ("No he podido buscar.", "Fuente: https://grupoavanzaconsultores.es/x.html"):
            r = claude_plan.interpreta(self._fallida(texto))
            self.assertEqual((r["busquedas_ok"], vis.urls_de(r["content"])), (0, []))
            self.assertFalse(vis.medida_plan(texto, r["content"])["citada"])
            estado, c, parche = self._con(r)
            with tempfile.TemporaryDirectory() as d, parche:
                with self.assertRaises(RuntimeError):
                    vis.radar(c, estado, [{"id": "X", "idioma": "es", "pregunta": "p"}], d)
                self.assertEqual(os.listdir(d), [])
            self.assertGreaterEqual(estado.d["tokens"], 55)

    def test_dominio_por_host(self):
        self.assertTrue(vis.es_nuestro("https://www.grupoavanzaconsultores.es/a"))
        for u in ("https://otra.es/?u=grupoavanzaconsultores.es", "https://grupoavanzaconsultores.es.mal.com/",
                  "https://nogrupoavanzaconsultores.es/"):
            self.assertFalse(vis.es_nuestro(u), u)


if __name__ == "__main__":
    unittest.main()
