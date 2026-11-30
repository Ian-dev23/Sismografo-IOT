"""Exportación a CSV pensada para abrirse directo en Excel con la configuración regional de Panamá.

Formato, igual en todos los archivos:
- Columnas separadas por ";" (el separador de listas de Windows en español) y decimales con punto (es-PA).
- UTF-8 con marca BOM, para que Excel muestre bien los acentos.
- Fechas "AAAA-MM-DD HH:MM:SS" en hora de Panamá: Excel las reconoce como fecha y también se ordenan bien
  como texto.
- Encabezados en español con su unidad, y valores legibles: Sí/No, MEDIO en vez de MODERADO, "admin (panel web)".
- Filas en orden cronológico, de la más antigua a la más reciente.
- Las celdas de texto que empiezan con = + - @ se neutralizan para que la hoja de cálculo no las interprete
  como fórmulas.
"""
import csv
import io

from flask import Response, stream_with_context

from servidor.comun.tiempo import a_panama

SEPARADOR = ";"

COLUMNAS_EVENTOS = ("ID", "Tipo", "Nivel", "Inicio", "Fin", "Duración (s)", "Pico (g)", "RMS máx. (g)", "Modo",
                    "Alarma sonora", "Sin atender", "Confirmado por", "Confirmado el", "Respuesta (s)", "Equipo")
COLUMNAS_LECTURAS = ("Fecha y hora", "Pico (g)", "RMS (g)", "Estado", "Modo", "Equipo")


# ---------------------------------------------------------------- formato de cada tipo de dato
def texto(v):
    """Texto tal cual, salvo que empiece como una fórmula: entonces se antepone un apóstrofo."""
    if v is None:
        return ""
    v = str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def fecha(v):
    return a_panama(v).strftime("%Y-%m-%d %H:%M:%S") if v is not None else ""


def numero(v, decimales):
    return f"{v:.{decimales}f}" if v is not None else ""


def si_no(v):
    return "" if v is None else ("Sí" if v else "No")


def nivel(n):
    return "MEDIO" if n == "MODERADO" else texto(n)


def quien(p):
    """Quién confirmó, igual que en el dashboard: 'boton' -> Botón físico, 'web:admin' -> admin (panel web)."""
    if not p:
        return ""
    if p == "boton":
        return "Botón físico"
    if p == "web":
        return "Panel web"
    return texto(p.replace("web:", "", 1) + " (panel web)")


def modo(m):
    return texto(m.capitalize()) if m else ""


# ---------------------------------------------------------------- filas
def fila_evento(disp, e):
    return (e["id"], "Réplica" if e["descartado"] else "Temblor", nivel(e["nivel"]), fecha(e["inicio"]), fecha(e["fin"]),
            numero(e["duracion_s"], 1), numero(e["pico_max_g"], 3), numero(e["rms_max_g"], 3), modo(e["modo"]),
            si_no(e["sonora"]), si_no(e["escalado"]), quien(e["confirmado_por"]), fecha(e["confirmado_en"]),
            numero(e["respuesta_s"], 1), texto(disp))


def fila_lectura(disp, ts, pico_g, rms_g, estado, modo_):
    return (fecha(ts), numero(pico_g, 3), numero(rms_g, 3), nivel(estado), modo(modo_), texto(disp))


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
