"""Simulador del sismógrafo ESP32, para probar el servidor y el dashboard sin el equipo armado.

Usa la MISMA máquina de estados que el firmware (firmware/alarmas.py) y habla con el broker
igual que el equipo: lecturas cada 1 s, eventos, estado cada 10 s con última voluntad,
comandos en .../cmd y respuesta en .../cmd/ack.

Uso (desde la raíz del repositorio):
    python -m servidor.simulador.dispositivo            # interactivo: teclas para provocar eventos
    python -m servidor.simulador.dispositivo --auto     # secuencia automática de demostración

Teclas (escriba la letra y Enter):
    p  paso (0,12 g)          g  golpe aislado (0,35 g)      d  golpe doble (0,60 y 0,15 g)
    1  vibración leve         2  vibración moderada          3  vibración fuerte   (12 s cada una)
    s  vibración creciente leve -> moderada -> fuerte (30 s)
    b  botón físico CONFIRMAR w  cortar / restablecer el Wi-Fi
    h  ayuda                  q  salir
Es una herramienta de prueba: no reemplaza las pruebas con el equipo real.
"""
import argparse
import json
import math
import queue
import random
import ssl
import sys
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt

from servidor.comun import config, tiempo

FIRMWARE = Path(__file__).resolve().parents[2] / "firmware"
sys.path.insert(0, str(FIRMWARE))
import alarmas                       # noqa: E402  (módulo del firmware, sin dependencias de hardware)
import config as cfg_fw              # noqa: E402  (valores iniciales del firmware)
from sensor import Ventana           # noqa: E402

FREC = cfg_fw.FREC_MUESTREO_HZ
PERIODO_ESTADO_S = 10
SECUENCIA_AUTO = [(8, "p"), (14, "g"), (20, "d"), (30, "s")]

AYUDA = __doc__.split("Teclas")[1].split("Es una")[0]


class Simulador:
    def __init__(self):
        self.disp = config.DISPOSITIVO_ID
        self.base = config.TOPICO_BASE
        self.sesion = int(time.time())
        self.gestor = alarmas.GestorAlarmas(cfg_fw)
        self.ventana = Ventana(int(FREC * cfg_fw.VENTANA_S))
        self.muestras = 0
        self.acciones = []                 # (tipo, inicio_s, fin_s, amplitud_g)
        self.cola_cmd = queue.Queue()
        self.teclas = queue.Queue()
        self.pendientes = []               # eventos generados sin conexión
        self.en_linea = False
        self.calibrando_hasta = 0.0
        self.parar = threading.Event()
        self.cliente = self._crear_cliente()

    # ------------------------------------------------------------------ MQTT
    def _crear_cliente(self):
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.disp, protocol=mqtt.MQTTv311)
        usuario = config.entorno("SIM_MQTT_USUARIO", config.MQTT_USUARIO)
        if usuario:
            c.username_pw_set(usuario, config.entorno("SIM_MQTT_CLAVE", config.MQTT_CLAVE))
        if config.MQTT_TLS:
            c.tls_set(ca_certs=config.MQTT_CA or None, cert_reqs=ssl.CERT_REQUIRED)
        c.will_set(self.base + "/estado", '{"online": false}', qos=1, retain=True)
        c.reconnect_delay_set(1, 10)
        c.on_connect = self._al_conectar
        c.on_connect_fail = self._al_fallar
        c.on_message = lambda _c, _u, m: self.cola_cmd.put(m.payload)
        return c

    def _al_conectar(self, cliente, _u, _f, codigo, _p):
        if codigo.is_failure:
            print("[red] el broker rechazó la conexión:", codigo)
            return
        cliente.subscribe(self.base + "/cmd", 1)
        self.en_linea = True
        print("[red] conectado al broker")

    def _al_fallar(self, _c, _u):
        ahora = time.monotonic()
        if ahora - getattr(self, "_ultimo_aviso", 0) >= 15:
            self._ultimo_aviso = ahora
            print(f"[red] no se pudo conectar con el broker {config.MQTT_HOST}:{config.MQTT_PUERTO} "
                  "(red, firewall o puerto bloqueado); reintentando…")

    def conectar(self):
        self.cliente.connect_async(config.MQTT_HOST, config.MQTT_PUERTO, keepalive=30)
        self.cliente.loop_start()

    def publicar(self, clave, datos, qos=0, retener=False):
        if not self.en_linea:
            return False
        self.cliente.publish(f"{self.base}/{clave}", json.dumps(datos), qos=qos, retain=retener)
        return True

    # ------------------------------------------------------------------ señal sintética
    def _senal(self, t):
        dx = 0.0
        for tipo, ini, fin, amp in self.acciones:
            if not ini <= t < fin:
                continue
            if tipo == "golpe":                                   # impulso amortiguado de 0,3 s
                dt = t - ini
                dx += amp * math.exp(-dt / 0.05) * math.sin(2 * math.pi * 12 * dt)
            else:                                                 # vibración sostenida de 3 Hz
                dx += amp * math.sin(2 * math.pi * 3 * t)
        ruido = lambda: random.uniform(-0.004, 0.004)
        return math.sqrt((dx + ruido()) ** 2 + (0.3 * dx + ruido()) ** 2 + ruido() ** 2)

    def provocar(self, tecla):
        t = self.muestras / FREC
        a = self.acciones
        if tecla == "p":
            a.append(("golpe", t, t + 0.3, 0.12))
        elif tecla == "g":
            a.append(("golpe", t, t + 0.3, 0.35))
        elif tecla == "d":
            a += [("golpe", t, t + 0.3, 0.60), ("golpe", t + 0.8, t + 1.1, 0.15)]
        elif tecla in "123":
            amp = {"1": 0.08, "2": 0.20, "3": 0.45}[tecla]
            a.append(("sostenida", t, t + 12, amp))
        elif tecla == "s":
            a += [("sostenida", t, t + 10, 0.08), ("sostenida", t + 10, t + 20, 0.20),
                  ("sostenida", t + 20, t + 30, 0.45)]
        elif tecla == "b":
            ev = self.gestor.confirmar(self._t_ms(), "boton")
            print("[boton] pulsado" + ("" if ev else " (no había alarma activa)"))
            self._emitir(ev)
        elif tecla == "w":
            self.alternar_wifi()
        elif tecla == "h":
            print(AYUDA)
        elif tecla == "q":
            self.parar.set()
        elif tecla:
            print("tecla desconocida; escriba h para ver la ayuda")
        self.acciones = [x for x in self.acciones if x[2] > t - 1]

    # ------------------------------------------------------------------ eventos y estado
    def _t_ms(self):
        return int(self.muestras * 1000 / FREC)

    def _emitir(self, eventos):
        for e in eventos:
            e.update(dispositivo=self.disp, sesion=self.sesion, ts=tiempo.iso_panama(tiempo.ahora()))
            print(f"[EVENTO] {e['tipo']:<12} {e['nivel']:<9} pico={e['pico_max_g']:.3f} g "
                  f"dur={e['duracion_s']} s sonora={e['sonora']}")
            if not self.publicar("eventos", e, qos=1):
                self.pendientes.append(e)             # como el archivo pendientes.jsonl del equipo

    def _publicar_estado(self):
        self.publicar("estado", {
            "dispositivo": self.disp, "online": True, "uptime_s": self.muestras // FREC,
            "mem_libre": random.randint(95000, 99000), "rssi_dbm": -60 + random.randint(-3, 3),
            "errores_sensor": 0, "pendientes": 0, "parametros": self.gestor.parametros()},
            qos=1, retener=True)

    def alternar_wifi(self):
        if self.en_linea:
            # Simula la última voluntad que el broker publicaría al perder al equipo.
            self.cliente.publish(self.base + "/estado", '{"online": false}', qos=1, retain=True).wait_for_publish(2)
            self.cliente.disconnect()
            self.cliente.loop_stop()
            self.en_linea = False
            print("[red] Wi-Fi cortado: los eventos se guardan en la cola")
        else:
            print("[red] Wi-Fi restablecido")
            self.conectar()
            for _ in range(50):
                if self.en_linea:
                    break
                time.sleep(0.1)
            n = len(self.pendientes)
            for e in self.pendientes:
                self.publicar("eventos", e, qos=1)
            self.pendientes.clear()
            self.publicar("estado", {
                "dispositivo": self.disp, "online": True, "uptime_s": self.muestras // FREC,
                "mem_libre": random.randint(95000, 99000), "rssi_dbm": -60, "errores_sensor": 0,
                "pendientes": n, "parametros": self.gestor.parametros()}, qos=1, retener=True)
            if n:
                print(f"[red] enviados {n} mensajes pendientes")

    # ------------------------------------------------------------------ comandos del dashboard
    def _atender_comando(self, bruto):
        try:
            d = json.loads(bruto)
            cmd = d.get("cmd")
        except (ValueError, AttributeError):
            print("[cmd] no es JSON válido:", bruto)
            return
        if cmd == "config":
            self.gestor.configurar(d)
        elif cmd == "modo":
            self.gestor.configurar({"modo": d.get("valor")})
        elif cmd in ("armar", "desarmar"):
            self.gestor.configurar({"armado": cmd == "armar"})
        elif cmd == "calibrar":
            self.calibrando_hasta = time.monotonic() + 2
            self.ventana.datos = []
            print("[cmd] calibrando 2 s (el equipo real mide el reposo)")
        elif cmd == "confirmar":
            self._emitir(self.gestor.confirmar(self._t_ms(), "dashboard"))
        else:
            print("[cmd] desconocido:", d)
            return
        print("[cmd] aplicado:", cmd, {k: v for k, v in d.items() if k not in ("cmd", "id")})
        self.publicar("cmd/ack", {"cmd": cmd, "ok": True, "id": d.get("id"),
                                  "parametros": self.gestor.parametros()}, qos=1)

    # ------------------------------------------------------------------ ciclo principal
    def _muestra(self):
        self.muestras += 1
        self.ventana.agregar(self._senal(self.muestras / FREC))
        paso = int(FREC * cfg_fw.PASO_S)
        if self.muestras % paso or not self.ventana.llena() or time.monotonic() < self.calibrando_hasta:
            return
        pico, rms = self.ventana.pico(), self.ventana.rms()
        estado_previo = self.gestor.estado
        self._emitir(self.gestor.actualizar(self._t_ms(), pico, rms))
        if self.gestor.estado != estado_previo:
            print(f"[ESTADO] {estado_previo} -> {self.gestor.estado}")
        if self.muestras % FREC == 0:       # una lectura por segundo
            self.publicar("lecturas", {
                "dispositivo": self.disp, "ts": tiempo.iso_panama(tiempo.ahora()), "t_ms": self._t_ms(),
                "pico_g": round(pico, 4), "rms_g": round(rms, 4),
                "estado": self.gestor.estado, "modo": self.gestor.modo})

    def _leer_teclado(self, auto):
        for linea in sys.stdin:
            self.teclas.put(linea.strip().lower()[:1])
        if not auto:                       # sin teclado (EOF) la secuencia automática sigue sola
            self.teclas.put("q")

    def ejecutar(self, auto=False):
        self.conectar()
        threading.Thread(target=self._leer_teclado, args=(auto,), daemon=True).start()
        print(f"Simulador de {self.disp} (arranque {self.sesion}). Escriba h para ver las teclas.")
        agenda = list(SECUENCIA_AUTO) if auto else []
        t0 = time.monotonic()
        ult_estado = 0.0
        try:
            while not self.parar.is_set():
                ahora = time.monotonic()
                for _ in range(min(int((ahora - t0) * FREC) - self.muestras, 50)):
                    self._muestra()
                while agenda and ahora - t0 >= agenda[0][0]:
                    self.provocar(agenda.pop(0)[1])
                while not self.teclas.empty():
                    self.provocar(self.teclas.get())
                while not self.cola_cmd.empty():
                    self._atender_comando(self.cola_cmd.get())
                if self.en_linea and ahora - ult_estado >= PERIODO_ESTADO_S:
                    ult_estado = ahora
                    self._publicar_estado()
                time.sleep(0.005)
        finally:
            if self.en_linea:
                self.cliente.publish(self.base + "/estado", '{"online": false}', qos=1, retain=True).wait_for_publish(2)
            self.cliente.disconnect()
            self.cliente.loop_stop()
            print("Simulador detenido.")


def main():
    p = argparse.ArgumentParser(description="Simulador del sismógrafo ESP32")
    p.add_argument("--auto", action="store_true", help="ejecuta una secuencia de demostración")
    a = p.parse_args()
    try:
        Simulador().ejecutar(auto=a.auto)
    except KeyboardInterrupt:
        pass
    except config.ConfigError as e:
        print("ERROR:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
