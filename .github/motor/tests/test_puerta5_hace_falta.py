"""Pruebas de cuándo se salta la puerta 5: solo en un borrador sin sello y sin petición abierta.
python3 -B -m unittest discover -s .github/motor/tests -p "test_puerta5_hace_falta.py"
"""
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, ".."))
import fusion  # noqa: E402
import puerta5_hace_falta as p5  # noqa: E402
import repaso_sello  # noqa: E402

PADRE = "b" * 40
H = "a" * 64
FLUJO = os.path.join(AQUI, "..", "..", "workflows", "revision.yml")
BORRADOR = "417: borrador de la página de nóminas\n\nCo-Authored-By: Claude\n"


def sello(revisado, huella=H):
    return (f"Título\n\nRedactor: Opus\n{revisado}\nRepaso: página · 0 reparos · revisor ChatGPT · limpio\n"
            f"Dictamen: SÍ · REPASO 2026-12-24_AVANZA-WEB_pagina_REPASO.md · 0 NO · huella {huella} · revisor ChatGPT\n")


FORMATOS = [f"Revisado: {PADRE}", f"Revisado : {PADRE}", f"Revisado:\t{PADRE}", f"Revisado:{PADRE}",
            f"  REVISADO\t:  {PADRE}"]


def corre(mensaje, abiertas):
    def f(*orden):
        return mensaje if orden[0] == "git" else abiertas
    return f


class Decision(unittest.TestCase):
    def test_solo_el_borrador_confirmado_se_salta(self):
        self.assertFalse(p5.hace_falta(BORRADOR, 0)[0])
        for mensaje, abiertas in [(BORRADOR, 1), (BORRADOR, 2), (BORRADOR, None), (None, 0), (None, None),
                                  (sello(FORMATOS[0]), 0), (sello(FORMATOS[0]), None)]:
            with self.subTest(abiertas=abiertas, mensaje=mensaje):
                self.assertTrue(p5.hace_falta(mensaje, abiertas)[0])

    def test_todo_sello_que_admite_fusion_se_comprueba_con_huella_buena_y_mala(self):
        for linea in FORMATOS:
            for huella, vale in [(H, True), ("c" * 64, False)]:
                with self.subTest(linea=linea, vale=vale):
                    m = sello(linea, huella)
                    self.assertTrue(fusion.evaluar_mensaje(m, PADRE)[0])
                    self.assertTrue(p5.hace_falta(m, 0)[0])
                    self.assertEqual(repaso_sello.evaluar_dictamen(m, H)[0], vale)

    def test_un_sello_a_medias_tambien_se_comprueba(self):
        for m in ["Sello\n\nRedactor: Opus\n", "Sello\n\ndictamen : NO\n"]:
            self.assertTrue(p5.hace_falta(m, 0)[0])

    def test_nombrar_el_repaso_en_el_titulo_no_es_un_sello(self):
        self.assertFalse(p5.hace_falta("417: reparos de la primera revisión\n\nLo revisado: nada\n", 0)[0])


class Peticiones(unittest.TestCase):
    def test_pregunta_por_las_abiertas_de_esa_rama_sin_limitar_la_base(self):
        ordenes = []

        def f(*orden):
            ordenes.append(orden)
            return "1\n"
        self.assertEqual(p5.peticiones_abiertas("a/b", "claude/388-x", f), 1)
        self.assertIn("head=a:claude/388-x", ordenes[0])
        self.assertIn("state=open", ordenes[0])
        self.assertFalse([x for x in ordenes[0] if x.startswith("base=")])

    def test_sin_respuesta_clara_no_se_sabe(self):
        for salida in [None, "", "null", "{}", "-1", "0 1", "error"]:
            with self.subTest(salida=salida):
                self.assertIsNone(p5.peticiones_abiertas("a/b", "x", lambda *o: salida))
        for repo, rama in [(None, "x"), ("", "x"), ("a", "x"), ("a/b", ""), ("a/b", None)]:
            self.assertIsNone(p5.peticiones_abiertas(repo, rama, lambda *o: "0"))

    def test_un_programa_que_falla_da_none(self):
        self.assertIsNone(p5.ejecuta(sys.executable, "-c", "print(0); raise SystemExit(1)"))
        self.assertIsNone(p5.ejecuta("programa-que-no-existe-388"))


class Salida(unittest.TestCase):
    def salida(self, mensaje, abiertas):
        with tempfile.TemporaryDirectory() as d:
            destino = os.path.join(d, "salida")
            with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": destino, "GITHUB_REPOSITORY": "a/b",
                                              "GITHUB_REF_NAME": "claude/x"}), mock.patch("builtins.print"):
                p5.main(corre(mensaje, abiertas))
            with open(destino, encoding="utf-8") as f:
                return f.read()

    def test_peticion_con_conflictos_y_subida_sin_sello(self):
        # GitHub no lanza «pull_request» mientras hay conflictos: tiene que cubrirlo la subida.
        self.assertEqual(self.salida(BORRADOR, "1"), "comprobar=si\n")

    def test_borrador_sin_peticion_y_api_caida(self):
        self.assertEqual(self.salida(BORRADOR, "0"), "comprobar=no\n")
        self.assertEqual(self.salida(BORRADOR, None), "comprobar=si\n")


class Flujo(unittest.TestCase):
    """Sin PyYAML, que no está en los flujos: se mira el texto."""

    def setUp(self):
        with open(FLUJO, encoding="utf-8") as f:
            self.lineas = [l.rstrip() for l in f if l.strip() and not l.lstrip().startswith("#")]
        self.texto = "\n".join(self.lineas)

    def test_las_dos_condiciones(self):
        self.assertEqual([l for l in self.lineas if re.match(r"^    if:", l)],
                         ["    if: github.event_name == 'push'",
                          "    if: ${{ !cancelled() && needs.mira.outputs.comprobar != 'no' }}"])
        self.assertIn("\n    needs: mira\n", self.texto)

    def test_cuando_corre_y_que_comprueba_no_cambian(self):
        for trozo in ['    branches-ignore: [main, "motor/**"]', "    types: [opened, reopened, ready_for_review]",
                      "python3 .github/motor/repaso_sello.py comprobar --base origin/main",
                      "python3 .github/motor/salud.py"]:
            self.assertIn(trozo, self.texto)
        for trozo in ["continue-on-error", "paths"]:
            self.assertNotIn(trozo, self.texto)


if __name__ == "__main__":
    unittest.main()
