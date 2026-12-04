# Auditoría de diseño del dashboard

**Issue:** #4 · **Rama:** `diseno/4-rediseno-dashboard` · **Estado:** lista para revisión

## 1. Alcance y método

**Pantallas revisadas en uso, a 1366×768:** Login, Monitor, Historial, Detalle de evento, Ranking, Control, Equipo y Acerca de.

**Estados probados:**

- **Con el simulador** (`python -m servidor.simulador.dispositivo`, secuencia `s`): sin datos, en línea, temblor que sube de LEVE a FUERTE, alarma FUERTE pendiente, alarma escalada (SIN ATENDER), alarma confirmada y avisos emergentes.
- **Previsualizados en el navegador:** las variantes del banner LEVE, MEDIO, SIN ATENDER, CONFIRMADA y "registrado en silencio" se pintaron con sus clases CSS reales sobre la página. Se ven igual que en uso, pero no salen de una alarma real.

**Archivos revisados:** `dashboard/static/css/estilo.css`, `dashboard/templates/*.html` y `dashboard/static/js/{grafica,monitor,estado,notificaciones,control}.js`.

**Herramientas:**

- Contraste calculado con la fórmula de WCAG 2.1.
- Daltonismo simulado con las matrices de Machado, Oliveira y Fernandes (2009), con severidad total.
- Navegación con teclado probada en el menú.

**Base de cada hallazgo.** Cada hallazgo indica en qué se apoya:

| Etiqueta | Qué es | Peso |
|---|---|---|
| **WCAG 2.1** | Norma de accesibilidad del W3C. | Norma, objetiva |
| **Nielsen #n** | Las 10 heurísticas de usabilidad de Jakob Nielsen. | Principio reconocido |
| **Gestalt / Leyes de UX** | Principios de percepción visual (proximidad, aislamiento, expectativa del usuario). | Principio reconocido |
| **ISA-101 / ISA-18.2** | Normas industriales para pantallas de supervisión y gestión de alarmas. Aquí son referencia, no obligación. | Buena práctica del dominio |
| **Opinión** | Criterio de diseño del auditor. Defendible, pero no respaldado por una norma. | Subjetivo |

**Severidad:** **Alta** = afecta la lectura o el manejo de una alarma · **Media** = confunde, oculta información o hace perder tiempo · **Baja** = pulido.

## 2. Resumen

**Lo que está bien y hay que conservar:**

- Todos los textos medidos superan el contraste 4,5:1.
- Cada nivel se comunica con color, ícono y texto.
- Los botones miden 44 px de alto.
- El foco del teclado se ve claramente: borde azul de 3 px.
- Respeta `prefers-reduced-motion`.
- A 1366×768 la gráfica entra completa en pantalla, incluso con el banner de alarma.
- El detalle del evento tiene una bitácora clara.

**Los problemas se agrupan en tres áreas:**

1. **Manejo de la alarma.** Con el daltonismo más común, LEVE y FUERTE se ven del mismo color. Los avisos tapan la gráfica, los íconos se contradicen y se puede desarmar el sistema con un clic.
2. **Semántica y jerarquía.** El azul significa siete cosas, una alarma confirmada grita más que muchas alarmas activas y todo tiene el mismo peso visual.
3. **Identidad.** La interfaz está armada con los patrones típicos de una plantilla generada por IA y no comunica que es un sistema de alerta sísmica.

## 3. Restricciones que el rediseño debe respetar

Estas reglas ya están en el código y son correctas. Hay que confirmarlas con Ian antes de cambiarlas.

1. **Semáforo de niveles:** LEVE verde, MEDIO amarillo, FUERTE rojo (`estilo.css:13-18`, comentario "Paleta aprobada"). Se pueden ajustar los tonos (ver A5) sin cambiar el semáforo.
2. **El color nunca va solo:** cada estado lleva ícono y texto (`estilo.css:2`). Base: WCAG 1.4.1.
3. **Uso en monitor o proyector,** mínimo 1366×768 (`estilo.css:1`).
4. **La alarma no se apaga sola:** solo se apaga al confirmarla. Base: ISA-18.2.
5. **Aviso de "prototipo educativo"** visible en la aplicación (`base.html:100-103`, `acerca.html`).

## 4. Hallazgos

### Alta

**A1. Los avisos emergentes tapan el "ahora" de la gráfica.** · Monitor · ✅ Verificado
- **Evidencia:** los *toasts* se fijan abajo a la derecha con 380 px de ancho (`estilo.css:138`), justo sobre el extremo derecho del sismograma. Visto en la prueba con la alarma FUERTE.
- **Base:** Nielsen #1 (visibilidad del estado del sistema). ISA-101: la información crítica de proceso no debe quedar tapada.

**A2. El aviso de un temblor FUERTE usa el ícono de "todo bien".** · Todas · ✅ Verificado
- **Evidencia:** "Temblor terminado" se muestra como tipo `INFO`, con ícono `check-circle` y borde azul (`notificaciones.js:14`), aunque el texto dice que la alarma FUERTE sigue pendiente.
- **Base:** Nielsen #4 (consistencia y estándares). Ley de Jakob: el usuario espera que un check signifique "resuelto", como en el resto de interfaces que conoce.

**A3. La misma alarma se anuncia en cuatro lugares a la vez.** · Monitor · ✅ Verificado
- **Evidencia:** banner rojo, tarjeta "Estado de la alarma", dos *toasts* y el contador de la campana. Ninguno es claramente el principal.
- **Base:** ISA-18.2 y EEMUA 191: evitar la saturación de alarmas. Nielsen #8 (diseño minimalista). Efecto Von Restorff: lo importante destaca solo si es único.

**A4. Se puede desarmar el sistema de alarma con un clic y sin confirmación.** · Control · ✅ Verificado
- **Evidencia:** "Armado" es una casilla pequeña, con el mismo aspecto que "Modo noche", y envía `desarmar` en cuanto cambia (`control.js:57,68`). En cambio, "Calibrar reposo", una acción menos peligrosa, sí pide confirmación con un diálogo (`control.js:71`).
- **Base:** Nielsen #5 (prevención de errores) y Nielsen #4 (consistencia).
- **Nota:** toca la lógica de la interfaz, no solo el estilo. Confirmar con Ian si entra en este issue.

**A5. Con el daltonismo más común, LEVE y FUERTE se ven del mismo color.** · Todas · ✅ Verificado por simulación
- **Evidencia:** simulando deuteranopía, el verde de LEVE `#15803D` se ve como `#756C42` y el rojo de FUERTE `#B91C1C` como `#776A12`: prácticamente el mismo marrón oliva. Con protanopía ocurre lo mismo (`#817437` contra `#524919`). Afecta a cerca del 8 % de los hombres.
- **Base:** WCAG 1.4.1 se **cumple**, porque hay ícono y texto. Pero de un vistazo, en un proyector, el color es la primera señal. ISA-101 recomienda que los estados críticos también se distingan por luminosidad.
- **Sugerencia:** mantener el semáforo, pero separar los niveles por luminosidad (por ejemplo, un verde claro frente a un rojo oscuro) o con forma o patrón.

### Media

**M1. El azul significa siete cosas distintas.** · Todas · ✅ Verificado
- **Evidencia:** `--primario #1D4ED8` se usa para el menú activo, el botón seleccionado, la línea de pico, el estado REPOSO, la alarma confirmada (`estilo.css:95`), los avisos informativos y las barras del ranking.
- **Base:** Nielsen #4. ISA-101: el color fuerte se reserva para estados anormales.

**M2. Una alarma confirmada llama más la atención que la pantalla normal, y usa el ícono de alarma.** · Todas · ✅ Verificado
- **Evidencia:** "CONFIRMADA · FUERTE" ocupa todo el ancho, en azul saturado y con el ícono de campana `bell-alert`, el mismo de la alarma FUERTE (`base.html:62`, `estilo.css:95`).
- **Base:** ISA-18.2: una alarma reconocida debe bajar de prominencia. Nielsen #4.

**M3. "SIN ATENDER" casi no se distingue de una alarma normal.** · Todas · ✅ Verificado
- **Evidencia:** la única diferencia visual es un marco blanco que parpadea (`estilo.css:97-98`). Con `prefers-reduced-motion`, el parpadeo se desactiva (`estilo.css:198`) y solo cambia el texto.
- **Base:** ISA-18.2: la escalada debe ser claramente distinta. Nielsen #1.

**M4. Jerarquía tipográfica plana.** · Todas · ✅ Verificado
- **Evidencia:** `h1` mide 1,6rem y `h2` 1,2rem sobre una base de 18 px (`estilo.css:31-38`). En la tarjeta "Intensidad actual" hay tres `h2` seguidos sin separación entre bloques (`monitor.html:11-21`).
- **Base:** principio de jerarquía visual. Ley de proximidad de la Gestalt: sin espacio entre bloques, se leen como una sola lista.

**M5. El número más grande de la pantalla no dice nada cuando no hay datos.** · Monitor · ✅ Verificado
- **Evidencia:** "— g" en 3,4rem (`.grande`). En reposo (0,006 g) la barra de intensidad casi no se ve, porque su escala llega a 0,5 g (`monitor.js:28,51`).
- **Base:** Nielsen #8 (relación señal/ruido) y Nielsen #1.

**M6. Abreviaturas inconsistentes en los umbrales.** · Monitor · ✅ Verificado
- **Evidencia:** la barra dice "lev · med · fue" (`monitor.js:29`), mientras la gráfica y las etiquetas dicen "leve · medio · fuerte".
- **Base:** Nielsen #4 y Nielsen #6 (reconocer antes que recordar).

**M7. Información duplicada y jerga técnica en la cabecera.** · Todas · ✅ Verificado
- **Evidencia:** "SIN DATOS" y "Modo NORMAL · ARMADO" aparecen en la cabecera y otra vez en la tarjeta de Monitor. "RSSI -60 dBm" aparece en la cabecera de todas las pantallas, aunque ya se muestra en Equipo.
- **Base:** Nielsen #8 (duplicación). Nielsen #2 (usar el lenguaje del usuario): "RSSI" es jerga.

**M8. Las franjas de evento en la gráfica casi no se ven.** · Monitor, Detalle · ✅ Verificado
- **Evidencia:** contraste del fondo de la franja contra el blanco: MEDIO 1,13:1, LEVE 1,17:1, FUERTE 1,33:1.
- **Base:** WCAG 1.4.11 (contraste de elementos gráficos, mínimo 3:1).
- **Matiz:** se puede discutir que las franjas son complementarias, porque la línea ya muestra el dato. Aun así, la franja amarilla es prácticamente invisible.

**M9. La franja del evento se pinta entera con el nivel final.** · Detalle · ✅ Verificado
- **Evidencia:** el evento #1 empezó LEVE, pasó a MEDIO y terminó FUERTE (según su bitácora), pero la gráfica pinta todo el intervalo de rosa FUERTE (`grafica.js:31` usa `e.nivel`).
- **Base:** Nielsen #2 (coincidencia con el mundo real): la gráfica cuenta una historia distinta a la bitácora.

**M10. Historial oculta que una alarma escaló.** · Historial · ✅ Verificado
- **Evidencia:** el evento #1 quedó SIN ATENDER (escaló a los 20 s), pero en el Historial solo dice "admin (panel web) · 108,5 s". La escalada solo aparece en el detalle. Además, "SIN CONFIRMAR" se muestra como texto plano (`historial.html:37`), sin ningún destaque.
- **Base:** Nielsen #1 y efecto Von Restorff.

**M11. La pantalla Equipo recarga la página entera cada 5 segundos.** · Equipo · ✅ Verificado
- **Evidencia:** `<meta http-equiv="refresh" content="5">` (`equipo.html:3`). Se confirmó en el navegador: la página se recarga y pierde su estado.
- **Base:** WCAG 2.2.1 y 3.2.5, técnica de fallo F41 (usar *meta refresh* para recargar la página).

**M12. Las barras del ranking son siempre azules.** · Ranking · ✅ Verificado
- **Evidencia:** la barra de "Comparación" de un evento FUERTE y las barras de "Eventos por nivel" usan el azul primario (`estilo.css:179`), no el color de su nivel.
- **Base:** Nielsen #4.

**M13. Un trofeo como ícono del ranking de temblores.** · Ranking · ✅ Verificado
- **Evidencia:** ícono `trophy` en el menú y en el título (`base.html:36`, `ranking.html:6`).
- **Base:** Nielsen #2: un trofeo connota logro o celebración, y aquí se ordenan sismos.
- **Opinión:** el tono también cuenta.

### Baja

**B1. El texto "Sin datos" de la gráfica se dibuja sobre la línea de umbral FUERTE.** · Monitor · ✅ Verificado
- **Evidencia:** se centra en `H/2` (`grafica.js:68`).
- **Base:** legibilidad (superposición de elementos).

**B2. Separador decimal inconsistente.** · Control · ✅ Verificado
- **Evidencia:** los campos muestran "0.05", mientras el texto de abajo y el resto de la interfaz usan coma: "0,050".
- **Base:** Nielsen #4.

**B3. Redacción del título de alarma.** · Todas · ✅ Verificado
- **Evidencia:** "ALARMA MEDIO" (`estado.js:72`). Suena a error de concordancia. Alternativas: "ALARMA · NIVEL MEDIO" o "ALARMA MEDIA".
- **Base:** Opinión (redacción).

**B4. El nombre de una clase CSS no coincide con su color.** · Acerca de, Control
- **Evidencia:** `.aviso-fuerte` pinta un borde ámbar, que es el color de MEDIO (`estilo.css:105`).
- **Base:** Nielsen #4 aplicado al código: invita a errores al rediseñar.

**B5. Mezcla de tipos de ícono.** · Control
- **Evidencia:** "Aplicado ✔" usa un carácter Unicode (`control.html:57`), mientras el resto de la interfaz usa Heroicons.
- **Base:** Nielsen #4.

**B6. Uso extendido de mayúsculas sostenidas.** · Todas · ✅ Verificado
- **Evidencia:** SIN DATOS, EN LÍNEA, SIN CONFIRMAR, SIN ATENDER, Modo NORMAL · ARMADO.
- **Base:** Opinión, respaldada por estudios de legibilidad: las mayúsculas sostenidas se leen más lento. Se justifican en una alarma, no en todos los estados.

**B7. El aviso de "prototipo" aparece dos veces en el Login y desalineado.** · Login · ✅ Verificado
- **Evidencia:** está dentro de la tarjeta centrada y otra vez en el pie, alineado a la izquierda y lejos de todo.
- **Base:** Nielsen #8. Gestalt (alineación).

**B8. Colores fijos dentro del canvas.** · Monitor, Detalle
- **Evidencia:** `#D5D9E0`, `#4A5361` y `#6B7380` están escritos directamente en `grafica.js:35,65,73`, en lugar de usar variables CSS.
- **Base:** mantenimiento, no UX. Si se cambia la paleta, la gráfica no se actualiza.

## 5. Rasgos de plantilla genérica (base: Opinión)

Esta sección responde al pedido del issue de quitar la apariencia genérica. No son errores de usabilidad, sino decisiones visuales que hacen que la interfaz parezca generada automáticamente. Cada una es una oportunidad para el rediseño.

| Rasgo | Dónde | Por qué se lee como plantilla |
|---|---|---|
| Todo va dentro de tarjetas blancas con borde de 1 px y esquinas de 10 px | `.tarjeta`, todas las pantallas | Es el recurso por defecto: hasta un párrafo de texto va en su tarjeta, y todas pesan igual. |
| Un ícono delante de cada título y de cada enlace del menú | `h1`, `h2`, `.menu a` | Decorar todo con íconos es un tic típico. El ícono deja de aportar información. |
| Fuente del sistema (Segoe UI) | `--tipografia` | No hay una voz tipográfica propia. |
| Botón principal azul saturado y chips en forma de píldora | `.btn-primario`, `.chip`, `.etiqueta` | Es la paleta y la forma por defecto de casi cualquier kit de interfaz. |
| La misma separación y el mismo radio en todo | `--radio: 10px`, `gap: 1rem` | No hay ritmo: lo importante y lo secundario ocupan el mismo espacio. |
| Avisos emergentes abajo a la derecha con sombra | `.toast` | Es el patrón por defecto, puesto sin pensar en qué tapan (ver A1). |
| Metáforas de producto genérico | trofeo, campana, "Ranking" | Vocabulario de app de consumo, no de monitoreo sísmico ni de protección civil. |

## 6. Mediciones

### Contraste (WCAG 2.1)

| Par de colores | Contraste | Mínimo | ¿Pasa? |
|---|---|---|---|
| Texto secundario `#4A5361` / fondo `#F6F7F9` | 7,25:1 | 4,5 | Sí |
| Texto banner FUERTE blanco / `#B91C1C` | 6,47:1 | 4,5 | Sí |
| Texto banner MEDIO `#1A1200` / `#FACC15` | 12,13:1 | 4,5 | Sí |
| Texto banner LEVE blanco / `#15803D` | 5,02:1 | 4,5 | Sí |
| Etiqueta MEDIO `#6B5200` / `#FFF1B8` | 6,54:1 | 4,5 | Sí |
| Etiqueta FUERTE `#9B1C1C` / `#FFD6D6` | 6,15:1 | 4,5 | Sí |
| Umbral "medio" `#A16207` / blanco | 4,92:1 | 3 | Sí |
| "Sin datos" del canvas `#6B7380` / blanco | 4,78:1 | 4,5 | Sí |
| Franja MEDIO `#FFF1B8` / blanco | 1,13:1 | 3 | **No** |
| Franja LEVE `#DDF3E3` / blanco | 1,17:1 | 3 | **No** |
| Franja FUERTE `#FFD6D6` / blanco | 1,33:1 | 3 | **No** |
| Pista de intensidad `#E6E9EF` / tarjeta blanca | 1,22:1 | 3 | **No** |

### Daltonismo simulado (color de los banners)

| Nivel | Original | Deuteranopía | Protanopía |
|---|---|---|---|
| LEVE | `#15803D` | `#756C42` | `#817437` |
| MEDIO | `#FACC15` | `#F0D629` | `#E4C900` |
| FUERTE | `#B91C1C` | `#776A12` | `#524919` |
| REPOSO / CONFIRMADA | `#1D4ED8` | `#0053D5` | `#0065DC` |

En deuteranopía, LEVE y FUERTE quedan casi idénticos (ver A5). El azul sí se mantiene distinto de los demás.

## 7. Lo que esta auditoría no cubre

- **Pruebas con usuarios.** Ningún principio sustituye ver a una persona real usar el panel durante una alarma.
- **Lector de pantalla** (NVDA o Narrador) y recorrido completo con teclado. Solo se probó el menú.
- **Estado SIN CONEXIÓN** en uso real (tecla `w` del simulador).
- **Modo noche y desarmado** en uso real. Solo se previsualizó el banner "registrado en silencio".
- **Proyector físico.** Se probó a 1366×768 en pantalla.
- **Un solo evaluador.** Nielsen recomienda de 3 a 5, porque una sola persona encuentra cerca de un tercio de los problemas.
