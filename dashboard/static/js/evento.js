/* Detalle de evento (P3): dibuja las lecturas del intervalo del evento. */
(function () {
  'use strict';
  let datos = null;
  async function cargar() {
    const canvas = document.getElementById('grafica');
    try {
      const r = await fetch('/api/evento/' + canvas.dataset.evento + '/lecturas', { credentials: 'same-origin' });
      if (!r.ok) return;
      datos = await r.json();
      window.Sismograma.dibujar(canvas, datos);
    } catch (e) { /* sin datos */ }
  }
  window.addEventListener('resize', () => { if (datos) window.Sismograma.dibujar(document.getElementById('grafica'), datos); });
  document.addEventListener('DOMContentLoaded', cargar);
})();
