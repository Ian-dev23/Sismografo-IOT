"""Validación de los comandos remotos que el administrador envía al equipo.

Cada comando se valida aquí y, además, la base de datos tiene sus propias restricciones (CHECK).
Devuelve (payload, cambios): 'payload' es lo que viaja al ESP32 y 'cambios' son las columnas de
la tabla configuracion que representan lo pedido (parámetros deseados).
"""
import math

COMANDOS = ("config", "modo", "calibrar", "confirmar", "silenciar", "armar", "desarmar")


class ComandoInvalido(ValueError):
    pass


def _num(datos, clave, minimo, maximo, etiqueta, obligatorio=True):
    v = datos.get(clave)
    if v is None or v == "":
        if obligatorio:
            raise ComandoInvalido(f"Falta el valor de {etiqueta}.")
        return None
    if isinstance(v, bool):
        raise ComandoInvalido(f"{etiqueta} debe ser un número.")
    try:
        v = float(str(v).replace(",", ".")) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        raise ComandoInvalido(f"{etiqueta} debe ser un número.") from None
    if not math.isfinite(v) or not minimo <= v <= maximo:
        raise ComandoInvalido(f"{etiqueta} debe estar entre {minimo} y {maximo}.")
    return v


def validar(cmd, datos):
    if cmd not in COMANDOS:
        raise ComandoInvalido("Comando desconocido.")
    datos = datos if isinstance(datos, dict) else {}

    if cmd == "config":
        leve = _num(datos, "leve", 0.005, 2, "el umbral leve")
        moderado = _num(datos, "moderado", 0.005, 2, "el umbral moderado")
        fuerte = _num(datos, "fuerte", 0.005, 2, "el umbral fuerte")
        if not leve < moderado < fuerte:
            raise ComandoInvalido("Debe cumplirse leve < moderado < fuerte.")
        dur = _num(datos, "duracion_min_s", 0.5, 30, "la duración mínima")
        payload = {"leve": leve, "moderado": moderado, "fuerte": fuerte, "duracion_min_s": dur}
        cambios = {"umbral_leve": leve, "umbral_moderado": moderado, "umbral_fuerte": fuerte,
                   "duracion_min_s": dur}
        for clave, col, mn, mx, nombre in (("enfriamiento_s", "enfriamiento_s", 0, 600, "el enfriamiento"),
                                           ("escalamiento_s", "escalamiento_s", 1, 600, "el escalamiento")):
            v = _num(datos, clave, mn, mx, nombre, obligatorio=False)
            if v is not None:
                payload[clave] = v
                cambios[col] = v
        return payload, cambios
    if cmd == "modo":
        valor = datos.get("valor")
        if valor not in ("normal", "noche"):
            raise ComandoInvalido("El modo debe ser normal o noche.")
        return {"valor": valor}, {"modo": valor}
    if cmd in ("armar", "desarmar"):
        return {}, {"armado": cmd == "armar"}
    return {}, {}          # calibrar, confirmar, silenciar: no llevan datos ni cambian la configuración
