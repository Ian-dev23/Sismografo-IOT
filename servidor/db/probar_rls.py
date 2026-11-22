"""Comprueba que la base rechaza lo que cada rol no debe hacer (GRANT + RLS).

Uso:
    python -m servidor.db.probar_rls

Cada intento se hace dentro de una transacción que se deshace: no deja datos. Sirve también
para la demostración de 20 segundos: el observador intenta un INSERT en comandos y la base
lo rechaza aunque Flask tuviera un error.
"""
import sys

import psycopg
from psycopg import errors

from servidor.comun import config

DISP = config.DISPOSITIVO_ID

INS_COMANDO = ("INSERT INTO sismo.comandos (dispositivo_id, usuario_id, usuario, cmd) "
               "VALUES (%s, 1, 'prueba', 'confirmar')")
INS_LECTURA = ("INSERT INTO sismo.lecturas (dispositivo_id, ts, pico_g, rms_g, estado, modo) "
               "VALUES (%s, now(), 0.01, 0.005, 'REPOSO', 'normal')")

# (rol, descripción, sentencia, parámetros, error esperado | None si debe funcionar)
CASOS = [
    ("web_obs", "observador lee eventos", "SELECT count(*) FROM sismo.eventos", (), None),
    ("web_obs", "observador INSERT en comandos", INS_COMANDO, (DISP,), errors.InsufficientPrivilege),
    ("web_obs", "observador lee comandos", "SELECT count(*) FROM sismo.comandos", (), errors.InsufficientPrivilege),
    ("web_obs", "observador UPDATE en configuracion",
     "UPDATE sismo.configuracion SET umbral_leve = 0.04", (), errors.InsufficientPrivilege),
    ("web_obs", "observador lee usuarios", "SELECT count(*) FROM sismo.usuarios", (), errors.InsufficientPrivilege),
    ("web_obs", "observador INSERT en lecturas", INS_LECTURA, (DISP,), errors.InsufficientPrivilege),
    ("web_admin", "administrador lee comandos", "SELECT count(*) FROM sismo.comandos", (), None),
    ("web_admin", "administrador lee usuarios", "SELECT count(*) FROM sismo.usuarios", (), errors.InsufficientPrivilege),
    ("web_admin", "administrador borra eventos", "DELETE FROM sismo.eventos", (), errors.InsufficientPrivilege),
    ("web_admin", "administrador modifica la bitácora",
     "UPDATE sismo.mensajes_evento SET tipo = 'fin'", (), errors.InsufficientPrivilege),
    ("web_admin", "administrador cambia otra columna de configuracion (dispositivo_id)",
     "UPDATE sismo.configuracion SET dispositivo_id = 'otro'", (), errors.InsufficientPrivilege),
    ("web_admin", "administrador: umbrales fuera de orden (CHECK)",
     "UPDATE sismo.configuracion SET umbral_leve = 0.5", (), errors.CheckViolation),
    ("web_admin", "administrador INSERT en comandos de un equipo NO registrado (RLS)",
     INS_COMANDO, ("equipo-falso",), errors.InsufficientPrivilege),
    ("auth", "login lee usuarios", "SELECT count(*) FROM sismo.usuarios", (), None),
    ("auth", "login lee eventos", "SELECT count(*) FROM sismo.eventos", (), errors.InsufficientPrivilege),
    ("ingesta", "ingesta INSERT de lectura de equipo registrado", INS_LECTURA, (DISP,), None),
    ("ingesta", "ingesta INSERT de lectura de equipo NO registrado (RLS)",
     INS_LECTURA, ("equipo-falso",), errors.InsufficientPrivilege),
    ("ingesta", "ingesta lee usuarios", "SELECT count(*) FROM sismo.usuarios", (), errors.InsufficientPrivilege),
    ("ingesta", "ingesta borra lecturas", "DELETE FROM sismo.lecturas", (), errors.InsufficientPrivilege),
]


def comprobar(rol, descripcion, sentencia, params, esperado):
    """Devuelve (ok, resultado_texto)."""
    with psycopg.connect(config.dsn(rol)) as con:
        try:
            con.execute(sentencia, params or None)
            resultado, ok = "permitido", esperado is None
        except psycopg.Error as e:
            nombre = type(e).__name__
            # Una violación de RLS llega como InsufficientPrivilege ("new row violates row-level security").
            resultado = f"rechazado ({nombre}: {str(e).splitlines()[0]})"
            ok = esperado is not None and isinstance(e, esperado)
            if "(RLS)" in descripcion:     # debe ser la política de fila, no la falta de GRANT
                ok = ok and "row-level security" in str(e)
        finally:
            con.rollback()
    return ok, resultado


def auditar():
    """Revisa que ningún rol de la app sea superusuario ni salte la RLS, y que las tablas la fuerzan."""
    fallos = []
    with psycopg.connect(config.dsn("auth")) as con:
        for rol, _ in config.ROLES.values():
            fila = con.execute("SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb "
                               "FROM pg_roles WHERE rolname = %s", (rol,)).fetchone()
            if fila is None or any(fila):
                fallos.append(f"el rol {rol} tiene privilegios de más: {fila}")
        tablas = con.execute(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, pg_get_userbyid(c.relowner) "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'sismo' AND c.relkind = 'r'").fetchall()
    if len(tablas) != 8:
        fallos.append(f"se esperaban 8 tablas y hay {len(tablas)}")
    for nombre, rls, forzada, dueno in tablas:
        if not (rls and forzada):
            fallos.append(f"la tabla {nombre} no tiene RLS forzada")
        if dueno != "sismo_owner":
            fallos.append(f"la tabla {nombre} pertenece a {dueno}")
    return fallos


def main():
    try:
        total = fallidos = 0
        for rol, desc, sentencia, params, esperado in CASOS:
            ok, res = comprobar(rol, desc, sentencia, params, esperado)
            total += 1
            fallidos += not ok
            print(f"[{'PASA' if ok else 'FALLA'}] {desc}: {res}")
        fallos = auditar()
        total += 1
        fallidos += bool(fallos)
        print(f"[{'PASA' if not fallos else 'FALLA'}] auditoría de roles y RLS forzada"
              + ("" if not fallos else ": " + "; ".join(fallos)))
    except (config.ConfigError, psycopg.OperationalError) as e:
        print("ERROR de conexión o configuración:", e, file=sys.stderr)
        return 2
    print(f"\n{total - fallidos} de {total} comprobaciones pasaron.")
    return 1 if fallidos else 0


if __name__ == "__main__":
    sys.exit(main())
