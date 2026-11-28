# pruebas.py - Generador de escenarios de prueba (SOLO para el simulador).
# En Wokwi el MPU-6050 entrega valores fijos que se cambian a mano con
# deslizadores; no puede producir una oscilación. Por eso este módulo
# suma a la lectura real una señal sintética conocida (en g). En el
# montaje físico se usa ESCENARIO = "manual" y la vibración es real.
import math

_semilla = 12345


def _ruido(amp):
    # Generador congruencial simple: igual en MicroPython y en la PC.
    global _semilla
    _semilla = (1103515245 * _semilla + 12345) & 0x7FFFFFFF
    return (_semilla / 0x7FFFFFFF * 2 - 1) * amp


def _golpe(t, t0, amp):
    """Impulso amortiguado de 0,3 s (paso, portazo o golpe en la mesa)."""
    dt = t - t0
    if 0 <= dt < 0.3:
        return amp * math.exp(-dt / 0.05) * math.sin(2 * math.pi * 12 * dt)
    return 0.0


# (inicio_s, fin_s, amplitud_g) a 3 Hz: leve -> moderado -> fuerte
TRAMOS_SOSTENIDA = ((5, 15, 0.08), (15, 25, 0.20), (25, 35, 0.45))
TRAMOS_SIN_ATENDER = ((5, 45, 0.45),)
GOLPES = ((5.0, 0.12), (9.0, 0.35), (13.0, 0.60), (13.8, 0.15), (18.0, 0.35))


def _sostenida(t, tramos):
    for ini, fin, amp in tramos:
        if ini <= t < fin:
            return amp * math.sin(2 * math.pi * 3 * t)
    return 0.0


def senal(escenario, t):
    """Aceleración extra (dx, dy, dz) en g para el instante t (s)."""
    dx = 0.0
    if escenario == "golpes":
        for t0, amp in GOLPES:
            dx += _golpe(t, t0, amp)
    elif escenario in ("sostenida", "noche"):
        dx = _sostenida(t, TRAMOS_SOSTENIDA)
    elif escenario == "sin_atender":
        dx = _sostenida(t, TRAMOS_SIN_ATENDER)
    elif escenario == "secuencia":
        if t < 25:
            for t0, amp in GOLPES:
                dx += _golpe(t, t0 + 5, amp)        # golpes entre 10 y 23 s
        else:
            dx = _sostenida(t - 25, TRAMOS_SOSTENIDA)  # sostenida desde 30 s
    elif escenario in ("manual", "wokwi"):
        return (0.0, 0.0, 0.0)
    # ruido de fondo pequeño en todos los escenarios sintéticos
    return (dx + _ruido(0.004), 0.3 * dx + _ruido(0.004), _ruido(0.004))
