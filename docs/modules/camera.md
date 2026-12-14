# Camera

## Purpose and Scope

The dashboard's View Server action opens a live preview from the Pi camera for administrators.

## Key Files and Entry Points

- [Dashboard](../../Frontend/src/pages/Dashboard.jsx) requests password confirmation and holds the preview token while the dialog is open.
- [CameraDialog](../../Frontend/src/components/CameraDialog.jsx) fetches and renders frames and handles retry and cancellation.
- [Camera routes](../../Backend/routes/camera.py) own authorization, capture startup, frame extraction, and cleanup.

## Data and Control Flow

`POST /camera/authorize` checks the administrator session, CSRF token, and current password before returning a session-bound preview token. `GET /camera/preview` checks the active administrator session and the `X-Camera-Token` header. On an authenticated HEAD request with a valid token it returns 204 without starting capture.

The server starts `rpicam-vid` and streams newline-delimited, base64-encoded JPEG frames. The browser refreshes or verifies the session before opening each bounded stream and reconnects after normal completion. Closing the dialog aborts the request and clears the held token. The backend terminates capture and releases its lock on completion or disconnect.

## Rules and Constraints

Keep the single-capture lock, bounded stream duration, frame buffer limit, and cleanup paths. Handle busy and unavailable cameras as recoverable conditions. Keep preview credentials in request headers and preserve server-side authorization even if the visibility of the dashboard action changes.

## Common Change Scenarios

For preview reliability changes, trace both ends of the stream. Verify normal reconnect, stalled or failed capture, retry, and closing while a request is active.

## Testing and Verification

The [camera regression](../../tests/test_security.py) checks authorization and capture cleanup using fixtures. Follow the [backend verification instructions](../testing.md) and, for camera-specific runtime changes, verify start, close, and retry on an authorized Pi with an attached camera.

## Related Documentation

[Authentication](authentication.md) covers action confirmation. [Design](../../DESIGN.md) covers dialogs, loading, and retry states.
