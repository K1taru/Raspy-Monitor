"""
CPU performance profile routes — /system/governor  (admin only)
"""
from flask import Blueprint, g, jsonify, request

from core.authentication import audit
from services.hardware import HardwareError, hardware_request
from utils.decorators import admin_required
from utils.logger import ops_log

governor_bp = Blueprint('system_governor', __name__)

_GOVERNOR_PATH   = '/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor'
_AVAILABLE_PATH  = '/sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors'


@governor_bp.route('/governor', methods=['GET', 'POST'])
@admin_required(require_step_up=False)
def cpu_governor():
    if request.method == 'GET':
        try:
            with open(_GOVERNOR_PATH) as f:
                current = f.read().strip()
            with open(_AVAILABLE_PATH) as f:
                available = f.read().strip().split()
            ops_log.debug('Governor GET — current=%s, available=%s', current, available)
            return jsonify({'current': current, 'available': available}), 200
        except (OSError, IOError) as e:
            ops_log.error('Governor GET failed: %s', e)
            return jsonify({'error': 'Governor status unavailable'}), 500

    audit(request.endpoint, g.auth_user['id'])
    data = request.get_json(silent=True)
    governor = data.get('governor') if isinstance(data, dict) else None
    if not isinstance(governor, str) or not governor:
        return jsonify({'error': 'Governor required'}), 400

    try:
        with open(_AVAILABLE_PATH) as f:
            available = f.read().strip().split()
        if governor not in available:
            return jsonify({'error': 'Invalid governor'}), 400

        hardware_request('governor', value=governor)
        ops_log.info('CPU governor changed to "%s"', governor)
        return jsonify({'message': f'Governor set to {governor}'}), 200
    except (OSError, HardwareError) as exc:
        ops_log.error('Failed to set governor: %s', exc)
        return jsonify({'error': 'Hardware operation failed'}), 503
