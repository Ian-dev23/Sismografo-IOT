# Sismometro-IOT
Sismógrafo con alerta: sistema IoT con ESP32, MicroPython y MPU-6050 que detecta vibraciones sostenidas, gestiona alarmas por severidad y las muestra en un dashboard web.


Proyecto N°2 de Python para IoT (UTP, grupo 1GS132). Un ESP32 mide la aceleración con un MPU-6050, calcula pico y RMS por ventanas y clasifica los eventos en leve, moderado o fuerte. Publica los datos por MQTT en JSON a un servidor local con PostgreSQL y un dashboard Flask con gráfica en vivo, historial, ranking de eventos por intensidad (g), alarma sonora y exportación a CSV. Es un prototipo educativo y no reemplaza a un sismógrafo profesional ni a las alertas oficiales.

Carpetas (una línea cada una):

firmware/: código MicroPython del ESP32 (sensor, alarmas, red, main).
simulacion/: proyecto Wokwi y capturas de los escenarios de prueba.
servidor/: backend Flask, suscriptor MQTT y esquema de PostgreSQL con RLS.
dashboard/: pantallas web (en vivo, historial, ranking, control).
