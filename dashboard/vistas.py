"""Pantallas del dashboard (cada ruta lleva el código de pantalla del diseño: P1, P7...)."""
from flask import Blueprint, render_template

from dashboard import db, estado
from dashboard.auth import login_requerido
from servidor.comun import config

bp = Blueprint("vistas", __name__)


@bp.get("/")
@login_requerido
def monitor():                       # P1 Monitor en vivo (se completa en la siguiente parte)
    equipo, alarma, modo, armado, _ = estado.resumen(db.conexion(), config.DISPOSITIVO_ID)
    return render_template("monitor.html", equipo=equipo, modo=modo, armado=armado)


@bp.get("/acerca")
@login_requerido
def acerca():                        # P7 Acerca de / limitaciones
    return render_template("acerca.html")
