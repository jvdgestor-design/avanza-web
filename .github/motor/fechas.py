#!/usr/bin/env python3
"""Fecha del último cambio de verdad de cada página, sacada de la historia de main. Sin red ni usos de Claude.

Para qué: Google solo tiene en cuenta el lastmod del mapa si es de fiar, y pide que cambie cuando cambian el contenido
principal, los datos estructurados o los enlaces, no por un retoque
(developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap, leído el 23/12/2026). Hasta ese día se
ponía la del último commit, también si solo cambiaba el aspecto.

Qué cuenta: cualquier diferencia en el texto de <main>, letra a letra y en su orden; el destino de cada enlace; los datos
estructurados; y lo que la cabecera dice a los buscadores. Qué no: clases y estilos, espacios, el nivel de los títulos, el
menú y el pie comunes, los botones, las migas, la línea de firma y fecha y las fechas de los datos estructurados. Una
página sin <main> lleva la fecha de su último commit. El día es el de Madrid y el de entrada en main: en una fusión, el de
la fusión.
No es la fecha que se lee bajo el título de las guías: esa la pone quien escribe, y solo si el texto cambia de verdad.

Uso: fechas.py [--raiz .] [pagina.html ...]      -> pagina;momento
"""
import argparse
import collections
import html
import json
import os
import re
import subprocess

ENTORNO = dict(os.environ, TZ="Europe/Madrid")
# Donde acaba un trozo de texto y empieza otro. Las celdas no: una fila de tabla se lee entera.
CORTE = re.compile(r"</?(?:address|article|aside|blockquote|br|caption|dd|details|div|dl|dt|fieldset|figcaption|figure|footer|"
                   r"form|h[1-6]|header|hr|label|legend|li|main|ol|option|p|section|select|summary|table|tbody|tfoot|thead|tr|"
                   r"ul)\b[^>]*>", re.I)


def _sin_migas(nav):
    clases = re.search(r"""\sclass\s*=\s*["']([^"']*)["']""", nav.group(1), re.I)
    return " " if clases and "crumbs" in clases.group(1).split() else nav.group(0)


def contenido(pagina):
    """El <main> sin programas, migas, firma ni botones. None si la página no tiene <main>."""
    m = re.search(r"<main\b.*?</main>", pagina, re.S | re.I)
    if not m:
        return None
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", m.group(0), flags=re.S | re.I)
    # Dentro de main también hay bloques de enlaces propios de la página. Solo excluir las migas.
    t = re.sub(r"<nav\b([^>]*)>.*?</nav>", _sin_migas, t, flags=re.S | re.I)
    t = re.sub(r'<p class="firma">.*?</p>', " ", t, flags=re.S)
    return re.sub(r'<a class="btn.*?</a>', " ", t, flags=re.S)


def cabeza(pagina):
    """Lo que la cabecera dice a los buscadores: título, descripción, dirección canónica, permisos e idiomas."""
    c = pagina.split("</head>")[0]
    metas = re.findall(r'<meta\s+name="(description|robots|googlebot|bingbot)"\s+content="([^"]*)"', c, re.I)
    enlaces = [e for e in re.findall(r"<link\b[^>]*>", c, re.I) if re.search(r'rel="(canonical|alternate)"', e, re.I)]
    return re.findall(r"<title>(.*?)</title>", c, re.S | re.I), sorted(metas), sorted(enlaces)


def _sin_fechas(x):
    if isinstance(x, dict):
        return {k: _sin_fechas(v) for k, v in x.items() if k not in ("dateModified", "datePublished")}
    return [_sin_fechas(v) for v in x] if isinstance(x, list) else x


def datos(pagina):
    """Los datos estructurados, sin sus fechas ni el orden o los espacios con que estén escritos."""
    salida = []
    for bloque in re.findall(r'<script type="application/ld\+json">(.*?)</script>', pagina, re.S):
        try:
            salida.append(json.dumps(_sin_fechas(json.loads(bloque)), sort_keys=True, ensure_ascii=False))
        except ValueError:
            salida.append(bloque)
    return sorted(salida)


def trozos(t):
    """El texto por párrafos, títulos, filas y puntos de lista, tal cual, en su orden y con el destino de cada enlace en su
    sitio."""
    t = re.sub(r'<a\b[^>]*?\bhref="([^"]*)"[^>]*>', r" [\1] ", " ".join(t.split()), flags=re.I)
    t = re.sub(r"<t[dh]\b[^>]*>", " | ", re.sub(r"<h[1-6]\b[^>]*>", "\x01# ", t, flags=re.I), flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "", CORTE.sub("\x01", t)))
    lineas = (" ".join(x.split()) for x in re.sub("[\u200b\u2060\xad]", "", t).split("\x01"))
    return [x for x in lineas if x.strip("# |")]


def rastro(pagina):
    """Todo lo que cuenta de una página, para comparar dos versiones. None si no tiene <main>."""
    t = contenido(pagina)
    return None if t is None else (trozos(t), cabeza(pagina), datos(pagina))


class Lector:
    """Lee versiones antiguas de los ficheros con un solo proceso de git."""

    def __init__(self, raiz):
        self.p = subprocess.Popen(["git", "-C", raiz, "cat-file", "--batch"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.p.stdin.close()
        self.p.stdout.close()
        self.p.wait()

    def lee(self, commit, fichero):
        self.p.stdin.write(f"{commit}:{fichero}\n".encode())
        self.p.stdin.flush()
        cabecera = self.p.stdout.readline().split()
        if not cabecera or cabecera[-1] in (b"missing", b"ambiguous"):
            return None
        datos = self.p.stdout.read(int(cabecera[2]))
        self.p.stdout.read(1)
        return datos.decode("utf-8", "replace")


def historia(raiz, ref="HEAD"):
    """{página: [(commit, momento), …]} de más nuevo a más viejo, por la línea de main: una fusión cuenta como un cambio."""
    r = subprocess.run(["git", "-C", raiz, "log", "--first-parent", "--diff-merges=first-parent", "--no-renames",
                        "--name-only", "--format=%x01%H %cd", "--date=iso-strict-local", ref, "--", "*.html"],
                       capture_output=True, env=ENTORNO)
    if r.returncode != 0:
        raise RuntimeError("git log: " + r.stderr.decode("utf-8", "replace").strip()[:200])
    salida = collections.defaultdict(list)
    for trozo in r.stdout.decode("utf-8", "replace").split("\x01")[1:]:
        cab, _, ficheros = trozo.partition("\n")
        commit, momento = cab.split(" ", 1)
        for f in ficheros.split("\n"):
            if f:
                salida[f].append((commit, momento.strip()))
    return salida


def momentos(raiz, ficheros=None, ref="HEAD"):
    """{página: momento del último cambio de verdad}, como 2026-12-23T18:00:25+01:00. Solo las que tienen historia."""
    h = historia(raiz, ref)
    salida = {}
    with Lector(raiz) as git:
        for f in (ficheros if ficheros is not None else sorted(h)):
            versiones = h.get(f)
            pagina = git.lee(versiones[0][0], f) if versiones else None
            if pagina is None:                          # sin historia o borrada: no lleva fecha
                continue
            actual = rastro(pagina)
            for i, (_, momento) in enumerate(versiones):
                previa = git.lee(versiones[i + 1][0], f) if i + 1 < len(versiones) else None
                if actual is None or previa is None:    # sin <main>, o aquí nació (o volvió) la página
                    break
                anterior = rastro(previa)
                if anterior != actual:
                    break
            salida[f] = momento
    return salida


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raiz", default=".")
    ap.add_argument("paginas", nargs="*")
    a = ap.parse_args()
    for pagina, momento in momentos(a.raiz, a.paginas or None).items():
        print(f"{pagina};{momento}")
