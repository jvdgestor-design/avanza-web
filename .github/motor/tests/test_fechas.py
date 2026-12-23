"""Fechas reales y canal de novedades: cada prueba falla si un retoque de aspecto vuelve a mover la fecha, o si deja de
moverla un cambio de texto, de enlaces, de datos estructurados o de cabecera. Sin red.
python3 -B -m unittest discover -s .github/motor/tests -p "test_fechas.py"
"""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fechas
import novedades
import publicacion
import vigia

BASE = "https://grupoavanzaconsultores.es/"
A = "{http://www.w3.org/2005/Atom}"
CUERPO = "La declaración se presenta entre el 1 de abril y el 31 de diciembre del año siguiente, una por propietario."
OTRO = "Quien alquila la vivienda declara el alquiler una vez al año, entre el 1 y el 20 de enero, con sus gastos."


def pagina(cuerpo=CUERPO, titulo="Modelo 210 & no residentes | Grupo Avanza", estilo="", firma="1 de octubre de 2026",
           boton="Pedir presupuesto", robots="index, follow", lengua="es", descripcion="Qué se presenta y cuándo.",
           datos='{"@type": "WebPage", "name": "Modelo 210", "dateModified": "2026-10-01"}', pie="Pie"):
    return (f'<!doctype html><html lang="{lengua}"><head><title>{titulo}</title>\n<meta name="description" '
            f'content="{descripcion}">\n<meta name="robots" content="{robots}"><link rel="canonical" href="{BASE}a.html">'
            f'<script type="application/ld+json">{datos}</script></head><body><header>Menú</header><main{estilo}><nav>Inicio / Guías</nav><h1>Modelo 210</h1>'
            f'<p class="firma">Asesor responsable · Actualizado el {firma}</p>{cuerpo}'
            f'<a class="btn oro" href="contacto.html">{boton}</a></main><footer>{pie}</footer></body></html>')


def mapa(*ficheros):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"  <url><loc>{BASE}{f}</loc><lastmod>2026-01-01</lastmod></url>\n" for f in ficheros)
            + "</urlset>\n")


class Repo(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = t.name
        self.git("init", "-q", "-b", "main")

    def git(self, *a, fecha="2026-10-01T10:00:00+02:00", autor=None):
        env = dict(os.environ, GIT_AUTHOR_DATE=autor or fecha, GIT_COMMITTER_DATE=fecha)
        return subprocess.run(["git", "-C", self.dir, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True,
                              capture_output=True, env=env, text=True).stdout.strip()

    def guarda(self, fecha, **ficheros):
        for nombre, texto in ficheros.items():
            nombre = nombre.replace("__", ".")
            if texto is None:
                os.remove(os.path.join(self.dir, nombre))
            else:
                Path(self.dir, nombre).write_text(texto, encoding="utf-8")
        self.git("add", "-A", fecha=fecha)
        self.git("commit", "-qm", "x", fecha=fecha)

    def dia(self, fichero="a.html"):
        return fechas.momentos(self.dir)[fichero][:10]


class FechaReal(Repo):
    def test_un_retoque_de_aspecto_no_mueve_la_fecha(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina())
        self.guarda("2026-12-23T10:00:00+01:00", a__html=pagina(
            estilo=' class="aire"', firma="23 de diciembre de 2026", boton="Pedir presupuesto por correo", pie="Pie nuevo",
            datos='{"dateModified": "2026-12-23", "name": "Modelo 210", "@type": "WebPage"}'))
        self.assertEqual(self.dia(), "2026-10-01")

    def test_un_cambio_de_contenido_si(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina())
        self.guarda("2026-11-05T10:00:00+01:00", a__html=pagina(CUERPO + OTRO))
        self.guarda("2026-12-23T10:00:00+01:00", a__html=pagina(CUERPO + OTRO, estilo=' class="aire"'))
        self.assertEqual(self.dia(), "2026-11-05")

    def test_una_cifra_un_enlace_o_un_dato_estructurado_tambien_cuentan(self):
        base = 'La cuota es de 120 € al año. <a href="guia-a.html">Ver la guía</a>'
        self.guarda("2026-10-01T10:00:00+02:00", **{f"{n}__html": pagina(base) for n in "abcd"})
        self.guarda("2026-12-23T10:00:00+01:00", a__html=pagina(base.replace("120", "180")),
                    b__html=pagina(base.replace("guia-a", "guia-b")),
                    c__html=pagina(base, datos='{"@type": "WebPage", "name": "Otro nombre", "dateModified": "2026-10-01"}'),
                    d__html=pagina(base, titulo="Otro título"))
        self.assertEqual([self.dia(f"{n}.html") for n in "abcd"], ["2026-12-23"] * 4)

    def test_el_signo_y_a_quien_corresponde_cada_importe_cuentan(self):
        pares = {"signo": ("<p>Le devuelven 120 euros.</p>", "<p>Le devuelven -120 euros.</p>"),
                 "frase": ("<p>El residente paga 120 euros y el no residente, 180 euros.</p>",
                           "<p>El residente paga 180 euros y el no residente, 120 euros.</p>"),
                 "filas": ("<table><tr><td>Quien vive en España</td><td>120 € al año por casa</td></tr>"
                           "<tr><td>Quien vive en otro país</td><td>180 € al año por casa</td></tr></table>",
                           "<table><tr><td>Quien vive en España</td><td>180 € al año por casa</td></tr>"
                           "<tr><td>Quien vive en otro país</td><td>120 € al año por casa</td></tr></table>"),
                 "recuadros": ("<div><div>Residente</div><div>120 €</div></div><div><div>No residente</div><div>180 €</div></div>",
                               "<div><div>Residente</div><div>180 €</div></div><div><div>No residente</div><div>120 €</div></div>"),
                 "apartados": ("<h2>Residente</h2><p>120 euros al mes</p><h2>No residente</h2><p>180 euros al mes</p>",
                               "<h2>Residente</h2><p>180 euros al mes</p><h2>No residente</h2><p>120 euros al mes</p>"),
                 "listas": ("<h2>Residente</h2><ul><li>Plazo: 20 de abril</li></ul><h2>No residente</h2><ul><li>Plazo: 20 de enero</li></ul>",
                            "<h2>Residente</h2><ul><li>Plazo: 20 de enero</li></ul><h2>No residente</h2><ul><li>Plazo: 20 de abril</li></ul>"),
                 "enlaces": ('<p><a href="a.html">Residente</a> y <a href="b.html">no residente</a></p>',
                             '<p><a href="b.html">Residente</a> y <a href="a.html">no residente</a></p>')}
        self.guarda("2026-10-01T10:00:00+02:00", **{f"{n}__html": pagina(a) for n, (a, _) in pares.items()})
        self.guarda("2026-12-23T10:00:00+01:00", **{f"{n}__html": pagina(b) for n, (_, b) in pares.items()})
        self.assertEqual({n: self.dia(f"{n}.html") for n in pares}, {n: "2026-12-23" for n in pares})
        for n, (a, b) in pares.items():
            self.assertTrue(fechas.hay_cambio(pagina(a), pagina(b)), n)

    def test_el_orden_de_los_apartados_cuenta_y_las_etiquetas_y_los_espacios_no(self):
        uno = "<h2>Plazos</h2><p>Hasta el 20 de abril.</p><div><div>Residente</div><div>120 €</div></div>"
        dos = "<h2>Quién paga</h2><p>El dueño.</p><table><tr><td>Residente</td><td>19 %</td></tr></table>"
        a = pagina(uno + dos)
        self.assertTrue(fechas.hay_cambio(a, pagina(dos + uno)))
        self.assertFalse(fechas.hay_cambio(a, a.replace("Hasta el 20 de abril.", 'Hasta el\n   <span class="junto">20 de&nbsp;abril</span>.')))
        self.assertFalse(fechas.hay_cambio(a, a.replace("<h2>Plazos</h2>", '<h3 class="t">Plazos</h3>')))
        self.assertFalse(fechas.hay_cambio(a, a.replace("<div><div>Residente</div>", '<div class="ficha"><div class="dato">Residente</div>')))

    def test_la_fecha_es_la_de_entrada_no_la_del_autor(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina())
        Path(self.dir, "a.html").write_text(pagina(OTRO), encoding="utf-8")
        self.git("commit", "-qam", "x", fecha="2026-11-05T10:00:00+01:00", autor="2026-10-09T10:00:00+02:00")
        self.assertEqual(self.dia(), "2026-11-05")

    def test_la_fusion_cuenta_con_su_dia_y_el_dia_es_el_de_madrid(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina())
        self.git("checkout", "-qb", "rama")
        self.guarda("2026-10-20T10:00:00+02:00", a__html=pagina(OTRO))
        self.git("checkout", "-q", "main")
        self.guarda("2026-10-25T10:00:00+01:00", b__html=pagina())
        self.git("merge", "-q", "--no-ff", "rama", "-m", "fusión", fecha="2026-10-30T23:30:00+00:00")   # 31, 0:30 en Madrid
        self.assertEqual(self.dia(), "2026-10-31")
        self.assertEqual(self.dia("b.html"), "2026-10-25")

    def test_pagina_borrada_y_vuelta_a_crear(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina(), b__html=pagina())
        self.guarda("2026-10-05T10:00:00+02:00", a__html=None)
        self.assertNotIn("a.html", fechas.momentos(self.dir))
        self.guarda("2026-11-10T10:00:00+01:00", a__html=pagina())
        self.assertEqual(self.dia(), "2026-11-10")

    def test_sin_main_lleva_la_del_ultimo_commit(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html="<p>uno</p>")
        self.guarda("2026-10-09T10:00:00+02:00", a__html="<p>dos</p>")
        self.assertEqual(self.dia(), "2026-10-09")

    def test_el_mapa_lleva_la_fecha_real_y_la_vigilancia_avisa_si_no(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina(), b__html=pagina(), sitemap__xml=mapa("a.html", "b.html"),
                    llms__txt=f"{BASE}a.html {BASE}b.html")
        self.guarda("2026-12-23T10:00:00+01:00", a__html=pagina(estilo=' class="aire"'), b__html=pagina(OTRO))
        cola = mock.Mock()
        vigia.pieza_sitemap(cola, self.dir)
        self.assertIn("2 URL con lastmod distinto", cola.aviso.call_args.args[1])
        self.assertTrue(vigia.reescribe_sitemap(self.dir))
        xml = Path(self.dir, "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("a.html</loc><lastmod>2026-10-01<", xml)
        self.assertIn("b.html</loc><lastmod>2026-12-23<", xml)
        cola = mock.Mock()
        vigia.pieza_sitemap(cola, self.dir)
        cola.aviso.assert_not_called()


class Aviso(unittest.TestCase):
    def test_se_avisa_por_lo_que_cuenta_y_no_por_aspecto(self):
        a = pagina('La cuota es de 120 €. <a href="guia-a.html">Ver</a>')
        self.assertFalse(fechas.hay_cambio(a, pagina('La cuota es de 120 €. <a href="guia-a.html" class="x">Ver</a>',
                                                     estilo=' class="aire"', firma="hoy", boton="Otro botón", pie="Otro pie")))
        self.assertTrue(fechas.hay_cambio(a, a.replace("120", "180")))
        self.assertTrue(fechas.hay_cambio(a, a.replace("guia-a", "guia-b")))
        self.assertTrue(fechas.hay_cambio(a, a.replace('"name": "Modelo 210"', '"name": "Modelo 720"')))
        self.assertFalse(fechas.hay_cambio(a, a.replace('"dateModified": "2026-10-01"', '"dateModified": "2026-12-23"')))
        a = pagina()
        self.assertTrue(fechas.hay_cambio(a, pagina(OTRO)))
        self.assertTrue(fechas.hay_cambio(a, pagina(titulo="Otro título")))
        self.assertTrue(fechas.hay_cambio(a, pagina(descripcion="Otra descripción.")))
        self.assertTrue(fechas.hay_cambio(a, pagina(robots="noindex")))
        self.assertTrue(fechas.hay_cambio(a, a.replace('rel="canonical" href="' + BASE + "a.html", 'rel="canonical" href="' + BASE + "b.html")))


class Canal(Repo):
    def prepara(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina(), c__html=pagina("Seite", lengua="de", titulo="Steuer <EU>"),
                    fuera__html=pagina(), sitemap__xml=mapa("a.html", "b.html", "c.html"), b__html=pagina())
        self.guarda("2026-11-01T10:00:00+01:00", b__html=pagina(OTRO))

    def test_solo_paginas_del_mapa_de_la_mas_nueva_a_la_mas_vieja(self):
        self.prepara()
        self.assertTrue(novedades.escribe(self.dir))
        arbol = ET.parse(os.path.join(self.dir, "novedades.xml")).getroot()
        entradas = [(e.findtext(A + "id"), e.findtext(A + "updated")) for e in arbol.findall(A + "entry")]
        self.assertEqual(entradas[0], (BASE + "b.html", "2026-11-01T10:00:00+01:00"))
        self.assertEqual({u for u, _ in entradas}, {BASE + "a.html", BASE + "b.html", BASE + "c.html"})
        self.assertEqual(arbol.findtext(A + "updated"), "2026-11-01T10:00:00+01:00")
        de = next(e for e in arbol.findall(A + "entry") if e.findtext(A + "id").endswith("c.html"))
        self.assertEqual((de.get("{http://www.w3.org/XML/1998/namespace}lang"), de.findtext(A + "title")), ("de", "Steuer <EU>"))
        a = next(e for e in arbol.findall(A + "entry") if e.findtext(A + "id").endswith("a.html"))
        self.assertEqual(a.findtext(A + "title"), "Modelo 210 & no residentes")       # sin el nombre del despacho

    def test_si_nada_cambia_el_canal_es_el_mismo_y_el_tope_se_respeta(self):
        self.prepara()
        self.assertTrue(novedades.escribe(self.dir))
        self.assertFalse(novedades.escribe(self.dir))
        self.guarda("2026-12-23T10:00:00+01:00", a__html=pagina(estilo=' class="aire"'))
        self.assertFalse(novedades.escribe(self.dir))
        self.assertEqual(novedades.canal(self.dir, 2).count("<entry"), 2)

    def test_la_hora_repetida_del_cambio_de_octubre_no_desordena(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina(), b__html=pagina(), sitemap__xml=mapa("a.html", "b.html"))
        self.guarda("2026-10-25T00:45:00+00:00", a__html=pagina(OTRO))          # 2:45, hora de verano
        self.guarda("2026-10-25T01:15:00+00:00", b__html=pagina(OTRO))          # 2:15, ya hora de invierno: media hora después
        arbol = ET.fromstring(novedades.canal(self.dir).encode("utf-8"))
        self.assertEqual([e.findtext(A + "id") for e in arbol.findall(A + "entry")], [BASE + "b.html", BASE + "a.html"])
        self.assertEqual(arbol.findtext(A + "updated"), "2026-10-25T02:15:00+01:00")

    def test_una_pagina_sin_titulo_se_dice_y_no_se_escribe_nada(self):
        self.prepara()
        self.guarda("2026-12-01T10:00:00+01:00", a__html=pagina(OTRO, titulo=""))
        with self.assertRaisesRegex(ValueError, "a.html"):
            novedades.escribe(self.dir)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "novedades.xml")))


class Publicacion(Repo):
    def publica(self, *argumentos, **entorno):
        """Pasa publicacion.py en el repositorio de prueba. Devuelve lo pedido por la red, lo mirado en vivo y lo dicho."""
        Path(self.dir, "0" * 32 + ".txt").write_text("0" * 32, encoding="utf-8")
        pedidas, vistas = [], []

        class R(io.BytesIO):
            status = 200

        def abre(req, timeout=None):
            pedidas.append((req.full_url, req.data))
            return R(b"")

        def huella(u):
            vistas.append(u[len(BASE):])
            return publicacion.hashlib.sha256(Path(self.dir, publicacion.fichero_de(u)).read_bytes()).hexdigest()
        aqui = os.getcwd()
        os.chdir(self.dir)
        self.addCleanup(os.chdir, aqui)
        with mock.patch.object(publicacion, "huella_viva", side_effect=huella), \
             mock.patch.object(publicacion.urllib.request, "urlopen", side_effect=abre), \
             mock.patch.object(sys, "argv", ["publicacion.py", *argumentos]), \
             mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "", "GITHUB_SHA": "", **entorno}), \
             contextlib.redirect_stdout(io.StringIO()) as salida:
            self.assertEqual(publicacion.main(), 0)
        envio = [json.loads(d)["urlList"] for u, d in pedidas if "indexnow" in u]
        return [u[len(BASE):] for x in envio for u in x], [d for u, d in pedidas if u == novedades.HUB], vistas, salida.getvalue()

    def test_indexnow_solo_recibe_lo_que_cambia_de_verdad_y_la_huella_se_mira_en_todo(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina(), b__html=pagina("Son 120 €"), c__html=pagina(),
                    sitemap__xml=mapa("a.html", "b.html", "c.html"))
        antes = self.git("rev-parse", "HEAD")
        self.guarda("2026-12-23T10:00:00+01:00", a__html=pagina(estilo=' class="aire"'), b__html=pagina("Son 180 €"),
                    d__html=pagina(), sitemap__xml=mapa("a.html", "b.html", "c.html", "d.html"), novedades__xml="<feed/>")
        avisadas, hub, vistas, dicho = self.publica("--antes", antes)
        self.assertEqual(avisadas, ["b.html", "d.html"])
        self.assertEqual(hub, [b"hub.mode=publish&hub.url=https%3A%2F%2Fgrupoavanzaconsultores.es%2Fnovedades.xml"])
        self.assertEqual(set(vistas), {"a.html", "b.html", "d.html", "sitemap.xml", "novedades.xml"})
        self.assertIn("Solo cambian de aspecto, sin aviso a los buscadores (1): a.html", dicho)

    def test_a_mano_sin_antes_no_se_pierden_las_paginas_por_el_commit_del_mapa(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina(), sitemap__xml=mapa("a.html"))
        self.guarda("2026-12-23T10:00:00+01:00", a__html=pagina(OTRO))
        lanzado = self.git("rev-parse", "HEAD")                                 # la versión que arranca el flujo
        self.guarda("2026-12-23T10:01:00+01:00", novedades__xml="<feed/>")      # el commit que hace el propio flujo
        self.assertEqual(self.publica(GITHUB_SHA=lanzado)[0], ["a.html"])

    def test_el_flujo_salta_tambien_si_solo_cambia_el_canal(self):
        flujo = Path(__file__).resolve().parents[2] / "workflows" / "publicacion.yml"
        rutas = flujo.read_text(encoding="utf-8").split("paths:")[1].split("workflow_dispatch:")[0]
        for f in ("**.html", "sitemap.xml", "sitemap-bing.xml", "novedades.xml", "llms.txt", "robots.txt"):
            self.assertIn(f'- "{f}"', rutas)

    def test_si_el_concentrador_no_contesta_no_es_un_fallo(self):
        for error, dicho in ((urllib.error.URLError("sin red"), "URLError"), (TimeoutError(), "TimeoutError")):
            with mock.patch.object(publicacion.urllib.request, "urlopen", side_effect=error):
                self.assertEqual(publicacion.avisa_hub(), dicho)


if __name__ == "__main__":
    unittest.main()
