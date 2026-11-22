"""Contraseñas del dashboard: se guardan solo como hash Argon2id (nunca en texto plano).

OWASP recomienda Argon2id como primera opción para guardar contraseñas.
"""
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_ph = PasswordHasher()   # parámetros por defecto de argon2-cffi (Argon2id)

# Hash de una clave inventada: se compara cuando el usuario no existe para que el
# tiempo de respuesta sea parecido y no se pueda adivinar qué usuarios existen.
_HASH_FALSO = _ph.hash("clave-falsa-para-igualar-tiempos")


def hashear(clave):
    return _ph.hash(clave)


def verificar(hash_guardado, clave):
    """True si la clave corresponde al hash. Con hash_guardado=None gasta el mismo tiempo y da False."""
    try:
        return _ph.verify(hash_guardado or _HASH_FALSO, clave) and hash_guardado is not None
    except (VerificationError, InvalidHashError):
        return False


def necesita_rehash(hash_guardado):
    return _ph.check_needs_rehash(hash_guardado)
