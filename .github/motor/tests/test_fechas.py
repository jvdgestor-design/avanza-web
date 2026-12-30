"""Fechas reales del mapa: cada prueba falla si un retoque de aspecto vuelve a mover la fecha, o si deja de
moverla un cambio de texto, de enlaces, de datos estructurados o de cabecera. Sin red.
python3 -B -m unittest discover -s .github/motor/tests -p "test_fechas.py"
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fechas
import vigia

BASE = "https://grupoavanzaconsultores.es/"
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


def cambia(antes, despues):
    return fechas.rastro(antes) != fechas.rastro(despues)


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
            self.assertTrue(cambia(pagina(a), pagina(b)), n)

    def test_el_orden_de_los_apartados_cuenta_y_las_etiquetas_y_los_espacios_no(self):
        uno = "<h2>Plazos</h2><p>Hasta el 20 de abril.</p><div><div>Residente</div><div>120 €</div></div>"
        dos = "<h2>Quién paga</h2><p>El dueño.</p><table><tr><td>Residente</td><td>19 %</td></tr></table>"
        a = pagina(uno + dos)
        self.assertTrue(cambia(a, pagina(dos + uno)))
        self.assertFalse(cambia(a, a.replace("Hasta el 20 de abril.", 'Hasta el\n   <span class="junto">20 de&nbsp;abril</span>.')))
        self.assertFalse(cambia(a, a.replace("<h2>Plazos</h2>", '<h3 class="t">Plazos</h3>')))
        self.assertFalse(cambia(a, a.replace("<div><div>Residente</div>", '<div class="ficha"><div class="dato">Residente</div>')))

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

    def test_el_mapa_de_bing_tambien_lleva_la_fecha_real(self):
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina(), c__html=pagina(), sitemap__xml=mapa("a.html"),
                    llms__txt=f"{BASE}a.html", **{"sitemap-bing__xml": mapa("c.html")})
        self.guarda("2026-12-23T10:00:00+01:00", c__html=pagina(OTRO))
        cola = mock.Mock()
        vigia.pieza_sitemap(cola, self.dir)
        avisos = [x.args[1] for x in cola.aviso.call_args_list]
        self.assertEqual(len(avisos), 1)                       # las de Bing no tienen que estar en llms.txt para no avisar
        self.assertIn("c.html", avisos[0])
        self.assertTrue(vigia.reescribe_sitemap(self.dir))
        self.assertIn("a.html</loc><lastmod>2026-10-01<", Path(self.dir, "sitemap.xml").read_text(encoding="utf-8"))
        self.assertIn("c.html</loc><lastmod>2026-12-23<", Path(self.dir, "sitemap-bing.xml").read_text(encoding="utf-8"))
        self.assertFalse(vigia.reescribe_sitemap(self.dir))
        Path(self.dir, "sitemap-bing.xml").unlink()
        self.assertFalse(vigia.reescribe_sitemap(self.dir))    # sin el de Bing sigue como antes

    def test_con_el_mapa_de_bing_danado_el_principal_sigue_y_el_otro_no_se_toca(self):
        bueno = mapa("c.html").encode("utf-8")
        danos = {"sin cerrar": bueno[:-20], "bytes que no son UTF-8": bueno.replace(b"</urlset>", b"<!-- \xff\xfe --></urlset>"),
                 "codificacion desconocida": bueno.replace(b'"UTF-8"', b'"no-existe"'), "vacio": b""}
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina(), c__html=pagina(), sitemap__xml=mapa("a.html"),
                    llms__txt=f"{BASE}a.html")
        for que, crudo in danos.items():
            with self.subTest(que):
                Path(self.dir, "sitemap.xml").write_text(mapa("a.html"), encoding="utf-8")
                Path(self.dir, "sitemap-bing.xml").write_bytes(crudo)
                cola = mock.Mock()
                vigia.pieza_sitemap(cola, self.dir)
                self.assertIn("a.html", cola.aviso.call_args.args[1])
                self.assertTrue(vigia.reescribe_sitemap(self.dir))
                self.assertIn("a.html</loc><lastmod>2026-10-01<", Path(self.dir, "sitemap.xml").read_text(encoding="utf-8"))
                self.assertEqual(Path(self.dir, "sitemap-bing.xml").read_bytes(), crudo)

    def test_una_direccion_sin_loc_no_tumba_nada_y_la_que_no_lleva_fecha_avisa(self):
        raro = mapa("c.html").replace("</urlset>", "  <url><lastmod>2026-01-01</lastmod></url>\n</urlset>")
        self.guarda("2026-10-01T10:00:00+02:00", a__html=pagina(), c__html=pagina(), llms__txt=f"{BASE}a.html",
                    sitemap__xml=mapa("a.html").replace("2026-01-01", "2026-10-01"),
                    **{"sitemap-bing__xml": raro.replace("</loc><lastmod>2026-01-01</lastmod>", "</loc>")})
        cola = mock.Mock()
        vigia.pieza_sitemap(cola, self.dir)
        self.assertIn("c.html (sin fecha→2026-10-01)", cola.aviso.call_args.args[1])
        self.assertTrue(vigia.reescribe_sitemap(self.dir))
        xml = Path(self.dir, "sitemap-bing.xml").read_text(encoding="utf-8")
        self.assertIn("c.html</loc><lastmod>2026-10-01<", xml)
        self.assertIn("<url><lastmod>2026-01-01</lastmod></url>", xml)
        cola = mock.Mock()
        vigia.pieza_sitemap(cola, self.dir)
        cola.aviso.assert_not_called()

    def test_la_subida_lleva_solo_los_mapas_que_cambian(self):
        orden = [x.strip() for x in Path(vigia.__file__).parents[1].joinpath("workflows", "publicacion.yml").read_text(encoding="utf-8").splitlines()
                 if "git commit" in x]
        self.assertEqual(len(orden), 1)
        for con_bing in (True, False):
            with self.subTest(con_bing=con_bing):
                mapas = {"sitemap-bing__xml": mapa("c.html")} if con_bing else {}
                self.guarda("2026-10-01T10:00:00+02:00", sitemap__xml=mapa("a.html"), otro__txt="uno", **mapas)
                for f in ("sitemap.xml", *(["sitemap-bing.xml"] if con_bing else [])):
                    r = Path(self.dir, f)
                    r.write_text(r.read_text(encoding="utf-8").replace("2026-01-01", "2026-10-01"), encoding="utf-8")
                Path(self.dir, "otro.txt").write_text("dos", encoding="utf-8")
                self.git("add", "otro.txt")
                entorno = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
                subprocess.run(["bash", "-e", "-o", "pipefail", "-c", orden[0]], cwd=self.dir, check=True, env=entorno, capture_output=True)
                subidos = set(self.git("show", "--name-only", "--format=", "HEAD").split())
                self.assertEqual(subidos, {"sitemap.xml", "sitemap-bing.xml"} if con_bing else {"sitemap.xml"})
                self.git("reset", "-q", "--hard")
                if con_bing:
                    self.guarda("2026-10-02T10:00:00+02:00", **{"sitemap-bing__xml": None})


class Rastro(unittest.TestCase):

    def test_enlaces_del_contenido_dentro_de_nav_y_migas(self):
        menu = '<nav aria-label="Servicios"><a href="renta.html">La Renta</a></nav>'
        migas = '<nav aria-label="Inicio" class="otra crumbs"><a href="index.html">Inicio</a></nav>'
        a = pagina(migas + menu)
        self.assertTrue(cambia(a, pagina(migas)))
        self.assertTrue(cambia(a, a.replace("renta.html", "otra.html")))
        self.assertTrue(cambia(a, a.replace("La Renta", "Renta")))
        self.assertFalse(cambia(a, a.replace("index.html", "otro.html")))
        self.assertFalse(cambia(a, a.replace("Servicios", "Enlaces").replace("<nav ", '<nav style="color:red" ')))
        self.assertFalse(cambia(a, a.replace("Menú", menu)))

    def test_cuenta_el_contenido_los_enlaces_los_datos_y_la_cabecera_y_no_el_aspecto(self):
        a = pagina('La cuota es de 120 €. <a href="guia-a.html">Ver</a>')
        self.assertFalse(cambia(a, pagina('La cuota es de 120 €. <a href="guia-a.html" class="x">Ver</a>',
                                                     estilo=' class="aire"', firma="hoy", boton="Otro botón", pie="Otro pie")))
        self.assertTrue(cambia(a, a.replace("120", "180")))
        self.assertTrue(cambia(a, a.replace("guia-a", "guia-b")))
        self.assertTrue(cambia(a, a.replace('"name": "Modelo 210"', '"name": "Modelo 720"')))
        self.assertFalse(cambia(a, a.replace('"dateModified": "2026-10-01"', '"dateModified": "2026-12-23"')))
        a = pagina()
        self.assertTrue(cambia(a, pagina(OTRO)))
        self.assertTrue(cambia(a, pagina(titulo="Otro título")))
        self.assertTrue(cambia(a, pagina(descripcion="Otra descripción.")))
        self.assertTrue(cambia(a, pagina(robots="noindex")))
        self.assertTrue(cambia(a, a.replace('rel="canonical" href="' + BASE + "a.html", 'rel="canonical" href="' + BASE + "b.html")))


if __name__ == "__main__":
    unittest.main()
