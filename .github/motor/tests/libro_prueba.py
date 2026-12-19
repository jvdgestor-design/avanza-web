"""Ayuda de las pruebas de gasto: un «origin» git local (desnudo) con la rama datos-motor y clones suyos, para
probar el contador común y su push atómico sin GitHub ni API."""
import json
import os
import subprocess
import tempfile


def git(d, *a, entrada=None):
    return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True,
                          capture_output=True, input=entrada).stdout.decode().strip()


class Origen:
    """ficheros: {ruta relativa a motor/gasto: contenido (texto) o usd (número)}."""

    def __init__(self, ficheros):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)   # en Windows git deja objetos de solo lectura
        self.raiz = self.tmp.name
        self.desnudo = os.path.join(self.raiz, "origen.git")
        os.makedirs(self.desnudo)
        git(self.desnudo, "init", "-q", "--bare")
        semilla = os.path.join(self.raiz, "semilla")
        os.makedirs(semilla)
        git(semilla, "init", "-q")
        git(semilla, "checkout", "-q", "-b", "datos-motor")
        ficheros = dict(ficheros or {})
        ficheros.setdefault("LEEME.md", "no cuenta")
        for ruta, valor in ficheros.items():
            completa = os.path.join(semilla, "motor", "gasto", *ruta.split("/"))
            os.makedirs(os.path.dirname(completa), exist_ok=True)
            with open(completa, "w", encoding="utf-8") as f:
                f.write(valor if isinstance(valor, str) else json.dumps({"usd": valor}))
        git(semilla, "add", "-A")
        git(semilla, "commit", "-qm", "semilla")
        git(semilla, "push", "-q", self.desnudo, "datos-motor")
        self.n = 0

    def clon(self):
        self.n += 1
        d = os.path.join(self.raiz, f"clon{self.n}")
        subprocess.run(["git", "clone", "-q", self.desnudo, d], check=True, capture_output=True)
        return d

    def ficheros(self):
        """{ruta relativa a motor/gasto: contenido} de lo que hay ahora en origin/datos-motor."""
        salida = git(self.desnudo, "ls-tree", "-r", "--name-only", "datos-motor", "--", "motor/gasto/")
        rutas = [r for r in salida.splitlines() if r]
        return {r[len("motor/gasto/"):]: git(self.desnudo, "show", f"datos-motor:{r}") for r in rutas}

    def cierra(self):
        self.tmp.cleanup()
