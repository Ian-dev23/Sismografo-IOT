/* Sonido de alarma en el navegador (Web Audio: no usa archivos de audio).
   Los navegadores bloquean el audio hasta que la persona interactúa con la página, por eso hay
   un botón "Activar sonido" siempre visible. Hay que pulsarlo una vez en cada carga de página. */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  let ctx = null;
  let activo = false;            // el contexto de audio está en marcha
  let silenciadoManual = false;  // botón "Silenciar sonido" de la página
  let silenciadoHasta = 0;       // "Silenciar 60 s": silencio temporal
  let alarmaId = null;
  let t0 = 0;
  let periodoPrevio = -1;
  let alarma = null;

  function pintarBoton() {
    const btn = $('btn-sonido');
    if (!btn) return;
    const suena = activo && !silenciadoManual;
    $('snd-icono-on').hidden = !suena;
    $('snd-icono-off').hidden = suena;
    $('btn-sonido-texto').textContent = !activo ? 'Activar sonido' : silenciadoManual ? 'Sonido silenciado · Reactivar' : 'Sonido activado · Silenciar';
    const necesita = !activo && alarma && alarma.sonora && !alarma.confirmada;
    btn.classList.toggle('pide-sonido', !!necesita);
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
    ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
    await ctx.resume();
    activo = ctx.state === 'running';
    if (activo) tono(880, 150);          // pitido de prueba: confirma que se oye
    pintarBoton();
  }

  function alAlternar() {
    if (!activo) { activar(); return; }
    silenciadoManual = !silenciadoManual;
    pintarBoton();
  }

  /* Patrones parecidos a los del buzzer del equipo: leve = pitido corto espaciado,
     moderado = pitidos más seguidos, fuerte = tono continuo alternado; escalada = más rápido. */
  function patron(a) {
    if (a.escalada) return { periodo: 300, dur: 150, frec: [988, 740] };
    if (a.nivel === 'LEVE') return { periodo: 3000, dur: 150, frec: [880] };
    if (a.nivel === 'MODERADO') return { periodo: 1000, dur: 200, frec: [880] };
    return { periodo: 500, dur: 450, frec: [880, 660] };
  }

  function ciclo() {
    if (!activo || !alarma || !alarma.sonora || alarma.confirmada || silenciadoManual || Date.now() < silenciadoHasta) return;
    const p = patron(alarma);
    const n = Math.floor((Date.now() - t0) / p.periodo);
    if (n !== periodoPrevio) {
      periodoPrevio = n;
      tono(p.frec[n % p.frec.length], p.dur);
    }
  }

  document.addEventListener('sismo:estado', (e) => {
    alarma = e.detail.alarma;
    const id = alarma ? alarma.id : null;
    if (id !== alarmaId) {                // alarma nueva (o terminó): se rearma el silencio manual
      alarmaId = id;
      t0 = Date.now();
      periodoPrevio = -1;
      silenciadoManual = false;
      silenciadoHasta = 0;
    }
    pintarBoton();
  });

  document.addEventListener('DOMContentLoaded', () => {
    const btn = $('btn-sonido');
    if (btn) btn.addEventListener('click', alAlternar);
    pintarBoton();
    setInterval(ciclo, 100);
  });

  window.Sismo = Object.assign(window.Sismo || {}, {
    silenciarSonido(segundos) { silenciadoHasta = Date.now() + segundos * 1000; },
  });
})();
