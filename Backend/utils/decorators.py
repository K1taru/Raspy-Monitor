"""Authorization shared by hardware routes."""
from functools import wraps

from flask import g, request
from flask_jwt_extended import verify_jwt_in_request

from core.authentication import audit, step_up
from core.security import error
from database import db_connection


def admin_required(fn=None, *, require_step_up=True, require_totp=True):
    if fn is None:
        return lambda view: admin_required(view, require_step_up=require_step_up, require_totp=require_totp)

    @wraps(fn)
    def wrapper(*args, **kwargs):
        verify_jwt_in_request()
        if not g.auth_user['is_admin']:
            audit('admin_denied', g.auth_user['id'])
            return error('admin_required', 'Admin access required', 403)
        if request.method == 'POST' and require_step_up:
            data = request.get_json(silent=True)
            with db_connection(write=True) as conn:
                user = step_up(conn, data if isinstance(data, dict) else {}, require_totp=require_totp)
                if not user or not user['is_admin']:
                    message = 'Password or authenticator code rejected' if require_totp else 'Current password rejected'
                    return error('step_up_failed', message, 403)
            audit(request.endpoint, user['id'])
        return fn(*args, **kwargs)
    return wrapper
