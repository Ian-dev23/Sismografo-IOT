/* Sismograma en canvas (sin librerías): pico y RMS en g, franjas de color por nivel de evento,
   marcas × de réplicas, líneas punteadas de umbral y huecos "Sin datos" cuando se pierde la conexión.
   Datos: { desde, hasta (ms), puntos: [[ms, pico, rms]], eventos: [{inicio, fin, nivel, replica}], umbrales } */
(function () {
  'use strict';
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const hora = (ms) => new Date(ms - 5 * 3600 * 1000).toISOString().slice(11, 19);   // hora de Panamá (UTC-5)
  const hueco = (d) => Math.max(5000, (d.paso_ms || 1000) * 3);   // más de 3 intervalos sin lecturas = hueco

  function dibujar(canvas, d) {
    const caja = canvas.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, caja.width * dpr);
    canvas.height = Math.max(1, caja.height * dpr);
    const g = canvas.getContext('2d');
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const W = caja.width, H = caja.height, m = { l: 52, r: 12, t: 10, b: 26 };
    const span = Math.max(1, d.hasta - d.desde);
    const maxPico = d.puntos.reduce((a, p) => Math.max(a, p[1]), 0);
    const ymax = Math.max(0.4, Math.ceil(Math.max(maxPico * 1.15, d.umbrales.fuerte * 1.15) * 10) / 10);
    const x = (t) => m.l + (t - d.desde) / span * (W - m.l - m.r);
    const y = (v) => m.t + (1 - Math.min(v, ymax) / ymax) * (H - m.t - m.b);

    g.clearRect(0, 0, W, H);
    g.font = '12px "Segoe UI", Arial, sans-serif';
    g.textBaseline = 'middle';
    const clave = { LEVE: 'leve', MODERADO: 'moderado', FUERTE: 'fuerte' };

    // franjas de eventos reales (las réplicas son demasiado cortas: se marcan con ×)
    d.eventos.filter((e) => !e.replica).forEach((e) => {
      const x0 = Math.max(m.l, x(e.inicio)), x1 = Math.min(W - m.r, x(e.fin || d.hasta));
      if (x1 > x0) { g.globalAlpha = 0.85; g.fillStyle = css('--' + clave[e.nivel] + '-fondo'); g.fillRect(x0, m.t, x1 - x0, H - m.t - m.b); g.globalAlpha = 1; }
    });

    // ejes
    g.strokeStyle = '#D5D9E0'; g.fillStyle = '#4A5361'; g.lineWidth = 1; g.textAlign = 'right';
    const paso = ymax <= 0.6 ? 0.2 : 0.4;
    const ventanaLarga = span > 2 * 3600 * 1000;
    for (let v = 0; v <= ymax + 1e-9; v += paso) {
      g.beginPath(); g.moveTo(m.l, y(v)); g.lineTo(W - m.r, y(v)); g.stroke();
      g.fillText(v.toFixed(1).replace('.', ','), m.l - 6, y(v));
    }

    // umbrales
    [['LEVE', d.umbrales.leve], ['MODERADO', d.umbrales.moderado], ['FUERTE', d.umbrales.fuerte]].forEach(([n, v]) => {
      g.strokeStyle = css('--' + clave[n] + '-linea'); g.fillStyle = g.strokeStyle; g.lineWidth = 1.5; g.setLineDash([6, 5]);
      g.beginPath(); g.moveTo(m.l, y(v)); g.lineTo(W - m.r, y(v)); g.stroke(); g.setLineDash([]);
      g.textAlign = 'left'; g.fillText(n === 'MODERADO' ? 'medio' : n.toLowerCase(), m.l + 4, y(v) - 8);
    });

    // series: se corta la línea cuando faltan datos
    const serie = (i, color, punteada) => {
      g.strokeStyle = color; g.lineWidth = 2; g.setLineDash(punteada ? [5, 4] : []); g.beginPath();
      let previo = null;
      d.puntos.forEach((p) => {
        const px = x(p[0]), py = y(p[i]);
        if (previo === null || p[0] - previo > hueco(d)) g.moveTo(px, py); else g.lineTo(px, py);
        previo = p[0];
      });
      g.stroke(); g.setLineDash([]);
    };
    serie(2, css('--rms'), true);
    serie(1, css('--primario'), false);

    // huecos sin datos
    g.fillStyle = '#6B7380'; g.textAlign = 'center';
    let previo = d.desde;
    d.puntos.concat([[d.hasta, 0, 0]]).forEach((p) => {
      if (p[0] - previo > Math.max(10000, hueco(d) * 2)) { const a = Math.max(m.l, x(previo)), b = Math.min(W - m.r, x(p[0])); if (b - a > 60) g.fillText('Sin datos', (a + b) / 2, H / 2); }
      previo = p[0];
    });

    // réplicas
    g.fillStyle = '#4A5361'; g.textAlign = 'center'; g.font = 'bold 15px "Segoe UI", Arial, sans-serif';
    d.eventos.filter((e) => e.replica).forEach((e) => { if (e.inicio >= d.desde) g.fillText('×', x(e.inicio), H - m.b - 12); });
    g.font = '12px "Segoe UI", Arial, sans-serif'; g.fillStyle = '#4A5361';
    const etiqueta = (ms) => (ventanaLarga ? new Date(ms - 5 * 3600 * 1000).toISOString().slice(5, 16).replace('T', ' ') : hora(ms));
    g.textAlign = 'left'; g.fillText(etiqueta(d.desde), m.l, H - 8);
    g.textAlign = 'right'; g.fillText(etiqueta(d.hasta), W - m.r, H - 8);
  }

  window.Sismograma = { dibujar };
})();
