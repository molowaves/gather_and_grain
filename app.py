from flask import Flask
from flask_migrate import Migrate
from extensions import db

from views import bp

def create_app(config='config.py'):
    app = Flask(__name__)
    app.config.from_pyfile(config)
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("Set SECRET_KEY before starting the application.")
    db.init_app(app)
    # Register model tables before Flask-Migrate reads SQLAlchemy metadata.
    import models

    migrate = Migrate(app, db)
    app.register_blueprint(bp)
    return app

app = create_app()