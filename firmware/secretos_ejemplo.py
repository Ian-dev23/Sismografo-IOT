# secretos_ejemplo.py - Plantilla. Copiar como secretos.py y poner los datos reales.
# secretos.py NO se sube al repositorio (está en .gitignore). Aquí solo hay valores falsos.
# En Wokwi no hace falta: sin este archivo usa "Wokwi-GUEST" y el broker público de HiveMQ.

# Nombre ÚNICO del equipo; debe ser idéntico al DISPOSITIVO_ID del .env del servidor y al usuario
# del equipo en el credentials.xml de HiveMQ.
DISPOSITIVO = "sismo-1gs132-CAMBIAR"

# Solo para el montaje real (red Wi-Fi de 2,4 GHz y broker HiveMQ CE de la PC servidor):
# WIFI_SSID = "NOMBRE_DE_LA_RED"
# WIFI_CLAVE = "CAMBIAR_ESTA_CLAVE"
# MQTT_BROKER = "192.168.0.10"      # IP de la PC servidor EN ESA RED (cambia al cambiar de red: ipconfig)
# MQTT_PUERTO = 8883
# MQTT_TLS = True
# MQTT_USUARIO = "sismo-1gs132-CAMBIAR"   # el mismo nombre que DISPOSITIVO (usuario del equipo en File RBAC)
# MQTT_CLAVE = "CAMBIAR_ESTA_CLAVE"       # la clave EN CLARO del equipo, nunca el hash
