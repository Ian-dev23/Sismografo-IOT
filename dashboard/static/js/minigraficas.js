/* Miniaturas de la gráfica de cada evento para las tablas (monitor e historial).
   Cada <canvas class="mini" data-evento="ID"> se rellena con el pico de las lecturas del evento. */
(function () {
  'use strict';
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const CLAVE = { LEVE: 'leve', MODERADO: 'moderado', FUERTE: 'fuerte' };

  function dibujar(canvas, datos, umbrales) {
    const dpr = window.devicePixelRatio || 1, W = canvas.clientWidth || 120, H = canvas.clientHeight || 36;
    canvas.width = W * dpr; canvas.height = H * dpr;
    const g = canvas.getContext('2d');
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, W, H);
    const picos = datos.picos;
    if (!picos.length) return;
    const color = datos.replica ? css('--grafica-sin-datos') : css('--' + (CLAVE[datos.nivel] || 'reposo') + '-linea');
    const ymax = Math.max(0.2, ...picos, umbrales ? umbrales.leve * 1.2 : 0);
    const x = (i) => 2 + (picos.length === 1 ? (W - 4) / 2 : i / (picos.length - 1) * (W - 4));
    const y = (v) => H - 3 - Math.min(v, ymax) / ymax * (H - 6);
    if (umbrales) {            // línea del umbral leve: lo que no la supera no es temblor
      g.strokeStyle = css('--grafica-rejilla-fuerte'); g.lineWidth = 1; g.setLineDash([3, 3]);
      g.beginPath(); g.moveTo(0, y(umbrales.leve)); g.lineTo(W, y(umbrales.leve)); g.stroke(); g.setLineDash([]);
    }
    g.strokeStyle = color; g.fillStyle = color; g.lineWidth = 1.8; g.beginPath();
    picos.forEach((v, i) => { if (i === 0) g.moveTo(x(i), y(v)); else g.lineTo(x(i), y(v)); });
    g.stroke();
    if (picos.length === 1) g.fillRect(x(0) - 2, y(picos[0]) - 2, 4, 4);
  }

  async function cargar() {
    const lienzos = Array.from(document.querySelectorAll('canvas.mini[data-evento]'));
    if (!lienzos.length) return;
    const ids = Array.from(new Set(lienzos.map((c) => c.dataset.evento))).slice(0, 30);
    try {
      const r = await fetch('/api/miniaturas?ids=' + ids.join(','), { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();
      lienzos.forEach((c) => { const m = d.miniaturas[c.dataset.evento]; if (m) dibujar(c, m, d.umbrales); });
    } catch (e) { /* se reintenta en la próxima actualización */ }
  }

  window.MiniGraficas = { cargar };
  document.addEventListener('DOMContentLoaded', cargar);
})();
