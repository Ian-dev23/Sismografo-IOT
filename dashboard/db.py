"""Conexión a PostgreSQL con el rol que corresponde a la sesión.

Un administrador usa sismo_web_admin y un observador sismo_web_obs. El rol sale de la sesión
firmada por el servidor, nunca de lo que mande el navegador. Aunque este código tuviera un
error, la base rechaza lo que el rol no puede hacer (GRANT + RLS).
"""
import psycopg
from flask import g, session

from servidor.comun import config


def rol_bd():
    return "web_admin" if session.get("rol") == "administrador" else "web_obs"


def conexion():
    if "con" not in g:
        g.con = psycopg.connect(config.dsn(rol_bd()))
    return g.con


def conexion_login():
    """Solo para comprobar usuario y clave: usa el rol sismo_auth, que únicamente ve la tabla usuarios."""
    return psycopg.connect(config.dsn("auth"))


def cerrar(_error=None):
    con = g.pop("con", None)
    if con is not None:
        con.close()
