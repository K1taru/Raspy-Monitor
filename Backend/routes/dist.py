"""
Frontend static file serving — catch-all for the built React SPA.
"""
import os
from flask import Blueprint, send_from_directory, jsonify
from datetime import datetime
import sqlite3

from core.config import hardware_controls_enabled
from database import db_connection
from services.hardware import hardware_available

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


@frontend_bp.route('/ready', methods=['GET'])
def readiness():
    if not os.path.isfile(os.path.join(_FRONTEND_DIR, 'index.html')):
        return jsonify({'status': 'unavailable'}), 503
    try:
        with db_connection() as conn:
            conn.execute('SELECT id FROM users LIMIT 1').fetchone()
    except (OSError, sqlite3.Error):
        return jsonify({'status': 'unavailable'}), 503
    return jsonify({'status': 'ready'})


@frontend_bp.route('/capabilities', methods=['GET'])
def capabilities():
    return jsonify({'hardware_controls': hardware_controls_enabled() and hardware_available()})


@frontend_bp.route('/', defaults={'path': ''})
@frontend_bp.route('/<path:path>')
def serve_frontend(path):
    target = os.path.join(_FRONTEND_DIR, path)
    if path and os.path.isfile(target):
        return send_from_directory(_FRONTEND_DIR, path)
    return send_from_directory(_FRONTEND_DIR, 'index.html')
