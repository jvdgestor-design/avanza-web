#!/usr/bin/env python3
"""Dice si una subida a una rama necesita la «Revisión puerta 5» (24/12/2026, 388).

Una rama en borrador, sin sello y sin petición abierta, no tiene nada que comprobar todavía: antes salía en rojo y
GitHub mandaba un correo de «Run failed» por cada subida. Solo en ese caso, y con las dos cosas comprobadas, contesta
«no». Con una petición abierta (también en borrador o con conflictos), con algo que parezca un sello, o si no se
puede saber, contesta «si» y se comprueba como siempre.

Uso: puerta5_hace_falta.py    (en Actions: GITHUB_REPOSITORY, GITHUB_REF_NAME, GH_TOKEN y GITHUB_OUTPUT)
Escribe «comprobar=si» o «comprobar=no» en GITHUB_OUTPUT. Sale siempre 0.
"""
import os
import re
import subprocess

# Cualquiera de las líneas propias del sello, leídas como fusion.py y repaso_sello.py: sin mirar mayúsculas y con
# espacios o tabuladores alrededor de los dos puntos. Un sello a medias también se comprueba, y sale en rojo.
LINEA_SELLO = re.compile(r"(?i)^(redactor|revisado|dictamen)\s*:")


def parece_sello(mensaje):
    return any(LINEA_SELLO.match(l.strip()) for l in mensaje.splitlines())


def ejecuta(*orden):
    """Salida del programa, o None si falla o no contesta."""
    try:
        r = subprocess.run(orden, capture_output=True, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def peticiones_abiertas(repo, rama, corre=ejecuta):
    """Cuántas peticiones abiertas salen de esta rama, vayan a la base que vayan; None si no se sabe."""
    if not repo or "/" not in repo or not rama:
        return None
    salida = corre("gh", "api", "--method", "GET", f"repos/{repo}/pulls", "-f", "state=open",
                   "-f", f"head={repo.split('/')[0]}:{rama}", "--jq", "length")
    salida = (salida or "").strip()
    return int(salida) if re.fullmatch(r"[0-9]+", salida) else None


def hace_falta(mensaje, abiertas):
    """(True o False, motivo). Solo es False con el mensaje leído, sin sello, y cero peticiones confirmadas."""
    if mensaje is None:
        return True, "no se ha podido leer el último commit"
    if parece_sello(mensaje):
        return True, "el último commit lleva sello"
    if abiertas is None:
        return True, "no se ha podido saber si hay una petición abierta"
    if abiertas:
        return True, "la rama tiene una petición abierta"
    return False, "borrador: sin sello y sin petición abierta. Se comprobará al subir el sello y al abrir la petición"


def main(corre=ejecuta):
    mensaje = corre("git", "log", "-1", "--format=%B")
    abiertas = peticiones_abiertas(os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_REF_NAME"), corre)
    si, motivo = hace_falta(mensaje, abiertas)
    print(f"Revisión puerta 5: {'hace falta' if si else 'no hace falta todavía'} ({motivo}).")
    destino = os.environ.get("GITHUB_OUTPUT")
    if destino:
        with open(destino, "a", encoding="utf-8") as f:
            f.write(f"comprobar={'si' if si else 'no'}\n")


if __name__ == "__main__":
    main()
