"""Validate effective Compose config, then emit the images to retain."""
import json
from pathlib import Path
import re
import sys


def require(value, message):
    if not value:
        raise SystemExit(message)


image, data = sys.argv[1:]
data = Path(data).resolve()
config = json.load(sys.stdin)
images = set()
for name, service in config['services'].items():
    reference = service.get('image', '')
    require(re.fullmatch(r'[^\s]+@sha256:[0-9a-f]{64}', reference), f'{name}: digest required')
    require(not any(service.get(key) for key in (
        'build', 'privileged', 'devices', 'device_cgroup_rules', 'cap_add',
        'security_opt', 'network_mode', 'pid', 'ipc', 'volumes_from',
    )), f'{name}: unsafe or unsupported Compose options')
    for port in service.get('ports', []):
        require(port.get('host_ip') == '127.0.0.1', f'{name}: published ports must bind to 127.0.0.1')
    for mount in service.get('volumes', []):
        if mount.get('type') == 'bind':
            require(Path(mount['source']).resolve().is_relative_to(data), f'{name}: bind mounts must stay in app data')
    images.add(reference)
for name, network in config.get('networks', {}).items():
    require(not network.get('external') and not network.get('driver_opts')
            and network.get('driver', 'bridge') == 'bridge', f'{name}: isolated bridge required')
for name, volume in config.get('volumes', {}).items():
    require(not volume.get('external') and not volume.get('driver_opts')
            and volume.get('driver', 'local') == 'local', f'{name}: unsupported volume driver/options')
require(image in images, 'Compose must use the exact built application digest')
print(*sorted(images), sep='\n')
