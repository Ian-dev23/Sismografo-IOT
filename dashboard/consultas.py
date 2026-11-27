"""Consultas de lectura para las pantallas: historial, detalle, ranking, equipo y control.

Todas usan la conexión del rol sismo_web_admin (RLS) y devuelven datos simples (diccionarios y listas).
Las fechas de los filtros son días de Panamá (UTC-5): "hasta" incluye el día completo.
"""
from datetime import date, datetime, time as hora, timedelta

from servidor.comun.tiempo import PANAMA, ahora

NIVELES = ("LEVE", "MODERADO", "FUERTE")
POR_PAGINA = 20
MAX_DIAS_LECTURAS = 31          # las lecturas son 1 por segundo: el CSV de un mes ya pesa decenas de MB

COLUMNAS_EVENTO = ("id", "inicio", "fin", "duracion_s", "nivel", "pico_max_g", "rms_max_g", "modo", "sonora",
                   "escalado", "descartado", "confirmado_por", "confirmado_en", "respuesta_s")


def _fecha(texto, defecto):
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return defecto


def filtros(args):
    """Lee los filtros del historial (desde, hasta, nivel, incluir réplicas, página). Valores por defecto: últimos 7 días."""
    hoy = ahora().astimezone(PANAMA).date()
    desde = _fecha(args.get("desde"), hoy - timedelta(days=6))
    hasta = _fecha(args.get("hasta"), hoy)
    if hasta < desde:
        desde, hasta = hasta, desde
    nivel = args.get("nivel", "").upper()
    try:
        pagina = max(1, int(args.get("pagina", 1)))
    except ValueError:
        pagina = 1
    return {
        "desde": desde, "hasta": hasta, "nivel": nivel if nivel in NIVELES else "",
        "replicas": args.get("replicas") == "1", "pagina": pagina,
        "t0": datetime.combine(desde, hora.min, PANAMA), "t1": datetime.combine(hasta + timedelta(days=1), hora.min, PANAMA),
    }


def _donde(f):
    sql = "dispositivo_id = %s AND inicio >= %s AND inicio < %s"
    params = [None, f["t0"], f["t1"]]
    if f["nivel"]:
        sql += " AND nivel = %s"
        params.append(f["nivel"])
    if not f["replicas"]:
        sql += " AND NOT descartado"
    return sql, params


def eventos(con, disp, f, pagina=None):
    sql, params = _donde(f)
    params[0] = disp
    consulta = f"SELECT {', '.join(COLUMNAS_EVENTO)} FROM eventos WHERE {sql} ORDER BY inicio DESC, id DESC"
    if pagina:
        consulta += " LIMIT %s OFFSET %s"
        params += [POR_PAGINA, (pagina - 1) * POR_PAGINA]
    return [dict(zip(COLUMNAS_EVENTO, f_)) for f_ in con.execute(consulta, params).fetchall()]


def contar_eventos(con, disp, f):
    sql, params = _donde(f)
    params[0] = disp
    return con.execute(f"SELECT count(*) FROM eventos WHERE {sql}", params).fetchone()[0]


def evento(con, disp, evento_id):
    fila = con.execute(f"SELECT {', '.join(COLUMNAS_EVENTO)} FROM eventos WHERE id = %s AND dispositivo_id = %s",
                       (evento_id, disp)).fetchone()
    return dict(zip(COLUMNAS_EVENTO, fila)) if fila else None


def linea_de_tiempo(con, evento_id):
    """Mensajes del evento en orden. La bitácora no se puede modificar ni borrar desde la interfaz."""
    filas = con.execute("SELECT tipo, ts, json FROM mensajes_evento WHERE evento_id = %s ORDER BY ts, t_ms", (evento_id,)).fetchall()
    return [{"tipo": t, "ts": ts, "datos": j or {}} for t, ts, j in filas]


def intervalo_de_evento(ev):
    """Rango de lecturas que se muestra en el detalle: 15 s antes del inicio y 15 s después del fin."""
    t0 = ev["inicio"] - timedelta(seconds=15)
    t1 = (ev["fin"] or ahora()) + timedelta(seconds=15)
    return t0, t1


def lecturas_entre(con, disp, t0, t1):
    return con.execute("SELECT ts, pico_g, rms_g, estado, modo FROM lecturas WHERE dispositivo_id = %s "
                       "AND ts >= %s AND ts <= %s ORDER BY ts", (disp, t0, t1)).fetchall()


def ranking(con, disp, periodo):
    """Top 10 por intensidad pico (g) y conteo por nivel. Las réplicas (descartados) se cuentan aparte."""
    t0 = None
    if periodo == "hoy":
        t0 = datetime.combine(ahora().astimezone(PANAMA).date(), hora.min, PANAMA)
    elif periodo == "7d":
        t0 = ahora() - timedelta(days=7)
    cond, params = "dispositivo_id = %s", [disp]
    if t0 is not None:
        cond += " AND inicio >= %s"
        params.append(t0)
    top = con.execute(f"SELECT id, inicio, nivel, pico_max_g, duracion_s FROM eventos WHERE {cond} AND NOT descartado "
                      "ORDER BY pico_max_g DESC, inicio DESC LIMIT 10", params).fetchall()
    cuenta = dict(con.execute(f"SELECT nivel, count(*) FROM eventos WHERE {cond} AND NOT descartado GROUP BY nivel", params).fetchall())
    replicas = con.execute(f"SELECT count(*) FROM eventos WHERE {cond} AND descartado", params).fetchone()[0]
    return {
        "top": [dict(zip(("id", "inicio", "nivel", "pico", "duracion"), f)) for f in top],
        "por_nivel": {n: cuenta.get(n, 0) for n in NIVELES}, "replicas": replicas,
    }


def configuracion(con, disp):
    fila = con.execute("SELECT umbral_leve, umbral_moderado, umbral_fuerte, duracion_min_s, enfriamiento_s, escalamiento_s, "
                       "modo, armado, actualizado_en, actualizado_por FROM configuracion WHERE dispositivo_id = %s", (disp,)).fetchone()
    if not fila:
        return None
    return dict(zip(("leve", "moderado", "fuerte", "duracion_min_s", "enfriamiento_s", "escalamiento_s", "modo", "armado",
                     "actualizado_en", "actualizado_por"), fila))


def umbrales(con, disp, equipo):
    """Umbrales vigentes según el equipo; si aún no informó, los deseados en la configuración."""
    p = equipo.get("parametros") or {}
    if all(k in p for k in ("leve", "moderado", "fuerte")):
        return {"leve": p["leve"], "moderado": p["moderado"], "fuerte": p["fuerte"]}
    c = configuracion(con, disp) or {"leve": 0.05, "moderado": 0.15, "fuerte": 0.30}
    return {"leve": c["leve"], "moderado": c["moderado"], "fuerte": c["fuerte"]}


def comandos_recientes(con, disp, limite=10):
    filas = con.execute("SELECT id, cmd, payload, usuario, ts_envio, ack, ts_ack, respuesta FROM comandos "
                        "WHERE dispositivo_id = %s ORDER BY id DESC LIMIT %s", (disp, limite)).fetchall()
    salida = []
    for id_, cmd, payload, usuario, ts_envio, ack, ts_ack, respuesta in filas:
        if ack:
            estado = "aplicado" if (respuesta or {}).get("ok", True) else "rechazado"
        elif ahora() - ts_envio > timedelta(seconds=15):
            estado = "sin_respuesta"
        else:
            estado = "enviado"
        salida.append({"id": id_, "cmd": cmd, "payload": payload, "usuario": usuario, "ts_envio": ts_envio,
                       "ts_ack": ts_ack, "estado": estado})
    return salida


def ultima_conexion(con, disp):
    fila = con.execute("SELECT ts FROM estado_dispositivo WHERE dispositivo_id = %s AND online ORDER BY ts DESC LIMIT 1", (disp,)).fetchone()
    lec = con.execute("SELECT ts FROM lecturas WHERE dispositivo_id = %s ORDER BY ts DESC LIMIT 1", (disp,)).fetchone()
    candidatos = [x[0] for x in (fila, lec) if x]
    return max(candidatos) if candidatos else None


def historial_de_conexion(con, disp, limite=15):
    """Cambios de conexión (en línea / sin conexión) deducidos de los estados guardados, del más reciente al más viejo."""
    filas = con.execute("SELECT ts, online, pendientes FROM estado_dispositivo WHERE dispositivo_id = %s "
                        "ORDER BY ts, id", (disp,)).fetchall()
    cambios, previo = [], None
    for ts, online, pendientes in filas:
        if previo is None or online != previo:
            cambios.append({"ts": ts, "online": online, "pendientes": pendientes})
        previo = online
    return cambios[::-1][:limite]
