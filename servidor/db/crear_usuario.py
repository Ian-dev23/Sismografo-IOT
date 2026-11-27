"""Crea o actualiza un usuario del dashboard. La clave se pide por teclado y se guarda con hash.

Uso:
    python -m servidor.db.crear_usuario admin

El dashboard tiene un solo tipo de usuario: el administrador (ve y controla).
"""
import argparse
import getpass
import sys

import psycopg

from servidor.comun import config, seguridad


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("usuario", help="3 a 32 caracteres: minúsculas, números, punto, guion o guion bajo")
    p.add_argument("rol", nargs="?", default="administrador", choices=["administrador"],
                   help="solo existe el administrador (se acepta por compatibilidad)")
    a = p.parse_args()

    clave = getpass.getpass("Clave del usuario (mínimo 10 caracteres): ")
    if len(clave) < 10:
        print("ERROR: la clave debe tener al menos 10 caracteres.", file=sys.stderr)
        return 1
    if clave != getpass.getpass("Repita la clave: "):
        print("ERROR: las claves no coinciden.", file=sys.stderr)
        return 1

    try:
        # Se usa el rol dueño solo aquí: crear cuentas es una tarea de mantenimiento.
        with psycopg.connect(config.dsn("owner"), autocommit=True) as con:
            con.execute(
                "INSERT INTO sismo.usuarios (usuario, hash_clave, rol) VALUES (%s, %s, %s) "
                "ON CONFLICT (usuario) DO UPDATE SET hash_clave = EXCLUDED.hash_clave, "
                "rol = EXCLUDED.rol, activo = true",
                (a.usuario, seguridad.hashear(clave), a.rol))
    except (config.ConfigError, psycopg.Error) as e:
        print("ERROR:", e, file=sys.stderr)
        return 1
    print(f"Usuario '{a.usuario}' ({a.rol}) guardado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
