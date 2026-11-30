"""Exportación a Excel (.xlsx): se ve bien al abrirlo, sin tener que ajustar nada.

Usa las mismas columnas y valores que el CSV (csvexport.py), pero con lo que un CSV no puede guardar:
ancho de cada columna, encabezado en negrita fijo arriba, filtros, y fechas, horas y números con su formato.
Pensado para eventos y para las lecturas de un evento (pocas filas). Las lecturas por rango de días pueden
superar el límite de filas de Excel, por eso esas siguen solo en CSV.
"""
import io

from flask import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FORMATO = {"entero": "0", "fecha": "yyyy-mm-dd", "hora": "hh:mm:ss", "seg": "0.0", "g": "0.000"}
ANCHO_MIN, ANCHO_MAX = 8, 40


def _ancho(valor, tipo):
    if valor is None:
        return 0
    if tipo == "fecha":
        return 10
    if tipo == "hora":
        return 8
    if tipo == "g":
        return len(f"{valor:.3f}")
    if tipo == "seg":
        return len(f"{valor:.1f}")
    return len(str(valor))


def respuesta(nombre_archivo, hoja, columnas, filas):
    """'columnas' son (encabezado, tipo) y 'filas' tuplas de valores (datetime, float, str o None) en ese orden."""
    wb = Workbook()
    ws = wb.active
    ws.title = hoja
    ws.append([c for c, _ in columnas])
    anchos = [len(c) for c, _ in columnas]
    for fila in filas:
        ws.append(list(fila))
        fila_excel = ws.max_row
        for i, ((_, tipo), valor) in enumerate(zip(columnas, fila)):
            celda = ws.cell(row=fila_excel, column=i + 1)
            if tipo == "texto" and valor is not None:
                celda.data_type = "s"            # siempre texto: un "=..." nunca se interpreta como fórmula
            if tipo in FORMATO:
                celda.number_format = FORMATO[tipo]
            anchos[i] = max(anchos[i], _ancho(valor, tipo))

    negrita, fondo = Font(bold=True), PatternFill("solid", fgColor="E6E9ED")
    for i, _ in enumerate(columnas):
        c = ws.cell(row=1, column=i + 1)
        c.font, c.fill, c.alignment = negrita, fondo, Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(i + 1)].width = min(ANCHO_MAX, max(ANCHO_MIN, anchos[i] + 3))
    ws.freeze_panes = "A2"                       # el encabezado queda fijo al bajar
    ws.auto_filter.ref = ws.dimensions           # flechas de filtro en el encabezado

    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(), mimetype=MIME, headers={"Content-Disposition": f'attachment; filename="{nombre_archivo}"'})
