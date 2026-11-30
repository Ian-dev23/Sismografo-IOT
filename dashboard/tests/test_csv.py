"""Formato de los CSV descargables (no necesitan base de datos)."""
import csv
import io
from datetime import datetime, timezone

from flask import Flask

from dashboard import csvexport

EVENTO = {
    "id": 7, "descartado": False, "nivel": "MODERADO", "modo": "normal", "sonora": True, "escalado": True,
    "inicio": datetime(2026, 11, 30, 1, 33, 2, tzinfo=timezone.utc),       # 20:33:02 en Panamá (UTC-5)
    "fin": datetime(2026, 11, 30, 1, 33, 32, tzinfo=timezone.utc),
    "duracion_s": 30.5, "pico_max_g": 0.4731, "rms_max_g": 0.333, "confirmado_por": "web:admin",
    "confirmado_en": datetime(2026, 11, 30, 1, 35, 10, tzinfo=timezone.utc), "respuesta_s": 108.5,
}


def leer(columnas, filas):
    """Genera el CSV como lo recibe el navegador y lo lee con el separador ';'."""
    app = Flask(__name__)
    with app.test_request_context():
        r = csvexport.respuesta("prueba.csv", columnas, filas)
        texto = r.get_data(as_text=True)
    assert texto.startswith("﻿")                                   # BOM para que Excel lea los acentos
    return list(csv.reader(io.StringIO(texto[1:]), delimiter=";"))


def test_evento_con_valores_legibles_en_hora_de_panama():
    fila = dict(zip(csvexport.COLUMNAS_EVENTOS, csvexport.fila_evento("sismo-1", EVENTO)))
    assert fila["Tipo"] == "Temblor" and fila["Nivel"] == "MEDIO" and fila["Modo"] == "Normal"
    assert fila["Inicio"] == "2026-11-29 20:33:02" and fila["Confirmado el"] == "2026-11-29 20:35:10"
    assert fila["Pico (g)"] == "0.473" and fila["Duración (s)"] == "30.5" and fila["Respuesta (s)"] == "108.5"
    assert fila["Alarma sonora"] == "Sí" and fila["Sin atender"] == "Sí"
    assert fila["Confirmado por"] == "admin (panel web)" and fila["Equipo"] == "sismo-1"


def test_replica_y_valores_vacios():
    e = dict(EVENTO, descartado=True, fin=None, confirmado_por=None, confirmado_en=None, respuesta_s=None, escalado=False)
    fila = dict(zip(csvexport.COLUMNAS_EVENTOS, csvexport.fila_evento("sismo-1", e)))
    assert fila["Tipo"] == "Réplica" and fila["Fin"] == "" and fila["Confirmado por"] == "" and fila["Sin atender"] == "No"
    assert csvexport.quien("boton") == "Botón físico"


def test_archivo_separado_por_punto_y_coma_con_encabezados_en_espanol():
    filas = leer(csvexport.COLUMNAS_EVENTOS, [csvexport.fila_evento("sismo-1", EVENTO)])
    assert filas[0][:3] == ["ID", "Tipo", "Nivel"] and len(filas[0]) == len(filas[1]) == 15


def test_lecturas():
    filas = leer(csvexport.COLUMNAS_LECTURAS,
                 [csvexport.fila_lectura("sismo-1", EVENTO["inicio"], 0.0061, 0.002, "MODERADO", "noche")])
    assert filas[1] == ["2026-11-29 20:33:02", "0.006", "0.002", "MEDIO", "Noche", "sismo-1"]


def test_neutraliza_formulas_pero_no_numeros_negativos():
    assert csvexport.texto("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")"
    assert csvexport.quien("=1+1").startswith("'=")
    assert csvexport.numero(-0.0051, 3) == "-0.005"                       # un número no se toca
