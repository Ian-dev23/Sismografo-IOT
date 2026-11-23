/* Estado en vivo: barra superior, banner de alarma y envío de comandos.
   Consulta /api/estado cada segundo y avisa a las demás partes con el evento "sismo:estado".
   Todo texto que viene del servidor se inserta con textContent (nunca como HTML). */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const csrf = () => document.querySelector('meta[name="csrf"]').content;
  const esAdmin = document.body.dataset.rol === 'administrador';
  const fmt = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 3, maximumFractionDigits: 3 });
  const hhmm = (iso) => (iso ? iso.slice(11, 16) : '—');
  const mmss = (s) => String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
  const NIVELES = ['reposo', 'leve', 'moderado', 'fuerte', 'sin-conexion'];

  // Solo se escribe si cambió: así los lectores de pantalla no repiten el aviso cada segundo.
  function texto(el, valor) { if (el.textContent !== valor) el.textContent = valor; }

  function clase(el, prefijo, valor) {
    NIVELES.forEach((n) => el.classList.remove(prefijo + n));
    el.classList.add(prefijo + valor);
  }

  // ---------------------------------------------------------------- barra superior
  function pintarEquipo(d) {
    const chip = $('chip-equipo'), e = d.equipo;
    const enLinea = e.estado === 'EN_LINEA';
    clase(chip, 'nivel-', enLinea ? 'reposo' : 'sin-conexion');
    $('chip-icono-linea').hidden = !enLinea;
    $('chip-icono-corte').hidden = enLinea;
    texto($('chip-equipo-texto'), enLinea ? 'EN LÍNEA'
      : e.estado === 'SIN_CONEXION' ? 'SIN CONEXIÓN desde ' + hhmm(e.desde)
      : 'SIN DATOS' + (e.desde ? ' desde ' + hhmm(e.desde) : ''));
    const partes = [d.dispositivo];
    if (e.rssi_dbm !== null) partes.push('RSSI ' + e.rssi_dbm + ' dBm');
    if (e.actualizado_hace_s !== null) partes.push('actualizado hace ' + e.actualizado_hace_s + ' s');
    $('chip-equipo-detalle').textContent = partes.join(' · ');

    const noche = d.modo === 'noche';
    $('chip-modo-icono-sol').hidden = noche;
    $('chip-modo-icono-luna').hidden = !noche;
    $('chip-modo-texto').textContent = 'Modo ' + (noche ? 'NOCHE' : 'NORMAL') + ' · ' + (d.armado ? 'ARMADO' : 'DESARMADO');
  }

  function servidorCaido() {
    const chip = $('chip-equipo');
    clase(chip, 'nivel-', 'sin-conexion');
    $('chip-icono-linea').hidden = true;
    $('chip-icono-corte').hidden = false;
    texto($('chip-equipo-texto'), 'SIN RESPUESTA DEL SERVIDOR');
    $('chip-equipo-detalle').textContent = 'reintentando…';
  }

  // ---------------------------------------------------------------- banner de alarma
  function pintarBanner(a, modo) {
    const b = $('banner');
    if (!a) { b.hidden = true; b.className = 'banner'; return; }
    const nivel = a.nivel.toLowerCase();
    const silencioso = !a.sonora;
    b.hidden = false;
    b.className = 'banner ' + (a.confirmada ? 'banner-confirmada' : silencioso ? 'banner-silencio' : 'banner-' + nivel);
    if (a.escalada && !a.confirmada) b.classList.add('sin-atender');
    b.querySelectorAll('[data-icono-nivel]').forEach((el) => { el.hidden = el.dataset.iconoNivel !== a.nivel; });

    let titulo, detalle = mmss(a.segundos) + ' · Pico ' + fmt.format(a.pico_max_g) + ' g · Modo ' + modo;
    if (a.confirmada) {
      titulo = 'CONFIRMADA · ' + a.nivel;
      const quien = a.confirmado_por === 'boton' ? 'botón físico' : a.confirmado_por.replace(/^web:/, '') + ' (panel web)';
      detalle = 'Confirmada por ' + quien + ' · ' + detalle;
    } else if (a.escalada) {
      titulo = 'SIN ATENDER · ALARMA ' + a.nivel;
    } else if (silencioso) {
      titulo = 'Evento ' + a.nivel + ' registrado en silencio';
    } else {
      titulo = 'ALARMA ' + a.nivel;
    }
    texto($('banner-titulo'), titulo);
    $('banner-detalle').textContent = detalle;
    const botones = ['btn-confirmar', 'btn-silenciar60'].map($).filter(Boolean);
    botones.forEach((x) => { x.disabled = a.confirmada; });
  }

  // ---------------------------------------------------------------- comandos (solo administrador)
  async function enviarComando(cuerpo) {
    const r = await fetch('/api/comando', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf() },
      body: JSON.stringify(cuerpo),
    });
    const datos = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(datos.error || 'No se pudo enviar el comando.');
    return datos.id;
  }

  /* Sigue un comando hasta que el equipo responde. Llama a alCambiar(texto, final). */
  async function seguirComando(id, alCambiar) {
    alCambiar('Enviado…', false);
    for (let i = 0; i < 40; i++) {
      await new Promise((ok) => setTimeout(ok, 500));
      const r = await fetch('/api/comando/' + id, { credentials: 'same-origin' });
      if (!r.ok) continue;
      const c = await r.json();
      if (c.estado === 'aplicado') return alCambiar('Aplicado ✔ ' + hhmm(c.ts_ack), true);
      if (c.estado === 'rechazado') return alCambiar('El equipo rechazó el comando', true);
      if (c.estado === 'sin_respuesta') return alCambiar('Sin respuesta del equipo', true);
    }
    alCambiar('Sin respuesta del equipo', true);
  }

  async function ordenar(cuerpo, alCambiar) {
    try { await seguirComando(await enviarComando(cuerpo), alCambiar); }
    catch (e) { alCambiar(e.message, true); }
  }

  function enlazarBanner() {
    if (!esAdmin) return;
    const fb = $('banner-feedback');
    const mostrar = (texto) => { fb.textContent = texto; };
    $('btn-confirmar').addEventListener('click', () => ordenar({ cmd: 'confirmar' }, mostrar));
    $('btn-silenciar60').addEventListener('click', () => {
      window.Sismo.silenciarSonido(60);     // el sonido del navegador también se apaga 60 s
      ordenar({ cmd: 'silenciar' }, mostrar);
    });
  }

  // ---------------------------------------------------------------- ciclo de consulta
  async function consultar() {
    try {
      const r = await fetch('/api/estado', { credentials: 'same-origin', cache: 'no-store' });
      if (r.status === 401) { window.location.href = '/login'; return; }
      if (!r.ok) throw new Error('estado ' + r.status);
      const d = await r.json();
      pintarEquipo(d);
      pintarBanner(d.alarma, d.modo);
      document.dispatchEvent(new CustomEvent('sismo:estado', { detail: d }));
    } catch (e) {
      servidorCaido();
    }
  }

  window.Sismo = Object.assign(window.Sismo || {}, { csrf, enviarComando, seguirComando, ordenar, hhmm, fmt });
  document.addEventListener('DOMContentLoaded', () => { enlazarBanner(); consultar(); setInterval(consultar, 1000); });
})();
