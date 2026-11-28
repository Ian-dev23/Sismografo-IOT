# config.py - Parámetros del sismógrafo (valores iniciales de diseño).
# Todos los umbrales se podrán cambiar en tiempo de ejecución por MQTT
# (tópico .../cmd). Los valores son de partida y se ajustarán en la
# fase 2 con el sensor real.

DISPOSITIVO = "sismo-esp32-01"

# ---------- Pines (ESP32 DevKit V1) ----------
PIN_SDA = 21        # I2C compartido: MPU-6050 (0x68) y OLED SSD1306 (0x3C)
PIN_SCL = 22
PIN_LED_VERDE = 25
PIN_LED_AMARILLO = 26
PIN_LED_ROJO = 27
PIN_BUZZER = 18     # PWM
PIN_BOTON = 33      # entrada con pull-up interno, activo en bajo

# ---------- Muestreo y ventanas ----------
FREC_MUESTREO_HZ = 50       # 50 Hz -> una muestra cada 20 ms
VENTANA_S = 1.0             # ventana de análisis de 1 s (50 muestras)
PASO_S = 0.5                # se evalúa cada 0,5 s (ventanas solapadas al 50 %)
ALFA_PASA_ALTOS = 0.05      # media móvil exponencial que estima la gravedad
MUESTRAS_CALIBRACION = 100  # 2 s en reposo al encender o por comando

# ---------- Umbrales de intensidad (pico de la ventana, en g) ----------
UMBRAL_LEVE = 0.05
UMBRAL_MODERADO = 0.15
UMBRAL_FUERTE = 0.30
HISTERESIS = 0.80           # para seguir "activo" basta 80 % del umbral leve

# ---------- Tiempos de la lógica de alarmas (segundos) ----------
DURACION_MIN_S = 2.0        # vibración sostenida antes de declarar evento
FIN_EVENTO_S = 3.0          # tiempo bajo el umbral de salida para cerrar el evento
ENFRIAMIENTO_S = 10.0       # pausa entre alarmas consecutivas
ESCALAMIENTO_S = 20.0       # si nadie confirma en este tiempo, se escala

MODO_INICIAL = "normal"     # "normal" o "noche"
ARMADO_INICIAL = True

# ---------- Red ----------
USAR_RED = True             # False para simular sin Wi-Fi ni MQTT
# Los datos privados viven en secretos.py (fuera del repositorio; plantilla: secretos_ejemplo.py).
# En Wokwi, si no existe secretos.py, se usan la red abierta "Wokwi-GUEST" y el broker público.
try:
    import secretos as _s
except ImportError:
    _s = None


def _dato(nombre, defecto):
    return getattr(_s, nombre, defecto) if _s is not None else defecto


WIFI_SSID = _dato("WIFI_SSID", "Wokwi-GUEST")      # red abierta del simulador
WIFI_CLAVE = _dato("WIFI_CLAVE", "")
MQTT_USUARIO = _dato("MQTT_USUARIO", None)
MQTT_CLAVE = _dato("MQTT_CLAVE", None)
# DEBE ser idéntico al DISPOSITIVO_ID del .env del servidor: así se enlazan equipo y servidor.
DISPOSITIVO = _dato("DISPOSITIVO", DISPOSITIVO)
# Pruebas con Wokwi: broker público de HiveMQ (solo para aprendizaje; cualquiera puede leer los
# mensajes, por eso el nombre del equipo debe ser único). Montaje real: el broker HiveMQ CE de la
# PC servidor (IP de la PC), puerto 8883, TLS y usuario/clave de File RBAC; se ponen en secretos.py.
MQTT_BROKER = _dato("MQTT_BROKER", "broker.hivemq.com")
MQTT_PUERTO = _dato("MQTT_PUERTO", 1883)
MQTT_TLS = _dato("MQTT_TLS", False)
ZONA_HORARIA_S = -5 * 3600  # Panamá: UTC-5 todo el año
TOPICO_BASE = "utp/sismografo/" + DISPOSITIVO
ARCHIVO_PENDIENTES = "pendientes.jsonl"
MAX_PENDIENTES = 200

# ---------- Escenario de prueba ----------
# "wokwi"      : (valor por defecto) sin señal inyectada; tú mueves los controles del MPU-6050 en Wokwi. La línea
#                base se calibra al arrancar y queda FIJA: un valor que mantienes cuenta mientras lo mantengas.
# "manual"     : sin señal inyectada y con el filtro pasa-altos normal (para el MONTAJE REAL con vibración real)
# "reposo"     : solo ruido pequeño
# "golpes"     : golpes y pasos aislados (no deben generar alarma)
# "sostenida"  : vibración sostenida que sube de leve a moderado y fuerte
# "noche"      : igual que "sostenida" pero con el modo noche activado
# "sin_atender": vibración fuerte larga sin confirmar (escalamiento)
# "secuencia"  : reposo -> golpes -> sostenida (demostración automática)
ESCENARIO = "wokwi"
