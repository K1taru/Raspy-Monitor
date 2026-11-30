"""Authenticated deployment observations and a fixed, verified pull action."""

import subprocess

from flask import Blueprint, current_app, g, jsonify, request
from flask_jwt_extended import jwt_required

from core.authentication import audit
from core.extensions import limiter
from core.security import error
from routes.dist import is_ready
from services import cicd
from services.cicd_projects import RASPY_NAME, projects
from utils.decorators import admin_required


cicd_bp = Blueprint('cicd', __name__, url_prefix='/cicd')


@cicd_bp.get('/status')
@jwt_required()
def status():
    registered = projects()
    project = registered.get(request.args.get('project', RASPY_NAME))
    if project is None:
        return error('unknown_project', 'This project is no longer registered', 404)
    monitor = current_app.extensions['cicd_monitor']
    monitor.ensure_initial(project)
    return jsonify(
        repository=project.repository, workflow=project.workflow, projects=list(registered),
        allow_pull=current_app.config['PRODUCTION'] and project.allow_pull,
        github=monitor.snapshot(project),
        pi=cicd.pi_snapshot(project, is_ready),
    )


@cicd_bp.post('/check')
@limiter.limit('15/minute')
@admin_required(require_step_up=False)
def check_for_release():
    project = projects().get(request.args.get('project', RASPY_NAME))
    if project is None:
        return error('unknown_project', 'This project is no longer registered', 404)
    if not current_app.config['PRODUCTION'] or not project.allow_pull or project.root is None:
        return error('pull_unavailable', 'The Pi pull service is unavailable', 503)
    try:
        cicd.systemctl('--no-block', 'start', project.pull_unit)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return error('pull_unavailable', 'Could not confirm the release check was queued', 503)
    audit(f'cicd.pull_queued.{project.name}', g.auth_user['id'])
    return jsonify(message='Release check requested. Watch the Pi status for the result.'), 202
