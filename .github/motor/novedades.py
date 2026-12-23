#!/usr/bin/env python3
"""novedades.xml: canal Atom con las últimas páginas nuevas o cambiadas de verdad. Sin red ni usos de Claude.

Para qué: Google recomienda dar a la vez el mapa entero y un canal con los últimos cambios, y avisar de ellos por WebSub
(developers.google.com/search/blog/2014/10/best-practices-for-xml-sitemaps-rssatom, leído el 23/12/2026). Entran solo
páginas de sitemap.xml, con el título y la descripción que ya tienen, y con la fecha de fechas.py.

Uso: novedades.py [--raiz .]      escribe novedades.xml (el mismo contenido si nada ha cambiado)
"""
import argparse
import datetime as dt
import html
import os
import re
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

import fechas

BASE = "https://grupoavanzaconsultores.es/"
FICHERO = "novedades.xml"
HUB = "https://pubsubhubbub.appspot.com/"
CUANTAS = 60
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def ficha(pagina):
    """(idioma, título, descripción) tal como los da la página. ValueError si le falta alguno."""
    idioma = re.search(r'<html[^>]*\blang="([\w-]+)"', pagina)
    titulo = re.search(r"<title>(.*?)</title>", pagina, re.S)
    descripcion = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', pagina)
    if not (idioma and titulo and titulo[1].strip() and descripcion and descripcion[1].strip()):
        raise ValueError("sin idioma, título o descripción")
    limpio = [re.sub(r"\s+", " ", html.unescape(x)).strip() for x in (titulo[1], descripcion[1])]
    return idioma[1], limpio[0].split(" | ")[0], limpio[1]


def canal(raiz, cuantas=CUANTAS):
    mapa = ET.parse(os.path.join(raiz, "sitemap.xml")).getroot()
    direcciones = [n.text.strip() for n in mapa.findall("s:url/s:loc", NS)]
    ficheros = {(u[len(BASE):] or "index.html"): u for u in direcciones if u.startswith(BASE)}
    momentos = fechas.momentos(raiz, list(ficheros))
    orden = sorted(momentos, key=lambda f: (dt.datetime.fromisoformat(momentos[f]), f), reverse=True)[:cuantas]
    if not orden:
        raise ValueError("ninguna página del mapa tiene historia")
    lineas = ['<?xml version="1.0" encoding="utf-8"?>',
              '<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="es">',
              "<title>Grupo Avanza Consultores: páginas nuevas y actualizadas</title>",
              f"<id>{BASE}{FICHERO}</id>",
              f'<link rel="alternate" type="text/html" href="{BASE}"/>',
              f'<link rel="self" type="application/atom+xml" href="{BASE}{FICHERO}"/>',
              f'<link rel="hub" href="{HUB}"/>',
              f"<updated>{momentos[orden[0]]}</updated>",
              f"<author><name>Grupo Avanza Consultores</name><uri>{BASE}</uri></author>"]
    for f in orden:
        with open(os.path.join(raiz, f), encoding="utf-8") as g:
            try:
                idioma, titulo, descripcion = ficha(g.read())
            except ValueError as e:
                raise ValueError(f"{f}: {e}") from None
        u = ficheros[f]
        lineas.append(f"<entry xml:lang={quoteattr(idioma)}><title>{escape(titulo)}</title>"
                      f'<link rel="alternate" type="text/html" hreflang={quoteattr(idioma)} href={quoteattr(u)}/>'
                      f"<id>{escape(u)}</id><updated>{momentos[f]}</updated><summary>{escape(descripcion)}</summary></entry>")
    texto = "\n".join(lineas + ["</feed>", ""])
    ET.fromstring(texto.encode("utf-8"))            # si no es XML válido, no se escribe
    return texto


def escribe(raiz):
    """True si el canal cambia."""
    ruta, nuevo = os.path.join(raiz, FICHERO), canal(raiz)
    try:
        with open(ruta, encoding="utf-8", newline="") as f:
            if f.read() == nuevo:
                return False
    except FileNotFoundError:
        pass
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        f.write(nuevo)
    return True


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raiz", default=".")
    print(FICHERO, "cambia" if escribe(ap.parse_args().raiz) else "ya al día")
