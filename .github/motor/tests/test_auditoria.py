"""Lectura de la web por la API: qué se manda, cómo se cuenta y qué pasa cuando algo falla. Sin red."""
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error

MOTOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MOTOR))
sys.path.insert(0, str(MOTOR / "tests"))
import auditoria  # noqa: E402
import gasto  # noqa: E402

PAGINA = """<!DOCTYPE html><html lang="{lang}"><head><title>{t} | Avanza</title><meta name="description" content="D {t}">
{alt}{robots}<script>var no = "secreto";</script></head><body><header><nav><a href="index.html">Menú</a></nav></header>
<main><h1>{t}</h1><p>Texto largo de {t} con <a href="contacto.html?pagina=x.html">un enlace</a> y
<a href="https://www.boe.es/a">otro fuera</a>.</p><a href="en.html"><svg><path d="M0"/></svg></a><ul><li>Uno</li><li>Dos</li></ul>
<p>{relleno}</p></main><footer>Pie</footer></body></html>"""


def web(carpeta, **paginas):
    for nombre, (lang, t, parejas, robots) in paginas.items():
        alt = "".join(f'<link rel="alternate" hreflang="x" href="https://grupoavanzaconsultores.es/{q}">\n' for q in parejas)
        Path(carpeta, nombre.replace("__", "-") + ".html").write_text(
            PAGINA.format(lang=lang, t=t, alt=alt, robots=robots, relleno="palabra " * 40), encoding="utf-8")


class Encargos(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        web(self.tmp.name, index=("es", "Inicio", ["en.html"], ""), en=("en", "Home", ["", "de.html"], ""),
            de=("de", "Start", [], '<meta name="robots" content="index,follow"><meta name="googlebot" content="noindex,follow">'), sola=("es", "Sola", [], ""),
            privacidad=("es", "Privacidad", [], ""), gracias=("es", "Gracias", [], ""),
            vieja=("es", "Vieja", [], '<meta http-equiv="refresh" content="0;url=index.html">'))
        self.paginas = auditoria.pon_enlaces(auditoria.paginas_de(self.tmp.name))

    def test_entran_las_publicas_y_no_las_legales_ni_las_que_redirigen(self):
        self.assertEqual([p["fichero"] for p in self.paginas], ["de.html", "en.html", "index.html", "sola.html"])

    def test_texto_sin_menu_ni_codigo_y_con_los_enlaces_internos(self):
        t = next(p for p in self.paginas if p["fichero"] == "sola.html")["texto"]
        self.assertTrue(t.startswith("# Sola"))
        self.assertIn("[un enlace](contacto.html)", t)
        self.assertIn("otro fuera", t)
        self.assertIn("- Uno", t)
        for no in ("Menú", "Pie", "secreto", "boe.es", "[](", "en.html"):
            self.assertNotIn(no, t)

    def test_tablas_definiciones_y_elementos_vecinos_no_se_pegan(self):
        Path(self.tmp.name, "tabla.html").write_text(
            '<html lang="es"><body><main><h1>T</h1><table><tr><th>Plazo</th><th>Qué</th></tr><tr><td>1 – 20 enero</td>'
            '<td>Retenciones</td></tr></table><dl><dt>Teléfono</dt><dd><a href="tel:1">614</a></dd></dl>'
            '<div><b>2011</b><span>Inicio</span></div><p><a href="uno.html">Escriba</a><a href="mailto:a">Correo</a></p>'
            '<p>le 1<sup>er</sup> janvier</p><div hidden><p>Esto no se ve <input name="x"> nada</p></div><p>Final</p>'
            '</main></body></html>', encoding="utf-8")
        t = auditoria.lee_pagina(self.tmp.name, "tabla.html")["texto"]
        lineas = [x.strip() for x in t.splitlines()]
        self.assertIn("| Plazo | Qué", lineas)
        self.assertIn("| 1 – 20 enero | Retenciones", lineas)
        self.assertIn("Teléfono: 614", lineas)
        self.assertIn("2011 Inicio", lineas)
        self.assertIn("[Escriba](uno.html) Correo", lineas)
        self.assertIn("le 1er janvier", lineas)
        self.assertNotIn("no se ve", t)
        self.assertEqual(lineas[-1], "Final")

    def test_calendario_real(self):
        t = auditoria.lee_pagina(str(MOTOR.parents[1]), "calendario-fiscal.html")["texto"]
        self.assertRegex(t, r"\| Plazo \| Qué se presenta \| A quién le toca\n ?\| 1 – 20 enero \| Retenciones")

    def test_enlaces_recibidos_en_todo_el_html_y_desde_el_contenido(self):
        for h, f in (("b.html", "b.html"), ("/b.html", "b.html"), ("./b.html#x", "b.html"), ("/", "index.html"),
                     ("https://www.grupoavanzaconsultores.es/b.html?pagina=a.html", "b.html"), ("#ancla", ""), ("", ""),
                     ("https://grupoavanzaconsultores.es", "index.html"), ("mailto:a@b.es", ""), ("tel:+34", ""),
                     ("https://otra.es/b.html", ""), ("guia.pdf", ""), (None, "")):
            self.assertEqual(auditoria.interno(h), f, h)
        with tempfile.TemporaryDirectory() as d:
            relleno = "palabra " * 40
            def pon(nombre, cuerpo):
                Path(d, nombre).write_text(f'<html lang="es"><body>{cuerpo}</body></html>', encoding="utf-8")
            pon("a.html", f'<nav><a href="/b.html">B</a></nav><main><h1>A</h1><p>{relleno}</p></main>')
            pon("b.html", f'<main><h1>B</h1><p>{relleno}</p><a href="b.html">yo</a></main>')
            pon("c.html", f'<main><nav class="crumbs" aria-label="Migas de pan"><a href="/">Inicio</a> / <a href="a.html">A</a>'
                          f'</nav><h1>C</h1><p>{relleno} <a href="https://www.grupoavanzaconsultores.es/b.html">B</a></p>'
                          '</main><footer><a href="a.html">A</a></footer>')
            por = {p["fichero"]: p["enlaces"] for p in auditoria.pon_enlaces(auditoria.paginas_de(d))}
        self.assertIn("la enlazan 2 páginas de la web, 1 desde su contenido", por["b.html"])
        self.assertIn("la enlazan 1 páginas de la web, 0 desde su contenido", por["a.html"])
        self.assertIn("la enlazan 0 páginas de la web, 0 desde su contenido", por["c.html"])

    def test_el_encargo_pide_evidencia(self):
        for modo in ("pagina", "idioma", "tema"):
            sistema = auditoria.cuerpo_de(modo, "x", "ÍNDICE", "22/12/2026")["system"][0]["text"]
            self.assertIn("¿has leído completas las páginas comparadas", sistema)
            self.assertIn("No deduzcas duplicidad del título ni falta de demanda", sistema)
            self.assertIn("ni la web oficial, ni la competencia", sistema)       # no se le pide lo que no puede saber
            for no in ("ya ha leído", "que no esté en la web oficial", "más clientes traerían", "ya no se ofrece"):
                self.assertNotIn(no, sistema)
        for modo in ("pagina", "idioma"):
            self.assertIn('"hipotesis"', auditoria.FORMATO[modo])
        self.assertIn("es una hipótesis, porque no la has leído", auditoria.FORMATO["pagina"])

    def test_reparto_por_modos(self):
        porpagina = auditoria.encargos("pagina", self.paginas)
        self.assertEqual(len(porpagina), 4)
        self.assertIn("HTML con directiva noindex; estado real en Google sin comprobar", dict(porpagina)["de.html"])
        self.assertNotIn("noindex", dict(porpagina)["en.html"])
        self.assertEqual([k for k, _ in auditoria.encargos("pagina", self.paginas, {"en.html"})], ["en.html"])
        self.assertEqual([k for k, _ in auditoria.encargos("idioma", self.paginas)], ["de", "en", "es"])
        ((clave, texto),) = auditoria.encargos("tema", self.paginas)       # index, en y de; la suelta no entra
        self.assertEqual((clave, texto.count("=== ")), ("tema-01", 3))
        self.assertNotIn("sola.html", texto)
        with mock.patch.object(auditoria, "TOPE_TEMA", 10):
            self.assertEqual(len(auditoria.encargos("tema", self.paginas)), 1)    # un grupo no se parte

    def test_cuerpo_con_cota_y_sin_datos_internos(self):
        for modo in auditoria.FORMATO:
            c = auditoria.cuerpo_de(modo, "x", "ÍNDICE", "22/12/2026")
            self.assertGreater(gasto.cota(c["model"], c), 0)
            self.assertIn("Hoy es 22/12/2026", c["system"][0]["text"])
            self.assertEqual(len(c["system"]), 2 if modo == "pagina" else 1)


class Fichas(unittest.TestCase):
    """El borrador de una página de servicio: qué páginas la acompañan y qué se le pide."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        def pagina(nombre, lang, enlaces=(), parejas=(), relleno=40):
            cuerpo = "".join(f'<p>Véase <a href="{e}?pagina={nombre}">{e}</a>.</p>' for e in enlaces)
            alt = "".join(f'<link rel="alternate" hreflang="x" href="https://grupoavanzaconsultores.es/{q}">' for q in parejas)
            Path(self.tmp.name, nombre).write_text(
                f'<!DOCTYPE html><html lang="{lang}"><head><title>{nombre}</title>{alt}</head><body><main><h1>{nombre}</h1>'
                f'<p>{"palabra " * relleno}</p>{cuerpo}</main></body></html>', encoding="utf-8")
        pagina("de-service-x.html", "de", ["de-guia.html", "de-kontakt.html", "guide.html"], ["service-x.html", "ru-x.html", "fr-x.html"])
        pagina("service-x.html", "en")
        pagina("fr-x.html", "fr")
        pagina("ru-x.html", "ru")
        pagina("de-guia.html", "de")
        pagina("de-otra.html", "de", ["de-service-x.html"])
        pagina("de-ajena.html", "de")
        pagina("guide.html", "en")
        pagina("de-kontakt.html", "de", ["de-service-x.html"])
        pagina("de.html", "de", ["de-service-x.html"])
        self.paginas = auditoria.pon_enlaces(auditoria.paginas_de(self.tmp.name))
        self.ficha = next(p for p in self.paginas if p["fichero"] == "de-service-x.html")

    def apoyo(self):
        return [p["fichero"] for p in auditoria.apoyo_de(self.ficha, self.paginas)]

    def test_solo_las_pedidas(self):
        self.assertEqual(auditoria.encargos("ficha", self.paginas), [])
        self.assertEqual(auditoria.encargos("ficha", self.paginas, {"no-existe.html"}), [])
        ((clave, texto),) = auditoria.encargos("ficha", self.paginas, {"de-service-x.html"})
        self.assertEqual(clave, "de-service-x.html")
        self.assertTrue(texto.startswith("FICHA\n=== de-service-x.html"))
        self.assertLess(texto.index("PÁGINAS DE APOYO"), texto.index("=== service-x.html"))

    def test_apoyo_del_mismo_tramite(self):
        # primero dos versiones de la ficha, luego las guías de su idioma, luego las demás versiones; ni portada, ni
        # formulario, ni una guía de otro idioma, ni una que no trata el trámite, ni ella misma
        self.assertEqual(self.apoyo(), ["service-x.html", "fr-x.html", "de-guia.html", "de-otra.html", "ru-x.html"])

    def test_la_que_no_cabe_se_salta(self):
        grande = next(p for p in self.paginas if p["fichero"] == "de-guia.html")
        grande["texto"] = "x" * (auditoria.TOPE_APOYO + 1)
        self.assertEqual(self.apoyo(), ["service-x.html", "fr-x.html", "de-otra.html", "ru-x.html"])

    def test_el_encargo_solo_admite_datos_con_su_cita(self):
        c = auditoria.cuerpo_de("ficha", "x", "ÍNDICE", "22/12/2026")
        (sistema,) = c["system"]
        for si in ("copiada carácter a carácter", "va en «faltan». No lo escribas", "Sin precios que la ficha no tenga",
                   "Steuerberater", '"c": [["x.html", "cita literal de esa página"]]', "Hoy es 22/12/2026",
                   "Los encabezados y las preguntas no llevan ningún dato que no esté, con su cita, en el texto de debajo"):
            self.assertIn(si, sistema["text"])
        self.assertNotIn("Lees la web", sistema["text"])          # no hereda el papel de lector
        self.assertEqual(c["max_tokens"], auditoria.SALIDA["ficha"])
        self.assertEqual(auditoria.FORMATO["ficha"].count('"c": [['), 5)      # título, párrafo, lista, respuesta y cambio
        self.assertIn('"titulo": "encabezado que diga algo", "c": [[', auditoria.FORMATO["ficha"])

    def test_una_ficha_cabe_en_la_plaza_minima_y_no_sale_si_ya_no_queda_saldo(self):
        c = auditoria.cuerpo_de("ficha", "x" * auditoria.TOPE_APOYO, "", "22/12/2026")
        cota = gasto.cota(c["model"], c)
        self.assertLess(cota, 1.0)                     # cabe hasta en la plaza más pequeña que admite el flujo
        bolsa = auditoria.Bolsa(mock.Mock(usd=1.0, dia=gasto.hoy_madrid().isoformat()))
        bolsa.gastado = 1.0 - cota + 0.001
        with self.assertRaises(gasto.SinPresupuesto):  # con lo ya gastado no cabe: no sale
            bolsa.autoriza(c)

    def test_las_lecturas_largas_de_la_web_de_hoy_caben_en_un_dia(self):
        # con el tope de salida nuevo, un idioma entero o un lote de temas no puede pasar de lo que admite un día
        web_real = auditoria.pon_enlaces(auditoria.paginas_de(str(MOTOR.parents[1])))
        for modo in ("idioma", "tema"):
            trabajo = auditoria.encargos(modo, web_real)
            self.assertTrue(trabajo)
            for clave, usuario in trabajo:
                c = auditoria.cuerpo_de(modo, usuario, "", "22/12/2026")
                self.assertLess(gasto.cota(c["model"], c), gasto.umbral_revision(), clave)

    def test_un_idioma_que_no_cabe_va_por_partes_y_no_pierde_ninguna_pagina(self):
        web = [dict(p) for p in self.paginas if p["idioma"] == "de"]
        self.assertGreater(len(web), 1)
        enteras = [auditoria.entera(p) for p in web]
        with mock.patch.object(auditoria, "TOPE_IDIOMA", len(enteras[0].encode("utf-8")) + 1):
            partes = auditoria.encargos("idioma", web)
            self.assertGreater(len(partes), 1)
            self.assertEqual([k for k, _ in partes], [f"de-{n}" for n in range(1, len(partes) + 1)])
            juntas = "\n".join(t.split("\n\n", 1)[1] for _, t in partes)
            self.assertEqual(juntas, "\n".join(enteras))                       # todas, una vez y en su orden
            self.assertEqual(auditoria.encargos("idioma", web, {"de"}), partes)   # pedir el idioma da todas sus partes
            self.assertEqual(auditoria.encargos("idioma", web, {"de-2"}), partes[1:2])

    def test_coteja_cada_cita_con_su_pagina(self):
        self.ficha["texto"] = "El plazo es del [1 al 20 de enero](x.html) y l’impôt se paie en ligne."
        cita = lambda t, f="de-service-x.html": [[f, t]]       # noqa: E731
        buena, falsa = cita("plazo es del 1 al 20 de enero"), cita("del 1 al 31 de enero")
        def borrador(**x):
            return dict({"secciones": [{"titulo": "T", "c": buena, "parrafos": [{"t": "P", "c": buena}],
                                        "lista": [{"t": "L", "c": cita("l'impôt se paie en ligne")}]}],
                         "preguntas": [{"pregunta": "¿?", "respuesta": "R", "c": buena}],
                         "cambiar": [{"de": "a", "a": "B", "c": buena}], "faltan": ["algo"]}, **x)
        self.assertEqual(auditoria.coteja(borrador(), self.paginas), ([], []))
        mal = auditoria.coteja(borrador(preguntas=[{"pregunta": "¿?", "respuesta": "R", "c": falsa + buena}]), self.paginas)
        self.assertEqual(mal, (falsa, []))                                  # una cita inventada se ve aunque haya otra buena
        de_otra = cita("plazo es del 1 al 20 de enero", "service-x.html")   # existe, pero no en la página que dice
        self.assertEqual(auditoria.coteja(borrador(cambiar=[{"de": "a", "a": "B", "c": de_otra}]), self.paginas), (de_otra, []))
        no_hay = cita("el plazo es del 1", "no-existe.html")
        self.assertEqual(auditoria.coteja(borrador(cambiar=[{"a": "B", "c": no_hay}]), self.paginas), (no_hay, []))
        for c in ([], None, "texto", [["solo-fichero.html"]], cita("  "), cita("&nbsp;"), cita("&nbsp;", "no-existe.html"),
                  cita("el plazo es"), [[["de-service-x.html"], "el plazo es del 1"]], [[{"f": 1}, "el plazo es del 1"]],
                  [["de-service-x.html", 7]], [{"de-service-x.html": "el plazo es del 1"}]):  # sin cita, con otra forma o corta
            self.assertEqual(auditoria.coteja({"preguntas": [{"respuesta": "R", "c": c}]}, self.paginas), ([], ["R"]))
        viejo = {"secciones": [{"titulo": "T", "c": buena, "parrafos": ["suelto"], "lista": []}]}   # el formato anterior
        self.assertEqual(auditoria.coteja(viejo, self.paginas), ([], ["suelto"]))
        self.assertEqual(auditoria.coteja({"secciones": "roto", "preguntas": None}, self.paginas), ([], []))

    def test_deja_sitio_para_pensar(self):
        # el modelo piensa siempre y eso cuenta en la salida: con 10.000 o menos, fichas cortadas sin texto (22/12/2026)
        self.assertGreaterEqual(min(auditoria.SALIDA.values()), 16000)

    def test_el_flujo_la_admite(self):
        yml = (MOTOR.parent / "workflows" / "auditoria.yml").read_text(encoding="utf-8")
        self.assertIn('case "$MODO" in pagina|idioma|tema|ficha) ;;', yml)


class Flujo(unittest.TestCase):
    YML = (MOTOR.parent / "workflows" / "auditoria.yml").read_text(encoding="utf-8")

    def test_solo_a_mano_sin_paquetes_de_fuera_y_con_permisos_justos(self):
        self.assertRegex(self.YML, r"on:\n  workflow_dispatch:\n")
        for no in ("push:", "schedule:", "pull_request", "pip install", "npm ", "curl "):
            self.assertNotIn(no, self.YML)
        self.assertIn("\npermissions: {}\n", self.YML)
        self.assertEqual(self.YML.count("if: github.ref == 'refs/heads/main'"), 1)
        trabajos = {t.split(":")[0]: t for t in re.split(r"\n  (?=[a-z]+:\n)", self.YML.split("\njobs:")[1]) if t}
        self.assertEqual(sorted(trabajos), ["gasto", "lee", "reserva"])
        for nombre, t in trabajos.items():            # quien llama al modelo no puede escribir, y quien escribe no lo llama
            self.assertEqual("contents: write" in t, nombre in ("reserva", "gasto"), nombre)
            self.assertEqual("ANTHROPIC_API_KEY" in t, nombre == "lee", nombre)
        self.assertIn("persist-credentials: false", trabajos["lee"])
        self.assertIn("retention-days: 1\n", trabajos["lee"])
        for accion in re.findall(r"uses: (\S+)", self.YML):      # las mismas que ya usan los demás flujos
            self.assertIn(accion, ("actions/checkout@v5", "actions/upload-artifact@v7", "actions/download-artifact@v8"))

    def test_gasta_dentro_del_tope_comun_y_deja_sitio_a_las_revisiones(self):
        self.assertIn("--flujo auditoria --clase redaccion", self.YML)
        with self.assertRaises(gasto.SinPresupuesto):                  # con lo de los demás, no pasa del tope de día
            gasto.comprueba(2.5, 2.5, "redaccion", 4.0, gasto.hoy_madrid())
        with self.assertRaises(gasto.SinPresupuesto):                  # desde el 80 %, solo revisión
            gasto.comprueba(4.8, 4.8, "redaccion", 1.0, gasto.hoy_madrid())
        gasto.comprueba(4.8, 4.8, "revision", 1.0, gasto.hoy_madrid())


class Respuesta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def bien(texto='{"nota": 7}', parada="end_turn"):
    return Respuesta(json.dumps({"model": auditoria.MODELO, "stop_reason": parada, "usage": {
        "input_tokens": 1000, "output_tokens": 100}, "content": [{"type": "text", "text": texto}]}).encode())


def http(codigo):
    return urllib.error.HTTPError(auditoria.URL, codigo, "x", {}, io.BytesIO(b"{}"))


class Llamadas(unittest.TestCase):
    """Con la plaza del lote: no se pasa de ella, y lo que queda escrito es lo que cierra el contador."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def bolsa(self, usd=5.0, dia=None):
        self.salida = Path(self.tmp.name, "r.json")
        return auditoria.Bolsa(gasto.Plaza({"id": "p1", "usd": usd, "dia": dia or gasto.hoy_madrid().isoformat()},
                                           str(self.salida)))

    def escrito(self):
        d = json.loads(self.salida.read_text(encoding="utf-8"))
        return d["reserva"], d["estado"], round(gasto.coste(d["modelo"], d["uso"]), 6) if d["modelo"] else None

    def cuerpo(self):
        return auditoria.cuerpo_de("pagina", "página", "índice", "23/12/2026")

    def test_llama_y_deja_escrito_el_gasto_acumulado(self):
        bolsa, abre = self.bolsa(), mock.Mock(side_effect=lambda *a, **k: bien())
        r = auditoria.llama("k", self.cuerpo(), bolsa, abre=abre)
        self.assertEqual(auditoria.ficha(r)[1], {"nota": 7})
        self.assertEqual(self.escrito(), ("p1", "usado", 0.006))             # 1000 × 4 + 100 × 20, por millón
        auditoria.llama("k", self.cuerpo(), bolsa, abre=abre)
        self.assertEqual(self.escrito(), ("p1", "usado", 0.012))
        self.assertEqual(json.loads(abre.call_args.args[0].data)["model"], "claude-opus-5-5")

    def test_lo_dudoso_cuenta_como_lo_mas_que_podia_costar(self):
        bolsa, espera, cota = self.bolsa(), mock.Mock(), gasto.cota(auditoria.MODELO, self.cuerpo())
        abre = mock.Mock(side_effect=[http(529), http(500), bien()])
        auditoria.llama("k", self.cuerpo(), bolsa, abre=abre, espera=espera)
        self.assertEqual(abre.call_count, 3)
        self.assertAlmostEqual(bolsa.gastado, cota + 0.006, places=4)        # el 529 no se cobra; el 500 no se sabe
        with self.assertRaises(RuntimeError):
            auditoria.llama("k", self.cuerpo(), bolsa, abre=mock.Mock(side_effect=http(400)), espera=espera)
        self.assertAlmostEqual(bolsa.gastado, cota + 0.006, places=4)

    def test_una_respuesta_sin_contadores_no_sale_gratis(self):
        for uso in ({}, {"input_tokens": 1000}, {"output_tokens": 5}, {"input_tokens": -1000, "output_tokens": 0},
                    {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": -9}, {"input_tokens": "9", "output_tokens": 5},
                    {"input_tokens": 1000, "output_tokens": 100, "cache_creation": {"ephemeral_5m_input_tokens": 100000}},
                    [], None):
            bolsa, cota = self.bolsa(usd=50), gasto.cota(auditoria.MODELO, self.cuerpo())
            mala = json.dumps({"content": [], "stop_reason": "end_turn", "usage": uso}).encode()
            with self.assertRaises(RuntimeError):
                auditoria.llama("k", self.cuerpo(), bolsa, abre=mock.Mock(side_effect=lambda *a, **k: Respuesta(mala)),
                                espera=mock.Mock())
            self.assertGreaterEqual(bolsa.gastado, 3 * cota - 1e-6, uso)

    def test_no_pasa_de_su_plaza_ni_sirve_la_de_otro_dia(self):
        cota, abre = gasto.cota(auditoria.MODELO, self.cuerpo()), mock.Mock(side_effect=lambda *a, **k: bien())
        bolsa = self.bolsa(usd=cota + 0.005)
        auditoria.llama("k", self.cuerpo(), bolsa, abre=abre)
        for b in (bolsa, self.bolsa(dia="2026-01-01")):
            with self.assertRaises(gasto.SinPresupuesto):
                auditoria.llama("k", self.cuerpo(), b, abre=abre)
        self.assertEqual(abre.call_count, 1)

    def test_un_corte_a_media_llamada_deja_la_plaza_incierta(self):
        with self.assertRaises(KeyboardInterrupt):
            auditoria.llama("k", self.cuerpo(), self.bolsa(), abre=mock.Mock(side_effect=KeyboardInterrupt))
        self.assertEqual(self.escrito(), ("p1", "incierto", None))

    def test_json_roto_o_cortado_conserva_el_texto(self):
        for r, motivo in ((bien("no es json"), "sin JSON válido"), (bien('{"nota": 7', "max_tokens"), "cortada: max_tokens")):
            texto, objeto, m = auditoria.ficha(json.loads(r.read()))
            self.assertEqual((bool(texto), objeto, m), (True, None, motivo))


class Programa(unittest.TestCase):
    """La pasada entera: guarda lo leído aunque pare a medias, y en el registro no sale lo que dice cada ficha."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.web, self.salida = Path(self.tmp.name, "web"), Path(self.tmp.name, "salida")
        self.web.mkdir()
        web(self.web, uno=("es", "Uno", [], ""), dos=("es", "Dos", [], ""), tres=("es", "Tres", [], ""))

    def ejecuta(self, efectos, *extra):
        with mock.patch.object(auditoria, "llama", side_effect=efectos), \
                mock.patch.dict(os.environ, {
                    "ANTHROPIC_API_KEY": "k", "AVANZA_GASTO_SALIDA": str(Path(self.tmp.name, "gasto.json")),
                    "AVANZA_GASTO_PLAZA": '{"id": "p1", "usd": 5, "dia": "2026-12-23"}'}), \
                mock.patch("sys.stdout", new=io.StringIO()) as registro:
            codigo = auditoria.main(["--raiz", str(self.web), "--modo", "pagina", "--salida", str(self.salida), *extra])
        return codigo, registro.getvalue()

    def lee(self):
        fichas = []
        for ruta in sorted(self.salida.iterdir()):
            self.assertRegex(ruta.name, r"^pagina-[a-z-]+\.json$")
            fichas.append(json.loads(ruta.read_text(encoding="utf-8")))
        return fichas

    @staticmethod
    def r(texto):
        return json.loads(bien(texto).read())

    def test_todo_bien(self):
        codigo, registro = self.ejecuta([self.r('{"nota": 1, "motivo": "PRIVADO"}')] * 3)
        self.assertEqual(codigo, 0)
        self.assertEqual([x["clave"] for x in self.lee()], ["dos.html", "tres.html", "uno.html"])
        self.assertNotIn("PRIVADO", registro)

    def test_con_registro_salen_las_fichas_enteras_y_se_recomponen(self):
        malo = '{"nota": 1, "motivo": "ñ\\n::error::x ##[error]y ##[add-mask]z \u2028::warning::w ' + "a " * 10000 + '"}'
        codigo, registro = self.ejecuta([self.r(malo), self.r("{}"), self.r("roto")], "--registro")
        self.assertEqual(codigo, 0)
        partes = {}
        for linea in registro.split("\n"):
            self.assertNotIn("##[", linea)
            if linea.startswith("FICHA "):
                _, clave, orden, trozo = linea.split(" ", 3)
                partes.setdefault(clave, []).append((orden, trozo.strip()[1:-1]))
        for trozos in partes.values():
            self.assertEqual([o for o, _ in trozos], [f"{i}/{len(trozos)}" for i in range(1, len(trozos) + 1)])
        self.assertGreater(len(partes["dos.html"]), 2)
        self.assertEqual([json.loads("".join(t for _, t in partes[x["clave"]])) for x in self.lee()], self.lee())
        ordenes = [x for x in registro.splitlines() if x.lstrip().startswith("::")]
        self.assertEqual(ordenes, ["::warning::uno.html: sin JSON válido"])

    def test_una_ficha_guarda_sus_citas_falsas_y_el_registro_solo_las_cuenta(self):
        borrador = {"preguntas": [{"pregunta": "¿?", "respuesta": "PRIVADO", "c": [["uno.html", "una frase inventada entera"]]},
                                  {"pregunta": "¿?", "respuesta": "SIN", "c": [[["uno.html"], "una cita con otra forma"]]}]}
        with mock.patch.object(auditoria, "llama", side_effect=[self.r(json.dumps(borrador))]), \
                mock.patch.dict(os.environ, {
                    "ANTHROPIC_API_KEY": "k", "AVANZA_GASTO_SALIDA": str(Path(self.tmp.name, "gasto.json")),
                    "AVANZA_GASTO_PLAZA": '{"id": "p1", "usd": 5, "dia": "2026-12-23"}'}), \
                mock.patch("sys.stdout", new=io.StringIO()) as registro:
            auditoria.main(["--raiz", str(self.web), "--modo", "ficha", "--salida", str(self.salida), "--paginas", "uno.html"])
        dato = json.loads((self.salida / "ficha-uno.json").read_text(encoding="utf-8"))
        self.assertEqual((dato["citas_falsas"], dato["sin_cita"]), ([["uno.html", "una frase inventada entera"]], ["SIN"]))
        self.assertIn("uno.html: 1 citas no están literales en su página y 1 textos van sin cita", registro.getvalue())
        self.assertNotIn("PRIVADO", registro.getvalue())

    def test_una_ficha_con_otra_forma_se_guarda_y_no_corta_la_pasada(self):
        web(self.web, uno=("es", "Uno", [], ""), dos=("es", "Dos", [], ""), tres=("es", "Tres", [], ""))
        rotas = [self.r('[{"titulo": "una lista"}]'), self.r('{"preguntas": [{"respuesta": "R", "c": [[["x"], "cita"]]}]}'), self.r("7")]
        with mock.patch.object(auditoria, "ficha", side_effect=[([], [1], "sin JSON válido"), ("", json.loads(
                rotas[1]["content"][0]["text"]), ""), ("7", 7, "sin JSON válido")]):
            codigo, registro = self.ejecuta(rotas, "--modo", "ficha", "--paginas", "uno.html,dos.html,tres.html")
        self.assertEqual(codigo, 0)
        self.assertIn("ficha: 3 de 3", registro)
        self.assertEqual(len(list(self.salida.iterdir())), 3)

    def test_un_fallo_no_corta_y_sale_en_rojo(self):
        codigo, _ = self.ejecuta([RuntimeError("API 500"), self.r("{}"), self.r("roto")])
        self.assertEqual(codigo, 1)
        self.assertEqual([(x["clave"], x["motivo"]) for x in self.lee()], [("tres.html", ""), ("uno.html", "sin JSON válido")])

    def test_sin_presupuesto_para_y_conserva_lo_leido(self):
        codigo, registro = self.ejecuta([self.r("{}"), gasto.SinPresupuesto("tope de día", "dia")])
        self.assertEqual(codigo, 0)
        self.assertEqual(len(self.lee()), 1)
        self.assertIn("Faltan 2: tres.html,uno.html", registro)

    def test_sin_plaza_no_lee(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"}), mock.patch("sys.stdout", new=io.StringIO()), \
                mock.patch.object(auditoria, "llama") as llama:
            os.environ.pop("AVANZA_GASTO_PLAZA", None)
            self.assertEqual(auditoria.main(["--raiz", str(self.web), "--modo", "pagina", "--salida", str(self.salida)]), 1)
        llama.assert_not_called()

    def test_un_corte_en_seco_conserva_lo_ya_leido(self):
        with self.assertRaises(KeyboardInterrupt):
            self.ejecuta([self.r('{"nota": 1}'), KeyboardInterrupt()])
        self.assertEqual([x["json"] for x in self.lee()], [{"nota": 1}])

    def test_datos_que_no_dan_nada_salen_en_rojo(self):
        self.assertEqual(self.ejecuta([], "--paginas", "no-existe.html")[0], 1)


if __name__ == "__main__":
    unittest.main()
