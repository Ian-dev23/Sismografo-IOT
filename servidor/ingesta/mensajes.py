"""Validación y normalización de los mensajes JSON del ESP32 (contrato: sección 4.4 del v4).

Son funciones puras (sin base de datos ni red) para poder probarlas solas. Todo mensaje que no
cumpla el contrato se rechaza con ValueError y el servicio lo registra sin detenerse.
"""
import json
import math
from datetime import datetime, timedelta, timezone

from servidor.comun.tiempo import PANAMA

NIVELES = ("LEVE", "MODERADO", "FUERTE")
ESTADOS = ("REPOSO", "VERIFICANDO", "LEVE", "MODERADO", "FUERTE", "CONFIRMADA", "ENFRIAMIENTO")
MODOS = ("normal", "noche")
TIPOS_EVENTO = ("inicio", "cambio_nivel", "confirmacion", "escalamiento", "fin", "descartado")
COMANDOS = ("config", "modo", "calibrar", "confirmar", "silenciar", "armar", "desarmar")
TAMANO_MAX = 4096                      # bytes; un mensaje más grande no es del sismógrafo
MAX_DESFASE = timedelta(days=1)        # si la hora del equipo difiere más, se usa la de llegada


def separar_topico(topico, base):
    """Devuelve 'lecturas', 'eventos', 'estado' o 'cmd/ack'; None si no es de este equipo."""
    prefijo = base + "/"
    if not topico.startswith(prefijo):
        return None
    resto = topico[len(prefijo):]
    return resto if resto in ("lecturas", "eventos", "estado", "cmd/ack") else None


def cargar_json(datos):
    if len(datos) > TAMANO_MAX:
        raise ValueError("mensaje demasiado grande")
    try:
        d = json.loads(datos)
    except (UnicodeDecodeError, ValueError) as e:
        raise ValueError("no es JSON válido") from e
    if not isinstance(d, dict):
        raise ValueError("el JSON debe ser un objeto")
    return d


def _numero(d, clave, minimo, maximo, obligatorio=True):
    v = d.get(clave)
    if v is None:
        if obligatorio:
            raise ValueError(f"falta {clave}")
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"{clave} debe ser un número")
    if not minimo <= v <= maximo:
        raise ValueError(f"{clave} fuera de rango ({minimo} a {maximo})")
    return v


def _entero(d, clave, minimo, maximo, obligatorio=True, defecto=None):
    v = _numero(d, clave, minimo, maximo, obligatorio)
    if v is None:
        return defecto
    return int(v)


def _opcion(d, clave, opciones, defecto=None):
    v = d.get(clave, defecto)
    if v not in opciones:
        raise ValueError(f"{clave} inválido: {v!r}")
    return v


def parsear_ts(valor, ahora):
    """ISO 8601 -> datetime con zona. Si falta, es inválido o está muy desfasado, usa 'ahora'."""
    if isinstance(valor, str):
        try:
            dt = datetime.fromisoformat(valor)
        except ValueError:
            return ahora
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=PANAMA)
        dt = dt.astimezone(timezone.utc)
        if abs(dt - ahora) <= MAX_DESFASE:
            return dt
    return ahora


def normalizar_lectura(d, ahora):
    return {
        "ts": parsear_ts(d.get("ts"), ahora),
        "t_ms": _entero(d, "t_ms", 0, 2**62, obligatorio=False),
        "pico_g": float(_numero(d, "pico_g", 0, 16)),
        "rms_g": float(_numero(d, "rms_g", 0, 16)),
        "estado": _opcion(d, "estado", ESTADOS),
        "modo": _opcion(d, "modo", MODOS),
    }


def normalizar_estado(d, ahora):
    online = d.get("online")
    if not isinstance(online, bool):
        raise ValueError("online debe ser verdadero o falso")
    parametros = d.get("parametros")
    if parametros is not None and not isinstance(parametros, dict):
        raise ValueError("parametros debe ser un objeto")
    return {
        "ts": ahora,    # el equipo no envía hora en el estado; vale la de llegada
        "online": online,
        "uptime_s": _entero(d, "uptime_s", 0, 2**40, obligatorio=False),
        "mem_libre": _entero(d, "mem_libre", 0, 2**32, obligatorio=False),
        "rssi_dbm": _entero(d, "rssi_dbm", -150, 0, obligatorio=False),
        "errores_sensor": _entero(d, "errores_sensor", 0, 2**31 - 1, obligatorio=False),
        "pendientes": _entero(d, "pendientes", 0, 2**31 - 1, obligatorio=False),
        "parametros": parametros,
    }


def normalizar_evento(d, ahora):
    tipo = _opcion(d, "tipo", TIPOS_EVENTO)
    nivel = d.get("nivel")
    if nivel not in NIVELES:
        if tipo != "descartado":
            raise ValueError(f"nivel inválido: {nivel!r}")
        nivel = "LEVE"        # un descartado sin nivel claro se guarda como LEVE
    origen = d.get("origen")
    if origen is not None and origen not in ("boton", "dashboard"):
        raise ValueError(f"origen inválido: {origen!r}")
    confirmado_por = d.get("confirmado_por")
    if confirmado_por is not None and confirmado_por not in ("boton", "dashboard"):
        raise ValueError(f"confirmado_por inválido: {confirmado_por!r}")
    return {
        "tipo": tipo,
        "sesion": _entero(d, "sesion", 0, 2**62, obligatorio=False, defecto=0),
        "evento_num": _entero(d, "evento_id", 0, 2**31 - 1, obligatorio=(tipo != "descartado")),
        "t_ms": _entero(d, "t_ms", 0, 2**62),
        "ts": parsear_ts(d.get("ts"), ahora),
        "nivel": nivel,
        "pico_max_g": float(_numero(d, "pico_max_g", 0, 16)),
        "rms_max_g": float(_numero(d, "rms_max_g", 0, 16)),
        "duracion_s": float(_numero(d, "duracion_s", 0, 86400 * 7, obligatorio=False) or 0),
        "modo": _opcion(d, "modo", MODOS),
        "sonora": bool(d.get("sonora", False)),
        "origen": origen,
        "confirmado_por": confirmado_por,
        "respuesta_s": _numero(d, "respuesta_s", 0, 86400, obligatorio=False),
        "crudo": d,
    }


def normalizar_ack(d):
    cmd = _opcion(d, "cmd", COMANDOS)
    ok = d.get("ok")
    if not isinstance(ok, bool):
        raise ValueError("ok debe ser verdadero o falso")
    return {"cmd": cmd, "ok": ok, "id": _entero(d, "id", 1, 2**62, obligatorio=False), "crudo": d}


def armar_comando(comando_id, cmd, payload):
    """Mensaje que se publica en .../cmd. 'cmd' e 'id' nunca los puede pisar el payload."""
    msg = {k: v for k, v in (payload or {}).items() if k not in ("cmd", "id")}
    msg["cmd"] = cmd
    msg["id"] = comando_id
    return json.dumps(msg, separators=(",", ":"))
