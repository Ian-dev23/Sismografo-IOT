"""Instala la base de datos del sismógrafo: roles, tablas, permisos, RLS y datos iniciales.

Uso (desde la raíz del repositorio, con el entorno virtual activo):
    python -m servidor.db.instalar

Pide la clave del superusuario de PostgreSQL por teclado (no se guarda). Las claves de los
cinco roles de la aplicación salen del archivo .env. Se puede ejecutar más de una vez.
"""
import getpass
import os
import sys
from pathlib import Path

import psycopg
from psycopg import sql

from servidor.comun import config

AQUI = Path(__file__).resolve().parent


def leer_sql(nombre):
    return (AQUI / nombre).read_text(encoding="utf-8")


def claves_roles():
    claves = {}
    for clave_rol, (rol, variable) in config.ROLES.items():
        valor = config.entorno(variable, obligatorio=True)
        if len(valor) < 12:
            raise config.ConfigError(f"{variable} debe tener al menos 12 caracteres.")
        claves[rol] = valor
    if len(set(claves.values())) != len(claves):
        raise config.ConfigError("Cada rol debe tener una clave distinta.")
    return claves


def paso_superusuario(claves):
    usuario = os.environ.get("PG_ADMIN_USUARIO", "postgres")
    clave = os.environ.get("PG_ADMIN_CLAVE") or getpass.getpass(f"Clave del superusuario '{usuario}' de PostgreSQL: ")
    with psycopg.connect(host=config.PG_HOST, port=config.PG_PORT, dbname="postgres",
                         user=usuario, password=clave, autocommit=True) as con:
        con.execute(leer_sql("01_roles.sql"))
        for rol, valor in claves.items():
            con.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(rol), sql.Literal(valor)))
        existe = con.execute("SELECT 1 FROM pg_database WHERE datname = %s", (config.PG_DB,)).fetchone()
        if not existe:
            con.execute(sql.SQL("CREATE DATABASE {} OWNER sismo_owner ENCODING 'UTF8'")
                        .format(sql.Identifier(config.PG_DB)))
            print(f"Base de datos '{config.PG_DB}' creada.")
        else:
            con.execute(sql.SQL("ALTER DATABASE {} OWNER TO sismo_owner").format(sql.Identifier(config.PG_DB)))
    print("Roles creados y claves asignadas.")


def paso_dueno():
    with psycopg.connect(config.dsn("owner"), autocommit=True) as con:
        con.execute(leer_sql("02_esquema.sql"))
        con.execute(leer_sql("03_permisos_rls.sql"))
        con.execute(
            "INSERT INTO sismo.dispositivos (id, nombre, ubicacion) VALUES (%s, %s, %s) "
            "ON CONFLICT (id) DO NOTHING",
            (config.DISPOSITIVO_ID, "Sismógrafo del aula", "Aula del grupo 1GS132"))
        # Valores iniciales de la Tabla 2 del v4.
        con.execute(
            "INSERT INTO sismo.configuracion (dispositivo_id, umbral_leve, umbral_moderado, umbral_fuerte, "
            "duracion_min_s, enfriamiento_s, escalamiento_s, modo, armado, actualizado_por) "
            "VALUES (%s, 0.05, 0.15, 0.30, 2, 10, 20, 'normal', true, 'instalador') "
            "ON CONFLICT (dispositivo_id) DO NOTHING", (config.DISPOSITIVO_ID,))
    print("Tablas, permisos y políticas RLS aplicados.")


def main():
    try:
        claves = claves_roles()
        paso_superusuario(claves)
        paso_dueno()
    except (config.ConfigError, psycopg.Error) as e:
        print("ERROR:", e, file=sys.stderr)
        return 1
    print("Listo. Siguiente paso: crear los usuarios del dashboard con  python -m servidor.db.crear_usuario")
    return 0


if __name__ == "__main__":
    sys.exit(main())
