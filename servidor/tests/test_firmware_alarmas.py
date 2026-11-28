"""Pruebas de la máquina de estados del firmware (firmware/alarmas.py): alarma enclavada.

Regla de diseño: una alarma sonora solo se apaga al confirmarla (botón físico o dashboard),
aunque el temblor ya haya terminado. No necesitan base de datos ni broker.
"""
import sys
from pathlib import Path

import pytest

FIRMWARE = Path(__file__).resolve().parents[2] / "firmware"
sys.path.insert(0, str(FIRMWARE))
import alarmas                      # noqa: E402
import config as cfg                # noqa: E402


class Reloj:
    """Alimenta al gestor con una ventana cada 0,5 s, como el firmware."""

    def __init__(self, modo="normal"):
        self.g = alarmas.GestorAlarmas(cfg)
        self.g.modo = modo
        self.t = 0
        self.eventos = []

    def correr(self, segundos, pico):
        for _ in range(int(segundos * 2)):
            self.t += 500
            self.eventos += self.g.actualizar(self.t, pico, pico * 0.6)

    def tipos(self):
        return [e["tipo"] for e in self.eventos]


def buzzer(r):
    return r.g.salidas(r.t)[3]


def test_la_alarma_sigue_sonando_cuando_el_temblor_termina():
    r = Reloj()
    r.correr(10, 0.45)                       # temblor fuerte sostenido
    r.correr(5, 0.004)                       # silencio: el evento termina
    assert r.tipos()[-1] == "fin"
    assert r.g.estado == alarmas.ENFRIAMIENTO
    assert r.g.alarma_pendiente()
    r.correr(25, 0.004)                      # pasa mucho tiempo y nadie confirma
    assert r.g.alarma_pendiente()
    assert any(r.g.salidas(r.t + k * 50)[3] for k in range(40))      # el buzzer sigue sonando


def test_confirmar_despues_del_fin_apaga_la_alarma_y_registra_el_evento_correcto():
    r = Reloj()
    r.correr(10, 0.45)
    r.correr(5, 0.004)
    r.correr(10, 0.004)
    ev = r.g.confirmar(r.t, "boton")
    assert [e["tipo"] for e in ev] == ["confirmacion"]
    assert ev[0]["evento_id"] == 1 and ev[0]["nivel"] == "FUERTE" and ev[0]["origen"] == "boton"
    assert ev[0]["pico_max_g"] >= 0.44 and ev[0]["respuesta_s"] > 10
    assert not r.g.alarma_pendiente()
    assert all(r.g.salidas(r.t + k * 50)[3] == 0 for k in range(40))   # buzzer apagado
    assert r.g.confirmar(r.t, "dashboard") == []                       # ya no hay nada que confirmar


def test_la_alarma_enclavada_tambien_escala_si_nadie_la_atiende():
    r = Reloj()
    r.correr(8, 0.45)
    r.correr(4, 0.004)                       # termina el evento
    r.correr(30, 0.004)
    assert r.tipos().count("escalamiento") == 1                        # una sola vez
    esc = [e for e in r.eventos if e["tipo"] == "escalamiento"][0]
    assert esc["evento_id"] == 1


def test_confirmar_durante_el_evento_sigue_funcionando():
    r = Reloj()
    r.correr(6, 0.45)
    assert r.g.estado == alarmas.FUERTE
    ev = r.g.confirmar(r.t, "dashboard")
    assert ev[0]["tipo"] == "confirmacion" and r.g.estado == alarmas.CONFIRMADA
    r.correr(6, 0.004)                       # termina el evento ya confirmado
    assert not r.g.alarma_pendiente() and r.g.snap is None


def test_un_evento_nuevo_toma_el_relevo_de_la_alarma_pendiente():
    r = Reloj()
    r.correr(8, 0.45)
    r.correr(4, 0.004)                       # termina el evento 1 sin confirmar
    assert r.g.snap is not None
    r.correr(15, 0.45)                       # evento 2
    assert r.g.contador == 2 and r.g.snap is None and r.g.alarma_pendiente()
    ev = r.g.confirmar(r.t, "boton")
    assert ev[0]["evento_id"] == 2


def test_golpes_aislados_no_dejan_alarma_pendiente():
    r = Reloj()
    r.correr(1, 0.35)                        # golpe de 1 s: no llega a la duración mínima
    r.correr(5, 0.004)
    assert "descartado" in r.tipos() and "inicio" not in r.tipos()
    assert not r.g.alarma_pendiente() and r.g.snap is None


def test_modo_noche_leve_se_registra_en_silencio_y_no_se_enclava():
    r = Reloj(modo="noche")
    r.correr(8, 0.08)
    r.correr(5, 0.004)
    assert "inicio" in r.tipos() and "fin" in r.tipos()
    assert not r.g.alarma_pendiente() and all(e["sonora"] is False for e in r.eventos if e["tipo"] in ("inicio", "fin"))


def test_modo_noche_fuerte_si_se_enclava():
    r = Reloj(modo="noche")
    r.correr(8, 0.45)
    r.correr(5, 0.004)
    assert r.g.alarma_pendiente()


def test_ya_no_existe_el_silencio_temporal():
    assert not hasattr(alarmas.GestorAlarmas, "silenciar")
    assert not hasattr(cfg, "SILENCIO_S")


# ------------------------------------------------------------------ línea base fija (Wokwi, control manual del MPU-6050)
from sensor import FiltroPasaAltos, Ventana, magnitud   # noqa: E402
import pruebas                                            # noqa: E402


def simular(alfa, tramos):
    """tramos: lista de (segundos, desplazamiento_x_g). Devuelve el gestor, los eventos y los picos por ventana."""
    filtro = FiltroPasaAltos(alfa)
    filtro.calibrar([(0.0, 0.0, 1.0)] * 100)
    g = alarmas.GestorAlarmas(cfg)
    ventana = Ventana(50)
    eventos, picos, n = [], [], 0
    for segundos, x in tramos:
        for _ in range(int(segundos * 50)):
            n += 1
            ventana.agregar(magnitud(filtro.aplicar((x, 0.0, 1.0))))
            if n % 25 == 0 and ventana.llena():
                picos.append(ventana.pico())
                eventos += g.actualizar(n * 20, ventana.pico(), ventana.rms())
    return g, eventos, picos


def test_con_el_filtro_normal_un_valor_mantenido_se_apaga_en_un_segundo():
    _, eventos, picos = simular(cfg.ALFA_PASA_ALTOS, [(2, 0.0), (6, 0.5)])         # control desplazado 0,5 g y mantenido 6 s
    assert max(picos[-4:]) < 0.04                                                    # al final ya "no marca nada"
    assert [e["tipo"] for e in eventos] == ["descartado"]                            # solo se ve como golpe corto


def test_con_la_linea_base_fija_un_valor_mantenido_sigue_siendo_temblor():
    g, eventos, picos = simular(0.0, [(2, 0.0), (6, 0.5)])
    assert all(abs(p - 0.5) < 0.02 for p in picos[-6:])                              # sigue marcando 0,5 g mientras se mantiene
    assert [e["tipo"] for e in eventos][:1] == ["inicio"] and eventos[0]["nivel"] == "FUERTE"
    assert g.estado == alarmas.FUERTE and g.alarma_pendiente()


def test_con_la_linea_base_fija_al_soltar_el_control_el_evento_termina_sin_un_segundo_evento():
    g, eventos, _ = simular(0.0, [(2, 0.0), (6, 0.5), (6, 0.0)])                     # se mantiene y se suelta
    tipos = [e["tipo"] for e in eventos]
    assert tipos == ["inicio", "fin"]                                                # no aparece un evento falso al soltar
    assert g.alarma_pendiente()                                                      # la alarma sigue hasta confirmarla


def test_el_nivel_sigue_al_valor_que_se_mantiene():
    for x, nivel in ((0.08, "LEVE"), (0.2, "MODERADO"), (0.5, "FUERTE")):
        _, eventos, _ = simular(0.0, [(2, 0.0), (6, x)])
        assert eventos[0]["tipo"] == "inicio" and eventos[0]["nivel"] == nivel, (x, eventos[:1])


def test_el_escenario_wokwi_no_inyecta_senal_sintetica():
    assert pruebas.senal("wokwi", 12.3) == (0.0, 0.0, 0.0)
    assert pruebas.senal("manual", 12.3) == (0.0, 0.0, 0.0)
