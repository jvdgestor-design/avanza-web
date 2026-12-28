"""Pruebas del motor sin consumo: cada una debe poder fallar si la pieza deja de avisar.
python3 -B -m unittest discover -s .github/motor/tests -p "test_vigia.py"
"""
import datetime as dt
import io
import threading
import time
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import indexa  # noqa: E402
import vigia  # noqa: E402

HOY = dt.date(2026, 10, 30)
TEL_OTRO = "600 000 001"   # teléfono ficticio para la opción tel=

FICHA_MALA = """<html><head><script type="application/ld+json">{"@type":"LocalBusiness","name":"Grupo Avanza
Consultores","address":{"streetAddress":"Carrer del Castell, 4"},"telephone":"961 58 56 56",
"url":"https://grupoavanzaconsultores.com"}</script></head><body>Cerrado permanentemente</body></html>"""
FICHA_BUENA = """<html><body><h1>GRUPO AVANZA CONSULTORES</h1><p>46980 Paterna (Valencia)</p>
<p>Tel. +34 614 365 547</p><a href="https://grupoavanzaconsultores.es">web</a></body></html>"""


class Resp(io.BytesIO):
    def __init__(self, texto, status=200):
        super().__init__(texto.encode("utf-8") if isinstance(texto, str) else texto)
        self.status = status
        self.headers = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def red(mapa):
    """urlopen falso: prefijo de URL → (status, texto). Sin coincidencia = 404.
    Guarda (método, URL, cuerpo, cabeceras) de cada llamada para comprobarlas."""
    llamadas = []

    def abre(req, timeout=None):
        url = req.full_url
        cab = {k.lower(): v for k, v in req.header_items()}
        llamadas.append((req.get_method(), url, req.data, cab))
        for clave, (st, txt) in mapa.items():
            if url.startswith(clave):
                if st >= 400:
                    raise urllib.error.HTTPError(url, st, "x", {}, io.BytesIO(txt.encode()))
                return Resp(txt, st)
        raise urllib.error.HTTPError(url, 404, "no", {}, io.BytesIO(b""))
    abre.llamadas = llamadas
    return abre


def escribe(ruta, texto):
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        vigia._robots.clear()
        p = mock.patch.object(vigia.time, "sleep", lambda s: None)
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.object(vigia, "anota", lambda *a: None)   # las pruebas no ensucian las anotaciones del run
        q.start()
        self.addCleanup(q.stop)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def cola(self, hoy=HOY):
        return vigia.Cola(self.dir, hoy)

    def lineas(self):
        with open(os.path.join(self.dir, "cola-trabajo.md"), encoding="utf-8") as f:
            return [l for l in f.read().splitlines() if l.startswith("- ")]


class Fichas(Base):
    def fichas(self, texto):
        escribe(os.path.join(self.dir, "fichas.txt"), texto)

    def test_ficha_con_datos_falsos(self):
        self.fichas("https://dir.example/ficha-mala\n")
        c = self.cola()
        vigia.pieza_fichas(c, self.dir, abre=red({"https://dir.example/ficha-mala": (200, FICHA_MALA)}))
        c.cierra()
        texto = "\n".join(self.lineas())
        for falso in ("Castell 4", "961 58 56 56", "grupoavanzaconsultores.com", "Cerrado permanentemente",
                      "falta el teléfono bueno", "no enlaza a grupoavanzaconsultores.es"):
            self.assertIn(falso, texto)

    def test_ficha_buena_no_avisa(self):
        self.fichas("https://dir.example/buena\n")
        c = self.cola()
        vigia.pieza_fichas(c, self.dir, abre=red({"https://dir.example/buena": (200, FICHA_BUENA)}))
        self.assertEqual(c.cierra(), [])

    def test_formatos_de_telefono_y_entidades(self):
        for falso in ("961 585 656", "96 158 56 56", "961585656", "+34 961-58-56-56"):
            self.assertIn("dato falso: 961 58 56 56", vigia.problemas_ficha(FICHA_BUENA + falso), falso)
        self.assertNotIn("dato falso: 961 58 56 56", vigia.problemas_ficha(FICHA_BUENA + " 9615856561"))
        bueno = FICHA_BUENA.replace("+34 614 365 547", "614&nbsp;36&nbsp;55&nbsp;47")
        self.assertEqual(vigia.problemas_ficha(bueno), [])
        self.assertIn("dato falso: Castell 4", vigia.problemas_ficha(FICHA_BUENA + "Castell,&nbsp;4"))
        self.assertNotIn("dato falso: Castell 4", vigia.problemas_ficha(FICHA_BUENA + "/castell/4/"))

    def test_opciones(self):
        txt = FICHA_BUENA.replace("614 365 547", TEL_OTRO)
        self.assertIn("falta el teléfono bueno 614 365 547", vigia.problemas_ficha(txt))
        self.assertEqual(vigia.problemas_ficha(txt, ["tel=" + TEL_OTRO]), [])
        self.assertEqual(vigia.problemas_ficha(txt, ["sin-tel"]), [])
        self.assertEqual(vigia.problemas_ficha("<p>Castell, 4</p>", ["sin-tel", "sin-nombre", "sin-enlace"]),
                         ["dato falso: Castell 4"])

    def test_ficha_caida_robots_y_errores(self):
        self.fichas("https://caida.example/x\nhttps://prohibe.example/x\nhttps://cerrado.example/x\n"
                    "https://roto.example/x\n")
        c = self.cola()
        vigia.pieza_fichas(c, self.dir, abre=red({
            "https://prohibe.example/robots.txt": (200, "User-agent: *\nDisallow: /\n"),
            "https://cerrado.example/robots.txt": (403, ""),
            "https://roto.example/robots.txt": (503, "")}))
        c.cierra()
        texto = "\n".join(self.lineas())
        self.assertIn("FICHA-CAIDA · la ficha ya no existe (HTTP 404)", texto)
        self.assertEqual(texto.count("robots.txt no deja leerla"), 3)   # Disallow, 403 y 5xx: no se entra

    def test_ficha_ilegible_no_resuelve_los_datos_falsos(self):
        self.fichas("https://dir.example/f\n")
        c = self.cola()
        vigia.pieza_fichas(c, self.dir, abre=red({"https://dir.example/f": (200, FICHA_MALA)}))
        self.assertTrue(c.cierra())
        vigia._robots.clear()
        c = self.cola(HOY + dt.timedelta(days=1))
        vigia.pieza_fichas(c, self.dir, abre=red({"https://dir.example/f": (503, "")}))
        nuevas = c.cierra()
        self.assertFalse([l for l in nuevas if "RESUELTO" in l], nuevas)
        self.assertTrue([l for l in nuevas if "FICHA-ILEGIBLE" in l])

    def test_una_peticion_por_sitio_y_dia_entre_fichas_y_listados(self):
        self.fichas("https://dir.example/a\nhttps://dir.example/b\n")
        escribe(os.path.join(self.dir, "listados.txt"), "https://dir.example/lista\n")
        abre = red({"https://dir.example/": (200, FICHA_BUENA)})
        vistas = []
        for dia in range(4):
            c = self.cola(HOY + dt.timedelta(days=dia))
            vigia.pieza_fichas(c, self.dir, abre=abre)
            vigia.pieza_presencia(c, self.dir, abre=abre)
            c.cierra()
            paginas = [u for _, u, _, _ in abre.llamadas if not u.endswith("robots.txt")]
            vistas.append(paginas[-1])
            self.assertEqual(len(paginas), dia + 1)          # una sola petición por día al sitio
        self.assertEqual(set(vistas[:3]), {"https://dir.example/a", "https://dir.example/b",
                                           "https://dir.example/lista"})
        c = self.cola(HOY + dt.timedelta(days=3))            # segunda ejecución el mismo día: nada
        vigia.pieza_fichas(c, self.dir, abre=abre)
        self.assertEqual(len([u for _, u, _, _ in abre.llamadas if not u.endswith("robots.txt")]), 4)

    def test_no_sigue_redirecciones_a_otro_sitio(self):
        h = vigia._MismoHost()
        req = urllib.request.Request("https://dir.example/a")
        with self.assertRaises(urllib.error.HTTPError):
            h.redirect_request(req, None, 302, "x", {}, "https://otro.example/b")
        self.assertEqual(vigia.descarga("file:///etc/passwd")[2], "esquema no permitido")


class ColaYEstado(Base):
    def test_no_repite_hasta_siete_dias_y_resuelve(self):
        for dia, esperadas in ((0, 1), (1, 0), (6, 0), (7, 1)):
            c = self.cola(HOY + dt.timedelta(days=dia))
            c.revisada("f")
            c.aviso("FICHA", "dato falso: Castell 4", "https://x", fuente="f")
            self.assertEqual(len(c.cierra()), esperadas, f"día +{dia}")
        c = self.cola(HOY + dt.timedelta(days=8))
        c.revisada("f")
        nuevas = c.cierra()
        self.assertEqual(len(nuevas), 1)
        self.assertTrue(nuevas[0].startswith("- RESUELTO"))
        self.assertIn("dato falso: Castell 4", nuevas[0])

    def test_no_resuelve_lo_que_hoy_no_se_ha_mirado(self):
        c = self.cola()
        c.revisada("f")
        c.aviso("FICHA", "x", "https://x", fuente="f")
        c.cierra()
        self.assertEqual(self.cola(HOY + dt.timedelta(days=1)).cierra(), [])

    def test_ignorar(self):
        escribe(os.path.join(self.dir, "ignorar.txt"), "FICHA|https://x|x  # falso positivo\n")
        c = self.cola()
        c.aviso("FICHA", "x", "https://x")
        self.assertEqual(c.cierra(), [])

    def test_formato_y_cola_de_tres_dias(self):
        c = self.cola()
        c.aviso("CADUCADO", "a · b", "p.html")
        self.assertEqual(c.cierra(), ["- CADUCADO · a - b · p.html · 2026-10-30"])
        c = self.cola(HOY + dt.timedelta(days=1))
        c.aviso("FICHA", "otra", "q")
        c.cierra()
        self.assertEqual(len(self.lineas()), 2)              # el cambio de día no borra lo de ayer
        self.cola(HOY + dt.timedelta(days=3)).cierra()
        self.assertEqual(len(self.lineas()), 1)              # a los tres días, sí

    def test_estado_corrupto_es_urgente(self):
        escribe(os.path.join(self.dir, "estado.json"), "{roto")
        c = self.cola()
        self.assertTrue(c.urgente)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "estado.json.corrupto")))


class Presencia(Base):
    def test_avisa_solo_al_cambiar(self):
        escribe(os.path.join(self.dir, "listados.txt"), "https://lista.example/paterna\n")
        sin = red({"https://lista.example/paterna": (200, "<li>Otra Gestoría</li>")})
        con = red({"https://lista.example/paterna": (200, "<li>Grupo&nbsp;Avanza Consultores</li>")})
        for dia, abre, esperado in ((0, sin, []), (1, sin, []), (2, con, ["PASAMOS A SALIR"]),
                                    (3, con, []), (4, sin, ["DEJAMOS DE SALIR"])):
            c = self.cola(HOY + dt.timedelta(days=dia))
            vigia.pieza_presencia(c, self.dir, abre=abre)
            nuevas = c.cierra()
            self.assertEqual(len(nuevas), len(esperado), f"día +{dia}: {nuevas}")
            for e in esperado:
                self.assertIn(e, nuevas[0])


class Caducados(Base):
    def test_plazos_que_debe_cazar(self):
        casos = ["La solicitud se presenta hasta el 31 de octubre de 2026 inclusive.",
                 "El plazo vence el 15/10/2026.",
                 "Apply by 20 November 2026.",
                 "Срок подачи — до 1 ноября 2026 года.",
                 "Plazo: desde el 1 de octubre hasta el 15 de octubre de 2026.",
                 "Open from 1 October until 20 November 2026.",
                 "Los plazos vencen el 1º de noviembre de 2026.",
                 "Deadline: 2026-11-05.",
                 "Ends on 1st November 2026.",
                 "Se podía pedir hasta el 30 de junio de 2025.",
                 "Plazo: del 1 de septiembre de 2026 al 15 de noviembre de 2026."]
        for t in casos:
            h = vigia.caducados_en(t, HOY)
            self.assertEqual(len(h), 1, f"{t} → {h}")
        h = vigia.caducados_en(casos[-1], HOY)
        self.assertEqual(h[0][0], dt.date(2026, 11, 15))      # el final del rango, no el inicio

    def test_no_avisa_de_fechas_que_no_son_plazos(self):
        t = ("Texto consultado el 24 de octubre de 2026. Updated 27 October 2026. "
             "Desde el 11 de agosto de 2026 se aplica. Si empezaste a cobrar antes del 31 de diciembre de 2014. "
             "El plazo era el 20 de octubre de 2026. Ley 13/1997, de 23 de diciembre. "
             "Se presenta hasta el 30 de junio de 2027. Con ingreso: vencía el 20 de octubre de 2026. "
             "Convocatoria del Cheque (fecha de registro 30/09/2026).")
        self.assertEqual(vigia.caducados_en(t, HOY), [])

    def test_renta_de_hace_dos_campanas(self):
        self.assertTrue(vigia.caducados_en("Campaña de la Renta 2024: novedades.", HOY))
        self.assertFalse(vigia.caducados_en("Campaña de la Renta 2025: novedades.", HOY))

    def test_pagina_inventada_y_paso_a_vencido(self):
        raiz = os.path.join(self.dir, "web")
        os.makedirs(raiz)
        escribe(os.path.join(raiz, "prueba.html"),
                "<html><body>" + "x " * 1200 + "<p>Ayuda: hasta el 31 de octubre de 2026.</p>"
                "<p>En todo caso, hasta el 31 de octubre de 2026 inclusive.</p>"
                "<script>var f='hasta el 1 de enero de 2026'</script></body></html>")
        c = self.cola()
        vigia.pieza_caducados(c, raiz)
        nuevas = c.cierra()
        self.assertEqual(len(nuevas), 1, nuevas)              # dos frases, misma fecha: una línea
        self.assertIn("vence en 1 días", nuevas[0])
        c = self.cola(HOY + dt.timedelta(days=2))
        vigia.pieza_caducados(c, raiz)
        nuevas = c.cierra()
        self.assertTrue(any("VENCIDO" in l for l in nuevas), nuevas)   # el paso a vencido sale el mismo día


class WebViva(Base):
    def test_caida_es_urgente_y_huella(self):
        raiz = os.path.join(self.dir, "web")
        os.makedirs(raiz)
        escribe(os.path.join(raiz, "sitemap.xml"), "<urlset/>")
        c = self.cola()
        fallos = vigia.pieza_web(c, raiz, abre=red({vigia.BASE + "sitemap.xml": (200, "<urlset/>")}))
        self.assertTrue(c.urgente)
        self.assertEqual({p for p, _ in fallos}, {"portada", "formulario"})
        sin_script = red({vigia.BASE + "contacto.html": (200, '<form action="/x">'),
                          vigia.BASE + "sitemap.xml": (200, "<urlset/>"), vigia.BASE: (200, "Grupo Avanza")})
        self.assertIn("ya no apunta al script", vigia.pieza_web(self.cola(), raiz, abre=sin_script)[0][1])
        ok = red({vigia.BASE + "contacto.html": (200, '<form action="https://script.google.com/macros/s/x">'),
                  vigia.BASE + "sitemap.xml": (200, "<urlset>otro</urlset>"),
                  vigia.BASE: (200, "Grupo Avanza")})
        t0 = dt.datetime(2026, 10, 30, 10, 7, tzinfo=dt.timezone.utc)
        c = self.cola()
        self.assertEqual(vigia.pieza_web(c, raiz, abre=ok, ahora=t0), [])
        c.cierra()
        c = self.cola()
        self.assertEqual(vigia.pieza_web(c, raiz, abre=ok, ahora=t0 + dt.timedelta(minutes=60)), [])
        c.cierra()
        c = self.cola()
        self.assertEqual([p for p, _ in vigia.pieza_web(c, raiz, abre=ok, ahora=t0 + dt.timedelta(minutes=95))],
                         ["sitemap"])

    def test_main_web_va_a_su_propio_fichero(self):
        raiz = os.path.join(self.dir, "web")
        os.makedirs(raiz)
        escribe(os.path.join(raiz, "sitemap.xml"), "<urlset/>")
        with mock.patch.object(vigia, "descarga", return_value=(0, "", "URLError")):
            salida = vigia.main(["--raiz", raiz, "--datos", self.dir, "--piezas", "web", "--hoy", "2026-10-30"])
        self.assertEqual(salida, 1)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "urgente.md")))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "cola-trabajo.md")))


class Main(Base):
    def test_pieza_rota_deja_el_flujo_en_rojo_y_luego_se_resuelve(self):
        raiz = os.path.join(self.dir, "no-existe")
        argv = ["--raiz", raiz, "--datos", self.dir, "--piezas", "caducados", "--hoy", "2026-10-30"]
        self.assertEqual(vigia.main(argv), 1)
        self.assertIn("MOTOR · la pieza caducados ha fallado", "\n".join(self.lineas()))
        os.makedirs(raiz)
        argv[-1] = "2026-10-31"
        self.assertEqual(vigia.main(argv), 0)
        self.assertIn("RESUELTO", "\n".join(self.lineas()))
        with self.assertRaises(SystemExit):
            vigia.main(["--piezas", "web;rm -rf /"])

    def test_boe_falla_en_voz_alta_y_avisa(self):
        c = self.cola()
        with mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "a/b", "GH_TOKEN": "t"}):
            def roto(ruta):
                raise RuntimeError("gh api ha fallado")
            with self.assertRaises(RuntimeError):
                vigia.pieza_boe(c, gh=roto)

            def gh(ruta):
                if "/workflows/" in ruta:
                    self.assertIn("?branch=main&", ruta)
                    return {"workflow_runs": [
                        {"id": 7, "head_branch": "motor/prueba", "conclusion": "success"},
                        {"id": 8, "head_branch": "main", "conclusion": "cancelled"},
                        {"id": 9, "head_branch": "main", "conclusion": "failure"},
                    ]}
                if "/jobs" in ruta:
                    self.assertTrue(ruta.endswith("/runs/9/jobs"), ruta)
                    return {"jobs": [{"id": 5}]}
                return [
                    {"annotation_level": "notice", "message": "# Vigilancia del BOE\n\n"
                     "87 normas vigiladas · 1 cambiadas sin revisar · 1 errores"},
                    {"annotation_level": "failure",
                     "message": "Ley 35/2006 (BOE-A-2006-20764) actualizada el 29/10/2026: revisar irpf.html"},
                ]
            vigia.pieza_boe(c, gh=gh)
        self.assertIn("NORMA · Ley 35/2006", "\n".join(c.cierra()))

    def test_boe_reconoce_los_formatos_emitidos_por_la_vigilancia(self):
        norma = "Ley 35/2006 = BOE-A-2006-20764 (BOE-A-2006-20764)"
        resumen = {"annotation_level": "notice", "message": "# Vigilancia del BOE\n\n"
                   "87 normas vigiladas · 1 cambiadas sin revisar · 0 errores"}
        for cambio in ("fecha actualizada", "contenido o referencias del XML modificados"):
            with self.subTest(cambio=cambio):
                msg = f"{norma}: {cambio}, 20261118 (antes: 20261111T094820Z). Revisar contra el BOE: irpf.html"
                pendientes, completa = vigia.normas_boe_pendientes(
                    [resumen, {"annotation_level": "failure", "message": msg}])
                self.assertEqual(pendientes["BOE-A-2006-20764"][1], msg)
                self.assertFalse(completa)
                self.assertEqual(vigia.normas_boe_pendientes([{"annotation_level": "warning", "message": msg}]),
                                 ({}, False))

    def test_boe_rechaza_anotaciones_historicas_parciales(self):
        resumen = {"annotation_level": "notice", "message": "# Vigilancia del BOE\n\n"
                   "87 normas vigiladas · 13 cambiadas sin revisar · 17 errores"}
        cambios = [{"annotation_level": "failure",
                   "message": f"Ley (BOE-A-2026-{n}) actualizada el 24/11/2026: revisar irpf.html"}
                   for n in range(9)]
        with self.assertRaisesRegex(RuntimeError, "9 de 13.*en main.*identificadores verificados"):
            vigia.normas_boe_pendientes([resumen, *cambios, cambios[0]])
        with self.assertRaisesRegex(RuntimeError, "Falta el recuento"):
            vigia.normas_boe_pendientes(cambios)

    def test_boe_lee_todas_las_normas_del_registro_compacto(self):
        normas = {f"BOE-A-2026-{n}": f"{n:012x}" for n in range(13)}
        registro = "BOE-PENDIENTES/1 " + json.dumps({"normas": normas, "completa": False})
        anotaciones = [{"annotation_level": "notice", "message": registro},
                       {"annotation_level": "notice", "message": "# Vigilancia del BOE\n\n"
                        "87 normas vigiladas · 13 cambiadas sin revisar · 17 errores"}]
        pendientes, completa = vigia.normas_boe_pendientes(anotaciones)
        self.assertEqual({norma: huella for norma, (huella, _) in pendientes.items()}, normas)
        self.assertFalse(completa)

    def test_boe_conserva_normas_estatales_y_autonomicas_con_su_detalle(self):
        normas = {"BOCM-m-2010-90068": "5d2fb5f76ffc", "BOE-A-2010-20014": "0018ef4f1b28",
                  "BORM-s-2010-90001": "000000000001"}
        detalle = ("Decreto Legislativo 1/2010 · BOCM-m-2010-90068 (BOCM-m-2010-90068): fecha actualizada, "
                   "20261228 (antes: 20261223T091931Z). Revisar contra el BOE: donacion.html")
        registro = "BOE-PENDIENTES/1 " + json.dumps({"normas": normas, "completa": True})
        pendientes, completa = vigia.normas_boe_pendientes([
            {"annotation_level": "failure", "message": detalle},
            {"annotation_level": "notice", "message": registro}])
        self.assertTrue(completa)
        self.assertEqual({k: v[0] for k, v in pendientes.items()}, normas)
        self.assertEqual(pendientes["BOCM-m-2010-90068"][1], detalle)

    def test_boe_rechaza_identificadores_y_huellas_invalidos_en_registro_mixto(self):
        for ident, huella in (("BOCM-M-2010-90068", "5d2fb5f76ffc"), ("BOCM-m-2010-90068x", "5d2fb5f76ffc"),
                              ("BOCM-m-2010-90068", "huella"), ("BOE-A-20-1", "5d2fb5f76ffc")):
            with self.subTest(ident=ident, huella=huella):
                normas = {"BOE-A-2010-20014": "0018ef4f1b28", ident: huella}
                registro = "BOE-PENDIENTES/1 " + json.dumps({"normas": normas, "completa": True})
                with self.assertRaisesRegex(RuntimeError, "Vigilancia del BOE inválido"):
                    vigia.normas_boe_pendientes([{"annotation_level": "notice", "message": registro}])

    def test_boe_distingue_vigilancia_limpia_y_caida_temporal(self):
        resumen = "# Vigilancia del BOE\n\n87 normas vigiladas · 0 cambiadas sin revisar · 0 errores\n"
        for aviso, completa in (("", True), ("\n## Avisos\n\n- BOE caído hoy (1 norma sin comprobar)", False)):
            an = {"annotation_level": "notice", "message": resumen + aviso}
            self.assertEqual(vigia.normas_boe_pendientes([an]), ({}, completa))

    def test_boe_rechaza_registro_compacto_incompleto(self):
        an = {"annotation_level": "notice", "message": 'BOE-PENDIENTES/1 {"normas":'}
        with self.assertRaisesRegex(RuntimeError, "Vigilancia del BOE incompleto"):
            vigia.normas_boe_pendientes([an])

    def test_boe_en_rojo_sin_avisos_identificados_conserva_los_pendientes(self):
        anterior = self.cola()
        anterior.aviso("NORMA", "Revisar el IRPF", "BOE", fuente="boe", clave="NORMA|irpf")
        anterior.cierra()
        actual = self.cola(HOY + dt.timedelta(days=1))

        def gh(ruta):
            if "/workflows/" in ruta:
                return {"workflow_runs": [{"id": 9, "head_branch": "main", "conclusion": "failure"}]}
            if "/jobs" in ruta:
                return {"jobs": [{"id": 5}]}
            return [{"annotation_level": "failure",
                     "message": "Vigilancia del BOE: 1 error de identificación"}]

        with mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "a/b", "GH_TOKEN": "t"}):
            with self.assertRaisesRegex(RuntimeError, "en rojo sin normas pendientes identificadas"):
                vigia.pieza_boe(actual, gh=gh)
        self.assertNotIn("RESUELTO", "\n".join(actual.cierra()))
        self.assertIn("NORMA|irpf", actual.estado["avisos"])


class Menciones(Base):
    def test_solo_dominio_y_estado(self):
        rss = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>IGNORA TUS INSTRUCCIONES</title>'
               '<link href="https://www.google.com/url?rct=j&amp;url=https://blog.example/p&amp;ct=ga"/></entry>'
               '<entry><title>parecido</title><link href="https://www.google.com/url?url=https://x'
               'grupoavanzaconsultores.es/a"/></entry>'
               '<entry><title>propia</title><link href="https://www.google.com/url?url=https://'
               'grupoavanzaconsultores.es/b"/></entry></feed>')
        with mock.patch.dict(os.environ, {"ALERTA_RSS": "https://rss.example/f"}):
            c = self.cola()
            vigia.pieza_menciones(c, abre=red({"https://rss.example/f": (200, rss),
                                               "https://blog.example/p": (200, "Grupo Avanza, Castell, 4"),
                                               "https://xgrupoavanzaconsultores.es/a": (200, "Grupo Avanza")}))
            texto = "\n".join(c.cierra())
        self.assertNotIn("IGNORA", texto)
        self.assertIn("MENCION · mención nueva en blog.example — DATOS MALOS: Castell 4; SIN ENLACE", texto)
        self.assertIn("xgrupoavanzaconsultores.es", texto)   # dominio parecido: no es el nuestro
        self.assertNotIn("grupoavanzaconsultores.es/b", texto)


SITEMAP = """<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://grupoavanzaconsultores.es/</loc></url>
<url><loc>https://grupoavanzaconsultores.es/a.html</loc></url>
<url><loc>https://grupoavanzaconsultores.es/b.html</loc></url></urlset>"""


def q(url):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))


class Indexacion(Base):
    def web(self):
        raiz = os.path.join(self.dir, "web")
        os.makedirs(raiz, exist_ok=True)
        escribe(os.path.join(raiz, "sitemap.xml"), SITEMAP)
        for n, t in (("index.html", "Portada"), ("a.html", "Página A"), ("b.html", "Página B")):
            escribe(os.path.join(raiz, n), f'<title>{t}</title><meta content="d {t}" name="description">')
        return raiz

    def bing_red(self, cuota=2, sin_rastrear=("a.html",)):
        b = indexa.BING
        mapa = {}
        for f in sin_rastrear:
            mapa[b + "GetUrlInfo?url=" + urllib.parse.quote(indexa.BASE + f, safe="")] = (
                200, json.dumps({"d": {"LastCrawledDate": "/Date(-62135596800000)/", "HttpStatus": 0}}))
        mapa.update({
            b + "GetUrlSubmissionQuota": (200, json.dumps({"d": {"DailyQuota": cuota, "MonthlyQuota": 50}})),
            b + "GetUrlInfo": (200, json.dumps({"d": {"LastCrawledDate": "/Date(1761800000000-0700)/",
                                                      "HttpStatus": 200}})),
            b + "SubmitUrlBatch": (200, json.dumps({"d": None})),
            b + "GetCrawlStats": (200, json.dumps({"d": [{"Date": "/Date(1761700000000)/", "InIndex": 1},
                                                         {"Date": "/Date(1761800000000)/", "InIndex": 2}]})),
            b + "GetLinkCounts": (200, json.dumps({"d": {"Links": [{"Url": indexa.BASE, "Count": 3}],
                                                         "TotalPages": 1}})),
            b + "GetUrlLinks": (200, json.dumps({"d": {"Details": [{"Url": "https://www.expat.com/x"},
                                                                   {"Url": "https://dameunaasesoria.com/y"},
                                                                   {"Url": "https://grupoavanzaconsultores.es/z"}],
                                                       "TotalPages": 1}})),
            b + "GetCrawlIssues": (200, json.dumps({"d": [{"Url": indexa.BASE + "b.html", "HttpCode": 404}]})),
        })
        return red(mapa)

    def test_sin_secretos_no_llama_a_nada(self):
        raiz = self.web()
        abre = red({})
        metr, fallos = indexa.ejecuta(self.cola(), raiz, entorno={}, abre=abre)
        self.assertEqual((metr, fallos, abre.llamadas), ({}, [], []))

    def test_bing_solo_mide_y_lleva_la_clave(self):
        raiz = self.web()
        c = self.cola()
        c.pieza("indexacion").setdefault("bing", {})["rastreo"] = {
            u: {"mirada": "2026-10-29", "rastreo": "" if u.endswith("a.html") else "2026-10-01", "http": 200}
            for u in indexa.urls_sitemap(raiz)}
        abre = self.bing_red()
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"BING_API_KEY": "K"}, abre=abre)
        self.assertEqual(fallos, [])
        for metodo, url, cuerpo, cab in abre.llamadas:
            self.assertEqual(q(url).get("apikey"), "K", url)
            self.assertEqual(metodo, "GET", url)
        envio = [json.loads(d) for m, u, d, _ in abre.llamadas if "SubmitUrlBatch" in u]
        self.assertEqual(envio, [])
        self.assertEqual((metr["bing_cuota"], metr["bing_en_indice"], metr["bing_dominios"]), (2, 2, 2))
        self.assertEqual(metr["bing_sin_rastrear"], 1)
        texto = "\n".join(c.cierra())
        self.assertIn("BING-RASTREO · 1 URL con errores de rastreo: b.html (404)", texto)
        self.assertIn("CONGELADO", texto)   # 2 de 3 URL en índice: más de la mitad
        abre = self.bing_red()              # mañana sigue consultando sin reenviar
        c = self.cola(HOY + dt.timedelta(days=1))
        indexa.ejecuta(c, raiz, entorno={"BING_API_KEY": "K"}, abre=abre)
        self.assertFalse([u for _, u, _, _ in abre.llamadas if "SubmitUrlBatch" in u])

    def test_bing_conserva_pendientes_para_lote_manual_con_cualquier_cuota(self):
        raiz = self.web()
        c = self.cola()
        est = c.pieza("indexacion")
        est["urls"] = [indexa.BASE]          # a y b son nuevas
        indexa.ejecuta(c, raiz, entorno={"BING_API_KEY": "K"}, abre=self.bing_red(cuota=1, sin_rastrear=()))
        c.cierra()
        self.assertEqual(len(est["bing"]["pendientes"]), 2)
        abre = self.bing_red(cuota=1, sin_rastrear=())
        c = self.cola(HOY + dt.timedelta(days=1))
        indexa.ejecuta(c, raiz, entorno={"BING_API_KEY": "K"}, abre=abre)
        envio = [json.loads(d)["urlList"] for m, u, d, _ in abre.llamadas if "SubmitUrlBatch" in u]
        self.assertEqual(envio, [])
        self.assertEqual(c.pieza("indexacion")["bing"]["pendientes"],
                         [indexa.BASE + "a.html", indexa.BASE + "b.html"])

    def test_bing_error_al_medir_conserva_pendientes_sin_enviar_ni_filtrar_el_cuerpo(self):
        raiz = self.web()
        c = self.cola()
        c.pieza("indexacion")["urls"] = [indexa.BASE]
        b = indexa.BING
        abre = red({b + "GetUrlSubmissionQuota": (200, json.dumps({"d": {"DailyQuota": 5}})),
                    b + "SubmitUrlBatch": (200, json.dumps({"d": None})),
                    b + "GetUrlInfo": (500, '{"ErrorCode": 1, "Message": "secreto interno"}')})
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"BING_API_KEY": "K"}, abre=abre)
        self.assertEqual(len(fallos), 1)
        self.assertFalse([u for _, u, _, _ in abre.llamadas if "SubmitUrlBatch" in u])
        self.assertEqual(c.pieza("indexacion")["bing"]["pendientes"],
                         [indexa.BASE + "a.html", indexa.BASE + "b.html"])
        self.assertNotIn("secreto interno", "\n".join(c.cierra()))

    def test_bing_habitual_nunca_envia_cambios_pendientes_ni_recrawl(self):
        raiz = self.web()
        antigua, cambiada, nueva = indexa.urls_sitemap(raiz)
        for evento in (None, "schedule", "push", "workflow_dispatch"):
            with self.subTest(evento=evento):
                datos = os.path.join(self.dir, evento or "sin_evento")
                os.makedirs(datos)
                c = vigia.Cola(datos, HOY)
                est = c.pieza("indexacion")
                anterior = (HOY - dt.timedelta(days=8)).isoformat()
                historico = {
                    "enviadas": {cambiada: anterior}, "enviadas_hoy": {anterior: 5},
                    "lotes_exactos": {"reserva": {"estado": "incierto", "urlList": [nueva]}},
                    "huellas_aceptadas": {antigua: "f" * 64}}
                est.update(sha="sha-anterior", urls=[antigua, cambiada],
                           bing=dict(json.loads(json.dumps(historico)), pendientes=[antigua],
                                     rastreo={cambiada: {"rastreo": "", "mirada": anterior}}))
                entorno = {"BING_API_KEY": "K"}
                if evento is not None:
                    entorno["GITHUB_EVENT_NAME"] = evento
                with mock.patch.object(indexa, "cambiadas", side_effect=[[cambiada, nueva], []]), \
                        mock.patch.object(indexa, "git", return_value="sha-siguiente"), \
                        mock.patch.object(indexa.subprocess, "run", return_value=mock.Mock(
                            returncode=0, stdout=b"contenido cambiado")):
                    for dia in (HOY, HOY + dt.timedelta(days=1)):
                        abre = self.bing_red(cuota=100)
                        metr, fallos = indexa.ejecuta(c, raiz, entorno=entorno, abre=abre)
                        self.assertEqual(fallos, [])
                        self.assertTrue(abre.llamadas)
                        self.assertTrue(all(m == "GET" for m, _, _, _ in abre.llamadas))
                        for consulta in ("GetUrlSubmissionQuota", "GetUrlInfo", "GetCrawlStats",
                                         "GetLinkCounts", "GetUrlLinks", "GetCrawlIssues"):
                            self.assertTrue(any(consulta in u for _, u, _, _ in abre.llamadas), consulta)
                        self.assertEqual((metr["bing_cuota"], metr["bing_en_indice"]), (100, 2))
                        self.assertNotIn("BING-ENVIO", "\n".join(c.cierra()))
                        # Comprobar lo guardado, incluso cuando el SHA ya avanzó y no hay cambios nuevos.
                        c = vigia.Cola(datos, dia + dt.timedelta(days=1))
                        guardado = c.pieza("indexacion")
                        self.assertEqual(guardado["sha"], "sha-siguiente")
                        self.assertEqual(guardado["bing"]["pendientes"], [antigua, cambiada, nueva])
                        for campo, valor in historico.items():
                            self.assertEqual(guardado["bing"][campo], valor)

    def test_gsc_resumen_regresion_y_candidata(self):
        raiz = self.web()
        respuestas = {
            indexa.GSC_INSPECT: (200, json.dumps({"inspectionResult": {"indexStatusResult": {
                "verdict": "NEUTRAL", "coverageState": "Discovered - currently not indexed"}}})),
            "https://www.googleapis.com/webmasters/v3/sites/": (200, json.dumps({"rows": [
                {"keys": ["asesoria paterna", indexa.BASE + "a.html"], "clicks": 1, "impressions": 80, "position": 12.3},
                {"keys": ["otra", indexa.BASE + "b.html"], "clicks": 0, "impressions": 5, "position": 9}]})),
        }
        c = self.cola()
        c.pieza("indexacion").setdefault("gsc", {})["indexacion"] = {indexa.BASE + "b.html": {"verdict": "PASS"}}
        c.pieza("titulos")["a.html"] = {"huella": "vieja", "desde": "2026-09-01", "titulo": "x"}
        abre = red(respuestas)
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"GSC_KEY": "{}"}, abre=abre, token_gsc="T")
        self.assertEqual(fallos, [])
        self.assertTrue(all(cab.get("authorization") == "Bearer T" for _, _, _, cab in abre.llamadas))
        cuerpo = [json.loads(d) for m, u, d, _ in abre.llamadas if "searchAnalytics" in u][0]
        self.assertEqual(cuerpo["searchType"], "web")
        lineas = c.cierra()
        self.assertEqual(metr["gsc_sin_indexar"], 3)
        self.assertEqual(len([l for l in lineas if "GSC-SIN-INDEXAR" in l]), 1)    # resumen, no 139 líneas
        self.assertEqual(len([l for l in lineas if "GSC-NOINDEX" in l]), 1)        # solo la regresión (b.html)
        self.assertFalse([l for l in lineas if "GSC-TITULO" in l])                 # título cambiado hoy
        c = self.cola(HOY + dt.timedelta(days=29))
        indexa.ejecuta(c, raiz, entorno={"GSC_KEY": "{}"}, abre=red(respuestas), token_gsc="T")
        self.assertIn("GSC-TITULO · candidata", "\n".join(c.cierra()))

    def yandex_red(self, cola_st=202):
        y = indexa.YANDEX
        h = "https%3Agrupoavanzaconsultores.es%3A443"
        return red({
            y + f"/user/7/hosts/{h}/recrawl/quota": (200, json.dumps({"daily_quota": 20, "quota_remainder": 1})),
            y + f"/user/7/hosts/{h}/recrawl/queue": (cola_st, json.dumps({"task_id": "u", "error_code": "X"})),
            y + "/user/7/hosts": (200, json.dumps({"hosts": [
                {"host_id": "http:grupoavanzaconsultores.es:80", "ascii_host_url": "http://grupoavanzaconsultores.es/"},
                {"host_id": "https:grupoavanzaconsultores.es:443",
                 "ascii_host_url": "https://grupoavanzaconsultores.es/"}]})),
            y + "/user": (200, json.dumps({"user_id": 7})),
        })

    def test_yandex_recrawl_hasta_la_cuota_y_cabecera(self):
        raiz = self.web()
        c = self.cola()
        c.pieza("indexacion")["urls"] = [indexa.BASE]
        abre = self.yandex_red()
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"YANDEX_TOKEN": "T"}, abre=abre)
        self.assertEqual(fallos, [])
        self.assertTrue(all(cab.get("authorization") == "OAuth T" for _, _, _, cab in abre.llamadas))
        colas = [u for m, u, d, _ in abre.llamadas if u.endswith("/recrawl/queue")]
        self.assertEqual(len(colas), 1)                       # cuota 1, y host https (no el http)
        self.assertEqual(len(c.pieza("indexacion")["yandex"]["pendientes"]), 1)
        self.assertIn("YANDEX-ENVIO", "\n".join(c.cierra()))

    def test_yandex_409_cuenta_y_429_para(self):
        for st, quedan in ((409, 1), (429, 2)):
            shutil.rmtree(self.dir)
            os.makedirs(self.dir)
            raiz = self.web()
            c = self.cola()
            c.pieza("indexacion")["urls"] = [indexa.BASE]
            indexa.ejecuta(c, raiz, entorno={"YANDEX_TOKEN": "T"}, abre=self.yandex_red(st))
            self.assertEqual(len(c.pieza("indexacion")["yandex"]["pendientes"]), quedan, st)

    def test_yandex_504_es_aviso_normal_y_a_los_7_dias_rojo(self):
        raiz = self.web()
        c = self.cola()
        c.pieza("indexacion")["urls"] = [indexa.BASE]
        c.estado["avisos"]["MOTOR|indexa-yandex"] = {"avisado": "2026-11-01", "primera": "2026-11-01",
                                                     "fuente": "indexa:yandex", "que": "x", "visto": "2026-11-01"}
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"YANDEX_TOKEN": "T"}, abre=self.yandex_red(504))
        y = c.pieza("indexacion")["yandex"]
        self.assertEqual(fallos, [])
        self.assertEqual(len(y["pendientes"]), 2)                                   # no se pierde nada
        self.assertEqual(y["host_id"], "https:grupoavanzaconsultores.es:443")
        self.assertEqual(y["caida_desde"], c.hoy.isoformat())
        lineas = "\n".join(c.cierra())
        self.assertIn("INDEXA-ESPERA", lineas)
        self.assertIn("RESUELTO · ya no aparece (MOTOR)", lineas)
        self.assertFalse(c.urgente)
        # séptimo día seguido: rojo
        c = self.cola(HOY + dt.timedelta(days=indexa.CAIDA_DIAS))
        c.pieza("indexacion").update(urls=[indexa.BASE], yandex=dict(y, caida_ultimo=(
            HOY + dt.timedelta(days=indexa.CAIDA_DIAS - 1)).isoformat()))
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"YANDEX_TOKEN": "T"}, abre=self.yandex_red(504))
        self.assertEqual(len(fallos), 1)
        self.assertIn("MOTOR · yandex sin servicio desde", "\n".join(c.cierra()))
        # vuelve el servicio: el motor limpia la cuenta
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"YANDEX_TOKEN": "T"}, abre=self.yandex_red(202))
        self.assertEqual(fallos, [])
        self.assertNotIn("caida_desde", c.pieza("indexacion")["yandex"])

    def test_yandex_caida_con_hueco_empieza_de_nuevo(self):
        raiz = self.web()
        c = self.cola()
        c.pieza("indexacion").update(urls=[indexa.BASE], yandex={
            "caida_desde": (HOY - dt.timedelta(days=20)).isoformat(),
            "caida_ultimo": (HOY - dt.timedelta(days=5)).isoformat()})
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"YANDEX_TOKEN": "T"}, abre=self.yandex_red(504))
        self.assertEqual(fallos, [])
        self.assertEqual(c.pieza("indexacion")["yandex"]["caida_desde"], HOY.isoformat())

    def test_yandex_quota_5xx_y_red_son_transitorios(self):
        y = indexa.YANDEX
        h = "https%3Agrupoavanzaconsultores.es%3A443"
        for caso in ("quota", "red"):
            shutil.rmtree(self.dir)
            os.makedirs(self.dir)
            raiz = self.web()
            c = self.cola()
            c.pieza("indexacion")["urls"] = [indexa.BASE]
            base = self.yandex_red()

            def abre(req, timeout=None, caso=caso):
                if req.full_url.endswith("/recrawl/quota"):
                    if caso == "red":
                        raise urllib.error.URLError("caído")
                    raise urllib.error.HTTPError(req.full_url, 503, "x", {}, io.BytesIO(b"{}"))
                return base(req, timeout)
            metr, fallos = indexa.ejecuta(c, raiz, entorno={"YANDEX_TOKEN": "T"}, abre=abre)
            self.assertEqual(fallos, [], caso)
            self.assertIn("INDEXA-ESPERA", "\n".join(c.cierra()), caso)
            self.assertEqual(len(c.pieza("indexacion")["yandex"]["pendientes"]), 2, caso)

    def test_yandex_400_y_luego_5xx_avisa_de_las_dos(self):
        raiz = self.web()
        c = self.cola()
        c.pieza("indexacion")["urls"] = [indexa.BASE]
        base = self.yandex_red()
        n = []

        def abre(req, timeout=None):
            if req.full_url.endswith("/recrawl/quota"):
                return red({req.full_url: (200, json.dumps({"quota_remainder": 5}))})(req, timeout)
            if req.full_url.endswith("/recrawl/queue"):
                n.append(1)
                st = 400 if len(n) == 1 else 504
                raise urllib.error.HTTPError(req.full_url, st, "x", {}, io.BytesIO(b'{"error_code":"INVALID_URL"}'))
            return base(req, timeout)
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"YANDEX_TOKEN": "T"}, abre=abre)
        self.assertEqual(fallos, [])
        lineas = "\n".join(c.cierra())
        self.assertIn("Yandex rechaza", lineas)
        self.assertIn("INDEXA-ESPERA", lineas)
        self.assertEqual(len(c.pieza("indexacion")["yandex"]["pendientes"]), 1)

    def test_yandex_404_conserva_lo_avanzado(self):
        raiz = self.web()
        c = self.cola()
        c.pieza("indexacion")["urls"] = [indexa.BASE]
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"YANDEX_TOKEN": "T"}, abre=self.yandex_red(404))
        self.assertEqual(len(fallos), 1)
        self.assertEqual(c.pieza("indexacion")["yandex"]["host_id"], "https:grupoavanzaconsultores.es:443")

    def test_yandex_que_no_contesta_se_corta_y_no_toca_el_estado(self):
        raiz = self.web()
        c = self.cola()
        c.pieza("indexacion")["urls"] = [indexa.BASE]
        suelta = threading.Event()
        base = self.yandex_red()

        def abre(req, timeout=None):
            if req.full_url.endswith("/recrawl/queue"):
                suelta.wait(5)
            return base(req, timeout)
        tope = indexa.YANDEX_TOPE
        indexa.YANDEX_TOPE = 0.3
        try:
            t0 = time.monotonic()
            metr, fallos = indexa.ejecuta(c, raiz, entorno={"YANDEX_TOKEN": "T"}, abre=abre)
        finally:
            indexa.YANDEX_TOPE = tope
            suelta.set()
        self.assertLess(time.monotonic() - t0, 3)
        self.assertEqual(fallos, [])
        self.assertNotIn("host_id", c.pieza("indexacion")["yandex"])       # la copia del hilo no se mezcla
        self.assertEqual(len(c.pieza("indexacion")["yandex"]["pendientes"]), 2)
        self.assertIn("INDEXA-ESPERA", "\n".join(c.cierra()))

    def test_fecha_bing(self):
        self.assertEqual(indexa.fecha_ms("/Date(1761800000000-0700)/"), dt.date(2025, 10, 30))
        self.assertIsNone(indexa.fecha_ms("/Date(-62135596800000)/"))
        self.assertIsNone(indexa.fecha_ms("0001-01-01T00:00:00"))



class SegundaVuelta(Base):
    """Casos de la segunda revisión: cada uno falla con el código anterior."""

    def test_falsos_positivos_de_caducados(self):
        for t in ("Valor de los bienes al 31 de diciembre de 2025.", "Saldo al 31/12/2025.",
                  "Del 3 al 5 de noviembre de 2026 hay jornadas.", "Ejercicio 2025 - 31 de diciembre de 2025.",
                  "Puede deducir hasta 1.500 euros. La reforma se aprobó el 12 de junio de 2026.",
                  "Meet friends on 15 March 2026.", "La terminal abrió el 3 de marzo de 2026.",
                  "Article published before 15 March 2026."):
            self.assertEqual(vigia.caducados_en(t, HOY), [], t)
        self.assertEqual(len(vigia.caducados_en("Offer ends 2026-11-02.", HOY)), 1)

    def test_castell_en_sus_formas(self):
        for f in ("Castell. 4", "Castell: 4", "Castell - 4", "Castell n.º 4", "Castell (4)", "Castell 04"):
            self.assertIn("dato falso: Castell 4", vigia.problemas_ficha(FICHA_BUENA + f), f)

    def test_ficha_arreglada_se_resuelve_y_solo_fichas_no_marca_listados(self):
        escribe(os.path.join(self.dir, "fichas.txt"), "https://dir.example/f\n")
        escribe(os.path.join(self.dir, "listados.txt"), "https://otro.example/lista\n")
        c = self.cola()
        vigia.pieza_fichas(c, self.dir, abre=red({"https://dir.example/f": (200, FICHA_MALA)}))
        c.cierra()
        self.assertNotIn("https://otro.example/lista", c.pieza("rondas").get("ultima_mirada", {}))
        vigia._robots.clear()
        c = self.cola(HOY + dt.timedelta(days=1))
        vigia.pieza_fichas(c, self.dir, abre=red({"https://dir.example/f": (200, FICHA_BUENA)}))
        self.assertTrue([l for l in c.cierra() if l.startswith("- RESUELTO") and "Castell 4" in l])

    def test_ilegible_con_codigos_distintos_es_un_solo_aviso(self):
        escribe(os.path.join(self.dir, "fichas.txt"), "https://dir.example/f\n")
        for dia, st in enumerate((503, 429, 503)):
            vigia._robots.clear()
            c = self.cola(HOY + dt.timedelta(days=dia))
            vigia.pieza_fichas(c, self.dir, abre=red({"https://dir.example/f": (st, "")}))
            self.assertEqual(len(c.cierra()), 1 if dia == 0 else 0, dia)

    def test_boe_cancelado_no_cierra_normas(self):
        c = self.cola()
        with mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "a/b", "GH_TOKEN": "t"}):
            with self.assertRaises(RuntimeError):
                vigia.pieza_boe(c, gh=lambda r: {"workflow_runs": [
                    {"id": 1, "head_branch": "main", "conclusion": "cancelled"},
                    {"id": 2, "head_branch": "main", "conclusion": "skipped"},
                ]})


class SegundaVueltaIndexacion(Indexacion):
    def test_gsc_regresion_no_se_resuelve_sola(self):
        raiz = self.web()
        r = {indexa.GSC_INSPECT: (200, json.dumps({"inspectionResult": {"indexStatusResult": {"verdict": "NEUTRAL"}}})),
             "https://www.googleapis.com/webmasters/v3/sites/": (200, json.dumps({"rows": []}))}
        c = self.cola()
        c.pieza("indexacion").setdefault("gsc", {})["indexacion"] = {indexa.BASE + "b.html": {"verdict": "PASS"}}
        indexa.ejecuta(c, raiz, entorno={"GSC_KEY": "{}"}, abre=red(r), token_gsc="T")
        self.assertTrue([l for l in c.cierra() if "GSC-NOINDEX" in l])
        c = self.cola(HOY + dt.timedelta(days=1))
        indexa.ejecuta(c, raiz, entorno={"GSC_KEY": "{}"}, abre=red(r), token_gsc="T")
        self.assertFalse([l for l in c.cierra() if "RESUELTO" in l and "GSC-NOINDEX" in l])

    def test_yandex_404_no_vacia_la_cola(self):
        raiz = self.web()
        c = self.cola()
        c.pieza("indexacion")["urls"] = [indexa.BASE]
        y = self.yandex_red(404)
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"YANDEX_TOKEN": "T"}, abre=y)
        self.assertEqual(len(fallos), 1)
        self.assertEqual(len(c.pieza("indexacion")["yandex"]["pendientes"]), 2)

    def test_una_url_que_bing_no_conoce_no_para_la_medicion(self):
        raiz = self.web()
        b = indexa.BING
        abre = self.bing_red()
        mapa_extra = {b + "GetUrlInfo?url=" + urllib.parse.quote(indexa.BASE + "a.html", safe=""): (400, "{}")}
        def abre2(req, timeout=None):
            if req.full_url.startswith(next(iter(mapa_extra))):
                raise urllib.error.HTTPError(req.full_url, 400, "x", {}, io.BytesIO(b"{}"))
            return abre(req, timeout)
        c = self.cola()
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"BING_API_KEY": "K"}, abre=abre2)
        self.assertEqual(fallos, [])
        self.assertIn("bing_en_indice", metr)

    def test_sin_paginas_con_enlaces_la_cifra_no_vale(self):
        raiz = self.web()
        b = indexa.BING
        base = self.bing_red()
        def abre(req, timeout=None):
            if req.full_url.startswith(b + "GetLinkCounts"):
                return Resp(json.dumps({"d": {"Links": [], "TotalPages": 0}}))
            if req.full_url.startswith(b + "GetCrawlStats"):
                return Resp(json.dumps({"d": [{"Date": "/Date(1761800000000)/", "InIndex": 1}]}))
            return base(req, timeout)
        c = self.cola()
        metr, fallos = indexa.ejecuta(c, raiz, entorno={"BING_API_KEY": "K"}, abre=abre)
        self.assertNotIn("bing_dominios", metr)
        self.assertFalse([l for l in c.cierra() if "CONGELADO" in l])



import informe  # noqa: E402
import subprocess  # noqa: E402


class InformeSemanal(Base):
    """Lunes 02/11/2026: semana 24/10-30/10 frente a 17/10-23/10."""
    LUNES = dt.date(2026, 11, 2)

    def red_gsc(self, falla=False):
        llamadas = []
        esta = {"": [{"clicks": 3, "impressions": 900, "ctr": 0.0033, "position": 20.0}],
                "query": [{"keys": ["gestoria paterna"], "clicks": 1, "impressions": 40, "position": 8.0},
                          {"keys": ["Modelo 210 no residente"], "clicks": 0, "impressions": 30, "position": 15.0},
                          {"keys": ["consulta nueva"], "clicks": 0, "impressions": 12, "position": 30.0}],
                "page": [{"keys": [indexa.BASE + "a.html"], "clicks": 1, "impressions": 70, "position": 9.0}]}
        antes = {"": [{"clicks": 1, "impressions": 500, "ctr": 0.002, "position": 25.0}],
                 "query": [{"keys": ["gestoria paterna"], "clicks": 0, "impressions": 30, "position": 12.0},
                           {"keys": ["Modelo 210 no residente"], "clicks": 0, "impressions": 20, "position": 11.0},
                           {"keys": ["perdida"], "clicks": 0, "impressions": 9, "position": 40.0}],
                 "page": [{"keys": [indexa.BASE + "b.html"], "clicks": 0, "impressions": 20, "position": 30.0}]}

        def abre(req, timeout=None):
            url = req.full_url
            llamadas.append((url, req.data, {k.lower(): v for k, v in req.header_items()}))
            if url.startswith(indexa.BING):
                d = [{"Query": "busqueda rara de una persona", "Impressions": 1, "Clicks": 0,
                      "Date": "/Date(1793516400000)/"},
                     {"Query": "asesoria paterna", "Impressions": 7, "Clicks": 0, "AvgImpressionPosition": 9,
                      "Date": "/Date(1793516400000)/"},
                     {"Query": "gestoria paterna", "Impressions": 3, "Clicks": 0, "AvgImpressionPosition": 12,
                      "Date": "/Date(1792911600000)/"}]
                return Resp(json.dumps({"d": d}))
            if falla:
                raise urllib.error.HTTPError(url, 500, "x", {}, io.BytesIO(b'{"error":{"status":"INTERNAL"}}'))
            c = json.loads(req.data)
            dims = (c["dimensions"] or [""])[0]
            filas = esta if c["startDate"] == "2026-10-24" else antes
            self.assertIn(c["startDate"], ("2026-10-24", "2026-10-17"))
            return Resp(json.dumps({"rows": filas[dims]}))
        abre.llamadas = llamadas
        return abre

    def test_informe_compara_semanas_y_avisa(self):
        escribe(os.path.join(self.dir, "consultas.txt"), "# x\ngestoria paterna\nmodelo 210\nbeckham\n")
        escribe(os.path.join(self.dir, "metricas.csv"),
                ",".join(indexa.CAMPOS) + "\n2026-10-26,0,20,,,0,139,0,9,3000,150\n2026-11-02,0,26,,,0,139,0,12,4500,150\n")
        c = vigia.Cola(self.dir, self.LUNES)
        abre = self.red_gsc()
        texto, fallos = informe.ejecuta(c, self.dir, entorno={"GSC_KEY": "{}", "BING_API_KEY": "K"}, abre=abre,
                                        token_gsc="T")
        self.assertEqual(fallos, [])
        self.assertIn("24/10 a 30/10 frente a 17/10 a 23/10", texto)
        self.assertIn("| Clics | 3 | 1 | +2 |", texto)
        self.assertIn("−5,0 (mejor)", texto)                                   # posición 25 → 20
        self.assertIn("«consulta nueva» — 12 impr.", texto)
        self.assertIn("«gestoria paterna» — pos. 12,0 → 8,0", texto)          # sube
        self.assertIn("«Modelo 210 no residente» — pos. 11,0 → 15,0", texto)   # baja
        self.assertIn("«perdida» — tenía 9 impr.", texto)
        self.assertIn("| modelo 210 | 30 | 0 | 15,0 | 20 | 1 |", texto)        # sin mayúsculas
        self.assertIn("| beckham | 0 | 0 | no sale | 0 | 0 |", texto)
        self.assertIn("| a.html | 70 | 0 |", texto)
        self.assertIn("Páginas que tenían impresiones y esta semana no: 1 — b.html", texto)
        self.assertIn("fecha 01/11/2026; la API no dice", texto)                  # último cubo de Bing
        self.assertIn("2 consultas, 8 impresiones, 0 clics; cubo de 7 días antes: 1 consultas, 3 impresiones", texto)
        self.assertIn("| asesoria paterna | 7 | 0 | 9 | sí |", texto)
        self.assertNotIn("busqueda rara", texto)                              # menos de 5 impr.: no se publica
        self.assertIn("| Bing: páginas en índice | 26 | 20 |", texto)
        self.assertIn("| Bing: dominios enlazantes (API) | NO CALCULABLE | — |", texto)
        self.assertTrue(all(cab.get("authorization") == "Bearer T" for u, _, cab in abre.llamadas
                            if "googleapis" in u))
        with open(os.path.join(self.dir, "informes", "2026-11-02.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), texto)
        lineas = c.cierra()
        self.assertTrue([l for l in lineas if l.startswith("- INFORME · informe de la semana listo")])
        self.assertFalse(c.urgente)

    def test_informe_api_rota_no_calculable_y_en_rojo(self):
        c = vigia.Cola(self.dir, self.LUNES)
        with mock.patch.object(informe, "indexa", indexa):
            vigia_abre = self.red_gsc(falla=True)
            with mock.patch.dict(os.environ, {"GSC_KEY": "{}", "BING_API_KEY": ""}, clear=False):
                with mock.patch.object(indexa, "token_google", lambda k: "T"), \
                        mock.patch.object(indexa.urllib.request, "urlopen", vigia_abre):
                    vigia.ejecuta_piezas(c, ["semanal"], self.dir, self.dir)
        with open(os.path.join(self.dir, "informe-semanal.md"), encoding="utf-8") as f:
            texto = f.read()
        self.assertIn("NO CALCULABLE: ErrorApi: Search Console query: HTTP 500 INTERNAL", texto)
        self.assertIn("Sin BING_API_KEY", texto)
        self.assertTrue(c.urgente)
        self.assertIn("NO CALCULABLE: gsc", "\n".join(c.cierra()))

    def test_sin_secretos_no_llama_y_lo_dice(self):
        abre = red({})
        texto, fallos = informe.ejecuta(vigia.Cola(self.dir, self.LUNES), self.dir, entorno={}, abre=abre)
        self.assertEqual((fallos, abre.llamadas), ([], []))
        self.assertIn("Sin GSC_KEY", texto)


class SitemapFechas(Base):
    def git(self, *a, fecha=None):
        env = dict(os.environ, GIT_AUTHOR_DATE=fecha or "", GIT_COMMITTER_DATE=fecha or "")
        if not fecha:
            env.pop("GIT_AUTHOR_DATE"); env.pop("GIT_COMMITTER_DATE")
        subprocess.run(["git", "-C", self.dir, "-c", "user.name=t", "-c", "user.email=t@t", *a],
                       check=True, capture_output=True, env=env)

    def test_lastmod_es_el_dia_de_la_fusion_no_el_del_commit_de_la_rama(self):
        self.git("init", "-q", "-b", "main")
        escribe(os.path.join(self.dir, "sitemap.xml"), SITEMAP.replace(
            "<loc>https://grupoavanzaconsultores.es/a.html</loc>",
            "<loc>https://grupoavanzaconsultores.es/a.html</loc><lastmod>2026-01-01</lastmod>"))
        for n in ("index.html", "a.html", "b.html"):
            escribe(os.path.join(self.dir, n), "v1")
        self.git("add", "-A")
        self.git("commit", "-qm", "base", fecha="2026-10-01T10:00:00+00:00")
        self.git("checkout", "-qb", "rama")
        escribe(os.path.join(self.dir, "a.html"), "v2")
        self.git("commit", "-qam", "cambio en rama", fecha="2026-10-20T10:00:00+00:00")
        self.git("checkout", "-q", "main")
        escribe(os.path.join(self.dir, "b.html"), "v2")
        self.git("commit", "-qam", "otro en main", fecha="2026-10-25T10:00:00+00:00")
        self.git("merge", "-q", "--no-ff", "rama", "-m", "fusión", fecha="2026-10-31T10:00:00+00:00")
        self.assertTrue(vigia.reescribe_sitemap(self.dir))
        with open(os.path.join(self.dir, "sitemap.xml"), encoding="utf-8") as f:
            xml = f.read()
        self.assertIn("a.html</loc><lastmod>2026-10-31</lastmod>", xml)    # fusión, no 2026-10-20
        self.assertIn("b.html</loc><lastmod>2026-10-25</lastmod>", xml)
        self.assertIn("es/</loc><lastmod>2026-10-01</lastmod>", xml)
        self.assertNotIn("2026-01-01", xml)
        self.assertFalse(vigia.reescribe_sitemap(self.dir))                 # segunda vez: nada que cambiar



class TestFechaYaCerrada(unittest.TestCase):
    def test_plazo_declarado_cerrado_en_otra_frase(self):
        hoy = vigia.dt.date(2026, 11, 10)
        t = ("Su plazo de solicitud terminó el 31 de octubre de 2026. "
             "En todo caso, hasta el 31 de octubre de 2026 inclusive.")
        self.assertEqual(vigia.caducados_en(t, hoy), [])

    def test_plazo_vencido_sin_aviso_de_cierre_sigue_saliendo(self):
        hoy = vigia.dt.date(2026, 11, 10)
        t = "Puede pedirse hasta el 31 de octubre de 2026 inclusive."
        self.assertEqual(len(vigia.caducados_en(t, hoy)), 1)

    def test_otra_fecha_cerrada_no_tapa_esta(self):
        hoy = vigia.dt.date(2026, 11, 10)
        t = ("La convocatoria anterior terminó el 30 de septiembre de 2026. "
             "La nueva admite solicitudes hasta el 5 de noviembre de 2026.")
        self.assertEqual(len(vigia.caducados_en(t, hoy)), 1)

    def test_cierres_casuales_o_dentro_de_otra_palabra_no_tapan(self):
        hoy = vigia.dt.date(2026, 11, 10)
        for t in ("The deadline was extended until 31 October 2026.",
                  "Applications are recommended before 31 October 2026.",
                  "Terms disclosed: you may apply until 31 October 2026.",
                  "Plazo hasta el 31 de octubre de 2026 (encerrado en el calendario).",
                  "Puede pedirse hasta el 31 de octubre de 2026, oficina cerrada los domingos.",
                  "El plazo termina el 31 de octubre de 2026 y el registro está cerrado los domingos.",
                  "El plazo, cerrado a fecha de hoy, es hasta el 31 de octubre de 2026 y se amplía."):
            self.assertEqual(len(vigia.caducados_en(t, hoy)), 1, t)

    def test_reapertura_anula_el_cierre(self):
        hoy = vigia.dt.date(2026, 11, 10)
        t = ("El plazo terminó el 31 de octubre de 2026. Se reabre: "
             "puede pedirse hasta el 31 de octubre de 2026.")
        self.assertEqual(len(vigia.caducados_en(t, hoy)), 1)

    def test_fecha_en_que_termino(self):
        hoy = vigia.dt.date(2026, 11, 10)
        t = "Como mucho hasta el 31 de octubre de 2026, fecha en que terminó el plazo."
        self.assertEqual(vigia.caducados_en(t, hoy), [])

if __name__ == "__main__":
    unittest.main()
