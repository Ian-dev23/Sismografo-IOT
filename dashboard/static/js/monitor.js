/* Pantalla Monitor (P1): intensidad actual, sismograma y últimos eventos.
   El texto que viene del servidor se inserta siempre con textContent. */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const fmt = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 3, maximumFractionDigits: 3 });
  const hora = (iso) => (iso ? iso.slice(11, 19) : '—');
  const seg = (s) => (s === null || s === undefined ? '—' : String(Number(s).toFixed(1)).replace('.', ',') + '\u00a0s');
  const quien = (p) => (window.Sismo ? window.Sismo.quien(p) : p) || '—';
  const nt = (n) => (n === 'MODERADO' ? 'MEDIO' : n);     // nombre que se muestra del nivel
  const CLAVE = { LEVE: 'leve', MODERADO: 'moderado', FUERTE: 'fuerte' };
  const ICONO = { REPOSO: 'check-circle', LEVE: 'information-circle', MODERADO: 'exclamation-triangle', FUERTE: 'bell-alert' };
  let ventana = 300;
  let ultimo = null;       // última respuesta de /api/lecturas, para redibujar al cambiar el tamaño
  let umbrales = null;

  function icono(nombre) {
    const o = document.querySelector('#catalogo-iconos [data-ic="' + nombre + '"]');
    return o ? o.firstElementChild.cloneNode(true) : document.createTextNode('');
  }

  // Ficha rótulo/valor: cada dato en su sitio en vez de una línea con todo pegado.
  function ficha(filas) {
    const dl = document.createElement('dl'); dl.className = 'ficha';
    filas.forEach(([rotulo, valor, clase]) => {
      const g = document.createElement('div'); if (clase) g.className = clase;
      const dt = document.createElement('dt'); dt.textContent = rotulo;
      const dd = document.createElement('dd');
      if (typeof valor === 'string') dd.textContent = valor; else dd.append(valor);
      g.append(dt, dd); dl.append(g);
    });
    return dl;
  }

  // "admin (panel web)" -> "admin" y debajo, más pequeño, "panel web".
  function quienNodo(p) {
    const t = quien(p), m = t.match(/^(.+) \((.+)\)$/);
    const f = document.createDocumentFragment();
    if (!m) { f.append(t); return f; }
    const s = document.createElement('small'); s.className = 'sub-dato'; s.textContent = m[2];
    f.append(m[1], s);
    return f;
  }

  function etiquetaNivel(nivel) {
    const s = document.createElement('span');
    s.className = 'etiqueta nivel-' + CLAVE[nivel];
    s.append(icono(ICONO[nivel]), document.createTextNode(nt(nivel)));
    return s;
  }

  let fichaPrevia = '';

  // ---------------------------------------------------------------- intensidad actual
  // Barra de intensidad: la escala se adapta a los umbrales configurados (antes era fija de 0 a 0,5 g y,
  // con umbrales mayores, las tres marcas quedaban encimadas en el borde derecho).
  let escala = 0.5;
  const ANCHO_ETIQUETA = 64;      // px que ocupa cada etiqueta "0,05 / leve"

  function marcas(u) {
    const pista = $('pista');
    pista.querySelectorAll('.marca').forEach((m) => m.remove());
    escala = Math.max(0.5, Math.ceil(u.fuerte * 1.25 * 10) / 10);
    const ancho = pista.clientWidth || 300;
    const ultimaX = [-Infinity, -Infinity];        // última etiqueta de cada fila
    let dosFilas = false;
    [['leve', u.leve], ['moderado', u.moderado], ['fuerte', u.fuerte]].forEach(([n, v]) => {
      const pct = Math.min(100, v / escala * 100), x = pct / 100 * ancho;
      // Si la etiqueta se encima con la anterior, baja a una segunda fila (con una línea guía hasta la marca).
      const fila = x - ultimaX[0] >= ANCHO_ETIQUETA ? 0 : 1;
      ultimaX[fila] = x;
      dosFilas = dosFilas || fila === 1;
      const m = document.createElement('div'); m.className = 'marca' + (fila ? ' marca-abajo' : '');
      m.style.left = pct + '%';
      const s = document.createElement('span');
      const valor = document.createElement('b'); valor.textContent = String(v).replace('.', ',');
      s.append(valor, document.createTextNode(({ leve: 'leve', moderado: 'medio', fuerte: 'fuerte' })[n]));
      m.append(s); pista.append(m);
    });
    pista.classList.toggle('dos-filas', dosFilas);
  }

  function intensidad(d) {
    const l = d.lectura, enLinea = d.equipo.estado === 'EN_LINEA';
    const eti = $('eti-actual');
    if (!l || !enLinea) {
      $('val-num').textContent = l ? fmt.format(l.pico_g) : '—';
      $('val-actual').classList.add('sin-valor');
      eti.className = 'etiqueta nivel-sin-conexion';
      eti.textContent = '';
      eti.append(icono('signal-slash'), document.createTextNode(d.equipo.estado === 'SIN_CONEXION' ? 'SIN CONEXIÓN' : 'SIN DATOS'));
      $('relleno').style.width = '0';
      return;
    }
    const pico = l.pico_g;
    const nivel = umbrales ? (pico >= umbrales.fuerte ? 'FUERTE' : pico >= umbrales.moderado ? 'MODERADO' : pico >= umbrales.leve ? 'LEVE' : 'REPOSO') : 'REPOSO';
    $('val-num').textContent = fmt.format(pico);
    $('val-actual').classList.remove('sin-valor');
    eti.className = 'etiqueta nivel-' + (CLAVE[nivel] || 'reposo');
    eti.textContent = '';
    eti.append(icono(ICONO[nivel]), document.createTextNode(nt(nivel)));
    $('relleno').style.width = Math.min(100, pico / escala * 100) + '%';
    $('relleno').style.background = 'var(--' + (CLAVE[nivel] || 'reposo') + '-linea)';
  }

  function alarma(d) {
    const a = d.alarma;
    if (!a) { $('est-alarma').textContent = 'Sin alarma activa.'; return; }
    $('est-alarma').textContent = a.estado === 'pendiente'
      ? (a.escalada ? 'Sin atender: nivel ' : 'Pendiente de confirmar: nivel ') + nt(a.nivel) + (a.pendientes > 1 ? ' (' + a.pendientes + ' alarmas)' : '')
      : a.estado === 'confirmada' ? 'Confirmada, el evento sigue en curso' : 'Evento de nivel ' + nt(a.nivel) + ' registrado en silencio';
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
        const celdas = [hora(e.inicio), null, fmt.format(e.pico_max_g) + '\u00a0g', e.en_curso ? 'en curso' : seg(e.duracion_s), 'mini', 'confirmacion'];
        celdas.forEach((c, i) => {
          const td = document.createElement('td');
          if (c === 'mini') {
            const cv = document.createElement('canvas'); cv.className = 'mini'; cv.dataset.evento = String(e.id);
            cv.setAttribute('aria-label', 'Gráfica del pico del evento'); td.append(cv);
          } else if (i === 1) {
            const s = document.createElement('span');
            s.className = 'etiqueta nivel-' + (e.replica ? 'sin-conexion' : CLAVE[e.nivel]);
            s.append(icono(e.replica ? 'information-circle' : ICONO[e.nivel]), document.createTextNode(e.replica ? 'Réplica' : nt(e.nivel)));
            td.append(s);
          } else if (c === 'confirmacion') {
            // Quién confirmó y, debajo, en cuánto tiempo; o una etiqueta si sigue sin confirmar. Todo apilado.
            const pila = document.createElement('div'); pila.className = 'pila'; td.append(pila);
            if (e.replica) pila.textContent = '—';
            else if (e.confirmado_por) {
              pila.append(quienNodo(e.confirmado_por));
              if (e.respuesta_s !== null) { const s = document.createElement('small'); s.className = 'sub-dato'; s.textContent = 'en ' + seg(e.respuesta_s); pila.append(s); }
            } else if (e.sonora) { const s = document.createElement('span'); s.className = 'etiqueta nivel-moderado'; s.textContent = 'Sin confirmar'; pila.append(s); }
            else pila.textContent = 'registrado en silencio';
          } else { td.textContent = c; if (i === 2) td.className = 'pico'; }
          tr.append(td);
        });
        const a = document.createElement('a'); a.href = '/evento/' + e.id; a.className = 'ir-detalle'; a.append(icono('chevron-right')); a.setAttribute('aria-label', 'Ver detalle del evento');
        const tdA = document.createElement('td'); tdA.append(a); tr.append(tdA);
        tb.append(tr);
      });
      if (window.MiniGraficas) window.MiniGraficas.cargar();
      const u = d.ultimo;
      const clave = JSON.stringify(u || null);
      if (clave !== fichaPrevia) {           // se reconstruye solo si cambió
        fichaPrevia = clave;
        const caja = $('ult-max'); caja.textContent = '';
        if (!u) {
          const p = document.createElement('p'); p.className = 'sub'; p.textContent = 'Aún no hay eventos.'; caja.append(p);
        } else {
          caja.append(ficha([
            ['Nivel', etiquetaNivel(u.nivel)],
            ['Pico', fmt.format(u.pico_max_g) + '\u00a0g', 'destacado'],
            ['Duración', u.en_curso ? 'en curso' : seg(u.duracion_s)],
            ['Hora', hora(u.inicio)],
            ['Confirmación', u.confirmado_por ? quienNodo(u.confirmado_por) : '—'],
            ['Respuesta', u.confirmado_por && u.respuesta_s !== null ? seg(u.respuesta_s) : '—'],
          ]));
        }
      }
    } catch (e) { /* se reintenta */ }
  }

  document.addEventListener('DOMContentLoaded', () => {
    actualizarGrafica(); actualizarEventos();
    setInterval(actualizarGrafica, 2000);
    setInterval(actualizarEventos, 3000);
  });
})();
