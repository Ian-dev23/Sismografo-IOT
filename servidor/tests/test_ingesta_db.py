"""Pruebas de la ingesta contra PostgreSQL real (con RLS). Se saltan si no hay base configurada.

Necesitan las variables de entorno del .env (PG_*, CLAVE_PG_*) y la base ya instalada con
    python -m servidor.db.instalar
ATENCIÓN: vacían las tablas de datos (lecturas, eventos, comandos...). Úselas solo en una
base de prueba o antes de la demostración, nunca con datos que se quieran conservar.
"""
import json
import os

import psycopg
import pytest

from servidor.comun import config
from servidor.ingesta.servicio import Ingesta

pytestmark = pytest.mark.skipif(
    os.environ.get("SISMO_PROBAR_BD") != "1",
    reason="defina SISMO_PROBAR_BD=1 para correr estas pruebas (borran los datos de la base)")

BASE = config.TOPICO_BASE
DISP = config.DISPOSITIVO_ID


def pub(servicio, clase, datos, retenido=False):
    return servicio.procesar(f"{BASE}/{clase}", json.dumps(datos).encode(), retenido=retenido)


def evento(tipo, t_ms, **extra):
    d = {"tipo": tipo, "evento_id": 3, "t_ms": t_ms, "nivel": "LEVE", "pico_max_g": 0.08, "rms_max_g": 0.05,
         "duracion_s": 2.0, "modo": "normal", "sonora": True}
    d.update(extra)
    return d


@pytest.fixture()
def bd():
    with psycopg.connect(config.dsn("owner"), autocommit=True) as dueno:
        dueno.execute("TRUNCATE sismo.mensajes_evento, sismo.eventos, sismo.lecturas, "
                      "sismo.estado_dispositivo, sismo.comandos RESTART IDENTITY CASCADE")
        dueno.execute("INSERT INTO sismo.usuarios (usuario, hash_clave, rol) VALUES ('ian', 'x', 'administrador') "
                      "ON CONFLICT (usuario) DO NOTHING")
        yield dueno


@pytest.fixture()
def servicio(bd):
    s = Ingesta(config.dsn("ingesta"))
    yield s
    for con in (s._con_msg, s._con_cmd):
        if con is not None and not con.closed:
            con.close()


def una_fila(bd, consulta, *params):
    return bd.execute(consulta, params).fetchone()


def test_lectura_se_guarda(servicio, bd):
    assert pub(servicio, "lecturas", {"ts": "2026-11-22T10:00:02-05:00", "t_ms": 1000, "pico_g": 0.21,
                                      "rms_g": 0.1, "estado": "MODERADO", "modo": "normal"})
    assert una_fila(bd, "SELECT count(*), max(pico_g) FROM sismo.lecturas") == (1, 0.21)


def test_mensaje_invalido_no_guarda_ni_rompe(servicio, bd):
    assert not servicio.procesar(f"{BASE}/lecturas", b"{roto")
    assert not pub(servicio, "lecturas", {"pico_g": "mucho", "rms_g": 0, "estado": "LEVE", "modo": "normal"})
    assert not servicio.procesar("otro/topico", b"{}")
    assert una_fila(bd, "SELECT count(*) FROM sismo.lecturas") == (0,)


def test_ciclo_completo_de_un_evento(servicio, bd):
    pub(servicio, "eventos", evento("inicio", 7500))
    pub(servicio, "eventos", evento("cambio_nivel", 15500, nivel="MODERADO", pico_max_g=0.2,
                                    duracion_s=10.0))
    pub(servicio, "eventos", evento("cambio_nivel", 25500, nivel="FUERTE", pico_max_g=0.46,
                                    duracion_s=20.0))
    pub(servicio, "eventos", evento("escalamiento", 45500, nivel="FUERTE", pico_max_g=0.46, duracion_s=40.0))
    pub(servicio, "eventos", evento("confirmacion", 47000, nivel="FUERTE", pico_max_g=0.46, duracion_s=41.5,
                                    origen="boton", respuesta_s=14.4))
    pub(servicio, "eventos", evento("fin", 74000, nivel="FUERTE", pico_max_g=0.471, rms_max_g=0.325,
                                    duracion_s=60.0, confirmado_por="boton"))
    fila = una_fila(bd, "SELECT count(*), max(nivel), max(pico_max_g), max(duracion_s), bool_or(escalado), "
                        "max(confirmado_por), max(respuesta_s), bool_and(fin IS NOT NULL) FROM sismo.eventos")
    # escalado vuelve a false al subir de nivel, pero aquí el escalamiento llegó después: queda en true.
    assert fila == (1, "FUERTE", 0.471, 60.0, True, "boton", 14.4, True)
    assert una_fila(bd, "SELECT count(*) FROM sismo.mensajes_evento") == (6,)


def test_mensaje_repetido_qos1_no_duplica(servicio, bd):
    e = evento("inicio", 7500)
    assert pub(servicio, "eventos", e) is True
    assert pub(servicio, "eventos", e) is False
    assert una_fila(bd, "SELECT count(*) FROM sismo.eventos") == (1,)
    d = {"tipo": "descartado", "t_ms": 6500, "nivel": "MODERADO", "pico_max_g": 0.23, "rms_max_g": 0.1,
         "duracion_s": 1.0, "modo": "normal"}
    assert pub(servicio, "eventos", d) is True
    assert pub(servicio, "eventos", d) is False
    assert una_fila(bd, "SELECT count(*) FROM sismo.eventos WHERE descartado") == (1,)


def test_reinicio_del_equipo_no_mezcla_eventos(servicio, bd):
    pub(servicio, "eventos", evento("inicio", 7500, evento_id=1, sesion=111))
    pub(servicio, "eventos", evento("inicio", 7500, evento_id=1, sesion=222))   # mismo número, otro arranque
    assert una_fila(bd, "SELECT count(*) FROM sismo.eventos WHERE NOT descartado") == (2,)


def test_descartado_se_guarda_aparte(servicio, bd):
    pub(servicio, "eventos", {"tipo": "descartado", "evento_id": 5, "t_ms": 6500, "nivel": "MODERADO",
                              "pico_max_g": 0.235, "rms_max_g": 0.1, "duracion_s": 1.0, "modo": "normal"})
    assert una_fila(bd, "SELECT descartado, evento_num, nivel, duracion_s FROM sismo.eventos") == \
        (True, None, "MODERADO", 1.0)


def test_subir_de_nivel_despues_de_confirmar_reinicia_la_confirmacion(servicio, bd):
    pub(servicio, "eventos", evento("inicio", 7500))
    pub(servicio, "eventos", evento("confirmacion", 9000, origen="boton", respuesta_s=1.5))
    assert una_fila(bd, "SELECT confirmado_por FROM sismo.eventos") == ("boton",)
    pub(servicio, "eventos", evento("cambio_nivel", 12000, nivel="FUERTE", pico_max_g=0.4))
    assert una_fila(bd, "SELECT confirmado_por, confirmado_en, escalado FROM sismo.eventos") == (None, None, False)


def test_estado_y_ultima_voluntad(servicio, bd):
    assert pub(servicio, "estado", {"online": True, "uptime_s": 10, "rssi_dbm": -60, "parametros": {"leve": 0.05}})
    assert not pub(servicio, "estado", {"online": True, "uptime_s": 20})          # misma situación <60 s
    assert pub(servicio, "estado", {"online": False})                             # última voluntad: cambia
    assert una_fila(bd, "SELECT count(*), bool_or(online) FROM sismo.estado_dispositivo") == (2, True)
    # estado retenido que coincide con lo que ya sabe la base: se ignora
    assert not pub(servicio, "estado", {"online": False}, retenido=True)


def test_comando_se_publica_y_el_ack_lo_cierra(servicio, bd):
    class Falso:
        publicados = []

        def is_connected(self):
            return True

        def publish(self, topico, texto, qos):
            Falso.publicados.append((topico, json.loads(texto), qos))
            return type("I", (), {"rc": 0})()

    servicio.cliente = Falso()
    uid = una_fila(bd, "SELECT id FROM sismo.usuarios WHERE usuario = 'ian'")[0]
    bd.execute("INSERT INTO sismo.comandos (dispositivo_id, usuario_id, usuario, cmd, payload) "
               "VALUES (%s, %s, 'ian', 'config', %s)", (DISP, uid, json.dumps({"fuerte": 0.35})))
    assert servicio.publicar_comandos() == 1
    assert servicio.publicar_comandos() == 0                                       # ya no está pendiente
    topico, msg, qos = Falso.publicados[0]
    assert (topico, qos, msg["cmd"], msg["fuerte"]) == (f"{BASE}/cmd", 1, "config", 0.35)
    assert pub(servicio, "cmd/ack", {"cmd": "config", "ok": True, "id": msg["id"], "parametros": {"fuerte": 0.35}})
    assert una_fila(bd, "SELECT ack, ts_ack IS NOT NULL, respuesta->>'ok' FROM sismo.comandos") == \
        (True, True, "true")


def test_ack_sin_id_de_firmware_antiguo(servicio, bd):
    uid = una_fila(bd, "SELECT id FROM sismo.usuarios WHERE usuario = 'ian'")[0]
    bd.execute("INSERT INTO sismo.comandos (dispositivo_id, usuario_id, usuario, cmd, publicado_en) "
               "VALUES (%s, %s, 'ian', 'modo', now())", (DISP, uid))
    assert pub(servicio, "cmd/ack", {"cmd": "modo", "ok": True})
    assert una_fila(bd, "SELECT ack FROM sismo.comandos") == (True,)


def test_confirmacion_desde_el_dashboard_registra_el_usuario(servicio, bd):
    uid = una_fila(bd, "SELECT id FROM sismo.usuarios WHERE usuario = 'ian'")[0]
    bd.execute("INSERT INTO sismo.comandos (dispositivo_id, usuario_id, usuario, cmd, publicado_en) "
               "VALUES (%s, %s, 'ian', 'confirmar', now())", (DISP, uid))
    pub(servicio, "eventos", evento("inicio", 7500))
    pub(servicio, "eventos", evento("confirmacion", 9000, origen="dashboard", respuesta_s=1.5))
    pub(servicio, "eventos", evento("fin", 20000, duracion_s=10.0, confirmado_por="dashboard"))
    assert una_fila(bd, "SELECT confirmado_por, respuesta_s FROM sismo.eventos") == ("web:ian", 1.5)


def test_confirmar_tambien_cubre_los_eventos_anteriores_sin_confirmar(servicio, bd):
    pub(servicio, "eventos", evento("inicio", 7500, evento_id=1))
    pub(servicio, "eventos", evento("fin", 20000, evento_id=1, duracion_s=12.0))        # termina sin confirmar
    pub(servicio, "eventos", evento("inicio", 90000, evento_id=2))
    pub(servicio, "eventos", evento("confirmacion", 95000, evento_id=2, origen="boton", respuesta_s=5.0))
    filas = bd.execute("SELECT evento_num, confirmado_por FROM sismo.eventos ORDER BY evento_num").fetchall()
    assert filas == [(1, "boton"), (2, "boton")]


def test_confirmacion_despues_del_fin_llega_al_evento_cerrado(servicio, bd):
    pub(servicio, "eventos", evento("inicio", 7500, evento_id=1))
    pub(servicio, "eventos", evento("fin", 20000, evento_id=1, duracion_s=12.0))
    assert bd.execute("SELECT confirmado_por, fin IS NOT NULL FROM sismo.eventos").fetchone() == (None, True)
    pub(servicio, "eventos", evento("confirmacion", 60000, evento_id=1, origen="boton", respuesta_s=52.5))
    assert bd.execute("SELECT confirmado_por, respuesta_s FROM sismo.eventos").fetchone() == ("boton", 52.5)


def test_el_ack_de_confirmar_cierra_las_alarmas_pendientes_aunque_el_equipo_no_envie_el_evento(servicio, bd):
    # Firmware antiguo o equipo reiniciado: confirma el comando pero no emite 'confirmacion' por cada evento.
    pub(servicio, "eventos", evento("inicio", 7500, evento_id=1))
    pub(servicio, "eventos", evento("fin", 20000, evento_id=1, duracion_s=12.0))
    uid = una_fila(bd, "SELECT id FROM sismo.usuarios WHERE usuario = 'ian'")[0]
    cid = bd.execute("INSERT INTO sismo.comandos (dispositivo_id, usuario_id, usuario, cmd, publicado_en) "
                     "VALUES (%s, %s, 'ian', 'confirmar', now()) RETURNING id", (DISP, uid)).fetchone()[0]
    assert bd.execute("SELECT confirmado_por FROM sismo.eventos").fetchone() == (None,)
    assert pub(servicio, "cmd/ack", {"cmd": "confirmar", "ok": True, "id": cid, "parametros": {}})
    assert bd.execute("SELECT confirmado_por, confirmado_en IS NOT NULL FROM sismo.eventos").fetchone() == ("web:ian", True)


def test_un_ack_rechazado_o_de_otro_comando_no_confirma_nada(servicio, bd):
    pub(servicio, "eventos", evento("inicio", 7500, evento_id=1))
    uid = una_fila(bd, "SELECT id FROM sismo.usuarios WHERE usuario = 'ian'")[0]
    c1 = bd.execute("INSERT INTO sismo.comandos (dispositivo_id, usuario_id, usuario, cmd, publicado_en) VALUES (%s, %s, 'ian', 'confirmar', now()) RETURNING id", (DISP, uid)).fetchone()[0]
    c2 = bd.execute("INSERT INTO sismo.comandos (dispositivo_id, usuario_id, usuario, cmd, publicado_en) VALUES (%s, %s, 'ian', 'calibrar', now()) RETURNING id", (DISP, uid)).fetchone()[0]
    pub(servicio, "cmd/ack", {"cmd": "confirmar", "ok": False, "id": c1})
    pub(servicio, "cmd/ack", {"cmd": "calibrar", "ok": True, "id": c2})
    assert bd.execute("SELECT confirmado_por FROM sismo.eventos").fetchone() == (None,)


def test_un_reinicio_del_equipo_se_guarda_sin_esperar_el_minuto_de_espaciado(servicio, bd):
    assert pub(servicio, "estado", {"online": True, "uptime_s": 500})
    assert not pub(servicio, "estado", {"online": True, "uptime_s": 510})         # mismo arranque: se espacia
    assert pub(servicio, "estado", {"online": True, "uptime_s": 5})               # el tiempo encendido bajó: reinicio
    assert una_fila(bd, "SELECT count(*), min(uptime_s) FROM sismo.estado_dispositivo") == (2, 5)
