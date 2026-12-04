"""Estado del equipo y de la alarma, calculado desde la base de datos.

Lo usan la barra superior, el banner de alarma y las pantallas de monitor y estado.
Todos los usuarios ven el mismo estado (una sola fuente de verdad: la base).
"""
from datetime import timedelta

from servidor.comun import tiempo

SEGUNDOS_EN_LINEA = 15      # si la última lectura llegó hace más, el equipo no está respondiendo


def _segundos(desde, ahora):
    return max(0, int((ahora - desde).total_seconds()))


def estado_equipo(con, disp, ahora=None):
    """Devuelve el estado del equipo y la última lectura.

    - SIN_CONEXION: el broker publicó la última voluntad (online=false) y no han llegado lecturas después.
    - EN_LINEA:     llegó una lectura en los últimos 15 s.
    - SIN_DATOS:    no llegan lecturas, pero tampoco hubo aviso de desconexión (o nunca hubo datos).
    """
    ahora = ahora or tiempo.ahora()
    est = con.execute(
        "SELECT ts, recibido_en, online, uptime_s, mem_libre, rssi_dbm, errores_sensor, pendientes, parametros "
        "FROM estado_dispositivo WHERE dispositivo_id = %s ORDER BY ts DESC, id DESC LIMIT 1", (disp,)).fetchone()
    lec = con.execute(
        "SELECT ts, recibido_en, pico_g, rms_g, estado, modo FROM lecturas "
        "WHERE dispositivo_id = %s ORDER BY ts DESC LIMIT 1", (disp,)).fetchone()

    if est and not est[2] and (lec is None or lec[1] <= est[1]):
        codigo, desde = "SIN_CONEXION", est[0]
    elif lec and _segundos(lec[1], ahora) <= SEGUNDOS_EN_LINEA:
        codigo, desde = "EN_LINEA", None
    else:
        codigo, desde = "SIN_DATOS", (lec[1] if lec else (est[0] if est else None))

    # Los datos del equipo (RSSI, memoria...) vienen del último estado "en línea".
    datos = {"uptime_s": None, "mem_libre": None, "rssi_dbm": None, "errores_sensor": None,
             "pendientes": None, "parametros": None}
    ts_estado = None
    llegada_estado = None        # cuándo llegó al servidor el estado del que salen los parámetros
    if est and est[2]:
        ts_estado = est[0]
        llegada_estado = est[1]
        datos.update(uptime_s=est[3], mem_libre=est[4], rssi_dbm=est[5], errores_sensor=est[6],
                     pendientes=est[7], parametros=est[8])
    else:
        previo = con.execute(
            "SELECT uptime_s, mem_libre, rssi_dbm, errores_sensor, pendientes, parametros, ts, recibido_en "
            "FROM estado_dispositivo WHERE dispositivo_id = %s AND online ORDER BY ts DESC, id DESC LIMIT 1", (disp,)).fetchone()
        if previo:
            ts_estado = previo[6]
            llegada_estado = previo[7]
            datos.update(zip(("uptime_s", "mem_libre", "rssi_dbm", "errores_sensor", "pendientes", "parametros"), previo[:6]))

    # La ingesta guarda una fila de estado por minuto, así que los parámetros de esa fila pueden tener hasta un
    # minuto de retraso. Cuando el equipo aplica un comando de configuración responde con sus parámetros (ack):
    # si ese acuse es más reciente que la última fila de estado, esos son los valores vigentes. Así Control,
    # el gráfico del Monitor y el modo/armado cambian en cuanto el equipo confirma, sin esperar al minuto.
    ack = con.execute(
        "SELECT respuesta -> 'parametros', ts_ack FROM comandos WHERE dispositivo_id = %s AND ack AND ts_ack IS NOT NULL "
        "AND jsonb_typeof(respuesta -> 'parametros') = 'object' ORDER BY ts_ack DESC, id DESC LIMIT 1", (disp,)).fetchone()
    if ack and (llegada_estado is None or ack[1] > llegada_estado):
        datos["parametros"] = ack[0]

    # Momento en que arrancó el equipo: hora del estado menos su tiempo encendido. Si el equipo se reinicia
    # (por ejemplo Stop y Play en Wokwi) olvida sus alarmas, así que las anteriores a este arranque ya no cuentan.
    arranque = ts_estado - timedelta(seconds=datos["uptime_s"]) if ts_estado and datos["uptime_s"] is not None else None

    return {
        "codigo": codigo,
        "desde": desde,
        "arranque": arranque,
        "actualizado_hace_s": _segundos(lec[1], ahora) if lec else None,
        "lectura": None if lec is None else {"ts": lec[0], "pico_g": lec[2], "rms_g": lec[3],
                                             "estado": lec[4], "modo": lec[5]},
        **datos,
    }


NIVELES = ("LEVE", "MODERADO", "FUERTE")


def alarma_vigente(con, disp, arranque=None):
    """La alarma que el banner debe mostrar, o None.

    Una alarma sonora queda PENDIENTE hasta que se confirma (botón físico o dashboard), aunque el
    temblor ya haya terminado. Solo cuentan los eventos del arranque más reciente del equipo: si el
    equipo se reinicia, olvida la alarma y la base no puede seguir mostrándola.
    Orden de prioridad: 1) alarmas sonoras sin confirmar, 2) evento en curso ya confirmado,
    3) evento en curso registrado en silencio (modo noche).
    Si se conoce el momento de arranque del equipo ('arranque'), los eventos anteriores se ignoran: el equipo
    se reinició y ya no tiene esa alarma encendida.
    """
    desde = arranque - timedelta(seconds=15) if arranque else None      # margen por diferencias de reloj
    claves = ("id", "nivel", "inicio", "escalado", "pico_max_g", "modo", "en_curso", "confirmado_por", "confirmado_en", "sonora")
    cols = ("e.id, e.nivel, e.inicio, e.escalado, e.pico_max_g, e.modo, (e.fin IS NULL), "
            "e.confirmado_por, e.confirmado_en, e.sonora")
    ultima_sesion = "(SELECT sesion FROM eventos WHERE dispositivo_id = %s ORDER BY inicio DESC LIMIT 1)"

    pend = con.execute(
        f"SELECT {cols} FROM eventos e WHERE e.dispositivo_id = %s AND NOT e.descartado AND e.sonora "
        f"AND e.confirmado_por IS NULL AND e.sesion = {ultima_sesion} AND (%s::timestamptz IS NULL OR e.inicio >= %s) "
        f"ORDER BY e.inicio", (disp, disp, desde, desde)).fetchall()
    if pend:
        filas = [dict(zip(claves, f)) for f in pend]
        return {
            "id": filas[-1]["id"], "estado": "pendiente", "sonora": True,
            "nivel": max((f["nivel"] for f in filas), key=NIVELES.index),
            "inicio": filas[0]["inicio"], "escalado": any(f["escalado"] for f in filas),
            "pico_max_g": max(f["pico_max_g"] for f in filas), "modo": filas[-1]["modo"],
            "en_curso": any(f["en_curso"] for f in filas), "pendientes": len(filas),
            "confirmado_por": None, "confirmado_en": None,
        }
    abierto = con.execute(
        f"SELECT {cols} FROM eventos e WHERE e.dispositivo_id = %s AND NOT e.descartado AND e.fin IS NULL "
        f"AND e.sesion = {ultima_sesion} AND (%s::timestamptz IS NULL OR e.inicio >= %s) "
        f"ORDER BY e.inicio DESC LIMIT 1", (disp, disp, desde, desde)).fetchone()
    if abierto is None:
        return None
    f = dict(zip(claves, abierto))
    return {**f, "estado": "confirmada" if f["sonora"] else "silencio", "pendientes": 0}


def modo_y_armado(con, disp, equipo):
    """Modo y armado según el equipo (estado más reciente); si aún no informó, los pedidos en configuracion."""
    p = equipo.get("parametros") or {}
    if "modo" in p and "armado" in p:
        return p["modo"], bool(p["armado"]), "equipo"
    fila = con.execute("SELECT modo, armado FROM configuracion WHERE dispositivo_id = %s", (disp,)).fetchone()
    return (fila[0], fila[1], "configuracion") if fila else ("normal", True, "ninguna")


def resumen(con, disp):
    """Todo lo que necesita la barra superior en una sola consulta lógica."""
    equipo = estado_equipo(con, disp)
    alarma = alarma_vigente(con, disp, equipo["arranque"]) if equipo["codigo"] == "EN_LINEA" else None
    modo, armado, fuente = modo_y_armado(con, disp, equipo)
    return equipo, alarma, modo, armado, fuente


def a_json(disp, equipo, alarma, modo, armado):
    """Estructura que lee el navegador (fechas en ISO 8601 con la hora de Panamá)."""
    iso = lambda d: tiempo.iso_panama(d) if d else None
    a = None
    if alarma:
        a = {"id": alarma["id"], "estado": alarma["estado"], "nivel": alarma["nivel"],
             "inicio": iso(alarma["inicio"]), "sonora": alarma["sonora"], "escalada": alarma["escalado"],
             "confirmada": alarma["estado"] == "confirmada", "confirmado_por": alarma["confirmado_por"],
             "confirmado_en": iso(alarma["confirmado_en"]), "pico_max_g": alarma["pico_max_g"],
             "en_curso": alarma["en_curso"], "pendientes": alarma["pendientes"],
             "segundos": _segundos(alarma["inicio"], tiempo.ahora())}
    lec = equipo["lectura"]
    return {
        "dispositivo": disp,
        "equipo": {"estado": equipo["codigo"], "desde": iso(equipo["desde"]),
                   "actualizado_hace_s": equipo["actualizado_hace_s"], "rssi_dbm": equipo["rssi_dbm"],
                   "pendientes": equipo["pendientes"]},
        "lectura": None if lec is None else {"ts": iso(lec["ts"]), "pico_g": lec["pico_g"], "rms_g": lec["rms_g"],
                                             "estado": lec["estado"], "modo": lec["modo"]},
        "modo": modo, "armado": armado, "alarma": a,
        "servidor_ts": iso(tiempo.ahora()),
    }
