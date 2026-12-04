"""Authentication primitives shared by routes and the offline CLI."""
from contextlib import nullcontext
import hashlib
import hmac
import secrets
import time
from functools import lru_cache
from pathlib import Path

import pyotp
from flask import current_app, g, request
from flask_jwt_extended import create_access_token, get_jwt, set_access_cookies, unset_access_cookies
from redis import Redis
from werkzeug.exceptions import TooManyRequests
from werkzeug.security import check_password_hash, generate_password_hash

from core.extensions import jwt
from core.security import error, matches
from database import db_connection

SESSION_SECONDS = 3 * 60 * 60
CONTEXT_PASSWORDS = frozenset({
    'raspymonitor', 'raspymonitoradmin', 'raspymonitorviewer',
    'raspymonitorpassword', 'raspberrypimonitor', 'raspberrypiadmin',
})
DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32))


def now():
    return int(time.time())


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


@lru_cache(maxsize=1)
def blocked_passwords():
    return frozenset(Path(__file__).with_name('blocked-passwords.txt').read_text().splitlines())


def password_problem(value):
    if not valid_password(value) or not 15 <= len(value) <= 128:
        return 'Use 15–128 characters'
    folded = value.casefold()
    context_word = ''.join(character for character in folded if character.isalnum()).rstrip('0123456789')
    if context_word in CONTEXT_PASSWORDS or digest(folded) in blocked_passwords():
        return 'Choose a password that has not appeared in the compromised-password blocklist'
    return None


def valid_password(value):
    # Allow legacy passwords during migration, while bounding hashing input.
    if not isinstance(value, str) or not 0 < len(value) <= 1024:
        return False
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        return False
    return True


def valid_username(value):
    return isinstance(value, str) and 0 < len(value) <= 128 and value.isprintable()


def csrf_for(session_id):
    return hmac.new(current_app.secret_key.encode(), f'csrf:{session_id}'.encode(), 'sha256').hexdigest()


def csrf_valid(session_id):
    return matches(request.headers.get('X-CSRF-Token'), csrf_for(session_id))


def cookie_name(name):
    return current_app.config['AUTH_COOKIE_PREFIX'] + 'raspy-' + name


def cookie(response, name, value, max_age, *, http_only=True):
    response.set_cookie(cookie_name(name), value, max_age=max_age, path='/', httponly=http_only,
                        secure=current_app.config['PRODUCTION'], samesite='Strict')


def clear_auth_cookies(response):
    unset_access_cookies(response)
    for name in ('refresh', 'csrf'):
        cookie(response, name, '', 0, http_only=name != 'csrf')
    return response


def session_cookies(response, session_id, user_id, refresh, expires):
    set_access_cookies(response, create_access_token(str(user_id), additional_claims={'sid': session_id}))
    cookie(response, 'refresh', refresh, expires - now())
    cookie(response, 'csrf', csrf_for(session_id), expires - now(), http_only=False)
    return response


def active_user(conn, session_id, identity):
    return conn.execute(
        '''SELECT users.*, auth_sessions.expires AS session_expires FROM auth_sessions
           JOIN users ON users.id = auth_sessions.user_id
           WHERE auth_sessions.id = ? AND users.id = ? AND auth_sessions.expires > ?
           AND auth_sessions.revoked = 0 AND users.totp_secret IS NOT NULL
           AND users.password_update_required = 0''',
        (session_id, identity, now()),
    ).fetchone()


@jwt.token_in_blocklist_loader
def check_session(_header, claims):
    with db_connection() as conn:
        g.auth_user = active_user(conn, claims.get('sid'), claims['sub'])
    return g.auth_user is None


@jwt.token_verification_loader
def verify_csrf(_header, claims):
    return request.method in ('GET', 'HEAD', 'OPTIONS') or csrf_valid(claims['sid'])


@jwt.token_verification_failed_loader
def bad_csrf(_header, _claims):
    return error('csrf_failed', 'Invalid CSRF token', 403)


@jwt.unauthorized_loader
def missing_token(_reason):
    return error('access_missing', 'Sign in required', 401)


@jwt.expired_token_loader
def expired_token(_header, _claims):
    return error('access_expired', 'Access cookie expired', 401)


@jwt.invalid_token_loader
def invalid_token(_reason):
    return error('invalid_session', 'Sign in required', 401)


@jwt.revoked_token_loader
def revoked_token(_header, _claims):
    return error('invalid_session', 'Sign in required', 401)


def accept_totp(conn, user, code, encrypted_seed):
    if not isinstance(code, str) or len(code) != 6 or not code.isascii() or not code.isdigit():
        return False
    seed = current_app.config['SEED_CIPHER'].decrypt(encrypted_seed).decode()
    generator = pyotp.TOTP(seed)
    step = now() // generator.interval
    if step <= user['last_totp_step'] or not matches(code, generator.generate_otp(step)):
        return False
    conn.execute('UPDATE users SET last_totp_step = ? WHERE id = ?', (step, user['id']))
    return True


@lru_cache(maxsize=4)
def redis_client(url):
    return Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1)


def login_attempt(username):
    url = current_app.config['REDIS_URL']
    if not url:
        return nullcontext()
    key = hmac.new(current_app.secret_key.encode(), username.casefold().encode(), 'sha256').hexdigest()
    return redis_client(url).lock('raspy:login-lock:' + key, timeout=10, blocking_timeout=1)


def account_delay(username, *, failed=False, scope='login'):
    """Update the sliding failure count and bounded exponential delay atomically."""
    url = current_app.config['REDIS_URL']
    if not url:
        return 0  # Explicit local development only, production requires Redis.
    key = f'raspy:{scope}-failures:' + hmac.new(
        current_app.secret_key.encode(), username.casefold().encode(), 'sha256'
    ).hexdigest()
    return redis_client(url).eval("""
        local now = tonumber(redis.call('TIME')[1])
        local until_time = tonumber(redis.call('HGET', KEYS[1], 'until') or '0')
        if until_time > now then return until_time - now end
        if ARGV[1] == '1' then
            local failures = redis.call('HINCRBY', KEYS[1], 'failures', 1)
            if failures % 5 == 0 then
                local delay = math.min(900, 60 * 2 ^ math.min(4, failures / 5 - 1))
                redis.call('HSET', KEYS[1], 'until', now + delay)
            end
            redis.call('EXPIRE', KEYS[1], 1800)
        end
        return 0
    """, 1, key, int(failed))


def clear_login_failures(username):
    url = current_app.config['REDIS_URL']
    if url:
        key = hmac.new(current_app.secret_key.encode(), username.casefold().encode(), 'sha256').hexdigest()
        redis_client(url).delete('raspy:login-failures:' + key)


def audit(event, user_id=None):
    current_app.logger.warning('security event=%s actor=%s ip=%s', event, user_id, g.client_ip)


def step_up(conn, payload, *, require_totp=True):
    user = active_user(conn, get_jwt()['sid'], g.auth_user['id'])
    password = payload.get('password')
    delay = account_delay(user['username'], scope='step-up') if user else 0
    if delay:
        audit('step_up_rate_limited', user['id'])
        raise TooManyRequests(retry_after=delay)
    if (user is None or not valid_password(password) or not check_password_hash(user['password_hash'], password)
            or (require_totp and not accept_totp(conn, user, payload.get('totp'), user['totp_secret']))):
        if user:
            account_delay(user['username'], failed=True, scope='step-up')
        audit('step_up_failed', g.auth_user['id'])
        return None
    audit('step_up_succeeded', user['id'])
    return user


def revoke_user(conn, user_id):
    conn.execute('UPDATE auth_sessions SET revoked = 1 WHERE user_id = ?', (user_id,))
    conn.execute('DELETE FROM login_challenges WHERE user_id = ?', (user_id,))
    conn.execute('DELETE FROM activation_codes WHERE user_id = ?', (user_id,))
