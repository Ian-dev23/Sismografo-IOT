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
               "VALUES (%s, now(), true, 7200, 90000, -61, '{\"modo\": \"normal\", \"armado\": true}')", (DISP,))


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


# ------------------------------------------------------------------ un solo tipo de usuario
def test_solo_existe_el_administrador(app):
    otro = app.test_client()
    r = entrar(otro, "obs-t", CLAVE_OBS)                   # cuenta heredada con rol 'observador': no entra
    assert r.status_code == 401
    admin = app.test_client()
    como_admin(admin)
    html = admin.get("/").get_data(as_text=True)
    assert 'id="btn-confirmar"' in html and "Silenciar" not in html and "Observador" not in html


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


def evento(bd, num, nivel="FUERTE", sonora=True, fin=False, confirmado=False, sesion=0, inicio="now()"):
    bd.execute(
        "INSERT INTO sismo.eventos (dispositivo_id, sesion, evento_num, inicio, fin, nivel, pico_max_g, rms_max_g, modo, sonora, "
        "confirmado_por, confirmado_en) VALUES (%s, %s, %s, " + inicio + ", " + ("now()" if fin else "NULL") + ", %s, 0.47, 0.3, 'normal', %s, "
        + ("'boton'" if confirmado else "NULL") + ", " + ("now()" if confirmado else "NULL") + ")", (DISP, sesion, num, nivel, sonora))


def test_la_alarma_sigue_pendiente_cuando_el_temblor_termina_hasta_confirmarla(cliente, bd):
    como_admin(cliente)
    evento(bd, 1)
    assert cliente.get("/api/estado").get_json()["alarma"] is None           # equipo sin datos: no se afirma nada
    poner_equipo_en_linea(bd)
    a = cliente.get("/api/estado").get_json()["alarma"]
    assert a["estado"] == "pendiente" and a["nivel"] == "FUERTE" and a["sonora"] and a["en_curso"] and not a["escalada"]
    bd.execute("UPDATE sismo.eventos SET fin = now()")                        # el temblor termina, nadie confirmó
    a = cliente.get("/api/estado").get_json()["alarma"]
    assert a["estado"] == "pendiente" and not a["en_curso"]
    bd.execute("UPDATE sismo.eventos SET confirmado_por = 'boton', confirmado_en = now()")   # se confirma
    assert cliente.get("/api/estado").get_json()["alarma"] is None


def test_evento_en_curso_confirmado_y_evento_silencioso(cliente, bd):
    como_admin(cliente)
    poner_equipo_en_linea(bd)
    evento(bd, 1, confirmado=True)                                            # en curso, ya confirmado
    assert cliente.get("/api/estado").get_json()["alarma"]["estado"] == "confirmada"
    bd.execute("TRUNCATE sismo.eventos CASCADE")
    evento(bd, 2, nivel="LEVE", sonora=False)                                 # modo noche: se registra en silencio
    a = cliente.get("/api/estado").get_json()["alarma"]
    assert a["estado"] == "silencio" and a["sonora"] is False


def test_varias_alarmas_pendientes_se_resumen_y_el_arranque_viejo_se_ignora(cliente, bd):
    como_admin(cliente)
    poner_equipo_en_linea(bd)
    evento(bd, 1, nivel="LEVE", fin=True, sesion=1, inicio="now() - interval '5 minutes'")      # de un arranque anterior
    evento(bd, 1, nivel="MODERADO", fin=True, sesion=2, inicio="now() - interval '2 minutes'")
    evento(bd, 2, nivel="FUERTE", sesion=2)
    a = cliente.get("/api/estado").get_json()["alarma"]
    assert a["pendientes"] == 2 and a["nivel"] == "FUERTE"                    # la del arranque 1 ya no cuenta


def test_la_alarma_no_se_muestra_si_el_equipo_esta_sin_conexion(cliente, bd):
    como_admin(cliente)
    poner_equipo_en_linea(bd)
    evento(bd, 1, fin=True)
    bd.execute("INSERT INTO sismo.estado_dispositivo (dispositivo_id, ts, online) VALUES (%s, now() + interval '1 second', false)", (DISP,))
    bd.execute("UPDATE sismo.estado_dispositivo SET recibido_en = now() + interval '1 second' WHERE NOT online")
    assert cliente.get("/api/estado").get_json()["alarma"] is None


# ------------------------------------------------------------------ avisos en tiempo real
def mensaje(bd, tipo, t_ms, descartado=False, num=None, nivel="MODERADO", extra="{}"):
    fila = None if descartado else bd.execute(
        "SELECT id FROM sismo.eventos WHERE dispositivo_id = %s AND evento_num = %s", (DISP, num)).fetchone()
    eid = fila[0] if fila else bd.execute(
        "INSERT INTO sismo.eventos (dispositivo_id, evento_num, t_ms_ref, descartado, inicio, nivel, pico_max_g, rms_max_g, modo, sonora) "
        "VALUES (%s, %s, %s, %s, now(), %s, 0.2, 0.1, 'normal', %s) RETURNING id",
        (DISP, num, t_ms if descartado else None, descartado, nivel, not descartado)).fetchone()[0]
    bd.execute("INSERT INTO sismo.mensajes_evento (evento_id, dispositivo_id, t_ms, tipo, ts, json) VALUES (%s, %s, %s, %s, now(), %s)",
               (eid, DISP, t_ms, tipo, extra))


def test_novedades_historial_y_cursor(cliente, bd):
    como_admin(cliente)
    d = cliente.get("/api/novedades").get_json()
    assert d["items"] == [] and d["historial"] is True and d["ultimo"] == 0
    mensaje(bd, "descartado", 100, descartado=True)
    mensaje(bd, "inicio", 200, num=1)
    d = cliente.get("/api/novedades").get_json()
    assert [i["tipo"] for i in d["items"]] == ["descartado", "inicio"]          # del más viejo al más nuevo
    assert d["items"][0]["replica"] is True and d["items"][1]["replica"] is False
    cursor = d["ultimo"]
    assert cliente.get(f"/api/novedades?desde={cursor}").get_json()["items"] == []
    mensaje(bd, "cambio_nivel", 300, num=1, nivel="FUERTE")
    nuevos = cliente.get(f"/api/novedades?desde={cursor}").get_json()
    assert [i["tipo"] for i in nuevos["items"]] == ["cambio_nivel"] and nuevos["historial"] is False


def test_novedades_confirmacion_trae_el_origen_y_la_respuesta(cliente, bd):
    como_admin(cliente)
    mensaje(bd, "confirmacion", 400, num=1, extra='{"origen": "boton", "respuesta_s": 14.4}')
    it = cliente.get("/api/novedades").get_json()["items"][0]
    assert it["origen"] == "boton" and it["respuesta_s"] == 14.4
    assert isinstance(it["evento_id"], int)                          # el aviso puede abrir su evento


def test_novedades_exige_sesion(cliente):
    assert cliente.get("/api/novedades").status_code == 401


# ------------------------------------------------------------------ comandos
def post_json(cliente, t, ruta, cuerpo):
    return cliente.post(ruta, json=cuerpo, headers={"X-CSRF-Token": t})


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
    {"cmd": "silenciar"},                                                                      # ya no existe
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


def test_el_css_hace_que_el_atributo_hidden_siempre_oculte():
    """Sin esta regla, '.error { display: flex }' anulaba 'hidden' y los avisos rojos nunca desaparecían."""
    from pathlib import Path
    css = (Path(__file__).resolve().parents[1] / "static" / "css" / "estilo.css").read_text(encoding="utf-8")
    assert "[hidden] { display: none !important; }" in css
