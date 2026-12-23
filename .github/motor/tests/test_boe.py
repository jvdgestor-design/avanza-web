"""Pruebas de la vigilancia: un cambio o una fuente incompleta nunca producen verde."""
import json
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location("boe", Path(__file__).resolve().parents[1] / "boe.py")
boe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boe)
IDENT = "BOE-A-2023-25416"
XML = b'''<documento fecha_actualizacion="20251220175601"><metadatos>
<identificador>BOE-A-2023-25416</identificador>
<titulo>Orden HFP/1338/2023, de 13 de diciembre, modelo 151.</titulo>
<departamento>Ministerio de Hacienda</departamento>
<estatus_derogacion>N</estatus_derogacion><vigencia_agotada>N</vigencia_agotada>
<judicialmente_anulada>N</judicialmente_anulada></metadatos>
<texto><p>Articulo 1. Se aprueba el modelo 151.</p></texto>
<analisis><referencias_posteriores/></analisis></documento>'''


class FichaXML(unittest.TestCase):
    def ficha(self, xml=XML):
        with mock.patch.object(boe, "pide", return_value=xml):
            return boe.ficha(IDENT)

    def test_xml_oficial_proporciona_identidad_fecha_y_huella(self):
        fi = self.ficha()
        self.assertEqual(fi["actualizacion"], "20251220175601")
        self.assertEqual(len(fi["huella"]), 64)
        self.assertEqual(fi["fuente"], "https://www.boe.es/diario_boe/xml.php?id=" + IDENT)
        self.assertFalse(fi["derogada"])

    def test_huella_incluye_texto_y_referencias_posteriores_sin_cambiar_fecha(self):
        inicial = self.ficha()["huella"]
        for xml in (XML.replace(b"Se aprueba", b"Se modifica"),
                    XML.replace(b"<referencias_posteriores/>", b"<referencias_posteriores><p>Correccion posterior</p></referencias_posteriores>"),
                    XML.replace(b"<estatus_derogacion>N", b"<estatus_derogacion>S")):
            with self.subTest(xml=xml):
                self.assertNotEqual(self.ficha(xml)["huella"], inicial)

    def test_identidad_o_fuente_incompleta_fallan(self):
        for xml in (b"<html>Error</html>", b"<documento>",
                    XML.replace(IDENT.encode(), b"BOE-A-2023-1"),
                    XML.replace(b"modelo 151", b"modelo 999"),
                    XML.replace(b"Ministerio de Hacienda", b"Comunidad de Madrid"),
                    XML.replace(b'fecha_actualizacion="20251220175601"', b'fecha_actualizacion=""'),
                    XML.replace(b"<texto><p>Articulo 1. Se aprueba el modelo 151.</p></texto>", b"<texto/>"),
                    XML.replace(b"<analisis><referencias_posteriores/></analisis>", b""),
                    XML.replace(b"<vigencia_agotada>N</vigencia_agotada>", b"")):
            with self.subTest(xml=xml), self.assertRaises(LookupError):
                self.ficha(xml)

    def test_documento_desconocido_no_pasa_silenciosamente_a_xml(self):
        """Se lee en el XML del diario, solo si el identificador es el suyo, y main() lo deja en rojo hasta que alguien
        confirma cuál es (test_un_documento_sin_consolidar_queda_en_rojo_hasta_que_alguien_confirma_cual_es)."""
        nuevo = "BOE-A-2026-999999"
        with mock.patch.object(boe, "pide", side_effect=[LookupError("404"), XML]):
            with self.assertRaisesRegex(LookupError, "identidad del XML no coincide"):
                boe.ficha(nuevo)
        with mock.patch.object(boe, "pide", side_effect=[LookupError("404"), XML.replace(IDENT.encode(), nuevo.encode())]):
            self.assertIn("modelo 151", boe.ficha(nuevo)["titulo"])

    def test_error_distinto_de_404_no_pasa_silenciosamente_a_xml(self):
        with mock.patch.object(boe, "pide", side_effect=LookupError("403")) as pedir:
            with self.assertRaises(LookupError):
                boe.ficha("BOE-A-2026-999999")
            self.assertIn("legislacion-consolidada", pedir.call_args.args[0])

    def test_identifica_los_documentos_del_diario_del_aviso_81(self):
        casos = (
            (
                "BOE-A-2008-18633", "BOE-A-2008-18633",
                "Denuncia del Convenio entre España y Dinamarca para evitar la doble imposición.",
                "Ministerio de Asuntos Exteriores y de Cooperación",
            ),
            (
                "BOE-A-2026-23755", "BOE-A-2026-23755",
                "Resolución de 12 de noviembre de 2026, del Congreso de los Diputados, por la que se ordena "
                "la publicación del Acuerdo de convalidación del Real Decreto-ley 29/2026, de 6 de octubre.",
                "Cortes Generales",
            ),
            (
                "Ley 26/2014", "BOE-A-2014-12327",
                "Ley 26/2014, de 27 de noviembre, por la que se modifican la Ley 35/2006 y otras normas tributarias.",
                "Jefatura del Estado",
            ),
            (
                "Orden HAC/56/2024", "BOE-A-2024-1772",
                "Orden HAC/56/2024, de 25 de enero, por la que se modifican las órdenes ministeriales "
                "que aprueban los modelos de autoliquidación 123, 210, 216 y otros modelos.",
                "Ministerio de Hacienda",
            ),
        )
        for cita, ident, titulo, departamento in casos:
            with self.subTest(cita=cita):
                xml = (XML.replace(IDENT.encode(), ident.encode())
                       .replace(b"Orden HFP/1338/2023, de 13 de diciembre, modelo 151.", titulo.encode())
                       .replace(b"Ministerio de Hacienda", departamento.encode()))
                self.assertEqual(boe.SEMILLA.get(cita, cita), ident)
                self.assertTrue(boe.RX_ID.fullmatch(cita) or boe.es_esa_norma(cita, titulo))
                with mock.patch.object(boe, "pide", return_value=xml) as pedir:
                    ficha = boe.ficha(ident)
                    self.assertEqual(ficha["crudo"]["identificador"], ident)
                    self.assertEqual(len(ficha["huella"]), 64)
                    pedir.assert_called_once_with(f"https://www.boe.es/diario_boe/xml.php?id={ident}", formato="xml")
                xml_otro_emisor = xml.replace(departamento.encode(), b"Comunidad de Madrid")
                with mock.patch.object(boe, "pide", return_value=xml_otro_emisor), self.assertRaises(LookupError):
                    boe.ficha(ident)

    def test_se_conserva_la_ficha_consolidada(self):
        with mock.patch.object(boe, "pide", return_value={"titulo": "Ley 5/2022, asimetrias", "fecha_actualizacion": "20251220T151301Z"}):
            fi = boe.ficha("BOE-A-2022-3712")
        self.assertNotIn("huella", fi)
        self.assertEqual(fi["actualizacion"], "20251220T151301Z")


class FlujoVigilancia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="avanza_boe_prueba_")
        self.addCleanup(self.tmp.cleanup)
        self.estado = str(Path(self.tmp.name) / "estado.json")

    def ejecutar(self, xml=XML, extra=(), citas=None, error=None, github=""):
        salida = io.StringIO()
        with mock.patch.object(sys, "argv", ["boe.py", "--estado", self.estado, *extra]), \
             mock.patch.object(boe, "citas_de", return_value=citas or {IDENT: {"beckham-law-spain-special-tax-regime.html"}}), \
             mock.patch.object(boe, "pide", return_value=xml, side_effect=error), \
             mock.patch.object(boe, "resuelve", return_value=(None, "sin identificar")), \
             mock.patch.dict(boe.os.environ, {"GITHUB_ACTIONS": github, "GITHUB_STEP_SUMMARY": ""}), \
             contextlib.redirect_stdout(salida), self.assertRaises(SystemExit) as fin:
            boe.main()
        return fin.exception.code, salida.getvalue()

    def test_cambio_de_texto_sigue_rojo_hasta_revision_explicita(self):
        self.assertEqual(self.ejecutar(extra=("--inicial",))[0], 0)
        self.assertEqual(self.ejecutar()[0], 0)
        cambio = XML.replace(b"Se aprueba", b"Se modifica")
        for _ in range(2):
            codigo, salida = self.ejecutar(cambio)
            self.assertEqual(codigo, 1)
            self.assertIn("1 cambiadas sin revisar", salida)
            self.assertIn("beckham-law-spain-special-tax-regime.html", salida)
        self.assertEqual(self.ejecutar(cambio, ("--revisado", IDENT))[0], 0)
        self.assertEqual(self.ejecutar(cambio)[0], 0)

    def test_registro_github_distingue_cambio_y_error(self):
        self.ejecutar(extra=("--inicial",))
        cambio = XML.replace(b"Se aprueba", b"Se modifica")
        codigo, salida = self.ejecutar(cambio, github="true")
        registro = next(linea for linea in salida.splitlines() if linea.startswith("::notice::BOE-PENDIENTES/1 "))
        datos = json.loads(registro.split(" ", 1)[1])
        self.assertEqual(codigo, 1)
        self.assertTrue(datos["completa"])
        self.assertRegex(datos["normas"][IDENT], r"^[0-9a-f]{12}$")

        codigo, salida = self.ejecutar(error=boe.SinRespuesta("fallo de red"), github="true")
        registro = next(linea for linea in salida.splitlines() if linea.startswith("::notice::BOE-PENDIENTES/1 "))
        self.assertEqual(codigo, 0)
        self.assertEqual(json.loads(registro.split(" ", 1)[1]), {"normas": {}, "completa": False})

    def test_nueva_fecha_sigue_rojo_hasta_revision(self):
        self.ejecutar(extra=("--inicial",))
        cambio = XML.replace(b"20251220175601", b"20261024120000")
        self.assertEqual(self.ejecutar(cambio)[0], 1)
        self.assertEqual(self.ejecutar(cambio)[0], 1)
        self.assertEqual(self.ejecutar(cambio, ("--revisado", "todo"))[0], 0)

    def test_un_cambio_sin_cita_localizada_sigue_en_rojo(self):
        """Localizar qué artículo se cita es una ayuda: si no lo encuentra, o el índice falla, el aviso no se apaga."""
        ley, titulo = "BOE-A-2006-20764", "Ley 35/2006, de 28 de noviembre, de prueba"
        def ficha(fecha):
            return {"titulo": titulo, "actualizacion": fecha, "departamento": "Jefatura del Estado", "derogada": False, "agotada": False}
        citas = {ley: {"uno.html"}}
        with mock.patch.object(boe, "ficha", return_value=ficha("20261101T080000Z")):
            self.assertEqual(self.ejecutar(citas=citas, extra=("--inicial",))[0], 0)
        for efecto in ({"return_value": "Artículo 9 (20261222): sin cita localizada"}, {"side_effect": LookupError("404")}):
            with mock.patch.object(boe, "ficha", return_value=ficha("20261222T080000Z")), \
                    mock.patch.object(boe, "alcance", **efecto):
                for _ in range(2):                                   # y al día siguiente, lo mismo
                    codigo, salida = self.ejecutar(citas=citas)
                    self.assertEqual(codigo, 1)
                    self.assertIn("1 cambiadas sin revisar", salida)
                    self.assertIn("uno.html", salida)
        with mock.patch.object(boe, "ficha", return_value=ficha("20261222T080000Z")):
            self.assertEqual(self.ejecutar(citas=citas, extra=("--revisado", ley))[0], 0)

    def test_un_documento_sin_consolidar_queda_en_rojo_hasta_que_alguien_confirma_cual_es(self):
        """Un BOE-A que la página enlaza y no está ni en la legislación consolidada ni en DOCUMENTOS_XML."""
        nuevo, titulo = "BOE-A-2026-9999", "«Orden HFP/1338/2023, de 13 de diciembre, modelo 151.»"
        def red(url, formato="json"):
            if formato == "xml":
                return XML.replace(IDENT.encode(), nuevo.encode())
            raise LookupError("404")
        self.ejecutar(extra=("--inicial",))                                         # ya había vigilancia de otra norma
        citas = {IDENT: {"beckham.html"}, nuevo: {"uno.html"}}
        def red_dos(url, formato="json"):
            return XML if IDENT in url else red(url, formato)
        for _ in range(2):                                                          # y al día siguiente, lo mismo
            codigo, salida = self.ejecutar(citas=citas, error=red_dos)
            self.assertEqual(codigo, 1)
            self.assertIn(titulo, salida)
            self.assertIn("uno.html", salida)
            self.assertNotIn("huella", json.loads(Path(self.estado).read_text(encoding="utf-8"))[nuevo])
        codigo, salida = self.ejecutar(citas=citas, error=red_dos, extra=("--revisado", nuevo))
        self.assertEqual(codigo, 0)
        self.assertEqual(self.ejecutar(citas=citas, error=red_dos)[0], 0)           # confirmada, se vigila y no repite aviso
        cambio = lambda url, formato="json": (r := red_dos(url, formato)) and (
            r.replace(b"Se aprueba", b"Se modifica") if nuevo.encode() in r else r)
        self.assertEqual(self.ejecutar(citas=citas, error=cambio)[0], 1)            # y si cambia, rojo

    def test_red_o_xml_incompleto_dan_error_con_estado_anterior_intacto(self):
        self.ejecutar(extra=("--inicial",))
        anterior = Path(self.estado).read_text(encoding="utf-8")
        codigo, salida = self.ejecutar(xml=b"<html>Error</html>")
        self.assertEqual(codigo, 1)
        self.assertIn("1 errores", salida)
        self.assertEqual(Path(self.estado).read_text(encoding="utf-8"), anterior)
        # BOE caído con vigilancia completa reciente: aviso, no rojo, y el estado no se toca.
        codigo, salida = self.ejecutar(error=boe.SinRespuesta("fallo de red"))
        self.assertEqual(codigo, 0)
        self.assertIn("BOE caído hoy", salida)
        self.assertEqual(Path(self.estado).read_text(encoding="utf-8"), anterior)

    def test_boe_caido_varios_dias_sale_en_rojo(self):
        self.ejecutar(extra=("--inicial",))
        datos = json.loads(Path(self.estado).read_text(encoding="utf-8"))
        datos["_meta"]["ultima_completa"] = "2000-01-01"
        Path(self.estado).write_text(json.dumps(datos), encoding="utf-8")
        codigo, salida = self.ejecutar(error=boe.SinRespuesta("fallo de red"))
        self.assertEqual(codigo, 1)
        self.assertIn("El BOE no contesta", salida)

    def test_boe_caido_limite_de_dias(self):
        from datetime import date, timedelta
        for dias, esperado in ((2, 0), (3, 1)):
            self.ejecutar(extra=("--inicial",))
            datos = json.loads(Path(self.estado).read_text(encoding="utf-8"))
            datos["_meta"]["ultima_completa"] = (date.today() - timedelta(days=dias)).isoformat()
            Path(self.estado).write_text(json.dumps(datos), encoding="utf-8")
            codigo, _ = self.ejecutar(error=boe.SinRespuesta("fallo de red"))
            self.assertEqual(codigo, esperado, dias)

    def test_boe_caido_sin_vigilancia_previa_conocida_sale_en_rojo(self):
        self.ejecutar(extra=("--inicial",))
        datos = json.loads(Path(self.estado).read_text(encoding="utf-8"))
        datos.pop("_meta")
        Path(self.estado).write_text(json.dumps(datos), encoding="utf-8")
        codigo, _ = self.ejecutar(error=boe.SinRespuesta("fallo de red"))
        self.assertEqual(codigo, 1)

    def test_derogacion_agotamiento_o_anulacion_siempre_dan_error(self):
        self.ejecutar(extra=("--inicial",))
        for indicador in ("estatus_derogacion", "vigencia_agotada", "judicialmente_anulada"):
            xml = XML.replace(("<" + indicador + ">N").encode(), ("<" + indicador + ">S").encode())
            codigo, salida = self.ejecutar(xml, ("--revisado", "todo"))
            self.assertEqual(codigo, 1)
            self.assertIn("1 errores", salida)

    def test_perder_estado_no_da_verde(self):
        for _ in range(2):
            codigo, salida = self.ejecutar()
            self.assertEqual(codigo, 1)
            self.assertIn("ESTADO PERDIDO", salida)
            self.assertFalse(Path(self.estado).exists())
        self.assertEqual(self.ejecutar(extra=("--inicial",))[0], 0)
        self.assertEqual(self.ejecutar()[0], 0)

    def test_pendientes_desde_no_se_limpia_solo(self):
        self.ejecutar(extra=("--inicial",))
        self.assertEqual(self.ejecutar(extra=("--pendientes-desde", "20250101"))[0], 1)
        self.assertEqual(self.ejecutar()[0], 1)
        self.assertEqual(self.ejecutar(extra=("--revisado", IDENT))[0], 0)

    def test_alias_no_puede_saltar_la_comprobacion_de_identidad(self):
        with mock.patch.dict(boe.SEMILLA, {"Ley 5/2022": IDENT}):
            codigo, salida = self.ejecutar(extra=("--inicial",), citas={IDENT: {"a.html"}, "Ley 5/2022": {"b.html"}})
        self.assertEqual(codigo, 1)
        self.assertIn("Ley 5/2022", salida)


    def test_licencia_identifica_las_tres_leyes_sin_ocultar_emisor_incorrecto(self):
        casos = (
            ("Ley 14/2010", "BOE-A-2010-20014", "Ley 14/2010, de 3 de diciembre, de espectáculos públicos, actividades recreativas y establecimientos públicos.", "Comunitat Valenciana"),
            ("Ley 6/2014", "BOE-A-2014-9626", "Ley 6/2014, de 25 de julio, de Prevención, Calidad y Control ambiental de Actividades en la Comunitat Valenciana.", "Comunitat Valenciana"),
            ("Ley 7/1985", "BOE-A-1985-5392", "Ley 7/1985, de 2 de abril, Reguladora de las Bases del Régimen Local.", "Jefatura del Estado"),
        )
        for norma, ident, titulo, departamento in casos:
            for emisor, esperado in ((departamento, 0), ("Otro emisor", 1)):
                with self.subTest(norma=norma, emisor=emisor):
                    ficha = {"titulo": titulo, "fecha_actualizacion": "20261028T080000Z",
                             "departamento": emisor, "estatus_derogacion": "N", "vigencia_agotada": "N"}
                    codigo, salida = self.ejecutar(xml=ficha, extra=("--inicial",),
                                                  citas={norma: {"licencia-de-actividad-cambio-de-titularidad.html"}})
                    self.assertEqual(codigo, esperado)
                    self.assertEqual(boe.SEMILLA[norma], ident)
                    if esperado:
                        self.assertIn("1 errores", salida)


class Transporte(unittest.TestCase):
    def setUp(self):
        self.anterior = boe.FALLOS_RED[0]
        boe.FALLOS_RED[0] = 0
        self.addCleanup(boe.FALLOS_RED.__setitem__, 0, self.anterior)

    def test_fallo_de_red_no_se_interpreta_como_documento_inexistente(self):
        with mock.patch.object(boe.urllib.request, "urlopen", side_effect=TimeoutError("sin respuesta")) as abrir, \
             mock.patch.object(boe.time, "sleep"):
            with self.assertRaises(boe.SinRespuesta):
                boe.pide("https://www.boe.es/diario_boe/xml.php?id=" + IDENT, formato="xml")
        self.assertEqual(abrir.call_count, 3)
        self.assertEqual(boe.FALLOS_RED[0], 1)

    def test_404_es_error_y_no_una_excepcion_excluida(self):
        error = boe.urllib.error.HTTPError("https://www.boe.es/", 404, "No encontrado", {}, None)
        with mock.patch.object(boe.urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(LookupError):
                boe.pide("https://www.boe.es/diario_boe/xml.php?id=" + IDENT, formato="xml")


class IdentificacionNormas(unittest.TestCase):
    def test_ley_52022_se_desambigua_por_materia(self):
        buena = "Ley 5/2022, de 9 de marzo, en relacion con las asimetr\u00edas h\u00edbridas."
        self.assertTrue(boe.es_esa_norma("Ley 5/2022", buena))
        self.assertFalse(boe.es_esa_norma("Ley 5/2022", "Ley 5/2022, de la Comunidad de Madrid, de tributos cedidos."))

    def test_licencia_rechaza_leyes_homonimas_de_otra_materia(self):
        for norma, titulo in (
            ("Ley 14/2010", "Ley 14/2010, de 5 de julio, sobre las infraestructuras y los servicios de información geográfica en España."),
            ("Ley 6/2014", "Ley 6/2014, de 7 de abril, por la que se modifica el texto articulado de la Ley sobre Tráfico, Circulación de Vehículos a Motor y Seguridad Vial."),
            ("Ley 7/1985", "Ley 7/1985, de 14 de mayo, de ordenación de la función pública."),
        ):
            with self.subTest(norma=norma):
                self.assertFalse(boe.es_esa_norma(norma, titulo))

    def test_extranjeria_es_organica_y_no_ley_ordinaria(self):
        titulo = "Ley Org\u00e1nica 4/2000, de 11 de enero, sobre extranjeros."
        self.assertTrue(boe.es_esa_norma("Ley Org\u00e1nica 4/2000", titulo))
        self.assertFalse(boe.es_esa_norma("Ley 4/2000", titulo))
        self.assertEqual(boe.SEMILLA["Ley Org\u00e1nica 4/2000"], "BOE-A-2000-544")
        self.assertEqual([m.group(1) for m in boe.RX_NORMA.finditer(titulo)], ["Ley Org\u00e1nica"])



class Reparos279(unittest.TestCase):
    def test_articulos_sufijos_ordinales_y_otra_ley(self):
        for titulo, cita, esperado in [
            ("Artículo primero. Procedimiento.", "artículo primero", True),
            ("Disposición adicional segunda. Acceso.", "disposición adicional segunda", True),
            ("Artículo 75.", "artículos 74 bis.2 y 75", True),
            ("Artículo 74 bis.", "artículos 74 bis.2 y 75", True),
            ("Artículo 74 ter.", "artículo 74 bis", False),
            ("Artículo 20.", "art. 20 de la Ley 1/2024", False),
            ("Artículo 20.", "art. 20 de la LIVA", False),
            ("Disposición adicional segunda. Acceso.", "disposición adicional segunda de la Ley 1/2024", False),
            ("Disposición adicional segunda. Acceso.", "disposición adicional segunda de la Ley 3/2024", True),
            ("Artículo 20.", "art. 20 de la Ley 3/2024", True),
        ]:
            with self.subTest(titulo=titulo, cita=cita):
                self.assertEqual(boe.cita_bloque(cita, IDENT, {"id": "abc", "titulo": titulo},
                                                "Ley 3/2024, de 5 de enero"), esperado)

    def test_indice_retrasado_y_formato_diccionario(self):
        b = dict(id="a1", titulo="Artículo 1", fecha_actualizacion="20241201")
        with mock.patch.object(boe, "pide", return_value={"data": {"bloque": [b]}}):
            self.assertIn("ninguno en artículos", boe.alcance(".", IDENT, [], "20261101"))

    def test_no_cierra_sin_seccion_y_recupera_ayer(self):
        from datetime import date
        cola = mock.Mock(hoy=date(2026, 12, 21))
        cola.pieza.return_value = {}
        datos = {"data": {"sumario": {"metadatos": {"fecha_publicacion": "20261221"},
                                      "diario": [{"seccion": [{"codigo": "2A"}]}]}}}
        with mock.patch.object(boe, "citas_de", return_value={}), mock.patch.object(boe, "pide", return_value=datos):
            with self.assertRaises(LookupError):
                boe.sumario(cola, ".")
        cola.hoy = date(2026, 12, 22)
        with mock.patch.object(boe, "sumario_fecha") as diario:
            boe.sumario(cola, ".")
            self.assertEqual([x.args[-1] for x in diario.call_args_list], ["20261221", "20261222"])
            self.assertEqual(cola.pieza.return_value["pendientes"], [])

    def test_recupera_los_dias_sin_ejecucion_domingos_incluidos(self):
        from datetime import date
        for completo, hoy, esperado in [
            ("20261218", date(2026, 12, 21), ["20261219", "20261220", "20261221"]),  # faltó el sábado; el domingo se mira por si hay extraordinario
            ("20261224", date(2026, 12, 28), ["20261225", "20261226", "20261227", "20261228"]),  # el 25 de diciembre sí sale
            ("20261221", date(2026, 12, 22), ["20261220", "20261222"]),  # martes y miércoles repiten el domingo, por si su
            ("20261222", date(2026, 12, 23), ["20261220", "20261223"]),  # 404 fue un fallo del BOE y sí hubo extraordinario
            ("20261223", date(2026, 12, 24), ["20261224"]),
            ("20261223", date(2026, 12, 23), []),
            (None, date(2026, 12, 23), ["20261223"]),
        ]:
            with self.subTest(completo=completo, hoy=hoy):
                cola = mock.Mock(hoy=hoy)
                cola.pieza.return_value = {"completo": completo} if completo else {}
                with mock.patch.object(boe, "sumario_fecha") as diario:
                    boe.sumario(cola, ".")
                self.assertEqual([x.args[-1] for x in diario.call_args_list], esperado)

    def test_un_dia_que_falla_queda_pendiente_y_no_corta_los_demas(self):
        from datetime import date
        cola = mock.Mock(hoy=date(2026, 12, 23))
        cola.pieza.return_value = {"completo": "20261221"}
        with mock.patch.object(boe, "sumario_fecha", side_effect=[None, RuntimeError("inesperado"), None]) as diario:
            with self.assertRaises(LookupError):
                boe.sumario(cola, ".")
        self.assertEqual([x.args[-1] for x in diario.call_args_list], ["20261220", "20261222", "20261223"])
        self.assertEqual(cola.pieza.return_value, {"completo": "20261223", "pendientes": ["20261222"]})
        with mock.patch.object(boe, "sumario_fecha") as diario:
            boe.sumario(cola, ".")
        self.assertEqual([x.args[-1] for x in diario.call_args_list], ["20261222"])


class Ampliacion279(unittest.TestCase):
    def test_solo_404_admite_diario_con_identidad_comprobada(self):
        nuevo = "BOE-A-2026-9999"
        with mock.patch.object(boe, "pide", side_effect=[LookupError("404"), XML.replace(IDENT.encode(), nuevo.encode())]):
            self.assertEqual(len(boe.ficha(nuevo)["huella"]), 64)
        with mock.patch.object(boe, "pide", side_effect=[LookupError("404"), XML]):
            with self.assertRaises(LookupError):
                boe.ficha(nuevo)

    def test_enlaces_locales_sin_cruzar_normas(self):
        b = "BOE-A-2021-11473"
        html = f"<a href='https://www.boe.es/buscar/act.php?id={b}#a4'>Ley 11/2021</a>"
        self.assertEqual(boe.enlaces_boe(html), {b})
        self.assertFalse(boe.enlaces_boe(html.replace("www.boe.es", "www.boe.es.example.org")))
        f = {"ficha": {"titulo": "Ley 11/2021, de 9 de julio"}}
        ids = {b: f, IDENT: f}
        for enlaces, esperado in [({"p": {b}}, b), ({"x": {b}}, None), ({"p": {b, IDENT}}, None)]:
            self.assertEqual(boe.id_en_paginas("Ley 11/2021", ["p"], enlaces, ids), esperado)
        self.assertIsNone(boe.id_en_paginas("Ley 11/2021", ["p", "q"], {"p": {b}, "q": {IDENT}}, ids))

    def test_indice_y_citas_por_numero_rango_y_ancla(self):
        b = dict(id="a8-5", titulo="Artículo 83", fecha_actualizacion="20261222")
        with tempfile.TemporaryDirectory() as directorio:
            for pagina, texto in {"uno": "arts. 81 a 84", "dos": "article 83.2", "tres": "Art. 830",
                                  "cuatro": f'<a href="https://www.boe.es/?id={IDENT}#a8-5">art.</a>'}.items():
                Path(directorio, pagina).write_text(texto, encoding="utf-8")
            with mock.patch.object(boe, "pide", return_value={"data": [{"bloque": [b]}]}):
                self.assertIn("Artículo 83 (20261222): cuatro, dos, uno",
                              boe.alcance(directorio, IDENT, ["uno","dos","tres","cuatro"], "20261221"))
                self.assertIn("sin cita localizada", boe.alcance(directorio, IDENT, ["tres"], "20261221"))
                self.assertIn("ninguno en artículos", boe.alcance(directorio, IDENT, ["uno"], "20261223"))
            with mock.patch.object(boe, "pide", return_value={"data": [{"bloque": []}]}):
                with self.assertRaises(LookupError):
                    boe.alcance(directorio, IDENT, ["uno"], "20261221")

    def test_sumario_mismo_id_una_vez_y_fecha_comprobada(self):
        from datetime import date
        cola = mock.Mock(hoy=date(2026, 12, 22))
        cola.pieza.return_value = {}
        item = {"identificador": "BOE-A-2026-26785", "titulo": "Medidas urgentes"}
        sec = [{"codigo": "1", "departamento": [{"item": [item, item]}]},
               {"codigo": "2A", "item": [{"identificador": "BOE-A-2026-1"}]}]
        datos = {"data": {"sumario": {"metadatos": {"fecha_publicacion": "20261222"},
                                      "diario": [{"seccion": sec}]}}}
        diario = """<documento><metadatos><identificador>BOE-A-2026-26785</identificador>
          <titulo>Medidas urgentes</titulo><fecha_publicacion>20261222</fecha_publicacion></metadatos>
          <texto>Prórroga</texto><analisis><referencias><anteriores><anterior referencia="BOE-A-2020-14368">
          <palabra>MODIFICA</palabra></anterior></anteriores></referencias></analisis></documento>"""
        with mock.patch.object(boe, "citas_de", return_value={"BOE-A-2020-14368":{"p"}}):
            with mock.patch.object(boe, "pide", side_effect=[datos, diario.replace("20261222", "20261221")]):
                with self.assertRaises(LookupError):
                    boe.sumario(cola, ".")
                self.assertEqual(cola.pieza.return_value, {'pendientes': ['20261222']})
            with mock.patch.object(boe, "pide", side_effect=[datos, diario]):
                boe.sumario(cola, ".")
                boe.sumario(cola, ".")
        cola.aviso.assert_called_once()
        self.assertIn("BOE-A-2020-14368", cola.aviso.call_args.args[1])
        cola.pieza.return_value = {}
        with mock.patch.object(boe, "citas_de", return_value={"Real Decreto Legislativo 1/2020": {"p"}}), \
                mock.patch.object(boe, "pide", side_effect=[datos, diario.replace("14368", "4859")]), \
                mock.patch.object(boe, "ficha", return_value={"titulo": "Real Decreto Legislativo 1/2020, de 5 de mayo"}):
            boe.sumario(cola, ".")
            self.assertIn("BOE-A-2020-4859", cola.aviso.call_args.args[1])
        self.assertTrue(boe.TEMAS.search("Impuesto sobre Sociedades"))
        self.assertFalse(boe.TEMAS.search("comunidades autónomas"))


class Temas280(unittest.TestCase):
    def test_temas_solo_titulo_y_materias_y_referencias_conservadas(self):
        item = {"identificador": "BOE-A-2026-26785", "titulo": "Medidas urgentes"}
        datos = {"data": {"sumario": {"metadatos": {"fecha_publicacion": "20261222"},
                    "diario": [{"seccion": [{"codigo": "1", "item": [item]}]}]}}}
        xml = """<documento><metadatos><identificador>BOE-A-2026-26785</identificador>
            <titulo>Medidas urgentes</titulo><fecha_publicacion>20261222</fecha_publicacion>
            </metadatos><texto>IVA e IRPF en una cita incidental.</texto>
            <analisis>{}</analisis></documento>"""
        for analisis, citas, esperado in [
            ("", {}, False),
            ("<materias><materia codigo='1'>Seguridad Social</materia></materias>", {}, True),
            ("<referencias><anteriores><anterior referencia='BOE-A-2020-14368'>"
             "<palabra>MODIFICA</palabra></anterior></anteriores></referencias>",
             {"BOE-A-2020-14368": {"p"}}, True),
        ]:
            with self.subTest(analisis=analisis):
                cola = mock.Mock()
                with mock.patch.object(boe, "citas_de", return_value=citas), \
                     mock.patch.object(boe, "pide", side_effect=[datos, xml.format(analisis)]):
                    boe.sumario_fecha(cola, ".", "20261222")
                self.assertEqual(cola.aviso.called, esperado)
        # El título basta aunque el análisis no tenga materias.
        item["titulo"] = "Medidas sobre IRPF"
        cola = mock.Mock()
        with mock.patch.object(boe, "citas_de", return_value={}), \
             mock.patch.object(boe, "pide", side_effect=[datos, xml.format("").replace("Medidas urgentes", item["titulo"]) ]):
            boe.sumario_fecha(cola, ".", "20261222")
        self.assertIn("irpf", cola.aviso.call_args.args[1])


class Reparos280(unittest.TestCase):
    """Repaso de Claude a la v2: referencias sin ID (BOE-A-2026-26581, 19/12), léxico de extranjería y domingo."""
    ANALISIS = ("<referencias><anteriores>"
                "<anterior referencia='---'><palabra>DEROGA</palabra>"
                "<texto>el Decreto 22/1999, de 11 de febrero (BOCM núm. 41, de 18 de febrero de 1999)</texto></anterior>"
                "<anterior referencia='---'><palabra>MODIFICA</palabra>"
                "<texto>los arts. 30.4 y 38.1 del Decreto 21/2002, de 24 de enero (BOCM núm. 30)</texto></anterior>"
                "</anteriores></referencias>")

    def _dia(self, citas, analisis, titulo="Ley 7/2026, de 3 de noviembre, de Defensa del Contribuyente"):
        item = {"identificador": "BOE-A-2026-26581", "titulo": titulo}
        datos = {"data": {"sumario": {"metadatos": {"fecha_publicacion": "20261219"},
                    "diario": [{"seccion": [{"codigo": "1", "item": [item]}]}]}}}
        xml = (f"<documento><metadatos><identificador>BOE-A-2026-26581</identificador><titulo>{titulo}</titulo>"
               f"<fecha_publicacion>20261219</fecha_publicacion></metadatos><texto>Texto.</texto>"
               f"<analisis>{analisis}</analisis></documento>")
        cola = mock.Mock()
        with mock.patch.object(boe, "citas_de", return_value=citas), \
             mock.patch.object(boe, "pide", side_effect=[datos, xml]), \
             mock.patch.object(boe, "ficha", side_effect=AssertionError("no debe pedir ficha sin ID")):
            boe.sumario_fecha(cola, ".", "20261219")
        return cola

    def test_referencia_sin_id_no_bloquea_el_dia(self):
        cola = self._dia({}, self.ANALISIS)
        cola.revisada.assert_called_once_with("sumario:20261219")
        self.assertFalse(cola.aviso.called)

    def test_referencia_sin_id_avisa_si_es_una_norma_citada_por_nombre(self):
        for citada in ("Decreto 22/1999", "Decreto 21/2002"):  # la segunda va tras «los arts. 30.4 y 38.1 del»
            cola = self._dia({citada: {"p"}}, self.ANALISIS)
            self.assertIn(citada, cola.aviso.call_args.args[1])
        self.assertFalse(self._dia({"Decreto 22/19": {"p"}}, self.ANALISIS).aviso.called)

    BORM = ("<anteriores><anterior referencia='BORM-s-2026-90113' orden='2015'>"
            "<palabra codigo='270'>MODIFICA</palabra>"
            "<texto>lo indicado del Decreto-Ley 2/2026, de 7 de mayo</texto></anterior></anteriores>")

    def test_referencia_borm_del_23_de_diciembre_se_coteja_por_nombre(self):
        cola = self._dia({"Decreto-ley 2/2026": {"p"}}, self.BORM)
        self.assertIn("Decreto-ley 2/2026", cola.aviso.call_args.args[1])
        cola.revisada.assert_called_once_with("sumario:20261219")
        otra = self._dia({"Decreto-ley 2/2025": {"p"}}, self.BORM)
        otra.aviso.assert_not_called()
        otra.revisada.assert_called_once_with("sumario:20261219")

    def test_referencia_borm_incompleta_no_cierra_el_dia(self):
        for malo in (self.BORM.replace("90113", ""), self.BORM.replace("2026-", "26-"),
                     self.BORM.replace("90113", "90X13"),
                     self.BORM.replace("lo indicado del Decreto-Ley 2/2026, de 7 de mayo", "  ")):
            with self.subTest(xml=malo), self.assertRaisesRegex(LookupError, "referencia incompleta"):
                self._dia({}, malo)

    def test_referencia_con_id_mal_formado_sigue_en_rojo(self):
        malo = self.ANALISIS.replace("referencia='---'", "referencia='BOE-X'", 1)
        with self.assertRaises(LookupError):
            self._dia({}, malo)

    def test_materia_extranjeros_y_titulo_del_reglamento(self):
        self.assertTrue(boe.TEMAS.search("Acuerdos internacionales; Extranjeros; Migraciones"))
        self.assertTrue(boe.TEMAS.search("sobre derechos y libertades de los extranjeros en España"))
        self.assertTrue(boe.TEMAS.search("Extranjería"))
        self.assertFalse(boe.TEMAS.search("inversiones extranjeras directas"))

    def test_domingo_de_hoy_no_entra_y_lo_recupera_el_lunes(self):
        from datetime import date
        cola = mock.Mock(hoy=date(2026, 12, 27))
        cola.pieza.return_value = {"completo": "20261225"}
        with mock.patch.object(boe, "sumario_fecha") as diario:
            boe.sumario(cola, ".")
        self.assertEqual([x.args[-1] for x in diario.call_args_list], ["20261226"])
        self.assertEqual(cola.pieza.return_value, {"completo": "20261226", "pendientes": []})
        cola = mock.Mock(hoy=date(2020, 10, 26))  # confirmación de ChatGPT: domingo 25/10/2020 con BOE-S-2020-282
        cola.pieza.return_value = {"completo": "20201024"}
        with mock.patch.object(boe, "sumario_fecha") as diario:
            boe.sumario(cola, ".")
        self.assertEqual([x.args[-1] for x in diario.call_args_list], ["20201025", "20201026"])

    def test_domingo_sin_edicion_queda_mirado_y_otro_fallo_pendiente(self):
        cola = mock.Mock()
        with mock.patch.object(boe, "pide", side_effect=LookupError("404")):
            boe.sumario_fecha(cola, ".", "20261220")
        self.assertFalse(cola.revisada.called)           # un 404 no es una lectura: no da nada por resuelto
        with mock.patch.object(boe, "pide", side_effect=LookupError("404")), self.assertRaises(LookupError):
            boe.sumario_fecha(mock.Mock(), ".", "20261221")  # en lunes, un 404 es fallo
        with mock.patch.object(boe, "pide", side_effect=LookupError("500")), self.assertRaises(LookupError):
            boe.sumario_fecha(mock.Mock(), ".", "20261220")

    def test_con_la_cola_de_verdad_guarda_el_dia_y_la_linea(self):
        """El sumario por dentro de vigia.py, sin sustituir la cola: la pieza se acepta, el aviso llega a cola-trabajo.md, el
        día queda guardado en estado.json y la misma jornada no se vuelve a leer."""
        from datetime import date
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        self.addCleanup(sys.path.remove, sys.path[0])
        import vigia
        item = {"identificador": "BOE-A-2026-26581", "titulo": "Real Decreto-ley 9/2026, de medidas de prueba"}
        dia = {"data": {"sumario": {"metadatos": {"fecha_publicacion": "20261224"},
                                    "diario": [{"seccion": [{"codigo": "1", "item": [item]}]}]}}}
        xml = (f"<documento><metadatos><identificador>BOE-A-2026-26581</identificador><titulo>{item['titulo']}</titulo>"
               "<fecha_publicacion>20261224</fecha_publicacion></metadatos><texto>Texto.</texto><analisis><referencias>"
               "<anteriores><anterior referencia='BOE-A-2006-20764'><palabra>MODIFICA</palabra><texto>la Ley 35/2006</texto>"
               "</anterior></anteriores></referencias></analisis></documento>")
        def red(url, formato="json"):
            if url.endswith("/sumario/20261224"):
                return dia
            if formato == "xml" and url.endswith("BOE-A-2026-26581"):
                return xml
            raise AssertionError("no se esperaba " + url)
        with tempfile.TemporaryDirectory() as datos, tempfile.TemporaryDirectory() as raiz:
            Path(raiz, "una.html").write_text('<a href="https://www.boe.es/buscar/act.php?id=BOE-A-2006-20764">IRPF</a>', "utf-8")
            cola = vigia.Cola(datos, date(2026, 12, 24))
            with mock.patch.object(boe, "pide", side_effect=red) as pedir, mock.patch.dict(sys.modules, {"boe": boe}), \
                    contextlib.redirect_stdout(io.StringIO()):
                vigia.ejecuta_piezas(cola, ["sumario"], raiz, datos)
                cola.cierra()
                self.assertEqual(pedir.call_count, 2)
                self.assertIn("- NORMA · BOE-A-2026-26581 - BOE-A-2006-20764", Path(datos, "cola-trabajo.md").read_text("utf-8"))
                self.assertEqual(json.loads(Path(datos, "estado.json").read_text("utf-8"))["piezas"]["sumario"],
                                 {"completo": "20261224", "pendientes": []})
                otra = vigia.Cola(datos, date(2026, 12, 24))         # otra ejecución del mismo día, con lo guardado
                vigia.ejecuta_piezas(otra, ["sumario"], raiz, datos)
                self.assertEqual(pedir.call_count, 2)

    def test_referencia_sin_id_avisa_tambien_con_norma_de_semilla(self):
        """Contraejemplo de ChatGPT: «---» y una ley que SEMILLA traduce a ID."""
        analisis = self.ANALISIS.replace("el Decreto 22/1999, de 11 de febrero (BOCM núm. 41, de 18 de febrero de 1999)",
                                         "el artículo 1 de la Ley 35/2006, de 28 de noviembre", 1)
        with mock.patch.dict(boe.SEMILLA, {"Ley 35/2006": "BOE-A-2006-20764"}):
            cola = self._dia({"Ley 35/2006": {"p"}}, analisis)
        self.assertIn("Ley 35/2006", cola.aviso.call_args.args[1])

    def test_referencia_sin_id_avisa_con_norma_que_la_web_solo_enlaza(self):
        """Segundo contraejemplo de ChatGPT (v3): la web vigila la norma por su enlace BOE-A y no la nombra."""
        def analisis(norma):
            return self.ANALISIS.replace("el Decreto 22/1999, de 11 de febrero (BOCM núm. 41, de 18 de febrero de 1999)",
                                         f"el artículo 1 de la {norma}, de 28 de noviembre", 1)
        with mock.patch.dict(boe.SEMILLA, {"Ley 35/2006": "BOE-A-2006-20764"}):
            cola = self._dia({"BOE-A-2006-20764": {"p"}}, analisis("Ley 35/2006"))
        self.assertIn("Ley 35/2006", cola.aviso.call_args.args[1])
        self.assertFalse(self._dia({"BOE-A-2006-20764": {"p"}}, self.ANALISIS).aviso.called)      # otra norma: no avisa
        # Fuera de SEMILLA: el nombre sale del estado guardado o de la ficha del BOE. Sin ninguno, el día no se da por mirado.
        ident, titulo = "BOE-A-2031-77", "Ley 9/2031, de 28 de noviembre, de prueba"
        self.assertEqual(boe.nombres_vigilados({ident: {"p"}}, {ident: {"id": ident, "titulo": titulo}}), {"Ley 9/2031"})
        with mock.patch.object(boe, "ficha", return_value={"titulo": titulo}) as pide_ficha:
            self.assertEqual(boe.nombres_vigilados({ident: {"p"}, "Ley 1/2000": {"p"}}, {}), {"Ley 9/2031", "Ley 1/2000"})
        pide_ficha.assert_called_once_with(ident)
        for respuesta in ({"return_value": {"titulo": ""}}, {"side_effect": LookupError("404")}):
            with mock.patch.object(boe, "ficha", **respuesta), self.assertRaises(LookupError):
                boe.nombres_vigilados({ident: {"p"}}, {})


if __name__ == "__main__":
    unittest.main()
