#!/usr/bin/env python3
"""Root-only Raspberry Pi hardware broker with socket activation."""
import json
import os
from pathlib import Path
import pwd
import socket
import struct
import subprocess
import sys
import time

LEASE_SECONDS = 8
FULL_SPEED_TEMP = 60_000   # millidegrees Celsius
MAX_OVERRIDE_TEMP = 75_000
MIN_OVERRIDE_PWM = 77       # 30% of 255
MAX_PACKET = 512
SYS = Path('/sys')
MODEL = Path('/proc/device-tree/model')
LEASE_MARKER = Path('/run/raspy-monitor-hardware/fan-override')


def read(path):
    return path.read_text().strip()


def write(path, value):
    path.write_text(f'{value}\n')


class Hardware:
    def __init__(self):
        self.deadline = 0.0
        self.requested_pwm = None
        self.applied_pwm = None

    @staticmethod
    def zone():
        if not MODEL.read_bytes().startswith(b'Raspberry Pi 5 '):
            raise ValueError('Fan override requires a Raspberry Pi 5')
        zones = [zone for zone in (SYS / 'class/thermal').glob('thermal_zone*')
                 if read(zone / 'type') == 'cpu-thermal']
        if len(zones) != 1:
            raise ValueError('Could not identify a single CPU thermal zone')
        return zones[0]

    @staticmethod
    def fan(zone):
        # Each thermal trip point may link to the same cooling device.
        thermal_fans = {link.resolve() for link in zone.glob('cdev[0-9]*')
                        if link.is_symlink() and read(link / 'type') == 'pwm-fan'}
        fans = [item for item in (SYS / 'class/hwmon').glob('hwmon*')
                if read(item / 'name') == 'pwmfan' and (item / 'pwm1').is_file()]
        if len(thermal_fans) != 1 or len(fans) != 1:
            raise ValueError('Could not identify the CPU cooling fan')
        return fans[0]

    def fan_status(self):
        try:
            fan = self.fan(self.zone())
            pwm = int(read(fan / 'pwm1'))
            rpm = fan / 'fan1_input'
            return {'available': True, 'pwm': pwm, 'speed': round(pwm * 100 / 255),
                    'rpm': int(read(rpm)) if rpm.is_file() else 0,
                    'override_active': LEASE_MARKER.exists()}
        except (OSError, ValueError) as exc:
            return {'available': False, 'message': str(exc)}

    def release_fan(self):
        self.deadline = 0.0
        self.requested_pwm = None
        self.applied_pwm = None
        if not LEASE_MARKER.exists():
            return
        # Restore thermal protection before touching any fan driver state.
        write(self.zone() / 'mode', 'enabled')
        LEASE_MARKER.unlink()

    @staticmethod
    def temperature(zone):
        temperature = int(read(zone / 'temp'))
        if not 0 < temperature < MAX_OVERRIDE_TEMP:
            raise ValueError('Kernel cooling is required at this CPU temperature')
        return temperature

    def apply_pwm(self, fan, requested, temperature):
        effective = 255 if temperature >= FULL_SPEED_TEMP else requested
        if effective != self.applied_pwm:
            write(fan / 'pwm1', effective)
            self.applied_pwm = effective

    def check_lease(self):
        if not LEASE_MARKER.exists():
            return
        if time.monotonic() < self.deadline:
            try:
                zone = self.zone()
                temperature = self.temperature(zone)
                self.apply_pwm(self.fan(zone), self.requested_pwm, temperature)
                return
            except (OSError, ValueError):
                pass  # Failed cooling or temperature read: restore kernel control.
        self.release_fan()

    def set_fan(self, pwm):
        if type(pwm) is not int or not MIN_OVERRIDE_PWM <= pwm <= 255:
            raise ValueError('Fan override must be between 30% and 100%')
        zone = self.zone()
        try:
            temperature = self.temperature(zone)
        except (OSError, ValueError):
            self.release_fan()
            raise
        fan = self.fan(zone)
        if int(read(fan / 'pwm1_enable')) == 0:
            raise ValueError('The fan PWM driver is disabled')
        active = LEASE_MARKER.exists()
        expected_mode = 'disabled' if active else 'enabled'
        if read(zone / 'mode') != expected_mode:
            self.release_fan()
            raise ValueError('Unexpected thermal mode; check kernel cooling')
        try:
            if not active:
                # Persist intent before touching thermal mode so ExecStopPost
                # can restore it even after SIGKILL during setup.
                LEASE_MARKER.touch(exist_ok=False)
                write(fan / 'pwm1', 255)
                write(zone / 'mode', 'disabled')
            self.apply_pwm(fan, pwm, temperature)
            self.requested_pwm = pwm
            self.deadline = time.monotonic() + LEASE_SECONDS
        except (OSError, ValueError):
            self.release_fan()
            raise

    @staticmethod
    def governor(value):
        if not isinstance(value, str):
            raise ValueError('A CPU governor name is required')
        policies = list((SYS / 'devices/system/cpu/cpufreq').glob('policy[0-9]*'))
        if not policies or any(value not in read(p / 'scaling_available_governors').split()
                               for p in policies):
            raise ValueError('CPU governor is unavailable')
        for policy in policies:
            write(policy / 'scaling_governor', value)

    def dispatch(self, request):
        if not isinstance(request, dict):
            raise ValueError('Invalid hardware request')
        op = request.get('op')
        if op == 'status':
            return {}
        if op == 'fan_status':
            return self.fan_status()
        if op == 'fan_set':
            self.set_fan(request.get('value'))
        elif op == 'fan_release':
            self.release_fan()
        elif op == 'governor':
            self.governor(request.get('value'))
        elif op == 'reboot':
            self.release_fan()
            subprocess.run(['/usr/bin/systemctl', '--no-block', 'reboot'], check=True, timeout=2)
        else:
            raise ValueError('Unsupported hardware operation')
        return {}


def notify(message):
    address = os.environ.get('NOTIFY_SOCKET')
    if address:
        if address.startswith('@'):
            address = '\0' + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
            client.sendto(message.encode(), address)


def serve(listener, allowed_uid, hardware):
    hardware.release_fan()
    listener.settimeout(0.25)
    notify('READY=1')
    next_ping = time.monotonic()
    while True:
        hardware.check_lease()
        if time.monotonic() >= next_ping:
            notify('WATCHDOG=1')
            next_ping = time.monotonic() + 1
        try:
            client, _ = listener.accept()
        except TimeoutError:
            continue
        with client:
            client.settimeout(0.5)
            _, uid, _ = struct.unpack('3i', client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            if uid != allowed_uid:
                continue
            try:
                payload = client.recv(MAX_PACKET + 1)
                if not payload or len(payload) > MAX_PACKET:
                    raise ValueError('Invalid hardware request length')
                result = hardware.dispatch(json.loads(payload))
                response = {'ok': True, 'result': result}
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                response = {'ok': False, 'error': str(exc)}
            try:
                client.sendall(json.dumps(response).encode())
            except OSError:
                pass  # disconnected during response; the fan lease still expires


def main():
    hardware = Hardware()
    if sys.argv[1:] == ['--restore']:
        hardware.release_fan()
        return
    if len(sys.argv) != 2 or os.environ.get('LISTEN_PID') != str(os.getpid()) or os.environ.get('LISTEN_FDS') != '1':
        raise SystemExit('Start via the Raspy Monitor hardware socket unit')
    with socket.socket(fileno=3) as listener:
        serve(listener, pwd.getpwnam(sys.argv[1]).pw_uid, hardware)


if __name__ == '__main__':
    main()
