/* Pantalla Monitor (P1): intensidad actual, sismograma, últimos eventos y pantalla completa.
   El texto que viene del servidor se inserta siempre con textContent. */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const fmt = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 3, maximumFractionDigits: 3 });
  const hora = (iso) => (iso ? iso.slice(11, 19) : '—');
  const seg = (s) => (s === null || s === undefined ? '—' : String(Number(s).toFixed(1)).replace('.', ',') + ' s');
  const quien = (p) => (window.Sismo ? window.Sismo.quien(p) : p) || '—';
  const CLAVE = { LEVE: 'leve', MODERADO: 'moderado', FUERTE: 'fuerte' };
  const ICONO = { REPOSO: 'check-circle', LEVE: 'information-circle', MODERADO: 'exclamation-triangle', FUERTE: 'bell-alert' };
  let ventana = 300;
  let ultimo = null;       // última respuesta de /api/lecturas, para redibujar al cambiar el tamaño
  let umbrales = null;

  function icono(nombre) {
    const o = document.querySelector('#catalogo-iconos [data-ic="' + nombre + '"]');
    return o ? o.firstElementChild.cloneNode(true) : document.createTextNode('');
  }

  // ---------------------------------------------------------------- intensidad actual
  function marcas(u) {
    const pista = $('pista');
    pista.querySelectorAll('.marca').forEach((m) => m.remove());
    [['leve', u.leve], ['moderado', u.moderado], ['fuerte', u.fuerte]].forEach(([n, v]) => {
      const m = document.createElement('div'); m.className = 'marca';
      m.style.left = Math.min(100, v / 0.5 * 100) + '%';
      const s = document.createElement('span'); s.textContent = n.slice(0, 3) + ' ' + String(v).replace('.', ',');
      m.append(s); pista.append(m);
    });
  }

  function intensidad(d) {
    const l = d.lectura, enLinea = d.equipo.estado === 'EN_LINEA';
    const eti = $('eti-actual');
    if (!l || !enLinea) {
      $('val-actual').textContent = l ? fmt.format(l.pico_g) + ' g' : '— g';
      eti.className = 'etiqueta nivel-sin-conexion';
      eti.textContent = '';
      eti.append(icono('signal-slash'), document.createTextNode(d.equipo.estado === 'SIN_CONEXION' ? 'SIN CONEXIÓN' : 'SIN DATOS'));
      $('relleno').style.width = '0';
      return;
    }
    const pico = l.pico_g;
    const nivel = umbrales ? (pico >= umbrales.fuerte ? 'FUERTE' : pico >= umbrales.moderado ? 'MODERADO' : pico >= umbrales.leve ? 'LEVE' : 'REPOSO') : 'REPOSO';
    $('val-actual').textContent = fmt.format(pico) + ' g';
    eti.className = 'etiqueta nivel-' + (CLAVE[nivel] || 'reposo');
    eti.textContent = '';
    eti.append(icono(ICONO[nivel]), document.createTextNode(nivel));
    $('relleno').style.width = Math.min(100, pico / 0.5 * 100) + '%';
    $('relleno').style.background = 'var(--' + (CLAVE[nivel] || 'reposo') + '-linea)';
  }

  function alarma(d) {
    const a = d.alarma;
    $('est-modo').textContent = 'Modo ' + (d.modo === 'noche' ? 'NOCHE' : 'NORMAL') + ' · ' + (d.armado ? 'ARMADO' : 'DESARMADO');
    if (!a) { $('est-alarma').textContent = 'Sin alarma activa.'; return; }
    $('est-alarma').textContent = a.estado === 'pendiente'
      ? (a.escalada ? 'SIN ATENDER · ' : 'Pendiente de confirmar · ') + a.nivel + (a.pendientes > 1 ? ' (' + a.pendientes + ' alarmas)' : '')
      : a.estado === 'confirmada' ? 'Confirmada · evento en curso' : 'Evento ' + a.nivel + ' registrado en silencio';
  }

  document.addEventListener('sismo:estado', (e) => { intensidad(e.detail); alarma(e.detail); });

  // ---------------------------------------------------------------- sismograma
  async function actualizarGrafica() {
    try {
      const r = await fetch('/api/lecturas?ventana=' + ventana, { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) return;
      ultimo = await r.json();
      umbrales = ultimo.umbrales;
      marcas(umbrales);
      window.Sismograma.dibujar($('grafica'), ultimo);
    } catch (e) { /* se reintenta en el siguiente ciclo */ }
  }

  document.querySelectorAll('#ventanas button').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('#ventanas button').forEach((x) => x.classList.remove('sel'));
    b.classList.add('sel');
    ventana = Number(b.dataset.s);
    actualizarGrafica();
  }));
  window.addEventListener('resize', () => { if (ultimo) window.Sismograma.dibujar($('grafica'), ultimo); });

  // ---------------------------------------------------------------- últimos eventos
  async function actualizarEventos() {
    try {
      const r = await fetch('/api/eventos_recientes', { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();
      const tb = $('ult-tabla');
      tb.textContent = '';
      if (!d.eventos.length) { const tr = document.createElement('tr'), td = document.createElement('td'); td.colSpan = 7; td.textContent = 'Aún no hay eventos. Provoque una vibración controlada.'; tr.append(td); tb.append(tr); }
      d.eventos.forEach((e) => {
        const tr = document.createElement('tr');
        const celdas = [hora(e.inicio), null, fmt.format(e.pico_max_g) + ' g', e.en_curso ? 'en curso' : seg(e.duracion_s), 'mini',
          e.replica ? '—' : e.confirmado_por ? quien(e.confirmado_por) + (e.respuesta_s !== null ? ' · ' + seg(e.respuesta_s) : '') : e.sonora ? 'SIN CONFIRMAR' : 'registrado en silencio'];
        celdas.forEach((c, i) => {
          const td = document.createElement('td');
          if (c === 'mini') {
            const cv = document.createElement('canvas'); cv.className = 'mini'; cv.dataset.evento = String(e.id);
            cv.setAttribute('aria-label', 'Gráfica del pico del evento'); td.append(cv);
          } else if (i === 1) {
            const s = document.createElement('span');
            s.className = 'etiqueta nivel-' + (e.replica ? 'sin-conexion' : CLAVE[e.nivel]);
            s.append(icono(e.replica ? 'information-circle' : ICONO[e.nivel]), document.createTextNode(e.replica ? 'Réplica' : e.nivel));
            td.append(s);
          } else { td.textContent = c; }
          tr.append(td);
        });
        const a = document.createElement('a'); a.href = '/evento/' + e.id; a.textContent = '›'; a.setAttribute('aria-label', 'Ver detalle');
        const tdA = document.createElement('td'); tdA.append(a); tr.append(tdA);
        tb.append(tr);
      });
      if (window.MiniGraficas) window.MiniGraficas.cargar();
      const u = d.ultimo;
      $('ult-max').textContent = u ? u.nivel + ' · ' + fmt.format(u.pico_max_g) + ' g · ' + (u.en_curso ? 'en curso' : seg(u.duracion_s)) + ' · ' + hora(u.inicio)
        + (u.confirmado_por ? ' · confirmada por ' + quien(u.confirmado_por) + (u.respuesta_s !== null ? ' en ' + seg(u.respuesta_s) : '') : '') : 'Aún no hay eventos.';
    } catch (e) { /* se reintenta */ }
  }

  // ---------------------------------------------------------------- pantalla completa (para proyectar)
  function pantallaCompleta() {
    const activo = !!document.fullscreenElement;
    if (activo) document.exitFullscreen(); else document.documentElement.requestFullscreen().catch(() => {});
  }
  document.addEventListener('fullscreenchange', () => {
    const activo = !!document.fullscreenElement;
    document.body.classList.toggle('pantalla-completa', activo);
    $('pc-icono-entrar').hidden = activo; $('pc-icono-salir').hidden = !activo;
    $('pc-texto').textContent = activo ? 'Salir de pantalla completa' : 'Pantalla completa';
    setTimeout(() => { if (ultimo) window.Sismograma.dibujar($('grafica'), ultimo); }, 150);
  });

  document.addEventListener('DOMContentLoaded', () => {
    $('btn-pantalla-completa').addEventListener('click', pantallaCompleta);
    actualizarGrafica(); actualizarEventos();
    setInterval(actualizarGrafica, 2000);
    setInterval(actualizarEventos, 3000);
  });
})();
