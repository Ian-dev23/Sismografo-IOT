"""Medidas básicas del dashboard: CSRF, cabeceras HTTP y límite de intentos de login."""
import hmac
import secrets
import threading
import time

from flask import abort, jsonify, request, session

METODOS_ESCRITURA = ("POST", "PUT", "PATCH", "DELETE")

# Sin scripts ni estilos en línea: todo sale de /static. Las imágenes data: no se usan.
CSP = ("default-src 'self'; img-src 'self'; style-src 'self'; script-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


def token_csrf():
    """Token de la sesión actual (se crea la primera vez que se pide)."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def _verificar_csrf():
    if request.method not in METODOS_ESCRITURA:
        return
    enviado = request.headers.get("X-CSRF-Token") or request.form.get("csrf") or ""
    esperado = session.get("csrf", "")
    if not esperado or not hmac.compare_digest(enviado, esperado):
        if request.path.startswith("/api/"):
            return jsonify(error="Sesión vencida o petición no válida. Recargue la página."), 400
        abort(400)


def _cabeceras(respuesta):
    respuesta.headers["Content-Security-Policy"] = CSP
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["X-Frame-Options"] = "DENY"
    respuesta.headers["Referrer-Policy"] = "same-origin"
    if not request.path.startswith("/static/"):
        respuesta.headers["Cache-Control"] = "no-store"     # datos en vivo: nunca desde la caché
    return respuesta


def iniciar(app):
    app.before_request(_verificar_csrf)
    app.after_request(_cabeceras)
    app.jinja_env.globals["token_csrf"] = token_csrf


class LimiteIntentos:
    """Bloquea el login tras demasiados fallos seguidos (en memoria; se reinicia con el servicio)."""

    def __init__(self, maximo=5, ventana_s=300):
        self.maximo, self.ventana_s = maximo, ventana_s
        self._fallos = {}
        self._lock = threading.Lock()

    def _vigentes(self, clave, ahora):
        lista = [t for t in self._fallos.get(clave, []) if ahora - t < self.ventana_s]
        self._fallos[clave] = lista
        return lista

    def bloqueado(self, *claves):
        ahora = time.monotonic()
        with self._lock:
            return any(len(self._vigentes(c, ahora)) >= self.maximo for c in claves)

    def fallo(self, *claves):
        ahora = time.monotonic()
        with self._lock:
            for c in claves:
                self._vigentes(c, ahora).append(ahora)

    def exito(self, *claves):
        with self._lock:
            for c in claves:
                self._fallos.pop(c, None)


limite_login = LimiteIntentos()
