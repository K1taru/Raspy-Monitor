# Hardware controls

## Purpose and Scope

Administrators use this module to manage fan mode and speed, edit a temperature curve, select a CPU governor, and reboot the Pi. The hardware broker is optional.

## Key Files and Entry Points

- [SystemControls](../../Frontend/src/components/SystemControls.jsx) and [FanCurve](../../Frontend/src/components/FanCurve.jsx) implement the controls.
- [System routes](../../Backend/routes/system/) serve `/system/fan`, `/system/fan/curve`, `/system/governor`, and `/system/reboot`. [Capabilities](../../Backend/routes/dist.py) exposes availability to the dashboard.
- [Fan service](../../Backend/services/fan_curve.py) manages the curve stored in SQLite and keeps the current mode and manual speed in memory. The [hardware client](../../Backend/services/hardware.py) connects to the [broker](../../Backend/hardware/broker.py).

## Data and Control Flow

The dashboard checks capability before offering hardware actions. System routes validate requests and the hardware client sends supported operations over the broker's restricted local socket. The fan controller uses the saved temperature curve in auto mode, the selected speed in manual mode, and full speed in turbo mode. The broker owns privileged operations.

The fan curve editor pairs each vertical slider with a percentage field and a temperature field. It orders points by temperature after an edit and when saving. Save Curve stores the points used in Auto mode.

## Rules and Constraints

Fan and governor changes require an administrator session and valid CSRF token. Reboot also requires the current password and fresh TOTP. Preserve the server-side hardware enablement check and broker validation. UI visibility provides feedback, while the route and broker enforce their own boundaries.

## Common Change Scenarios

- For fan curve editing, trace the component, route, stored points, and interpolation. Check manual and automatic modes.
- For changes to capability or reboot, check both states of the hardware feature and follow the [authentication rules](authentication.md) for confirmation.

## Testing and Verification

Use [the hardware verifier](../../setup/verify-hardware.py) and [backend security tests](../../tests/test_security.py) via the [testing guide](../testing.md). Use the [hardware runbook](../../setup/HARDWARE.md) for an authorized Pi check with compatible hardware.

## Related Documentation

[Design](../DESIGN.md) covers controls, feedback, and confirmation dialogs.
