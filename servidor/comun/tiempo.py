"""Hora de Panamá. Panamá no usa horario de verano: siempre UTC-5, así que no hace falta tzdata."""
from datetime import datetime, timedelta, timezone

PANAMA = timezone(timedelta(hours=-5), "America/Panama")


def ahora():
    return datetime.now(timezone.utc)


def a_panama(dt):
    return dt.astimezone(PANAMA)


def iso_panama(dt):
    """ISO 8601 con zona de Panamá, por ejemplo 2026-12-01T10:15:02-05:00 (para los CSV)."""
    return a_panama(dt).isoformat(timespec="seconds")
