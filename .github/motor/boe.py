#!/usr/bin/env python3
"""Vigilancia del BOE para las páginas de grupoavanzaconsultores.es, sin usos de Claude.

1. Saca de cada página las normas que cita: por número («Ley 35/2006», «Orden HAC/623/2026»,
   también en inglés, «Royal Decree 439/2007»), por sigla («LIRPF»), por nombre («Ley General
   Tributaria», «Código Civil») y por enlace a boe.es («BOE-A-2006-20764»).
2. Para cada norma pide al BOE (API de datos abiertos, legislación consolidada) su ficha: comprueba que el
   identificador es de verdad esa norma (el título del BOE empieza por ella; si hay dos normas con el mismo
   número, error de ambigüedad) y lee su fecha de última actualización y si está derogada.
3. Compara con la ejecución anterior (estado en la caché de GitHub Actions). Si una norma citada ha cambiado,
   sale en rojo con las páginas que la citan, y sigue en rojo cada día hasta que se marque como revisada
   (`gh workflow run boe.yml -f revisado="Ley 35/2006"`).

También sale en rojo si el BOE no contesta, si una cita no se puede identificar o si se ha perdido el estado
anterior: un verde tiene que significar que todo lo citado está vigilado y sin cambios.
Los documentos sin texto consolidado se controlan en el XML del diario: fecha, texto, metadatos y referencias
posteriores. Los de DOCUMENTOS_XML llevan comprobado su título; otro que la web enlace por su BOE-A sale en rojo con
su título hasta que alguien confirma que es ese y lo marca como revisado. Un fallo de esa fuente también da error.

Con cola (vigia.py, pieza «sumario»), lee además cada día la sección I del sumario del BOE: avisa de lo que modifica
una norma citada o toca los temas de la web, sin esperar a que salga su texto consolidado.
Solo biblioteca estándar de Python.
"""
import argparse
import glob
import hashlib
import html as htmlmod
import json
from datetime import date, timedelta
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

API = "https://www.boe.es/datosabiertos/api/legislacion-consolidada"

# Sigla o nombre -> norma. Solo equivalencias fijas; el identificador siempre se comprueba en el BOE.
ALIAS = {
    "LIRPF": "Ley 35/2006", "Ley del IRPF": "Ley 35/2006", "Ley del Impuesto sobre la Renta de las Personas Físicas": "Ley 35/2006",
    "RIRPF": "Real Decreto 439/2007", "Reglamento del IRPF": "Real Decreto 439/2007",
    "Reglamento del Impuesto sobre la Renta de las Personas Físicas": "Real Decreto 439/2007",
    "LIVA": "Ley 37/1992", "Ley del IVA": "Ley 37/1992", "Ley del Impuesto sobre el Valor Añadido": "Ley 37/1992",
    "RIVA": "Real Decreto 1624/1992", "Reglamento del IVA": "Real Decreto 1624/1992",
    "Reglamento del Impuesto sobre el Valor Añadido": "Real Decreto 1624/1992",
    "LGT": "Ley 58/2003", "Ley General Tributaria": "Ley 58/2003",
    "LIS": "Ley 27/2014", "Ley del Impuesto sobre Sociedades": "Ley 27/2014",
    "LISD": "Ley 29/1987", "Ley del Impuesto sobre Sucesiones y Donaciones": "Ley 29/1987",
    "RISD": "Real Decreto 1629/1991", "Reglamento del Impuesto sobre Sucesiones y Donaciones": "Real Decreto 1629/1991",
    "Reglamento del ISD": "Real Decreto 1629/1991",
    "LITPAJD": "Real Decreto Legislativo 1/1993",
    "Ley del Impuesto sobre el Patrimonio": "Ley 19/1991",
    "TRLRHL": "Real Decreto Legislativo 2/2004", "Ley de Haciendas Locales": "Real Decreto Legislativo 2/2004",
    "Ley Reguladora de las Haciendas Locales": "Real Decreto Legislativo 2/2004",
    "LIRNR": "Real Decreto Legislativo 5/2004", "TRLIRNR": "Real Decreto Legislativo 5/2004",
    "Ley del Impuesto sobre la Renta de no Residentes": "Real Decreto Legislativo 5/2004",
    "LGSS": "Real Decreto Legislativo 8/2015", "TRLGSS": "Real Decreto Legislativo 8/2015",
    "Ley General de la Seguridad Social": "Real Decreto Legislativo 8/2015",
    "Estatuto de los Trabajadores": "Real Decreto Legislativo 2/2015",
    "LSC": "Real Decreto Legislativo 1/2010", "Ley de Sociedades de Capital": "Real Decreto Legislativo 1/2010",
    "Ley Concursal": "Real Decreto Legislativo 1/2020",
    "LETA": "Ley 20/2007", "Estatuto del Trabajo Autónomo": "Ley 20/2007",
    "RGAT": "Real Decreto 1065/2007", "RGR": "Real Decreto 939/2005", "Reglamento General de Recaudación": "Real Decreto 939/2005",
    "LPAC": "Ley 39/2015", "Código Civil": "Código Civil", "Código de Comercio": "Código de Comercio",
}
# Identificadores conocidos (todos se comprueban contra el título del BOE en cada ejecución).
SEMILLA = {
    "Ley 35/2006": "BOE-A-2006-20764", "Real Decreto 439/2007": "BOE-A-2007-6820",
    "Ley 37/1992": "BOE-A-1992-28740", "Real Decreto 1624/1992": "BOE-A-1992-28925",
    "Ley 58/2003": "BOE-A-2003-23186", "Ley 27/2014": "BOE-A-2014-12328",
    "Ley 29/1987": "BOE-A-1987-28141", "Real Decreto Legislativo 1/1993": "BOE-A-1993-25359",
    "Real Decreto Legislativo 2/2004": "BOE-A-2004-4214", "Real Decreto Legislativo 5/2004": "BOE-A-2004-4527",
    "Real Decreto Legislativo 8/2015": "BOE-A-2015-11724", "Real Decreto Legislativo 2/2015": "BOE-A-2015-11430",
    "Real Decreto Legislativo 1/2010": "BOE-A-2010-10544", "Ley 20/2007": "BOE-A-2007-13409",
    "Real Decreto 1065/2007": "BOE-A-2007-15984", "Real Decreto 939/2005": "BOE-A-2005-14803",
    "Ley 39/2015": "BOE-A-2015-10565",
    "Ley 5/2022": "BOE-A-2022-3712",
    "Ley 14/2010": "BOE-A-2010-20014", "Ley 6/2014": "BOE-A-2014-9626",
    "Ley 7/1985": "BOE-A-1985-5392",
    "Ley 10/2010": "BOE-A-2010-6737", "Ley 19/2003": "BOE-A-2003-13471",
    "Código Civil": "BOE-A-1889-4763", "Código de Comercio": "BOE-A-1885-6627",
}
# Emisor que tiene que tener la norma (departamento del BOE).
DEPARTAMENTO_ESPERADO = {
    "Ley 5/2026": "valenciana", "Ley 13/1997": "valenciana",
    "Ley 14/2010": "valenciana", "Ley 6/2014": "valenciana",
    "Ley 7/1985": "jefatura del estado",
}
# Normas cuyo título del BOE no empieza por su nombre corto: se comprueba este comienzo.
TITULO_ESPERADO = {
    "Código Civil": "Real Decreto de 24 de julio de 1889",
    "Código de Comercio": "Real Decreto de 22 de agosto de 1885",
}
# Normas con el mismo número que otra (estatal y autonómica, por ejemplo): lo que tiene que decir su título
# para ser la que citan las páginas (comprobado en el contexto de cada cita).
TITULO_CONTIENE = {
    # Contexto de licencia-de-actividad-cambio-de-titularidad.html; BOE leído el 28/10/2026.
    "Ley 14/2010": "espectáculos públicos",
    "Ley 6/2014": "control ambiental de actividades",
    "Ley 7/1985": "bases del régimen local",
    "Ley 12/2002": "concierto económico",      # art. 25: Concierto con el País Vasco (no la del transporte por cable)
    "Ley 14/2013": "emprendedores",            # art. 18: legalización de libros (no la valenciana de 26/12/2013)
    "Ley 13/1997": "tramo autonómico",         # Generalitat Valenciana
    "Ley 28/1990": "convenio económico",       # Navarra
    "Ley 22/2009": "financiación",
    "Ley 10/2010": "blanqueo de capitales",    # de 28 de abril (titularidad real; guías de SL con socios extranjeros)
    "Ley 19/2003": "movimientos de capitales", # de 4 de julio (inversiones exteriores; mismas guías)
    "Ley 5/2022": "asimetrías híbridas",       # de 9 de marzo: su disposición final cuarta da la DA 18.ª LGT vigente (modelo 720)
}
# Documentos sin texto consolidado propio: se vigilan en el XML oficial del diario.
# Identidad y emisor comprobados el 24/10/2026. Se incluyen texto, metadatos y
# analisis (correcciones, modificaciones y referencias posteriores) en la huella.
# No se usa esta via como alternativa silenciosa para una cita desconocida.
DOCUMENTOS_XML = {
    "BOE-A-2024-18114": ("Sentencia de 15 de julio de 2024,", "1004/2015", "tribunal supremo"),
    "BOE-A-2026-13573": ("Orden HAC/623/2026,", "3316/2010", "hacienda"),
    "BOE-A-2026-19632": ("Sentencia de 8 de julio de 2026,", "1155/2024", "tribunal supremo"),
    "BOE-A-2026-8284": ("Real Decreto 316/2026,", "1155/2024", "presidencia"),
    "BOE-A-2023-25416": ("Orden HFP/1338/2023,", "modelo 151", "hacienda"),
    "BOE-A-2023-17429": ("Orden HFP/886/2023,", "modelo 721", "hacienda"),
    "BOE-A-2025-11959": ("Ley 5/2025, de 30 de mayo,", "generalitat", "valenciana"),
    "BOE-A-2026-19331": ("Ley 5/2026, de 31 de julio,", "generalitat", "valenciana"),
    # Identidad y emisor contrastados en el diario BOE el 24/11/2026.
    "BOE-A-2008-18633": (
        "Denuncia del Convenio entre España y Dinamarca", "doble imposición",
        "ministerio de asuntos exteriores y de cooperación",
    ),
    "BOE-A-2026-23755": (
        "Resolución de 12 de noviembre de 2026, del Congreso de los Diputados,",
        "acuerdo de convalidación del real decreto-ley 29/2026,", "cortes generales",
    ),
    "BOE-A-2014-12327": (
        "Ley 26/2014, de 27 de noviembre,", "otras normas tributarias", "jefatura del estado",
    ),
    "BOE-A-2024-1772": (
        "Orden HAC/56/2024, de 25 de enero,", "modelos de autoliquidación 123, 210, 216",
        "ministerio de hacienda",
    ),
}
CITAS_XML = {
    "Orden HAC/623/2026": "BOE-A-2026-13573",
    "Orden HFP/1338/2023": "BOE-A-2023-25416",
    "Orden HFP/886/2023": "BOE-A-2023-17429",
    "Ley 5/2025": "BOE-A-2025-11959",
    "Ley 5/2026": "BOE-A-2026-19331",
    "Ley 26/2014": "BOE-A-2014-12327",
    "Orden HAC/56/2024": "BOE-A-2024-1772",
}
SEMILLA.update(CITAS_XML)
SEMILLA["Ley Orgánica 4/2000"] = "BOE-A-2000-544"

TIPOS = r"(Ley Orgánica|Real Decreto-ley|Real Decreto Legislativo|Real Decreto|Decreto Legislativo|Decreto-ley|Decreto|Ley)"
INGLES = {"Organic Law": "Ley Orgánica", "Royal Decree-Law": "Real Decreto-ley",
          "Royal Legislative Decree": "Real Decreto Legislativo", "Royal Decree": "Real Decreto", "Law": "Ley"}
RX_NORMA = re.compile(r"\b" + TIPOS + r"\s+(\d{1,4})/(\d{4})", re.I)
RX_INGLES = re.compile(r"\b(Organic Law|Royal Decree-Law|Royal Legislative Decree|Royal Decree|Law)\s+(\d{1,4})/(\d{4})")
RX_ORDEN = re.compile(r"\bOrden\s+([A-Z]{2,5})/(\d{1,5})/(\d{4})")
RX_ID = re.compile(r"BOE-A-\d{4}-\d+")
RX_ALIAS = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(ALIAS, key=len, reverse=True)) + r")\b")


def canon_tipo(t):
    for c in ("Ley Orgánica", "Real Decreto-ley", "Real Decreto Legislativo", "Real Decreto", "Decreto Legislativo",
              "Decreto-ley", "Decreto", "Ley"):
        if t.lower() == c.lower():
            return c
    return t


def normaliza_html(s):
    """Texto plano de la página, con los href conservados (para los enlaces BOE-A)."""
    hrefs = " ".join(re.findall(r'href="([^"]*boe\.es[^"]*)"', s))
    s = re.sub(r"<(script|style)\b.*?</\1>", " ", s, flags=re.S | re.I)
    # Las etiquetas de bloque separan palabras («…201</li><li>Organic Law…»); las de línea, no.
    s = re.sub(r"</?(?:p|div|li|ul|ol|h[1-6]|td|th|tr|table|br|dd|dt|dl|section|article|header|footer|nav|aside|figure|figcaption|blockquote|main)\b[^>]*>", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = htmlmod.unescape(s).replace(" ", " ").replace(" ", " ")
    s = re.sub(r"[‐‑‒–—]", "-", s)
    return re.sub(r"[ \t]+", " ", s) + " " + hrefs


class SinRespuesta(Exception):
    pass


FALLOS_RED = [0]
DIAS_SIN_BOE = 3


def pide(url, formato="json"):
    if FALLOS_RED[0] >= 3:
        raise SinRespuesta("el BOE no contesta (tres fallos de red seguidos)")
    req = urllib.request.Request(url, headers={"Accept": "application/json" if formato == "json" else "application/xml", "User-Agent": "AvanzaVigilanciaBOE/1.0"})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                FALLOS_RED[0] = 0
                datos = r.read()
                return json.loads(datos.decode("utf-8")) if formato == "json" else datos
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500:
                raise LookupError(f"{e.code}")
            ultimo = e
        except Exception as e:
            ultimo = e
        if i < 2:
            time.sleep(5 * (i + 1))
    FALLOS_RED[0] += 1
    raise SinRespuesta(f"{url}: {ultimo}")


def busca(nodo, claves):
    if isinstance(nodo, dict):
        for k, v in nodo.items():
            if any(c in k.lower() for c in claves):
                if isinstance(v, (str, int)):
                    return str(v)
                if isinstance(v, dict) and isinstance(v.get("texto"), str):
                    return v["texto"]
        for v in nodo.values():
            r = busca(v, claves)
            if r:
                return r
    elif isinstance(nodo, list):
        for v in nodo:
            r = busca(v, claves)
            if r:
                return r
    return None


def lista_resultados(datos):
    if isinstance(datos, dict):
        for k in ("data", "items", "resultados", "results"):
            if isinstance(datos.get(k), list):
                return datos[k]
        for v in datos.values():
            r = lista_resultados(v)
            if r:
                return r
    if isinstance(datos, list) and datos and isinstance(datos[0], dict):
        return datos
    return []


def es_esa_norma(norma, titulo):
    t = re.sub(r"\s+", " ", titulo).strip().lower()
    esperado = TITULO_ESPERADO.get(norma, norma).lower()
    if not (t.startswith(esperado + ",") or t.startswith(esperado + " ")):
        return False
    return TITULO_CONTIENE.get(norma, "") in t


def ficha_xml(boe_id):
    """Ficha vigilable del diario BOE: nunca convierte una respuesta incompleta en verde."""
    url = f"https://www.boe.es/diario_boe/xml.php?id={boe_id}"
    try:
        raiz = ET.fromstring(pide(url, formato="xml"))
    except ET.ParseError as e:
        raise LookupError(f"XML del diario no valido: {e}") from e
    meta, texto, analisis = (raiz.find(x) for x in ("metadatos", "texto", "analisis"))
    if raiz.tag != "documento" or meta is None or texto is None or analisis is None:
        raise LookupError("XML del diario incompleto: faltan documento/metadatos/texto/analisis")
    def campo(nombre):
        nodo = meta.find(nombre)
        return " ".join("".join(nodo.itertext()).split()) if nodo is not None else ""
    titulo, departamento = campo("titulo"), campo("departamento")
    comienzo, contiene, emisor = DOCUMENTOS_XML.get(boe_id, ("", "", ""))
    if (not titulo or not departamento or not RX_ID.fullmatch(boe_id) or campo("identificador") != boe_id or not titulo.startswith(comienzo)
            or contiene not in titulo.lower() or emisor not in departamento.lower()):
        raise LookupError(f"identidad del XML no coincide con {boe_id}: {titulo[:100]} / {departamento}")
    fecha = raiz.get("fecha_actualizacion", "")
    if not re.fullmatch(r"[0-9]{14}", fecha) or not "".join(texto.itertext()).strip():
        raise LookupError("XML sin fecha de actualizacion valida o sin texto")
    flags = {k: campo(k).upper() for k in ("estatus_derogacion", "vigencia_agotada", "judicialmente_anulada")}
    if any(v not in ("S", "N") for v in flags.values()):
        raise LookupError("XML sin indicadores completos de vigencia/derogacion/anulacion")
    contenido = "\n".join(ET.canonicalize(ET.tostring(n, encoding="unicode"), strip_text=True)
                          for n in (meta, texto, analisis))
    return {"titulo": titulo, "actualizacion": fecha, "departamento": departamento,
            "derogada": flags["estatus_derogacion"] == "S", "agotada": flags["vigencia_agotada"] == "S",
            "anulada": flags["judicialmente_anulada"] == "S",
            "huella": hashlib.sha256(contenido.encode("utf-8")).hexdigest(),
            "fuente": url, "crudo": {"identificador": boe_id, "fecha_actualizacion": fecha}}


def ficha(boe_id):
    if boe_id in DOCUMENTOS_XML:
        return ficha_xml(boe_id)
    try:
        datos = pide(f"{API}/id/{boe_id}/metadatos")
    except LookupError as e:
        if str(e) != "404" or not RX_ID.fullmatch(boe_id):
            raise
        return ficha_xml(boe_id)
    return {
        "titulo": busca(datos, ["titulo"]) or "",
        "actualizacion": busca(datos, ["fecha_actualizacion"]) or "",
        "departamento": busca(datos, ["departamento"]) or "",
        "derogada": (busca(datos, ["estatus_derogacion"]) or "").upper() in ("S", "SI", "TRUE", "1"),
        "agotada": (busca(datos, ["vigencia_agotada"]) or "").upper() in ("S", "SI", "TRUE", "1"),
        "crudo": datos,
    }


def resuelve(norma):
    """Identificador de una norma citada por número. Devuelve (id, None) o (None, motivo)."""
    halladas = {}
    for q in (f'titulo:"{norma}"', f'"{norma}"'):
        consulta = json.dumps({"query": {"query_string": {"query": q}}})
        datos = pide(f"{API}?query={urllib.parse.quote(consulta)}&limit=50")
        for item in lista_resultados(datos):
            ident = busca(item, ["identificador"]) or ""
            titulo = busca(item, ["titulo"]) or ""
            if RX_ID.fullmatch(ident) and es_esa_norma(norma, titulo):
                halladas[ident] = titulo
        if halladas:
            break
    if len(halladas) > 1:
        return None, "ambigua, hay varias normas con ese número: " + " | ".join(
            f"{i} «{t[:70]}»" for i, t in sorted(halladas.items()))
    if halladas:
        return next(iter(halladas)), None
    return None, "no aparece en la legislación consolidada del BOE"



# Solo cuenta un ID que figure en un enlace oficial de la misma página.
ELI = {
    "/eli/es/o/2007/10/11/eha3020": "BOE-A-2007-18191",
    "/eli/es/o/2026/06/26/hac652": "BOE-A-2026-14011",
}


def enlaces_boe(s):
    ids = set()
    for href in re.findall(r"""\bhref\s*=\s*['"]([^'"]+)['"]""", s, re.I):
        url = urllib.parse.urlsplit(htmlmod.unescape(href))
        if url.hostname not in ("boe.es", "www.boe.es") or url.scheme not in ("http", "https"):
            continue
        for ident in urllib.parse.parse_qs(url.query).get("id", []):
            if RX_ID.fullmatch(ident):
                ids.add(ident)
        ruta = url.path.rstrip("/").removesuffix("/con")
        if ruta in ELI:
            ids.add(ELI[ruta])
    return ids


def id_en_paginas(clave, paginas, enlaces, por_id):
    """La misma norma debe quedar identificada sin conflicto en todas las páginas."""
    encontrados = set()
    for pagina in paginas:
        candidatos = {i for i in enlaces.get(pagina, ()) if i in por_id
                      and es_esa_norma(clave, por_id[i]["ficha"]["titulo"])}
        if len(candidatos) != 1:
            return None
        encontrados.update(candidatos)
    return next(iter(encontrados)) if len(encontrados) == 1 else None


SUFIJO = r"(?:bis(?!\s*\d)|ter|qu[áa]ter|quinquies|sexies|septies|octies|novies|decies)"
NUM = r"\d+(?:\.\d+)*(?:\s*" + SUFIJO + r"\b(?:\.\d+)*)?"
RX_ARTS = re.compile(
    r"(?:\b(?:arts?|artículos?|articles?|artikel|стать[ияею]|ст)\.?|§{1,2})\s*"
    r"(" + NUM + r"(?:\s*(?:[,;–—-]|\ba\b|\bal\b|\by\b|\be\b|\bund\b|\bbis\b|\bto\b|\band\b|\bet\b|à|и|по)"
    r"\s*" + NUM + r")*)", re.I)


def cita_bloque(texto, ident, bloque, norma=""):
    if re.search(re.escape(ident) + r"(?:&[^\s#]*)?#" + re.escape(bloque["id"]) + r"(?![\w-])", texto, re.I):
        return True
    def corresponde(fin):
        if not norma:
            return True
        resto = re.sub(r"^\s*(?:de la|del|de)\s+", "", texto[fin:], flags=re.I)
        otra = RX_NORMA.match(resto) or RX_ALIAS.match(resto)
        if not otra:
            return True
        clave = ALIAS.get(otra[0], otra[0])
        return SEMILLA.get(clave) == ident or es_esa_norma(clave, norma + ",")

    titulo = bloque["titulo"].strip()
    articulo = re.match(r"Art[ií]culo\s+(\d+)\b\s*(" + SUFIJO + r")?", titulo, re.I)
    if not articulo:
        rotulo = titulo.split(".", 1)[0].strip()
        return bool(rotulo and any(corresponde(m.end()) for m in
                                    re.finditer(r"\b" + re.escape(rotulo) + r"\b", texto, re.I)))
    numero, sufijo = int(articulo[1]), (articulo[2] or "").lower().replace("á", "a")
    for m in RX_ARTS.finditer(texto):
        if not corresponde(m.end()):
            continue
        lista = re.sub(r"(?:\.\d+)+", "", m[1].lower().replace("á", "a"))
        for n in re.finditer(r"(\d+)\s*(" + SUFIJO + r")?", lista):
            if numero == int(n[1]) and (n[2] or "") == sufijo:
                return True
        for a, b in re.findall(r"(\d+)\s*(?:-|–|—|a|al|bis|to|à|по)\s*(\d+)", lista, re.I):
            if int(a) <= numero <= int(b):
                return True
    return False


def alcance(raiz, ident, paginas, antes, norma=""):
    """Qué artículos, disposiciones o anexos han cambiado desde «antes» y qué páginas los citan, en texto. Es una ayuda para
    quien revisa: una cita escrita de otra forma puede no localizarse, así que no sirve para dar nada por bueno."""
    datos = pide(f"{API}/id/{ident}/texto/indice")
    grupos = datos.get("data") if isinstance(datos, dict) else None
    if isinstance(grupos, dict):
        grupos = [grupos]
    if not isinstance(grupos, list) or not grupos:
        raise LookupError("índice BOE sin datos")
    bloques = []
    for grupo in grupos:
        lista = grupo.get("bloque") if isinstance(grupo, dict) else None
        if not isinstance(lista, list) or not lista:
            raise LookupError("índice BOE sin bloques")
        for b in lista:
            if (not isinstance(b, dict) or not b.get("id") or not isinstance(b.get("titulo"), str)
                    or not re.fullmatch(r"\d{8}", str(b.get("fecha_actualizacion", "")))):
                raise LookupError("bloque del BOE incompleto")
            fecha = str(b["fecha_actualizacion"])
            date.fromisoformat(fecha[:4] + "-" + fecha[4:6] + "-" + fecha[6:])
            # La resolución del índice es diaria. Se incluye el día inicial por precaución.
            if fecha >= antes[:8]:
                bloques.append(b)
    detalle = []
    for b in bloques:
        titulo = b["titulo"].strip()
        if not re.match(r"(?:art[ií]culo\b|disposici[oó]n\b|anexo\b)", titulo, re.I):
            continue
        citan = []
        for pagina in sorted(paginas):
            with open(os.path.join(raiz, pagina), encoding="utf-8") as f:
                html = f.read()
            if cita_bloque(normaliza_html(html), ident, b, norma):
                citan.append(pagina)
        detalle.append(f"{titulo} ({b['fecha_actualizacion']}): " + (", ".join(citan) or "sin cita localizada"))
    return "; ".join(detalle) or "ninguno en artículos, disposiciones o anexos, según el índice del BOE"


TEMAS = re.compile(
    r"\b(?:IRPF|IVA|IRNR|impuesto sobre (?:la renta de las personas f[ií]sicas|el valor a[nñ]adido|"
    r"sociedades|el patrimonio|sucesiones y donaciones)|no residentes?|patrimonio|sucesiones|"
    r"(?<!comunidad )(?<!comunidades )(?<!ciudad )(?<!ciudades )aut[oó]nom[oa]s?|seguridad social|extranjer(?:[ií]a|os)|causas? de disoluci[oó]n)\b", re.I)


def items(nodo):
    if isinstance(nodo, list):
        for hijo in nodo:
            yield from items(hijo)
    elif isinstance(nodo, dict):
        if "identificador" in nodo or "url_xml" in nodo or "url_html" in nodo:
            yield nodo
        else:
            for hijo in nodo.values():
                yield from items(hijo)


def sumario(cola, raiz):
    hoy = cola.hoy.strftime("%Y%m%d")
    estado = cola.pieza("sumario")
    dias = set(estado.get("pendientes", []))
    completo = estado.get("completo")
    if completo != hoy:
        # Un domingo puede tener BOE extraordinario que aún no ha salido: hoy domingo no entra; lo recupera el lunes.
        if cola.hoy.isoweekday() != 7:
            dias.add(hoy)
        # Se recuperan todos los días que el flujo no llegó a mirar, domingos incluidos (números extraordinarios).
        if completo:
            dia = date.fromisoformat(completo[:4] + "-" + completo[4:6] + "-" + completo[6:]) + timedelta(days=1)
            while dia < cola.hoy:
                dias.add(dia.strftime("%Y%m%d"))
                dia += timedelta(days=1)
            # Un 404 en domingo es lo normal: no hubo BOE. Por si fue un fallo suyo, el martes y el miércoles se repite.
            if cola.hoy.isoweekday() in (2, 3):
                dias.add((cola.hoy - timedelta(days=cola.hoy.isoweekday())).strftime("%Y%m%d"))
    if not dias:
        return
    fallos = []
    for fecha in sorted(dias):
        try:
            sumario_fecha(cola, raiz, fecha)
        except Exception as exc:  # un fallo de un día no pierde los demás: queda pendiente y el flujo sale en rojo
            fallos.append((fecha, f"{type(exc).__name__}: {exc}"))
        else:
            estado["completo"] = max(estado.get("completo", ""), fecha)
    estado["pendientes"] = [f for f, _ in fallos]
    if fallos:
        raise LookupError(f"Sumarios pendientes de recuperar: {fallos}")


def nombres_vigilados(citas, previo):
    """Los nombres por los que una referencia sin ID puede hablar de lo que la web vigila: los citados y, de una norma que
    solo se enlaza por su BOE-A, el de SEMILLA o el principio de su título oficial («Ley 35/2006»). Si de alguna no se
    puede saber, falla: el día queda pendiente y en rojo, no por mirado."""
    nombres = {c for c in citas if not RX_ID.fullmatch(c)}
    titulos = {v["id"]: v.get("titulo") for v in previo.values() if isinstance(v, dict) and v.get("id")}
    for ident in set(citas) - nombres:
        propios = {n for n, i in SEMILLA.items() if i == ident}
        if not propios:
            propio = (titulos.get(ident) or ficha(ident)["titulo"] or "").split(",")[0].strip()
            if not propio:
                raise LookupError(f"sin título para {ident}")
            propios = {propio}
        nombres |= propios
    return nombres


def sumario_fecha(cola, raiz, fecha):
    domingo = date.fromisoformat(fecha[:4] + "-" + fecha[4:6] + "-" + fecha[6:]).isoweekday() == 7
    try:
        datos = pide("https://www.boe.es/datosabiertos/api/boe/sumario/" + fecha)["data"]["sumario"]
    except LookupError as exc:
        # Domingo sin número extraordinario: el BOE contesta 404 y no hay nada que leer. Cualquier otro fallo, pendiente.
        if domingo and str(exc) == "404":
            return
        raise
    if datos["metadatos"]["fecha_publicacion"] != fecha or not datos["diario"]:
        raise LookupError("sumario sin diario o con fecha incorrecta")
    citas = citas_de(raiz)
    ids = {SEMILLA.get(c, c) for c in citas}
    nombres = {n for n in ids if not RX_ID.fullmatch(n)}
    consultados, previo, vigilados = {}, {}, None
    if os.path.isfile("boe-estado.json"):
        with open("boe-estado.json", encoding="utf-8") as f:
            previo = json.load(f)
        for nombre in nombres:
            if RX_ID.fullmatch(str((previo.get(nombre) or {}).get("id"))):
                ids.add(previo[nombre]["id"])
    else:
        anota("notice", "Sumario sin boe-estado.json: cada referencia se coteja por el título que da el BOE.")
    vistos = set()
    for diario in datos["diario"]:
        if not diario.get("seccion"):
            raise LookupError("diario sin secciones")
        for seccion in diario["seccion"]:
            if str(seccion["codigo"]) != "1":
                continue
            entradas = list(items(seccion))
            if not entradas:
                raise LookupError("sección I vacía")
            for item in entradas:
                ident = item["identificador"]
                if ident in vistos:
                    continue
                if not RX_ID.fullmatch(ident):
                    raise LookupError("identificador de disposición no válido")
                xml = ET.fromstring(pide("https://www.boe.es/diario_boe/xml.php?id=" + ident, formato="xml"))
                texto = " ".join(" ".join(xml.find("texto").itertext()).split())
                titulo = " ".join(xml.findtext("metadatos/titulo", "").split())
                if (not texto or not titulo or xml.findtext("metadatos/identificador") != ident
                        or xml.findtext("metadatos/fecha_publicacion") != fecha
                        or titulo != " ".join(item["titulo"].split())):
                    raise LookupError(f"diario incompleto o distinto del sumario: {ident}")
                vistos.add(ident)
                causas = set()
                for ref in xml.findall(".//anteriores/anterior"):
                    if re.search("modifica|prorroga|deroga|ampl[ií]a|sustituye|a[nñ]ade", ref.findtext("palabra", ""), re.I):
                        anterior = ref.get("referencia", "")
                        borm = re.fullmatch(r"BORM-s-[0-9]{4}-[0-9]+", anterior)
                        if anterior.strip() == "---" or borm:
                            # El BORM usa su propio identificador. Como con «---», se coteja por nombre.
                            # Ante la duda, avisa: basta que el nombre citado en la web aparezca en la referencia.
                            nombrada = " ".join(ref.findtext("texto", "").split())
                            if borm and not nombrada:
                                raise LookupError(f"referencia incompleta: {ident}")
                            if vigilados is None:
                                vigilados = nombres_vigilados(citas, previo)
                            causas.update(n for n in vigilados
                                          if re.search(r"\b" + re.escape(n) + r"(?![\w/])", nombrada, re.I))
                            continue
                        if not RX_ID.fullmatch(anterior):
                            raise LookupError(f"referencia incompleta: {ident}")
                        if anterior not in ids and nombres:
                            if anterior not in consultados:
                                consultados[anterior] = ficha(anterior)["titulo"]
                            if any(es_esa_norma(n, consultados[anterior]) for n in nombres):
                                ids.add(anterior)
                        if anterior in ids:
                            causas.add(anterior)
                materias = " ".join(" ".join(n.itertext())
                                    for n in xml.findall("analisis/materias/materia"))
                for m in TEMAS.finditer(titulo + " " + materias):
                    causas.add(m[0].lower())
                if causas:
                    cola.aviso("NORMA", f"{ident} · {', '.join(sorted(causas))} · {titulo}",
                               "https://www.boe.es/diario_boe/txt.php?id=" + ident,
                               fuente="sumario:" + fecha, clave="SUMARIO|" + ident)
    if not vistos:
        raise LookupError("falta la sección I del sumario")
    cola.revisada("sumario:" + fecha)


def citas_de(raiz, enlaces=None):
    citas = {}
    for ruta in sorted(glob.glob(os.path.join(raiz, "*.html"))):
        pagina = os.path.basename(ruta)
        if pagina in ("404.html", "gracias.html"):
            continue
        with open(ruta, encoding="utf-8") as f:
            original = f.read()
        texto = normaliza_html(original)
        claves = enlaces_boe(original)
        if enlaces is not None:
            enlaces[pagina] = claves.copy()
        claves |= {f"{canon_tipo(m.group(1))} {m.group(2)}/{m.group(3)}" for m in RX_NORMA.finditer(texto)}
        claves |= {f"{INGLES[m.group(1)]} {m.group(2)}/{m.group(3)}" for m in RX_INGLES.finditer(texto)}
        claves |= {f"Orden {m.group(1)}/{m.group(2)}/{m.group(3)}" for m in RX_ORDEN.finditer(texto)}
        claves |= {ALIAS[m.group(1)] for m in RX_ALIAS.finditer(texto)}
        claves |= {m.group(0) for m in RX_ID.finditer(texto)}
        for c in claves:
            citas.setdefault(c, set()).add(pagina)
    return citas


def anota(nivel, texto):
    t = texto.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::{nivel}::{t}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raiz", default=".")
    ap.add_argument("--estado", default="boe-estado.json")
    ap.add_argument("--revisado", default="",
                    help="normas ya revisadas (nombre o BOE-A), separadas por «;»; «todo» para todas")
    ap.add_argument("--pendientes-desde", default="",
                    help="AAAAMMDD: las normas actualizadas desde esa fecha quedan pendientes de revisión (en rojo) "
                         "hasta que se marquen como revisadas; para cuando no consta que se revisaran")
    ap.add_argument("--inicial", action="store_true",
                    help="no hay estado anterior a propósito (primera ejecución): se toma como punto de partida")
    a = ap.parse_args()

    enlaces = {}
    citas = citas_de(a.raiz, enlaces)
    previo = {}
    if os.path.isfile(a.estado):
        with open(a.estado, encoding="utf-8") as f:
            previo = json.load(f)
    revisado = {x.strip() for x in a.revisado.split(";") if x.strip()}

    errores, cambios, avisos, sin_red = [], [], [], []
    pendientes = {}
    por_id = {}  # BOE-A -> {"claves": set, "paginas": set, "ficha": dict}
    previo_por_id = {v.get("id"): v for v in previo.values() if isinstance(v, dict) and v.get("id")}

    for clave, paginas in sorted(citas.items(), key=lambda par: (not RX_ID.fullmatch(par[0]), par[0])):
        candidatos = [clave] if RX_ID.fullmatch(clave) else [SEMILLA.get(clave), "BUSCAR"]
        guardado = None if RX_ID.fullmatch(clave) else (previo.get(clave) or {}).get("id")
        hallado, motivo = None, ""
        try:
            for cand in dict.fromkeys(c for c in candidatos if c):
                if cand == "BUSCAR":
                    try:
                        cand = id_en_paginas(clave, paginas, enlaces, por_id)
                        if not cand:
                            cand, motivo = resuelve(clave)
                    except SinRespuesta:
                        if not guardado:
                            raise
                        cand, motivo = guardado, ""
                        avisos.append(f"{clave}: buscador del BOE caído; se usa el identificador guardado {guardado}")
                    if not cand:
                        break
                try:
                    fi = por_id[cand]["ficha"] if cand in por_id else ficha(cand)
                except LookupError as e:
                    motivo = f"{cand} no se puede vigilar ({e})"
                    continue
                if not fi["titulo"]:
                    motivo = f"la ficha {cand} no trae título. Muestra: {json.dumps(fi['crudo'])[:300]}"
                    continue
                if not RX_ID.fullmatch(clave) and not es_esa_norma(clave, fi["titulo"]):
                    motivo = f"{cand} no es esa norma (BOE: «{fi['titulo'][:90]}»)"
                    continue
                if DEPARTAMENTO_ESPERADO.get(clave, "") not in fi["departamento"].lower():
                    motivo = f"{cand} es de otro emisor ({fi['departamento']}), no de la {DEPARTAMENTO_ESPERADO[clave]}"
                    continue
                if not fi["actualizacion"]:
                    motivo = f"la ficha {cand} no trae fecha de actualización"
                    continue
                por_id.setdefault(cand, {"claves": set(), "paginas": set(), "ficha": fi})
                hallado = cand
                break
        except SinRespuesta as e:
            sin_red.append(f"{clave}: {e}")
            continue
        if not hallado:
            errores.append(f"{clave} ({', '.join(sorted(paginas))}): {motivo or 'sin identificar'}")
            continue
        por_id[hallado]["claves"].add(clave)
        por_id[hallado]["paginas"] |= paginas

    nuevo, vigiladas = {}, []
    for boe_id, info in sorted(por_id.items()):
        fi = info["ficha"]
        nombres = " = ".join(sorted(info["claves"], key=lambda c: (c.startswith("BOE-A-"), c)))
        paginas = ", ".join(sorted(info["paginas"]))
        anterior = previo_por_id.get(boe_id) or {}
        antes = anterior.get("actualizacion")
        guardar = fi["actualizacion"]
        guardar_huella = fi.get("huella")
        if guardar_huella and not anterior.get("huella"):
            if boe_id in DOCUMENTOS_XML or a.inicial or "todo" in revisado or boe_id in revisado or info["claves"] & revisado:
                avisos.append(f"{nombres} ({boe_id}): comienza la vigilancia del XML oficial; se guarda su primera huella")
            else:
                # Sin texto consolidado y sin apuntar en DOCUMENTOS_XML: el identificador es el del enlace de la página, pero
                # nadie ha mirado que sea la norma que la página dice. Rojo cada día hasta que alguien lea el título y la
                # marque como revisada; desde entonces se vigila su XML como las demás.
                cambio = (f"{nombres} ({boe_id}): sin texto consolidado. Confirmar que es lo que cita la página y marcarla como "
                          f"revisada: «{fi['titulo'][:200]}», {fi['departamento'][:60]}. Páginas: {paginas}")
                cambios.append(cambio)
                pendientes[boe_id] = hashlib.sha1(cambio.encode()).hexdigest()[:12]
                guardar_huella = None
        if fi.get("anulada"):
            errores.append(f"{nombres} ({boe_id}): el BOE la da por judicialmente anulada. Revisar: {paginas}")
        if fi["derogada"] or fi["agotada"]:
            errores.append(f"{nombres} ({boe_id}): el BOE la da por {'derogada' if fi['derogada'] else 'con vigencia agotada'}. Revisar: {paginas}")
        if a.pendientes_desde and fi["actualizacion"][:8] >= a.pendientes_desde and not (
                "todo" in revisado or boe_id in revisado or info["claves"] & revisado):
            antes = "pendiente de revisión"
        contenido_cambiado = bool(guardar_huella and anterior.get("huella") and guardar_huella != anterior["huella"])
        if antes and (fi["actualizacion"] != antes or contenido_cambiado):
            if "todo" in revisado or boe_id in revisado or info["claves"] & revisado:
                avisos.append(f"{nombres} ({boe_id}): actualizada ({fi['actualizacion']}), marcada como revisada")
            else:
                guardar_huella = anterior.get("huella", guardar_huella)
                guardar = antes  # sigue en rojo cada día hasta que se marque como revisada
                detalle = "contenido o referencias del XML modificados" if contenido_cambiado else "fecha actualizada"
                cambio = (f"{nombres} ({boe_id}): {detalle}, {fi['actualizacion'][:8]} (antes: {antes[:20]}). "
                          f"Revisar contra el BOE: {paginas}")
                pendientes[boe_id] = hashlib.sha1(cambio.encode()).hexdigest()[:12]
                if not guardar_huella and re.match(r"^\d{8}", antes):
                    # Qué ha cambiado y quién lo cita, para revisar antes. No decide nada: el rojo es el mismo sin esto.
                    try:
                        cambio += ". Cambios: " + alcance(a.raiz, boe_id, info["paginas"], antes, fi["titulo"])
                    except (SinRespuesta, LookupError, ValueError, OSError) as exc:
                        cambio += f". Índice no comprobado: {exc}"
                cambios.append(cambio)
        for c in info["claves"]:
            nuevo[c] = {"id": boe_id, "actualizacion": guardar, "titulo": fi["titulo"][:160]}
            if guardar_huella:
                nuevo[c].update(huella=guardar_huella, fuente=fi["fuente"])
        vigiladas.append(f"{nombres} ({boe_id}) · {fi['actualizacion'][:8]} · {fi['departamento'][:40]} · «{fi['titulo'][:80]}»")

    # BOE caído (errores 5xx o de red): no es un cambio de norma. Se avisa sin poner en rojo mientras la última
    # vigilancia completa tenga menos de DIAS_SIN_BOE días; pasado ese plazo, rojo (nunca silencio indefinido).
    hoy = time.strftime("%Y-%m-%d")
    meta = previo.get("_meta") if isinstance(previo.get("_meta"), dict) else {}
    ultima = meta.get("ultima_completa", "")
    if not sin_red and not errores:
        meta = {**meta, "ultima_completa": hoy}
    try:
        dias = (date.fromisoformat(hoy) - date.fromisoformat(ultima)).days if ultima else None
    except ValueError:
        dias = None
    if sin_red:
        if dias is None or dias >= DIAS_SIN_BOE:
            errores.append(f"El BOE no contesta y la última vigilancia completa es {'desconocida' if dias is None else 'del ' + ultima}: "
                           f"{len(sin_red)} normas sin comprobar. Primera: {sin_red[0]}")
        else:
            avisos.append(f"BOE caído hoy ({len(sin_red)} normas sin comprobar; última vigilancia completa: {ultima}). "
                          f"Se vuelve a intentar mañana; si sigue así {DIAS_SIN_BOE} días, sale en rojo. Primera: {sin_red[0]}")
    if meta:
        nuevo["_meta"] = meta
    sin_estado = not {k: v for k, v in previo.items() if k != "_meta"}
    if sin_estado and not a.inicial:
        errores.append("ESTADO PERDIDO: no hay estado de la ejecución anterior (caché caducada o rama nueva). "
                       "Si es la primera ejecución, lanzar `gh workflow run boe.yml -f inicial=true`.")
    # Una cache perdida no puede inicializarse sola y ponerse verde al dia siguiente.
    if not sin_estado or (a.inicial and not sin_red):
        with open(a.estado, "w", encoding="utf-8") as f:
            json.dump({**{k: v for k, v in previo.items() if k not in nuevo}, **nuevo}, f, ensure_ascii=False, indent=1)

    cab = ["# Vigilancia del BOE", "",
           f"{len(vigiladas)} normas vigiladas · {len(cambios)} cambiadas sin revisar · {len(errores)} errores"
           + (" · punto de partida (primera ejecución)" if sin_estado and a.inicial else ""), ""]
    if cambios:
        cab += ["## Normas actualizadas: revisar las páginas", "",
                "Sigue en rojo cada día hasta que, revisadas las páginas contra el BOE, se lance "
                "`gh workflow run boe.yml --ref main -f revisado=\"<norma>;<norma>\"`.", ""] + [f"- {x}" for x in cambios] + [""]
    if errores:
        cab += ["## Errores", ""] + [f"- {x}" for x in errores] + [""]
    if avisos:
        cab += ["## Avisos", ""] + [f"- {x}" for x in avisos] + [""]
    cabeza = "\n".join(cab)
    salida = cabeza + "\n## Vigiladas\n\n" + "\n".join(f"- {x}" for x in vigiladas)
    print(salida)
    if os.environ.get("GITHUB_ACTIONS"):
        # Registro compacto para los lectores. GitHub recorta el resumen y limita los errores individuales.
        anota("notice", "BOE-PENDIENTES/1 " + json.dumps({
            "normas": pendientes, "completa": not sin_red and not errores,
        }, separators=(",", ":")))
        for i in range(0, len(cabeza), 3500):
            anota("notice", cabeza[i:i+3500])
        trozo, trozos = "", []
        for linea in vigiladas:
            if len(trozo) + len(linea) > 3500:
                trozos.append(trozo)
                trozo = ""
            trozo += linea + "\n"
        trozos.append(trozo)
        for n, t in enumerate(trozos[:4], 1):
            anota("notice", f"Vigiladas ({n}/{len(trozos)}):\n{t}")
        for e in cambios + errores:
            anota("error", e)
        if sin_red and not errores:
            anota("warning", avisos[-1] if avisos else f"BOE caído: {len(sin_red)} normas sin comprobar")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(salida + "\n")
    sys.exit(1 if (cambios or errores) else 0)


if __name__ == "__main__":
    main()
