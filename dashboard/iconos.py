"""Íconos: de Heroicons (MIT, Tailwind Labs), versión 2.2.0, estilo "outline" de 24 px, salvo
marca-sismo.svg, que es la marca propia del proyecto (un trazo de sismograma).

Los SVG están en static/iconos y se insertan en la página con {{ icono('nombre') }}; así heredan
el color del texto (currentColor) y no hace falta internet.
"""
import re
from pathlib import Path

from markupsafe import Markup

DIRECTORIO = Path(__file__).parent / "static" / "iconos"
_NOMBRE = re.compile(r"^[a-z0-9-]+$")
_cache = {}


def icono(nombre, clase="icono"):
    if not _NOMBRE.match(nombre):
        raise ValueError(f"nombre de ícono inválido: {nombre!r}")
    if nombre not in _cache:
        archivo = DIRECTORIO / f"{nombre}.svg"
        if not archivo.is_file():
            raise FileNotFoundError(f"el ícono {nombre!r} no está en static/iconos")
        _cache[nombre] = archivo.read_text(encoding="utf-8").strip()
    return Markup(_cache[nombre].replace("<svg ", f'<svg class="{clase}" ', 1))


# Ícono de cada estado, el mismo en toda la interfaz (el color solo refuerza; siempre va el texto).
ICONO_NIVEL = {
    "REPOSO": "check-circle", "LEVE": "information-circle", "MODERADO": "exclamation-triangle",
    "FUERTE": "bell-alert", "SIN_CONEXION": "signal-slash", "SIN_DATOS": "signal-slash",
}


def iniciar(app):
    app.jinja_env.globals["icono"] = icono
    app.jinja_env.globals["ICONO_NIVEL"] = ICONO_NIVEL
