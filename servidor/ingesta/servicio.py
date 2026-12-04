"""Servicio de ingesta: broker MQTT (HiveMQ CE) -> PostgreSQL, y comandos del dashboard -> broker.

Uso (desde la raíz del repositorio):
    python -m servidor.ingesta.servicio

Hace dos cosas a la vez:
  1. Se suscribe a lecturas, eventos, estado y cmd/ack del equipo, valida cada mensaje y lo guarda.
  2. Cada medio segundo busca comandos nuevos que el administrador pidió desde el dashboard
     (tabla comandos) y los publica en .../cmd con QoS 1.

Un mensaje inválido o un error de base de datos se registra y se sigue: el servicio no se detiene.
"""
import logging
import signal
import ssl
import threading
import time
from datetime import timedelta

import paho.mqtt.client as mqtt
import psycopg

from servidor.comun import config, tiempo
from servidor.ingesta import mensajes, repositorio

log = logging.getLogger("ingesta")

INTERVALO_COMANDOS_S = 0.5
MARGEN_RELOJ_S = 15                 # holgura entre el reloj del equipo y el del servidor
ESTADO_MIN_ENTRE_FILAS_S = 60     # el equipo publica cada 10 s; se guarda una fila por minuto o al cambiar


class Ingesta:
    def __init__(self, dsn_ingesta, base=None):
        self.dsn = dsn_ingesta
        self.base = base or config.TOPICO_BASE
        self.disp = self.base.rsplit("/", 1)[-1]
        self._con_msg = None          # conexión usada por el hilo de paho
        self._con_cmd = None          # conexión usada por el bucle de comandos
        self._ultimo_estado = {}      # disp -> (online, instante monotónico)
        self.cliente = None
        self.detener = threading.Event()

    # ------------------------------------------------------------------ base de datos
    def _conexion(self, atributo):
        con = getattr(self, atributo)
        if con is None or con.closed or con.broken:
            con = psycopg.connect(self.dsn)
            setattr(self, atributo, con)
        return con

    # ------------------------------------------------------------------ mensajes entrantes
    def procesar(self, topico, datos, retenido=False):
        """Procesa un mensaje. Devuelve True si se guardó algo. No lanza excepciones de datos."""
        clase = mensajes.separar_topico(topico, self.base)
        if clase is None:
            return False
        ahora = tiempo.ahora()
        try:
            d = mensajes.cargar_json(datos)
            con = self._conexion("_con_msg")
            try:
                guardado = self._aplicar(con, clase, d, ahora, retenido)
                con.commit()
                return guardado
            except Exception:
                con.rollback()
                raise
        except ValueError as e:
            log.warning("mensaje descartado en %s: %s", topico, e)
        except psycopg.Error as e:
            log.error("error de base de datos al guardar %s: %s", topico, e)
            self._con_msg = None       # se vuelve a abrir en el próximo mensaje
        return False

    def _aplicar(self, con, clase, d, ahora, retenido):
        if clase == "lecturas":
            repositorio.guardar_lectura(con, self.disp, mensajes.normalizar_lectura(d, ahora))
            return True
        if clase == "estado":
            return self._aplicar_estado(con, mensajes.normalizar_estado(d, ahora), retenido)
        if clase == "eventos":
            return repositorio.guardar_evento(con, self.disp, mensajes.normalizar_evento(d, ahora))
        if clase == "cmd/ack":
            ack = mensajes.normalizar_ack(d)
            comando_id = repositorio.registrar_ack(con, self.disp, ack)
            if comando_id is None:
                log.warning("ack de %s sin comando pendiente que le corresponda", ack["cmd"])
            return comando_id is not None
        return False

    def _aplicar_estado(self, con, e, retenido):
        previo = self._ultimo_estado.get(self.disp)
        reinicio = bool(previo and e["uptime_s"] is not None and previo[2] is not None and e["uptime_s"] < previo[2])
        if retenido:
            # El broker entrega el último estado al conectarse; no trae hora, así que solo vale
            # si cambia lo que la base ya sabe (por ejemplo, la última voluntad "sin conexión").
            if repositorio.ultimo_online(con, self.disp) == e["online"]:
                return False
        elif (previo and previo[0] == e["online"] and time.monotonic() - previo[1] < ESTADO_MIN_ENTRE_FILAS_S
              and not reinicio):
            return False                 # un reinicio (el tiempo encendido bajó) se guarda siempre
        repositorio.guardar_estado(con, self.disp, e)
        self._ultimo_estado[self.disp] = (e["online"], time.monotonic(), e["uptime_s"])
        if e["online"] and e["uptime_s"] is not None and not retenido:
            # Lo que quedó abierto de antes del arranque ya no se va a cerrar solo (el equipo se reinició).
            # El estado retenido no sirve para esto: su hora es la de llegada, no la de cuando se publicó.
            arranque = e["ts"] - timedelta(seconds=e["uptime_s"] + MARGEN_RELOJ_S)
            cerrados = repositorio.cerrar_huerfanos(con, self.disp, arranque)
            if cerrados:
                log.info("eventos que quedaron abiertos antes del arranque del equipo, cerrados: %s", cerrados)
        return True

    # ------------------------------------------------------------------ comandos salientes
    def publicar_comandos(self):
        """Publica los comandos pendientes. Devuelve cuántos publicó."""
        if self.cliente is None or not self.cliente.is_connected():
            return 0
        enviados = 0
        try:
            con = self._conexion("_con_cmd")
            for comando_id, cmd, payload in repositorio.comandos_por_publicar(con, self.disp):
                texto = mensajes.armar_comando(comando_id, cmd, payload)
                info = self.cliente.publish(self.base + "/cmd", texto, qos=1)
                if info.rc != mqtt.MQTT_ERR_SUCCESS:
                    log.warning("no se pudo publicar el comando %s (rc=%s)", comando_id, info.rc)
                    break
                repositorio.marcar_publicado(con, comando_id)
                enviados += 1
                log.info("comando %s (%s) publicado", comando_id, cmd)
            con.commit()
        except psycopg.Error as e:
            log.error("error de base de datos con los comandos: %s", e)
            self._con_cmd = None
        return enviados

    # ------------------------------------------------------------------ MQTT
    def _al_conectar(self, cliente, _u, _flags, codigo, _props):
        if codigo.is_failure:
            log.error("el broker rechazó la conexión: %s", codigo)
            return
        log.info("conectado al broker %s:%s", config.MQTT_HOST, config.MQTT_PUERTO)
        cliente.subscribe([(self.base + "/lecturas", 0), (self.base + "/eventos", 1),
                           (self.base + "/estado", 1), (self.base + "/cmd/ack", 1)])

    def _al_fallar(self, _c, _u):
        # Se llama en cada intento fallido; se avisa como máximo cada 15 s para no llenar la consola.
        ahora = time.monotonic()
        if ahora - getattr(self, "_ultimo_aviso", 0) >= 15:
            self._ultimo_aviso = ahora
            log.warning("no se pudo conectar con el broker %s:%s (red, firewall o puerto bloqueado); reintentando…",
                        config.MQTT_HOST, config.MQTT_PUERTO)

    def _al_desconectar(self, _c, _u, _flags, codigo, _props):
        log.warning("desconectado del broker (%s); se reintentará solo", codigo)

    def _al_mensaje(self, _c, _u, msg):
        self.procesar(msg.topic, msg.payload, retenido=bool(msg.retain))

    def crear_cliente(self):
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"sismo-ingesta-{self.disp}",
                        protocol=mqtt.MQTTv311, clean_session=False)   # sesión persistente: no se pierden eventos QoS 1
        if config.MQTT_USUARIO:
            c.username_pw_set(config.MQTT_USUARIO, config.MQTT_CLAVE)
        if config.MQTT_TLS:
            c.tls_set(ca_certs=config.MQTT_CA or None, cert_reqs=ssl.CERT_REQUIRED)
        c.reconnect_delay_set(min_delay=1, max_delay=30)
        c.on_connect, c.on_disconnect, c.on_message = self._al_conectar, self._al_desconectar, self._al_mensaje
        c.on_connect_fail = self._al_fallar
        self.cliente = c
        return c

    def ejecutar(self):
        c = self.crear_cliente()
        c.connect_async(config.MQTT_HOST, config.MQTT_PUERTO, keepalive=30)
        c.loop_start()
        log.info("ingesta iniciada para %s", self.disp)
        try:
            while not self.detener.wait(INTERVALO_COMANDOS_S):
                self.publicar_comandos()
        finally:
            c.loop_stop()
            c.disconnect()
            for con in (self._con_msg, self._con_cmd):
                if con is not None and not con.closed:
                    con.close()
            log.info("ingesta detenida")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        servicio = Ingesta(config.dsn("ingesta"))
    except config.ConfigError as e:
        log.error("%s", e)
        return 1
    for senal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(senal, lambda *_: servicio.detener.set())
    servicio.ejecutar()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
