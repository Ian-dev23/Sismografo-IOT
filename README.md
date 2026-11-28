# Sismometro-IOT
Guía de descarga, instalación y uso · Sismógrafo con alerta
Proyecto N°2 de Python para IoT (UTP, grupo 1GS132). Esta guía explica, paso a paso, cómo descargar el proyecto, ponerlo a funcionar en una PC con Windows (los comandos de Linux/macOS se indican aparte) y probarlo con Wokwi, con el simulador o con la placa real. Para usar el dashboard ya instalado, vea el manual de usuario.

1. Cómo encaja todo
ESP32 + MPU-6050 (o Wokwi / simulador)
        │  MQTT (JSON)
        ▼
   Broker MQTT  ──►  Servicio de ingesta (Python)  ──►  PostgreSQL (con RLS)
                                                              ▲
                                  Dashboard Flask (navegador) ┘
Carpeta	Qué contiene
firmware/	Código MicroPython del ESP32 (sirve para Wokwi y para la placa real).
servidor/	Base de datos (db/), servicio de ingesta (ingesta/), simulador (simulador/) y pruebas (tests/).
dashboard/	Aplicación web Flask: monitor, historial, ranking, control, equipo.
docs/	Manual de usuario y esta guía.
.env.ejemplo	Plantilla de configuración (valores falsos).
2. Qué necesita
Programa	Versión	Para qué
Python	3.11 o superior (probado con 3.13)	Servidor, ingesta y dashboard. Al instalar en Windows marque Add Python to PATH.
PostgreSQL	16 (probado)	Base de datos. Instalador oficial: https://www.postgresql.org/download/windows/. Anote la clave que le ponga al usuario postgres.
Git	cualquiera reciente	Descargar y actualizar el proyecto (opcional si descarga el ZIP).
Navegador	Chrome o Edge actual	Ver el dashboard y recibir notificaciones y sonido de alarma.
Cuenta en https://wokwi.com	gratuita	Simular el ESP32 sin la placa.
También necesita acceso a internet (la primera vez, para instalar paquetes de Python y, en Wokwi, para el broker público).

3. Descargar el proyecto
Opción A: con Git (recomendada, permite actualizar con un comando).

git clone https://github.com/Ian-dev23/Sismometro-IOT.git
cd Sismometro-IOT
Opción B: ZIP. En GitHub pulse Code ▸ Download ZIP, extraiga la carpeta y ábrala en la terminal. Con esta opción no hay carpeta .git, así que para actualizar tendrá que volver a descargar el ZIP.

Todos los comandos siguientes se ejecutan desde la carpeta raíz del proyecto (la que contiene README.md).

4. Preparar Python
Cree un entorno virtual e instale las dependencias (solo la primera vez).

Windows (CMD o PowerShell):

python -m venv venv
venv\Scripts\activate
pip install -r servidor/requirements.txt
Linux / macOS:

python3 -m venv venv
source venv/bin/activate
pip install -r servidor/requirements.txt
Cada vez que abra una terminal nueva para el proyecto, vuelva a activar el entorno (venv\Scripts\activate). Si no lo hace aparece el error ModuleNotFoundError.

5. Configurar el archivo .env
Copie la plantilla:

copy .env.ejemplo .env
(en Linux/macOS: cp .env.ejemplo .env).

Abra .env con el Bloc de notas y cambie todos los valores CAMBIAR_ESTA_CLAVE:

Las cinco CLAVE_PG_*: cada una debe ser distinta y de 12 caracteres o más.
FLASK_CLAVE_SECRETA: al menos 24 caracteres al azar.
Para generar claves al azar, ejecute este comando una vez por cada clave y copie el resultado:

python -c "import secrets; print(secrets.token_urlsafe(24))"
DISPOSITIVO_ID es el nombre único del equipo (por ejemplo sismo-1gs132-56258d). Debe ser idéntico al DISPOSITIVO de firmware/config.py (o al de Wokwi). Si no coinciden, el dashboard conecta pero no muestra datos y la pantalla Control avisa que no hay configuración.

Elija el broker (véase la sección 7):

Pruebas con Wokwi y broker público de HiveMQ (sin contraseña, solo para pruebas):

MQTT_HOST=broker.hivemq.com
MQTT_PUERTO=1883
MQTT_TLS=0
MQTT_USUARIO=
MQTT_CLAVE=
Montaje final con HiveMQ CE local: deje MQTT_PUERTO=8883, MQTT_TLS=1 y el usuario y clave que cree en File RBAC.

El archivo .env nunca se sube a GitHub (está en .gitignore). No pegue sus claves reales en chats, documentos ni capturas.

6. Crear la base de datos
Asegúrese de que el servicio de PostgreSQL esté iniciado.

Instale roles, tablas, permisos y seguridad por filas (RLS):

python -m servidor.db.instalar
Pide por teclado la clave del usuario postgres (no se guarda). Las claves de los cinco roles de la aplicación salen de su .env. Se puede repetir sin problema.

Cree el usuario con el que entrará al dashboard (la clave se pide por teclado, mínimo 10 caracteres):

python -m servidor.db.crear_usuario admin
Solo existe un tipo de usuario: el administrador.

(Opcional) Compruebe que la base rechaza lo que cada rol no debe hacer:

python -m servidor.db.probar_rls
7. El broker MQTT
El broker es el "buzón" por donde viajan los mensajes del equipo al servidor. Hay dos formas:

Uso	Broker	Notas
Pruebas con Wokwi	broker.hivemq.com, puerto 1883, sin TLS	Público y sin contraseña: cualquiera que conozca sus tópicos podría ver o enviar mensajes. Por eso el nombre del equipo debe ser único. Úselo solo para pruebas.
Montaje final	HiveMQ CE instalado en la PC servidor, puerto 8883 con TLS y usuarios (File RBAC)	Requiere instalar y configurar HiveMQ CE. El servidor y el firmware ya están preparados para usar TLS y usuario y clave, pero esta configuración todavía no se ha probado.
Los mensajes viajan por los tópicos utp/sismografo/<DISPOSITIVO_ID>/... (lecturas, eventos, estado, cmd, cmd/ack).

8. Poner en marcha el servidor
Abra dos terminales en la raíz del proyecto, con el entorno virtual activo en cada una, y déjelas abiertas.

Terminal 1: servicio de ingesta (recibe del broker y guarda en PostgreSQL):

python -m servidor.ingesta.servicio
Terminal 2: dashboard:

python -m dashboard
Abra http://localhost:5000, entre con el usuario creado en el paso 6 y pulse Ctrl + F5 la primera vez. El chip de la barra superior debe decir EN LÍNEA cuando el equipo esté publicando.

Para verlo desde otra PC de la red, ponga DASHBOARD_HOST=0.0.0.0 en .env, reinicie el dashboard y abra http://IP-de-la-PC:5000. Se sirve por HTTP: dentro de una red local de práctica es aceptable, pero las claves viajan sin cifrar.

9. Probar sin el equipo: el simulador
Con la ingesta y el dashboard corriendo, abra una tercera terminal:

python -m servidor.simulador.dispositivo
Escriba una letra y Enter para provocar eventos:

Tecla	Efecto
p	Paso (0,12 g)
g	Golpe aislado (0,35 g): se informa como réplica
d	Golpe doble
1 / 2 / 3	Vibración leve / media / fuerte (12 s)
s	Vibración creciente leve → media → fuerte (30 s)
b	Botón físico de confirmar
w	Cortar o restablecer el Wi-Fi
h	Ayuda
q	Salir
Para una demostración automática: python -m servidor.simulador.dispositivo --auto.

El simulador usa el mismo DISPOSITIVO_ID y el mismo broker que el .env. No lo ejecute a la vez que Wokwi con el mismo nombre de equipo: los dos publicarían como si fueran el mismo equipo.

10. Probar con Wokwi (ESP32 simulado)
En https://wokwi.com cree un proyecto MicroPython on ESP32.

Reemplace diagram.json por el de firmware/diagram.json.

Cree un archivo por cada .py de la carpeta firmware/, con el mismo nombre: main.py, config.py, sensor.py, alarmas.py, indicadores.py, red.py, pruebas.py y ssd1306.py. En cada pestaña: Ctrl+A, Supr, pegar, y compruebe que el contenido corresponde al nombre de la pestaña. (No necesita secretos.py ni secretos_ejemplo.py en Wokwi.)

En config.py ponga en DISPOSITIVO el mismo valor que DISPOSITIVO_ID del .env.

Deje ESCENARIO = "wokwi": el equipo no genera temblores por sí solo; usted los provoca con los controles del MPU‑6050.

Antes de pulsar Play deje los controles del MPU‑6050 en X = 0, Y = 0, Z = 1. Wokwi conserva la posición de los controles entre reinicios y, si quedaron en otra, el equipo la toma como vibración.

Pulse Play. La consola debe mostrar algo como:

[inicio] equipo: sismo-1gs132-56258d | red: activada | broker: broker.hivemq.com 1883 sin TLS | escenario: wokwi
[calibracion] escenario wokwi: reposo fijo X=0 Y=0 Z=1 g ...
Cómo provocar eventos:

Mover un control y soltarlo en menos de 2 s = golpe corto → réplica.
Mantenerlo desplazado más de 2 s = temblor. Mientras lo mantenga sigue activo; al volver al reposo termina a los 3 s.
El nivel depende del desplazamiento respecto del reposo: unos 0,05 g leve (verde), 0,15 g medio (amarillo), 0,30 g fuerte (rojo).
La alarma (LED y buzzer) no se apaga sola: se apaga solo con el botón azul del circuito o con Confirmar alarma en el dashboard, aunque el temblor ya haya terminado.
11. Montaje con la placa real
Instale MicroPython en el ESP32 y cargue los archivos de firmware/ (por ejemplo con Thonny).
Copie firmware/secretos_ejemplo.py como secretos.py y complételo: nombre del equipo, red Wi‑Fi, IP de la PC servidor, puerto, TLS, usuario y clave del broker. secretos.py no se sube a Git.
En config.py cambie ESCENARIO a "manual" (sin señal sintética y con el filtro pasa‑altos normal: la vibración es real).
Si la consola dice no module named umqtt, el firmware intenta instalarlo con mip; si no puede, instálelo a mano.
La sincronización de hora por NTP y la conexión TLS no se han probado ni en Wokwi ni en la placa real. Sin hora real, los mensajes salen sin marca de tiempo y el servidor usa la hora de llegada.

12. Pruebas automáticas (opcional)
Pruebas que no necesitan base de datos ni broker:

python -m pytest servidor dashboard -q
Las pruebas contra la base de datos real borran los datos de la base indicada en .env, por eso están desactivadas por defecto. Para activarlas, use una base de pruebas, nunca la que tenga datos que quiera conservar:

set SISMO_PROBAR_BD=1
python -m pytest servidor dashboard -q
(en Linux/macOS: SISMO_PROBAR_BD=1 python -m pytest servidor dashboard -q).

13. Actualizar el proyecto
Con Git, cierre el dashboard y la ingesta (Ctrl+C en cada terminal) y ejecute:

git checkout main
git pull origin main
pip install -r servidor/requirements.txt
Vuelva a abrir la ingesta y el dashboard, y recargue el navegador con Ctrl + F5. Si el cambio toca firmware/, copie también los archivos modificados a Wokwi o a la placa.

14. Problemas frecuentes
Síntoma	Causa probable	Qué hacer
ModuleNotFoundError al arrancar	Entorno virtual sin activar	venv\Scripts\activate
Falta definir ... en el archivo .env	Quedó algún CAMBIAR_ESTA_CLAVE o falta una variable	Complete .env y reinicie
instalar dice que las claves deben ser distintas o de 12+ caracteres	Claves repetidas o cortas	Genere cinco claves distintas
El dashboard no abre o no conecta con la base	PostgreSQL apagado o clave del rol distinta de la que se instaló	Inicie PostgreSQL; si cambió una clave en .env, repita python -m servidor.db.instalar
Dashboard en SIN CONEXIÓN o SIN DATOS	El equipo no publica, el broker del .env no coincide con el del equipo o la ingesta no está corriendo	Revise la consola de Wokwi/equipo, la terminal de la ingesta y que MQTT_HOST, puerto y TLS coincidan
Entra pero no ve datos; Control avisa que no hay configuración	DISPOSITIVO_ID (.env) ≠ DISPOSITIVO (firmware)	Haga que sean idénticos y reinicie la ingesta y el equipo
Wokwi: can't import name Red	Se pegó el contenido de otro archivo en la pestaña red.py	Revise la primera línea de cada pestaña
Wokwi marca vibración desde el inicio	Controles del MPU‑6050 fuera de X=0, Y=0, Z=1 antes de Play	Colóquelos en reposo, detenga y pulse Play
No suena la alarma en el navegador	El navegador exige un clic previo en la página	Haga clic en cualquier parte del dashboard
Tras actualizar se ve la versión antigua	Caché del navegador	Ctrl + F5
Error de git con credential-manager-core	Configuración antigua de Windows	git config --global credential.helper manager
15. Seguridad: qué no se sube a Git
Nunca suba al repositorio .env, secretos.py, bases de datos, copias de seguridad, registros (logs/), archivos de claves o certificados (*.pem, *.key, *.jks, *.p12), passwd ni credentials.xml. Todos están en .gitignore. Antes de cada commit revise con git status que no aparezca ninguno. Si alguna clave real se subió por error, cámbiela de inmediato: borrar el archivo después no la protege.

16. Limitaciones conocidas
Prototipo educativo con un solo dispositivo, en una PC local y solo para escritorio. No reemplaza a un sismógrafo profesional ni a las alertas oficiales.
El dashboard se sirve por HTTP (sin cifrado).
No probado aún: HiveMQ CE con TLS y File RBAC, NTP y TLS en el ESP32 real.
Si el broker es inalcanzable al arrancar, la conexión del ESP32 puede tardar en reintentarse.
