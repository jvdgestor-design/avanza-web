"""El escritor por la API: qué trozos enseña, qué cambios deja pasar y cómo los pone. Sin red y sin modelo."""
import datetime
import json
from pathlib import Path
import sys
import tempfile
import unittest

MOTOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MOTOR))
import auditoria  # noqa: E402
import gasto  # noqa: E402
import mejora as m  # noqa: E402

PAGINA = """<!DOCTYPE html>
<html lang="es"><head><title>Prueba</title>
<script type="application/ld+json">{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": "¿Hay plazo?", "acceptedAnswer": {"@type": "Answer", "text": "Sí, 30 días."}}, {"@type": "Question", "name": "¿Se paga?", "acceptedAnswer": {"@type": "Answer", "text": "A veces."}}]}</script>
</head><body><main><nav class="crumbs"><a href="/">Inicio</a></nav><h1>Título de prueba</h1>
<p class="firma">Asesor</p><p class="lead">El tipo es del 19&nbsp;% y el plazo, de 30 días.</p>
<h2 id="uno">Un apartado</h2><p>Según la <a href="https://www.boe.es/buscar/act.php?id=BOE-A-2000-1#a5">Ley, artículo 5</a>.</p>
<ul><li>Primero</li><li>Segundo</li></ul><p>Otro párrafo.</p>
<div class="tabla"><table class="tabla-plazos"><caption>Casos</caption><thead><tr><th>Caso</th><th>Plazo</th></tr></thead><tbody><tr><td>A</td><td>30 días</td></tr></tbody></table></div>
<h2>Preguntas</h2><details><summary>¿Hay plazo?</summary><p>Sí, 30 días.</p></details><details><summary>¿Se paga?</summary><p>A veces.</p></details>
</main></body></html>"""
NORMA = {"BOE-A-2000-1#a5": "[VIGENTE HOY] Artículo 5. El tipo de gravamen será del 19 por 100. El plazo de presentación será de veinte días hábiles y la multa, de 1.500,00 euros."}
CITA = ["BOE-A-2000-1#a5", "El plazo de presentación será de veinte días hábiles"]


class Paginas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        Path(self.tmp.name, "prueba.html").write_text(PAGINA, encoding="utf-8")
        Path(self.tmp.name, "otra.html").write_text(PAGINA, encoding="utf-8")
        self.ts = m.trozos(PAGINA)

    def n(self, texto):
        return next(t["n"] for t in self.ts if texto in m.llano(PAGINA[t["da"]:t["dz"]]))

    def valida(self, **c):
        return m.valida({"fuentes": [], "cuentas": [], **c}, self.ts, self.tmp.name, PAGINA, NORMA, {})


class Trozos(Paginas):
    def test_numera_lo_que_se_puede_tocar_y_deja_fuera_migas_y_firma(self):
        t = m.listado(PAGINA)
        self.assertIn("[1] h1: Título de prueba", t)
        self.assertIn("(tabla: Casos)", t)
        self.assertNotIn("Inicio", t)
        self.assertNotIn("Asesor", t)

    def test_sin_cambios_la_pagina_queda_igual_letra_por_letra(self):
        self.assertEqual(m.arma(PAGINA, []), PAGINA)


class Comprobaciones(Paginas):
    def test_pasa_un_cambio_con_su_cita_literal_y_el_numero_en_letras(self):
        c, mal = self.valida(tipo="sustituir", n=self.n("El tipo es"), html="El tipo es del 19&nbsp;% y el plazo, de 20 días hábiles.", fuentes=[CITA])
        self.assertEqual(mal, [])
        self.assertIn("20 días", c["html"])

    def test_no_pasa_una_cita_inventada_ni_corta_ni_de_otra_norma(self):
        for f in (["BOE-A-2000-1#a5", "El plazo de presentación será de cuarenta días"], ["BOE-A-2000-1#a5", "plazo de presentación"],
                  ["BOE-A-1999-9#a1", "El plazo de presentación será de veinte días hábiles"]):
            c, mal = self.valida(tipo="sustituir", n=self.n("El tipo es"), html="El plazo es de 20 días.", fuentes=[f])
            self.assertIsNone(c)
            self.assertTrue(mal)

    def test_no_pasa_una_cifra_sin_origen(self):
        c, mal = self.valida(tipo="sustituir", n=self.n("El tipo es"), html="El tipo es del 21&nbsp;% y el plazo, de 20 días.", fuentes=[CITA])
        self.assertIsNone(c)
        self.assertIn("cifra sin origen: 21", mal)

    def test_la_cifra_de_la_cita_vale_escrita_de_otra_forma(self):
        cita = ["BOE-A-2000-1#a5", "y la multa, de 1.500,00 euros"]
        for texto in ("La multa es de 1.500&nbsp;€.", "The fine is €1,500.", "L’amende est de 1&nbsp;500&nbsp;€."):
            self.assertEqual(self.valida(tipo="insertar", n=self.n("Otro párrafo"), html=f"<p>{texto}</p>", fuentes=[cita])[1], [])

    def test_las_cuentas_se_rehacen(self):
        self.assertEqual(m.cuenta("12450 * 19 / 100 = 2365.50")[1], "")
        self.assertEqual(m.cuenta("1000 / 3 = 333.33")[1], "")
        self.assertTrue(m.cuenta("12450 * 19 / 100 = 2400")[1])
        self.assertTrue(m.cuenta("__import__('os') = 1")[1])
        self.assertTrue(m.cuenta("2 ** 9999 = 1")[1])
        c, mal = self.valida(tipo="insertar", n=self.n("Otro párrafo"), html="<p>Por 10.000&nbsp;€ se pagan 1.900&nbsp;€.</p>",
                             cuentas=["10000 * 19 / 100 = 1900"], fuentes=[["BOE-A-2000-1#a5", "El tipo de gravamen será del 19 por 100"]])
        self.assertEqual(mal, [])

    def test_no_pasan_etiquetas_ni_enlaces_desconocidos(self):
        for h in ('<p>Texto <script>x</script></p>', '<p onclick="x">Texto</p>', '<p>Texto <a href="no-existe.html">aquí</a></p>',
                  '<p>Texto <a href="https://ejemplo.com/">aquí</a></p>', '<p>Texto <strong>sin cerrar</p>', "Texto suelto"):
            self.assertIsNone(self.valida(tipo="insertar", n=self.n("Otro párrafo"), html=h)[0], h)
        self.assertEqual(self.valida(tipo="insertar", n=self.n("Otro párrafo"), html='<p>Mira <a href="otra.html">esta otra</a>.</p>')[1], [])

    def test_la_fila_no_cambia_de_columnas(self):
        self.assertIsNone(self.valida(tipo="sustituir", n=self.n("A 30 días"), html="<td>A</td>")[0])


class Poner(Paginas):
    def c(self, **c):
        return {"fuentes": [], "cuentas": [], "html": "", "pregunta": "", **c}

    def test_sustituye_inserta_y_quita_sin_tocar_lo_demas(self):
        r = m.arma(PAGINA, [self.c(tipo="sustituir", n=self.n("Primero"), html="Primero bis"), self.c(tipo="quitar", n=self.n("Segundo")),
                            self.c(tipo="insertar", n=self.n("Primero"), html="<p>Tras la lista.</p>"),
                            self.c(tipo="insertar", n=self.n("A 30 días"), html="<p>Tras la tabla.</p>")])
        self.assertIn("<ul><li>Primero bis</li></ul>\n<p>Tras la lista.</p>", r)
        self.assertIn("</table></div>\n<p>Tras la tabla.</p>", r)
        self.assertIn('<p class="lead">El tipo es del 19&nbsp;%', r)

    def test_las_preguntas_y_sus_datos_van_a_la_par(self):
        r = m.arma(PAGINA, [self.c(tipo="sustituir", n=self.n("A veces."), html="Solo <strong>si vence</strong>."),
                            self.c(tipo="pregunta", n=0, pregunta="¿Quién?", html="El hijo."), self.c(tipo="quitar", n=self.n("¿Hay plazo?"))])
        d = json.loads(r.split('ld+json">')[1].split("</script>")[0])
        self.assertEqual([(q["name"], q["acceptedAnswer"]["text"]) for q in d["mainEntity"]],
                         [("¿Se paga?", "Solo si vence."), ("¿Quién?", "El hijo.")])
        self.assertNotIn("¿Hay plazo?", r)

    def test_una_pregunta_reescrita_conserva_su_sitio(self):
        r = m.arma(PAGINA, [self.c(tipo="sustituir", n=self.n("¿Hay plazo?"), html="¿Qué plazo hay?")])
        d = json.loads(r.split('ld+json">')[1].split("</script>")[0])
        self.assertEqual([q["name"] for q in d["mainEntity"]], ["¿Qué plazo hay?", "¿Se paga?"])

    def test_no_deja_listas_vacias_ni_titulos_sin_texto_ni_dos_cambios_en_el_mismo_sitio(self):
        dos = [self.c(tipo="quitar", n=self.n("Primero")), self.c(tipo="quitar", n=self.n("Segundo"))]
        buenos, malos = m.separa(PAGINA, dos)
        self.assertEqual((len(buenos), len(malos)), (1, 1))
        with self.assertRaises(ValueError):
            m.arma(PAGINA, [self.c(tipo="sustituir", n=self.n("Primero"), html="x")] * 2)

    def test_aplica_en_la_pagina_de_hoy_aunque_se_haya_movido(self):
        d = {"pagina": "prueba.html", "cambios": []}
        for c in (self.c(tipo="sustituir", n=self.n("Otro párrafo"), html="Otro mejor."), self.c(tipo="quitar", n=self.n("Segundo"))):
            d["cambios"].append({**c, "ancla": m.ancla(PAGINA, c, self.ts)})
        ruta = Path(self.tmp.name, "prueba.html")
        ruta.write_text(PAGINA.replace("<h2 id", "<p>Nuevo arriba.</p><h2 id").replace("<li>Segundo</li>", "<li>Segundo cambiado</li>"), encoding="utf-8")
        puestos, no = m.aplica(self.tmp.name, d)
        self.assertEqual((puestos, len(no)), (1, 1))
        self.assertIn("<p>Otro mejor.</p>", ruta.read_text(encoding="utf-8"))
        self.assertIn("Segundo cambiado", ruta.read_text(encoding="utf-8"))


class Entera(Paginas):
    def corre(self, propuesta, veredicto):
        dichos = [propuesta, veredicto]

        def llama(clave, cuerpo, bolsa):
            self.cuerpos.append(cuerpo)
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(dichos.pop(0), ensure_ascii=False)}], "usage": {}}
        self.cuerpos = []
        return m.propone_una(self.tmp.name, {"pagina": "prueba.html", "preguntas": ["¿qué plazo hay?"]}, "k", None, None,
                             datetime.date(2026, 12, 24), llama=llama, lee=lambda i, b, h: (NORMA[f"{i}#{b}"], False))

    def test_de_principio_a_fin_solo_queda_lo_que_pasa_los_dos_filtros(self):
        buena = {"tipo": "sustituir", "n": self.n("El tipo es"), "html": "El tipo es del 19&nbsp;% y el plazo, de 20 días hábiles.", "por_que": "plazo", "fuentes": [CITA]}
        mala = {"tipo": "insertar", "n": self.n("Otro párrafo"), "html": "<p>Son 77 días.</p>", "por_que": "cifra", "fuentes": [CITA]}
        rechazada = {"tipo": "sustituir", "n": self.n("Otro párrafo"), "html": "Otro peor.", "por_que": "estilo"}
        d = self.corre({"cambios": [buena, mala, rechazada], "faltan": ["el artículo 6"], "titulo": ""},
                       {"cambios": [{"id": 1, "vale": True}, {"id": 2, "vale": False, "problema": "no aporta"}], "general": ""})
        self.assertEqual([c["por_que"] for c in d["cambios"]], ["plazo"])
        self.assertEqual(len(d["fuera"]), 2)
        self.assertEqual([c["model"] for c in self.cuerpos], [m.ESCRIBE, m.REPASA])
        texto = m.informe(d, PAGINA)
        self.assertIn("20 días hábiles", texto)
        self.assertIn("no aporta", texto)
        self.assertEqual(m.aplica(self.tmp.name, json.loads(json.dumps(d)))[0], 1)

    def test_lo_que_el_repaso_no_mira_no_pasa_y_su_arreglo_se_comprueba(self):
        a = {"tipo": "sustituir", "n": self.n("El tipo es"), "html": "El plazo es de 20 días.", "por_que": "a", "fuentes": [CITA]}
        b = {"tipo": "sustituir", "n": self.n("Otro párrafo"), "html": "Otro.", "por_que": "b"}
        d = self.corre({"cambios": [a, b]}, {"cambios": [{"id": 1, "vale": False, "problema": "faltaba el tipo",
                                                           "arreglo": "El tipo es del 19&nbsp;% y el plazo, de 20 días hábiles."}]})
        self.assertEqual([c.get("arreglado") for c in d["cambios"]], ["faltaba el tipo"])
        self.assertIn("no lo ha mirado", d["fuera"][0]["motivos"][0])

    def test_la_cota_de_una_pagina_cabe_en_su_plaza(self):
        usuario = "x" * (m.TOPE_NORMAS + m.TOPE_APOYO + 60_000)
        self.assertLess(gasto.cota(m.ESCRIBE, m.cuerpo(m.ESCRIBE, m.ENCARGO, usuario)), 2.0)
        self.assertLess(gasto.cota(m.REPASA, m.cuerpo(m.REPASA, m.REPASO, usuario + "x" * 30_000)), 1.0)


class Lista(Paginas):
    def test_coge_las_pendientes_por_orden_y_las_pedidas_aunque_esten_hechas(self):
        lista = [{"pagina": "prueba.html"}, {"pagina": "otra.html"}, {"pagina": "no-esta.html"}]
        hechas = Path(self.tmp.name, "hechas")
        hechas.mkdir()
        (hechas / "prueba.json").write_text("{}")
        self.assertEqual([x["pagina"] for x in m.pendientes(self.tmp.name, lista, str(hechas), [])], ["otra.html"])
        self.assertEqual([x["pagina"] for x in m.pendientes(self.tmp.name, lista, str(hechas), ["prueba.html", "../x.html"])], ["prueba.html"])

    def test_la_lista_del_repositorio_se_lee_y_sus_paginas_existen(self):
        raiz = MOTOR.parents[1]
        with open(m.LISTA, encoding="utf-8") as f:
            for x in json.load(f):
                self.assertTrue((raiz / x["pagina"]).exists(), x["pagina"])
                self.assertTrue(all((raiz / a).exists() for a in x.get("apoyo", [])), x)
                self.assertTrue(set(x) <= {"pagina", "preguntas", "nota", "apoyo"}, x)


if __name__ == "__main__":
    unittest.main()
