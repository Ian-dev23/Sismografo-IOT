/* Pantalla Control (P5): envía comandos al equipo y muestra "Enviado…" hasta que responde.
   Si el equipo está sin conexión, los controles se deshabilitan. */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const ESTADOS = { aplicado: 'Aplicado ✔', enviado: 'Enviado…', rechazado: 'Rechazado', sin_respuesta: 'Sin respuesta' };
  let enLinea = true;

  function error(texto) {
    const e = $('c-error');
    e.hidden = !texto;
    e.querySelector('span').textContent = texto || '';
  }

  async function refrescarComandos() {
    try {
      const r = await fetch('/api/comandos', { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();
      const tb = $('lista-comandos');
      tb.textContent = '';
      if (!d.comandos.length) { const tr = document.createElement('tr'), td = document.createElement('td'); td.colSpan = 4; td.textContent = 'Aún no se han enviado comandos.'; tr.append(td); tb.append(tr); }
      d.comandos.forEach((c) => {
        const tr = document.createElement('tr');
        [c.ts_envio.slice(11, 19), c.cmd, c.usuario, ESTADOS[c.estado] || c.estado].forEach((t) => { const td = document.createElement('td'); td.textContent = t; tr.append(td); });
        tb.append(tr);
      });
    } catch (e) { /* se reintenta */ }
  }

  function mostrar(fb) {
    return (texto, final) => { fb.textContent = texto; if (final) { refrescarComandos(); setTimeout(() => { fb.textContent = ''; }, 6000); } };
  }

  function aplicarConexion(d) {
    enLinea = d.equipo.estado === 'EN_LINEA';
    $('c-offline').hidden = enLinea;
    document.querySelectorAll('.controles').forEach((el) => { el.disabled = !enLinea; });
    $('c-confirmar').disabled = !enLinea || !(d.alarma && d.alarma.estado === 'pendiente');
  }

  document.addEventListener('sismo:estado', (e) => aplicarConexion(e.detail));

  document.addEventListener('DOMContentLoaded', () => {
    $('form-config').addEventListener('submit', (ev) => {
      ev.preventDefault();
      const v = (id) => parseFloat(String($(id).value).replace(',', '.'));
      const leve = v('c-leve'), moderado = v('c-mod'), fuerte = v('c-fue'), dur = v('c-dur');
      if ([leve, moderado, fuerte, dur].some((x) => Number.isNaN(x))) return error('Complete los cuatro valores con números.');
      if (!(leve > 0 && leve < moderado && moderado < fuerte)) return error('Debe cumplirse leve < moderado < fuerte.');
      if (fuerte > 2) return error('El umbral fuerte no puede pasar de 2 g.');
      if (!(dur >= 0.5 && dur <= 30)) return error('La duración mínima debe estar entre 0,5 y 30 segundos.');
      error('');
      window.Sismo.ordenar({ cmd: 'config', leve, moderado, fuerte, duracion_min_s: dur }, mostrar($('c-fb')));
    });

    const interruptor = (id, cuerpo) => $(id).addEventListener('change', (e) => {
      const caja = e.target, nuevo = caja.checked;
      window.Sismo.ordenar(cuerpo(nuevo), (texto, final) => {
        $('c-fb2').textContent = texto;
        if (final) {
          if (!texto.startsWith('Aplicado')) caja.checked = !nuevo;      // si no se aplicó, vuelve al valor anterior
          refrescarComandos(); setTimeout(() => { $('c-fb2').textContent = ''; }, 6000);
        }
      });
    });
    interruptor('c-noche', (on) => ({ cmd: 'modo', valor: on ? 'noche' : 'normal' }));
    interruptor('c-armado', (on) => ({ cmd: on ? 'armar' : 'desarmar' }));

    const dlg = $('dlg-calibrar');
    $('c-calibrar').addEventListener('click', () => dlg.showModal());
    $('dlg-cancelar').addEventListener('click', () => dlg.close());
    $('dlg-aceptar').addEventListener('click', () => { dlg.close(); window.Sismo.ordenar({ cmd: 'calibrar' }, mostrar($('c-fb3'))); });
    $('c-confirmar').addEventListener('click', () => window.Sismo.ordenar({ cmd: 'confirmar' }, mostrar($('c-fb3'))));
    setInterval(refrescarComandos, 3000);
  });
})();
