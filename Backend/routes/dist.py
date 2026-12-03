"""
Frontend static file serving — catch-all for the built React SPA.
"""
import os
from flask import Blueprint, abort, current_app, send_from_directory, jsonify
from datetime import datetime
import sqlite3

from core.config import hardware_controls_enabled
from database import db_connection
from services.hardware import hardware_available
from database.db import DB_PATH
from core.authentication import redis_client
from redis.exceptions import RedisError
from flask_jwt_extended import jwt_required

frontend_bp = Blueprint('frontend', __name__)

_FRONTEND_DIR = os.path.abspath(
    os.environ.get(
        'FRONTEND_DIR',
        os.path.join(os.path.dirname(__file__), '../../Frontend/dist'),
    )
)


@frontend_bp.route('/health', methods=['GET'])
def health_check():
    return jsonify({'status': 'healthy', 'timestamp': datetime.now().isoformat()}), 200


def is_ready():
    if not os.path.isfile(os.path.join(_FRONTEND_DIR, 'index.html')) or not os.path.isfile(DB_PATH):
        return False
    try:
        with db_connection() as conn:
            conn.execute('SELECT id FROM users LIMIT 1').fetchone()
        url = current_app.config['REDIS_URL']
        if url:
            redis_client(url).ping()
    except (OSError, sqlite3.Error, RedisError):
        return False
    return True


@frontend_bp.route('/ready', methods=['GET'])
def readiness():
    if not is_ready():
        return jsonify({'status': 'unavailable'}), 503
    return jsonify({'status': 'ready'})


@frontend_bp.route('/capabilities', methods=['GET'])
@jwt_required()
def capabilities():
    return jsonify({'hardware_controls': hardware_controls_enabled() and hardware_available()})


@frontend_bp.route('/', defaults={'path': ''})
@frontend_bp.route('/<path:path>')
def serve_frontend(path):
    if path.split('/')[0] in {'auth', 'metrics', 'system', 'processes', 'cicd', 'camera'}:
        abort(404)
    target = os.path.join(_FRONTEND_DIR, path)
    if path and os.path.isfile(target):
        return send_from_directory(_FRONTEND_DIR, path)
    return send_from_directory(_FRONTEND_DIR, 'index.html')
