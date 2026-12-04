"""Cierra los eventos que quedaron abiertos (sin hora de fin) de arranques anteriores del equipo.

Uso (desde la raíz del repositorio, con el entorno virtual activo):
    python -m servidor.db.cerrar_eventos_huerfanos

Cuando el equipo se reinicia en medio de un temblor, el mensaje de fin nunca llega y el evento queda abierto:
el sismograma del Monitor lo pinta como una alarma sin terminar, desde su inicio hasta el borde derecho. La
ingesta ya lo corrige sola desde ahora; este script limpia lo que quedó guardado antes. Se puede repetir sin
problema. Usa el rol de la ingesta (no el dueño de la base).
"""
import sys
from datetime import timedelta

import psycopg

from servidor.comun import config
from servidor.ingesta import repositorio

MARGEN_RELOJ_S = 15


def main():
    with psycopg.connect(config.dsn("ingesta")) as con:
        fila = con.execute(
            "SELECT ts, uptime_s FROM estado_dispositivo WHERE dispositivo_id = %s AND online AND uptime_s IS NOT NULL "
            "ORDER BY ts DESC, id DESC LIMIT 1", (config.DISPOSITIVO_ID,)).fetchone()
        if fila is None:
            print("Todavía no hay ningún estado del equipo guardado; no se puede saber cuándo arrancó. Encienda el equipo "
                  "y la ingesta, espere un minuto y repita.")
            return 1
        arranque = fila[0] - timedelta(seconds=fila[1] + MARGEN_RELOJ_S)
        cerrados = repositorio.cerrar_huerfanos(con, config.DISPOSITIVO_ID, arranque)
        con.commit()
    print(f"Equipo {config.DISPOSITIVO_ID}: arrancó hacia {arranque:%Y-%m-%d %H:%M:%S}.")
    print(f"Eventos abiertos de arranques anteriores, ahora cerrados: {len(cerrados)}" + (f" (ids {cerrados})" if cerrados else "."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
