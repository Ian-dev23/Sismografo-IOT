# red.py - Wi-Fi, MQTT y almacenamiento temporal sin conexión.
# En la simulación es opcional (config.USAR_RED). Nunca bloquea el
# ciclo de monitoreo: cada intento fallido se registra y se reintenta.
import gc
import json
import time

# Se importan por separado: si falta umqtt, el Wi-Fi debe seguir funcionando para poder instalarlo con mip.
try:
    import network
except ImportError:                    # firmware sin Wi-Fi: se trabaja sin red
    network = None
try:
    from umqtt.simple import MQTTClient
except ImportError:                    # sin umqtt: se intenta instalar con mip cuando haya Wi-Fi
    MQTTClient = None


def _es_ip(texto):
    """True si el texto es una dirección IPv4 (por ejemplo 192.168.0.10) y no un nombre."""
    partes = str(texto).split(".")
    return len(partes) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in partes)


class Red:
    def __init__(self, cfg, al_recibir_comando):
        self.cfg = cfg
        self.callback = al_recibir_comando
        self.cliente = None
        self.wifi = None
        self.t_reintento = 0
        self.mqtt_ok = False
        self._reenviados = 0          # mensajes guardados sin conexión que se enviaron al reconectar
        self._intento_mip = False
        self._ultimo_diag = -100000
        base = cfg.TOPICO_BASE
        self.top = {
            "lecturas": base + "/lecturas",
            "eventos": base + "/eventos",
            "estado": base + "/estado",
            "cmd": base + "/cmd",
            "ack": base + "/cmd/ack",
        }
        if network is not None and cfg.USAR_RED:
            self.wifi = network.WLAN(network.STA_IF)
            self.wifi.active(True)
            self.wifi.connect(cfg.WIFI_SSID, cfg.WIFI_CLAVE)

    def _asegurar_umqtt(self):
        """Si la imagen de MicroPython no trae umqtt.simple, intenta instalarlo con mip (necesita internet)."""
        global MQTTClient
        if MQTTClient is not None:
            return True
        if self._intento_mip:
            return False
        self._intento_mip = True
        try:
            import mip
            print("[red] falta umqtt.simple: instalando con mip...")
            mip.install("umqtt.simple")
            from umqtt.simple import MQTTClient as _cliente
            MQTTClient = _cliente
            print("[red] umqtt.simple instalado")
            return True
        except Exception as e:
            print("[red] umqtt.simple no disponible y no se pudo instalar:", e)
            return False

    def diagnostico(self):
        """Resumen del estado de la red para la consola (se imprime cada 10 s desde main.py)."""
        if not self.cfg.USAR_RED:
            return "USAR_RED = False en config.py: la red está desactivada (ponga True)"
        if self.wifi is None:
            return "sin módulo network: no hay Wi-Fi en este firmware"
        return "wifi=%s mqtt=%s broker=%s:%s tls=%s equipo=%s" % (
            "OK" if self.wifi_ok() else "SIN CONEXION", "OK" if self.mqtt_ok else "SIN CONEXION",
            self.cfg.MQTT_BROKER, self.cfg.MQTT_PUERTO, self.cfg.MQTT_TLS, self.cfg.DISPOSITIVO)

    def pendientes_enviados(self):
        """Cuántos mensajes pendientes se enviaron al reconectar (se informa una sola vez en el estado)."""
        n, self._reenviados = self._reenviados, 0
        return n

    def wifi_ok(self):
        return self.wifi is not None and self.wifi.isconnected()

    def rssi(self):
        try:
            return self.wifi.status("rssi") if self.wifi_ok() else None
        except Exception:
            return None

    def _al_mensaje(self, topico, msg):
        try:
            self.callback(json.loads(msg))
        except ValueError:
            print("[red] comando no es JSON valido:", msg)

    def mantener(self):
        """Reconexión automática a Wi-Fi y broker (llamar en el ciclo)."""
        if self.wifi is None:
            return
        if MQTTClient is None:
            if not self.wifi_ok() or not self._asegurar_umqtt():
                return
        ahora = time.ticks_ms()
        if self.mqtt_ok or time.ticks_diff(ahora, self.t_reintento) < 0:
            if self.mqtt_ok:
                try:
                    self.cliente.check_msg()
                except Exception as e:
                    print("[red] se perdio el broker:", e)
                    self.mqtt_ok = False
            return
        self.t_reintento = time.ticks_add(ahora, 5000)
        if not self.wifi_ok():
            print("[red] Wi-Fi sin conexion, reintentando")
            return
        try:
            tls = {}
            if self.cfg.MQTT_TLS:
                # ssl=True + ssl_params funciona con las versiones antiguas y nuevas de umqtt.simple.
                # Si el broker se da por IP NO se envía como nombre del servidor (SNI): no es válido según el
                # estándar y HiveMQ cierra la conexión (MBEDTLS_ERR_SSL_CONN_EOF). Con un nombre de verdad sí se envía.
                # Todavía no verifica el certificado del broker (pendiente: cargar hivemq.der como cadata).
                params = {} if _es_ip(self.cfg.MQTT_BROKER) else {"server_hostname": self.cfg.MQTT_BROKER}
                tls = {"ssl": True, "ssl_params": params}
            gc.collect()        # el cifrado TLS necesita un bloque grande de memoria libre: se libera todo lo posible antes
            c = MQTTClient(self.cfg.DISPOSITIVO, self.cfg.MQTT_BROKER, self.cfg.MQTT_PUERTO,
                           user=self.cfg.MQTT_USUARIO, password=self.cfg.MQTT_CLAVE,
                           keepalive=30, **tls)
            c.set_last_will(self.top["estado"], b'{"online": false}', retain=True, qos=1)
            c.set_callback(self._al_mensaje)
            gc.collect()
            # Con un límite de espera: sin él, una negociación TLS que no avanza deja al equipo congelado (sin
            # lecturas, semáforo ni botón). Las versiones recientes de umqtt.simple aceptan "timeout"; las antiguas no.
            try:
                c.connect(timeout=10)
            except TypeError:
                c.connect()
            c.subscribe(self.top["cmd"], qos=1)
            self.cliente = c
            self.mqtt_ok = True
            print("[red] conectado al broker", self.cfg.MQTT_BROKER)
            self._vaciar_pendientes()
        except Exception as e:
            print("[red] no se pudo conectar al broker:", e, "| memoria libre:", gc.mem_free())
            # Si el intento falla a medias, el socket queda abierto y con los reintentos se agotan los búferes de
            # red del equipo (ENOBUFS): se cierra siempre.
            try:
                c.sock.close()
            except Exception:
                pass
            gc.collect()

    def _limite_de_espera(self, segundos=2):
        """Evita que un publish QoS 1 espere el acuse del broker para siempre: tras 'segundos' lanza OSError y
        el equipo sigue (se marca el broker como perdido y se reconecta)."""
        try:
            self.cliente.sock.settimeout(segundos)
        except Exception:
            pass

    def publicar(self, clave, datos, retener=False, qos=0, guardar=False):
        texto = json.dumps(datos)
        if self.mqtt_ok:
            try:
                self._limite_de_espera()
                self.cliente.publish(self.top[clave], texto, retain=retener, qos=qos)
                return True
            except Exception as e:
                print("[red] error al publicar:", e)
                self.mqtt_ok = False
        if guardar:
            self._guardar_pendiente(clave, texto)
        return False

    def _guardar_pendiente(self, clave, texto):
        try:
            with open(self.cfg.ARCHIVO_PENDIENTES, "a") as f:
                f.write(clave + "\t" + texto + "\n")
        except OSError as e:
            print("[red] no se pudo guardar pendiente:", e)

    def _vaciar_pendientes(self):
        try:
            with open(self.cfg.ARCHIVO_PENDIENTES) as f:
                lineas = f.readlines()[-self.cfg.MAX_PENDIENTES:]
        except OSError:
            return
        for linea in lineas:
            clave, texto = linea.rstrip("\n").split("\t", 1)
            self.cliente.publish(self.top[clave], texto, qos=1)
        import os
        os.remove(self.cfg.ARCHIVO_PENDIENTES)
        self._reenviados = len(lineas)
        print("[red] enviados", len(lineas), "mensajes pendientes")
