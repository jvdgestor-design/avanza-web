#!/usr/bin/env python3
"""Tope de gasto en US$ de los motores que llaman a la API de Claude (13/12/2026, orden de Jose: «tenemos otra vez
créditos api, organiza lo que tu veas pero esta vez que no se acabe en unos días»). Rehecho el 14/12/2026 tras el
NO APTO de ChatGPT (R1-R4): reserva compartida y atómica antes de cada POST, cota de peor caso, contador estricto.

Lo comparten visibilidad.yml, revision-motor.yml, boe-revision.yml, auditoria.yml y mejora.yml, con la misma clave (ANTHROPIC_API_KEY):
- Tope de día (día de Madrid en el momento de reservar): tope_dia(día) US$ entre los cinco: TOPE_DIA y, del 27/12/2026
  al 11/01/2027, TOPE_REFUERZO (Jose, 27/12: el crédito caduca el 12/01 y sobraba). Desde el AVISO_DIA (80 %) solo
  se admiten reservas de revisión; al 100 %, nada hasta el día siguiente.
- Tope de mes: lo gastado y reservado desde el último día 12 (el crédito promocional se concede el 12 de cada mes)
  más la reserva nueva no puede pasar de TOPE_MES US$.

Contador común: rama datos-motor, carpeta motor/gasto/:
- reservas/<id>.json  reserva viva: {id, flujo, clase, dia, usd, creada, estado: abierta|incierta, motivo}. Cuenta
  entera en su día y en su mes mientras exista.
- AAAA-MM-DD/<nombre>.json  gasto cerrado: {usd, ...}. Cuenta en su día y en su mes.
Cualquier .json de esas dos formas que no se pueda leer o tenga un importe imposible BLOQUEA (ContadorRoto): no se
reserva nada hasta arreglarlo a mano. Lo demás (LEEME.md, otras carpetas) no cuenta.

Ciclo de cada POST (R1 y R3):
1. reserva: se trae datos-motor, se suma con la fecha de Madrid de ESE momento, se comprueba que la cota (lo más que
   puede costar ese POST) cabe, y se crea reservas/<id>.json en un commit hijo de lo traído. El push SIN --force es el
   comparar-y-cambiar atómico: si otro proceso escribió antes, GitHub lo rechaza (no es avance rápido), y se vuelve a
   traer, sumar y comprobar. Así dos procesos nunca reservan sobre la misma foto.
2. POST.
3. Con respuesta y campo usage: liquida (en un commit, la reserva sale y entra el gasto real). Con un rechazo seguro
   de la API (4xx o 529: no llega a procesarse): libera. Con cualquier otra cosa (tiempo agotado, red, 5xx, respuesta
   ilegible): incierta; la reserva sigue contando entera hasta conciliarla (gasto.py concilia, con el panel).
Si guardar falla (R4), la reserva sigue en datos-motor contando entera y el proceso para: nada de seguir llamando.

Cota de un POST (R2), con el cuerpo entero (sistema, mensajes y herramientas):
- entrada del primer muestreo <= bytes UTF-8 de todo el texto del cuerpo + MARGEN_ENTRADA: el tokenizador es por
  bytes y cada token cubre al menos un byte; el margen cubre los tokens de formato que añade la API;
- cada búsqueda web (web_search_20250305, max_uses obligatorio) puede abrir otro muestreo, y la entrada de cada
  muestreo de más está acotada por la ventana de contexto del modelo (CONTEXTO): la API no admite más;
- salida <= max_tokens por muestreo (el pensamiento va dentro);
- todo al tramo de precio más alto alcanzable (Haiku por encima de 100.000 tokens) y, si el cuerpo pide caché, al
  precio más alto de entrada (escritura de 1 h); más 0,01 US$ por búsqueda permitida.
Otra herramienta de servidor no tiene cota conocida: no se llama.

Precios y contexto: documentación oficial de Anthropic, https://platform.claude.com/docs/en/about-claude/pricing
(leída el 27/12/2026) y tabla de modelos (1M de contexto en Opus 5.6, Opus 5.5, Sonnet 5.5 y Haiku 5.5). Un modelo que no está
en PRECIOS no se llama (tampoco Fable).

Solo biblioteca estándar. Órdenes:
  gasto.py estado   --git <repo> --ref <ref>                    (sale 0 libre, 3 solo revisión, 4 parado, 5 roto)
  gasto.py reserva  --repo <repo> --flujo F --clase C --usd X [--n N] --salida <json>   (plazas para un trabajo
                    que no puede escribir: revisión del motor y BOE)
  gasto.py liquida  --repo <repo> --flujo F --reservas <json> [--resultados <json> ...]
  gasto.py concilia --repo <repo> --reserva <id> --usd X --motivo "..."   (a mano, con la cifra del panel)
"""
import argparse
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

MADRID = ZoneInfo("Europe/Madrid")
FUENTE_PRECIOS = "https://platform.claude.com/docs/en/about-claude/pricing (leída el 27/12/2026)"

# US$ / millón de tokens: (entrada, caché 5 min, caché 1 h, lectura de caché, salida)
PRECIOS = {
    "claude-opus-5-6": (4.00, 5.00, 8.00, 0.20, 20.00),
    "claude-opus-5-5": (4.00, 5.00, 8.00, 0.20, 20.00),   # lo usa aún revisor_motor.py; también liquida lo ya reservado
    "claude-sonnet-5-5": (2.00, 2.50, 4.00, 0.10, 10.00),
    "claude-haiku-5-5": (0.10, 0.125, 0.20, 0.01, 0.50),
}
PRECIOS_LARGO = {"claude-haiku-5-5": (0.50, 0.625, 1.00, 0.05, 2.50)}   # entrada de más de 100.000 tokens
UMBRAL_LARGO = 100_000
USD_BUSQUEDA = 10.00 / 1000
CONTEXTO = {"claude-opus-5-6": 1_000_000, "claude-opus-5-5": 1_000_000,
            "claude-sonnet-5-5": 1_000_000, "claude-haiku-5-5": 1_000_000}
MARGEN_ENTRADA = 8_192
MAX_BUSQUEDAS = 10            # max_uses más alto que se acepta en una llamada
HERRAMIENTAS_BUSQUEDA = ("web_search_20250305",)

TOPE_DIA = 6.00      # US$ por día de Madrid, entre los cinco flujos (200 US$ / 31 días ≈ 6,45, con margen)
AVISO_DIA = 0.80     # desde aquí, solo revisión
TOPE_REFUERZO = 10.00                                  # US$ por día dentro de estas fechas, las dos incluidas
REFUERZO = (date(2026, 12, 27), date(2027, 1, 11))     # el 12/01 empieza otro periodo: vuelve solo a TOPE_DIA
TOPE_MES = 185.00    # US$ desde el día 12
DIA_CREDITO = 12
MAX_FICHERO_USD = 100.0   # un importe mayor en un fichero del contador es imposible: bloquea


def tope_dia(dia):
    return TOPE_REFUERZO if REFUERZO[0] <= dia <= REFUERZO[1] else TOPE_DIA


def umbral_revision(dia=None):
    return round((tope_dia(dia) if dia else TOPE_DIA) * AVISO_DIA, 6)   # 6 × 0,8 en coma flotante es 4,800000000000001


CLASES = ("revision", "redaccion", "mecanica")
FLUJOS = ("visibilidad", "revision-motor", "boe-revision", "auditoria", "mejora")
CARPETA = "motor/gasto"
RESERVAS = "reservas"
RAMA = "datos-motor"
REF_LOCAL = "refs/avanza/datos-motor-libro"
RX_DIA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RX_ID = re.compile(r"^[a-z-]+-[A-Za-z0-9_.-]{1,120}$")
INTENTOS = 8
AUTOR = {"GIT_AUTHOR_NAME": "motor-gasto", "GIT_AUTHOR_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com",
         "GIT_COMMITTER_NAME": "motor-gasto",
         "GIT_COMMITTER_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com"}


class SinPresupuesto(Exception):
    """No se llama. «tipo»: «dia» (100 %), «solo-revision» (80 %), «mes» o «contador» (no se puede leer o guardar
    el contador: bloqueo conservador)."""

    def __init__(self, msg, tipo):
        super().__init__(msg)
        self.tipo = tipo


class ContadorRoto(SinPresupuesto):
    def __init__(self, msg):
        super().__init__(msg, "contador")


def hoy_madrid():
    return datetime.now(MADRID).date()


def inicio_mes(dia):
    """El último día 12 (incluido): el crédito se concede el 12 de cada mes."""
    if dia.day >= DIA_CREDITO:
        return dia.replace(day=DIA_CREDITO)
    anterior = dia.replace(day=1) - timedelta(days=1)
    return anterior.replace(day=DIA_CREDITO)


def precios_de(modelo, entrada_total=0):
    if modelo not in PRECIOS:
        raise ValueError(f"modelo sin precio conocido: {modelo!r} (solo {', '.join(PRECIOS)})")
    if modelo in PRECIOS_LARGO and entrada_total > UMBRAL_LARGO:
        return PRECIOS_LARGO[modelo]
    return PRECIOS[modelo]


def coste(modelo, uso):
    """US$ de una respuesta de /v1/messages según su campo usage."""
    uso = uso or {}
    n = lambda v: int(v or 0)  # noqa: E731
    entrada, salida = n(uso.get("input_tokens")), n(uso.get("output_tokens"))
    leida, escrita = n(uso.get("cache_read_input_tokens")), n(uso.get("cache_creation_input_tokens"))
    detalle = uso.get("cache_creation") if isinstance(uso.get("cache_creation"), dict) else {}
    w1h = n(detalle.get("ephemeral_1h_input_tokens"))
    w5m = max(escrita - w1h, 0)
    p = precios_de(modelo, entrada + escrita + leida)
    busquedas = n((uso.get("server_tool_use") or {}).get("web_search_requests"))
    return (entrada * p[0] + w5m * p[1] + w1h * p[2] + leida * p[3] + salida * p[4]) / 1e6 + busquedas * USD_BUSQUEDA


def uso_valido(uso):
    """¿Trae la respuesta los contadores que coste() necesita? Entrada y salida, enteros y no negativos. Caché y búsquedas
    pueden faltar, pero si vienen, igual, y el desglose de la caché tiene que sumar su total. Sin eso el gasto no se conoce
    y no se puede dar por cero."""
    n = lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0  # noqa: E731
    if not isinstance(uso, dict) or not n(uso.get("input_tokens")) or not n(uso.get("output_tokens")):
        return False
    detalle, herramientas = uso.get("cache_creation"), uso.get("server_tool_use")
    if any(x is not None and not isinstance(x, dict) for x in (detalle, herramientas)):
        return False
    sueltos = [uso.get("cache_creation_input_tokens"), uso.get("cache_read_input_tokens"), *(detalle or {}).values(),
               (herramientas or {}).get("web_search_requests")]
    if not all(v is None or n(v) for v in sueltos):
        return False
    return detalle is None or sum(v or 0 for v in detalle.values()) == (uso.get("cache_creation_input_tokens") or 0)


def coste_seguro(modelo, uso):
    """Como coste(), pero una respuesta con un modelo sin precio se cuenta al precio más caro de la tabla."""
    try:
        return coste(modelo, uso), modelo
    except ValueError:
        caro = max(PRECIOS, key=lambda m: PRECIOS[m][4])
        return coste(caro, uso), f"{modelo}→precio de {caro}"


def bytes_texto(obj):
    """Bytes UTF-8 de todo el texto de un cuerpo JSON (claves, cadenas, números), más un poco por cada nodo."""
    if isinstance(obj, str):
        return len(obj.encode("utf-8"))
    if isinstance(obj, dict):
        return 2 + sum(bytes_texto(k) + bytes_texto(v) + 4 for k, v in obj.items())
    if isinstance(obj, (list, tuple)):
        return 2 + sum(bytes_texto(x) + 2 for x in obj)
    return len(json.dumps(obj))


def _pide_cache(obj):
    """¿Lleva el cuerpo alguna clave cache_control? (como clave, no como texto: un diff que la cite no cuenta)"""
    if isinstance(obj, dict):
        return "cache_control" in obj or any(_pide_cache(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(_pide_cache(x) for x in obj)
    return False


def cota(modelo, cuerpo):
    """Lo más que puede costar un POST /v1/messages con este cuerpo (ver el docstring del módulo)."""
    if modelo not in PRECIOS or cuerpo.get("model") not in (None, modelo):
        raise ValueError(f"modelo sin precio conocido: {modelo!r} (solo {', '.join(PRECIOS)})")
    max_tokens = cuerpo.get("max_tokens")
    if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or max_tokens < 1:
        raise ValueError("sin max_tokens no hay cota")
    busquedas = 0
    for h in cuerpo.get("tools") or []:
        tipo = h.get("type")
        if tipo in HERRAMIENTAS_BUSQUEDA:
            usos = h.get("max_uses")
            if not isinstance(usos, int) or isinstance(usos, bool) or not 1 <= usos <= MAX_BUSQUEDAS:
                raise ValueError(f"búsqueda web sin max_uses entre 1 y {MAX_BUSQUEDAS}: sin cota")
            busquedas += usos
        elif tipo in (None, "custom"):
            continue   # herramienta del cliente: el POST acaba en tool_use, no añade muestreos
        else:
            raise ValueError(f"herramienta de servidor sin cota conocida: {tipo!r}")
    muestreos = 1 + busquedas
    entrada = bytes_texto(cuerpo) + MARGEN_ENTRADA + (muestreos - 1) * CONTEXTO[modelo]
    salida = muestreos * max_tokens
    p = PRECIOS_LARGO.get(modelo, PRECIOS[modelo]) if entrada > UMBRAL_LARGO else PRECIOS[modelo]
    precio_entrada = max(p[0], p[1], p[2]) if _pide_cache(cuerpo) else p[0]
    return (entrada * precio_entrada + salida * p[4]) / 1e6 + busquedas * USD_BUSQUEDA


def cuerpo_maximo(modelo, sistema, bytes_usuario, max_tokens):
    """El cuerpo más grande que puede mandar un programa que recorta su contenido a «bytes_usuario» bytes: para
    reservar antes de tenerlo (revisión del motor y BOE)."""
    return {"model": modelo, "max_tokens": max_tokens, "system": sistema,
            "messages": [{"role": "user", "content": "x" * bytes_usuario}]}


def recorta_bytes(texto, tope, marca=""):
    """Corta el texto para que, con la marca, no pase de «tope» bytes UTF-8."""
    b = texto.encode("utf-8")
    if len(b) <= tope:
        return texto, False
    resto = tope - len(marca.encode("utf-8"))
    return b[:max(resto, 0)].decode("utf-8", "ignore") + marca, True


# ---------------------------------------------------------------- contador

def _importe(dato, donde):
    usd = dato.get("usd") if isinstance(dato, dict) else None
    if isinstance(usd, bool) or not isinstance(usd, (int, float)) or not 0 <= usd <= MAX_FICHERO_USD:
        raise ContadorRoto(f"contador roto: importe imposible en {donde}: {usd!r}")
    return float(usd)


def _fecha(texto, donde):
    try:
        if not RX_DIA.match(str(texto)):
            raise ValueError
        return date.fromisoformat(texto)
    except ValueError:
        raise ContadorRoto(f"contador roto: fecha no válida en {donde}: {texto!r}") from None


def totales(ficheros, hoy):
    """ficheros: [(ruta relativa a motor/gasto, contenido)]. (día, mes, reservas vivas) en US$; ContadorRoto si un
    fichero que cuenta no se puede leer."""
    desde = inicio_mes(hoy)
    dia = mes = 0.0
    vivas = 0
    for ruta, contenido in ficheros:
        partes = ruta.split("/")
        if len(partes) != 2 or not partes[1].endswith(".json"):
            continue
        es_reserva = partes[0] == RESERVAS
        if not es_reserva and not RX_DIA.match(partes[0]):
            continue
        try:
            dato = json.loads(contenido)
        except ValueError:
            raise ContadorRoto(f"contador roto: {ruta} no es JSON") from None
        usd = _importe(dato, ruta)
        fecha = _fecha(dato.get("dia") if es_reserva else partes[0], ruta)
        if es_reserva:
            vivas += 1
            if dato.get("estado") not in ("abierta", "incierta"):
                raise ContadorRoto(f"contador roto: estado no válido en {ruta}")
        if desde <= fecha <= hoy:
            mes += usd
        if fecha == hoy:
            dia += usd
    return dia, mes, vivas


def comprueba(dia, mes, clase, usd, hoy):
    if clase not in CLASES:
        raise ValueError(f"clase desconocida: {clase}")
    if mes + usd > TOPE_MES:
        raise SinPresupuesto(f"tope de mes: {mes:.2f} US$ desde el {inicio_mes(hoy):%d/%m} + reserva {usd:.2f} > "
                             f"{TOPE_MES:.0f} US$; para hasta el día {DIA_CREDITO}", "mes")
    tope = tope_dia(hoy)
    if dia + usd > tope:
        raise SinPresupuesto(f"tope de día: {dia:.2f} US$ hoy + reserva {usd:.2f} > {tope:.2f} US$; "
                             "para hasta mañana", "dia")
    if clase != "revision" and dia >= umbral_revision(hoy):
        raise SinPresupuesto(f"{dia:.2f} US$ hoy (≥ {AVISO_DIA:.0%} de {tope:.2f}): solo revisión", "solo-revision")


def resumen_de(dia, mes, hoy, vivas=0, propio=0.0):
    return (f"Gasto API: esta ejecución {propio:.4f} US$ · hoy {dia:.2f} de {tope_dia(hoy):.2f} US$ · desde el "
            f"{inicio_mes(hoy):%d/%m} {mes:.2f} de {TOPE_MES:.0f} US$" + (f" · {vivas} reservas vivas" if vivas else ""))


def _git(repo, *args, entrada=None, env=None, comprobar=True):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, input=entrada,
                       env=dict(os.environ, **(env or {})))
    if comprobar and r.returncode:
        raise subprocess.CalledProcessError(r.returncode, args[0], r.stdout, r.stderr)
    return r


def ficheros_git(repo, ref):
    """[(ruta relativa a motor/gasto, contenido)] de una referencia, sin tocar el árbol."""
    r = _git(repo, "ls-tree", "-r", "-z", ref, "--", CARPETA + "/")
    entradas = []
    for linea in r.stdout.decode("utf-8", "replace").split("\0"):
        if not linea.strip():
            continue
        meta, ruta = linea.split("\t", 1)
        if meta.split()[1] == "blob" and ruta.startswith(CARPETA + "/"):
            entradas.append((ruta[len(CARPETA) + 1:], meta.split()[2]))
    ficheros = []
    if entradas:
        lote = _git(repo, "cat-file", "--batch", entrada="".join(sha + "\n" for _, sha in entradas).encode()).stdout
        pos = 0
        for ruta, _ in entradas:
            fin = lote.index(b"\n", pos)
            tam = int(lote[pos:fin].split()[2])
            ficheros.append((ruta, lote[fin + 1:fin + 1 + tam].decode("utf-8", "replace")))
            pos = fin + 1 + tam + 1
    return ficheros


def ident(flujo, sufijo=""):
    base = "-".join([flujo, os.environ.get("GITHUB_RUN_ID", "0"), os.environ.get("GITHUB_RUN_ATTEMPT", "0"),
                     os.environ.get("GITHUB_JOB", "local") + sufijo, f"{random.getrandbits(32):08x}"])
    return re.sub(r"[^A-Za-z0-9_.-]", "_", base)[:120]


class Libro:
    """El contador común en datos-motor, con escritura atómica por push sin --force. Necesita un clon con permiso
    de escritura en origin (el trabajo que lo usa debe tener contents: write)."""

    def __init__(self, repo, flujo, remoto="origin", espera=(1.0, 4.0), hoy=hoy_madrid):
        if flujo not in FLUJOS:
            raise ValueError(f"flujo desconocido: {flujo}")
        self.repo, self.flujo, self.remoto, self.espera, self.hoy = repo, flujo, remoto, espera, hoy
        self.foto = (0.0, 0.0, 0, None)   # día, mes, vivas, fecha de la última lectura
        self.propio = 0.0
        self.llamadas = []
        self.n = 0
        self.antes_de_empujar = None      # para las pruebas: se llama entre leer y empujar

    # -- lectura
    def _trae(self):
        try:
            # sin --depth: en visibilidad el mismo clon tiene la rama en una copia de trabajo que luego se rebasa
            _git(self.repo, "fetch", "-q", self.remoto, f"+refs/heads/{RAMA}:{REF_LOCAL}")
            return _git(self.repo, "rev-parse", REF_LOCAL).stdout.decode().strip()
        except (subprocess.CalledProcessError, OSError) as e:
            raise ContadorRoto(f"no se puede traer {RAMA} ({type(e).__name__})") from None

    def _lee(self, base):
        try:
            fich = ficheros_git(self.repo, base)
        except (subprocess.CalledProcessError, OSError, ValueError) as e:
            raise ContadorRoto(f"no se puede leer el contador ({type(e).__name__})") from None
        hoy = self.hoy()
        dia, mes, vivas = totales(fich, hoy)
        self.foto = (dia, mes, vivas, hoy)
        return dict(fich), hoy

    def estado(self):
        self._lee(self._trae())
        return self.foto

    def dia(self):
        return self.foto[0]

    def mes(self):
        return self.foto[1]

    def resumen(self):
        dia, mes, vivas, hoy = self.foto
        return resumen_de(dia, mes, hoy or self.hoy(), vivas, self.propio)

    # -- escritura atómica
    def _empuja(self, base, cambios, mensaje):
        """Un commit hijo de «base» con los cambios ({ruta en motor/gasto: texto o None para quitar}); True si
        GitHub lo acepta como avance rápido de datos-motor."""
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(AUTOR, GIT_INDEX_FILE=os.path.join(tmp, "indice"))
            _git(self.repo, "read-tree", base, env=env)
            for ruta, texto in sorted(cambios.items()):
                completa = f"{CARPETA}/{ruta}"
                if texto is None:
                    _git(self.repo, "update-index", "--force-remove", "--", completa, env=env)
                else:
                    sha = _git(self.repo, "hash-object", "-w", "--stdin", entrada=texto.encode("utf-8")).stdout
                    _git(self.repo, "update-index", "--add", "--cacheinfo",
                         f"100644,{sha.decode().strip()},{completa}", env=env)
            arbol = _git(self.repo, "write-tree", env=env).stdout.decode().strip()
            commit = _git(self.repo, "commit-tree", arbol, "-p", base, "-m", mensaje, env=env).stdout.decode().strip()
        if self.antes_de_empujar:
            self.antes_de_empujar()
        return _git(self.repo, "push", "-q", self.remoto, f"{commit}:refs/heads/{RAMA}", comprobar=False).returncode == 0

    def _ciclo(self, prepara, que):
        """prepara(ficheros, hoy) -> (cambios, mensaje, resultado). Se repite con la rama recién traída hasta que
        el push entra; las excepciones de prepara (SinPresupuesto) salen tal cual."""
        for i in range(INTENTOS):
            base = self._trae()
            fich, hoy = self._lee(base)
            cambios, mensaje, resultado = prepara(fich, hoy)
            try:
                if not cambios or self._empuja(base, cambios, mensaje):
                    return resultado
            except (subprocess.CalledProcessError, OSError) as e:
                raise ContadorRoto(f"no se puede guardar en {RAMA} ({que}: {type(e).__name__})") from None
            if i < INTENTOS - 1 and self.espera:
                time.sleep(random.uniform(*self.espera))
        raise ContadorRoto(f"no se puede guardar en {RAMA} ({que}): {INTENTOS} choques seguidos")

    def reserva(self, clase, usd, n=1, sufijo=""):
        """Reserva hasta n plazas de «usd» cada una; devuelve la lista de las reservas (al menos una) o
        SinPresupuesto si no cabe ninguna."""
        if clase not in CLASES:
            raise ValueError(f"clase desconocida: {clase}")
        if not 0 < usd <= MAX_FICHERO_USD:
            raise SinPresupuesto(f"reserva imposible: {usd!r} US$", "dia")

        def prepara(fich, hoy):
            dia, mes = self.foto[0], self.foto[1]
            comprueba(dia, mes, clase, usd, hoy)          # la primera, o SinPresupuesto
            plazas = []
            while len(plazas) < n:
                try:
                    comprueba(dia, mes, clase, usd, hoy)
                except SinPresupuesto:
                    break
                self.n += 1
                rid = ident(self.flujo, f"{sufijo}-{self.n}")
                plazas.append({"id": rid, "flujo": self.flujo, "clase": clase, "dia": hoy.isoformat(),
                               "usd": round(usd, 6), "creada": datetime.now(MADRID).isoformat(timespec="seconds"),
                               "estado": "abierta", "motivo": ""})
                dia, mes = dia + usd, mes + usd
            cambios = {f"{RESERVAS}/{p['id']}.json": json.dumps(p, ensure_ascii=False, indent=1) for p in plazas}
            return cambios, f"gasto: reserva {self.flujo} {len(plazas)} × {usd:.4f} US$", plazas

        plazas = self._ciclo(prepara, "reserva")
        dia, mes, vivas, hoy = self.foto
        self.foto = (dia + usd * len(plazas), mes + usd * len(plazas), vivas + len(plazas), hoy)
        return plazas

    def cierra(self, resultados):
        """resultados: [(plaza, estado, modelo, uso, motivo)] con estado usado|no-usado|incierto. En un commit:
        usado → sale la reserva y entra el gasto real; no-usado → sale la reserva; incierto → queda, marcada."""
        hechos = []

        def prepara(fich, hoy):
            cambios, hechos[:] = {}, []
            for plaza, estado, modelo, uso, motivo in resultados:
                ruta = f"{RESERVAS}/{plaza['id']}.json"
                if ruta not in fich:   # ya cerrada (un push anterior que entró sin que lo supiéramos)
                    hechos.append(("ya-cerrado", 0.0, None))
                    continue
                if estado == "usado" and not uso_valido(uso):
                    estado, motivo = "incierto", "la respuesta no trae contadores de consumo válidos"
                if estado == "usado":
                    usd, nombre = coste_seguro(modelo, uso)
                    u = uso or {}
                    reg = {"flujo": plaza["flujo"], "dia": plaza["dia"], "usd": round(usd, 6), "reserva": plaza["id"],
                           "reservado": plaza["usd"], "modelo": nombre, "clase": plaza["clase"],
                           "entrada": int(u.get("input_tokens") or 0), "salida": int(u.get("output_tokens") or 0),
                           "cache": int(u.get("cache_creation_input_tokens") or 0)
                           + int(u.get("cache_read_input_tokens") or 0),
                           "busquedas": int((u.get("server_tool_use") or {}).get("web_search_requests") or 0),
                           "precios": FUENTE_PRECIOS}
                    cambios[ruta] = None
                    cambios[f"{plaza['dia']}/{plaza['id']}.json"] = json.dumps(reg, ensure_ascii=False, indent=1)
                    hechos.append(("usado", usd, reg))
                elif estado == "no-usado":
                    cambios[ruta] = None
                    hechos.append(("no-usado", 0.0, None))
                else:
                    viva = dict(json.loads(fich[ruta]), estado="incierta", motivo=str(motivo)[:300])
                    cambios[ruta] = json.dumps(viva, ensure_ascii=False, indent=1)
                    hechos.append(("incierto", plaza["usd"], None))
            return cambios, f"gasto: cierre {self.flujo} ({', '.join(h[0] for h in hechos) or 'nada'})", None

        self._ciclo(prepara, "cierre")
        for estado, usd, reg in hechos:
            if estado == "usado":
                self.propio += usd
                self.llamadas.append(reg)
        return hechos

    def liquida(self, plaza, modelo, uso):
        return self.cierra([(plaza, "usado", modelo, uso, "")])

    def libera(self, plaza, motivo=""):
        return self.cierra([(plaza, "no-usado", None, None, motivo)])

    def incierta(self, plaza, motivo):
        return self.cierra([(plaza, "incierto", None, None, motivo)])

    def concilia(self, rid, usd, motivo):
        """A mano: cierra una reserva (abierta o incierta) con la cifra del panel de la consola."""
        _importe({"usd": usd}, "concilia")

        def prepara(fich, hoy):
            ruta = f"{RESERVAS}/{rid}.json"
            if ruta not in fich:
                raise ValueError(f"no hay reserva {rid}")
            r = json.loads(fich[ruta])
            reg = {"flujo": r.get("flujo"), "dia": r["dia"], "usd": round(float(usd), 6), "reserva": rid,
                   "reservado": r.get("usd"), "conciliado": str(motivo)[:300], "precios": FUENTE_PRECIOS}
            return ({ruta: None, f"{r['dia']}/{rid}.json": json.dumps(reg, ensure_ascii=False, indent=1)},
                    f"gasto: conciliada {rid}", reg)

        return self._ciclo(prepara, "concilia")


# ---------------------------------------------------------------- plazas de los trabajos que solo pueden leer

ESTADOS = ("usado", "no-usado", "incierto")
SIN_CARGO = lambda codigo: 400 <= codigo < 500 or codigo == 529  # noqa: E731  rechazos que no llegan a procesarse


class Plaza:
    """Una reserva hecha por otro trabajo (con escritura) para un trabajo que solo puede leer. Autoriza un POST si
    su cota cabe en la plaza y sigue siendo el día de la reserva; deja escrito su resultado ANTES de llamar
    («incierto») y lo cambia al saber qué pasó, para que el trabajo que cierra no libere nada sin prueba."""

    def __init__(self, dato, salida):
        self.id, self.usd, self.dia = dato["id"], float(dato["usd"]), dato["dia"]
        self.salida = salida

    @classmethod
    def desde_entorno(cls):
        crudo, salida = os.environ.get("AVANZA_GASTO_PLAZA", ""), os.environ.get("AVANZA_GASTO_SALIDA", "")
        if not crudo or not salida:
            raise SinPresupuesto("sin plaza reservada en el contador de gasto (tope agotado o contador sin guardar)",
                                 "dia")
        try:
            return cls(json.loads(crudo), salida)
        except (ValueError, KeyError, TypeError):
            raise ContadorRoto("plaza de gasto ilegible") from None

    @classmethod
    def sin_llamar(cls):
        """Al empezar el programa que llama: «no-usado» hasta que autoriza() lo cambie a «incierto» justo antes del
        POST. Así una salida temprana (nada que revisar, error previo) libera la plaza y un corte a media llamada no."""
        try:
            cls.desde_entorno().anota("no-usado", motivo="el programa no llegó a llamar")
        except SinPresupuesto:
            pass

    def anota(self, estado, modelo=None, uso=None, motivo=""):
        os.makedirs(os.path.dirname(self.salida) or ".", exist_ok=True)
        with open(self.salida, "w", encoding="utf-8") as f:
            json.dump({"reserva": self.id, "estado": estado, "modelo": modelo, "uso": uso or {},
                       "motivo": str(motivo)[:300]}, f, ensure_ascii=False)

    def autoriza(self, modelo, cuerpo):
        """SinPresupuesto (y resultado «no-usado») si no cabe; si cabe, deja «incierto» hasta saber más."""
        try:
            c = cota(modelo, cuerpo)
        except ValueError as e:
            self.anota("no-usado", motivo=str(e))
            raise SinPresupuesto(f"sin cota: {e}", "dia") from None
        if c > self.usd + 1e-9:
            self.anota("no-usado", motivo=f"cota {c:.4f} > plaza {self.usd:.4f}")
            raise SinPresupuesto(f"la llamada puede costar {c:.4f} US$ y la plaza es de {self.usd:.4f}", "dia")
        if hoy_madrid().isoformat() != self.dia:
            self.anota("no-usado", motivo="la plaza es de otro día")
            raise SinPresupuesto(f"la plaza es del {self.dia}: hoy hay que reservar de nuevo", "dia")
        self.anota("incierto", motivo="llamada en curso o cortada")
        return c


# ---------------------------------------------------------------- órdenes

def _lee_json(ruta):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="orden", required=True)
    e = sub.add_parser("estado")
    e.add_argument("--git", required=True)
    e.add_argument("--ref", required=True)
    r = sub.add_parser("reserva")
    r.add_argument("--repo", required=True)
    r.add_argument("--flujo", required=True, choices=FLUJOS)
    r.add_argument("--clase", required=True, choices=CLASES)
    r.add_argument("--usd", required=True, type=float)
    r.add_argument("--n", type=int, default=1)
    r.add_argument("--salida", required=True)
    q = sub.add_parser("liquida")
    q.add_argument("--repo", required=True)
    q.add_argument("--flujo", required=True, choices=FLUJOS)
    q.add_argument("--reservas", required=True)
    q.add_argument("--resultados", nargs="*", default=[])
    c = sub.add_parser("concilia")
    c.add_argument("--repo", required=True)
    c.add_argument("--reserva", required=True)
    c.add_argument("--usd", required=True, type=float)
    c.add_argument("--motivo", required=True)
    args = ap.parse_args(argv)

    if args.orden == "estado":
        hoy = hoy_madrid()
        try:
            dia, mes, vivas = totales(ficheros_git(args.git, args.ref), hoy)
        except ContadorRoto as ex:
            print(f"::error::{ex}")
            return 5
        print(resumen_de(dia, mes, hoy, vivas))
        if mes >= TOPE_MES or dia >= tope_dia(hoy):
            return 4
        return 3 if dia >= umbral_revision(hoy) else 0

    if args.orden == "reserva":
        libro = Libro(args.repo, args.flujo)
        try:
            plazas = libro.reserva(args.clase, args.usd, n=args.n)
        except ContadorRoto as ex:
            print(f"::error::{ex}")
            plazas, fallo = [], 2
        except SinPresupuesto as ex:
            print(f"::warning::{ex}")
            plazas, fallo = [], 0
        else:
            fallo = 0
        with open(args.salida, "w", encoding="utf-8") as f:
            json.dump(plazas, f, ensure_ascii=False)
        print(f"{len(plazas)} de {args.n} plazas de {args.usd:.4f} US$ · {libro.resumen()}")
        return fallo

    if args.orden == "liquida":
        plazas = _lee_json(args.reservas)
        vistos = {}
        for ruta in args.resultados:
            try:
                dato = _lee_json(ruta)
            except (OSError, ValueError) as ex:
                print(f"::warning::resultado ilegible ({os.path.basename(ruta)}): {type(ex).__name__}; su reserva "
                      "queda incierta")
                continue
            if isinstance(dato, dict) and dato.get("estado") in ESTADOS:
                vistos[str(dato.get("reserva"))] = dato
        lista = []
        for p in plazas:
            d = vistos.get(p["id"])
            if d is None:
                lista.append((p, "incierto", None, None, "el trabajo que llama no dejó resultado"))
            else:
                lista.append((p, d["estado"], d.get("modelo"), d.get("uso"), d.get("motivo", "")))
        libro = Libro(args.repo, args.flujo)
        try:
            hechos = libro.cierra(lista)
        except SinPresupuesto as ex:
            print(f"::error::Gasto NO cerrado en {RAMA}: {ex}. Las reservas siguen contando enteras.")
            return 1
        for (p, *_), (estado, usd, _) in zip(lista, hechos):
            print(f"{p['id']}: {estado} {usd:.4f} US$")
        if any(h[0] == "incierto" for h in hechos):
            print("::warning::Hay reservas inciertas: cuentan enteras hasta conciliarlas con el panel "
                  "(gasto.py concilia)")
        print(libro.resumen())
        return 0

    libro = Libro(args.repo, "visibilidad")
    try:
        reg = libro.concilia(args.reserva, args.usd, args.motivo)
    except (SinPresupuesto, ValueError) as ex:
        print(f"no conciliada: {ex}")
        return 1
    print(f"conciliada: {args.reserva} = {reg['usd']:.4f} US$")
    return 0


if __name__ == "__main__":
    sys.exit(main())
