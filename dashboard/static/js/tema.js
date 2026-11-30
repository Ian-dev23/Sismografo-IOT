/* Tema claro u oscuro. Se carga en <head> sin "defer" para aplicar el tema antes de pintar la página
   (así no hay un destello del tema claro al usar el oscuro). El claro es el predeterminado. */
(function () {
  'use strict';
  const CLAVE = 'sismo-tema';
  const raiz = document.documentElement;

  function guardado() {
    try { return localStorage.getItem(CLAVE); } catch (e) { return null; }
  }

  function aplicar(tema) {
    if (tema === 'oscuro') raiz.dataset.tema = 'oscuro'; else delete raiz.dataset.tema;
  }

  aplicar(guardado());

  function pintarBoton() {
    const b = document.getElementById('btn-tema');
    if (!b) return;
    const oscuro = raiz.dataset.tema === 'oscuro';
    b.querySelector('[data-tema-icono="luna"]').hidden = oscuro;
    b.querySelector('[data-tema-icono="sol"]').hidden = !oscuro;
    const texto = oscuro ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro';
    b.setAttribute('aria-label', texto);
    b.title = texto;
  }

  document.addEventListener('DOMContentLoaded', () => {
    pintarBoton();
    const b = document.getElementById('btn-tema');
    if (!b) return;
    b.addEventListener('click', () => {
      const nuevo = raiz.dataset.tema === 'oscuro' ? 'claro' : 'oscuro';
      aplicar(nuevo);
      try { localStorage.setItem(CLAVE, nuevo); } catch (e) { /* sin almacenamiento: solo dura esta página */ }
      pintarBoton();
      // Las gráficas leen los colores del tema al dibujarse: se redibujan con los nuevos.
      window.dispatchEvent(new Event('resize'));
      if (window.MiniGraficas) window.MiniGraficas.cargar();
    });
  });
})();
