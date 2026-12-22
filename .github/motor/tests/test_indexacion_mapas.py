"""Regresiones de los dos mapas y del aislamiento de Search Console, sin red."""
import contextlib
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import indexa
import publicacion
import vigia


GOOGLE = indexa.BASE + "google.html"
TRASLADADA = indexa.BASE + "trasladada.html"
BING = indexa.BASE + "bing.html"
HOY = dt.date(2026, 12, 22)
CODIFICACION_INVALIDA = '<?xml version="1.0" encoding="sitemap-invalido"?>'


def mapa(*urls):
    entradas = "".join(f"<url><loc>{url}</loc></url>" for url in urls)
    return f'<urlset xmlns="{indexa.NS["s"]}">{entradas}</urlset>'


class IndexacionMapas(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.raiz = Path(temporal.name)
        self.datos = self.raiz / "motor"
        self.datos.mkdir()
        (self.raiz / "sitemap.xml").write_text(mapa(GOOGLE), encoding="utf-8")
        (self.raiz / "sitemap-bing.xml").write_text(mapa(TRASLADADA, BING, GOOGLE), encoding="utf-8")

    def cola(self, dia=HOY):
        return vigia.Cola(str(self.datos), dia)

    def test_bing_lee_ambos_mapas_google_y_yandex_el_general(self):
        cola = self.cola()
        estado = cola.pieza("indexacion")
        estado.update(urls=[GOOGLE, TRASLADADA], urls_mapa_bing=[GOOGLE, TRASLADADA],
                      bing={"pendientes": [GOOGLE]}, yandex={"pendientes": [TRASLADADA]})
        with mock.patch.object(indexa, "bing") as bing, mock.patch.object(indexa, "gsc") as gsc, \
             mock.patch.object(indexa, "yandex_con_tope") as yandex:
            _, fallos = indexa.ejecuta(cola, str(self.raiz), self.entorno())
        self.assertEqual(fallos, [])
        self.assertEqual(bing.call_args.args[1], [GOOGLE, TRASLADADA, BING])
        self.assertEqual(estado["bing"]["pendientes"], [GOOGLE, BING, TRASLADADA])
        self.assertEqual(gsc.call_args.args[2], [GOOGLE])
        self.assertEqual(yandex.call_args.args[1], [GOOGLE])
        self.assertEqual(estado["yandex"]["pendientes"], [])
        self.assertEqual(estado["urls_mapa_bing"], [TRASLADADA, BING, GOOGLE])

    @staticmethod
    def entorno():
        return {"BING_API_KEY": "prueba", "GSC_KEY": "prueba", "YANDEX_TOKEN": "prueba"}

    def test_bing_conserva_su_estado_y_reanuda_desde_el_ultimo_mapa_valido(self):
        archivo_bing = self.raiz / "sitemap-bing.xml"
        cola = self.cola()
        estado = cola.pieza("indexacion")
        bing_anterior = {"pendientes": [BING], "cursor": 2, "caida_desde": "2026-12-20"}
        estado.update(sha="valido", urls=[GOOGLE, TRASLADADA], urls_mapa_bing=[BING, GOOGLE],
                      bing=bing_anterior.copy())
        with mock.patch.object(indexa, "bing") as bing, mock.patch.object(indexa, "gsc") as gsc, \
             mock.patch.object(indexa, "yandex_con_tope") as yandex, mock.patch.object(indexa, "git") as git:
            git.side_effect = lambda raiz, *args: {
                "rev-parse": "actual", "cat-file": "", "diff": "bing.html"
            }.get(args[0])
            for contenido in ("<urlset", mapa(), CODIFICACION_INVALIDA + mapa(BING),
                              mapa(BING).replace("</urlset>", "<url /></urlset>"), None):
                with self.subTest(contenido=contenido):
                    if contenido is None:
                        archivo_bing.unlink()
                    else:
                        archivo_bing.write_text(contenido, encoding="utf-8")
                    _, fallos = indexa.ejecuta(cola, str(self.raiz), self.entorno())
                    self.assertTrue(fallos[0].startswith("bing mapa:"))
                    self.assertEqual(estado["bing"], bing_anterior)
                    self.assertEqual(estado["urls_mapa_bing"], [BING, GOOGLE])
                    self.assertEqual(estado["referencia_bing"]["sha"], "valido")
                    self.assertEqual(estado["sha"], "actual")
            bing.assert_not_called()
            self.assertEqual(gsc.call_count, 5)
            self.assertEqual(yandex.call_count, 5)
            archivo_bing.write_text(mapa(TRASLADADA, BING), encoding="utf-8")
            _, fallos = indexa.ejecuta(cola, str(self.raiz), self.entorno())
            self.assertEqual(fallos, [])
            bing.assert_called_once()
            self.assertCountEqual(bing.call_args.args[2], [GOOGLE, TRASLADADA, BING])
            self.assertCountEqual(estado["bing"]["pendientes"], [GOOGLE, TRASLADADA, BING])
            self.assertEqual(estado["referencia_bing"]["sha"], "actual")
            self.assertIn(mock.call(str(self.raiz), "diff", "--name-only", "valido", "HEAD"), git.call_args_list)

    def test_bing_detecta_la_desaparicion_en_git_aunque_no_haya_estado_previo(self):
        (self.raiz / "sitemap-bing.xml").unlink()
        with mock.patch.object(indexa, "git", side_effect=lambda raiz, *args: "mapa-bing" if args[0] == "log" else None), \
             mock.patch.object(indexa, "bing") as bing, mock.patch.object(indexa, "gsc") as gsc, \
             mock.patch.object(indexa, "yandex_con_tope") as yandex:
            _, fallos = indexa.ejecuta(self.cola(), str(self.raiz), self.entorno())
        self.assertEqual(fallos, ["bing mapa: FileNotFoundError"])
        bing.assert_not_called()
        gsc.assert_called_once()
        yandex.assert_called_once()

    def ejecuta_gsc(self, dia, operacion, estados):
        respuestas = iter(estados)
        llamadas = []

        def pide(url, *args):
            llamadas.append(url)
            estado = next(respuestas) if operacion in url else 200
            if isinstance(estado, tuple):
                return estado
            if estado != 200:
                return estado, {"error": {"message": "texto privado"}}
            if url == indexa.GSC_INSPECT:
                return 200, {"inspectionResult": {"indexStatusResult": {"verdict": "PASS"}}}
            return 200, {"rows": []}

        cola = self.cola(dia)
        with mock.patch.object(indexa, "pide", side_effect=pide), mock.patch.object(indexa.time, "sleep") as espera, \
             mock.patch.object(indexa, "bing") as bing, mock.patch.object(indexa, "yandex_con_tope") as yandex:
            metricas, fallos = indexa.ejecuta(cola, str(self.raiz), self.entorno(), token_gsc="prueba")
        bing.assert_called_once()
        yandex.assert_called_once()
        lineas = "\n".join(cola.cierra())
        self.assertNotIn("texto privado", lineas)
        return metricas, fallos, lineas, sum(operacion in url for url in llamadas), espera.call_args_list

    def test_google_reintenta_dos_veces_y_recupera_ambas_operaciones(self):
        for operacion in ("index:inspect", "searchAnalytics/query"):
            with self.subTest(operacion=operacion):
                metricas, fallos, lineas, intentos, esperas = self.ejecuta_gsc(HOY, operacion, [500, 503, 200])
                self.assertEqual((intentos, esperas), (3, [mock.call(5), mock.call(10)]))
                self.assertEqual(fallos, [])
                self.assertNotIn("INDEXA-ESPERA", lineas)
                self.assertEqual(metricas["gsc_indexadas"], 1)
                self.assertEqual(metricas["gsc_impr_28d"], 0)

    def test_google_avisa_primer_dia_y_pasa_a_rojo_solo_al_segundo_dia_seguido(self):
        operacion = "searchAnalytics/query"
        aviso = "INDEXA-ESPERA · gsc no responde"
        casos = ((0, False, aviso), (0, False, ""),
                 (1, True, "MOTOR · gsc sin servicio desde 2026-12-22"), (3, False, aviso))
        for dias, rojo, esperado in casos:
            with self.subTest(dias=dias, rojo=rojo, aviso=esperado):
                _, fallos, lineas, intentos, esperas = self.ejecuta_gsc(HOY + dt.timedelta(days=dias),
                                                                      operacion, [500] * 3)
                self.assertEqual((intentos, esperas), (3, [mock.call(5), mock.call(10)]))
                self.assertEqual(bool(fallos), rojo)
                if esperado:
                    self.assertIn(esperado, lineas)
                else:
                    self.assertEqual(lineas, "")  # el aviso ya salió en la primera ejecución del día
        self.ejecuta_gsc(HOY + dt.timedelta(days=4), operacion, [200])
        _, fallos, lineas, _, _ = self.ejecuta_gsc(HOY + dt.timedelta(days=5), operacion, [500] * 3)
        self.assertEqual(fallos, [])
        self.assertIn("INDEXA-ESPERA", lineas)

    def test_google_error_permanente_sigue_rojo_sin_reintentar(self):
        _, fallos, lineas, intentos, esperas = self.ejecuta_gsc(HOY, "searchAnalytics/query", [401])
        self.assertEqual((intentos, esperas), (1, []))
        self.assertEqual(fallos, ["gsc: ErrorApi"])
        self.assertIn("MOTOR · gsc ha fallado: Search Console query: HTTP 401", lineas)

    def test_google_http_200_incompleto_reintenta_sin_borrar_la_racha(self):
        op = "searchAnalytics/query"
        self.ejecuta_gsc(HOY, op, [500] * 3)
        metricas, fallos, lineas, intentos, esperas = self.ejecuta_gsc(
            HOY + dt.timedelta(days=1), op, [(200, None), (200, {}), (200, {"rows": [{"keys": ["sin página"]}]})]
        )
        self.assertEqual((intentos, esperas), (3, [mock.call(5), mock.call(10)]))
        self.assertNotIn("gsc_impr_28d", metricas)
        self.assertTrue(fallos)
        self.assertIn("gsc sin servicio desde 2026-12-22", lineas)
        metricas, fallos, _, intentos, esperas = self.ejecuta_gsc(
            HOY + dt.timedelta(days=2), "index:inspect", [(200, {"inspectionResult": {}}), 200]
        )
        self.assertEqual((intentos, esperas), (2, [mock.call(5)]))
        self.assertEqual(fallos, [])
        self.assertEqual(metricas["gsc_indexadas"], 1)

    def test_google_en_espera_no_oculta_errores_de_bing_y_yandex(self):
        cola = self.cola()
        with mock.patch.object(indexa, "pide", return_value=(500, {})), \
             mock.patch.object(indexa.time, "sleep"), \
             mock.patch.object(indexa, "bing", side_effect=indexa.ErrorApi("fallo Bing")), \
             mock.patch.object(indexa, "yandex_con_tope", side_effect=indexa.ErrorApi("fallo Yandex")):
            _, fallos = indexa.ejecuta(cola, str(self.raiz), self.entorno(), token_gsc="prueba")
        self.assertEqual(fallos, ["bing: ErrorApi", "yandex: ErrorApi"])
        lineas = "\n".join(cola.cierra())
        self.assertIn("INDEXA-ESPERA · gsc no responde", lineas)
        self.assertIn("MOTOR · bing ha fallado: fallo Bing", lineas)
        self.assertIn("MOTOR · yandex ha fallado: fallo Yandex", lineas)


class PublicacionMapas(unittest.TestCase):
    def test_cambio_solo_en_mapa_bing_desencadena_huella_y_aviso_deduplicado(self):
        self.publica(mapa(GOOGLE), mapa(TRASLADADA), ["sitemap-bing.xml"], ["bing.html", "sitemap-bing.xml"], [BING])

    def test_traslados_en_ambos_sentidos_sin_cambios_en_html(self):
        self.publica(mapa(GOOGLE, BING), mapa(BING), ["sitemap.xml"], ["bing.html", "sitemap.xml"], [BING])
        self.publica(mapa(GOOGLE, BING), mapa(BING, TRASLADADA), ["sitemap-bing.xml"],
                     ["bing.html", "sitemap-bing.xml"], [BING], google_actual=mapa(GOOGLE, BING),
                     bing_actual=mapa(TRASLADADA))

    def test_cambio_de_metadatos_del_mapa_solo_espera_el_despliegue(self):
        self.publica(mapa(GOOGLE), mapa(BING), ["sitemap-bing.xml"], ["sitemap-bing.xml"], [])

    def test_primer_mapa_bing_legitimo(self):
        self.publica(mapa(GOOGLE), None, ["sitemap-bing.xml"], ["bing.html", "sitemap-bing.xml"], [BING])

    def test_mapas_invalidos_o_desaparecidos_cancelan_antes_de_enviar(self):
        incompleto = mapa(BING).replace("</urlset>", "<url /></urlset>")
        for anterior, actual, historial in ((mapa(BING), "<xml", False), (mapa(BING), incompleto, False),
                                            (incompleto, mapa(BING), False), (mapa(BING), None, False),
                                            (CODIFICACION_INVALIDA + mapa(BING), mapa(BING), False),
                                            (None, mapa(BING), True)):
            with self.subTest(anterior=anterior, actual=actual, historial=historial):
                self.publica(mapa(GOOGLE), anterior, ["bing.html"], [], [],
                             bing_actual=actual, habia_bing=historial, resultado=1)

    def publica(self, google_previo, bing_previo, cambiados, ficheros_vivos, urls_enviadas,
                google_actual=mapa(GOOGLE), bing_actual=mapa(BING, BING), habia_bing=False, resultado=0):
        with tempfile.TemporaryDirectory() as carpeta, contextlib.chdir(carpeta):
            Path("sitemap.xml").write_text(google_actual, encoding="utf-8")
            if bing_actual is not None:
                Path("sitemap-bing.xml").write_text(bing_actual, encoding="utf-8")
            Path("bing.html").write_text("Bing", encoding="utf-8")
            Path("f" * 32 + ".txt").touch()

            def git(*args, binario=False):
                if args[0] == "diff":
                    return "\0".join(cambiados) + "\0"
                if args[0] == "ls-tree":
                    existe = args[-1] == "sitemap.xml" or (bing_previo is not None if args[1] == "previo"
                                                           else bing_actual is not None)
                    return "100644 blob abcd" if existe else ""
                if args[0] == "log":
                    return "alta-anterior" if habia_bing else ""
                if args == ("show", "previo:sitemap.xml"):
                    return google_previo.encode()
                if args == ("show", "previo:sitemap-bing.xml"):
                    return bing_previo.encode()
                if args[0] == "show" and binario:
                    return Path(args[1].split(":", 1)[1]).read_bytes()
                return ""

            def huella(url):
                return hashlib.sha256(Path(publicacion.fichero_de(url)).read_bytes()).hexdigest()

            with mock.patch.object(sys, "argv", ["publicacion.py", "--antes", "previo"]), \
                 mock.patch.dict(os.environ, clear=True), mock.patch.object(publicacion, "git", side_effect=git), \
                 mock.patch.object(publicacion, "huella_viva", side_effect=huella) as viva, \
                 mock.patch.object(publicacion.urllib.request, "urlopen") as abre:
                abre.return_value.__enter__.return_value.status = 200
                self.assertEqual(publicacion.main(), resultado)
            self.assertEqual(viva.call_args_list, [mock.call(indexa.BASE + fichero) for fichero in ficheros_vivos])
            if urls_enviadas:
                abre.assert_called_once()
                self.assertEqual(json.loads(abre.call_args.args[0].data)["urlList"], urls_enviadas)
            else:
                abre.assert_not_called()


if __name__ == "__main__":
    unittest.main()
