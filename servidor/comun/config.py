"""Configuración compartida por la ingesta, el dashboard y los scripts de la base.

Todo valor sensible sale del archivo .env de la raíz del repositorio (que no se sube).
Plantilla con valores falsos: .env.ejemplo
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo

RAIZ = Path(__file__).resolve().parents[2]
load_dotenv(RAIZ / ".env")

# Nombre de cada rol de base de datos y la variable de entorno con su clave.
ROLES = {
    "owner": ("sismo_owner", "CLAVE_PG_OWNER"),
    "ingesta": ("sismo_ingesta", "CLAVE_PG_INGESTA"),
    "web_obs": ("sismo_web_obs", "CLAVE_PG_WEB_OBS"),
    "web_admin": ("sismo_web_admin", "CLAVE_PG_WEB_ADMIN"),
    "auth": ("sismo_auth", "CLAVE_PG_AUTH"),
}

MARCADOR = "CAMBIAR_ESTA_CLAVE"


class ConfigError(RuntimeError):
    """Falta un dato de configuración o sigue con el valor de la plantilla."""


def entorno(nombre, defecto=None, obligatorio=False):
    valor = os.environ.get(nombre, defecto)
    if obligatorio and (valor is None or valor == "" or MARCADOR in valor):
        raise ConfigError(f"Falta definir {nombre} en el archivo .env (copie .env.ejemplo y cambie las claves).")
    return valor


PG_HOST = entorno("PG_HOST", "localhost")
PG_PORT = int(entorno("PG_PORT", "5432"))
PG_DB = entorno("PG_DB", "sismografo")
DISPOSITIVO_ID = entorno("DISPOSITIVO_ID", "sismo-esp32-01")
ZONA_HORARIA = "America/Panama"


def dsn(rol):
    """Cadena de conexión para uno de los roles de ROLES ('ingesta', 'web_obs', ...)."""
    usuario, variable = ROLES[rol]
    return make_conninfo(
        host=PG_HOST, port=PG_PORT, dbname=PG_DB, user=usuario,
        password=entorno(variable, obligatorio=True),
        options="-c search_path=sismo",
        application_name=f"sismografo-{rol}",
    )


# ---- Broker MQTT (HiveMQ CE) ----
MQTT_HOST = entorno("MQTT_HOST", "localhost")
MQTT_PUERTO = int(entorno("MQTT_PUERTO", "8883"))
MQTT_TLS = entorno("MQTT_TLS", "1") == "1"
MQTT_CA = entorno("MQTT_CA", "")          # ruta al certificado de la CA del broker (opcional)
MQTT_USUARIO = entorno("MQTT_USUARIO", "servidor")
MQTT_CLAVE = entorno("MQTT_CLAVE", "")
TOPICO_BASE = "utp/sismografo/" + DISPOSITIVO_ID
