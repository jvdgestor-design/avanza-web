#!/usr/bin/env python3
"""Claude con el plan de Claude de Jose, sin créditos de API (25/11/2026, orden de Jose: la API no se recarga).

Llama a Claude Code en modo no interactivo (`claude -p`) con el secreto CLAUDE_CODE_OAUTH_TOKEN (sale de
`claude setup-token`) y devuelve un diccionario con la misma forma que la respuesta de /v1/messages
(«content», «stop_reason», «usage»), para que el motor de visibilidad, la revisión del motor y la revisión contra el
BOE sigan leyendo la respuesta como antes.

Seguridad: Claude Code corre sin ninguna herramienta (salvo WebSearch cuando se pide, para el radar), en modo
restringido (sin ejecutar código, sin WebFetch, sin ajustes de usuario ni de proyecto, sin MCP), sin guardar la
sesión y en una carpeta vacía; el texto va por la entrada estándar y nunca como orden. Al programa solo le llega
el token del plan y lo imprescindible del sistema (lista blanca PASAN): ninguna otra clave del trabajo.
"""
import json
import os
import re
import subprocess
import tempfile
import time

CLI = os.environ.get("AVANZA_CLAUDE_CLI", "claude")
# Lo único que se pasa del entorno del trabajo al programa: cualquier otro secreto o variable se queda fuera.
PASAN = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "TZ", "SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS", "HTTPS_PROXY",
         "HTTP_PROXY", "NO_PROXY", "CLAUDE_CODE_OAUTH_TOKEN",
         "SYSTEMROOT", "USERPROFILE", "TEMP", "TMP")
RX_URL_BUSQUEDA = re.compile(r'"url"\s*:\s*"(https?://[^"\s]+)"')
RX_URL_TEXTO = re.compile(r"https?://[^\s<>()\[\]\"'«»`]+")
PASAJERO = ("overloaded", "529", "500", "502", "503", "internal server error", "timed out", "econnreset",
            "socket hang up", "network")


class FalloPlan(RuntimeError):
    """Claude Code no ha dado una respuesta utilizable (sin token, límite de uso del plan, error, proceso fallido).
    «uso» lleva lo gastado en los intentos, para que el tope diario lo cuente igual."""

    def __init__(self, msg, uso=None):
        super().__init__(msg)
        self.uso = uso or {}


def hay_token():
    return bool(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "").strip())


def _entorno(max_tokens):
    env = {k: v for k, v in os.environ.items() if k.upper() in PASAN}
    env.update({"CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(max_tokens), "DISABLE_AUTOUPDATER": "1",
                "DISABLE_TELEMETRY": "1", "DISABLE_ERROR_REPORTING": "1", "CLAUDE_CODE_DISABLE_TERMINAL_TITLE": "1"})
    return env


def orden(modelo, sistema, herramientas=(), max_turnos=1):
    """La línea de órdenes de una llamada (aparte, para las pruebas)."""
    herr = ",".join(herramientas)
    args = [CLI, "-p", "--output-format", "stream-json", "--verbose", "--model", modelo, "--system-prompt", sistema,
            "--tools", herr, "--restricted", "--strict-mcp-config", "--no-session-persistence",
            "--disable-slash-commands", "--permission-mode", "dontAsk", "--permission-prompts", "none",
            "--max-turns", str(max_turnos)]
    if herr:
        args += ["--allowedTools", herr]
    return args


def _urls_de_resultado(contenido):
    if isinstance(contenido, list):
        contenido = " ".join(c.get("text", "") if isinstance(c, dict) else str(c) for c in contenido)
    return list(dict.fromkeys(RX_URL_BUSQUEDA.findall(str(contenido or ""))))


def _uso(final, busquedas):
    """Lo gastado, con los tokens de todos los modelos."""
    uso = dict(final.get("usage") or {})
    # WebSearch la hace por dentro otro modelo: el tope cuenta los tokens de todos (modelUsage), no solo los del principal
    por_modelo = [m for m in (final.get("modelUsage") or {}).values() if isinstance(m, dict)]
    if por_modelo:
        for clave, campo in (("input_tokens", "inputTokens"), ("output_tokens", "outputTokens"),
                             ("cache_creation_input_tokens", "cacheCreationInputTokens"),
                             ("cache_read_input_tokens", "cacheReadInputTokens")):
            uso[clave] = sum(int(m.get(campo, 0) or 0) for m in por_modelo)
    servidor = dict(uso.get("server_tool_use") or {})
    servidor["web_search_requests"] = max(int(servidor.get("web_search_requests", 0) or 0), busquedas,
                                          sum(int(m.get("webSearchRequests", 0) or 0) for m in por_modelo))
    uso["server_tool_use"] = servidor
    return uso


def interpreta(salida):
    """Convierte la salida stream-json de `claude -p` en {content, stop_reason, usage, num_turns}.

    Los resultados de WebSearch pasan a bloques «web_search_tool_result». En «citations» solo entran las URL del texto
    que están también en esos resultados (cita respaldada por la búsqueda); una URL que el modelo escribe sin que salga
    en ellos queda en «urls_sin_respaldo» y no cuenta como fuente. El texto y sus citas son solo los de la respuesta
    final (lo escrito tras la última herramienta). «busquedas_ok»: búsquedas terminadas sin error.

    stop_reason: el del evento final; si la CLI no lo trae, el del último mensaje del asistente; si tampoco, None. Quien
    llama solo da por completa una respuesta con «end_turn»: la falta de motivo no vale como cierre."""
    bloques, ids_busqueda, stops, final, textos, ultimo = [], set(), [], None, [], None
    busquedas_ok, pendientes, usadas = 0, set(), 0
    for linea in salida.splitlines():
        linea = linea.strip()
        if not linea.startswith("{"):
            continue
        try:
            ev = json.loads(linea)
        except ValueError:
            continue
        tipo = ev.get("type")
        if tipo == "assistant":
            msg = ev.get("message") or {}
            ultimo = msg.get("stop_reason")
            if ultimo:
                stops.append(ultimo)
            usa = any(x.get("type") == "tool_use" for x in msg.get("content") or [])
            for b in msg.get("content") or []:
                if b.get("type") == "text" and b.get("text") and not usa:
                    urls = list(dict.fromkeys(u.rstrip(".,;:") for u in RX_URL_TEXTO.findall(b["text"])))
                    bloque = {"type": "text", "text": b["text"], "citations": []}
                    textos.append((bloque, urls))
                    bloques.append(bloque)
                elif b.get("type") == "tool_use":   # lo escrito antes de usar una herramienta no es la respuesta
                    bloques, textos = [x for x in bloques if x["type"] != "text"], []
                    pendientes.add(b.get("id"))
                    usadas += 1
                    if b.get("name") == "WebSearch":
                        ids_busqueda.add(b.get("id"))
        elif tipo == "user":
            for b in (ev.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    pendientes.discard(b.get("tool_use_id"))
                    bloques, textos = [x for x in bloques if x["type"] != "text"], []
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in ids_busqueda:
                    if b.get("is_error"):   # una búsqueda fallida no da fuentes ni cuenta como búsqueda hecha
                        continue
                    busquedas_ok += 1
                    bloques.append({"type": "web_search_tool_result", "content": [
                        {"type": "web_search_result", "url": u} for u in _urls_de_resultado(b.get("content"))]})
        elif tipo == "result":
            final = ev
    if final is None:
        raise FalloPlan("Claude Code no ha devuelto resultado")
    texto_final = str(final.get("result") or "")
    uso = _uso(final, len(ids_busqueda))
    if final.get("subtype") != "error_max_turns" and (final.get("is_error") or final.get("subtype") != "success"):
        raise FalloPlan(f"Claude Code: {final.get('subtype')}: {texto_final[:300]}", uso)
    if pendientes and final.get("subtype") != "error_max_turns":
        raise FalloPlan("herramientas sin resultado", uso)
    if final.get("subtype") == "error_max_turns":
        stop = "max_turns"
    elif "max_tokens" in stops or final.get("stop_reason") == "max_tokens" \
            or re.search(r"exceeded the \d+ output token maximum", texto_final):
        stop = "max_tokens"
    else:
        stop = final.get("stop_reason") or ultimo
    if stop == "end_turn" and ultimo not in (None, "end_turn"):
        raise FalloPlan("cierre contradictorio con el ultimo mensaje del asistente", uso)
    # La respuesta es la terminal (el «result» de la CLI). Sin herramientas, todo lo escrito tiene que estar en ella: un
    # trozo fuera (p. ej. reparos antes de un «VEREDICTO: LIMPIO») haría que se aceptase una respuesta a medias.
    escrito = "".join(b["text"] for b in bloques if b["type"] == "text")
    if not usadas and "".join(escrito.split()) != "".join(texto_final.split()) and stop == "end_turn":
        raise FalloPlan("hay texto fuera de la respuesta final", uso)
    bloques = [b for b in bloques if b["type"] != "text"]
    textos = []
    if texto_final:
        bloque = {"type": "text", "text": texto_final, "citations": []}
        bloques.append(bloque)
        textos = [(bloque, list(dict.fromkeys(u.rstrip(".,;:") for u in RX_URL_TEXTO.findall(texto_final))))]
    resultados = {x["url"] for b in bloques if b["type"] == "web_search_tool_result" for x in b["content"]}
    for bloque, urls in textos:
        bloque["citations"] = [{"url": u} for u in urls if u in resultados]
        bloque["urls_sin_respaldo"] = [u for u in urls if u not in resultados]
    return {"content": bloques, "stop_reason": stop, "usage": uso, "num_turns": final.get("num_turns"),
            "busquedas_ok": busquedas_ok}


def de_mas(salida, herramientas=()):
    """Lo que la sesión declara (todos los eventos init de Claude Code) o usa de más: herramientas que no se han pedido
    o servidores MCP. '' si nada. Sin evento init no se puede comprobar, y eso tampoco vale."""
    init_ok = False
    for linea in salida.splitlines():
        try:
            ev = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "assistant":
            for b in (ev.get("message") or {}).get("content") or []:
                if b.get("type") == "tool_use" and b.get("name") not in herramientas:
                    return f"herramienta no pedida: {b.get('name')}"
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            if not isinstance(ev.get("tools"), list):
                return "el arranque no declara sus herramientas"
            sobra = sorted(set(map(str, ev["tools"])) - set(herramientas))
            mcp = [str(m.get("name", m) if isinstance(m, dict) else m) for m in ev.get("mcp_servers") or []]
            if sobra or mcp:
                return f"herramientas o MCP no pedidos: {', '.join((sobra + mcp)[:8])}"
            init_ok = True
    return "" if init_ok else "sin evento de arranque"


def _suma(a, b):
    """Suma dos «usage» (números, y los de server_tool_use dentro)."""
    r = dict(a)
    for clave, v in (b or {}).items():
        if isinstance(v, dict):
            r[clave] = _suma(r.get(clave) if isinstance(r.get(clave), dict) else {}, v)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            r[clave] = (r.get(clave) or 0) + v
        else:
            r.setdefault(clave, v)
    return r


def pide(modelo, sistema, usuario, max_tokens=8000, herramientas=(), max_turnos=1, timeout=900, reintento=True):
    """Una petición a Claude por el plan. Lanza FalloPlan si no hay respuesta utilizable."""
    if not hay_token():
        raise FalloPlan("falta el secreto CLAUDE_CODE_OAUTH_TOKEN (plan de Claude)")
    msg, gastado = "", {}
    for intento in range(2 if reintento else 1):
        with tempfile.TemporaryDirectory(prefix="avanza-claude-") as vacia:
            try:
                r = subprocess.run(orden(modelo, sistema, herramientas, max_turnos), input=usuario.encode("utf-8"),
                                   capture_output=True, cwd=vacia, env=_entorno(max_tokens), timeout=timeout)
            except subprocess.TimeoutExpired:
                raise FalloPlan(f"Claude Code no contestó en {timeout} s", gastado)
            except OSError as e:
                raise FalloPlan(f"no se pudo arrancar Claude Code ({type(e).__name__})", gastado)
        try:
            resp = interpreta(r.stdout.decode("utf-8", "replace"))
            if r.returncode != 0 and resp["stop_reason"] != "max_turns":   # agotar los turnos puede salir con código 1
                raise FalloPlan("Claude Code terminó con error aunque devolvió un resultado", resp["usage"])
            sobra = de_mas(r.stdout.decode("utf-8", "replace"), herramientas)
            if sobra:
                raise FalloPlan(f"Claude Code: {sobra}", resp["usage"])
            resp["usage"] = _suma(gastado, resp["usage"])
            return resp
        except FalloPlan as e:
            gastado = _suma(gastado, e.uso)
            error = (r.stderr.decode("utf-8", "replace").strip().splitlines() or [""])[-1][:200]
            msg = f"{e}" + (f" · {error}" if error else "") + f" (salida {r.returncode})"
        if intento == 0 and reintento and any(p in msg.lower() for p in PASAJERO):
            time.sleep(30)
            continue
        break
    raise FalloPlan(msg, gastado)
