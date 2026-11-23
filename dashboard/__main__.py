"""Arranca el dashboard:  python -m dashboard

Por defecto solo escucha en esta PC (127.0.0.1). Para verlo desde otras PC de la red del aula,
ponga DASHBOARD_HOST=0.0.0.0 en el archivo .env. Usa HTTP: dentro de una red local de práctica
es aceptable, pero las claves viajan sin cifrar (ver limitaciones en el manual).
"""
import logging
import sys

from waitress import serve

from dashboard import crear_app
from servidor.comun import config


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        app = crear_app()
    except config.ConfigError as e:
        print("ERROR:", e, file=sys.stderr)
        return 1
    host = config.entorno("DASHBOARD_HOST", "127.0.0.1")
    puerto = int(config.entorno("DASHBOARD_PUERTO", "5000"))
    print(f"Dashboard en http://{'localhost' if host == '127.0.0.1' else host}:{puerto}")
    serve(app, host=host, port=puerto, threads=8)
    return 0


if __name__ == "__main__":
    sys.exit(main())
