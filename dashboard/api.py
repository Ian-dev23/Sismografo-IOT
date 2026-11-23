"""API JSON que usa la interfaz: estado en vivo y envío de comandos."""
import json
from datetime import timedelta

import psycopg
from flask import Blueprint, jsonify, request, session
from psycopg import sql

from dashboard import comandos, db, estado
from dashboard.auth import admin_requerido, login_requerido
from servidor.comun import config, tiempo

bp = Blueprint("api", __name__, url_prefix="/api")

SEGUNDOS_SIN_RESPUESTA = 15       # si el equipo no responde con un ack en este tiempo, se avisa


@bp.get("/estado")
@login_requerido
def estado_en_vivo():
    con = db.conexion()
    equipo, alarma, modo, armado, _ = estado.resumen(con, config.DISPOSITIVO_ID)
    return jsonify(estado.a_json(config.DISPOSITIVO_ID, equipo, alarma, modo, armado))


@bp.post("/comando")
@admin_requerido
def enviar_comando():
    cuerpo = request.get_json(silent=True) or {}
    cmd = cuerpo.get("cmd")
    try:
        payload, cambios = comandos.validar(cmd, cuerpo)
    except comandos.ComandoInvalido as e:
        return jsonify(error=str(e)), 400

    con = db.conexion()
    equipo = estado.estado_equipo(con, config.DISPOSITIVO_ID)
    if equipo["codigo"] != "EN_LINEA":
        return jsonify(error="Equipo sin conexión; el comando no se puede enviar."), 409
    try:
        if cambios:
            columnas = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(c)) for c in cambios)
            con.execute(sql.SQL("UPDATE configuracion SET {}, actualizado_en = now(), actualizado_por = %s "
                                "WHERE dispositivo_id = %s").format(columnas),
                        [*cambios.values(), session["usuario"], config.DISPOSITIVO_ID])
        comando_id = con.execute(
            "INSERT INTO comandos (dispositivo_id, usuario_id, usuario, cmd, payload) VALUES (%s, %s, %s, %s, %s) "
            "RETURNING id", (config.DISPOSITIVO_ID, session["usuario_id"], session["usuario"], cmd,
                             json.dumps(payload))).fetchone()[0]
        con.commit()
    except psycopg.errors.CheckViolation:
        con.rollback()
        return jsonify(error="La base de datos rechazó esos valores."), 400
    return jsonify(id=comando_id, cmd=cmd), 202


@bp.get("/comando/<int:comando_id>")
@admin_requerido
def estado_comando(comando_id):
    fila = db.conexion().execute(
        "SELECT cmd, ack, ts_ack, ts_envio, respuesta, publicado_en FROM comandos "
        "WHERE id = %s AND dispositivo_id = %s", (comando_id, config.DISPOSITIVO_ID)).fetchone()
    if fila is None:
        return jsonify(error="Comando no encontrado."), 404
    cmd, ack, ts_ack, ts_envio, respuesta, publicado = fila
    if ack:
        ok = bool((respuesta or {}).get("ok", True))
        estado_cmd = "aplicado" if ok else "rechazado"
    elif tiempo.ahora() - ts_envio > timedelta(seconds=SEGUNDOS_SIN_RESPUESTA):
        estado_cmd = "sin_respuesta"
    else:
        estado_cmd = "enviado"
    return jsonify(id=comando_id, cmd=cmd, estado=estado_cmd,
                   ts_ack=tiempo.iso_panama(ts_ack) if ts_ack else None)
