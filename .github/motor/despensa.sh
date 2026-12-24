#!/usr/bin/env bash
# Despensa (25/12/2026): publica la ficha que toca hoy, ya revisada por ChatGPT y guardada en su rama claude/*.
# No revisa ni aprueba nada: lleva al sello el dictamen que la rama trae apuntado y se para si lo que cambiaría hoy ya no es
# lo que se revisó (la huella de repaso_sello.py). La petición pasa después por las comprobaciones de siempre.
# Cada ficha es UN commit de contenido; su mensaje acaba con estas tres líneas:
#   Despensa: AAAA-MM-DD              el día que sale
#   Repaso-ChatGPT: <nombre>_REPASO.md
#   Huella: <sha256>                  la que puso ChatGPT en ese REPASO
# Uso, desde una copia con permiso para subir ramas:
#   bash .github/motor/despensa.sh            publica la primera que toque (una por vuelta)
#   bash .github/motor/despensa.sh lista      solo dice qué hay guardado
#   bash .github/motor/despensa.sh <rama>     publica esa, aunque no sea su día
# Para frenar una ficha se borra su rama o se cierra su petición: no vuelve a salir sola.
# Sale 0 si publica o no hay nada para hoy; 1 si algo no está como debe; 3 si el contenido ya no es el revisado; 4 o 5 si no
# se ha podido fusionar.
set -euo pipefail
RE=${RE:-jvdgestor-design/avanza-web}
HOY=${HOY:-$(TZ=Europe/Madrid date +%F)}
VUELTAS=${VUELTAS:-40}
ESPERA=${ESPERA:-12}
QUIERO=${1:-}
cd "$(git rev-parse --show-toplevel)"
git fetch -q --prune origin '+refs/heads/main:refs/remotes/origin/main' '+refs/heads/claude/*:refs/remotes/origin/claude/*'

# El commit de contenido: la punta de la rama, o su padre si la punta es un sello (un commit vacío con «Dictamen:»).
contenido() {
  if git log -1 --format=%B "$1" | grep -q '^Dictamen: ' && [ "$(git rev-parse "$1^{tree}")" = "$(git rev-parse "$1~1^{tree}")" ]; then
    git rev-parse "$1~1"
  else
    git rev-parse "$1"
  fi
}
campo() { git log -1 --format=%B "$1" | sed -n "s/^$2: *//p" | tail -1; }

# Fecha, rama y título de cada ficha guardada. Una punta que ya es la de una petición cerrada (fusionada o no) no cuenta.
FILAS=$(git for-each-ref --format='%(refname:lstrip=3)' 'refs/remotes/origin/claude/*' | while read -r rama; do
  c=$(contenido "origin/$rama")
  f=$(campo "$c" Despensa)
  [ -n "$f" ] || continue
  [[ "$f" =~ ^20[0-9]{2}-[0-9]{2}-[0-9]{2}$ ]] || { echo "$rama trae una fecha que no vale: $f" >&2; continue; }
  [[ "$rama" =~ ^claude/[A-Za-z0-9._-]+$ ]] || { echo "$rama: nombre de rama con signos raros, no se mira" >&2; continue; }
  cerradas=$(gh api "repos/$RE/pulls?state=closed&head=${RE%%/*}:$rama&per_page=100" --jq '.[].head.sha') \
    || { echo "GitHub no contesta: no se sabe qué está ya publicado." >&2; exit 1; }
  case "$cerradas" in *"$(git rev-parse "origin/$rama")"*) continue ;; esac
  printf '%s\t%s\t%s\n' "$f" "$rama" "$(git log -1 --format=%s "$c")"
done | sort)

if [ "$QUIERO" = lista ]; then
  if [ -n "$FILAS" ]; then printf '%s\n' "$FILAS"; else echo "La despensa está vacía."; fi
  exit 0
fi
if [ -n "$QUIERO" ]; then
  RAMA=$(printf '%s\n' "$FILAS" | awk -F'\t' -v r="$QUIERO" '$2 == r {print $2}')
  [ -n "$RAMA" ] || { echo "No está en la despensa: $QUIERO"; exit 1; }
else
  RAMA=$(printf '%s\n' "$FILAS" | awk -F'\t' -v h="$HOY" '$1 != "" && $1 <= h {if (f == "") f = $1; if ($1 == f) print $2}')
  [ -n "$RAMA" ] || { echo "Nada para hoy ($HOY)."; exit 0; }
  [ "$(printf '%s\n' "$RAMA" | wc -l)" = 1 ] || { echo "Hay varias ramas para el mismo día y no se elige sola. Se le dice cuál: despensa.sh <rama>"; echo "$RAMA"; exit 1; }
fi

PUNTA=$(git rev-parse "origin/$RAMA")
C=$(contenido "origin/$RAMA")
REP=$(campo "$C" Repaso-ChatGPT)
H=$(campo "$C" Huella)
TIT=$(git log -1 --format=%s "$C")
CUERPO=$(git log -1 --format=%b "$C" | sed '/^\(Despensa\|Repaso-ChatGPT\|Huella\): /d')
[[ "$REP" =~ ^[A-Za-z0-9._-]+_REPASO\.md$ ]] || { echo "$RAMA no dice qué REPASO la aprobó: no se publica."; exit 1; }
[[ "$H" =~ ^[0-9a-f]{64}$ ]] || { echo "$RAMA no lleva la huella revisada: no se publica."; exit 1; }
# Debajo de la ficha solo puede haber otras fichas (apiladas) o sellos vacíos: el push deja fuera de la rama todo lo de debajo.
for p in $(git rev-list "origin/main..$C~1"); do
  [ -n "$(campo "$p" Despensa)" ] || [ "$(git rev-parse "$p^{tree}")" = "$(git rev-parse "$p~1^{tree}")" ] \
    || { echo "$RAMA lleva debajo un commit que no es una ficha: no se publica ni se toca."; exit 1; }
done
echo "Toca $RAMA · $TIT"

WT=$(mktemp -d)
trap 'git worktree remove --force "$WT" >/dev/null 2>&1 || true' EXIT
git worktree add -q --detach "$WT" origin/main

quieto() {  # «Después de publicar» es quien mueve main: se espera a que acabe
  local i n
  for i in $(seq 1 20); do
    n=$(gh run list -R "$RE" --workflow 'Después de publicar' --limit 3 --json status --jq '[.[] | select(.status != "completed")] | length') || n=0
    [ "$n" = 0 ] && return 0
    sleep "$ESPERA"
  done
  echo "«Después de publicar» sigue en marcha después de esperar: se continúa."
}
sella() {  # la ficha, puesta sobre el main de ahora, y su sello
  git -C "$WT" fetch -q origin '+refs/heads/main:refs/remotes/origin/main'
  git -C "$WT" checkout -q --detach origin/main
  git -C "$WT" cherry-pick "$C" >/dev/null 2>&1 \
    || { git -C "$WT" cherry-pick --abort >/dev/null 2>&1 || true; [ -z "${N:-}" ] || mirar; echo "CHOCA con lo que hay ya publicado: hay que montarla otra vez y pedir confirmación."; exit 3; }
  [ -z "$(git -C "$WT" diff --name-only --no-renames origin/main HEAD -- .github)" ] || { echo "$RAMA toca .github/: no sale por la despensa."; exit 1; }
  local real
  real=$(cd "$WT" && python3 .github/motor/repaso_sello.py huella --base origin/main | sed -n 's/^HUELLA: //p')
  [ "$real" = "$H" ] || { echo "HUELLA DISTINTA: hoy $real y se revisó $H. No se sella: hay que montarla otra vez y pedir confirmación."; exit 3; }
  git -C "$WT" commit -q --allow-empty -m "$TIT

Redactor: Opus
Revisado: $(git -C "$WT" rev-parse HEAD)
Repaso: ficha de la despensa · 0 reparos · revisor ChatGPT · limpio
Conversación del revisor: nueva
Dictamen: SÍ · REPASO $REP · 0 NO · huella $H · revisor ChatGPT

Se deshace revirtiendo la fusión."
  (cd "$WT" && python3 .github/motor/repaso_sello.py comprobar --base origin/main)
  # Si alguien ha tocado o borrado la rama desde que se leyó, no se pisa: el programa se para aquí.
  git -C "$WT" push -q --force-with-lease="refs/heads/$RAMA:$PUNTA" origin "HEAD:refs/heads/$RAMA" \
    || { echo "La rama $RAMA ha cambiado o se ha borrado mientras tanto: no se publica."; exit 4; }
  PUNTA=$(git -C "$WT" rev-parse HEAD)
}
mirar() {  # acaba el programa si la petición ya está cerrada; si GitHub no contesta, se vuelve a mirar en la vuelta siguiente
  local e
  e=$(gh api "repos/$RE/pulls/$N" --jq '"\(.state) \(.merged_at)"') || return 0
  case "$e" in
    "closed null") echo "Cerrada sin fusionar: mirar la petición $N."; exit 4 ;;
    closed*) echo "FUSIONADA $e"; exit 0 ;;
  esac
}

N=""
quieto
sella
N=$(gh api "repos/$RE/pulls?state=open&head=${RE%%/*}:$RAMA" --jq '.[0].number // empty')
[ -n "$N" ] || N=$(gh api -X POST "repos/$RE/pulls" -f title="$TIT" -f head="$RAMA" -f base=main -f body="$CUERPO" --jq .number)
echo "Petición $N: https://github.com/$RE/pull/$N"
OTRAS=0
for _ in $(seq 1 "$VUELTAS"); do
  sleep "$ESPERA"
  mirar
  git fetch -q origin '+refs/heads/main:refs/remotes/origin/main' || continue
  if ! git -C "$WT" merge-base --is-ancestor origin/main HEAD; then
    OTRAS=$((OTRAS + 1))
    [ "$OTRAS" -le 5 ] || { echo "No se fusiona después de cinco vueltas: mirar la petición $N."; exit 4; }
    quieto
    mirar   # main puede haberse movido porque ya ha entrado esta misma ficha
    echo "main se ha movido: vuelta $OTRAS"
    sella
  fi
done
echo "Sin fusionar todavía: mirar la petición $N y gh run list -R $RE."
exit 5
