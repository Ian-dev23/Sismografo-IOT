"""Pruebas de las pantallas: historial, detalle, ranking, control, equipo, exportación a CSV y API del monitor."""
import csv
import io
import os
import re

import pytest

from dashboard import csvexport

from dashboard.tests.test_dashboard import (DISP, app, bd, como_admin, cliente,  # noqa: F401  (fixtures)
                                              evento, poner_equipo_en_linea)

pytestmark = pytest.mark.skipif(
    os.environ.get("SISMO_PROBAR_BD") != "1",
    reason="defina SISMO_PROBAR_BD=1 para correr estas pruebas (borran datos de la base)")


def replica(bd, t_ms, pico=0.2):
    bd.execute("INSERT INTO sismo.eventos (dispositivo_id, t_ms_ref, descartado, inicio, fin, duracion_s, nivel, pico_max_g, rms_max_g, modo, sonora) "
               "VALUES (%s, %s, true, now(), now(), 0.5, 'MODERADO', %s, 0.1, 'normal', false)", (DISP, t_ms, pico))


def filas_csv(respuesta):
    texto = respuesta.get_data(as_text=True)
    assert texto.startswith("﻿")                                  # BOM para Excel
    return list(csv.reader(io.StringIO(texto[1:]), delimiter=";"))


def test_todas_las_pantallas_cargan(cliente, bd):
    como_admin(cliente)
    poner_equipo_en_linea(bd)
    evento(bd, 1, fin=True)
    eid = bd.execute("SELECT id FROM sismo.eventos").fetchone()[0]
    for ruta in ("/", "/historial", "/ranking", "/control", "/equipo", "/acerca", f"/evento/{eid}"):
        r = cliente.get(ruta)
        assert r.status_code == 200, ruta
        assert "Monitor" in r.get_data(as_text=True)                   # la barra de navegación está en todas
    assert cliente.get("/evento/99999").status_code == 404


def test_las_pantallas_exigen_sesion(cliente):
    for ruta in ("/historial", "/ranking", "/control", "/equipo", "/exportar/eventos.csv", "/exportar/lecturas.csv", "/api/lecturas", "/api/eventos_recientes"):
        assert cliente.get(ruta).status_code in (302, 401), ruta


# ------------------------------------------------------------------ historial
def test_historial_filtra_por_nivel_y_oculta_replicas_por_defecto(cliente, bd):
    como_admin(cliente)
    evento(bd, 1, nivel="LEVE", fin=True)
    evento(bd, 2, nivel="FUERTE", fin=True)
    replica(bd, 100)
    html = cliente.get("/historial").get_data(as_text=True)
    assert "2 registros" in html and "Réplica" not in html.split("<tbody>")[1]
    assert "1 registro" in cliente.get("/historial?nivel=FUERTE").get_data(as_text=True)
    assert "3 registros" in cliente.get("/historial?replicas=1").get_data(as_text=True)


def test_historial_pagina_de_a_20(cliente, bd):
    como_admin(cliente)
    for n in range(1, 26):
        evento(bd, n, fin=True)
    html = cliente.get("/historial").get_data(as_text=True)
    assert "Página 1 de 2" in html and "25 registros" in html and "Siguiente" in html
    assert "Página 2 de 2" in cliente.get("/historial?pagina=2").get_data(as_text=True)
    assert "Página 2 de 2" in cliente.get("/historial?pagina=99").get_data(as_text=True)      # se ajusta a la última


def test_historial_con_fechas_invalidas_usa_los_valores_por_defecto(cliente, bd):
    como_admin(cliente)
    assert cliente.get("/historial?desde=no-es-fecha&hasta=tampoco&nivel=XX&pagina=abc").status_code == 200


# ------------------------------------------------------------------ CSV
def test_csv_de_eventos_tiene_columnas_fijas_y_formato_para_excel(cliente, bd):
    como_admin(cliente)
    evento(bd, 1, fin=True, confirmado=True)
    replica(bd, 100)
    r = cliente.get("/exportar/eventos.csv?desde=2020-01-01&hasta=2999-12-31")
    assert r.mimetype == "text/csv" and "attachment" in r.headers["Content-Disposition"]
    assert "sismografo_eventos_2020-01-01_a_2999-12-31.csv" in r.headers["Content-Disposition"]
    filas = filas_csv(r)
    assert filas[0] == list(csvexport.COLUMNAS_EVENTOS)
    assert len(filas) == 2                                            # sin réplicas por defecto
    fila = dict(zip(filas[0], filas[1]))
    assert fila["Tipo"] == "Temblor" and re.fullmatch(r"\d{4}-\d\d-\d\d", fila["Fecha"]) and re.fullmatch(r"\d\d:\d\d:\d\d", fila["Hora inicio"])
    assert fila["Alarma sonora"] == "Sí" and fila["Confirmado por"] == "Botón físico" and fila["Equipo"] == DISP
    r = cliente.get("/exportar/eventos.xlsx?desde=2020-01-01&hasta=2999-12-31")
    assert r.status_code == 200 and r.mimetype.endswith("spreadsheetml.sheet") and r.get_data()[:2] == b"PK"
    assert len(filas_csv(cliente.get("/exportar/eventos.csv?desde=2020-01-01&hasta=2999-12-31&replicas=1"))) == 3


def test_csv_neutraliza_formulas(cliente, bd):
    como_admin(cliente)
    evento(bd, 1, fin=True, confirmado=True)
    bd.execute("UPDATE sismo.eventos SET confirmado_por = '=HYPERLINK(\"http://x\")'")
    celda = filas_csv(cliente.get("/exportar/eventos.csv?desde=2020-01-01&hasta=2999-12-31"))[1][12]
    assert celda.startswith("'=")


def test_csv_de_lecturas_y_limite_de_rango(cliente, bd):
    como_admin(cliente)
    poner_equipo_en_linea(bd)
    filas = filas_csv(cliente.get("/exportar/lecturas.csv?desde=2020-01-01&hasta=2999-12-31".replace("2020-01-01", "2999-12-01")))
    assert filas[0] == list(csvexport.COLUMNAS_LECTURAS)
    r = cliente.get("/exportar/lecturas.csv?desde=2026-01-01&hasta=2026-12-31")
    assert r.status_code == 400 and "demasiado largo" in r.get_data(as_text=True)


def test_csv_de_un_evento(cliente, bd):
    como_admin(cliente)
    poner_equipo_en_linea(bd)
    evento(bd, 1, fin=True)
    eid = bd.execute("SELECT id FROM sismo.eventos").fetchone()[0]
    filas = filas_csv(cliente.get(f"/exportar/evento/{eid}.csv"))
    assert filas[0][0] == "Fecha" and len(filas) >= 2
    assert cliente.get(f"/exportar/evento/{eid}.xlsx").status_code == 200
    assert cliente.get("/exportar/evento/99999.csv").status_code == 404


# ------------------------------------------------------------------ ranking
def test_ranking_ordena_por_pico_y_cuenta_replicas(cliente, bd):
    como_admin(cliente)
    for n, nivel, pico in ((1, "LEVE", 0.08), (2, "FUERTE", 0.47), (3, "MODERADO", 0.21)):
        evento(bd, n, nivel=nivel, fin=True)
        bd.execute("UPDATE sismo.eventos SET pico_max_g = %s WHERE evento_num = %s", (pico, n))
    replica(bd, 100)
    replica(bd, 200)
    html = cliente.get("/ranking?periodo=todo").get_data(as_text=True)
    assert html.index("0,470") < html.index("0,210") < html.index("0,080")
    assert "no es magnitud sísmica" in html
    assert "Réplicas (golpes cortos o pequeños que no llegaron a temblor): <strong>2</strong>" in html
    assert cliente.get("/ranking?periodo=invalido").status_code == 200


# ------------------------------------------------------------------ API del monitor
def test_api_lecturas_devuelve_puntos_franjas_y_umbrales(cliente, bd):
    como_admin(cliente)
    poner_equipo_en_linea(bd)
    evento(bd, 1)
    replica(bd, 100)
    d = cliente.get("/api/lecturas?ventana=60").get_json()
    assert len(d["puntos"]) == 1 and d["hasta"] > d["desde"] and d["hasta"] - d["desde"] == 60000
    assert {e["replica"] for e in d["eventos"]} == {False, True}
    assert set(d["umbrales"]) == {"leve", "moderado", "fuerte"}
    assert cliente.get("/api/lecturas?ventana=999").get_json()["hasta"] - cliente.get("/api/lecturas?ventana=999").get_json()["desde"] >= 299000


def test_api_eventos_recientes_marca_las_replicas(cliente, bd):
    como_admin(cliente)
    evento(bd, 1, fin=True)
    replica(bd, 100)
    d = cliente.get("/api/eventos_recientes").get_json()
    assert len(d["eventos"]) == 2 and any(e["replica"] for e in d["eventos"])
    assert d["ultimo"]["replica"] is False


# ------------------------------------------------------------------ control y equipo
def test_control_muestra_los_valores_y_el_aviso_sin_conexion(cliente, bd):
    como_admin(cliente)
    html = cliente.get("/control").get_data(as_text=True)
    assert 'value="0.05"' in html and 'value="0.3"' in html and "Equipo sin conexión" in html
    assert 'id="c-offline" >' in html or 'id="c-offline" hidden' not in html                  # visible
    poner_equipo_en_linea(bd)
    assert 'id="c-offline" hidden' in cliente.get("/control").get_data(as_text=True)


def test_control_lista_los_ultimos_comandos(cliente, bd):
    t = como_admin(cliente)
    poner_equipo_en_linea(bd)
    cliente.post("/api/comando", json={"cmd": "calibrar"}, headers={"X-CSRF-Token": t})
    html = cliente.get("/control").get_data(as_text=True)
    assert "calibrar" in html and "admin-t" in html
    d = cliente.get("/api/comandos").get_json()["comandos"]
    assert d[0]["cmd"] == "calibrar" and d[0]["estado"] == "enviado"


def test_equipo_muestra_datos_e_historial_de_conexion(cliente, bd):
    como_admin(cliente)
    poner_equipo_en_linea(bd)
    bd.execute("INSERT INTO sismo.estado_dispositivo (dispositivo_id, ts, online) VALUES (%s, now() - interval '1 hour', false)", (DISP,))
    html = cliente.get("/equipo").get_data(as_text=True)
    assert "EN LÍNEA" in html and "-61 dBm" in html and "desconectado" in html and "reconectado" in html


def test_detalle_de_evento_muestra_la_linea_de_tiempo(cliente, bd):
    como_admin(cliente)
    evento(bd, 1, fin=True, confirmado=True)
    eid = bd.execute("SELECT id FROM sismo.eventos").fetchone()[0]
    for tipo, t_ms, extra in (("inicio", 1, '{"nivel": "FUERTE"}'), ("confirmacion", 2, '{"origen": "boton", "respuesta_s": 14.4}'), ("fin", 3, '{"duracion_s": 12.0, "pico_max_g": 0.47}')):
        bd.execute("INSERT INTO sismo.mensajes_evento (evento_id, dispositivo_id, t_ms, tipo, ts, json) VALUES (%s, %s, %s, %s, now() + %s * interval '1 second', %s)",
                   (eid, DISP, t_ms, tipo, t_ms, extra))
    html = cliente.get(f"/evento/{eid}").get_data(as_text=True)
    assert html.index("Inicio") < html.index("Confirmación") < html.rindex("Fin")
    assert "botón físico" in html and "14,4\u00a0s" in html and "no se puede modificar ni borrar" in html     # el filtro "seg" usa espacio que no se parte


# ------------------------------------------------------------------ ventanas largas y miniaturas
def test_ventanas_largas_se_resumen_en_cubetas(cliente, bd):
    como_admin(cliente)
    bd.execute("INSERT INTO sismo.lecturas (dispositivo_id, ts, pico_g, rms_g, estado, modo) "
               "SELECT %s, now() - (g * interval '1 second'), CASE WHEN g = 1000 THEN 0.45 ELSE 0.01 END, 0.005, 'REPOSO', 'normal' "
               "FROM generate_series(1, 7200) g", (DISP,))
    corta = cliente.get("/api/lecturas?ventana=300").get_json()
    assert corta["paso_ms"] == 1000 and len(corta["puntos"]) <= 301
    larga = cliente.get("/api/lecturas?ventana=3600").get_json()
    assert 0 < len(larga["puntos"]) <= 601 and larga["paso_ms"] > 1000
    assert max(p[1] for p in larga["puntos"]) == 0.45                         # el pico máximo no se pierde al resumir
    dia = cliente.get("/api/lecturas?ventana=86400").get_json()
    assert dia["hasta"] - dia["desde"] == 86400 * 1000 and len(dia["puntos"]) <= 601


def test_miniaturas_de_eventos_y_replicas(cliente, bd):
    como_admin(cliente)
    poner_equipo_en_linea(bd)
    evento(bd, 1, fin=True, inicio="now() - interval '30 seconds'")
    replica(bd, 100)
    ids = [r[0] for r in bd.execute("SELECT id FROM sismo.eventos ORDER BY id").fetchall()]
    bd.execute("INSERT INTO sismo.lecturas (dispositivo_id, ts, pico_g, rms_g, estado, modo) "
               "SELECT %s, now() - (g * interval '1 second'), 0.3, 0.1, 'FUERTE', 'normal' FROM generate_series(1, 90) g", (DISP,))
    d = cliente.get("/api/miniaturas?ids=" + ",".join(map(str, ids)) + ",99999").get_json()
    assert set(d["miniaturas"]) == {str(i) for i in ids}                       # el id inexistente se ignora
    real = d["miniaturas"][str(ids[0])]
    assert real["nivel"] == "FUERTE" and real["replica"] is False and 1 <= len(real["picos"]) <= 40
    assert d["miniaturas"][str(ids[1])]["replica"] is True
    assert set(d["umbrales"]) == {"leve", "moderado", "fuerte"}
    assert cliente.get("/api/miniaturas?ids=abc").status_code == 400
    assert cliente.get("/api/miniaturas").get_json()["miniaturas"] == {}


def test_el_historial_trae_una_miniatura_por_fila(cliente, bd):
    como_admin(cliente)
    evento(bd, 1, fin=True)
    html = cliente.get("/historial").get_data(as_text=True)
    assert 'class="mini"' in html and "minigraficas.js" in html


def test_control_avisa_si_el_equipo_no_esta_registrado_en_vez_de_fallar(cliente, bd):
    como_admin(cliente)
    config_guardada = bd.execute("SELECT * FROM sismo.configuracion").fetchall()
    bd.execute("DELETE FROM sismo.configuracion")
    try:
        r = cliente.get("/control")
        assert r.status_code == 200
        html = r.get_data(as_text=True)
        assert "todavía no está registrado" in html and "instalar" in html and "control.js" not in html
    finally:
        for fila in config_guardada:
            bd.execute("INSERT INTO sismo.configuracion VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", fila)


# ------------------------------------------------------------------ alarmas de una ejecución anterior
def estado_con_arranque(bd, uptime_s):
    bd.execute("INSERT INTO sismo.estado_dispositivo (dispositivo_id, ts, online, uptime_s, parametros) VALUES (%s, now(), true, %s, '{}')", (DISP, uptime_s))
    bd.execute("INSERT INTO sismo.lecturas (dispositivo_id, ts, pico_g, rms_g, estado, modo) VALUES (%s, now(), 0.01, 0.005, 'REPOSO', 'normal')", (DISP,))


def test_una_alarma_pendiente_de_antes_del_reinicio_del_equipo_no_se_muestra(cliente, bd):
    """El equipo se reinició (Wokwi: Stop y Play): olvidó su alarma, así que el panel no debe seguir mostrándola."""
    como_admin(cliente)
    evento(bd, 1, fin=True, sesion=111, inicio="now() - interval '10 minutes'")          # alarma fuerte sin confirmar de la ejecución anterior
    estado_con_arranque(bd, uptime_s=30)                                                  # el equipo arrancó hace 30 s
    assert cliente.get("/api/estado").get_json()["alarma"] is None


def test_una_alarma_posterior_al_arranque_sigue_pendiente(cliente, bd):
    como_admin(cliente)
    estado_con_arranque(bd, uptime_s=900)                                                 # arrancó hace 15 min
    evento(bd, 1, fin=True, sesion=222, inicio="now() - interval '5 minutes'")           # ocurrió en esta ejecución
    a = cliente.get("/api/estado").get_json()["alarma"]
    assert a is not None and a["estado"] == "pendiente"


def test_reconexion_wifi_sin_reinicio_conserva_la_alarma(cliente, bd):
    """Sin reiniciar, el tiempo encendido sigue creciendo: la alarma enclavada del equipo sigue pendiente."""
    como_admin(cliente)
    bd.execute("INSERT INTO sismo.estado_dispositivo (dispositivo_id, ts, online, uptime_s, parametros) VALUES (%s, now() - interval '20 minutes', true, 100, '{}')", (DISP,))
    evento(bd, 1, fin=True, sesion=333, inicio="now() - interval '15 minutes'")
    bd.execute("INSERT INTO sismo.estado_dispositivo (dispositivo_id, ts, online) VALUES (%s, now() - interval '10 minutes', false)", (DISP,))
    estado_con_arranque(bd, uptime_s=1500)                                                # volvió: uptime coherente con el mismo arranque
    assert cliente.get("/api/estado").get_json()["alarma"]["estado"] == "pendiente"
