"""Fan status and controls for dashboard administrators."""
from typing import Any, cast
from flask import Blueprint, g, jsonify, request

from core.authentication import audit
from services.fan_curve import get_curve, get_fan_settings, set_curve, update_fan_settings
from services.hardware import HardwareError, hardware_request
from utils.decorators import admin_required

fan_bp = Blueprint('system_fan', __name__)


@fan_bp.route('/fan', methods=['GET', 'POST'])
@admin_required(require_step_up=False)
def fan_control():
    if request.method == 'GET':
        try:
            status = hardware_request('fan_status')
        except HardwareError:
            status = {'available': False, 'message': 'Fan status unavailable'}
        settings = get_fan_settings()
        if not status.get('override_active'):
            settings['mode'] = 'kernel'
        return jsonify({**status, **settings})

    audit(request.endpoint, g.auth_user['id'])
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data.keys() & {'mode', 'speed'}:
        return jsonify({'error': 'Fan mode or speed required'}), 400
    try:
        update_fan_settings(data.get('mode'), data.get('speed'))
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    except HardwareError:
        return jsonify({'error': 'Hardware operation failed'}), 503
    return jsonify({'message': 'Fan settings updated'})


@fan_bp.route('/fan/curve', methods=['GET', 'POST'])
@admin_required(require_step_up=False)
def fan_curve_endpoint():
    if request.method == 'GET':
        return jsonify({'points': get_curve()}), 200

    audit(request.endpoint, g.auth_user['id'])
    raw_data = request.get_json(silent=True)
    data = cast(dict[str, Any], raw_data) if isinstance(raw_data, dict) else {}
    points = data.get('points')
    if not isinstance(points, list):
        return jsonify({'error': 'points array required'}), 400

    try:
        set_curve(points)
        return jsonify({'message': 'Fan curve updated'}), 200
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
