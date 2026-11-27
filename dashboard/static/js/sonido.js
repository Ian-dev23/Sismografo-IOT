/* Sonido de alarma en el navegador (Web Audio: no usa archivos de audio).
   La alarma suena mientras haya una alarma sonora SIN CONFIRMAR y se apaga sola al confirmarla
   (botón físico del equipo o botón "Confirmar alarma" de este panel). No hay botón de silencio.
   Los navegadores bloquean el audio hasta que la persona interactúa con la página, por eso hay un
   botón "Activar sonido": hay que pulsarlo una vez. Si ya se activó en esta sesión, basta cualquier
   clic en la página para reanudarlo al cambiar de pantalla. */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const CLAVE = 'sismo_sonido';
  let ctx = null;
  let activo = false;
  let alarmaId = null;
  let t0 = 0;
  let periodoPrevio = -1;
  let alarma = null;

  function recordado() { try { return sessionStorage.getItem(CLAVE) === '1'; } catch (e) { return false; } }
  function recordar() { try { sessionStorage.setItem(CLAVE, '1'); } catch (e) { /* sin almacenamiento: se ignora */ } }

  function pintarBoton() {
    const btn = $('btn-sonido');
    if (!btn) return;
    $('snd-icono-on').hidden = !activo;
    $('snd-icono-off').hidden = activo;
    $('btn-sonido-texto').textContent = activo ? 'Sonido activado' : 'Activar sonido';
    btn.setAttribute('aria-pressed', activo ? 'true' : 'false');
    const necesita = !activo && alarma && alarma.estado === 'pendiente' && alarma.sonora;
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

  async function activar(conPrueba) {
    ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
    await ctx.resume();
    activo = ctx.state === 'running';
    if (activo) { recordar(); if (conPrueba) tono(880, 150); }   // pitido de prueba: confirma que se oye
    pintarBoton();
  }

  /* Patrones parecidos a los del buzzer del equipo: leve = pitido corto espaciado,
     moderado = pitidos más seguidos, fuerte = tono continuo alternado; sin atender = más rápido. */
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
    pintarBoton();
  });

  document.addEventListener('DOMContentLoaded', () => {
    const btn = $('btn-sonido');
    if (btn) btn.addEventListener('click', () => { if (!activo) activar(true); });
    if (recordado()) {   // ya se activó en esta sesión: se reanuda con el primer clic o tecla
      const reanudar = () => { activar(false); document.removeEventListener('pointerdown', reanudar); document.removeEventListener('keydown', reanudar); };
      document.addEventListener('pointerdown', reanudar);
      document.addEventListener('keydown', reanudar);
    }
    pintarBoton();
    setInterval(ciclo, 100);
  });
})();
