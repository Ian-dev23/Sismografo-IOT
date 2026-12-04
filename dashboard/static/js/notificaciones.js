/* Avisos en tiempo real de cada temblor y cada réplica.
   - Temblor: un evento que cumple los parámetros del sistema (umbral y duración mínima).
   - Réplica: un golpe corto o pequeño que NO los cumple (evento "descartado").
   Cada aviso queda en el panel de la campana (agrupado por día, con filtros; un clic abre su evento), sale como
   mensaje emergente abajo a la izquierda y, si se activó, también como aviso de Windows (Notification API).
   Lo que ya anuncia el banner de alarma (inicio, subida de nivel y sin atender de una alarma sonora) no sale
   además como mensaje emergente: queda en el panel y en Windows, pero no se repite en pantalla (auditoría A3).
   Todo texto que viene del servidor se inserta con textContent. */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const CLAVE = 'sismo_ultimo_aviso';
  const nt = (n) => (n === 'MODERADO' ? 'MEDIO' : n);     // nombre que se muestra del nivel
  const clase = (n) => ({ LEVE: 'leve', MODERADO: 'moderado', FUERTE: 'fuerte' })[n] || 'reposo';
  const fmt = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 3, maximumFractionDigits: 3 });
  const hora = (iso) => (iso ? iso.slice(11, 19) : '');
  const ICONO = { FUERTE: 'bell-alert', MODERADO: 'exclamation-triangle', LEVE: 'information-circle', INFO: 'check-circle' };
  const MAX_EMERGENTES = 3;
  let ultimo = null;       // id del último mensaje ya avisado (se guarda para no repetir al cambiar de pantalla)
  let sinLeer = 0;         // número del círculo rojo de la campana
  let ocultos = 0;         // emergentes que no se muestran porque ya hay 3 en pantalla
  let filtro = 'todas';
  const feed = [];         // más reciente primero

  function leer() { try { const v = sessionStorage.getItem(CLAVE); return v === null ? null : Number(v); } catch (e) { return null; } }
  function guardar(n) { try { sessionStorage.setItem(CLAVE, String(n)); } catch (e) { /* se ignora */ } }

  // ---------------------------------------------------------------- de mensaje del servidor a aviso
  function describir(it) {
    const g = fmt.format(it.pico_g) + ' g';
    const dur = it.duracion_s !== null ? String(it.duracion_s).replace('.', ',') + ' s' : '';
    const deNivel = { texto: nt(it.nivel), clase: 'nivel-' + clase(it.nivel) };
    switch (it.tipo) {
      case 'descartado':
        // Una réplica no es un temblor: va en neutro, no con el color de un nivel.
        return { nivel: 'INFO', icono: 'information-circle', grupo: 'replicas', etiqueta: { texto: 'Réplica', clase: 'nivel-sin-conexion' },
          titulo: 'Golpe corto', detalle: 'No llegó a temblor. Pico de ' + g + '.', windows: true };
      case 'inicio':
        return { nivel: it.nivel, grupo: 'alarmas', etiqueta: deNivel, titulo: 'Temblor detectado',
          detalle: 'Pico de ' + g + '.' + (it.sonora ? '' : ' Registrado en silencio (modo noche).'),
          fija: it.nivel === 'FUERTE' && it.sonora, windows: true, enBanner: it.sonora };
      case 'cambio_nivel':
        return { nivel: it.nivel, grupo: 'alarmas', etiqueta: deNivel, titulo: 'Sube de nivel', detalle: 'Pico de ' + g + '.',
          fija: it.nivel === 'FUERTE' && it.sonora, windows: true, enBanner: it.sonora };
      case 'escalamiento':
        return { nivel: 'FUERTE', grupo: 'alarmas', etiqueta: deNivel, titulo: 'Alarma sin atender',
          detalle: 'Nadie confirmó la alarma a tiempo.', fija: true, windows: true, enBanner: true };
      case 'confirmacion':
        return { nivel: 'INFO', grupo: 'alarmas', etiqueta: { texto: 'Confirmada', clase: 'nivel-reposo' }, titulo: 'Alarma confirmada',
          detalle: 'Por ' + (it.origen === 'boton' ? 'el botón físico' : 'el panel web') + (it.respuesta_s !== null ? ', en ' + String(it.respuesta_s).replace('.', ',') + ' s' : '') + '.',
          windows: false, quitaFijas: true };
      case 'fin': {
        const pendiente = it.sonora && !it.confirmada;
        return { nivel: pendiente ? it.nivel : 'INFO', grupo: 'alarmas', etiqueta: deNivel, titulo: 'Temblor terminado',
          detalle: 'Nivel ' + nt(it.nivel) + ' durante ' + dur + ', pico de ' + g + '.' + (pendiente ? ' La alarma sigue activa hasta confirmarla.' : ''),
          windows: false };
      }
      default:
        return null;
    }
  }

  function icono(nombre) {
    const origen = document.querySelector('#catalogo-iconos [data-ic="' + nombre + '"]');
    return origen ? origen.firstElementChild.cloneNode(true) : document.createTextNode('');
  }

  function crear(tag, clase, texto) {
    const el = document.createElement(tag);
    if (clase) el.className = clase;
    if (texto !== undefined) el.textContent = texto;
    return el;
  }

  // Primera línea de un aviso: etiqueta de nivel + título; luego la hora y el detalle.
  function contenido(n) {
    const linea = crear('span', 'linea1');
    linea.append(crear('span', 'etiqueta ' + n.etiqueta.clase, n.etiqueta.texto), crear('strong', '', n.titulo));
    return [linea, crear('span', 'hora', n.hora), crear('small', 'detalle', n.detalle)];
  }

  // ---------------------------------------------------------------- panel de la campana
  const fechaPanama = (d) => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Panama' }).format(d);   // AAAA-MM-DD
  function nombreDia(dia) {
    const hoy = fechaPanama(new Date());
    const ayer = fechaPanama(new Date(Date.now() - 86400000));
    const [a, m, d] = dia.split('-');
    return dia === hoy ? 'Hoy' : dia === ayer ? 'Ayer (' + d + '/' + m + '/' + a + ')' : d + '/' + m + '/' + a;
  }

  function pintarFeed() {
    const cuerpo = $('feed');
    cuerpo.textContent = '';
    const lista = feed.filter((n) => filtro === 'todas' || n.grupo === filtro).slice(0, 40);
    if (!lista.length) {
      cuerpo.append(crear('p', 'panel-vacio', filtro === 'alarmas' ? 'No hay alarmas recientes.' : filtro === 'replicas' ? 'No hay réplicas recientes.'
        : 'Aún no hay notificaciones. Cada temblor y cada réplica aparecerá aquí al instante.'));
    }
    let diaPrevio = null;
    lista.forEach((n) => {
      if (n.dia !== diaPrevio) { cuerpo.append(crear('div', 'panel-dia', nombreDia(n.dia))); diaPrevio = n.dia; }
      const tarjeta = n.evento ? crear('a', 'notif') : crear('div', 'notif');
      if (n.evento) { tarjeta.href = '/evento/' + n.evento; tarjeta.title = 'Ver el evento'; }
      if (!n.leida) tarjeta.append(crear('span', 'punto'));
      tarjeta.append(...contenido(n));
      if (n.evento) { const ir = crear('span', 'ir'); ir.append(icono('chevron-right')); tarjeta.append(ir); }
      cuerpo.append(tarjeta);
    });
    const noLeidas = feed.filter((n) => !n.leida).length;
    $('sin-leer').textContent = noLeidas ? noLeidas + ' sin leer' : '';
    const cont = $('contador');
    cont.hidden = sinLeer === 0;
    cont.textContent = sinLeer > 99 ? '99+' : String(sinLeer);      // 3 cifras no caben en el círculo
  }

  function marcarLeidas() { feed.forEach((n) => { n.leida = true; }); pintarFeed(); }

  // ---------------------------------------------------------------- avisos emergentes
  function pintarMas() {
    const b = $('toasts-mas');
    b.hidden = ocultos === 0;
    b.textContent = '+' + ocultos + ' más';
  }

  function quitar(el) {
    el.remove();
    if (!document.querySelector('#toasts .tst')) { ocultos = 0; pintarMas(); }
  }

  function emergente(n) {
    const el = crear('div', 'tst t-' + n.nivel + (n.fija ? ' fija' : ''));
    el.setAttribute('role', n.nivel === 'FUERTE' ? 'alert' : 'status');
    const cerrar = crear('button', 'tst-cerrar'); cerrar.type = 'button'; cerrar.setAttribute('aria-label', 'Cerrar aviso');
    cerrar.append(icono('x-mark')); cerrar.addEventListener('click', () => quitar(el));
    el.append(icono(n.icono || ICONO[n.nivel] || 'information-circle'), ...contenido(n), cerrar);
    if (!n.fija) {
      // Barrita que se vacía en 9 s; se pausa con el mouse encima. Al terminar, el aviso se cierra solo.
      const tiempo = crear('span', 'tiempo');
      tiempo.addEventListener('animationend', () => quitar(el));
      el.append(tiempo);
    }
    const cont = $('toasts');
    cont.insertBefore(el, $('toasts-mas'));
    const visibles = Array.from(cont.querySelectorAll('.tst'));
    if (visibles.length > MAX_EMERGENTES) {
      const viejo = visibles.find((t) => !t.classList.contains('fija')) || visibles[0];
      viejo.remove();
      ocultos++;
    }
    pintarMas();
  }

  function aviso_windows(n) {
    if (!('Notification' in window) || Notification.permission !== 'granted') return;
    try {
      new Notification(n.titulo + ' (' + n.etiqueta.texto + ')', { body: n.detalle, tag: 'sismo-' + n.id, requireInteraction: n.nivel === 'FUERTE' });
    } catch (e) { /* algunos navegadores solo permiten avisos desde el service worker: se ignora */ }
  }

  function procesar(items, historial) {
    items.forEach((it) => {
      const n = describir(it);
      if (!n) return;
      n.id = it.id; n.hora = hora(it.ts); n.dia = it.ts.slice(0, 10); n.evento = it.evento_id; n.leida = historial;
      feed.unshift(n);
      if (!historial) {
        sinLeer++;
        if (!n.enBanner) emergente(n);
        if (n.windows) aviso_windows(n);
        if (n.quitaFijas) document.querySelectorAll('#toasts .tst.fija').forEach(quitar);   // la alarma ya se apagó
      }
    });
    pintarFeed();
  }

  async function consultar() {
    try {
      const url = '/api/novedades' + (ultimo === null ? '' : '?desde=' + ultimo);
      const r = await fetch(url, { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();
      if (d.historial) {
        // Primera carga de esta página: se llena el panel. Los avisos emergentes solo salen para lo posterior
        // al último aviso que ya se mostró en esta sesión (así no se repiten al cambiar de pantalla).
        const previo = leer();
        const viejos = previo === null ? d.items : d.items.filter((i) => i.id <= previo);
        const nuevos = previo === null ? [] : d.items.filter((i) => i.id > previo);
        procesar(viejos, true);
        procesar(nuevos, false);
      } else {
        procesar(d.items, false);
      }
      ultimo = d.ultimo;
      guardar(ultimo);
    } catch (e) { /* sin conexión con el servidor: se reintenta */ }
  }

  // ---------------------------------------------------------------- avisos de Windows
  function pintarWindows() {
    const btn = $('btn-windows'), nota = $('aviso-windows'), txt = $('btn-windows-texto');
    if (!('Notification' in window)) { btn.disabled = true; txt.textContent = 'Avisos de Windows: no disponibles'; nota.textContent = 'Este navegador no admite notificaciones del sistema.'; return; }
    const p = Notification.permission;
    txt.textContent = p === 'granted' ? 'Avisos de Windows: activados' : p === 'denied' ? 'Avisos de Windows: bloqueados' : 'Avisos de Windows: activar';
    btn.disabled = p !== 'default';
    nota.textContent = p === 'denied' ? 'Se reactivan en la configuración de sitios del navegador (ícono del candado).' : '';
  }

  // ---------------------------------------------------------------- arranque
  document.addEventListener('DOMContentLoaded', () => {
    const panel = $('panel-notif');
    // Al abrir se apaga el número de la campana, pero los puntos de "sin leer" se ven mientras el panel
    // está abierto; se marcan como leídos al cerrarlo.
    const abrir = () => { panel.hidden = false; sinLeer = 0; pintarFeed(); };
    const cerrar = () => { panel.hidden = true; marcarLeidas(); };
    $('btn-campana').addEventListener('click', () => (panel.hidden ? abrir() : cerrar()));
    $('btn-cerrar-panel').addEventListener('click', cerrar);
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !panel.hidden) cerrar(); });
    $('btn-leidas').addEventListener('click', marcarLeidas);
    $('btn-windows').addEventListener('click', async () => { await Notification.requestPermission(); pintarWindows(); });
    panel.querySelectorAll('[data-filtro]').forEach((b) => b.addEventListener('click', () => {
      filtro = b.dataset.filtro;
      panel.querySelectorAll('[data-filtro]').forEach((x) => x.classList.toggle('sel', x === b));
      pintarFeed();
    }));
    $('toasts-mas').addEventListener('click', () => {
      ocultos = 0; pintarMas();
      document.querySelectorAll('#toasts .tst').forEach((t) => t.remove());
      abrir();
    });
    pintarWindows();
    ultimo = null;
    consultar().then(() => setInterval(consultar, 1000));
  });
})();
