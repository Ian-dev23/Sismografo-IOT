"""Dashboard web del sismógrafo (Flask). Solo para escritorio, en español."""
from datetime import timedelta

from flask import Flask, render_template

from dashboard import auth, api, db, iconos, seguridad, vistas
from servidor.comun import config, tiempo


def crear_app(ajustes=None):
    app = Flask(__name__)
    clave = config.entorno("FLASK_CLAVE_SECRETA", obligatorio=True)
    if len(clave) < 24:
        raise config.ConfigError("FLASK_CLAVE_SECRETA debe tener al menos 24 caracteres.")
    app.config.update(
        SECRET_KEY=clave,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        # En una red local sin HTTPS la cookie "Secure" no funcionaría; se activa con COOKIE_SEGURA=1.
        SESSION_COOKIE_SECURE=config.entorno("COOKIE_SEGURA", "0") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    app.config.update(ajustes or {})

    seguridad.iniciar(app)
    iconos.iniciar(app)
    app.teardown_appcontext(db.cerrar)
    for modulo in (auth, api, vistas):
        app.register_blueprint(modulo.bp)

    app.jinja_env.filters["hora"] = lambda d: tiempo.a_panama(d).strftime("%H:%M:%S") if d else "—"
    app.jinja_env.filters["fecha_hora"] = lambda d: tiempo.a_panama(d).strftime("%d/%m/%Y %H:%M:%S") if d else "—"
    app.jinja_env.globals["DISPOSITIVO"] = config.DISPOSITIVO_ID
    app.jinja_env.filters["nivel_txt"] = lambda n: "MEDIO" if n == "MODERADO" else n      # nombre que se muestra
    app.jinja_env.filters["g"] = lambda v: ("%.3f" % v).replace(".", ",") if isinstance(v, (int, float)) else "—"
    app.jinja_env.filters["seg"] = lambda v: ("%.1f" % v).replace(".", ",") + "\u00a0s" if isinstance(v, (int, float)) else "—"
    app.jinja_env.filters["quien"] = lambda p: ("—" if not p else "botón físico" if p == "boton" else "panel web" if p == "web"
                                                 else p.replace("web:", "") + " (panel web)")

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def error_http(e):
        return render_template("error.html", codigo=e.code, titulo={
            400: "Petición no válida", 403: "Sin permiso", 404: "Página no encontrada",
            413: "Petición demasiado grande"}[e.code]), e.code

    return app
