"""Exportación a CSV (RFC 4180) con columnas fijas y fechas ISO 8601 con la hora de Panamá (-05:00).

El archivo lleva marca BOM UTF-8 para que Excel lo abra con los acentos bien. Los números usan punto
decimal (formato de máquina). Las celdas de texto que empiezan con = + - @ se neutralizan para que una
hoja de cálculo no las interprete como fórmulas.
"""
import csv
import io

from flask import Response, stream_with_context

from servidor.comun.tiempo import iso_panama

COLUMNAS_EVENTOS = ("id", "dispositivo", "inicio", "fin", "duracion_s", "nivel", "pico_max_g", "rms_max_g", "modo",
                    "sonora", "escalado", "replica", "confirmado_por", "confirmado_en", "respuesta_s")
COLUMNAS_LECTURAS = ("ts", "dispositivo", "pico_g", "rms_g", "estado", "modo")


def celda(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if hasattr(v, "isoformat"):
        return iso_panama(v)
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


def respuesta(nombre_archivo, columnas, filas):
    """Respuesta HTTP en streaming: 'filas' es un iterable de tuplas ya ordenadas como 'columnas'."""
    def generar():
        buf = io.StringIO()
        w = csv.writer(buf)                      # dialecto "excel": comillas y CRLF según RFC 4180
        buf.write("﻿")
        w.writerow(columnas)
        yield buf.getvalue()
        for fila in filas:
            buf.seek(0)
            buf.truncate()
            w.writerow([celda(v) for v in fila])
            yield buf.getvalue()
    return Response(stream_with_context(generar()), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{nombre_archivo}"'})


def fila_evento(disp, e):
    return (e["id"], disp, e["inicio"], e["fin"], e["duracion_s"], "MEDIO" if e["nivel"] == "MODERADO" else e["nivel"], e["pico_max_g"], e["rms_max_g"], e["modo"],
            e["sonora"], e["escalado"], e["descartado"], e["confirmado_por"], e["confirmado_en"], e["respuesta_s"])
