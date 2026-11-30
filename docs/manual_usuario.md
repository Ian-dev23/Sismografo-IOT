# Manual de uso del dashboard · Sismógrafo con alerta

Grupo 1GS132 · Python para IoT · Universidad Tecnológica de Panamá

> **Prototipo educativo.** No reemplaza a un sismógrafo profesional ni a las alertas oficiales. Ante un sismo
> real, siga los protocolos oficiales y la información de **SINAPROC** y del **Instituto de Geociencias de la
> Universidad de Panamá**. Las cifras son la **intensidad medida por este equipo en g**; no son magnitud sísmica.

Las imágenes marcadas como *[Captura pendiente]* las agrega el grupo después de las pruebas con el circuito real.

## 1. Qué hace el sistema
Un ESP32 con un acelerómetro MPU‑6050 mide la vibración, decide en el propio equipo si hay un **temblor** y de qué
nivel (**leve, medio o fuerte**), avisa con LEDs, buzzer y pantalla OLED, y envía los datos por Wi‑Fi a la PC servidor.
El dashboard muestra esos datos en tiempo real, guarda el historial y permite controlar el equipo a distancia.

- **Temblor:** una vibración sostenida que supera el umbral durante la duración mínima (valores iniciales: umbral
  leve 0,05 g, medio 0,15 g, fuerte 0,30 g; duración mínima 2 s). Colores: **leve = verde, medio = amarillo, fuerte = rojo**
  (el reposo se muestra en azul).
- **Réplica:** un golpe corto o pequeño que **no** cumple esos parámetros (por ejemplo un portazo o un paso). No activa alarma,
  pero se registra y se avisa en el dashboard.

## 2. Entrar al dashboard
1. Abra el navegador en la PC servidor: **http://localhost:5000** (otra PC de la red: `http://IP-de-la-PC:5000`, si el
   servidor se configuró con `DASHBOARD_HOST=0.0.0.0`).
2. Escriba usuario y clave. Si se equivoca, el mensaje es siempre "Usuario o clave incorrectos". Tras 5 intentos fallidos
   seguidos hay que esperar unos minutos.
3. Solo existe un tipo de usuario: el **administrador** (ve y controla todo).

*[Captura pendiente: pantalla de ingreso]*

## 3. La barra superior (siempre visible)
- **Estado del equipo:** `EN LÍNEA` (verde) con el nombre del equipo, la señal Wi‑Fi (RSSI) y "actualizado hace X s";
  `SIN CONEXIÓN desde hh:mm` cuando el equipo avisó que se desconectó; `SIN DATOS` si dejaron de llegar lecturas.
- **Modo:** NORMAL o NOCHE, y ARMADO o DESARMADO.
- **Campana:** abre el panel de notificaciones (el número rojo son las no leídas).
- **Banner de alarma:** aparece debajo del menú cuando hay una alarma (ver sección 4).

## 4. Alarmas: cómo funcionan
- Una alarma sonora **no se apaga sola**. Si el temblor termina y nadie la confirmó, el banner y el sonido siguen
  hasta que se confirme.
- Se confirma de dos formas: con el botón **"Confirmar alarma"** del banner (o de la pantalla Control), o con el
  **botón físico** del equipo.
- Si nadie la atiende en 20 s, el banner pasa a **SIN ATENDER** (parpadea suave) y el equipo cambia su patrón de aviso.
- **Modo noche:** los temblores leves y medios se registran **en silencio** (banner gris, sin sonido); solo los
  fuertes suenan.
- Al confirmar se registra quién la confirmó (botón físico o usuario del panel) y en cuántos segundos respondió.
- No existe silencio temporal: la única forma de apagar la alarma es confirmarla.

*[Captura pendiente: banner de alarma FUERTE]* · *[Captura pendiente: banner SIN ATENDER]*

## 5. Sonido en el navegador
No hay botones de sonido: la alarma suena sola mientras esté pendiente y se apaga al confirmarla.
Los navegadores bloquean el audio hasta que la persona interactúa con la página, así que:
1. En cada pantalla que abra, el sonido se activa con el **primer clic o tecla** (por ejemplo, al entrar o al
   cambiar de sección).
2. Si salta una alarma antes de ese primer clic, el banner dice *"Haga clic en cualquier parte de la página para
   activar el sonido de la alarma"*.
3. Para que suene sin ningún clic previo, en Chrome o Edge permita el sonido del sitio: icono del candado de la barra
   de direcciones → Configuración del sitio → Sonido → Permitir.
4. Cada nivel tiene su patrón: leve = pitido corto espaciado; medio = pitidos más seguidos; fuerte = tono continuo
   alternado; sin atender = más rápido.

Para la demostración, compruebe antes que el volumen de la PC está subido y haga un clic en la página al empezar.

## 6. Notificaciones de cada temblor y réplica
Cada vez que el equipo detecta algo llega un aviso en tiempo real:

| Aviso | Cuándo |
|---|---|
| **Temblor detectado · NIVEL** | Empieza un evento que cumple los parámetros |
| **El temblor sube a NIVEL** | El evento pasa a un nivel mayor |
| **Réplica detectada** | Golpe corto o pequeño que no llegó a temblor |
| **SIN ATENDER** | Nadie confirmó la alarma a tiempo |
| **Temblor terminado** y **Alarma confirmada** | Informativos |

- Aparecen como mensajes emergentes abajo a la derecha (los de nivel fuerte y SIN ATENDER quedan fijos hasta confirmar)
  y se acumulan en el **panel de la campana**.
- **Avisos de Windows:** en el panel, pulse "Activar avisos de Windows" y acepte el permiso del navegador. Desde entonces
  cada temblor y cada réplica también sale como aviso de Windows mientras la pestaña esté abierta. Si el navegador los
  bloqueó, se reactivan en la configuración de sitios (icono del candado de la barra de direcciones).

## 7. Pantallas
### Monitor (inicio)
Intensidad actual en g con una barra y las marcas de los umbrales; máximo del último evento; estado de la alarma y del modo;
**sismograma** de pico (azul) y RMS (verde punteado) con ventanas de 1, 5 y 30 minutos, franjas de color por nivel,
marcas **×** para las réplicas y huecos "Sin datos" cuando se pierde la conexión; y los últimos eventos.

*[Captura pendiente: monitor con un evento]*

### Historial
Lista de temblores con fecha y hora, nivel, pico, duración, modo, si sonó y quién confirmó. Filtros por fechas y nivel;
la casilla **"Incluir réplicas"** agrega los golpes cortos. Se pagina de 20 en 20. Cada fila abre el **detalle**.
- **Excel de eventos**, **CSV de eventos** y **CSV de lecturas** respetan los filtros activos. Las lecturas son una por
  segundo, por eso el rango máximo es de 31 días (y por eso van solo en CSV: pueden superar el límite de filas de Excel).
- **Excel (.xlsx)**: es la opción para revisar los datos. Se abre listo: columnas con el ancho justo, encabezado fijo con
  filtros, y fechas, horas y números con su formato.
- **CSV**: para importar en otros programas. Columnas separadas por `;`, decimales con punto, fecha (`2026-12-01`) y
  hora (`10:15:02`, hora de Panamá) en columnas separadas, y filas en orden cronológico. En Excel puede hacer falta
  ensanchar alguna columna para ver textos largos.
- Los archivos se llaman, por ejemplo, `sismografo_eventos_2026-12-01_a_2026-12-05.xlsx` (o `.csv`).
- Columnas de eventos: ID, Tipo (Temblor o Réplica), Nivel, Fecha, Hora inicio, Hora fin, Duración (s), Pico (g),
  RMS máx. (g), Modo, Alarma sonora, Sin atender, Confirmado por, Fecha confirmación, Hora confirmación,
  Respuesta (s), Equipo.
- Columnas de lecturas: Fecha, Hora, Pico (g), RMS (g), Estado, Modo, Equipo.

*[Captura pendiente: historial con filtros]* · *[Captura pendiente: CSV abierto en una hoja de cálculo]*

### Detalle de evento
Datos del evento, gráfica de las lecturas desde 15 s antes hasta 15 s después, y la **línea de tiempo** de mensajes
(inicio, cambios de nivel, confirmación o escalamiento, fin). Esa bitácora no se puede modificar ni borrar desde la
interfaz. Incluye los botones **Excel de este evento** y **CSV de este evento**, con las lecturas del intervalo.

### Ranking
Los 10 eventos de mayor **intensidad pico** del periodo (hoy, 7 días o todo), el conteo por nivel y el número de réplicas.
Solo usa los eventos que registró este equipo.

### Control
Cada comando muestra **"Enviado…"** hasta que el equipo responde y luego **"Aplicado ✔ hh:mm"**.
- **Umbrales y duración mínima:** deben cumplir leve < medio < fuerte; la duración va de 0,5 a 30 s.
- **Modo noche** y **Armado** (desarmado: el equipo mide y registra, pero no activa alarmas).
- **Calibrar reposo:** pide dejar el sensor quieto 2 s.
- **Confirmar alarma:** solo se habilita si hay una alarma pendiente.
- Si el equipo está sin conexión, los controles se deshabilitan: "Equipo sin conexión; el comando no se puede enviar".
- Al final aparece la lista de los últimos comandos con su estado.

### Equipo
Estado de conexión, última conexión, tiempo encendido, memoria libre, RSSI, errores del sensor, mensajes pendientes
recibidos, parámetros vigentes según el equipo e historial de conexiones. Se actualiza cada 5 s.

### Acerca de
Qué mide el equipo, qué no mide y las advertencias de seguridad.

## 8. Qué pasa si se corta el Wi‑Fi
1. El broker avisa y el dashboard muestra **SIN CONEXIÓN desde hh:mm**; la gráfica deja un hueco con "Sin datos" y los
   controles se deshabilitan. El equipo **sigue funcionando**: detecta y alarma por su cuenta.
2. Los eventos ocurridos sin conexión se guardan en el equipo.
3. Al volver el Wi‑Fi, el estado pasa a **EN LÍNEA**, los eventos guardados llegan al historial con su hora real y el
   panel de Equipo informa cuántos mensajes pendientes se recibieron.

## 9. Pruebas controladas
Haga las pruebas de vibración de forma controlada (sacudiendo una mesa o golpeando el piso), sin poner en riesgo a
personas ni equipos. Para ensayar sin el circuito, el repositorio incluye un **simulador del equipo**
(`python -m servidor.simulador.dispositivo`): en su ventana, `g` golpe aislado, `1`/`2`/`3` vibración leve/media/fuerte,
`b` botón físico, `w` cortar y restablecer el Wi‑Fi.

## 10. Limitaciones
- El MPU‑6050 es un sensor de bajo costo: detecta vibraciones cercanas y sismos sentidos; no mide magnitud ni epicentro.
- El dashboard usa **HTTP** dentro de una red local: las claves viajan sin cifrar. Úselo solo en la red del aula.
- La PC servidor concentra el broker, la base de datos y el dashboard: debe estar encendida y en la misma red que el ESP32.
- Hay un solo equipo y un solo usuario.
- Para las pruebas con Wokwi se usa un broker público sin contraseña: no es apto para el montaje final.
