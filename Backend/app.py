#!/usr/bin/env python3
"""Raspy Monitor application factory."""
import os

if __name__ == '__main__':
    os.umask(0o077)

from core.config import hardware_controls_enabled, init_app, load_environment

load_environment()

from flask import Flask
from core.extensions import jwt, limiter
from core.security import install_http_security
from database import init_db
from routes.auth import auth_bp
from routes.camera import camera_bp
from routes.metrics import metrics_bp
from routes.system import system_bp
from routes.dist import frontend_bp
from routes.cicd import cicd_bp
from services.cicd import GitHubMonitor
from services.metrics import start_collector
from services.fan_curve import start_fan_controller


def create_app(overrides=None):
    app = Flask(__name__)
    init_app(app, overrides)
    app.config['PORT'] = int(os.environ.get('PORT', '8001'))
    install_http_security(app)
    jwt.init_app(app)
    limiter.init_app(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(camera_bp)
    app.register_blueprint(metrics_bp)
    app.register_blueprint(system_bp)
    app.register_blueprint(cicd_bp)
    app.register_blueprint(frontend_bp)

    init_db()
    monitor = app.extensions['cicd_monitor'] = GitHubMonitor()
    if app.config['START_BACKGROUND']:
        start_collector()
        monitor.start()
        if hardware_controls_enabled():
            start_fan_controller()
    return app


if __name__ == '__main__':
    from waitress import serve

    app = create_app()
    serve(app, host='127.0.0.1', port=app.config['PORT'], threads=4,
          clear_untrusted_proxy_headers=True, max_request_body_size=16 * 1024)
