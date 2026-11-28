"""Verify the broker with simulated sysfs. No privileges or Pi hardware required."""
from pathlib import Path
import os
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from hardware import broker
from services import hardware


class CoolingTest(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        root = Path(fixture.name)
        self.zone = root / 'class/thermal/thermal_zone0'
        self.zone.mkdir(parents=True)
        (self.zone / 'type').write_text('cpu-thermal')
        (self.zone / 'mode').write_text('enabled')
        (self.zone / 'temp').write_text('45000')
        device = root / 'class/thermal/cooling_device0'
        device.mkdir()
        (device / 'type').write_text('pwm-fan')
        (self.zone / 'cdev0').symlink_to(device)
        self.fan = root / 'class/hwmon/hwmon0'
        self.fan.mkdir(parents=True)
        (self.fan / 'name').write_text('pwmfan')
        (self.fan / 'pwm1').write_text('0')
        (self.fan / 'pwm1_enable').write_text('1')
        model = root / 'model'
        model.write_text('Raspberry Pi 5 Model B Rev 1.0')
        self.marker = root / 'marker'
        for name, value in (('SYS', root), ('MODEL', model), ('LEASE_MARKER', self.marker)):
            active = patch.object(broker, name, value)
            active.start()
            self.addCleanup(active.stop)
        self.controller = broker.Hardware()

    def assert_kernel(self):
        self.assertEqual(broker.read(self.zone / 'mode'), 'enabled')
        self.assertFalse(self.marker.exists())

    def test_multiple_trip_points_can_share_one_fan(self):
        device = (self.zone / 'cdev0').resolve()
        for index in range(1, 5):
            (self.zone / f'cdev{index}').symlink_to(device)
        self.assertTrue(self.controller.fan_status()['available'])
        self.controller.set_fan(120)
        self.assertEqual(broker.read(self.fan / 'pwm1'), '120')
        self.assertEqual(broker.read(self.zone / 'mode'), 'disabled')
        self.controller.release_fan()
        self.assert_kernel()

    def test_distinct_cooling_fans_are_rejected(self):
        device = self.zone.parent / 'cooling_device1'
        device.mkdir()
        (device / 'type').write_text('pwm-fan')
        (self.zone / 'cdev1').symlink_to(device)
        self.assertFalse(self.controller.fan_status()['available'])
        with self.assertRaises(ValueError):
            self.controller.set_fan(120)
        self.assertEqual(broker.read(self.fan / 'pwm1'), '0')
        self.assert_kernel()

    def test_expired_lease_restores_kernel_control(self):
        with patch.object(broker.time, 'monotonic', return_value=10):
            self.controller.set_fan(120)
        self.assertEqual(broker.read(self.zone / 'mode'), 'disabled')
        self.assertEqual(broker.read(self.fan / 'pwm1'), '120')
        self.assertTrue(self.marker.exists())
        with patch.object(broker.time, 'monotonic', return_value=18):
            self.controller.check_lease()
        self.assert_kernel()

    def test_warm_cpu_forces_full_speed_without_releasing_lease(self):
        self.controller.set_fan(0)
        (self.zone / 'temp').write_text('60000')
        self.controller.check_lease()
        self.assertEqual(broker.read(self.fan / 'pwm1'), '255')
        self.assertEqual(broker.read(self.zone / 'mode'), 'disabled')
        (self.zone / 'temp').write_text('50000')
        self.controller.check_lease()
        self.assertEqual(broker.read(self.fan / 'pwm1'), '0')

    def test_zero_and_low_pwm_follow_requested_speed_below_safety_limit(self):
        self.controller.set_fan(0)
        self.assertEqual(broker.read(self.fan / 'pwm1'), '0')
        self.assertEqual(broker.read(self.zone / 'mode'), 'disabled')
        self.controller.set_fan(51)
        self.assertEqual(broker.read(self.fan / 'pwm1'), '51')
        self.controller.release_fan()
        self.assert_kernel()

    def test_ineffective_cooling_returns_control_to_kernel(self):
        self.controller.set_fan(120)
        (self.zone / 'temp').write_text('75000')
        self.controller.check_lease()
        self.assert_kernel()
        with self.assertRaises(ValueError):
            self.controller.set_fan(255)
        self.assert_kernel()

    def test_stop_command_can_restore_without_saved_process_state(self):
        self.controller.set_fan(120)
        # A separate systemd stop command only has the root-owned marker.
        broker.Hardware().release_fan()
        self.assert_kernel()

    def test_invalid_or_unsafe_speed_does_not_change_thermal_mode(self):
        for speed in (-1, 256, True, '150'):
            with self.subTest(speed=speed), self.assertRaises(ValueError):
                self.controller.set_fan(speed)
        self.assert_kernel()

    def test_thermal_mode_is_recovered_if_the_apply_step_fails(self):
        real_write = broker.write

        def fail_requested_speed(path, value):
            if value == 120:
                raise OSError('PWM failed')
            real_write(path, value)

        with patch.object(broker, 'write', side_effect=fail_requested_speed), self.assertRaises(OSError):
            self.controller.set_fan(120)
        self.assert_kernel()

    def test_sysfs_fan_is_not_modified_without_verified_hardware(self):
        (self.fan / 'name').write_text('unrelated')
        with self.assertRaises(ValueError):
            self.controller.set_fan(120)
        self.assert_kernel()


def verify_socket(allow):
    with tempfile.TemporaryDirectory() as fixture, socket.socket(
        socket.AF_UNIX, socket.SOCK_SEQPACKET,
    ) as listener:
        path = str(Path(fixture) / 'hardware.sock')
        listener.bind(path)
        listener.listen()

        class FixtureHardware:
            def release_fan(self):
                pass

            def check_lease(self):
                pass

            def dispatch(self, request):
                return {'operation': request['op']}

        def run():
            try:
                broker.serve(listener, os.getuid() if allow else os.getuid() + 1, FixtureHardware())
            except OSError:
                if listener.fileno() != -1:
                    raise

        worker = threading.Thread(target=run)
        with patch.object(hardware, '_SOCKET_PATH', path), patch.object(broker, 'notify'):
            worker.start()
            try:
                if allow:
                    assert hardware.hardware_request('fixture') == {'operation': 'fixture'}
                else:
                    with unittest.TestCase().assertRaises(hardware.HardwareError):
                        hardware.hardware_request('fixture')
            finally:
                listener.close()
                worker.join(2)
            assert not worker.is_alive()


if __name__ == '__main__':
    verify_socket(allow=True)
    verify_socket(allow=False)
    unittest.main()
