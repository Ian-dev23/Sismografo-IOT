# indicadores.py - LEDs, buzzer y pantalla OLED.
from machine import Pin, PWM


class Indicadores:
    def __init__(self, cfg, oled=None):
        self.verde = Pin(cfg.PIN_LED_VERDE, Pin.OUT, value=0)
        self.amarillo = Pin(cfg.PIN_LED_AMARILLO, Pin.OUT, value=0)
        self.rojo = Pin(cfg.PIN_LED_ROJO, Pin.OUT, value=0)
        self.buzzer = PWM(Pin(cfg.PIN_BUZZER), freq=2000, duty_u16=0)
        self.oled = oled
        self._buzz = 0

    def aplicar(self, salidas):
        v, a, r, b = salidas
        self.verde.value(v)
        self.amarillo.value(a)
        self.rojo.value(r)
        if b != self._buzz:            # solo cambia el PWM cuando hace falta
            self.buzzer.duty_u16(32768 if b else 0)
            self._buzz = b

    def pantalla(self, lineas):
        if self.oled is None:
            return
        try:
            self.oled.fill(0)
            for i, texto in enumerate(lineas[:8]):
                self.oled.text(texto[:16], 0, i * 8)
            self.oled.show()
        except OSError:
            pass                       # un fallo de la OLED no detiene el sistema
