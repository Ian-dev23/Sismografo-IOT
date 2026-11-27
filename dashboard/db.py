"""Conexión a PostgreSQL con el rol sismo_web_admin (el único usuario del dashboard es el administrador).

Ese rol no es superusuario ni dueño de las tablas: solo puede lo que le dan los GRANT y las
políticas RLS (leer los datos, cambiar los parámetros deseados y registrar comandos). Aunque este
código tuviera un error, la base rechaza todo lo demás.
"""
import psycopg
from flask import g

from servidor.comun import config


def conexion():
    if "con" not in g:
        g.con = psycopg.connect(config.dsn("web_admin"))
    return g.con


def conexion_login():
    """Solo para comprobar usuario y clave: usa el rol sismo_auth, que únicamente ve la tabla usuarios."""
    return psycopg.connect(config.dsn("auth"))


def cerrar(_error=None):
    con = g.pop("con", None)
    if con is not None:
        con.close()
