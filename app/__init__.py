from flask import Flask
import firebase_admin
from firebase_admin import credentials


def create_app():
    app = Flask(__name__)
    app.secret_key = 'clave_secreta_para_sesiones'

    from .routes import bp as routes_bp
    app.register_blueprint(routes_bp)

    return app
