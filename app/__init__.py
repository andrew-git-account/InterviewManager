import os
import secrets

from flask import Flask

from . import (
    admin,
    auth,
    availability,
    conduct,
    config,
    db,
    hr_candidates,
    i18n,
    interviews,
    routes,
    users,
)


def _load_secret_key(instance_path):
    """Use a persisted random key so sessions cannot be forged with a well-known default."""
    path = os.path.join(instance_path, "secret_key")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    key = secrets.token_hex(32)
    with open(path, "w", encoding="utf-8") as f:
        f.write(key)
    return key


def database_path(instance_path):
    """The database file: instance/interviews.sqlite unless INTERVIEW_DATABASE names another one.

    SP-025: on Azure App Service the file lives on the persistent /home storage, because the
    folder the code runs from is rebuilt on every start.
    """
    return os.environ.get("INTERVIEW_DATABASE") or os.path.join(instance_path, "interviews.sqlite")


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config)
    app.config["DATABASE"] = database_path(app.instance_path)
    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(app.config["DATABASE"])), exist_ok=True)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = _load_secret_key(app.instance_path)

    db.init_app(app)
    i18n.init_app(app)
    auth.init_app(app)
    admin.init_app(app)
    app.register_blueprint(users.bp)
    app.register_blueprint(availability.bp)
    app.register_blueprint(interviews.bp)
    app.register_blueprint(hr_candidates.bp)
    app.register_blueprint(conduct.bp)
    app.register_blueprint(routes.bp)
    return app
