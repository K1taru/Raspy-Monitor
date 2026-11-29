"""Application configuration, loaded before importing the database and services."""
import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from dotenv import load_dotenv


def load_environment():
    path = os.environ.get('RASPY_ENV_FILE', Path(__file__).resolve().parents[2] / '.env')
    load_dotenv(path, interpolate=False)


def required_secret(name):
    value = os.environ.get(name, '')
    if len(value.strip().encode()) < 32 or value.upper().startswith(('CHANGE_ME', '<GENERATE')):
        raise RuntimeError(f'{name} must be an independently generated secret of at least 32 bytes')
    return value


def init_app(app, overrides=None):
    secret = required_secret('SECRET_KEY')
    jwt_secret = required_secret('JWT_SECRET_KEY')
    if secret == jwt_secret:
        raise RuntimeError('SECRET_KEY and JWT_SECRET_KEY must be different')
    seed_key = required_secret('TOTP_ENCRYPTION_KEY')
    try:
        seed_cipher = Fernet(seed_key)
    except ValueError:
        raise RuntimeError('TOTP_ENCRYPTION_KEY must be a Fernet key') from None

    mode = os.environ.get('RASPY_MODE', 'production')
    if mode not in ('production', 'development'):
        raise RuntimeError('RASPY_MODE must be production or development')
    production = mode == 'production'
    origin = os.environ.get('PUBLIC_ORIGIN', '' if production else 'http://localhost:3000')
    parsed = urlsplit(origin)
    if (parsed.scheme not in (('https',) if production else ('http', 'https'))
            or not parsed.hostname or parsed.username is not None
            or origin != f'{parsed.scheme}://{parsed.netloc}'):
        raise RuntimeError('PUBLIC_ORIGIN must be the exact browser origin, using HTTPS in production')

    redis_url = os.environ.get('REDIS_URL', '')
    if production:
        redis = urlsplit(redis_url)
        if redis.scheme != 'redis' or redis.hostname != '127.0.0.1' or not redis.password:
            raise RuntimeError('REDIS_URL must identify authenticated Redis on 127.0.0.1')
        origin_secret = required_secret('TUNNEL_ORIGIN_SECRET')
        if len({secret, jwt_secret, seed_key, origin_secret}) != 4:
            raise RuntimeError('Application, JWT, TOTP, and tunnel keys must be independent')
    else:
        origin_secret = None

    prefix = '__Host-' if production else ''
    app.config.update(
        SECRET_KEY=secret, JWT_SECRET_KEY=jwt_secret, SEED_CIPHER=seed_cipher,
        PRODUCTION=production, PUBLIC_ORIGIN=origin, PUBLIC_HOST=parsed.netloc,
        TUNNEL_ORIGIN_SECRET=origin_secret, TRUSTED_HOSTS=[parsed.hostname, '127.0.0.1'],
        REDIS_URL=redis_url, RATELIMIT_STORAGE_URI=redis_url or 'memory://',
        RATELIMIT_HEADERS_ENABLED=True, RATELIMIT_KEY_PREFIX='raspy',
        RATELIMIT_STORAGE_OPTIONS={'socket_connect_timeout': 1, 'socket_timeout': 1,
                                   'wrap_exceptions': True} if redis_url else {},
        JWT_TOKEN_LOCATION=['cookies'], JWT_ACCESS_TOKEN_EXPIRES=timedelta(minutes=15),
        JWT_ALGORITHM='HS256', JWT_DECODE_ALGORITHMS=['HS256'],
        JWT_ENCODE_ISSUER=origin, JWT_DECODE_ISSUER=origin,
        JWT_ENCODE_AUDIENCE='raspy-monitor-web', JWT_DECODE_AUDIENCE='raspy-monitor-web',
        JWT_COOKIE_SECURE=production, JWT_COOKIE_SAMESITE='Strict',
        JWT_COOKIE_CSRF_PROTECT=False,  # Checked against the server-side session.
        JWT_ACCESS_COOKIE_NAME=prefix + 'raspy-access',
        SESSION_COOKIE_NAME=prefix + 'raspy-login', SESSION_COOKIE_SECURE=production,
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict',
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=10),
        AUTH_COOKIE_PREFIX=prefix, MAX_CONTENT_LENGTH=16 * 1024,
        START_BACKGROUND=True,
    )
    if overrides:
        app.config.update(overrides)


def hardware_controls_enabled():
    return os.environ.get('HARDWARE_CONTROLS', 'false').lower() == 'true'
