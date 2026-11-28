"""Saved fan curve and short lived hardware override requests."""
import threading
import time

from database import db_connection
from services.hardware import HardwareError, hardware_request
from services.metrics import get_cpu_temperature
from utils.logger import ops_log

_fan_mode = 'auto'
_last_manual_speed = 50
_mode_lock = threading.Lock()
MIN_SPEED = 30

DEFAULT_CURVE: list[dict[str, int]] = [
    {'temp': 30, 'speed': 0},
    {'temp': 33, 'speed': 20},
    {'temp': 36, 'speed': 40},
    {'temp': 39, 'speed': 60},
    {'temp': 42, 'speed': 80},
    {'temp': 45, 'speed': 100},
]


def get_curve() -> list[dict[str, int]]:
    """Return the saved curve from DB, or the built-in default."""
    try:
        with db_connection() as conn:
            rows = conn.execute(
                'SELECT temp, speed FROM fan_curve ORDER BY temp ASC'
            ).fetchall()
            if rows:
                return [{'temp': r['temp'], 'speed': r['speed']} for r in rows]
    except Exception as e:
        ops_log.error('Failed to read fan curve: %s', e)
    return [dict(p) for p in DEFAULT_CURVE]


def set_curve(points: list[dict[str, int]]) -> None:
    """Validate and persist a new fan curve (1–10 points)."""
    if not 1 <= len(points) <= 10:
        raise ValueError('Curve must have 1–10 points')
    for p in points:
        if not isinstance(p, dict) or type(p.get('temp')) is not int or type(p.get('speed')) is not int:
            raise ValueError('Curve points require integer temperature and speed')
        t, s = p['temp'], p['speed']
        if not (0 <= t <= 110 and 0 <= s <= 100):
            raise ValueError(f'Out of range: temp={t}, speed={s}')
    with db_connection() as conn:
        conn.execute('DELETE FROM fan_curve')
        for p in points:
            conn.execute(
                'INSERT INTO fan_curve (temp, speed) VALUES (?, ?)',
                (int(p['temp']), int(p['speed'])),
            )
    ops_log.info('Fan curve saved (%d points)', len(points))


# ── Interpolation ────────────────────────────────────────────────────────────

def interpolate_speed(temp: float, curve: list[dict[str, int]]) -> int:
    """Linear-interpolate fan speed (0–100 %) for the given temperature."""
    if not curve:
        return 50
    curve = sorted(curve, key=lambda p: p['temp'])
    if temp <= curve[0]['temp']:
        return curve[0]['speed']
    if temp >= curve[-1]['temp']:
        return curve[-1]['speed']
    for i in range(len(curve) - 1):
        t1, s1 = curve[i]['temp'], curve[i]['speed']
        t2, s2 = curve[i + 1]['temp'], curve[i + 1]['speed']
        if t1 <= temp <= t2:
            ratio = (temp - t1) / (t2 - t1) if t2 != t1 else 0
            return round(s1 + ratio * (s2 - s1))
    return curve[-1]['speed']


def get_fan_settings():
    with _mode_lock:
        return {'mode': _fan_mode, 'manualSpeed': _last_manual_speed}


def _apply(mode, manual_speed):
    speed = manual_speed
    if mode == 'auto':
        temperature = get_cpu_temperature()
        if temperature is None or temperature <= 0:
            raise HardwareError('CPU temperature is unavailable')
        speed = interpolate_speed(temperature, get_curve())
    elif mode == 'turbo':
        speed = 100

    hardware_request('fan_set', value=(max(MIN_SPEED, speed) * 255 + 50) // 100)


def update_fan_settings(mode=None, speed=None):
    global _fan_mode, _last_manual_speed
    with _mode_lock:
        mode = _fan_mode if mode is None else mode
        if mode not in ('auto', 'manual', 'turbo'):
            raise ValueError('Invalid fan mode')
        if speed is not None and (
            mode != 'manual' or type(speed) is not int or not MIN_SPEED <= speed <= 100
        ):
            raise ValueError('Manual fan speed must be between 30% and 100%')
        manual_speed = _last_manual_speed if speed is None else speed
        _apply(mode, manual_speed)
        _fan_mode, _last_manual_speed = mode, manual_speed


def _control_loop():
    previous_error = None
    while True:
        with _mode_lock:
            try:
                _apply(_fan_mode, _last_manual_speed)
                if previous_error:
                    ops_log.info('Raspy Monitor resumed fan control')
                previous_error = None
            except HardwareError as exc:
                if str(exc) != previous_error:
                    ops_log.warning('Fan override unavailable: %s', exc)
                    try:
                        hardware_request('fan_release')
                    except HardwareError:
                        pass  # The hardware service expires the lease independently.
                previous_error = str(exc)
        time.sleep(2)


def start_fan_controller():
    threading.Thread(target=_control_loop, daemon=True, name='fan-controller').start()
