"""Authenticated deployment observations and a fixed, verified pull action."""

import subprocess

from flask import Blueprint, current_app, jsonify
from flask_jwt_extended import jwt_required

from core.extensions import limiter
from core.security import error
from routes.dist import is_ready
from services import cicd
from utils.decorators import admin_required


cicd_bp = Blueprint('cicd', __name__, url_prefix='/cicd')


@cicd_bp.get('/status')
@jwt_required()
def status():
    return jsonify(
        repository=cicd.REPOSITORY,
        github=current_app.extensions['cicd_monitor'].snapshot(),
        pi=cicd.pi_snapshot(is_ready),
    )


@cicd_bp.post('/check')
@limiter.shared_limit('15/minute', scope='step_up_ip')
@admin_required
def check_for_release():
    if not current_app.config['PRODUCTION'] or cicd.deployment_root() is None:
        return error('pull_unavailable', 'The Pi pull service is unavailable', 503)
    try:
        cicd.systemctl('--no-block', 'start', cicd.PULL_SERVICE)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return error('pull_unavailable', 'Could not confirm the release check was queued', 503)
    return jsonify(message='Release check requested. Watch the Pi status for the result.'), 202
