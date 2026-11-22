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
SILENCIO_S = 60.0           # comando "silenciar": buzzer apagado temporalmente

MODO_INICIAL = "normal"     # "normal" o "noche"
ARMADO_INICIAL = True

# ---------- Red (fase 3; en la simulación es opcional) ----------
USAR_RED = False            # True para probar Wi-Fi + MQTT en Wokwi
# Las credenciales viven en secretos.py (fuera del repositorio).
try:
    from secretos import WIFI_SSID, WIFI_CLAVE, MQTT_USUARIO, MQTT_CLAVE
except ImportError:
    WIFI_SSID, WIFI_CLAVE = "Wokwi-GUEST", ""   # red abierta del simulador
    MQTT_USUARIO = MQTT_CLAVE = None
# Montaje real: broker HiveMQ CE en la PC servidor (IP de la PC en la red local),
# puerto 8883 con TLS y usuario/clave de la extensión File RBAC.
# Simulación: Wokwi gratuito no llega a la PC local, así que la prueba de red
# usa el broker público de HiveMQ (solo para aprendizaje y pruebas).
MQTT_BROKER = "broker.hivemq.com"
MQTT_PUERTO = 8883          # 1883 si se quiere probar sin TLS
MQTT_TLS = True
TOPICO_BASE = "utp/sismografo/" + DISPOSITIVO
ARCHIVO_PENDIENTES = "pendientes.jsonl"
MAX_PENDIENTES = 200

# ---------- Escenario de prueba (solo simulación) ----------
# "manual"     : sin señal inyectada; se usan los deslizadores del MPU-6050
# "reposo"     : solo ruido pequeño
# "golpes"     : golpes y pasos aislados (no deben generar alarma)
# "sostenida"  : vibración sostenida que sube de leve a moderado y fuerte
# "noche"      : igual que "sostenida" pero con el modo noche activado
# "sin_atender": vibración fuerte larga sin confirmar (escalamiento)
# "secuencia"  : reposo -> golpes -> sostenida (para la presentación)
ESCENARIO = "secuencia"
