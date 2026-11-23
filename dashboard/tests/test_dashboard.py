"""Pruebas del dashboard contra PostgreSQL real (con roles y RLS). Se saltan sin SISMO_PROBAR_BD=1.

ATENCIÓN: vacían las tablas de datos y de usuarios de prueba. Úselas solo en una base de prueba.
"""
import os
import re

import psycopg
import pytest

from dashboard import crear_app, seguridad
from servidor.comun import config
from servidor.comun import seguridad as claves

pytestmark = pytest.mark.skipif(
    os.environ.get("SISMO_PROBAR_BD") != "1",
    reason="defina SISMO_PROBAR_BD=1 para correr estas pruebas (borran datos de la base)")

DISP = config.DISPOSITIVO_ID
CLAVE_ADMIN = "clave-admin-de-prueba"
CLAVE_OBS = "clave-obs-de-prueba!"


@pytest.fixture()
def bd():
    with psycopg.connect(config.dsn("owner"), autocommit=True) as c:
        c.execute("TRUNCATE sismo.mensajes_evento, sismo.eventos, sismo.lecturas, sismo.estado_dispositivo, "
                  "sismo.comandos, sismo.usuarios RESTART IDENTITY CASCADE")
        c.execute("INSERT INTO sismo.usuarios (usuario, hash_clave, rol) VALUES "
                  "('admin-t', %s, 'administrador'), ('obs-t', %s, 'observador')",
                  (claves.hashear(CLAVE_ADMIN), claves.hashear(CLAVE_OBS)))
        c.execute("UPDATE sismo.configuracion SET umbral_leve = 0.05, umbral_moderado = 0.15, umbral_fuerte = 0.30, "
                  "duracion_min_s = 2, modo = 'normal', armado = true")
        yield c


@pytest.fixture()
def app(bd):
    seguridad.limite_login._fallos.clear()
    return crear_app({"TESTING": True})


@pytest.fixture()
def cliente(app):
    return app.test_client()


def token(cliente, ruta="/login"):
    html = cliente.get(ruta).get_data(as_text=True)
    return re.search(r'name="csrf" content="([^"]+)"', html).group(1)


def entrar(cliente, usuario, clave, siguiente=None):
    t = token(cliente)
    return cliente.post("/login" + (f"?next={siguiente}" if siguiente else ""),
                        data={"usuario": usuario, "clave": clave, "csrf": t})


def como_admin(cliente):
    assert entrar(cliente, "admin-t", CLAVE_ADMIN).status_code == 302
    return token(cliente, "/acerca")


def poner_equipo_en_linea(bd):
    bd.execute("INSERT INTO sismo.lecturas (dispositivo_id, ts, pico_g, rms_g, estado, modo) "
               "VALUES (%s, now(), 0.01, 0.005, 'REPOSO', 'normal')", (DISP,))
    bd.execute("INSERT INTO sismo.estado_dispositivo (dispositivo_id, ts, online, uptime_s, mem_libre, rssi_dbm, parametros) "
               "VALUES (%s, now(), true, 100, 90000, -61, '{\"modo\": \"normal\", \"armado\": true}')", (DISP,))


# ------------------------------------------------------------------ acceso
def test_sin_sesion_se_redirige_al_login(cliente):
    r = cliente.get("/")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    r = cliente.get("/api/estado")
    assert r.status_code == 401


def test_login_con_clave_incorrecta_da_mensaje_generico(cliente):
    r1 = entrar(cliente, "admin-t", "mala")
    r2 = entrar(cliente, "no-existe", "mala")
    assert r1.status_code == r2.status_code == 401
    for r in (r1, r2):
        assert "Usuario o clave incorrectos." in r.get_data(as_text=True)


def test_login_sin_token_csrf_se_rechaza(cliente):
    cliente.get("/login")
    r = cliente.post("/login", data={"usuario": "admin-t", "clave": CLAVE_ADMIN})
    assert r.status_code == 400


def test_bloqueo_tras_cinco_intentos(cliente):
    for _ in range(5):
        entrar(cliente, "admin-t", "mala")
    r = entrar(cliente, "admin-t", CLAVE_ADMIN)           # ni con la clave correcta mientras dure el bloqueo
    assert r.status_code == 401 and "Demasiados intentos" in r.get_data(as_text=True)


def test_redireccion_posterior_al_login_solo_a_rutas_internas(cliente):
    r = entrar(cliente, "admin-t", CLAVE_ADMIN, siguiente="//sitio-malo.example/")
    assert r.status_code == 302 and r.headers["Location"] == "/"
    cliente.post("/salir", data={"csrf": token(cliente, "/acerca")})
    r = entrar(cliente, "admin-t", CLAVE_ADMIN, siguiente="/acerca")
    assert r.headers["Location"] == "/acerca"


def test_salir_cierra_la_sesion(cliente):
    como_admin(cliente)
    assert cliente.get("/acerca").status_code == 200
    cliente.post("/salir", data={"csrf": token(cliente, "/acerca")})
    assert cliente.get("/acerca").status_code == 302


def test_cabeceras_y_cookie_de_sesion(cliente):
    cookie = entrar(cliente, "admin-t", CLAVE_ADMIN).headers.get("Set-Cookie", "")
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
    r = cliente.get("/acerca")
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["Cache-Control"] == "no-store"
    assert "<script>" not in r.get_data(as_text=True) and " style=" not in r.get_data(as_text=True)


# ------------------------------------------------------------------ roles en la interfaz
def test_el_administrador_ve_los_botones_de_la_alarma_y_el_observador_no(app):
    admin, obs = app.test_client(), app.test_client()
    como_admin(admin)
    assert entrar(obs, "obs-t", CLAVE_OBS).status_code == 302
    assert 'id="btn-confirmar"' in admin.get("/").get_data(as_text=True)
    assert 'id="btn-confirmar"' not in obs.get("/").get_data(as_text=True)


# ------------------------------------------------------------------ estado en vivo
def test_estado_sin_datos_en_linea_y_sin_conexion(cliente, bd):
    como_admin(cliente)
    assert cliente.get("/api/estado").get_json()["equipo"]["estado"] == "SIN_DATOS"
    poner_equipo_en_linea(bd)
    d = cliente.get("/api/estado").get_json()
    assert d["equipo"]["estado"] == "EN_LINEA" and d["equipo"]["rssi_dbm"] == -61
    assert d["modo"] == "normal" and d["armado"] is True
    bd.execute("INSERT INTO sismo.estado_dispositivo (dispositivo_id, ts, online) VALUES (%s, now() + interval '1 second', false)", (DISP,))
    bd.execute("UPDATE sismo.estado_dispositivo SET recibido_en = now() + interval '1 second' WHERE NOT online")
    d = cliente.get("/api/estado").get_json()
    assert d["equipo"]["estado"] == "SIN_CONEXION" and d["equipo"]["desde"].endswith("-05:00")


def test_alarma_activa_se_muestra_solo_con_el_equipo_en_linea(cliente, bd):
    como_admin(cliente)
    bd.execute("INSERT INTO sismo.eventos (dispositivo_id, evento_num, inicio, nivel, pico_max_g, rms_max_g, modo, sonora) "
               "VALUES (%s, 1, now(), 'FUERTE', 0.47, 0.3, 'normal', true)", (DISP,))
    assert cliente.get("/api/estado").get_json()["alarma"] is None           # equipo sin datos: no se afirma nada
    poner_equipo_en_linea(bd)
    a = cliente.get("/api/estado").get_json()["alarma"]
    assert a["nivel"] == "FUERTE" and a["sonora"] and not a["confirmada"] and not a["escalada"]
    bd.execute("UPDATE sismo.eventos SET confirmado_por = 'web:ian', confirmado_en = now()")
    a = cliente.get("/api/estado").get_json()["alarma"]
    assert a["confirmada"] and a["confirmado_por"] == "web:ian"
    bd.execute("UPDATE sismo.eventos SET fin = now()")
    assert cliente.get("/api/estado").get_json()["alarma"] is None


# ------------------------------------------------------------------ comandos
def post_json(cliente, t, ruta, cuerpo):
    return cliente.post(ruta, json=cuerpo, headers={"X-CSRF-Token": t})


def test_el_observador_no_puede_enviar_comandos(app, bd):
    obs = app.test_client()
    entrar(obs, "obs-t", CLAVE_OBS)
    r = post_json(obs, token(obs, "/acerca"), "/api/comando", {"cmd": "confirmar"})
    assert r.status_code == 403
    assert bd.execute("SELECT count(*) FROM sismo.comandos").fetchone()[0] == 0


def test_comando_sin_token_csrf_se_rechaza(cliente):
    como_admin(cliente)
    assert cliente.post("/api/comando", json={"cmd": "confirmar"}).status_code == 400


def test_comando_con_el_equipo_sin_conexion_da_409(cliente, bd):
    t = como_admin(cliente)
    r = post_json(cliente, t, "/api/comando", {"cmd": "confirmar"})
    assert r.status_code == 409 and "sin conexión" in r.get_json()["error"]


def test_confirmar_queda_registrado_con_el_usuario_y_se_cierra_con_el_ack(cliente, bd):
    t = como_admin(cliente)
    poner_equipo_en_linea(bd)
    r = post_json(cliente, t, "/api/comando", {"cmd": "confirmar"})
    assert r.status_code == 202
    cid = r.get_json()["id"]
    assert bd.execute("SELECT usuario, cmd, ack FROM sismo.comandos WHERE id = %s", (cid,)).fetchone() == ("admin-t", "confirmar", False)
    assert cliente.get(f"/api/comando/{cid}").get_json()["estado"] == "enviado"
    bd.execute("UPDATE sismo.comandos SET ack = true, ts_ack = now(), respuesta = '{\"ok\": true}'")
    assert cliente.get(f"/api/comando/{cid}").get_json()["estado"] == "aplicado"
    bd.execute("UPDATE sismo.comandos SET respuesta = '{\"ok\": false}'")
    assert cliente.get(f"/api/comando/{cid}").get_json()["estado"] == "rechazado"


def test_comando_sin_respuesta_tras_15_segundos(cliente, bd):
    t = como_admin(cliente)
    poner_equipo_en_linea(bd)
    cid = post_json(cliente, t, "/api/comando", {"cmd": "calibrar"}).get_json()["id"]
    bd.execute("UPDATE sismo.comandos SET ts_envio = now() - interval '20 seconds'")
    assert cliente.get(f"/api/comando/{cid}").get_json()["estado"] == "sin_respuesta"


@pytest.mark.parametrize("cuerpo", [
    {"cmd": "config", "leve": 0.2, "moderado": 0.1, "fuerte": 0.3, "duracion_min_s": 2},      # fuera de orden
    {"cmd": "config", "leve": "abc", "moderado": 0.1, "fuerte": 0.3, "duracion_min_s": 2},
    {"cmd": "config", "leve": 0.05, "moderado": 0.15, "fuerte": 0.3, "duracion_min_s": 99},
    {"cmd": "config", "leve": 0.05, "moderado": 0.15, "fuerte": 5, "duracion_min_s": 2},
    {"cmd": "config", "leve": 0.05, "moderado": 0.15, "fuerte": 0.3},                         # falta la duración
    {"cmd": "modo", "valor": "dia"},
    {"cmd": "formatear"},
])
def test_comandos_invalidos_se_rechazan_sin_tocar_la_base(cliente, bd, cuerpo):
    t = como_admin(cliente)
    poner_equipo_en_linea(bd)
    assert post_json(cliente, t, "/api/comando", cuerpo).status_code == 400
    assert bd.execute("SELECT count(*) FROM sismo.comandos").fetchone()[0] == 0


def test_cambio_de_umbrales_actualiza_la_configuracion_y_envia_el_comando(cliente, bd):
    t = como_admin(cliente)
    poner_equipo_en_linea(bd)
    r = post_json(cliente, t, "/api/comando", {"cmd": "config", "leve": "0,06", "moderado": 0.18,
                                               "fuerte": 0.35, "duracion_min_s": 3})
    assert r.status_code == 202
    assert bd.execute("SELECT umbral_leve, umbral_fuerte, duracion_min_s, actualizado_por FROM sismo.configuracion").fetchone() \
        == (0.06, 0.35, 3, "admin-t")
    payload = bd.execute("SELECT payload FROM sismo.comandos").fetchone()[0]
    assert payload == {"leve": 0.06, "moderado": 0.18, "fuerte": 0.35, "duracion_min_s": 3.0}


def test_modo_noche_y_armado(cliente, bd):
    t = como_admin(cliente)
    poner_equipo_en_linea(bd)
    assert post_json(cliente, t, "/api/comando", {"cmd": "modo", "valor": "noche"}).status_code == 202
    assert post_json(cliente, t, "/api/comando", {"cmd": "desarmar"}).status_code == 202
    assert bd.execute("SELECT modo, armado FROM sismo.configuracion").fetchone() == ("noche", False)
