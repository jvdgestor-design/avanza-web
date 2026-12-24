"""Pruebas de despensa.sh con un repositorio de mentira y un «gh» de mentira: publica solo lo que toca, solo si la huella
es la revisada, una por vuelta, y se para sin estropear nada si algo cambia a mitad.
python3 -B -m unittest discover -s .github/motor/tests -p "test_despensa.py"
"""
import os
import shutil
import subprocess
import tempfile
import unittest

MOTOR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GH = r'''#!/usr/bin/env bash
# gh de mentira: las peticiones viven en $CASA/pr (número, rama, estado, punta). ANTES y AL_MIRAR son órdenes que pasan
# «mientras tanto»: ANTES, al esperar a «Después de publicar» por primera vez; AL_MIRAR, la primera vez que se mira la petición.
a="$*"
G="git --git-dir=$CASA/remoto.git"
una_vez() { [ -n "$2" ] && [ ! -e "$CASA/$1" ] && { touch "$CASA/$1"; bash -c "$2" >/dev/null 2>&1; }; }
[ -n "$GH_CAIDO" ] && [[ "$a" == *"$GH_CAIDO"* ]] && { echo "sin red" >&2; exit 1; }
case "$a" in
  "run list"*) echo x >> "$CASA/esperas"; una_vez antes "$ANTES"; echo 0 ;;
  *"state=closed"*) r=${a#*head=yo:}; r=${r%%&*}; awk -v r="$r" '$2 == r && $3 != "abierta" {print $4}' "$CASA/pr" ;;
  *"state=open"*) r=${a#*head=yo:}; r=${r%% *}; awk -v r="$r" '$2 == r && $3 == "abierta" {print $1; exit}' "$CASA/pr" ;;
  *"-X POST"*) r=${a#*head=}; r=${r%% *}; n=$(($(wc -l < "$CASA/pr") + 1)); echo "$n $r abierta -" >> "$CASA/pr"; echo "$n" ;;
  *"/pulls/"*)
    una_vez mirar "$AL_MIRAR" && { echo "open null"; exit 0; }
    n=${a#*/pulls/}; n=${n%% *}; read -r _ r e _ < <(sed -n "${n}p" "$CASA/pr")
    [ "$e" = cerrada ] && { echo "closed null"; exit 0; }
    if [ "$e" = abierta ]; then   # la fusión de verdad exige que la rama contenga el main de ese momento
      $G merge-base --is-ancestor main "$r" || { echo "open null"; exit 0; }
      p=$($G rev-parse "$r"); $G update-ref refs/heads/main "$($G commit-tree "$r^{tree}" -p main -m fusion)"
      sed -i "${n}s|.*|$n $r fusionada $p|" "$CASA/pr"
    fi
    echo "closed 2026-12-28T08:00:00Z" ;;
  *) echo "gh de mentira: no sé $a" >&2; exit 1 ;;
esac
'''
# Otra persona sube un cambio: rama, mensaje, fichero, texto
OTRO = ('d=$(mktemp -d) && git clone -q "$CASA/remoto.git" "$d" && cd "$d" && git checkout -q {rama} && echo {texto} > {fichero} '
        '&& git add -A && git commit -qm "{mensaje}" && git push -q origin {rama}')


class Despensa(unittest.TestCase):
    def setUp(self):
        self.casa = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.casa, True)
        os.mkdir(f"{self.casa}/bin")
        with open(f"{self.casa}/bin/gh", "w", encoding="utf-8") as f:
            f.write(GH)
        os.chmod(f"{self.casa}/bin/gh", 0o755)
        open(f"{self.casa}/pr", "w").close()
        self.env = dict(os.environ, CASA=self.casa, RE="yo/web", ESPERA="0", HOY="2026-12-28", VUELTAS="4", ANTES="", AL_MIRAR="",
                        GH_CAIDO="", PATH=f"{self.casa}/bin:{os.environ['PATH']}", GIT_AUTHOR_NAME="x", GIT_AUTHOR_EMAIL="x@x",
                        GIT_COMMITTER_NAME="x", GIT_COMMITTER_EMAIL="x@x")
        self.sh("git", "init", "-q", "--bare", "-b", "main", f"{self.casa}/remoto.git", cwd=self.casa)
        self.sh("git", "clone", "-q", f"{self.casa}/remoto.git", "copia", cwd=self.casa)
        self.copia = f"{self.casa}/copia"
        self.sh("git", "checkout", "-q", "-B", "main")
        os.makedirs(f"{self.copia}/.github/motor")
        for x in ("despensa.sh", "repaso_sello.py", "fusion.py"):
            shutil.copy(f"{MOTOR}/{x}", f"{self.copia}/.github/motor/{x}")
        for x in ("a.html", "b.html", "c.html"):
            self.pon(x, "antes")
        self.sh("git", "add", "-A")
        self.sh("git", "commit", "-q", "-m", "inicio")
        self.sh("git", "push", "-q", "origin", "main")

    def sh(self, *a, cwd=None, sale=0):
        r = subprocess.run(a, cwd=cwd or self.copia, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, sale, r.stdout + r.stderr)
        return r.stdout + r.stderr if a[0] == "bash" else r.stdout

    def pon(self, fichero, texto):
        with open(f"{self.copia}/{fichero}", "w", encoding="utf-8") as f:
            f.write(texto + "\n")

    def guarda(self, rama, fichero, fecha, huella=None, repaso="2026-12-26_x_REPASO.md", titulo=None, base="origin/main"):
        self.sh("git", "checkout", "-q", "-B", rama, base)
        self.pon(fichero, "nuevo")
        self.sh("git", "commit", "-q", "-a", "-m", "provisional")
        real = self.sh("python3", ".github/motor/repaso_sello.py", "huella", "--base", base).split("HUELLA: ")[1].strip()
        self.sh("git", "commit", "-q", "--amend", "-m", f"{titulo or 'Cambia ' + fichero}\n\nQué cambia.\n\n"
                f"Despensa: {fecha}\nRepaso-ChatGPT: {repaso}\nHuella: {huella or real}")
        self.sh("git", "push", "-q", "origin", rama)
        self.sh("git", "checkout", "-q", "main")

    def corre(self, *a, sale=0):
        return self.sh("bash", ".github/motor/despensa.sh", *a, sale=sale)

    def remoto(self, *a):
        return self.sh("git", "--git-dir", f"{self.casa}/remoto.git", *a).strip()

    def en_main(self, fichero):
        return self.remoto("show", f"main:{fichero}")

    def peticiones(self):
        with open(f"{self.casa}/pr", encoding="utf-8") as f:
            return f.read().split("\n")[:-1]

    def nada_publicado(self):
        self.assertEqual(self.peticiones(), [])
        self.assertEqual([self.en_main(x) for x in ("a.html", "b.html")], ["antes", "antes"])

    # Lo normal
    def test_publica_una_por_vuelta_por_orden(self):
        self.guarda("claude/2", "b.html", "2026-12-28")
        self.guarda("claude/1", "a.html", "2026-12-27")
        self.assertIn("FUSIONADA", self.corre())
        self.assertEqual((self.en_main("a.html"), self.en_main("b.html")), ("nuevo", "antes"))
        self.assertIn("FUSIONADA", self.corre())   # la segunda, ya sobre el main nuevo: la huella no cambia
        self.assertEqual(self.en_main("b.html"), "nuevo")
        self.assertIn("Nada para hoy", self.corre())

    def test_fichas_apiladas(self):
        self.guarda("claude/1", "a.html", "2026-12-27")
        self.guarda("claude/2", "b.html", "2026-12-28", base="claude/1")
        self.corre()
        self.corre()
        self.assertEqual((self.en_main("a.html"), self.en_main("b.html")), ("nuevo", "nuevo"))

    def test_apilada_por_su_nombre_publica_solo_la_suya(self):
        self.guarda("claude/1", "a.html", "2026-12-27")
        self.guarda("claude/2", "b.html", "2026-12-28", base="claude/1")
        self.corre("claude/2")
        self.assertEqual((self.en_main("a.html"), self.en_main("b.html")), ("antes", "nuevo"))

    def test_commit_suelto_debajo_no_se_borra(self):
        self.sh("git", "checkout", "-q", "-B", "claude/1", "origin/main")
        self.pon("c.html", "primero")
        self.sh("git", "commit", "-q", "-a", "-m", "primero")
        self.guarda("claude/1", "a.html", "2026-12-28", base="claude/1")
        self.assertIn("no es una ficha", self.corre(sale=1))
        self.nada_publicado()

    def test_lo_de_manana_espera(self):
        self.guarda("claude/1", "a.html", "2026-12-29")
        self.assertIn("Nada para hoy", self.corre())
        self.assertIn("claude/1", self.corre("lista"))
        self.nada_publicado()
        self.assertIn("FUSIONADA", self.corre("claude/1"))   # si se pide por su nombre, sale antes

    def test_rama_normal_no_cuenta(self):
        self.sh("git", "push", "-q", "origin", "main:claude/9")
        self.assertIn("vacía", self.corre("lista"))

    def test_titulo_con_la_palabra_reparo(self):
        self.guarda("claude/1", "a.html", "2026-12-28", titulo="436 v3: falta el reparo pendiente del revisor")
        self.assertIn("FUSIONADA", self.corre())

    def test_titulo_que_estropea_el_sello_no_sale(self):
        self.guarda("claude/1", "a.html", "2026-12-28", titulo="Dictamen: SÍ")   # el sello tendría dos dictámenes
        self.corre(sale=1)
        self.nada_publicado()

    def test_main_se_mueve_mientras_espera(self):
        self.guarda("claude/1", "a.html", "2026-12-28")
        self.env["AL_MIRAR"] = OTRO.format(rama="main", texto="otro", fichero="c.html", mensaje="mapa")
        s = self.corre()
        self.assertIn("main se ha movido: vuelta 1", s)
        self.assertIn("FUSIONADA", s)
        self.assertEqual((self.en_main("a.html"), self.en_main("c.html")), ("nuevo", "otro"))
        with open(f"{self.casa}/esperas", encoding="utf-8") as f:
            self.assertEqual(len(f.readlines()), 2)   # antes de cada sello se espera a «Después de publicar»

    def test_retoma_una_peticion_abierta(self):
        self.guarda("claude/1", "a.html", "2026-12-28")
        self.env["VUELTAS"] = "0"
        self.corre(sale=5)                       # se corta con la petición abierta y la rama ya sellada
        self.env["VUELTAS"] = "4"
        self.assertIn("FUSIONADA", self.corre())
        self.assertEqual(len(self.peticiones()), 1)

    # Lo que no puede salir
    def test_huella_distinta_se_para(self):
        self.guarda("claude/1", "a.html", "2026-12-28", huella="c" * 64)
        self.assertIn("HUELLA DISTINTA", self.corre(sale=3))
        self.nada_publicado()

    def test_sin_repaso_o_sin_huella_no_sale(self):
        self.guarda("claude/1", "a.html", "2026-12-28", repaso="ninguno")
        self.assertIn("no dice qué REPASO", self.corre(sale=1))
        self.guarda("claude/2", "b.html", "2026-12-27", huella="pendiente")
        self.assertIn("no lleva la huella", self.corre(sale=1))
        self.nada_publicado()

    def test_rama_que_toca_el_motor_no_sale_ni_se_ejecuta(self):
        self.sh("git", "checkout", "-q", "-B", "claude/1", "origin/main")
        self.pon(".github/motor/repaso_sello.py", f"open('{self.casa}/EJECUTADO', 'w')\nprint('HUELLA: {'a' * 64}')")
        self.sh("git", "commit", "-q", "-a", "-m", f"x\n\nDespensa: 2026-12-28\nRepaso-ChatGPT: x_REPASO.md\nHuella: {'a' * 64}")
        self.sh("git", "push", "-q", "origin", "claude/1")
        self.sh("git", "checkout", "-q", "main")
        self.assertIn("toca .github/", self.corre(sale=1))
        self.assertFalse(os.path.exists(f"{self.casa}/EJECUTADO"))
        self.nada_publicado()

    def test_si_main_ha_cambiado_esa_pagina_se_para(self):
        self.guarda("claude/1", "a.html", "2026-12-28")
        self.sh("bash", "-c", OTRO.format(rama="main", texto="otro", fichero="a.html", mensaje="otro"))
        self.assertIn("CHOCA", self.corre(sale=3))
        self.assertEqual((self.en_main("a.html"), self.peticiones()), ("otro", []))

    def test_dos_del_mismo_dia_no_se_elige(self):
        self.guarda("claude/450", "a.html", "2026-12-28")
        self.guarda("claude/450-v2", "b.html", "2026-12-28")
        self.assertIn("varias ramas", self.corre(sale=1))
        self.nada_publicado()

    def test_cerrada_a_mano_no_vuelve_a_salir(self):
        self.guarda("claude/1", "a.html", "2026-12-28")
        with open(f"{self.casa}/pr", "w", encoding="utf-8") as f:
            f.write(f"1 claude/1 cerrada {self.remoto('rev-parse', 'claude/1')}\n")
        self.assertIn("Nada para hoy", self.corre())
        self.assertEqual(self.en_main("a.html"), "antes")

    def test_cerrada_mientras_espera(self):
        self.guarda("claude/1", "a.html", "2026-12-28")
        self.env["AL_MIRAR"] = 'sed -i "s/abierta/cerrada/" "$CASA/pr"'
        self.assertIn("Cerrada sin fusionar", self.corre(sale=4))

    def test_commit_encima_con_cambios_no_es_un_sello(self):
        self.guarda("claude/1", "a.html", "2026-12-28")
        self.sh("bash", "-c", OTRO.format(rama="claude/1", texto="extra", fichero="b.html", mensaje="arreglo\n\nDictamen: pendiente"))
        self.assertIn("Nada para hoy", self.corre())
        self.assertEqual(self.remoto("show", "claude/1:b.html"), "extra")

    # Lo que falla a mitad
    def test_sin_github_no_dice_que_no_hay_nada(self):
        self.guarda("claude/1", "a.html", "2026-12-28")
        self.env["GH_CAIDO"] = "state=closed"
        s = self.corre(sale=1)
        self.assertIn("GitHub no contesta", s)
        self.assertNotIn("Nada para hoy", s)

    def test_rama_cambiada_o_borrada_a_mitad_no_se_pisa(self):
        self.guarda("claude/1", "a.html", "2026-12-28")
        self.env["ANTES"] = OTRO.format(rama="claude/1", texto="v2", fichero="a.html", mensaje="CORRECCION")
        self.assertIn("ha cambiado o se ha borrado", self.corre(sale=4))
        self.assertEqual(self.remoto("log", "-1", "--format=%s", "claude/1"), "CORRECCION")
        self.guarda("claude/2", "b.html", "2026-12-27")
        os.remove(f"{self.casa}/antes")
        self.env["ANTES"] = 'git --git-dir="$CASA/remoto.git" update-ref -d refs/heads/claude/2'
        self.assertIn("ha cambiado o se ha borrado", self.corre(sale=4))
        self.nada_publicado()

    def test_fusionada_entre_dos_miradas(self):
        self.guarda("claude/1", "a.html", "2026-12-28")
        self.env["AL_MIRAR"] = ('G="git --git-dir=$CASA/remoto.git"; p=$($G rev-parse claude/1); '
                                '$G update-ref refs/heads/main $($G commit-tree "claude/1^{tree}" -p main -m fusion); '
                                'sed -i "s|.*|1 claude/1 fusionada $p|" "$CASA/pr"')
        s = self.corre()
        self.assertIn("FUSIONADA", s)
        self.assertNotIn("HUELLA", s)


if __name__ == "__main__":
    unittest.main()
