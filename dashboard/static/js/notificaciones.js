/* Avisos en tiempo real de cada temblor y cada réplica.
   - Temblor: un evento que cumple los parámetros del sistema (umbral y duración mínima).
   - Réplica: un golpe corto o pequeño que NO los cumple (evento "descartado").
   Cada aviso sale como mensaje emergente dentro del dashboard, queda en el panel de
   notificaciones y, si se activó, también como aviso de Windows (Notification API).
   Todo texto que viene del servidor se inserta con textContent. */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const CLAVE = 'sismo_ultimo_aviso';
  const nt = (n) => (n === 'MODERADO' ? 'MEDIO' : n);     // nombre que se muestra del nivel
  const fmt = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 3, maximumFractionDigits: 3 });
  const hora = (iso) => (iso ? iso.slice(11, 19) : '');
  const ICONO = { FUERTE: 'bell-alert', MODERADO: 'exclamation-triangle', LEVE: 'information-circle', INFO: 'check-circle' };
  let ultimo = null;       // id del último mensaje ya avisado (se guarda para no repetir al cambiar de pantalla)
  let sinLeer = 0;
  const feed = [];         // más reciente primero

  function leer() { try { const v = sessionStorage.getItem(CLAVE); return v === null ? null : Number(v); } catch (e) { return null; } }
  function guardar(n) { try { sessionStorage.setItem(CLAVE, String(n)); } catch (e) { /* se ignora */ } }

  function describir(it) {
    const g = fmt.format(it.pico_g) + ' g';
    const dur = it.duracion_s !== null ? String(it.duracion_s).replace('.', ',') + ' s' : '';
    switch (it.tipo) {
      case 'descartado':
        return { nivel: it.nivel, titulo: 'Réplica detectada', detalle: 'Golpe corto o pequeño que no llegó a temblor · pico ' + g + ' · ' + hora(it.ts), fija: false, windows: true };
      case 'inicio':
        return { nivel: it.nivel, titulo: 'Temblor detectado · ' + nt(it.nivel),
          detalle: 'Pico ' + g + ' · ' + hora(it.ts) + (it.sonora ? '' : ' · registrado en silencio (modo noche)'),
          fija: it.nivel === 'FUERTE' && it.sonora, windows: true };
      case 'cambio_nivel':
        return { nivel: it.nivel, titulo: 'El temblor sube a ' + nt(it.nivel), detalle: 'Pico ' + g + ' · ' + hora(it.ts),
          fija: it.nivel === 'FUERTE' && it.sonora, windows: true };
      case 'escalamiento':
        return { nivel: 'FUERTE', titulo: 'SIN ATENDER · ALARMA ' + nt(it.nivel), detalle: 'Nadie confirmó la alarma a tiempo · ' + hora(it.ts), fija: true, windows: true };
      case 'confirmacion':
        return { nivel: 'INFO', titulo: 'Alarma confirmada',
          detalle: 'Por ' + (it.origen === 'boton' ? 'el botón físico' : 'el panel web') + (it.respuesta_s !== null ? ' · en ' + String(it.respuesta_s).replace('.', ',') + ' s' : '') + ' · ' + hora(it.ts),
          fija: false, windows: false, quitaFijas: true };
      case 'fin':
        return { nivel: 'INFO', titulo: 'Temblor terminado',
          detalle: nt(it.nivel) + ' · ' + dur + ' · máx. ' + g + (it.sonora && !it.confirmada ? ' · la alarma sigue activa hasta confirmarla' : ''),
          fija: false, windows: false };
      default:
        return null;
    }
  }

  function icono(nombre) {
    const origen = document.querySelector('#catalogo-iconos [data-ic="' + nombre + '"]');
    return origen ? origen.firstElementChild.cloneNode(true) : document.createTextNode('');
  }

  function pintarFeed() {
    const ul = $('feed');
    ul.textContent = '';
    if (!feed.length) {
      const li = document.createElement('li'); li.className = 'n-INFO';
      li.textContent = 'Aún no hay notificaciones. Cada temblor y cada réplica aparecerá aquí al instante.';
      ul.append(li); return;
    }
    feed.slice(0, 40).forEach((n) => {
      const li = document.createElement('li');
      li.className = 'n-' + n.nivel + (n.leida ? '' : ' nueva');
      const h = document.createElement('span'); h.className = 'hora'; h.textContent = n.hora;
      const c = document.createElement('span');
      const t = document.createElement('strong'); t.textContent = n.titulo;
      const d = document.createElement('small'); d.textContent = n.detalle;
      c.append(t, document.createElement('br'), d);
      li.append(h, c); ul.append(li);
    });
    const cont = $('contador');
    cont.hidden = sinLeer === 0;
    cont.textContent = String(sinLeer);
  }

  function emergente(n) {
    const el = document.createElement('div');
    el.className = 'toast t-' + n.nivel + (n.fija ? ' fija' : '');
    el.setAttribute('role', 'alert');
    const ic = icono(ICONO[n.nivel] || 'information-circle');
    const cuerpo = document.createElement('div');
    const t = document.createElement('strong'); t.textContent = n.titulo;
    const d = document.createElement('small'); d.textContent = n.detalle;
    cuerpo.append(t, d);
    const x = document.createElement('button'); x.type = 'button'; x.setAttribute('aria-label', 'Cerrar');
    x.append(icono('x-mark')); x.addEventListener('click', () => el.remove());
    el.append(ic, cuerpo, x);
    $('toasts').append(el);
    if (!n.fija) setTimeout(() => el.remove(), 9000);
    const cont = $('toasts');
    while (cont.children.length > 5) cont.firstChild.remove();
  }

  function aviso_windows(n) {
    if (!('Notification' in window) || Notification.permission !== 'granted') return;
    try {
      new Notification(n.titulo, { body: n.detalle, tag: 'sismo-' + n.id, requireInteraction: n.nivel === 'FUERTE' });
    } catch (e) { /* algunos navegadores solo permiten avisos desde el service worker: se ignora */ }
  }

  function procesar(items, historial) {
    items.forEach((it) => {
      const n = describir(it);
      if (!n) return;
      n.id = it.id; n.hora = hora(it.ts); n.leida = historial;
      feed.unshift(n);
      if (!historial) {
        sinLeer++;
        emergente(n);
        if (n.windows) aviso_windows(n);
        if (n.quitaFijas) document.querySelectorAll('.toast.fija').forEach((e) => e.remove());   // la alarma ya se apagó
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
    if (!('Notification' in window)) { btn.disabled = true; txt.textContent = 'Avisos de Windows no disponibles'; nota.textContent = 'Este navegador no admite notificaciones del sistema.'; return; }
    const p = Notification.permission;
    txt.textContent = p === 'granted' ? 'Avisos de Windows activados' : p === 'denied' ? 'Avisos de Windows bloqueados' : 'Activar avisos de Windows';
    btn.disabled = p !== 'default';
    nota.textContent = p === 'denied' ? 'Fueron bloqueados: se reactivan en la configuración de sitios del navegador (icono del candado).'
      : p === 'granted' ? 'Cada temblor y réplica también saldrá como aviso de Windows mientras esta pestaña esté abierta.' : '';
  }

  document.addEventListener('DOMContentLoaded', () => {
    const panel = $('panel-notif');
    $('btn-campana').addEventListener('click', () => {
      panel.hidden = !panel.hidden;
      if (!panel.hidden) { feed.forEach((n) => { n.leida = true; }); sinLeer = 0; pintarFeed(); }
    });
    $('btn-cerrar-panel').addEventListener('click', () => { panel.hidden = true; });
    $('btn-leidas').addEventListener('click', () => { feed.forEach((n) => { n.leida = true; }); sinLeer = 0; pintarFeed(); });
    $('btn-windows').addEventListener('click', async () => { await Notification.requestPermission(); pintarWindows(); });
    pintarWindows();
    ultimo = null;
    consultar().then(() => setInterval(consultar, 1000));
  });
})();
