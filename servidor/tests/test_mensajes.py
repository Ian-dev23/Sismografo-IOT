"""Pruebas de la validación de mensajes (no necesitan base de datos ni broker)."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from servidor.ingesta import mensajes as m

AHORA = datetime(2026, 11, 22, 15, 0, 0, tzinfo=timezone.utc)
BASE = "utp/sismografo/sismo-esp32-01"


def test_topicos():
    assert m.separar_topico(BASE + "/lecturas", BASE) == "lecturas"
    assert m.separar_topico(BASE + "/cmd/ack", BASE) == "cmd/ack"
    assert m.separar_topico(BASE + "/cmd", BASE) is None            # el servidor publica ahí, no lo lee
    assert m.separar_topico("utp/sismografo/otro/lecturas", BASE) is None


def test_json_invalido():
    with pytest.raises(ValueError):
        m.cargar_json(b"{no es json")
    with pytest.raises(ValueError):
        m.cargar_json(b"[1, 2]")
    with pytest.raises(ValueError):
        m.cargar_json(b"x" * 5000)


def test_lectura_del_v4():
    d = json.loads('{"dispositivo": "sismo-esp32-01", "ts": "2026-11-22T10:00:02-05:00", "t_ms": 51500, '
                   '"pico_g": 0.212, "rms_g": 0.107, "estado": "MODERADO", "modo": "normal"}')
    l = m.normalizar_lectura(d, AHORA)
    assert l["pico_g"] == 0.212 and l["estado"] == "MODERADO"
    assert l["ts"] == datetime(2026, 11, 22, 15, 0, 2, tzinfo=timezone.utc)


@pytest.mark.parametrize("cambio", [
    {"pico_g": "0.2"}, {"pico_g": -1}, {"pico_g": float("nan")}, {"pico_g": True},
    {"estado": "OTRO"}, {"modo": "dia"}])
def test_lectura_invalida(cambio):
    d = {"pico_g": 0.2, "rms_g": 0.1, "estado": "LEVE", "modo": "normal", **cambio}
    with pytest.raises(ValueError):
        m.normalizar_lectura(d, AHORA)


def test_hora_del_equipo_muy_desfasada_usa_la_de_llegada():
    d = {"ts": "2000-01-01T00:00:00-05:00", "pico_g": 0.0, "rms_g": 0.0, "estado": "REPOSO", "modo": "normal"}
    assert m.normalizar_lectura(d, AHORA)["ts"] == AHORA          # reloj sin sincronizar
    d["ts"] = "esto no es una fecha"
    assert m.normalizar_lectura(d, AHORA)["ts"] == AHORA
    d["ts"] = "2026-11-22T10:00:00"                                # sin zona: se asume Panamá
    assert m.normalizar_lectura(d, AHORA)["ts"] == AHORA.replace(hour=15)


def test_estado_y_ultima_voluntad():
    ultima_voluntad = m.normalizar_estado({"online": False}, AHORA)
    assert ultima_voluntad["online"] is False and ultima_voluntad["parametros"] is None
    e = m.normalizar_estado({"online": True, "uptime_s": 3600, "mem_libre": 98304, "rssi_dbm": -61,
                             "errores_sensor": 0, "pendientes": 0, "parametros": {"leve": 0.05}}, AHORA)
    assert e["rssi_dbm"] == -61
    with pytest.raises(ValueError):
        m.normalizar_estado({"online": "si"}, AHORA)
    with pytest.raises(ValueError):
        m.normalizar_estado({"online": True, "rssi_dbm": 20}, AHORA)


def test_evento_fin_del_v4():
    d = json.loads('{"dispositivo": "sismo-esp32-01", "ts": "2026-11-22T10:15:24-05:00", "t_ms": 74000, '
                   '"tipo": "fin", "evento_id": 3, "nivel": "FUERTE", "duracion_s": 30.5, '
                   '"pico_max_g": 0.469, "rms_max_g": 0.325, "modo": "normal", "sonora": true, '
                   '"confirmado_por": "boton"}')
    e = m.normalizar_evento(d, AHORA)
    assert (e["tipo"], e["evento_num"], e["sesion"], e["confirmado_por"]) == ("fin", 3, 0, "boton")


def test_descartado_no_exige_evento_id_ni_nivel():
    e = m.normalizar_evento({"tipo": "descartado", "t_ms": 6500, "nivel": "ninguno", "pico_max_g": 0.078,
                             "rms_max_g": 0.05, "duracion_s": 1.0, "modo": "normal"}, AHORA)
    assert e["nivel"] == "LEVE" and e["evento_num"] is None


def test_evento_real_exige_evento_id_y_nivel():
    base = {"tipo": "inicio", "t_ms": 1, "pico_max_g": 0.1, "rms_max_g": 0.1, "modo": "normal"}
    with pytest.raises(ValueError):
        m.normalizar_evento({**base, "nivel": "LEVE"}, AHORA)                       # falta evento_id
    with pytest.raises(ValueError):
        m.normalizar_evento({**base, "evento_id": 1, "nivel": "ninguno"}, AHORA)    # nivel inválido
    with pytest.raises(ValueError):
        m.normalizar_evento({**base, "evento_id": 1, "nivel": "LEVE", "origen": "x"}, AHORA)


def test_ack():
    assert m.normalizar_ack({"cmd": "modo", "ok": True, "id": 7})["id"] == 7
    assert m.normalizar_ack({"cmd": "modo", "ok": True})["id"] is None             # firmware antiguo
    with pytest.raises(ValueError):
        m.normalizar_ack({"cmd": "formatear", "ok": True})


def test_armar_comando_no_deja_pisar_cmd_ni_id():
    texto = m.armar_comando(9, "config", {"leve": 0.06, "cmd": "calibrar", "id": 1})
    assert json.loads(texto) == {"leve": 0.06, "cmd": "config", "id": 9}
