"""El escritor por la API: qué trozos enseña, qué cambios deja pasar y cómo los pone. Sin red y sin modelo."""
import datetime
import io
import json
import re
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

MOTOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MOTOR))
import auditoria  # noqa: E402
import boe_revisor  # noqa: E402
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
PROPIA = ["prueba.html", "El tipo es del 19 % y el plazo, de 30 días"]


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
        return m.valida({"fuentes": [], "cuentas": [], **c}, self.ts, self.tmp.name, PAGINA, NORMA, {}, "prueba.html")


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
        self.assertIn("número sin origen: 21 %", mal)

    def test_la_cifra_de_la_cita_vale_escrita_de_otra_forma(self):
        cita = ["BOE-A-2000-1#a5", "y la multa, de 1.500,00 euros"]
        for texto, falla in (("La multa es de 1.500&nbsp;€.", []), ("La multa es de 1&nbsp;500&nbsp;€.", []),
                             ("La multa es de mil quinientos euros.", ["número con letras que no está igual en la página ni en la cita: mil quinientos (€)"])):
            self.assertEqual(self.valida(tipo="insertar", n=self.n("Otro párrafo"), html=f"<p>{texto}</p>", fuentes=[cita])[1], falla)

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
                  '<p>Texto <a href="https://ejemplo.com/">aquí</a></p>', '<p>Texto <strong>sin cerrar</p>', "Texto suelto",
                  "<p>Texto <strong/> suelto</p>", '<p>Mira <a href="otra.html"/> esta otra</p>'):
            c, mal = self.valida(tipo="insertar", n=self.n("Otro párrafo"), html=h, fuentes=[PROPIA])
            self.assertIsNone(c, h)
            self.assertNotIn("no cita nada que lo sostenga", mal)
        self.assertEqual(self.valida(tipo="insertar", n=self.n("Otro párrafo"), html='<p>Mira <a href="otra.html">esta otra</a>.</p>', fuentes=[PROPIA])[1], [])

    def test_nada_pasa_sin_una_cita_aunque_no_lleve_cifras(self):
        for tipo, html in (("insertar", "<p>Todos quedan exentos de declarar.</p>"), ("sustituir", "Todos quedan exentos de declarar.")):
            c, mal = self.valida(tipo=tipo, n=self.n("Otro párrafo"), html=html)
            self.assertIsNone(c)
            self.assertEqual(mal, ["no cita nada que lo sostenga"])
        self.assertEqual(self.valida(tipo="quitar", n=self.n("Otro párrafo"))[1], [])

    def test_cada_numero_se_lee_en_el_idioma_de_su_texto(self):
        for idioma, texto, vale in (("es", "1.900", 1900), ("es", "1\u00a0900", 1900), ("es", "1.500,50", "1500.5"), ("es", "0,045", "0.045"), ("es", "1,500", "1.5"),
                                    ("en", "1.500", "1.5"), ("en", "1,500", 1500), ("en", "390,657.87", "390657.87"), ("de", "1.500,50", "1500.5"),
                                    ("fr", "12\u202f487,54", "12487.54"), ("ru", "390\u00a0657,87", "390657.87"), ("es", "2026", 2026)):
            self.assertEqual([v for v, _, _ in m.menciones(texto, idioma)], [Decimal(vale)], (idioma, texto))
        for idioma, texto in (("fr", "1.500"), ("en", "1.500,50"), ("en", "1 500"), ("es", "1,500.50"), ("ru", "1,500.50"), ("es", "12.2.3")):
            self.assertEqual([v for v, _, _ in m.menciones(texto, idioma)], [None], (idioma, texto))
        self.assertEqual(m.menciones("31.12.2026", "de")[0][0], (Decimal(31), Decimal(12), Decimal(2026)))

    def test_un_numero_nuevo_necesita_su_valor_y_su_unidad(self):
        pon = lambda texto, *f, pag=PAGINA: m.valida({"tipo": "insertar", "n": self.n("Otro párrafo"), "html": f"<p>{texto}</p>", "fuentes": list(f), "cuentas": []},      # noqa: E731
                                                     m.trozos(pag), self.tmp.name, pag, NORMA, {}, "prueba.html")[1]
        multa = ["BOE-A-2000-1#a5", "y la multa, de 1.500,00 euros"]
        en_ingles = PAGINA.replace('lang="es"', 'lang="en"')
        self.assertEqual(pon("La multa es de 1.500 euros.", multa), [])
        self.assertEqual(pon("La multa es de 1.900 euros.", CITA), ["número sin origen: 1900 €"])        # la página dice 19 %
        self.assertEqual(pon("The fine is 1.500 euros.", multa, pag=en_ingles), ["número sin origen: 1.5 €"])
        self.assertEqual(pon("The fine is 1,500 euros.", multa, pag=en_ingles), [])
        self.assertEqual(pon("The fine is 1 500 euros.", multa, pag=en_ingles), ["número que no se sabe leer en este idioma: 1 500"])
        self.assertEqual(pon("El plazo es de 19 días.", CITA), ["número sin origen: 19 día"])            # el 19 de la página es un tipo
        self.assertEqual(pon("El tipo es del 19,00&nbsp;%.", PROPIA), [])
        self.assertEqual(pon("La multa es de 1.500 libras.", multa), ["número sin origen: 1500 £"])
        con_plazo = PAGINA.replace("Otro párrafo.", "Otro párrafo. Se presenta del 1 de enero al 31 de marzo.")
        cita = ["prueba.html", "Se presenta del 1 de enero al 31 de marzo"]
        self.assertEqual(pon("El plazo acaba el 31 de marzo.", cita, pag=con_plazo), [])
        self.assertEqual(pon("El plazo acaba el 31 de enero.", cita, pag=con_plazo), ["número sin origen: 31 enero"])
        self.assertEqual(pon("Es el tercer mes.", cita, pag=con_plazo), ["cantidad escrita que no está en la página ni en la cita: tercer"])
        for idioma, texto in (("en", "31 March"), ("en", "March 31"), ("en", "31st of March"), ("de", "31. März"), ("fr", "31 mars"), ("ru", "31 марта"), ("es", "31 de marzo")):
            self.assertEqual([(v, u) for v, u, _ in m.menciones(texto, idioma)], [(Decimal(31), "marzo")], texto)
        self.assertEqual([(v, u) for v, u, _ in m.menciones("le 1er janvier et le 31 mars", "fr")], [(1, "enero"), (31, "marzo")])

    def test_los_numeros_escritos_con_letras_tambien_necesitan_origen(self):
        letras = lambda x: [f"número con letras que no está igual en la página ni en la cita: {x}"]      # noqa: E731
        for texto, falla in (("El plazo es de setenta y siete días.", letras("setenta y siete (día)")), ("El plazo es de un día.", letras("un (día)")),
                             ("El plazo es de un solo día.", letras("un (día)")), ("El plazo es de cero días.", letras("cero (día)")),
                             ("El límite es de dos mil millones de euros.", letras("dos mil millones (€)")), ("Hay un par de días.", ["cantidad escrita que no está en la página ni en la cita: par"]),
                             ("El plazo es de ciento veinte días.", letras("ciento veinte (día)")), ("El plazo es de veinte días.", []), ("Veinte días es el plazo.", []), ("El plazo es de 20 días.", []),
                             ("Son veinte euros.", letras("veinte (€)")), ("El plazo es de 77 días.", ["número sin origen: 77 día"]),
                             ("Se paga la mitad.", ["cantidad escrita que no está en la página ni en la cita: mitad"]), ("Lo firma un heredero.", [])):
            self.assertEqual(self.valida(tipo="insertar", n=self.n("Otro párrafo"), html=f"<p>{texto}</p>", fuentes=[CITA])[1], falla, texto)
        for idioma, texto, vale, unidad in (
                ("es", "doscientos cincuenta mil euros", 250000, "€"), ("es", "ciento ochenta y tres días", 183, "día"), ("es", "ciento un días", 101, "día"),
                ("es", "veintiún días", 21, "día"), ("es", "un mes", 1, "mes"), ("es", "el 19 por ciento", 19, "%"), ("es", "dos millones de euros", 2000000, "€"),
                ("es", "300 mil euros", 300000, "€"), ("es", "2 millones y una vivienda", 2000000, ""),
                ("es", "2 millones de euros", 2000000, "€"), ("es", "un único mes", 1, "mes"), ("en", "zero days", 0, "día"), ("en", "one single day", 1, "día"), ("en", "1.5 million euros", 1500000, "€"),
                ("de", "zwei Milliarden Euro", 2 * 10**9, "€"), ("de", "ein einziger Tag", 1, "día"), ("fr", "deux milliards d’euros", 2 * 10**9, "€"), ("fr", "un seul jour", 1, "día"),
                ("ru", "два миллиарда евро", 2 * 10**9, "€"), ("ru", "ноль дней", 0, "día"), ("ru", "одного наследника", 1, ""),
                ("en", "one hundred and eighty-three days", 183, "día"), ("en", "a six-month extension", 6, "mes"), ("en", "within a month", 1, "mes"),
                ("en", "two hundred thousand euros", 200000, "€"), ("de", "zweihundertfünfzigtausend Euro", 250000, "€"), ("de", "eine sechsmonatige Frist", 6, "mes"),
                ("de", "hunderteinundzwanzig Tage", 121, "día"), ("de", "innerhalb eines Monats", 1, "mes"), ("fr", "quatre-vingt-dix jours", 90, "día"),
                ("fr", "cent quatre-vingt-un jours", 181, "día"), ("fr", "soixante et onze ans", 71, "año"), ("fr", "19 pour cent", 19, "%"),
                ("ru", "двадцати пяти дней", 25, "día"), ("ru", "двести тысяч евро", 200000, "€"), ("ru", "шестимесячный срок", 6, "mes"), ("ru", "в течение месяца", 1, "mes")):
            self.assertEqual([(v, u) for v, u, _ in m.menciones(texto, idioma)], [(Decimal(vale), unidad)], texto)
        self.assertEqual([v for v, _, _ in m.menciones("de veinte días y treinta euros", "es")], [20, 30])

    def test_un_numero_con_dos_escalas_no_se_calcula_y_vale_solo_si_esta_escrito_igual(self):
        for idioma, texto in (("es", "dos mil millones de euros"), ("es", "un millón doscientos mil euros"), ("es", "dos billones tres mil millones de euros"), ("es", "2 mil millones de euros"),
                              ("es", "2 millones mil euros"), ("es", "2 millones quinientos mil euros"), ("es", "2 millones y 300.000 euros"), ("en", "2 million and 500 pounds"),
                              ("de", "2 Milliarden 300 Millionen Euro"), ("fr", "2 milliards 300 millions"), ("ru", "два миллиона пятьсот тысяч евро"),
                              ("en", "£325k"), ("en", "£325 k"), ("en", "325 k pounds"), ("es", "2 M euros"), ("en", "$1.5m"), ("en", "2 bn euros"), ("es", "1,5 M€"), ("es", "2 mill. de euros"), ("de", "2 Mio. Euro"), ("de", "300 Tsd. Euro"), ("fr", "300 k€"),
                              ("ru", "50 тыс. евро"), ("ru", "2 млн евро")):
            self.assertIsNone(m.menciones(texto, idioma)[0][0], texto)
        con = lambda norma, cita, texto: m.valida({"tipo": "insertar", "n": self.n("Otro párrafo"), "html": f"<p>{texto}</p>", "fuentes": [["BOE-A-2000-2#a1", cita]], "cuentas": []},      # noqa: E731
                                                  m.trozos(PAGINA), self.tmp.name, PAGINA, {**NORMA, "BOE-A-2000-2#a1": norma}, {}, "prueba.html")[1]
        for norma, cita, texto in (("El límite será de 1.002.000 euros en todo caso.", "El límite será de 1.002.000 euros", "dos mil millones de euros"),
                                   ("El límite será de 2.000.000.000 euros en todo caso.", "El límite será de 2.000.000.000 euros", "2 millones mil euros"),
                                   ("El límite será de 2.000.000.003.000.000.000 euros en todo caso.", "El límite será de 2.000.000.003.000.000.000 euros", "dos billones tres mil millones de euros")):
            self.assertIn("número con letras que no está igual", con(norma, cita, f"El límite es de {texto}.")[0], texto)
        igual = "El límite será de dos mil millones de euros"
        self.assertEqual(con(igual + " en todo caso.", igual, "El límite es de dos mil millones de euros."), [])
        for otra in ("días", "libras", "herederos"):       # la misma expresión con otra unidad no vale
            self.assertIn("número con letras que no está igual", con(igual + " en todo caso.", igual, f"El límite es de dos mil millones de {otra}.")[0], otra)

    def test_un_numero_con_letras_no_se_compone_ni_se_interpreta(self):
        """Los tres huecos de la quinta revisión: la unidad de la expresión copiada, el enlace alemán y «y un euro» detrás de una escala."""
        con = lambda pag, norma, cita, texto: m.valida({"tipo": "insertar", "n": 2, "html": f"<p>{texto}</p>", "fuentes": [["BOE-A-2000-2#a1", cita]], "cuentas": []},      # noqa: E731
                                                       m.trozos(pag), self.tmp.name, pag, {**NORMA, "BOE-A-2000-2#a1": norma}, {}, "prueba.html")[1]
        en = lambda idioma: PAGINA.replace('lang="es"', f'lang="{idioma}"')      # noqa: E731
        dos = "El límite será de 2.000.000 euros en todo caso"
        suelto = "Se suman 2.000.000.000 euros del primero y 3.000.000 euros del segundo"
        for idioma, cita, texto in (("de", suelto, "Die Grenze liegt bei zwei Milliarden und drei Millionen Euro."), ("de", suelto, "Die Grenze liegt bei 2 Milliarden und 3 Millionen Euro."),
                                    ("es", dos, "El límite es de 2 millones y un euro."), ("fr", dos, "La limite est de 2 millions et un euro."), ("en", dos, "The limit is 2 million and one euros."),
                                    ("ru", dos, "Предел составляет 2 миллиона и один евро."), ("es", dos, "El límite es de dos millones de euros."), ("es", dos, "El límite es de 2 millones de euros."),
                                    ("en", "El límite será de 325 libras en todo caso", "The limit is £325k."), ("en", "El límite será de 325 libras en todo caso", "The limit is £325 k."), ("es", "El límite será de 2 euros en todo caso", "El límite es de 2 M euros."), ("de", "El límite será de 2 euros en todo caso", "Die Grenze liegt bei 2 Mio. Euro.")):
            self.assertEqual(m.idioma_de(en(idioma)), idioma)
            self.assertTrue([x for x in con(en(idioma), cita + ".", cita, texto) if x.startswith("número con letras que no está igual")], (texto, con(en(idioma), cita + ".", cita, texto)))
        self.assertEqual(con(PAGINA, dos + ".", dos, "El límite es de 2.000.000&nbsp;€."), [])

    def test_en_ingles_tanto_al_mes_no_es_un_plazo_de_un_mes(self):
        """Fallo de la noche del 23/12/2026: «£1,000 a month» daba un «un mes» sin origen y la propuesta se perdía."""
        for texto, vale in (("a pension of £1,000 a month", [(Decimal(1000), "£")]), ("€10,350.50 a year", [(Decimal("10350.50"), "€")]), ("more than 183 days a year", [(Decimal(183), "día")]),
                            ("2.5% a month", [(Decimal("2.5"), "%")]), ("it is filed twice a year", []), ("about 900 euros a week", [(Decimal(900), "€")]), ("$58,750\u00a0a year", [(Decimal(58750), "$")])):
            self.assertEqual([(v, u) for v, u, _ in m.menciones(texto, "en")], vale, texto)

    def test_en_ingles_un_plazo_de_un_mes_sigue_contando_detras_de_una_cifra(self):
        """Los contraejemplos de la primera revisión del 409: un modelo, una fecha con su coma o su punto y «a month after»."""
        for texto, unidad in (("within a month", "mes"), ("you have a month to reply", "mes"), ("a year after the sale", "año"), ("no more than one month", "mes"),
                              ("Submit form 210 a month after the sale", "mes"), ("Submit form 210 a month at most", "mes"), ("from 1 March 2026, a month is enough", "mes"), ("It ended in 2026. A month is enough", "mes"),
                              ("from 1 March 2026 a month is enough", "mes"), ("you pay £1,000 a month after the sale", "mes"), ("article 27 a year at most", "año")):
            self.assertIn((Decimal(1), unidad), [(v, u) for v, u, _ in m.menciones(texto, "en")], texto)

    def test_en_ingles_la_cantidad_y_su_frecuencia_tienen_que_estar_escritas_igual(self):
        """Lo que pidieron la segunda y la tercera revisión del 409: la frecuencia de otro importe, de un plazo o de una declaración no vale."""
        falta = lambda x: [f"cantidad con su frecuencia que no está escrita igual en la página ni en la cita: {x}"]   # noqa: E731
        for original, otra, sale in (("A pension of £1,000 a month is taxed here", "£1,000 a month", []), ("A pension of £1,000 a\u00a0month is taxed here", "£1,000 a month", []),
                                     ("A pension of £1,000 a month is taxed here", "£1,000 a day", falta("£1,000 a day")), ("A pension of £21,000 a month is taxed here", "£1,000 a month", ["número sin origen: 1000 £", *falta("£1,000 a month")]),
                                     ("A pension of £1,000 a month is taxed here. A fee of £20 a day also applies", "£1,000 a day", falta("£1,000 a day")),
                                     ("A pension of £1,000 a month is taxed here. You have a day to reply", "£1,000 a day", falta("£1,000 a day")),
                                     ("A pension of £1,000 is taxed here and a return is filed every month", "£1,000 a month", falta("£1,000 a month")),
                                     ("You file the form twice a year in this case", "the form twice a year", []), ("You file the form twice a year in this case", "the form twice a month", falta("twice a month"))):
            pag = PAGINA.replace('lang="es"', 'lang="en"').replace("Otro párrafo.", original + ".")
            mal = m.valida({"tipo": "insertar", "n": 2, "html": f"<p>You receive {otra}.</p>", "fuentes": [["prueba.html", re.sub(r"\s+", " ", original)]], "cuentas": []}, m.trozos(pag), self.tmp.name, pag, {}, {},
                           "prueba.html")[1]
            self.assertEqual(mal, sale, (original, otra))

    def test_lo_que_no_es_un_numero_no_se_cuenta(self):
        for idioma, texto in (("es", "un heredero"), ("en", "a tax return"), ("de", "eine Erklärung"), ("fr", "un héritier")):
            self.assertEqual(m.menciones(texto, idioma), [], texto)

    def test_el_articulo_citado_tiene_que_ser_uno_de_los_leidos(self):
        for texto, falla in (("según el artículo 5 de la Ley", []), ("según el artículo 5.2 de la Ley", []), ("según el artículo 8 de la Ley", ["artículo sin origen: 8"])):
            self.assertEqual(self.valida(tipo="insertar", n=self.n("Otro párrafo"), html=f"<p>Se presenta {texto}.</p>", fuentes=[CITA])[1], falla)

    def test_un_punto_con_otra_lista_dentro_no_se_ofrece(self):
        t = m.listado(PAGINA.replace("<li>Primero</li>", "<li>Exterior<ul><li>Interior</li></ul></li>"))
        self.assertNotIn("Exterior", t)
        self.assertIn("Segundo", t)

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

    def test_el_marcado_no_puede_cerrar_su_script(self):
        texto = "Texto &lt;/script&gt;&lt;script&gt;alert(1)&lt;/script&gt; fin."
        r = m.arma(PAGINA, [self.c(tipo="sustituir", n=self.n("A veces."), html=texto)])
        self.assertEqual(r.count("<script"), PAGINA.count("<script"))
        self.assertEqual(r.count("</script>"), PAGINA.count("</script>"))
        d = json.loads(r.split('ld+json">')[1].split("</script>")[0])
        self.assertEqual(d["mainEntity"][1]["acceptedAnswer"]["text"], "Texto </script><script>alert(1)</script> fin.")

    def test_el_marcado_se_encuentra_escrito_de_otra_forma_y_si_no_se_puede_el_cambio_no_entra(self):
        cambio = self.c(tipo="sustituir", n=self.n("A veces."), html="Siempre.")
        for forma in ("<script type='application/ld+json'>", '<script id="x" type="application/ld+json">', '<script type=application/ld+json>'):
            r = m.arma(PAGINA.replace('<script type="application/ld+json">', forma), [cambio])
            self.assertIn('"text": "Siempre."', r)
            self.assertIn(forma, r)
        tipo = 'type="application/ld+json"'
        for rota in (PAGINA.replace('"@type": "FAQPage"', '"@type": "WebPage"'), PAGINA.replace('"mainEntity": [', '"mainEntity": [,'),
                     PAGINA.replace(tipo, 'type="application/ld+json-bad"'), PAGINA.replace(tipo, 'data-type="application/ld+json" type="text/plain"'),
                     PAGINA.replace(tipo, 'type="text/plain" type="application/ld+json"')):
            with self.assertRaises(ValueError):
                m.arma(rota, [cambio])
            self.assertEqual(m.arma(rota, [self.c(tipo="sustituir", n=self.n("Otro párrafo"), html="Otro.")]).count("Otro."), 1)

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

    def test_aplicar_dos_veces_no_cambia_ni_un_byte(self):
        cs = [self.c(tipo="sustituir", n=self.n("Primero"), html="Primero bis"), self.c(tipo="insertar", n=self.n("Otro párrafo"), html="<p>Tras el párrafo.</p>"),
              self.c(tipo="insertar", n=self.n("Otro párrafo"), html="<p>Y este detrás.</p>"),
              self.c(tipo="insertar", n=self.n("A 30 días"), html="<p>Tras la tabla.</p>"), self.c(tipo="pregunta", n=0, pregunta="¿Quién?", html="El hijo.")]
        d = json.loads(json.dumps({"pagina": "prueba.html", "cambios": [{**c, "ancla": m.ancla(PAGINA, c, self.ts)} for c in cs]}))
        ruta = Path(self.tmp.name, "prueba.html")
        self.assertEqual(m.aplica(self.tmp.name, d), (5, []))
        self.assertIn("<p>Otro párrafo.</p>\n<p>Tras el párrafo.</p>\n<p>Y este detrás.</p>", ruta.read_text(encoding="utf-8"))
        una = ruta.read_bytes()
        self.assertEqual(una.count("¿Quién?".encode()), 2)      # la visible y la del marcado
        self.assertEqual(m.aplica(self.tmp.name, d)[0], 0)
        self.assertEqual(ruta.read_bytes(), una)

    def test_una_pregunta_que_ya_esta_no_se_repite(self):
        with self.assertRaises(ValueError):
            m.arma(PAGINA, [self.c(tipo="pregunta", n=0, pregunta="¿hay  PLAZO?", html="Sí.")])
        with self.assertRaises(ValueError):          # ni cambiando otra por ella
            m.arma(PAGINA, [self.c(tipo="sustituir", n=self.n("¿Se paga?"), html="¿Hay plazo?")])


class Entera(Paginas):
    def corre(self, *dichos):
        dichos = list(dichos)

        def llama(clave, cuerpo, bolsa):
            self.cuerpos.append(cuerpo)
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(dichos.pop(0), ensure_ascii=False)}], "usage": {}}
        self.cuerpos, self.dias = [], []

        def lee(i, b, h):
            self.dias.append(h)
            return NORMA[f"{i}#{b}"], False
        return m.propone_una(self.tmp.name, {"pagina": "prueba.html", "preguntas": ["¿qué plazo hay?"]}, "k", None, None,
                             datetime.date(2026, 12, 24), llama=llama, lee=lee)

    def test_si_el_boe_no_contesta_no_se_llama_al_modelo_y_la_pagina_sigue_pendiente(self):
        def mudo(i, b, h):
            raise m.boe.SinRespuesta("el BOE no contesta (tres fallos seguidos)")

        def llama(*a):
            self.fail("se ha llamado al modelo sin la ley delante")
        with self.assertRaisesRegex(m.SinNormas, "el BOE no contesta"):
            m.propone_una(self.tmp.name, {"pagina": "prueba.html", "preguntas": ["¿qué plazo hay?"]}, "k", None, None,
                          datetime.date(2026, 12, 24), llama=llama, lee=mudo)

    def test_un_articulo_que_no_existe_no_cuenta_como_caida_del_boe(self):
        def lee(i, b, h):
            boe_revisor.FALLOS_XML[0] += 1
            raise m.boe.SinRespuesta(f"https://www.boe.es/{i}/{b}: HTTP Error 404: Not Found")

        def llama(*a):
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"cambios": [], "faltan": [], "titulo": ""}'}], "usage": {}}
        d = m.propone_una(self.tmp.name, {"pagina": "prueba.html"}, "k", None, None, datetime.date(2026, 12, 24), llama=llama, lee=lee)
        self.assertEqual((d["cambios"], boe_revisor.FALLOS_XML[0]), ([], 0))
        self.assertTrue(d["faltan"] and all("(no existe)" in x for x in d["faltan"]), d["faltan"])

    def test_de_principio_a_fin_solo_queda_lo_que_pasa_los_dos_filtros(self):
        buena = {"tipo": "sustituir", "n": self.n("El tipo es"), "html": "El tipo es del 19&nbsp;% y el plazo, de 20 días hábiles.", "por_que": "plazo", "fuentes": [CITA]}
        mala = {"tipo": "insertar", "n": self.n("Otro párrafo"), "html": "<p>Son 77 días.</p>", "por_que": "cifra", "fuentes": [CITA]}
        rechazada = {"tipo": "sustituir", "n": self.n("Otro párrafo"), "html": "Otro peor.", "por_que": "estilo", "fuentes": [PROPIA]}
        d = self.corre({"cambios": [buena, mala, rechazada], "faltan": ["el artículo 6"], "titulo": ""},
                       {"cambios": [{"id": 1, "vale": True}, {"id": 2, "vale": False, "problema": "no aporta"}], "general": ""},
                       {"cambios": [{"id": 1, "vale": True}], "general": ""})
        self.assertEqual([c["por_que"] for c in d["cambios"]], ["plazo"])
        self.assertEqual(len(d["fuera"]), 2)
        self.assertEqual([c["model"] for c in self.cuerpos], [m.ESCRIBE, m.REPASA, m.REPASA])     # sale uno: se repasa lo que queda
        self.assertNotIn("Otro peor", self.cuerpos[2]["messages"][0]["content"])
        self.assertEqual(set(self.dias), {"20261224"})
        texto = m.informe(d, PAGINA)
        self.assertIn("20 días hábiles", texto)
        self.assertIn("no aporta", texto)
        self.assertEqual(m.aplica(self.tmp.name, json.loads(json.dumps(d)))[0], 1)

    def test_lo_que_el_repaso_no_mira_no_pasa_y_su_arreglo_se_comprueba(self):
        a = {"tipo": "sustituir", "n": self.n("El tipo es"), "html": "El plazo es de 20 días.", "por_que": "a", "fuentes": [CITA]}
        b = {"tipo": "sustituir", "n": self.n("Otro párrafo"), "html": "Otro.", "por_que": "b", "fuentes": [PROPIA]}
        d = self.corre({"cambios": [a, b]}, {"cambios": [{"id": 1, "vale": False, "problema": "faltaba el tipo",
                                                           "arreglo": "El tipo es del 19&nbsp;% y el plazo, de 20 días hábiles."}]},
                       {"cambios": [{"id": 1, "vale": True}]})
        self.assertEqual([c.get("arreglado") for c in d["cambios"]], ["faltaba el tipo"])
        self.assertIn("no lo ha mirado", d["fuera"][0]["motivos"][0])

    def test_lo_que_no_se_cierra_no_se_puede_aplicar(self):
        a = {"tipo": "sustituir", "n": self.n("El tipo es"), "html": "El plazo es de 20 días.", "por_que": "a", "fuentes": [CITA]}
        b = {"tipo": "sustituir", "n": self.n("Otro párrafo"), "html": "Otro.", "por_que": "b", "fuentes": [PROPIA]}
        otra = lambda n: {"cambios": [{"id": 1, "vale": False, "problema": "mal", "arreglo": f"El plazo es de 20 días{'!' * n}"}, {"id": 2, "vale": True}]}  # noqa: E731
        d = self.corre({"cambios": [a, b]}, otra(1), otra(2), {"cambios": [{"id": 1, "vale": False, "problema": "mal"}, {"id": 2, "vale": True}]})
        self.assertEqual(d["cambios"], [])
        self.assertEqual([c["por_que"] for c in d["pendientes"]], ["b"])
        self.assertIn("Sin cerrar con Sonnet", m.informe(d, PAGINA))

    def test_una_respuesta_con_otra_forma_es_un_fallo_y_no_una_pagina_hecha(self):
        for mala in ({"cambios": "esto no es una lista"}, {"titulo": "Otro título"}, {"cambios": ["x"]}, {"cambios": [], "faltan": "x"}, {"cambios": [], "titulo": 3}):
            with self.assertRaises(RuntimeError, msg=str(mala)):
                self.corre(mala)
        self.assertEqual(self.corre({"cambios": []})["cambios"], [])

    def test_el_boe_se_lee_en_la_version_vigente_hoy(self):
        def v(dia, texto):
            return f'<version id_norma="X" fecha_publicacion="{dia}" fecha_vigencia="{dia}"><p>{texto}</p></version>'
        xml = "<response><data><bloque>" + v("20200101", "antigua") + v("20261201", "de este mes") + v("20270101", "futura") + "</bloque></data></response>"
        with mock.patch.object(boe_revisor, "pide_xml", return_value=xml):
            normas, faltan = m.fuentes_de(self.tmp.name, {}, PAGINA, datetime.date(2026, 12, 24).strftime("%Y%m%d"))[::2]
        self.assertEqual(faltan, [])
        texto = normas["BOE-A-2000-1#a5"]
        self.assertIn("[VIGENTE HOY · desde 20261201", texto)
        self.assertIn("[VIGENCIA FUTURA · desde 20270101", texto)
        self.assertNotIn("antigua", texto)

    def test_las_normas_de_las_paginas_de_apoyo_entran_detras_y_si_faltan_no_se_dice(self):
        apoyo = PAGINA.replace("#a5", "#a9").replace("Título de prueba", "Apoyo")
        Path(self.tmp.name, "otra.html").write_text(apoyo, encoding="utf-8")
        lee = lambda i, b, h: (f"texto de {b}", False)      # noqa: E731
        ficha_ = {"apoyo": ["otra.html"], "normas": ["BOE-A-1999-3#a1"]}
        normas, textos, faltan = m.fuentes_de(self.tmp.name, ficha_, PAGINA, "20261224", lee)
        self.assertEqual((list(normas), list(textos), faltan), (["BOE-A-2000-1#a5", "BOE-A-1999-3#a1", "BOE-A-2000-1#a9"], ["otra.html"], []))

        def lee(i, b, h):
            raise ValueError("no está")
        self.assertEqual(m.fuentes_de(self.tmp.name, ficha_, PAGINA, "20261224", lee)[2], ["BOE-A-2000-1#a5 (ValueError)", "BOE-A-1999-3#a1 (ValueError)"])
        with mock.patch.object(m, "TOPE_NORMAS", 10):
            self.assertEqual(m.fuentes_de(self.tmp.name, ficha_, PAGINA, "20261224", lambda i, b, h: ("x" * 8, False))[2], ["BOE-A-1999-3#a1 (no cabe)"])

    def test_repetir_solo_este_trabajo_no_vuelve_a_gastar_las_plazas(self):
        dentro = {"ANTHROPIC_API_KEY": "k", "GITHUB_RUN_ATTEMPT": "2", "AVANZA_GASTO_SALIDA": self.tmp.name,
                  "AVANZA_GASTO_PLAZAS": '[{"usd": 2.6}, {"usd": 1.3}]'}
        with mock.patch.dict("os.environ", dentro), mock.patch.object(auditoria, "llama") as llama, redirect_stdout(io.StringIO()) as dice:
            self.assertEqual(m.main(["propone", "--raiz", self.tmp.name, "--salida", self.tmp.name + "/s"]), 1)
        llama.assert_not_called()
        self.assertIn("otro intento", dice.getvalue())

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
                self.assertTrue(set(x) <= {"pagina", "preguntas", "nota", "apoyo", "normas"}, x)
                self.assertTrue(all(m.RX_BOE.fullmatch("https://www.boe.es/buscar/act.php?id=" + n) for n in x.get("normas", [])), x)


class SinElBoe(Paginas):
    def test_main_para_sin_ponerse_en_rojo_ni_guardar_nada(self):
        lista, salida = Path(self.tmp.name) / "lista.json", Path(self.tmp.name) / "salida"
        lista.write_text(json.dumps([{"pagina": "prueba.html"}, {"pagina": "prueba.html"}]), encoding="utf-8")
        llamadas = []

        def calla(*a, **k):
            llamadas.append(a)
            raise m.SinNormas("el BOE no contesta: 3 artículos sin leer y 0 leídos")
        plazas = [{"id": f"p{i}", "flujo": "mejora", "clase": "redaccion", "dia": "2026-12-25", "usd": 1.0, "creada": "", "estado": "abierta", "motivo": ""} for i in (1, 2)]
        entorno = {"ANTHROPIC_API_KEY": "k", "AVANZA_GASTO_SALIDA": self.tmp.name, "AVANZA_GASTO_PLAZAS": json.dumps(plazas), "GITHUB_RUN_ATTEMPT": "1"}
        with mock.patch.dict(m.os.environ, entorno), mock.patch.object(m, "LISTA", str(lista)), mock.patch.object(m, "propone_una", calla):
            self.assertEqual(m.main(["propone", "--raiz", self.tmp.name, "--salida", str(salida)]), 0)
        self.assertEqual((len(llamadas), list(salida.iterdir())), (2, []))



class Modelos(unittest.TestCase):
    def test_escribe_opus_5_6_y_repasa_otro_modelo(self):
        self.assertEqual(mejora.ESCRIBE, "claude-opus-5-6")   # Jose, 27/12/2026
        self.assertNotEqual(mejora.ESCRIBE, mejora.REPASA)
        self.assertIn(mejora.ESCRIBE, mejora.gasto.PRECIOS)


if __name__ == "__main__":
    unittest.main()
