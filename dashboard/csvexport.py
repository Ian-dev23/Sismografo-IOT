"""Exportación de eventos y lecturas: columnas comunes y archivo CSV pensado para Excel en Panamá.

Las columnas y los valores (ya legibles: Sí/No, MEDIO en vez de MODERADO, "admin (panel web)") se definen
una sola vez aquí y los usan tanto el CSV como el Excel (xlsxexport.py).

Formato del CSV, igual en todos los archivos:
- Columnas separadas por ";" (el separador de listas de Windows en español) y decimales con punto (es-PA).
- UTF-8 con marca BOM, para que Excel muestre bien los acentos.
- Fecha y hora en columnas separadas ("2026-11-29" y "20:33:02", hora de Panamá): así Excel las reconoce y
  las muestra completas sin tener que ensanchar la columna.
- Filas en orden cronológico, de la más antigua a la más reciente.
- Las celdas de texto que empiezan con = + - @ se neutralizan para que la hoja de cálculo no las interprete
  como fórmulas.
"""
import csv
import io

from flask import Response, stream_with_context

from servidor.comun.tiempo import a_panama

SEPARADOR = ";"

# Columnas: (encabezado, tipo). Tipos: entero, texto, fecha, hora, seg (1 decimal), g (3 decimales).
EVENTOS = (("ID", "entero"), ("Tipo", "texto"), ("Nivel", "texto"), ("Fecha", "fecha"), ("Hora inicio", "hora"),
           ("Hora fin", "hora"), ("Duración (s)", "seg"), ("Pico (g)", "g"), ("RMS máx. (g)", "g"), ("Modo", "texto"),
           ("Alarma sonora", "texto"), ("Sin atender", "texto"), ("Confirmado por", "texto"),
           ("Fecha confirmación", "fecha"), ("Hora confirmación", "hora"), ("Respuesta (s)", "seg"), ("Equipo", "texto"))
LECTURAS = (("Fecha", "fecha"), ("Hora", "hora"), ("Pico (g)", "g"), ("RMS (g)", "g"), ("Estado", "texto"),
            ("Modo", "texto"), ("Equipo", "texto"))

COLUMNAS_EVENTOS = tuple(c for c, _ in EVENTOS)
COLUMNAS_LECTURAS = tuple(c for c, _ in LECTURAS)


# ---------------------------------------------------------------- valores legibles
def si_no(v):
    return None if v is None else ("Sí" if v else "No")


def nivel(n):
    return "MEDIO" if n == "MODERADO" else n


def quien(p):
    """Quién confirmó, igual que en el dashboard: 'boton' -> Botón físico, 'web:admin' -> admin (panel web)."""
    if not p:
        return None
    if p == "boton":
        return "Botón físico"
    if p == "web":
        return "Panel web"
    return p.replace("web:", "", 1) + " (panel web)"


def modo(m):
    return m.capitalize() if m else None


def local(dt):
    """Fecha y hora de Panamá sin zona horaria (Excel no admite zonas)."""
    return a_panama(dt).replace(tzinfo=None) if dt is not None else None


def valores_evento(disp, e):
    """Valores de un evento en el orden de EVENTOS. Las fechas y horas son datetime; los números, float."""
    ini, fin, conf = local(e["inicio"]), local(e["fin"]), local(e["confirmado_en"])
    return (e["id"], "Réplica" if e["descartado"] else "Temblor", nivel(e["nivel"]), ini, ini, fin,
            e["duracion_s"], e["pico_max_g"], e["rms_max_g"], modo(e["modo"]), si_no(e["sonora"]), si_no(e["escalado"]),
            quien(e["confirmado_por"]), conf, conf, e["respuesta_s"], disp)


def valores_lectura(disp, ts, pico_g, rms_g, estado, modo_):
    ts = local(ts)
    return (ts, ts, pico_g, rms_g, nivel(estado), modo(modo_), disp)


# ---------------------------------------------------------------- formato CSV
def texto(v):
    """Texto tal cual, salvo que empiece como una fórmula: entonces se antepone un apóstrofo."""
    v = str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def numero(v, decimales):
    return f"{v:.{decimales}f}"


FORMATO_CSV = {
    "entero": str, "texto": texto, "fecha": lambda v: v.strftime("%Y-%m-%d"), "hora": lambda v: v.strftime("%H:%M:%S"),
    "seg": lambda v: numero(v, 1), "g": lambda v: numero(v, 3),
}


def a_csv(columnas, valores):
    return tuple("" if v is None else FORMATO_CSV[tipo](v) for (_, tipo), v in zip(columnas, valores))


def fila_evento(disp, e):
    return a_csv(EVENTOS, valores_evento(disp, e))


def fila_lectura(disp, *lectura):
    return a_csv(LECTURAS, valores_lectura(disp, *lectura))


# ---------------------------------------------------------------- respuesta HTTP
def respuesta(nombre_archivo, columnas, filas):
    """Respuesta HTTP en streaming: 'filas' es un iterable de tuplas ya formateadas y ordenadas como 'columnas'."""
    def generar():
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=SEPARADOR)     # comillas y fin de línea CRLF como en RFC 4180
        buf.write("﻿")                          # BOM: Excel abre el archivo como UTF-8
        w.writerow(columnas)
        yield buf.getvalue()
        for fila in filas:
            buf.seek(0)
            buf.truncate()
            w.writerow(fila)
            yield buf.getvalue()
    return Response(stream_with_context(generar()), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{nombre_archivo}"'})
