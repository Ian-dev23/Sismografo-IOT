"""Operaciones de base de datos de la ingesta. Se conecta SIEMPRE como sismo_ingesta
(nunca como dueño ni superusuario), así que la RLS aplica a todo lo que se hace aquí.

Cada función recibe una conexión psycopg abierta y deja la transacción lista para
confirmar; el llamador hace commit.
"""
from datetime import timedelta

from psycopg.types.json import Jsonb

from servidor.ingesta.mensajes import NIVELES

# --------------------------------------------------------------------------- lecturas
def guardar_lectura(con, disp, l):
    con.execute(
        "INSERT INTO lecturas (dispositivo_id, ts, t_ms, pico_g, rms_g, estado, modo) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (disp, l["ts"], l["t_ms"], l["pico_g"], l["rms_g"], l["estado"], l["modo"]))


# --------------------------------------------------------------------------- estado
def ultimo_online(con, disp):
    """True/False según el último estado guardado; None si no hay ninguno."""
    fila = con.execute("SELECT online FROM estado_dispositivo WHERE dispositivo_id = %s "
                       "ORDER BY ts DESC, id DESC LIMIT 1", (disp,)).fetchone()
    return None if fila is None else fila[0]


def guardar_estado(con, disp, e):
    con.execute(
        "INSERT INTO estado_dispositivo (dispositivo_id, ts, online, uptime_s, mem_libre, rssi_dbm, "
        "errores_sensor, pendientes, parametros) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (disp, e["ts"], e["online"], e["uptime_s"], e["mem_libre"], e["rssi_dbm"],
         e["errores_sensor"], e["pendientes"], Jsonb(e["parametros"]) if e["parametros"] is not None else None))


# --------------------------------------------------------------------------- eventos
def cerrar_huerfanos(con, disp, arranque):
    """Cierra los eventos que quedaron abiertos de un arranque anterior del equipo.

    Un evento solo se cierra cuando llega su mensaje 'fin'. Si el equipo se reinicia en medio de un temblor,
    ese mensaje no llega nunca y el evento quedaba abierto para siempre: el sismograma lo pintaba desde su inicio
    hasta el borde derecho. 'arranque' es el momento en que arrancó el equipo; todo evento (no descartado) que
    empezó antes y sigue abierto se cierra en lo último que se supo de él (su último mensaje, nunca después del
    arranque). Devuelve los ids cerrados."""
    filas = con.execute(
        "UPDATE eventos e SET fin = GREATEST(e.inicio, LEAST(%s, COALESCE("
        "  (SELECT max(m.ts) FROM mensajes_evento m WHERE m.evento_id = e.id),"
        "  e.inicio + make_interval(secs => COALESCE(e.duracion_s, 0))))) "
        "WHERE e.dispositivo_id = %s AND e.fin IS NULL AND NOT e.descartado AND e.inicio < %s RETURNING e.id",
        (arranque, disp, arranque)).fetchall()
    return [f[0] for f in filas]


def _quien_confirmo(con, disp, origen):
    """'boton' para el botón físico; 'web:<usuario>' si fue un comando 'confirmar' reciente del dashboard."""
    if origen == "boton":
        return "boton"
    if origen == "dashboard":
        fila = con.execute(
            "SELECT usuario FROM comandos WHERE dispositivo_id = %s AND cmd = 'confirmar' "
            "AND publicado_en IS NOT NULL AND publicado_en > now() - interval '60 seconds' "
            "ORDER BY id DESC LIMIT 1", (disp,)).fetchone()
        return f"web:{fila[0]}" if fila else "web"
    return None


_UPSERT_EVENTO = """
INSERT INTO eventos (dispositivo_id, sesion, evento_num, inicio, duracion_s, nivel, pico_max_g, rms_max_g,
                     modo, sonora, escalado, confirmado_por, confirmado_en, respuesta_s)
VALUES (%(disp)s, %(sesion)s, %(num)s, %(inicio)s, %(dur)s, %(nivel)s, %(pico)s, %(rms)s,
        %(modo)s, %(sonora)s, %(escalado)s, %(conf_por)s, %(conf_en)s, %(resp)s)
ON CONFLICT (dispositivo_id, sesion, evento_num) WHERE NOT descartado DO UPDATE SET
    duracion_s = GREATEST(eventos.duracion_s, EXCLUDED.duracion_s),
    nivel = CASE WHEN array_position(%(orden)s::text[], EXCLUDED.nivel)
                      > array_position(%(orden)s::text[], eventos.nivel)
                 THEN EXCLUDED.nivel ELSE eventos.nivel END,
    pico_max_g = GREATEST(eventos.pico_max_g, EXCLUDED.pico_max_g),
    rms_max_g = GREATEST(eventos.rms_max_g, EXCLUDED.rms_max_g),
    sonora = eventos.sonora OR EXCLUDED.sonora,
    escalado = CASE WHEN %(reinicia)s THEN false ELSE eventos.escalado OR EXCLUDED.escalado END,
    confirmado_por = CASE WHEN %(reinicia)s THEN NULL
                          ELSE COALESCE(eventos.confirmado_por, EXCLUDED.confirmado_por) END,
    confirmado_en = CASE WHEN %(reinicia)s THEN NULL
                         ELSE COALESCE(eventos.confirmado_en, EXCLUDED.confirmado_en) END,
    respuesta_s = CASE WHEN %(reinicia)s THEN NULL
                       ELSE COALESCE(eventos.respuesta_s, EXCLUDED.respuesta_s) END,
    fin = CASE WHEN %(es_fin)s THEN eventos.inicio + make_interval(secs => EXCLUDED.duracion_s)
               ELSE eventos.fin END
RETURNING id
"""

_INSERT_DESCARTADO = """
INSERT INTO eventos (dispositivo_id, sesion, t_ms_ref, descartado, inicio, fin, duracion_s, nivel,
                     pico_max_g, rms_max_g, modo, sonora)
VALUES (%(disp)s, %(sesion)s, %(t_ms)s, true, %(inicio)s, %(ts)s, %(dur)s, %(nivel)s,
        %(pico)s, %(rms)s, %(modo)s, false)
ON CONFLICT (dispositivo_id, sesion, t_ms_ref) WHERE descartado DO UPDATE SET nivel = EXCLUDED.nivel
RETURNING id
"""


def guardar_evento(con, disp, ev):
    """Aplica un mensaje de .../eventos. Devuelve True si era nuevo y False si ya estaba (QoS 1 repetido)."""
    ya = con.execute(
        "SELECT 1 FROM mensajes_evento WHERE dispositivo_id = %s AND sesion = %s AND t_ms = %s AND tipo = %s",
        (disp, ev["sesion"], ev["t_ms"], ev["tipo"])).fetchone()
    if ya:
        return False

    tipo, ts, dur = ev["tipo"], ev["ts"], ev["duracion_s"]
    inicio = ts - timedelta(seconds=dur)
    if tipo == "descartado":
        evento_id = con.execute(_INSERT_DESCARTADO, {
            "disp": disp, "sesion": ev["sesion"], "t_ms": ev["t_ms"], "inicio": inicio, "ts": ts,
            "dur": dur, "nivel": ev["nivel"], "pico": ev["pico_max_g"], "rms": ev["rms_max_g"],
            "modo": ev["modo"]}).fetchone()[0]
    else:
        origen = ev["origen"] if tipo == "confirmacion" else ev["confirmado_por"]
        quien = _quien_confirmo(con, disp, origen)
        confirma = tipo == "confirmacion" or (tipo == "fin" and quien is not None)
        evento_id = con.execute(_UPSERT_EVENTO, {
            "disp": disp, "sesion": ev["sesion"], "num": ev["evento_num"], "inicio": inicio, "dur": dur,
            "nivel": ev["nivel"], "pico": ev["pico_max_g"], "rms": ev["rms_max_g"], "modo": ev["modo"],
            "sonora": ev["sonora"], "escalado": tipo == "escalamiento",
            "conf_por": quien if confirma else None, "conf_en": ts if tipo == "confirmacion" else None,
            "resp": ev["respuesta_s"] if tipo == "confirmacion" else None,
            "orden": list(NIVELES), "reinicia": tipo == "cambio_nivel", "es_fin": tipo == "fin"}).fetchone()[0]

    con.execute(
        "INSERT INTO mensajes_evento (evento_id, dispositivo_id, sesion, t_ms, tipo, ts, json) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        (evento_id, disp, ev["sesion"], ev["t_ms"], tipo, ts, Jsonb(ev["crudo"])))
    if tipo == "confirmacion":
        # Una confirmación apaga la alarma del equipo: también cubre los eventos anteriores que
        # seguían sin confirmar (el equipo solo recuerda la alarma más reciente).
        con.execute(
            "UPDATE eventos SET confirmado_por = %s, confirmado_en = %s "
            "WHERE dispositivo_id = %s AND sesion = %s AND NOT descartado AND sonora "
            "AND confirmado_por IS NULL AND evento_num < %s",
            (_quien_confirmo(con, disp, ev["origen"]), ts, disp, ev["sesion"], ev["evento_num"]))
    return True


# --------------------------------------------------------------------------- comandos
def comandos_por_publicar(con, disp, vigencia_s=30):
    """Comandos del dashboard que aún no se publicaron. Los de más de 'vigencia_s' se dejan vencer."""
    return con.execute(
        "SELECT id, cmd, payload FROM comandos WHERE dispositivo_id = %s AND publicado_en IS NULL "
        "AND ts_envio > now() - make_interval(secs => %s) ORDER BY id", (disp, vigencia_s)).fetchall()


def marcar_publicado(con, comando_id):
    con.execute("UPDATE comandos SET publicado_en = now() WHERE id = %s AND publicado_en IS NULL",
                (comando_id,))


def registrar_ack(con, disp, ack):
    """Marca el comando como respondido. Con 'id' en el ack se busca ese comando; si no (firmware
    antiguo), el más viejo publicado y sin ack con el mismo nombre. Devuelve el id o None."""
    if ack["id"] is not None:
        fila = con.execute(
            "UPDATE comandos SET ack = true, ts_ack = now(), respuesta = %s "
            "WHERE id = %s AND dispositivo_id = %s AND NOT ack RETURNING id, usuario",
            (Jsonb(ack["crudo"]), ack["id"], disp)).fetchone()
    else:
        fila = con.execute(
            "UPDATE comandos SET ack = true, ts_ack = now(), respuesta = %s WHERE id = ("
            "  SELECT id FROM comandos WHERE dispositivo_id = %s AND cmd = %s AND publicado_en IS NOT NULL "
            "  AND NOT ack ORDER BY id LIMIT 1) RETURNING id, usuario",
            (Jsonb(ack["crudo"]), disp, ack["cmd"])).fetchone()
    if fila and ack["cmd"] == "confirmar" and ack["ok"]:
        _confirmar_pendientes(con, disp, fila[1])
    return fila[0] if fila else None


def _confirmar_pendientes(con, disp, usuario):
    """El equipo confirmó que apagó la alarma: las alarmas sonoras que seguían pendientes en la base se
    cierran con ese usuario. Así el panel no queda atascado aunque el equipo no haya enviado el evento
    'confirmacion' de cada una (por ejemplo, tras un reinicio o con un firmware antiguo)."""
    con.execute(
        "UPDATE eventos SET confirmado_por = %s, confirmado_en = now() "
        "WHERE dispositivo_id = %s AND NOT descartado AND sonora AND confirmado_por IS NULL "
        "AND sesion = (SELECT sesion FROM eventos WHERE dispositivo_id = %s ORDER BY inicio DESC LIMIT 1)",
        (f"web:{usuario}", disp, disp))
