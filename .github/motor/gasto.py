#!/usr/bin/env python3
"""Tope de gasto en US$ de los motores que llaman a la API de Claude (13/12/2026, orden de Jose: «tenemos otra vez
créditos api, organiza lo que tu veas pero esta vez que no se acabe en unos días»).

Lo comparten visibilidad.yml, revision-motor.yml y boe-revision.yml, con la misma clave (ANTHROPIC_API_KEY):
- Tope de día (día de Madrid): TOPE_DIA US$ entre los tres. Desde el AVISO_DIA (80 %) solo se admiten llamadas de
  revisión (puerta 5, revisión del motor, revisión contra el BOE); al llegar al 100 %, nada hasta el día siguiente.
- Tope de mes: si lo gastado desde el último día 12 (el crédito promocional se concede el 12 de cada mes) más lo
  que se va a gastar pasa de TOPE_MES US$, nada hasta el 12 siguiente.
- Antes de cada llamada se reserva lo peor que puede costar (entrada estimada + max_tokens de salida + búsquedas):
  si no cabe, no se llama. Después se suma lo que la API dice que se ha gastado (campo usage), con los precios de
  abajo.

Contador común: rama datos-motor, motor/gasto/AAAA-MM-DD/<flujo>-<ejecución>-<intento>-<trabajo>.json, un fichero por
trabajo y ejecución (nunca se reescribe el de otro, así que dos flujos a la vez no chocan al guardar). Lo gastado de
un día es la suma de su carpeta. Dos ejecuciones simultáneas no se ven entre sí hasta que guardan: el exceso posible
es como mucho la reserva de una llamada por trabajo en marcha (de ahí el margen: 6 US$ × 31 días = 186 < 200).

Precios: documentación oficial de Anthropic, https://platform.claude.com/docs/en/about-claude/pricing (leída el
14/12/2026): US$ por millón de tokens (entrada, escritura de caché 5 min, escritura de caché 1 h, lectura de caché,
salida); Haiku 5.5 con más de 100.000 tokens de entrada (contando la caché) va a la segunda tabla; la búsqueda web,
10 US$ por 1.000 búsquedas. Un modelo que no está en PRECIOS no se llama (tampoco Fable): así ningún gasto queda
sin contar.

Solo biblioteca estándar. Uso desde un flujo:
  gasto.py estado  --git <repo> --ref <ref>            (resumen; sale 0 libre, 3 solo revisión, 4 parado)
  gasto.py apunta  --datos <worktree de datos-motor> --fichero <json> [...]   (valida y deja el fichero en su día)
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

MADRID = ZoneInfo("Europe/Madrid")
FUENTE_PRECIOS = "https://platform.claude.com/docs/en/about-claude/pricing (leída el 14/12/2026)"

# US$ / millón de tokens: (entrada, caché 5 min, caché 1 h, lectura de caché, salida)
PRECIOS = {
    "claude-opus-5-5": (4.00, 5.00, 8.00, 0.20, 20.00),
    "claude-sonnet-5-5": (2.00, 2.50, 4.00, 0.10, 10.00),
    "claude-haiku-5-5": (0.10, 0.125, 0.20, 0.01, 0.50),
}
PRECIOS_LARGO = {"claude-haiku-5-5": (0.50, 0.625, 1.00, 0.05, 2.50)}   # entrada de más de 100.000 tokens
UMBRAL_LARGO = 100_000
USD_BUSQUEDA = 10.00 / 1000

TOPE_DIA = 6.00      # US$ por día de Madrid, entre los tres flujos (200 US$ / 31 días ≈ 6,45, con margen)
AVISO_DIA = 0.80     # desde aquí, solo revisión
TOPE_MES = 185.00    # US$ desde el día 12


def umbral_revision():
    return round(TOPE_DIA * AVISO_DIA, 6)   # 6 × 0,8 en coma flotante es 4,800000000000001
DIA_CREDITO = 12
CLASES = ("revision", "redaccion", "mecanica")
FLUJOS = ("visibilidad", "revision-motor", "boe-revision")
CARPETA = "motor/gasto"
RX_DIA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RX_NOMBRE = re.compile(r"^[a-z-]+-\d+-\d+-[A-Za-z0-9_.-]{1,60}\.json$")
TOKENS_POR_BUSQUEDA = 15_000   # entrada que añade una búsqueda (resultados), para la reserva


class SinPresupuesto(Exception):
    """No cabe la llamada. «tipo»: «dia» (100 %), «solo-revision» (80 %) o «mes»."""

    def __init__(self, msg, tipo):
        super().__init__(msg)
        self.tipo = tipo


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


def reserva(modelo, caracteres_entrada, max_tokens, busquedas=0):
    """Lo más que puede costar una llamada: entrada estimada (3 caracteres por token, por lo alto) + max_tokens de
    salida (el pensamiento va dentro) + búsquedas y sus resultados."""
    entrada = caracteres_entrada // 3 + 1 + busquedas * TOKENS_POR_BUSQUEDA
    p = precios_de(modelo, entrada)
    return (entrada * p[0] + max_tokens * p[4]) / 1e6 + busquedas * USD_BUSQUEDA


class Presupuesto:
    """Lo gastado antes por los tres flujos (del contador) más lo de esta ejecución."""

    def __init__(self, flujo, previo_dia, previo_mes, hoy=None):
        if flujo not in FLUJOS:
            raise ValueError(f"flujo desconocido: {flujo}")
        self.flujo, self.hoy = flujo, hoy or hoy_madrid()
        self.previo_dia, self.previo_mes = float(previo_dia), float(previo_mes)
        self.propio = 0.0
        self.llamadas = []

    # -- lectura del contador
    @staticmethod
    def _suma(ficheros, hoy):
        """ficheros: [(día, contenido)]. (día, mes) en US$."""
        desde = inicio_mes(hoy)
        dia = mes = 0.0
        for d, contenido in ficheros:
            try:
                fecha = date.fromisoformat(d)
                usd = float(json.loads(contenido).get("usd", 0))
            except (ValueError, TypeError, AttributeError):
                continue   # un fichero roto no rebaja nada: se ignora (lo dice «estado»)
            if usd < 0:
                continue
            if desde <= fecha <= hoy:
                mes += usd
            if fecha == hoy:
                dia += usd
        return dia, mes

    @classmethod
    def desde_carpeta(cls, flujo, carpeta, hoy=None):
        """carpeta = <worktree de datos-motor>/motor/gasto."""
        hoy = hoy or hoy_madrid()
        ficheros = []
        if os.path.isdir(carpeta):
            for d in sorted(os.listdir(carpeta)):
                ruta = os.path.join(carpeta, d)
                if not (RX_DIA.match(d) and os.path.isdir(ruta)):
                    continue
                for nombre in os.listdir(ruta):
                    if nombre.endswith(".json"):
                        with open(os.path.join(ruta, nombre), encoding="utf-8") as f:
                            ficheros.append((d, f.read()))
        return cls(flujo, *cls._suma(ficheros, hoy), hoy=hoy)

    @classmethod
    def desde_git(cls, flujo, repo, ref, hoy=None):
        """Lee motor/gasto de una referencia ya traída (p. ej. FETCH_HEAD de datos-motor), sin tocar el árbol."""
        hoy = hoy or hoy_madrid()
        r = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "-z", ref, "--", CARPETA + "/"],
                           capture_output=True, check=True)
        entradas = []
        for linea in r.stdout.decode("utf-8", "replace").split("\0"):
            if not linea.strip():
                continue
            meta, ruta = linea.split("\t", 1)
            partes = ruta.split("/")
            if len(partes) == 4 and RX_DIA.match(partes[2]) and ruta.endswith(".json") and meta.split()[1] == "blob":
                entradas.append((partes[2], meta.split()[2]))
        ficheros = []
        if entradas:
            lote = subprocess.run(["git", "-C", repo, "cat-file", "--batch"], capture_output=True, check=True,
                                  input="".join(sha + "\n" for _, sha in entradas).encode()).stdout
            pos = 0
            for d, _ in entradas:
                fin = lote.index(b"\n", pos)
                tam = int(lote[pos:fin].split()[2])
                ficheros.append((d, lote[fin + 1:fin + 1 + tam].decode("utf-8", "replace")))
                pos = fin + 1 + tam + 1
        return cls(flujo, *cls._suma(ficheros, hoy), hoy=hoy)

    @classmethod
    def desde_entorno(cls, flujo):
        """AVANZA_GASTO_REPO + AVANZA_GASTO_REF (lo pone el flujo). Sin ellos no hay presupuesto: error, no se llama."""
        repo, ref = os.environ.get("AVANZA_GASTO_REPO", ""), os.environ.get("AVANZA_GASTO_REF", "")
        if not repo or not ref:
            raise SinPresupuesto("no se ha podido leer el contador de gasto (falta AVANZA_GASTO_REPO/REF)", "dia")
        try:
            return cls.desde_git(flujo, repo, ref)
        except (subprocess.CalledProcessError, OSError, ValueError) as e:
            raise SinPresupuesto(f"no se ha podido leer el contador de gasto ({type(e).__name__})", "dia")

    # -- cuentas
    def dia(self):
        return self.previo_dia + self.propio

    def mes(self):
        return self.previo_mes + self.propio

    def comprueba(self, clase, reserva_usd):
        if clase not in CLASES:
            raise ValueError(f"clase desconocida: {clase}")
        if self.mes() + reserva_usd > TOPE_MES:
            raise SinPresupuesto(f"tope de mes: {self.mes():.2f} US$ desde el {inicio_mes(self.hoy):%d/%m} "
                                 f"+ reserva {reserva_usd:.2f} > {TOPE_MES:.0f} US$; para hasta el día {DIA_CREDITO}", "mes")
        if self.dia() + reserva_usd > TOPE_DIA:
            raise SinPresupuesto(f"tope de día: {self.dia():.2f} US$ hoy + reserva {reserva_usd:.2f} > "
                                 f"{TOPE_DIA:.2f} US$; para hasta mañana", "dia")
        if clase != "revision" and self.dia() >= umbral_revision():
            raise SinPresupuesto(f"{self.dia():.2f} US$ hoy (≥ {AVISO_DIA:.0%} de {TOPE_DIA:.2f}): solo revisión",
                                 "solo-revision")

    def cuantas(self, clase, reserva_usd):
        """Cuántas llamadas de esa reserva caben todavía (para repartir antes de lanzar trabajos en paralelo)."""
        n = 0
        dia, mes = self.dia(), self.mes()
        while n < 1000:
            if mes + reserva_usd > TOPE_MES or dia + reserva_usd > TOPE_DIA:
                break
            if clase != "revision" and dia >= umbral_revision():
                break
            dia, mes, n = dia + reserva_usd, mes + reserva_usd, n + 1
        return n

    def suma(self, modelo, uso, clase):
        """Suma lo gastado en una respuesta. Si la API contesta con un modelo sin precio, se cuenta al de Opus."""
        try:
            usd = coste(modelo, uso)
        except ValueError:
            usd, modelo = coste("claude-opus-5-5", uso), f"{modelo}→precio de claude-opus-5-5"
        self.propio += usd
        u = uso or {}
        self.llamadas.append({"modelo": modelo, "clase": clase, "entrada": int(u.get("input_tokens") or 0),
                              "salida": int(u.get("output_tokens") or 0),
                              "cache": int(u.get("cache_creation_input_tokens") or 0) + int(u.get("cache_read_input_tokens") or 0),
                              "busquedas": int((u.get("server_tool_use") or {}).get("web_search_requests") or 0),
                              "usd": round(usd, 6)})
        return usd

    def registro(self, sufijo=""):
        return {"flujo": self.flujo, "dia": self.hoy.isoformat(), "usd": round(self.propio, 6),
                "ejecucion": os.environ.get("GITHUB_RUN_ID", "0"), "intento": os.environ.get("GITHUB_RUN_ATTEMPT", "0"),
                "trabajo": re.sub(r"[^A-Za-z0-9_.-]", "_", (os.environ.get("GITHUB_JOB", "local") + sufijo))[:60],
                "precios": FUENTE_PRECIOS, "llamadas": self.llamadas}

    def guarda_salida(self, sufijo=""):
        """Deja el registro donde diga AVANZA_GASTO_SALIDA (el flujo lo apunta en datos-motor en otro trabajo)."""
        ruta = os.environ.get("AVANZA_GASTO_SALIDA", "")
        if not ruta or not self.llamadas:
            return ""
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(self.registro(sufijo), f, ensure_ascii=False)
        return ruta

    def resumen(self):
        return (f"Gasto API: esta ejecución {self.propio:.4f} US$ · hoy {self.dia():.2f} de {TOPE_DIA:.2f} US$ · "
                f"desde el {inicio_mes(self.hoy):%d/%m} {self.mes():.2f} de {TOPE_MES:.0f} US$")


def valida(registro):
    """El registro que se apunta en datos-motor: forma y cifras razonables, nada más."""
    if not isinstance(registro, dict):
        raise ValueError("no es un objeto")
    if registro.get("flujo") not in FLUJOS:
        raise ValueError(f"flujo no válido: {registro.get('flujo')!r}")
    if not RX_DIA.match(str(registro.get("dia", ""))):
        raise ValueError("día no válido")
    date.fromisoformat(registro["dia"])
    usd = registro.get("usd")
    if not isinstance(usd, (int, float)) or not 0 <= usd <= 100:
        raise ValueError(f"importe no válido: {usd!r}")
    nombre = f"{registro['flujo']}-{registro.get('ejecucion')}-{registro.get('intento')}-{registro.get('trabajo')}.json"
    if not RX_NOMBRE.match(nombre):
        raise ValueError(f"nombre no válido: {nombre!r}")
    return nombre


def apunta(datos, registro):
    """Escribe el registro en <datos>/motor/gasto/<día>/<nombre>. Nunca sobrescribe uno que ya existe."""
    nombre = valida(registro)
    carpeta = os.path.join(datos, CARPETA, registro["dia"])
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, nombre)
    if os.path.exists(ruta):
        raise ValueError(f"ya existe {ruta}")
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(registro, f, ensure_ascii=False, indent=1)
    return ruta


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="orden", required=True)
    e = sub.add_parser("estado")
    e.add_argument("--git", required=True)
    e.add_argument("--ref", required=True)
    a = sub.add_parser("apunta")
    a.add_argument("--datos", required=True)
    a.add_argument("--fichero", nargs="+", required=True)
    args = ap.parse_args(argv)
    if args.orden == "estado":
        p = Presupuesto.desde_git("visibilidad", args.git, args.ref)
        print(p.resumen())
        if p.mes() >= TOPE_MES or p.dia() >= TOPE_DIA:
            return 4
        return 3 if p.dia() >= umbral_revision() else 0
    fallos = 0
    for ruta in args.fichero:
        try:
            with open(ruta, encoding="utf-8") as f:
                print("apuntado:", apunta(args.datos, json.load(f)))
        except (OSError, ValueError) as ex:
            fallos += 1
            print(f"::warning::gasto no apuntado ({os.path.basename(ruta)}): {str(ex)[:200]}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
