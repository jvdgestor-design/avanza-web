"""¿Hay ya hoy una pasada correcta del radar? (respaldo de visibilidad.yml, 05/12/2026)

GitHub no garantiza que un cron se lance: el 05/12/2026 la cita de las 8:37 no creó ninguna ejecución. Por eso
visibilidad.yml tiene una segunda hora de respaldo, y toda pasada programada pregunta antes a este guion si hoy
(día de Madrid, el mismo reloj con el que el motor escribe la fecha) la serie del radar en vigor ya tiene alguna
medida (radar-api.csv desde el 13/12/2026; antes, radar-plan.csv). Una fila solo se escribe cuando una consulta del
radar salió bien, así que sirve de prueba de pasada correcta; un commit «visibilidad:» no, porque también lo deja
una pasada fallida (estado.json).

Salida: 0 = ya hay radar hoy (la pasada programada no hace nada); 1 = no lo hay (trabaja); 2 = uso incorrecto.
Si el fichero no existe o no se puede leer, contesta 1: ante la duda se trabaja (el tope diario del motor sigue
protegiendo el gasto).
"""
import csv
from datetime import datetime
import os
import sys
from zoneinfo import ZoneInfo

MADRID = ZoneInfo("Europe/Madrid")


def hoy_madrid():
    return datetime.now(MADRID).strftime("%Y-%m-%d")


def filas_de_hoy(ruta, hoy):
    """Número de medidas de radar-plan.csv con fecha `hoy` (AAAA-MM-DD). 0 si no existe o no se lee."""
    try:
        with open(ruta, newline="", encoding="utf-8") as f:
            return sum(1 for fila in csv.reader(f) if fila and fila[0].strip().startswith(hoy + " "))
    except (OSError, UnicodeDecodeError, csv.Error):
        return 0


def main(argv):
    if len(argv) not in (2, 3):
        print("uso: radar_hoy.py <radar-plan.csv> [AAAA-MM-DD]", file=sys.stderr)
        return 2
    hoy = argv[2] if len(argv) == 3 else hoy_madrid()
    try:
        datetime.strptime(hoy, "%Y-%m-%d")
    except ValueError:
        print(f"fecha no válida: {hoy}", file=sys.stderr)
        return 2
    n = filas_de_hoy(argv[1], hoy)
    serie = os.path.basename(argv[1])
    if n:
        print(f"Ya hay radar hoy ({hoy}): {n} medidas en {serie}")
        return 0
    print(f"Sin radar hoy ({hoy}) en {serie}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
