/* Pantalla Equipo (P6): se actualiza cada 5 s sin recargar la página entera.
   Antes usaba <meta http-equiv="refresh">, que recarga todo, pierde el scroll y reinicia los lectores de
   pantalla (WCAG, técnica de fallo F41). Ahora se pide la misma página y solo se reemplaza su contenido. */
(function () {
  'use strict';

  async function refrescar() {
    try {
      const r = await fetch(location.href, { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) return;
      const doc = new DOMParser().parseFromString(await r.text(), 'text/html');
      const nuevo = doc.getElementById('vista-equipo');
      const actual = document.getElementById('vista-equipo');
      if (nuevo && actual) actual.replaceWith(document.importNode(nuevo, true));   // si la sesión expiró, no hay vista: se deja como está
    } catch (e) { /* sin conexión con el servidor: se reintenta */ }
  }

  document.addEventListener('DOMContentLoaded', () => setInterval(refrescar, 5000));
})();
