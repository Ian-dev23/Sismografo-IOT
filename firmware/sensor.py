# sensor.py - Lectura del MPU-6050 por I2C, calibración y filtro pasa-altos.
import struct
import time

DIR_MPU = 0x68
REG_PWR_MGMT_1 = 0x6B
REG_CONFIG = 0x1A
REG_ACCEL_CONFIG = 0x1C
REG_ACCEL_XOUT_H = 0x3B
LSB_POR_G = 16384.0          # rango ±2 g (hoja de datos, AFS_SEL = 0)


class MPU6050:
    def __init__(self, i2c, direccion=DIR_MPU):
        self.i2c = i2c
        self.dir = direccion
        self.i2c.writeto_mem(self.dir, REG_PWR_MGMT_1, b"\x00")   # despertar
        time.sleep_ms(50)
        self.i2c.writeto_mem(self.dir, REG_ACCEL_CONFIG, b"\x00")  # ±2 g
        self.i2c.writeto_mem(self.dir, REG_CONFIG, b"\x03")        # filtro digital interno

    def leer_g(self):
        """Devuelve (ax, ay, az) en g."""
        datos = self.i2c.readfrom_mem(self.dir, REG_ACCEL_XOUT_H, 6)
        ax, ay, az = struct.unpack(">hhh", datos)
        return ax / LSB_POR_G, ay / LSB_POR_G, az / LSB_POR_G


class FiltroPasaAltos:
    """Quita la gravedad y la deriva lenta.

    La gravedad se estima con una media móvil exponencial por eje
    (línea base). La parte dinámica es lectura - línea base.
    """

    def __init__(self, alfa):
        self.alfa = alfa
        self.base = [0.0, 0.0, 1.0]

    def calibrar(self, muestras):
        """muestras: lista de tuplas (ax, ay, az) tomadas en reposo."""
        n = len(muestras)
        if n == 0:
            return self.base
        self.base = [sum(m[i] for m in muestras) / n for i in range(3)]
        return self.base

    def aplicar(self, a):
        din = [0.0, 0.0, 0.0]
        for i in range(3):
            self.base[i] += self.alfa * (a[i] - self.base[i])
            din[i] = a[i] - self.base[i]
        return din


class Ventana:
    """Guarda las magnitudes de la última ventana y calcula pico y RMS."""

    def __init__(self, tamano):
        self.tamano = tamano
        self.datos = []

    def agregar(self, valor):
        self.datos.append(valor)
        if len(self.datos) > self.tamano:
            self.datos.pop(0)

    def llena(self):
        return len(self.datos) >= self.tamano

    def pico(self):
        return max(self.datos) if self.datos else 0.0

    def rms(self):
        if not self.datos:
            return 0.0
        return (sum(v * v for v in self.datos) / len(self.datos)) ** 0.5


def magnitud(v):
    return (v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) ** 0.5
