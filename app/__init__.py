import os

from flask import Flask

from . import config, db, i18n, routes


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config)
    app.config["DATABASE"] = os.path.join(app.instance_path, "interviews.sqlite")
    if test_config:
        app.config.update(test_config)

    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)

    db.init_app(app)
    i18n.init_app(app)
    app.register_blueprint(routes.bp)
    return app
