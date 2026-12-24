"""Pruebas de cuándo corre la puerta 5 (.github/workflows/revision.yml): una subida sin sello y sin PR no da rojo ni
correo, y ningún PR se queda sin comprobar. Sin PyYAML, que no está en los flujos: se mira el texto."""
import os
import re
import sys
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import fusion  # noqa: E402

FLUJO = os.path.join(AQUI, "..", "..", "workflows", "revision.yml")


def lineas():
    with open(FLUJO, encoding="utf-8") as f:
        return [l.rstrip() for l in f if l.strip() and not l.lstrip().startswith("#")]


class CuandoCorre(unittest.TestCase):
    def test_un_pr_se_comprueba_al_abrirlo_y_en_cada_subida(self):
        tipos = [l for l in lineas() if l.strip().startswith("types:")]
        self.assertEqual(len(tipos), 1)
        self.assertEqual(set(re.findall(r"\w+", tipos[0].split(":", 1)[1])),
                         {"opened", "synchronize", "reopened", "ready_for_review"})

    def test_solo_se_salta_la_subida_sin_sello(self):
        # La única condición de trabajo del flujo; si alguien la amplía a los PR, esta prueba falla. Va entre comillas
        # dobles: sin ellas, los dos puntos de «Revisado: » rompen el YAML y el flujo entero deja de correr.
        condiciones = [l for l in lineas() if re.match(r"^    if:", l)]
        self.assertEqual(condiciones, [
            '    if: "github.event_name != \'push\' || '
            'contains(github.event.head_commit.message, \'Revisado: \')"'])

    def test_no_hay_filtros_de_rutas_ni_de_rama_nuevos(self):
        texto = "\n".join(lineas())
        self.assertNotIn("paths", texto)
        self.assertIn('    branches-ignore: [main, "motor/**"]', texto)

    def test_la_comprobacion_sigue_siendo_la_misma_y_no_se_perdona(self):
        texto = "\n".join(lineas())
        self.assertIn("python3 .github/motor/repaso_sello.py comprobar --base origin/main", texto)
        self.assertIn("python3 .github/motor/salud.py", texto)
        self.assertNotIn("continue-on-error", texto)

    def test_todo_sello_valido_lleva_la_marca_que_busca_el_flujo(self):
        padre = "a" * 40
        sello = ("Título\n\nRedactor: Opus\nRevisado: " + padre +
                 "\nRepaso: página · 0 reparos · revisor ChatGPT · limpio\n")
        self.assertTrue(fusion.evaluar_mensaje(sello, padre)[0])
        self.assertIn("Revisado: ", sello)
        self.assertFalse(fusion.evaluar_mensaje(sello.replace("Revisado: " + padre + "\n", ""), padre)[0])


if __name__ == "__main__":
    unittest.main()
