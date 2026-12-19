"""Fusión automática de ramas claude/* en main (11/11/2026, encargo de Jose).

La rama termina SIEMPRE en un commit «sello» vacío (git commit --allow-empty) que no cambia ningún fichero y lleva:
  Redactor: <modelo>
  Revisado: <sha completo del commit anterior, el que vio el revisor>
  Repaso: <qué> · 0 reparos · revisor <otro modelo> · limpio
  (o «N reparos corregidos» en vez de «0 reparos» si la versión revisada ya los lleva corregidos)
Para dos modelos OpenAI, Redactor y revisor llevan los identificadores del catálogo (p. ej. gpt-6.2-sol y
gpt-6.2-astra) y el sello declara «Conversación del revisor: nueva». Codex, GPT y ChatGPT son alias de familia.
El repaso cubre el diff completo de la rama contra main en el commit «Revisado». Así el repaso queda atado a un
contenido concreto: si algo cambia después, el sello deja de valer.

Además: la rama contiene el main actual y solo cambia ficheros de la web (html, txt, xml, css, js, imágenes, pdf)
o del motor en .github/motor/ (11/11/2026, decisión de Jose: el guardián del motor es otro modelo, no su clic).
Un cambio del motor necesita además que «Revisión del motor» (revision-motor.yml, Sonnet por la API desde el propio
GitHub) haya salido bien sobre ese commit: eso lo comprueba fusion_barrido.sh por la API de GitHub, porque el sello
lo escribe quien hace el cambio y la ejecución de GitHub no. Quedan fuera y se fusionan a mano: el resto de .github/
(workflows: el GITHUB_TOKEN no puede tocarlos) y CNAME (dominio). Las reglas que deciden son siempre las de main.
La salud del sitio la comprueba el flujo con el salud.py de main.

Uso: fusion.py --rama <dir del clon de la rama> --base <sha de main>     (sale 0 si se fusiona, 1 si no)
"""
import argparse
import os
import re
import subprocess
import sys

MODELOS = {"opus", "sonnet", "haiku", "fable", "gpt", "chatgpt", "codex", "gemini"}
ALIAS_OPENAI = {"gpt", "chatgpt", "codex"}
# Identificadores completos del catálogo de modelos del proyecto. La interfaz y el esfuerzo no son modelos.
MODELOS_OPENAI = {
    "gpt-6.3-astra",
    "gpt-6.2-sol", "gpt-6.2-astra", "gpt-6.1-terra", "gpt-6.1-sol",
    "gpt-6-astra", "gpt-6-sol", "gpt-6-luna",
    "gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna",
}
EXTENSIONES = (".html", ".txt", ".xml", ".css", ".js", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico", ".pdf")
TRAMO_REPAROS = re.compile(r"^(0\s+reparos|[1-9]\d*\s+reparos?(\s+\([^)]*\))?\s+corregidos?)$", re.IGNORECASE)
NEGATIVO = re.compile(r"abiert|pendient|sin\s+resolver|no\s+est|no\s+limpio|falta|con\s+reparos", re.IGNORECASE)


def _modelos_en(texto):
    return {p for p in re.findall(r"[a-záéíóú]+", texto.lower()) if p in MODELOS}


def redacta_openai(mensaje):
    return any(_modelos_en(autor) & ALIAS_OPENAI for autor in
               re.findall(r"(?im)^\s*redactor\s*:\s*([^\r\n]+)", mensaje))


def evaluar_mensaje(mensaje, padre=None):
    """(True, motivo) si el mensaje del sello autoriza la fusión; (False, motivo) si no."""
    lineas = [l.strip() for l in mensaje.splitlines() if l.strip()]
    red = [l for l in lineas if re.match(r"(?i)^redactor\s*:", l)]
    if len(red) != 1:
        return False, "falta una (y solo una) línea «Redactor: <modelo>»"
    redactores = _modelos_en(red[0].split(":", 1)[1])
    if not redactores:
        return False, f"redactor no reconocido: {red[0]!r}"
    if padre is not None:
        rev = [l for l in lineas if re.match(r"(?i)^revisado\s*:", l)]
        if len(rev) != 1 or rev[0].split(":", 1)[1].strip() != padre:
            return False, f"falta «Revisado: {padre}» (el commit que vio el revisor)"
    rep = [l for l in lineas if re.search(r"(?i)(^|\.\s+)repaso\s*:", l)]
    if len(rep) != 1:
        return False, "debe haber exactamente una línea «Repaso: …»"
    repaso = rep[0]
    if NEGATIVO.search(repaso):
        return False, f"el repaso no está limpio: {repaso!r}"
    tramos = [t.strip().rstrip(".") for t in repaso.split("·")]
    if tramos[-1].lower() != "limpio" or sum(t.lower() == "limpio" for t in tramos) != 1:
        return False, f"el repaso debe terminar en un único «limpio»: {repaso!r}"
    con_reparo = [t for t in tramos if re.search(r"(?i)reparo", t)]
    if len(con_reparo) != 1 or not TRAMO_REPAROS.match(con_reparo[0]):
        return False, f"el repaso debe decir «0 reparos» o «N reparos corregidos» en un tramo propio: {repaso!r}"
    t_rev = [t for t in tramos if re.match(r"(?i)^revisor\s+", t)]
    if len(t_rev) != 1:
        return False, "el repaso debe llevar un tramo «revisor <modelo>»"
    nombre = t_rev[0].split(None, 1)[1].strip().lower()
    if redactores & ALIAS_OPENAI or nombre in MODELOS_OPENAI:
        autor = red[0].split(":", 1)[1].strip().lower()
        if autor not in MODELOS_OPENAI or nombre not in MODELOS_OPENAI or autor == nombre:
            return False, "se necesitan dos identificadores de modelos OpenAI reconocidos y distintos"
        sesiones = [l for l in lineas if re.match(r"(?i)^conversación del revisor\s*:", l)]
        if len(sesiones) != 1 or sesiones[0].casefold() != "conversación del revisor: nueva":
            return False, "falta la declaración única de conversación nueva del revisor"
        return True, f"repaso limpio de {nombre} sobre texto de {autor}"
    if nombre not in MODELOS:
        return False, f"revisor no reconocido: {nombre!r}"
    if nombre in redactores:
        return False, f"el revisor ({nombre}) es un modelo que redactó"
    return True, f"repaso limpio de {nombre} sobre texto de {', '.join(sorted(redactores))}"


# Ficheros que deciden qué se publica: nunca se fusionan solos, para que la puerta no pueda cambiarse a sí misma.
GUARDIAN = {".github/motor/fusion.py", ".github/motor/fusion_barrido.sh", ".github/motor/revisor_motor.py",
            ".github/motor/revisor.py", ".github/motor/salud.py", ".github/motor/tests/test_fusion.py",
            ".github/motor/repaso_sello.py", ".github/motor/tests/test_repaso_sello.py"}
EXT_MOTOR = (".py", ".sh", ".json", ".txt", ".md", ".csv", ".yml", ".yaml")


# Nombres que Python cargaría antes que los suyos si aparecen junto a un programa del motor.
SUPLANTA = set(getattr(sys, "stdlib_module_names", ())) | {"sitecustomize", "usercustomize", "conftest", "google",
                                                          "__init__", "__main__"}


def es_motor(f, estado="M"):
    """True si el fichero es del motor que se puede fusionar solo (con la revisión del motor): texto bajo
    .github/motor/, sin carpetas ni ficheros ocultos ni __pycache__, fuera de la lista del guardián, sin nombres que
    suplanten un módulo de Python y sin programas .py nuevos (un .py nuevo se importaría por su nombre: va a mano)."""
    if not f.startswith(".github/motor/") or f in GUARDIAN or not f.endswith(EXT_MOTOR):
        return False
    partes = f.split("/")[2:]
    if any(p.startswith(".") or p == "__pycache__" for p in partes):
        return False
    nombres = [p.rsplit(".", 1)[0] if i == len(partes) - 1 else p for i, p in enumerate(partes)]
    if any(n in SUPLANTA for n in nombres):
        return False
    return not (f.endswith(".py") and estado == "A")


def evaluar_cambios(ficheros, estados=None):
    if not ficheros:
        return False, "la rama no cambia nada respecto a main"
    malos, motor = [], []
    for f in ficheros:
        partes = f.lower().split("/")
        if f.upper() == "CNAME" or any(c in f for c in "\n\r`@"):
            malos.append(f)
        elif ".github" in partes:
            (motor if es_motor(f, (estados or {}).get(f, "M")) else malos).append(f)
        elif not f.lower().endswith(EXTENSIONES):
            malos.append(f)
    if malos:
        return False, "ficheros que se fusionan a mano: " + ", ".join(repr(m) for m in malos[:5])
    web = len(ficheros) - len(motor)
    texto = f"{web} ficheros de la web"
    if motor:
        texto += f" y {len(motor)} del motor ({', '.join(motor[:5])})"
    return True, texto


def _git(rama, *args):
    return subprocess.run(["git", "-c", "core.quotepath=off", "-C", rama, *args],
                          check=True, capture_output=True, encoding="utf-8").stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rama", required=True)
    ap.add_argument("--base", required=True)
    a = ap.parse_args()
    fallos = []
    if subprocess.run(["git", "-C", a.rama, "merge-base", "--is-ancestor", a.base, "HEAD"]).returncode != 0:
        fallos.append("la rama no contiene el main actual: hay que hacer rebase y sellar de nuevo")
    padre = _git(a.rama, "rev-parse", "HEAD^").strip()
    if _git(a.rama, "rev-parse", "HEAD^{tree}") != _git(a.rama, "rev-parse", "HEAD^^{tree}"):
        fallos.append("el último commit no es un sello vacío: cambia ficheros después del repaso")
    mensaje = _git(a.rama, "log", "-1", "--format=%B")
    ok, motivo = evaluar_mensaje(mensaje, padre)
    if not ok:
        fallos.append(motivo)
    crudo = _git(a.rama, "diff", "--raw", "-z", "--no-renames", "--no-abbrev", a.base, "HEAD").split("\0")
    ficheros, modos_malos, estados = [], [], {}
    for cab, ruta in zip(crudo[0::2], crudo[1::2]):
        ficheros.append(ruta)
        estados[ruta] = cab.split()[-1][:1] if cab.split() else "?"
        if cab.split()[1:2] and cab.split()[1] in ("120000", "160000"):
            modos_malos.append(ruta)
    ok2, motivo2 = evaluar_cambios(ficheros, estados)
    if modos_malos:
        ok2, motivo2 = False, "enlaces simbólicos o submódulos: " + ", ".join(repr(m) for m in modos_malos[:5])
    if not ok2:
        fallos.append(motivo2)
    if not fallos and redacta_openai(mensaje) and any(not f.startswith(".github/") for f in ficheros):
        # El programa se toma de la misma copia de main que este guardián.
        programa = os.path.join(os.path.dirname(os.path.abspath(__file__)), "repaso_sello.py")
        resultado = subprocess.run([sys.executable, "-I", "-X", "utf8", programa, "comprobar", "--repo", a.rama,
                                    "--base", a.base], capture_output=True, encoding="utf-8")
        if resultado.returncode:
            fallos.append(resultado.stdout.strip() or "no se pudo comprobar el dictamen del contenido")
    for f in fallos:
        print("NO: " + f.replace("::", ": :"))
    if not fallos:
        print(f"OK: {motivo}; {motivo2}")
        if any(es_motor(f, estados.get(f, "M")) for f in ficheros):
            m = [f for f in ficheros if es_motor(f, estados.get(f, "M"))]
            print(f"MOTOR: {len(m)} ficheros: " + ", ".join(m[:20]) + (f" y {len(m) - 20} más" if len(m) > 20 else ""))
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
