/* Sonido de alarma en el navegador (Web Audio: no usa archivos de audio).
   La alarma suena mientras haya una alarma sonora SIN CONFIRMAR y se apaga sola al confirmarla
   (botón físico del equipo o botón "Confirmar alarma" del banner). No hay botones de sonido.
   Los navegadores bloquean el audio hasta que la persona interactúa con la página: por eso el audio
   se activa solo con el PRIMER clic o tecla en cada pantalla. Si suena una alarma antes de ese primer
   clic, el banner avisa "Haga clic en cualquier parte de la página para activar el sonido". */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  let ctx = null;
  let activo = false;
  let alarmaId = null;
  let t0 = 0;
  let periodoPrevio = -1;
  let alarma = null;
  const EVENTOS = ['pointerdown', 'keydown', 'touchstart'];

  function pintarAviso() {
    const aviso = $('banner-sonido');
    if (!aviso) return;
    aviso.hidden = !(!activo && alarma && alarma.estado === 'pendiente' && alarma.sonora);
  }

  function tono(frecuencia, ms) {
    if (!ctx || ctx.state !== 'running') return;
    const o = ctx.createOscillator(), g = ctx.createGain();
    const ahora = ctx.currentTime, dur = ms / 1000;
    o.type = 'square';
    o.frequency.value = frecuencia;
    g.gain.setValueAtTime(0.0001, ahora);
    g.gain.exponentialRampToValueAtTime(0.18, ahora + 0.01);
    g.gain.setValueAtTime(0.18, ahora + Math.max(0.01, dur - 0.03));
    g.gain.exponentialRampToValueAtTime(0.0001, ahora + dur);
    o.connect(g).connect(ctx.destination);
    o.start(ahora);
    o.stop(ahora + dur + 0.02);
  }

  async function activar() {
    if (activo) return;
    try {
      ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
      await ctx.resume();
      activo = ctx.state === 'running';
    } catch (e) { activo = false; }
    if (activo) EVENTOS.forEach((ev) => document.removeEventListener(ev, activar));
    pintarAviso();
  }

  /* Patrones parecidos a los del buzzer del equipo: leve = pitido corto espaciado,
     medio = pitidos más seguidos, fuerte = tono continuo alternado; sin atender = más rápido. */
  function patron(a) {
    if (a.escalada) return { periodo: 300, dur: 150, frec: [988, 740] };
    if (a.nivel === 'LEVE') return { periodo: 3000, dur: 150, frec: [880] };
    if (a.nivel === 'MODERADO') return { periodo: 1000, dur: 200, frec: [880] };
    return { periodo: 500, dur: 450, frec: [880, 660] };
  }

  function ciclo() {
    if (!activo || !alarma || alarma.estado !== 'pendiente' || !alarma.sonora) return;
    const p = patron(alarma);
    const n = Math.floor((Date.now() - t0) / p.periodo);
    if (n !== periodoPrevio) {
      periodoPrevio = n;
      tono(p.frec[n % p.frec.length], p.dur);
    }
  }

  document.addEventListener('sismo:estado', (e) => {
    alarma = e.detail.alarma;
    const id = alarma && alarma.estado === 'pendiente' ? alarma.id : null;
    if (id !== alarmaId) { alarmaId = id; t0 = Date.now(); periodoPrevio = -1; }
    pintarAviso();
  });

  document.addEventListener('DOMContentLoaded', () => {
    EVENTOS.forEach((ev) => document.addEventListener(ev, activar, { passive: true }));
    activar();                       // funciona sin clic si el navegador permite el audio automático
    setInterval(ciclo, 100);
  });
})();
