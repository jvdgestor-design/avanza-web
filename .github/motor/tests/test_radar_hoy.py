"""Pruebas del respaldo del radar: con medida de hoy no se trabaja; sin ella (o sin fichero), sí."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("radar_hoy", Path(__file__).resolve().parents[1] / "radar_hoy.py")
rh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rh)

CABECERA = "fecha,id,idioma,citada,mencion,en_resultados,sin_respaldo,fuentes,dominios\n"


class RadarHoy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.csv = os.path.join(self.tmp.name, "radar-plan.csv")

    def tearDown(self):
        self.tmp.cleanup()

    def escribe(self, texto):
        with open(self.csv, "w", encoding="utf-8", newline="") as f:
            f.write(texto)

    def test_con_medida_de_hoy_no_trabaja(self):
        self.escribe(CABECERA + "2026-12-04 20:52,X28,es,sí,sí,sí,no,19,a.es\n"
                                "2026-12-05 10:30,X29,en,no,no,no,no,19,b.com\n")
        self.assertEqual(rh.main(["radar_hoy.py", self.csv, "2026-12-05"]), 0)
        self.assertEqual(rh.filas_de_hoy(self.csv, "2026-12-05"), 1)

    def test_solo_medidas_de_ayer_trabaja(self):
        self.escribe(CABECERA + "2026-12-04 20:52,X28,es,sí,sí,sí,no,19,a.es\n")
        self.assertEqual(rh.main(["radar_hoy.py", self.csv, "2026-12-05"]), 1)

    def test_solo_cabecera_trabaja(self):
        self.escribe(CABECERA)
        self.assertEqual(rh.main(["radar_hoy.py", self.csv, "2026-12-05"]), 1)

    def test_sin_fichero_trabaja(self):
        self.assertEqual(rh.main(["radar_hoy.py", self.csv, "2026-12-05"]), 1)

    def test_fecha_dentro_de_otra_columna_no_cuenta(self):
        self.escribe(CABECERA + "2026-12-04 20:52,X28,es,no,no,no,no,1,2026-12-05 x.es\n")
        self.assertEqual(rh.main(["radar_hoy.py", self.csv, "2026-12-05"]), 1)

    def test_uso_incorrecto(self):
        self.assertEqual(rh.main(["radar_hoy.py"]), 2)
        self.assertEqual(rh.main(["radar_hoy.py", self.csv, "05/12/2026"]), 2)

    def test_hoy_es_dia_de_madrid(self):
        self.assertRegex(rh.hoy_madrid(), r"^\d{4}-\d{2}-\d{2}$")


if __name__ == "__main__":
    unittest.main()
