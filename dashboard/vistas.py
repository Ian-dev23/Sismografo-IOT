"""Pantallas del dashboard (cada ruta lleva el código de pantalla del diseño: P1 a P7)."""
from datetime import timedelta

import psycopg
from flask import Blueprint, Response, abort, render_template, request, url_for

from dashboard import consultas, csvexport, db, estado, xlsxexport
from dashboard.auth import login_requerido
from servidor.comun import config
from servidor.comun.tiempo import ahora

bp = Blueprint("vistas", __name__)
DISP = config.DISPOSITIVO_ID


def _resumen():
    equipo, alarma, modo, armado, _ = estado.resumen(db.conexion(), DISP)
    return equipo, alarma, modo, armado


@bp.get("/")
@login_requerido
def monitor():                       # P1 Monitor en vivo: los datos se actualizan solos desde /api
    equipo, _, modo, armado = _resumen()
    return render_template("monitor.html", equipo=equipo, modo=modo, armado=armado)


@bp.get("/historial")
@login_requerido
def historial():                     # P2 Historial de eventos
    f = consultas.filtros(request.args)
    con = db.conexion()
    total = consultas.contar_eventos(con, DISP, f)
    paginas = max(1, -(-total // consultas.POR_PAGINA))
    pagina = min(f["pagina"], paginas)
    filas = consultas.eventos(con, DISP, f, pagina)
    consulta = {"desde": f["desde"].isoformat(), "hasta": f["hasta"].isoformat(), "nivel": f["nivel"],
                "replicas": "1" if f["replicas"] else None}
    enlace = lambda p: url_for("vistas.historial", pagina=p, **{k: v for k, v in consulta.items() if v})
    return render_template("historial.html", f=f, filas=filas, total=total, pagina=pagina, paginas=paginas,
                           enlace=enlace, consulta={k: v for k, v in consulta.items() if v},
                           niveles=consultas.NIVELES)


@bp.get("/evento/<int:evento_id>")
@login_requerido
def detalle_evento(evento_id):       # P3 Detalle de evento
    con = db.conexion()
    ev = consultas.evento(con, DISP, evento_id)
    if ev is None:
        abort(404)
    return render_template("evento.html", ev=ev, linea=consultas.linea_de_tiempo(con, evento_id))


@bp.get("/ranking")
@login_requerido
def ranking():                       # P4 Ranking por intensidad pico
    periodo = request.args.get("periodo", "7d")
    if periodo not in ("hoy", "7d", "todo"):
        periodo = "7d"
    datos = consultas.ranking(db.conexion(), DISP, periodo)
    total = sum(datos["por_nivel"].values())
    return render_template("ranking.html", periodo=periodo, r=datos, total=total,
                           maximo=max([e["pico"] for e in datos["top"]] or [1]))


@bp.get("/control")
@login_requerido
def control():                       # P5 Control remoto
    con = db.conexion()
    equipo = estado.estado_equipo(con, DISP)
    return render_template("control.html", cfg=consultas.configuracion(con, DISP), equipo=equipo,
                           vigentes=equipo.get("parametros") or {}, comandos=consultas.comandos_recientes(con, DISP))


@bp.get("/equipo")
@login_requerido
def equipo():                        # P6 Estado del dispositivo
    con = db.conexion()
    e = estado.estado_equipo(con, DISP)
    return render_template("equipo.html", e=e, ultima=consultas.ultima_conexion(con, DISP),
                           historial=consultas.historial_de_conexion(con, DISP))


@bp.get("/acerca")
@login_requerido
def acerca():                        # P7 Acerca de / limitaciones
    return render_template("acerca.html")


# ---------------------------------------------------------------- exportación a CSV
def _texto(mensaje, codigo=400):
    return Response(mensaje, status=codigo, mimetype="text/plain; charset=utf-8")


def _eventos_cronologicos(f):
    # La consulta del historial viene de la más reciente a la más antigua; los archivos van en orden cronológico.
    return reversed(consultas.eventos(db.conexion(), DISP, f))


@bp.get("/exportar/eventos.csv")
@login_requerido
def exportar_eventos():
    f = consultas.filtros(request.args)
    filas = [csvexport.fila_evento(DISP, e) for e in _eventos_cronologicos(f)]
    return csvexport.respuesta(f"sismografo_eventos_{f['desde']}_a_{f['hasta']}.csv", csvexport.COLUMNAS_EVENTOS, filas)


@bp.get("/exportar/eventos.xlsx")
@login_requerido
def exportar_eventos_excel():
    f = consultas.filtros(request.args)
    filas = [csvexport.valores_evento(DISP, e) for e in _eventos_cronologicos(f)]
    return xlsxexport.respuesta(f"sismografo_eventos_{f['desde']}_a_{f['hasta']}.xlsx", "Eventos", csvexport.EVENTOS, filas)


@bp.get("/exportar/lecturas.csv")
@login_requerido
def exportar_lecturas():
    f = consultas.filtros(request.args)
    if (f["hasta"] - f["desde"]).days + 1 > consultas.MAX_DIAS_LECTURAS:
        return _texto(f"El rango es demasiado largo: las lecturas son 1 por segundo. Elija como máximo "
                      f"{consultas.MAX_DIAS_LECTURAS} días.")
    return csvexport.respuesta(f"sismografo_lecturas_{f['desde']}_a_{f['hasta']}.csv", csvexport.COLUMNAS_LECTURAS, _lecturas_en_flujo(f))


def _lecturas_en_flujo(f):
    """Lee las lecturas en streaming con una conexión propia (la de la petición ya se cierra al responder)."""
    with psycopg.connect(config.dsn("web_admin")) as con:
        flujo = con.cursor().stream("SELECT ts, pico_g, rms_g, estado, modo FROM lecturas WHERE dispositivo_id = %s "
                                    "AND ts >= %s AND ts < %s ORDER BY ts", (DISP, f["t0"], f["t1"]))
        for r in flujo:
            yield csvexport.fila_lectura(DISP, *r)


def _lecturas_de_evento(evento_id):
    con = db.conexion()
    ev = consultas.evento(con, DISP, evento_id)
    if ev is None:
        abort(404)
    t0, t1 = consultas.intervalo_de_evento(ev)
    return consultas.lecturas_entre(con, DISP, t0, t1)


@bp.get("/exportar/evento/<int:evento_id>.csv")
@login_requerido
def exportar_un_evento(evento_id):
    filas = [csvexport.fila_lectura(DISP, *r[:5]) for r in _lecturas_de_evento(evento_id)]
    return csvexport.respuesta(f"sismografo_evento_{evento_id}_lecturas.csv", csvexport.COLUMNAS_LECTURAS, filas)


@bp.get("/exportar/evento/<int:evento_id>.xlsx")
@login_requerido
def exportar_un_evento_excel(evento_id):
    filas = [csvexport.valores_lectura(DISP, *r[:5]) for r in _lecturas_de_evento(evento_id)]
    return xlsxexport.respuesta(f"sismografo_evento_{evento_id}_lecturas.xlsx", f"Evento {evento_id}", csvexport.LECTURAS, filas)
