"""Talk to the local hardware service without raising app privileges."""
import json
import socket

_SOCKET_PATH = '/run/raspy-monitor-hardware.sock'


class HardwareError(RuntimeError):
    pass


def hardware_request(operation, **values):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as client:
            client.settimeout(3)
            client.connect(_SOCKET_PATH)
            client.sendall(json.dumps({'op': operation, **values}).encode())
            reply = json.loads(client.recv(4096))
    except (OSError, ValueError) as exc:
        raise HardwareError('Hardware service is unavailable') from exc
    if not isinstance(reply, dict) or type(reply.get('ok')) is not bool:
        raise HardwareError('Invalid reply from the hardware service')
    if not reply['ok']:
        raise HardwareError(str(reply.get('error', 'Hardware operation failed')))
    result = reply.get('result')
    if not isinstance(result, dict):
        raise HardwareError('Invalid reply from the hardware service')
    return result


def hardware_available():
    try:
        hardware_request('status')
    except HardwareError:
        return False
    return True
