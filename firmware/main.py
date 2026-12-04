# main.py - Sismógrafo con alerta (ESP32 + MPU-6050 + OLED + LEDs + buzzer + botón)
# Ciclo: temporizador a 50 Hz -> lectura -> filtro -> ventana de 1 s ->
# pico y RMS cada 0,5 s -> máquina de estados -> indicadores y mensajes MQTT.
#
# La alarma sonora NO se apaga sola: solo se apaga al confirmarla con el botón físico
# o con el comando "confirmar" del dashboard (aunque el temblor ya haya terminado).
import gc
import json
import os
import time
from machine import I2C, Pin, Timer

import config as cfg
from sensor import MPU6050, FiltroPasaAltos, Ventana, magnitud
from alarmas import GestorAlarmas
from indicadores import Indicadores
from red import Red
import pruebas

# Identifica este arranque: el contador de eventos vuelve a 0 al reiniciar y el servidor
# necesita distinguir un arranque de otro para no mezclar eventos.
SESION = int.from_bytes(os.urandom(4), "big")

# ---------------- Hardware ----------------
i2c = I2C(0, scl=Pin(cfg.PIN_SCL), sda=Pin(cfg.PIN_SDA), freq=400000)
print("[inicio] dispositivos I2C:", [hex(d) for d in i2c.scan()])

oled = None
try:
    import ssd1306
    oled = ssd1306.SSD1306_I2C(128, 64, i2c)
except Exception as e:
    print("[inicio] OLED no disponible:", e)

print("[inicio] equipo:", cfg.DISPOSITIVO, "| red:", "activada" if cfg.USAR_RED else "DESACTIVADA (USAR_RED=False)",
      "| broker:", cfg.MQTT_BROKER, cfg.MQTT_PUERTO, "TLS" if cfg.MQTT_TLS else "sin TLS", "| escenario:", cfg.ESCENARIO)
ind = Indicadores(cfg, oled)
mpu = None
while mpu is None:
    try:
        mpu = MPU6050(i2c)
    except OSError as e:
        print("[inicio] MPU-6050 no responde, reintento:", e)
        ind.pantalla(["SISMOGRAFO", "", "Sin sensor", "reintentando..."])
        time.sleep(1)

gestor = GestorAlarmas(cfg)
# En Wokwi el MPU-6050 entrega valores fijos que se cambian a mano: la línea base se calibra al arrancar y
# NO se mueve (alfa = 0), así un valor mantenido cuenta mientras se mantenga. En el montaje real se usa el
# filtro pasa-altos normal, que elimina la gravedad y la deriva lenta.
filtro = FiltroPasaAltos(0.0 if cfg.ESCENARIO == "wokwi" else cfg.ALFA_PASA_ALTOS)
n_ventana = int(cfg.FREC_MUESTREO_HZ * cfg.VENTANA_S)
n_paso = int(cfg.FREC_MUESTREO_HZ * cfg.PASO_S)
ventana = Ventana(n_ventana)
if cfg.ESCENARIO == "noche":
    gestor.modo = "noche"

# ---------------- Hora real (NTP) ----------------
hora_ok = False
t_ntp = -30000


def sincronizar_hora():
    """Pone el reloj en hora por NTP (cuando hay Wi-Fi). Sin hora real, los mensajes salen sin 'ts'."""
    global hora_ok, t_ntp
    t_ntp = time.ticks_ms()
    try:
        import ntptime
        ntptime.settime()
        hora_ok = time.localtime()[0] >= 2024
        print("[ntp] hora sincronizada" if hora_ok else "[ntp] hora no válida")
    except Exception as e:
        print("[ntp] no se pudo sincronizar:", e)


def ts_iso():
    """Hora de Panamá en ISO 8601 (por ejemplo 2026-12-01T10:15:02-05:00) o None si no hay hora real."""
    if not hora_ok:
        return None
    a = time.localtime(time.time() + cfg.ZONA_HORARIA_S)
    return "%04d-%02d-%02dT%02d:%02d:%02d-05:00" % (a[0], a[1], a[2], a[3], a[4], a[5])


# ---------------- Eventos asíncronos ----------------
muestras_pendientes = 0
boton_pulsado = False
t_ultimo_boton = 0
# En Wokwi el reposo es SIEMPRE el físico (X=0, Y=0, Z=1 g): no se calibra al arrancar, porque Wokwi conserva la
# posición de los controles entre un reinicio y otro y se tomaría como "reposo" una posición cualquiera.
# El comando "Calibrar reposo" del dashboard sigue funcionando. En el montaje real sí se calibra al encender.
pedir_calibracion = cfg.ESCENARIO != "wokwi"
if not pedir_calibracion:
    print("[calibracion] escenario wokwi: reposo fijo X=0 Y=0 Z=1 g (ponga los controles del MPU-6050 así antes de Play)")


def al_tick(_t):
    global muestras_pendientes
    muestras_pendientes += 1


def al_boton(_p):
    global boton_pulsado, t_ultimo_boton
    ahora = time.ticks_ms()
    if time.ticks_diff(ahora, t_ultimo_boton) > 250:      # antirrebote
        boton_pulsado = True
        t_ultimo_boton = ahora


boton = Pin(cfg.PIN_BOTON, Pin.IN, Pin.PULL_UP)
boton.irq(trigger=Pin.IRQ_FALLING, handler=al_boton)


def ahora_ms():
    return time.ticks_diff(time.ticks_ms(), T0)


def registrar(eventos):
    for e in eventos:
        e["dispositivo"] = cfg.DISPOSITIVO
        e["sesion"] = SESION
        ts = ts_iso()
        if ts:
            e["ts"] = ts
        print("[EVENTO]", json.dumps(e))
        red.publicar("eventos", e, qos=1, guardar=True)


def procesar_comando(d):
    global pedir_calibracion
    cmd = d.get("cmd")
    t = ahora_ms()
    if cmd == "config":
        gestor.configurar(d)
    elif cmd == "modo":
        gestor.configurar({"modo": d.get("valor")})
    elif cmd in ("armar", "desarmar"):
        gestor.configurar({"armado": cmd == "armar"})
    elif cmd == "calibrar":
        pedir_calibracion = True
    elif cmd == "confirmar":
        registrar(gestor.confirmar(t, "dashboard"))
    else:
        print("[cmd] desconocido:", d)
        return
    print("[cmd] aplicado:", cmd)
    # El ack repite el 'id' del comando para que el servidor sepa a cuál responde.
    # Si se cae la conexión justo ahora, el ack se guarda y se envía al reconectar.
    red.publicar("ack", {"cmd": cmd, "ok": True, "id": d.get("id"), "parametros": gestor.parametros()}, qos=1, guardar=True)


comandos_en_cola = []


def encolar_comando(d):
    """Callback de MQTT: solo guarda el comando. Se atiende en el ciclo principal, FUERA del callback, porque
    publicar con QoS 1 desde dentro del callback puede dejar al equipo esperando para siempre un acuse (PUBACK)
    que no llega: se congelarían los LEDs, el buzzer y el botón."""
    if len(comandos_en_cola) < 10:
        comandos_en_cola.append(d)


red = Red(cfg, encolar_comando)


def calibrar():
    ind.pantalla(["SISMOGRAFO", "", "Calibrando...", "no mover"])
    muestras = []
    for _ in range(cfg.MUESTRAS_CALIBRACION):
        try:
            muestras.append(mpu.leer_g())
        except OSError:
            pass
        time.sleep_ms(1000 // cfg.FREC_MUESTREO_HZ)
    base = filtro.calibrar(muestras)
    del muestras
    gc.collect()
    print("[calibracion] reposo (g):", [round(b, 3) for b in base])


def pantalla(pico, rms):
    p = gestor.parametros()
    pendiente = gestor.alarma_pendiente()
    esc = gestor.escalada or (gestor.snap is not None and gestor.snap["escalada"])
    ind.pantalla([
        "SISMOGRAFO " + ("NOCHE" if p["modo"] == "noche" else "NORMAL"),
        "Est: " + gestor.estado,
        "Pico: %.3f g" % pico,
        "RMS : %.3f g" % rms,
        "Max : %.3f g" % gestor.pico_max,
        ("ARMADO" if p["armado"] else "DESARMADO") + " Ev:%d" % gestor.contador,
        "WiFi:%s MQTT:%s" % ("OK" if red.wifi_ok() else "--", "OK" if red.mqtt_ok else "--"),
        "SIN ATENDER!" if (pendiente and esc) else ("CONFIRMAR ALARMA" if pendiente else "Esc: " + cfg.ESCENARIO[:11]),
    ])


# ---------------- Ciclo principal ----------------
gc.collect()                      # memoria lo más libre posible antes de empezar: el cifrado TLS la necesita
print("[inicio] memoria libre:", gc.mem_free())
T0 = time.ticks_ms()
timer = Timer(0)
timer.init(mode=Timer.PERIODIC, freq=cfg.FREC_MUESTREO_HZ, callback=al_tick)
contador_paso = 0
t_estado = 0
t_lectura = 0
pico = rms = 0.0
errores_sensor = 0
estado_previo = gestor.estado
t_escenario0 = None
n_muestras = 0

while True:
    try:
        if pedir_calibracion:
            calibrar()
            pedir_calibracion = False
            ventana.datos = []
            t_escenario0 = time.ticks_ms()
            n_muestras = 0
            muestras_pendientes = 0

        if muestras_pendientes > 0:
            muestras_pendientes -= 1
            try:
                a = mpu.leer_g()
            except OSError:
                errores_sensor += 1           # se ignora la muestra y se sigue
                continue
            n_muestras += 1
            ts = n_muestras / cfg.FREC_MUESTREO_HZ      # tiempo por conteo de muestras
            extra = pruebas.senal(cfg.ESCENARIO, ts)
            a = (a[0] + extra[0], a[1] + extra[1], a[2] + extra[2])
            ventana.agregar(magnitud(filtro.aplicar(a)))
            contador_paso += 1

            if contador_paso >= n_paso and ventana.llena():
                contador_paso = 0
                pico, rms = ventana.pico(), ventana.rms()
                t = ahora_ms()
                registrar(gestor.actualizar(t, pico, rms))
                if gestor.estado != estado_previo:
                    print("[ESTADO] %s -> %s  (t=%.1f s)" % (estado_previo, gestor.estado, ts))
                    estado_previo = gestor.estado
                print("t=%5.1f s  pico=%.3f g  rms=%.3f g  %s" % (ts, pico, rms, gestor.estado))
                pantalla(pico, rms)
                if time.ticks_diff(time.ticks_ms(), t_lectura) >= 1000:
                    t_lectura = time.ticks_ms()
                    lectura = {"dispositivo": cfg.DISPOSITIVO, "t_ms": t, "pico_g": round(pico, 4),
                               "rms_g": round(rms, 4), "estado": gestor.estado, "modo": gestor.modo}
                    if ts_iso():
                        lectura["ts"] = ts_iso()
                    red.publicar("lecturas", lectura)

        if boton_pulsado:
            boton_pulsado = False
            ev = gestor.confirmar(ahora_ms(), "boton")
            print("[boton] pulsado" + ("" if ev else " (no habia alarma activa)"))
            registrar(ev)

        ind.aplicar(gestor.salidas(ahora_ms()))
        red.mantener()
        while comandos_en_cola:                       # comandos recibidos por MQTT (confirmar, config, modo...)
            procesar_comando(comandos_en_cola.pop(0))

        if red.wifi_ok() and time.ticks_diff(time.ticks_ms(), t_ntp) >= (3600000 if hora_ok else 30000):
            sincronizar_hora()

        if time.ticks_diff(time.ticks_ms(), t_estado) >= 10000:
            t_estado = time.ticks_ms()
            print("[red]", red.diagnostico())
            red.publicar("estado", {"dispositivo": cfg.DISPOSITIVO, "online": True,
                                    "uptime_s": ahora_ms() // 1000, "mem_libre": gc.mem_free(),
                                    "rssi_dbm": red.rssi(), "errores_sensor": errores_sensor,
                                    "pendientes": red.pendientes_enviados(),
                                    "alarma_pendiente": gestor.alarma_pendiente(),
                                    "parametros": gestor.parametros()}, retener=True, qos=1)
        time.sleep_ms(2)
    except Exception as e:                    # el dispositivo nunca se detiene
        print("[error] en el ciclo principal:", e)
        time.sleep_ms(100)
