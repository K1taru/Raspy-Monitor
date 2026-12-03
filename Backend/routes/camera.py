"""Authenticated, on-demand preview of the Pi's ribbon camera."""
import base64
from contextlib import ExitStack
import os
from select import select
import subprocess
from threading import Lock
from time import monotonic

from flask import Blueprint, Response, request

from core.security import error
from utils.decorators import admin_required


camera_bp = Blueprint('camera', __name__)
camera_lock = Lock()
COMMAND = (
    'rpicam-vid', '--nopreview', '--timeout', '35000', '--codec', 'mjpeg',
    '--width', '640', '--height', '480', '--framerate', '8', '--quality', '70',
    '--flush', '--output', '-',
)


def stop_capture(capture):
    capture.terminate()
    try:
        capture.wait(timeout=1)
    except subprocess.TimeoutExpired:
        capture.kill()
        capture.wait()
    finally:
        capture.stdout.close()


def preview(capture, cleanup):
    # Bound the time a request holds a worker and require fresh authorization
    # when the browser reconnects. A stalled camera is released sooner.
    deadline = monotonic() + 30
    pending = bytearray()
    first_frame = True
    with cleanup:
        while (remaining := deadline - monotonic()) > 0:
            if not select([capture.stdout], [], [], min(5 if first_frame else 3, remaining))[0]:
                if monotonic() >= deadline:
                    break
                return
            chunk = os.read(capture.stdout.fileno(), 65536)
            if not chunk:
                return
            pending.extend(chunk)
            while (end := pending.find(b'\xff\xd9')) != -1:
                end += 2
                frame = pending[:end]
                del pending[:end]
                if frame.startswith(b'\xff\xd8'):
                    first_frame = False
                    yield base64.b64encode(frame) + b'\n'
            if len(pending) > 1024 * 1024:
                return
    if not first_frame:
        yield b'.\n'


@camera_bp.get('/camera/preview')
@admin_required
def camera_preview():
    if request.method == 'HEAD':
        return Response(status=204)
    if not camera_lock.acquire(blocking=False):
        return error('camera_busy', 'The camera is in use. Try again shortly.', 409)

    with ExitStack() as startup:
        startup.callback(camera_lock.release)
        try:
            capture = subprocess.Popen(COMMAND, stdout=subprocess.PIPE)
        except OSError:
            return error('camera_unavailable', 'The Pi camera could not start.', 503)
        startup.callback(stop_capture, capture)
        cleanup = startup.pop_all()

    response = Response(preview(capture, cleanup), mimetype='text/plain')
    response.call_on_close(cleanup.close)
    return response
