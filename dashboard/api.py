"""API JSON que usa la interfaz: estado en vivo y envío de comandos."""
import json
from datetime import timedelta

import psycopg
from flask import Blueprint, jsonify, request, session
from psycopg import sql

from dashboard import comandos, consultas, db, estado
from dashboard.auth import login_requerido
from servidor.comun import config, tiempo

bp = Blueprint("api", __name__, url_prefix="/api")

SEGUNDOS_SIN_RESPUESTA = 15       # si el equipo no responde con un ack en este tiempo, se avisa


@bp.get("/estado")
@login_requerido
def estado_en_vivo():
    con = db.conexion()
    equipo, alarma, modo, armado, _ = estado.resumen(con, config.DISPOSITIVO_ID)
    return jsonify(estado.a_json(config.DISPOSITIVO_ID, equipo, alarma, modo, armado))


@bp.get("/novedades")
@login_requerido
def novedades():
    """Mensajes nuevos del equipo para los avisos en tiempo real.

    Sin 'desde' devuelve las últimas 15 novedades (historial para el panel, sin avisos emergentes)
    y el cursor 'ultimo'. Con 'desde=<id>' devuelve solo las posteriores (máximo 50).
    Una "réplica" es un evento descartado: un golpe corto o pequeño que no cumple los parámetros
    de un temblor (duración mínima).
    """
    con = db.conexion()
    desde = request.args.get("desde", type=int)
    base = ("SELECT m.id, m.tipo, m.ts, e.nivel, e.pico_max_g, e.duracion_s, e.modo, e.sonora, e.descartado, "
            "e.confirmado_por, m.json->>'origen', m.json->>'respuesta_s', e.id "
            "FROM mensajes_evento m JOIN eventos e ON e.id = m.evento_id WHERE m.dispositivo_id = %s ")
    if desde is None:
        filas = con.execute(base + "ORDER BY m.id DESC LIMIT 15", (config.DISPOSITIVO_ID,)).fetchall()[::-1]
        historial = True
    else:
        filas = con.execute(base + "AND m.id > %s ORDER BY m.id LIMIT 50", (config.DISPOSITIVO_ID, desde)).fetchall()
        historial = False
    items = [{"id": f[0], "tipo": f[1], "ts": tiempo.iso_panama(f[2]), "nivel": f[3], "pico_g": f[4],
              "duracion_s": f[5], "modo": f[6], "sonora": f[7], "replica": f[8], "origen": f[10],
              "confirmada": f[9] is not None,
              "respuesta_s": float(f[11]) if f[11] else None,
              "evento_id": f[12]} for f in filas]                      # para abrir el evento desde el aviso
    ultimo = items[-1]["id"] if items else (desde or 0)
    if desde is None and not items:
        ultimo = 0
    return jsonify(items=items, ultimo=ultimo, historial=historial)


def _ms(dt):
    return int(dt.timestamp() * 1000)


MAX_PUNTOS = 600          # las ventanas largas se resumen en cubetas: se conserva el pico máximo de cada una


def _serie(con, t0, t1):
    """Serie (ms, pico, rms). Hasta ~30 min va completa (1 por segundo); más larga se agrupa en cubetas."""
    segundos = (t1 - t0).total_seconds()
    if segundos <= 1800:
        filas = con.execute("SELECT ts, pico_g, rms_g FROM lecturas WHERE dispositivo_id = %s AND ts >= %s AND ts <= %s ORDER BY ts",
                            (config.DISPOSITIVO_ID, t0, t1)).fetchall()
        return [[_ms(t), p, r] for t, p, r in filas], 1000
    paso = max(1, int(segundos // MAX_PUNTOS))
    filas = con.execute(
        "SELECT to_timestamp(floor(extract(epoch FROM ts) / %s) * %s) AS cubeta, max(pico_g), avg(rms_g) FROM lecturas "
        "WHERE dispositivo_id = %s AND ts >= %s AND ts <= %s GROUP BY cubeta ORDER BY cubeta",
        (paso, paso, config.DISPOSITIVO_ID, t0, t1)).fetchall()
    return [[_ms(t), p, r] for t, p, r in filas], paso * 1000


def _franjas(con, t0, t1):
    filas = con.execute("SELECT inicio, fin, nivel, descartado FROM eventos WHERE dispositivo_id = %s AND inicio <= %s "
                        "AND (fin IS NULL OR fin >= %s) ORDER BY inicio", (config.DISPOSITIVO_ID, t1, t0)).fetchall()
    return [{"inicio": _ms(i), "fin": _ms(f) if f else None, "nivel": n, "replica": d} for i, f, n, d in filas]


@bp.get("/lecturas")
@login_requerido
def lecturas_grafica():
    """Datos del sismograma de la pantalla Monitor: ventana de 1, 5 o 30 minutos."""
    ventana = request.args.get("ventana", 300, type=int)
    if ventana not in (60, 300, 1800, 3600, 86400):
        ventana = 300
    con = db.conexion()
    t1 = tiempo.ahora()
    t0 = t1 - timedelta(seconds=ventana)
    equipo = estado.estado_equipo(con, config.DISPOSITIVO_ID)
    puntos, paso_ms = _serie(con, t0, t1)
    return jsonify(desde=_ms(t0), hasta=_ms(t1), puntos=puntos, paso_ms=paso_ms, eventos=_franjas(con, t0, t1),
                   umbrales=consultas.umbrales(con, config.DISPOSITIVO_ID, equipo))


@bp.get("/evento/<int:evento_id>/lecturas")
@login_requerido
def lecturas_de_evento(evento_id):
    con = db.conexion()
    ev = consultas.evento(con, config.DISPOSITIVO_ID, evento_id)
    if ev is None:
        return jsonify(error="Evento no encontrado."), 404
    t0, t1 = consultas.intervalo_de_evento(ev)
    equipo = estado.estado_equipo(con, config.DISPOSITIVO_ID)
    puntos, paso_ms = _serie(con, t0, t1)
    return jsonify(desde=_ms(t0), hasta=_ms(t1), puntos=puntos, paso_ms=paso_ms, eventos=_franjas(con, t0, t1),
                   umbrales=consultas.umbrales(con, config.DISPOSITIVO_ID, equipo))


@bp.get("/miniaturas")
@login_requerido
def miniaturas():
    """Gráfica pequeña (pico, hasta 40 puntos) de cada evento pedido, para las tablas. ids=1,2,3 (máximo 30)."""
    try:
        ids = [int(x) for x in request.args.get("ids", "").split(",") if x][:30]
    except ValueError:
        return jsonify(error="ids inválidos"), 400
    con = db.conexion()
    salida = {}
    for evento_id in ids:
        ev = consultas.evento(con, config.DISPOSITIVO_ID, evento_id)
        if ev is None:
            continue
        t0 = ev["inicio"] - timedelta(seconds=5)
        t1 = (ev["fin"] or tiempo.ahora()) + timedelta(seconds=5)
        filas = consultas.lecturas_entre(con, config.DISPOSITIVO_ID, t0, t1)
        picos = [f[1] for f in filas]
        if len(picos) > 40:                       # se resume conservando el máximo de cada tramo
            tramo = len(picos) / 40
            picos = [max(picos[int(i * tramo):max(int((i + 1) * tramo), int(i * tramo) + 1)]) for i in range(40)]
        salida[str(evento_id)] = {"picos": picos, "nivel": ev["nivel"], "replica": ev["descartado"]}
    return jsonify(miniaturas=salida, umbrales=consultas.umbrales(con, config.DISPOSITIVO_ID, estado.estado_equipo(con, config.DISPOSITIVO_ID)))


@bp.get("/eventos_recientes")
@login_requerido
def eventos_recientes():
    """Últimos eventos y réplicas para el Monitor, y el máximo del último evento real."""
    con = db.conexion()
    f = consultas.filtros({"desde": "2000-01-01", "hasta": "2999-12-31", "replicas": "1"})
    filas = consultas.eventos(con, config.DISPOSITIVO_ID, f, 1)[:8]
    iso = lambda d: tiempo.iso_panama(d) if d else None
    lista = [{"id": e["id"], "inicio": iso(e["inicio"]), "nivel": e["nivel"], "pico_max_g": e["pico_max_g"],
              "duracion_s": e["duracion_s"], "replica": e["descartado"], "sonora": e["sonora"],
              "confirmado_por": e["confirmado_por"], "respuesta_s": e["respuesta_s"], "en_curso": e["fin"] is None and not e["descartado"]}
             for e in filas]
    ultimo = next((e for e in lista if not e["replica"]), None)
    return jsonify(eventos=lista, ultimo=ultimo)


@bp.get("/comandos")
@login_requerido
def lista_comandos():
    filas = consultas.comandos_recientes(db.conexion(), config.DISPOSITIVO_ID)
    return jsonify(comandos=[{"id": c["id"], "cmd": c["cmd"], "payload": c["payload"], "usuario": c["usuario"],
                              "ts_envio": tiempo.iso_panama(c["ts_envio"]), "estado": c["estado"]} for c in filas])


@bp.post("/comando")
@login_requerido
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
@login_requerido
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
