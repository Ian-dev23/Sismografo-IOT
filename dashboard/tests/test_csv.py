"""Formato de los CSV y del Excel descargables (no necesitan base de datos)."""
import csv
import io
from datetime import datetime, timezone

from flask import Flask
from openpyxl import load_workbook

from dashboard import csvexport, xlsxexport

EVENTO = {
    "id": 7, "descartado": False, "nivel": "MODERADO", "modo": "normal", "sonora": True, "escalado": True,
    "inicio": datetime(2026, 11, 30, 1, 33, 2, tzinfo=timezone.utc),       # 20:33:02 del 29/11 en Panamá (UTC-5)
    "fin": datetime(2026, 11, 30, 1, 33, 32, tzinfo=timezone.utc),
    "duracion_s": 30.5, "pico_max_g": 0.4731, "rms_max_g": 0.333, "confirmado_por": "web:admin",
    "confirmado_en": datetime(2026, 11, 30, 1, 35, 10, tzinfo=timezone.utc), "respuesta_s": 108.5,
}


def descargar(funcion, *args):
    app = Flask(__name__)
    with app.test_request_context():
        return funcion(*args).get_data()


def leer_csv(columnas, filas):
    texto = descargar(csvexport.respuesta, "prueba.csv", columnas, filas).decode("utf-8")
    assert texto.startswith("﻿")                                   # BOM para que Excel lea los acentos
    return list(csv.reader(io.StringIO(texto[1:]), delimiter=";"))


# ---------------------------------------------------------------- CSV
def test_evento_con_valores_legibles_en_hora_de_panama():
    fila = dict(zip(csvexport.COLUMNAS_EVENTOS, csvexport.fila_evento("sismo-1", EVENTO)))
    assert fila["Tipo"] == "Temblor" and fila["Nivel"] == "MEDIO" and fila["Modo"] == "Normal"
    assert fila["Fecha"] == "2026-11-29" and fila["Hora inicio"] == "20:33:02" and fila["Hora fin"] == "20:33:32"
    assert fila["Fecha confirmación"] == "2026-11-29" and fila["Hora confirmación"] == "20:35:10"
    assert fila["Pico (g)"] == "0.473" and fila["Duración (s)"] == "30.5" and fila["Respuesta (s)"] == "108.5"
    assert fila["Alarma sonora"] == "Sí" and fila["Sin atender"] == "Sí"
    assert fila["Confirmado por"] == "admin (panel web)" and fila["Equipo"] == "sismo-1"


def test_replica_y_valores_vacios():
    e = dict(EVENTO, descartado=True, fin=None, confirmado_por=None, confirmado_en=None, respuesta_s=None, escalado=False)
    fila = dict(zip(csvexport.COLUMNAS_EVENTOS, csvexport.fila_evento("sismo-1", e)))
    assert fila["Tipo"] == "Réplica" and fila["Hora fin"] == "" and fila["Confirmado por"] == "" and fila["Sin atender"] == "No"
    assert csvexport.quien("boton") == "Botón físico"


def test_csv_separado_por_punto_y_coma_con_encabezados_en_espanol():
    filas = leer_csv(csvexport.COLUMNAS_EVENTOS, [csvexport.fila_evento("sismo-1", EVENTO)])
    assert filas[0][:4] == ["ID", "Tipo", "Nivel", "Fecha"] and len(filas[0]) == len(filas[1]) == len(csvexport.EVENTOS)


def test_csv_de_lecturas():
    filas = leer_csv(csvexport.COLUMNAS_LECTURAS,
                     [csvexport.fila_lectura("sismo-1", EVENTO["inicio"], 0.0061, 0.002, "MODERADO", "noche")])
    assert filas[1] == ["2026-11-29", "20:33:02", "0.006", "0.002", "MEDIO", "Noche", "sismo-1"]


def test_csv_neutraliza_formulas_pero_no_numeros_negativos():
    assert csvexport.texto("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")"
    assert csvexport.fila_evento("sismo-1", dict(EVENTO, confirmado_por="=1+1"))[12].startswith("'=")
    assert csvexport.numero(-0.0051, 3) == "-0.005"                       # un número no se toca


# ---------------------------------------------------------------- Excel
def abrir_excel(filas, columnas=csvexport.EVENTOS):
    datos = descargar(xlsxexport.respuesta, "prueba.xlsx", "Eventos", columnas, filas)
    return load_workbook(io.BytesIO(datos)).active


def test_excel_con_tipos_reales_formatos_y_anchos():
    ws = abrir_excel([csvexport.valores_evento("sismo-1", EVENTO)])
    encabezado = [c.value for c in ws[1]]
    assert encabezado == list(csvexport.COLUMNAS_EVENTOS) and ws[1][0].font.bold
    fila = dict(zip(encabezado, ws[2]))
    assert fila["Fecha"].value == datetime(2026, 11, 29, 20, 33, 2) and fila["Fecha"].number_format == "yyyy-mm-dd"
    assert fila["Hora inicio"].number_format == "hh:mm:ss"
    assert fila["Pico (g)"].value == 0.4731 and fila["Pico (g)"].number_format == "0.000"
    assert fila["Confirmado por"].value == "admin (panel web)"
    ancho = {c: ws.column_dimensions[ws.cell(row=1, column=i + 1).column_letter].width for i, c in enumerate(encabezado)}
    assert ancho["Confirmado por"] >= len("admin (panel web)") and ancho["Fecha"] >= 10
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref


def test_excel_no_convierte_texto_en_formula():
    ws = abrir_excel([csvexport.valores_evento("sismo-1", dict(EVENTO, confirmado_por="=1+1"))])
    celda = ws.cell(row=2, column=13)
    assert celda.data_type == "s" and celda.value.startswith("=1+1")
