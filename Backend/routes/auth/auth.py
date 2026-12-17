"""Password sign-in, TOTP enrollment, and revocable browser sessions."""
import base64
import io
import secrets

import pyotp
import qrcode
from flask import Blueprint, current_app, g, jsonify, request, session
from flask_jwt_extended import jwt_required, get_jwt, verify_jwt_in_request
from werkzeug.security import check_password_hash, generate_password_hash

from core.authentication import (
    DUMMY_HASH, SESSION_SECONDS, accept_totp, account_delay, active_user, audit, clear_auth_cookies,
    clear_login_failures, cookie_name, csrf_valid, digest, login_attempt, now, password_problem, revoke_user,
    session_cookies, step_up, valid_password, valid_username,
)
from core.extensions import limiter
from core.security import error, matches
from database import db_connection

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')


def payload():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def user_json(user):
    return {'id': str(user['id']), 'username': user['username'], 'is_admin': bool(user['is_admin'])}


def login_csrf_valid():
    return 'csrf' in session and matches(request.headers.get('X-CSRF-Token'), session['csrf'])


def pending_user(conn):
    if 'csrf' not in session or 'challenge' not in session:
        return None
    return conn.execute(
        '''SELECT users.*, login_challenges.pending_seed FROM login_challenges
           JOIN users ON users.id = login_challenges.user_id
           WHERE digest = ? AND expires > ? AND users.password_hash = login_challenges.password_hash''',
        (digest(session['challenge']), now()),
    ).fetchone()


def challenge_user(conn):
    return pending_user(conn) if login_csrf_valid() else None


def next_login_step(user):
    return 'enroll' if user['totp_secret'] is None else 'totp'


def invalid_challenge():
    return error('challenge_failed', 'Invalid or expired sign-in challenge', 401)


def invalid_credentials():
    return error('invalid_credentials', 'Invalid credentials', 401)


def establish_session(conn, user):
    session_id, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    expires = now() + SESSION_SECONDS
    conn.execute('DELETE FROM login_challenges WHERE digest = ?', (digest(session['challenge']),))
    conn.execute('DELETE FROM auth_sessions WHERE expires <= ?', (now(),))
    conn.execute('INSERT INTO auth_sessions (id, user_id, expires) VALUES (?, ?, ?)',
                 (session_id, user['id'], expires))
    conn.execute('INSERT INTO refresh_tokens (digest, session_id) VALUES (?, ?)',
                 (digest(refresh), session_id))
    session.clear()
    audit('login_succeeded', user['id'])
    return session_cookies(jsonify(user=user_json(user)), session_id, user['id'], refresh, expires)


@auth_bp.get('/login')
@limiter.limit('60/minute')
def begin_login():
    session.clear()
    session['csrf'] = secrets.token_urlsafe(32)
    return jsonify(csrf=session['csrf'])


@auth_bp.get('/login/pending')
@limiter.limit('60/minute')
def pending_login():
    with db_connection() as conn:
        user = pending_user(conn)
    if not user:
        return jsonify(next=None)
    return jsonify(next=next_login_step(user), csrf=session['csrf'],
                   password_update_required=bool(user['password_update_required']))


@auth_bp.post('/login/cancel')
@limiter.limit('60/minute')
def cancel_login():
    if 'challenge' in session:
        if not login_csrf_valid():
            return error('csrf_failed', 'Invalid sign-in CSRF token', 403)
        with db_connection(write=True) as conn:
            conn.execute('DELETE FROM login_challenges WHERE digest = ?', (digest(session['challenge']),))
        session.clear()
    return '', 204


@auth_bp.post('/login')
@limiter.limit('20/minute')
def login():
    if not login_csrf_valid():
        return error('csrf_failed', 'Invalid sign-in CSRF token', 403)
    data = payload()
    username, password = data.get('username'), data.get('password')
    if not valid_username(username) or not valid_password(password):
        return invalid_credentials()
    with login_attempt(username):
        delay = account_delay(username)
        if delay:
            audit('login_rate_limited')
            return mfa_limited(delay)

        with db_connection() as conn:
            user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        verified = check_password_hash(user['password_hash'] if user else DUMMY_HASH, password)
        if not user or not verified:
            account_delay(username, failed=True)
            audit('login_failed', user['id'] if user else None)
            return invalid_credentials()

    token = secrets.token_urlsafe(32)
    with db_connection(write=True) as conn:
        conn.execute('DELETE FROM login_challenges WHERE expires <= ?', (now(),))
        conn.execute(
            'INSERT INTO login_challenges (digest, user_id, expires, password_hash) VALUES (?, ?, ?, ?)',
            (digest(token), user['id'], now() + 300, user['password_hash']),
        )
    session['challenge'] = token
    return jsonify(
        next=next_login_step(user),
        password_update_required=bool(user['password_update_required']),
    )


@auth_bp.post('/mfa')
@limiter.shared_limit('15/minute', scope='mfa_ip')
def complete_mfa():
    with db_connection(write=True) as conn:
        user = challenge_user(conn)
        if not user or not user['totp_secret'] or user['password_update_required']:
            return invalid_challenge()
        delay = account_delay(user['username'])
        if delay:
            return mfa_limited(delay)
        if not accept_totp(conn, user, payload().get('totp'), user['totp_secret']):
            account_delay(user['username'], failed=True)
            audit('mfa_failed', user['id'])
            return error('invalid_totp', 'That code was incorrect or expired. Enter a fresh code.', 401)
        clear_login_failures(user['username'])
        return establish_session(conn, user)


def mfa_limited(delay):
    response, status = error('rate_limited', 'Try again later', 429)
    response.headers['Retry-After'] = str(delay)
    return response, status


@auth_bp.post('/enroll')
@limiter.shared_limit('15/minute', scope='mfa_ip')
def begin_enrollment():
    activation = payload().get('activation_code')
    with db_connection(write=True) as conn:
        user = challenge_user(conn)
        if not user or user['totp_secret'] is not None:
            return invalid_challenge()
        delay = account_delay(user['username'])
        if delay:
            return mfa_limited(delay)
        if not valid_password(activation) or not conn.execute(
            'SELECT 1 FROM activation_codes WHERE user_id = ? AND digest = ? AND expires > ?',
            (user['id'], digest(activation), now()),
        ).fetchone():
            account_delay(user['username'], failed=True)
            audit('enrollment_failed', user['id'])
            return invalid_credentials()
        seed = pyotp.random_base32()
        conn.execute('UPDATE login_challenges SET pending_seed = ? WHERE digest = ?',
                     (current_app.config['SEED_CIPHER'].encrypt(seed.encode()), digest(session['challenge'])))
    uri = pyotp.TOTP(seed).provisioning_uri(name=user['username'], issuer_name='Raspy Monitor')
    qr = io.BytesIO()
    qrcode.make(uri).save(qr)
    return jsonify(qr='data:image/png;base64,' + base64.b64encode(qr.getvalue()).decode(), seed=seed)


@auth_bp.post('/enroll/confirm')
@limiter.shared_limit('15/minute', scope='mfa_ip')
def confirm_enrollment():
    data = payload()
    with db_connection(write=True) as conn:
        user = challenge_user(conn)
        if (not user or user['totp_secret'] is not None or not user['pending_seed'] or not conn.execute(
            'SELECT 1 FROM activation_codes WHERE user_id = ? AND expires > ?', (user['id'], now())
        ).fetchone()):
            return invalid_challenge()
        delay = account_delay(user['username'])
        if delay:
            return mfa_limited(delay)
        password_hash = user['password_hash']
        if user['password_update_required']:
            password = data.get('new_password')
            problem = password_problem(password)
            if problem or check_password_hash(password_hash, password):
                return error('password_rejected', problem or 'Choose a different password', 400)
            password_hash = generate_password_hash(password)
        if not accept_totp(conn, user, data.get('totp'), user['pending_seed']):
            account_delay(user['username'], failed=True)
            audit('enrollment_failed', user['id'])
            return invalid_credentials()
        clear_login_failures(user['username'])
        conn.execute(
            '''UPDATE users SET totp_secret = ?, password_hash = ?, password_update_required = 0 WHERE id = ?''',
            (user['pending_seed'], password_hash, user['id']),
        )
        revoke_user(conn, user['id'])
        audit('mfa_enrolled', user['id'])
        return establish_session(conn, user)


@auth_bp.get('/verify')
@jwt_required()
def verify_token():
    return jsonify(user=user_json(g.auth_user))


def refresh_record(conn):
    token = request.cookies.get(cookie_name('refresh'), '')
    return conn.execute(
        '''SELECT auth_sessions.*, refresh_tokens.used, refresh_tokens.digest
           FROM refresh_tokens JOIN auth_sessions ON auth_sessions.id = refresh_tokens.session_id
           WHERE refresh_tokens.digest = ?''', (digest(token),)
    ).fetchone()


@auth_bp.post('/refresh')
@limiter.limit('60/minute')
def refresh_session():
    with db_connection(write=True) as conn:
        record = refresh_record(conn)
        if not record or not active_user(conn, record['id'], record['user_id']):
            return error('invalid_session', 'Sign in required', 401)
        if not csrf_valid(record['id']):
            return error('csrf_failed', 'Invalid CSRF token', 403)
        if record['used']:
            conn.execute('UPDATE auth_sessions SET revoked = 1 WHERE id = ?', (record['id'],))
            audit('refresh_reuse', record['user_id'])
        else:
            refresh = secrets.token_urlsafe(32)
            conn.execute('UPDATE refresh_tokens SET used = 1 WHERE digest = ?', (record['digest'],))
            conn.execute('INSERT INTO refresh_tokens (digest, session_id) VALUES (?, ?)',
                         (digest(refresh), record['id']))
            return session_cookies(jsonify(message='Session refreshed'), record['id'], record['user_id'],
                                   refresh, record['expires'])
    response, status = error('invalid_session', 'Sign in required', 401)
    return clear_auth_cookies(response), status


@auth_bp.post('/logout')
def logout():
    access_sid = None
    if not request.cookies.get(cookie_name('refresh')) and request.cookies.get(cookie_name('access')):
        verify_jwt_in_request()
        access_sid = get_jwt()['sid']
    with db_connection(write=True) as conn:
        record = refresh_record(conn)
        if record:
            if not csrf_valid(record['id']):
                return error('csrf_failed', 'Invalid CSRF token', 403)
            conn.execute('UPDATE auth_sessions SET revoked = 1 WHERE id = ?', (record['id'],))
            audit('logout', record['user_id'])
        elif access_sid:
            conn.execute('UPDATE auth_sessions SET revoked = 1 WHERE id = ?', (access_sid,))
            audit('logout', g.auth_user['id'])
    session.clear()
    return clear_auth_cookies(jsonify(message='Signed out'))


@auth_bp.post('/change-password')
@limiter.shared_limit('15/minute', scope='step_up_ip')
@jwt_required()
def change_password():
    data = payload()
    problem = password_problem(data.get('new_password'))
    if problem:
        return error('password_rejected', problem, 400)
    with db_connection(write=True) as conn:
        user = step_up(conn, data, require_totp=False)
        if not user:
            return error('step_up_failed', 'Current password rejected', 403)
        if check_password_hash(user['password_hash'], data['new_password']):
            return error('password_rejected', 'Choose a different password', 400)
        conn.execute('UPDATE users SET password_hash = ? WHERE id = ?',
                     (generate_password_hash(data['new_password']), user['id']))
        revoke_user(conn, user['id'])
        audit('password_changed', user['id'])
    return clear_auth_cookies(jsonify(message='Password changed. Sign in again.'))


@auth_bp.post('/mfa/disable')
@limiter.shared_limit('15/minute', scope='step_up_ip')
@jwt_required()
def disable_mfa():
    with db_connection(write=True) as conn:
        user = step_up(conn, payload(), require_totp=False)
        if not user:
            return error('step_up_failed', 'Current password rejected', 403)
        conn.execute('UPDATE users SET totp_secret = NULL, last_totp_step = -1 WHERE id = ?', (user['id'],))
        revoke_user(conn, user['id'])
        audit('mfa_disabled', user['id'])
    return clear_auth_cookies(jsonify(message='Authenticator removed. Ask the operator for a new activation code.'))
