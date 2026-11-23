"""Inicio y cierre de sesión, y los decoradores de acceso por rol."""
from functools import wraps
from urllib.parse import urlparse

from flask import Blueprint, abort, jsonify, redirect, render_template, request, session, url_for

from dashboard import db, seguridad
from servidor.comun import seguridad as claves

bp = Blueprint("auth", __name__)

MENSAJE_ERROR = "Usuario o clave incorrectos."          # el mismo texto para todo fallo
MENSAJE_BLOQUEO = "Demasiados intentos. Espere unos minutos e intente de nuevo."


def _destino_seguro(destino):
    """Solo se acepta volver a una ruta interna (evita redirecciones a otros sitios)."""
    if not destino:
        return None
    partes = urlparse(destino)
    if partes.scheme or partes.netloc or not destino.startswith("/") or destino.startswith("//"):
        return None
    return destino


def login_requerido(vista):
    @wraps(vista)
    def envoltura(*a, **k):
        if "usuario_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify(error="Sesión no iniciada."), 401
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return vista(*a, **k)
    return envoltura


def admin_requerido(vista):
    @wraps(vista)
    @login_requerido
    def envoltura(*a, **k):
        if session.get("rol") != "administrador":
            if request.path.startswith("/api/"):
                return jsonify(error="Solo el administrador puede hacer esto."), 403
            abort(403)
        return vista(*a, **k)
    return envoltura


@bp.route("/login", methods=["GET", "POST"])
def login():
    if "usuario_id" in session:
        return redirect(url_for("vistas.monitor"))
    error = None
    if request.method == "POST":
        usuario = (request.form.get("usuario") or "").strip().lower()[:32]
        clave = request.form.get("clave") or ""
        ip = request.remote_addr or "?"
        if seguridad.limite_login.bloqueado(("ip", ip), ("usuario", usuario)):
            error = MENSAJE_BLOQUEO
        else:
            with db.conexion_login() as con:
                fila = con.execute("SELECT id, hash_clave, rol FROM usuarios WHERE usuario = %s",
                                   (usuario,)).fetchone()
            ok = claves.verificar(fila[1] if fila else None, clave)   # mismo tiempo exista o no el usuario
            if ok:
                seguridad.limite_login.exito(("ip", ip), ("usuario", usuario))
                session.clear()
                session.permanent = True
                session.update(usuario_id=fila[0], usuario=usuario, rol=fila[2])
                return redirect(_destino_seguro(request.args.get("next")) or url_for("vistas.monitor"))
            seguridad.limite_login.fallo(("ip", ip), ("usuario", usuario))
            error = MENSAJE_ERROR
    return render_template("login.html", error=error), (401 if error else 200)


@bp.route("/salir", methods=["POST"])
def salir():
    session.clear()
    return redirect(url_for("auth.login"))
