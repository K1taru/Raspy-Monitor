"""HTTP trust boundary and security response handling."""
import ipaddress
import secrets

from flask import current_app, g, jsonify, request
from limits.errors import StorageError
from redis.exceptions import RedisError
from werkzeug.exceptions import HTTPException


def error(code, message, status):
    return jsonify(code=code, error=message), status


def matches(left, right):
    return isinstance(left, str) and secrets.compare_digest(left.encode(), right.encode())


def install_http_security(app):
    @app.before_request
    def check_origin():
        production = app.config['PRODUCTION']
        g.client_ip = request.remote_addr or 'unknown'
        if production:
            if (request.remote_addr == '127.0.0.1' and request.host == f"127.0.0.1:{app.config['PORT']}"
                    and request.path in ('/health', '/ready') and request.method in ('GET', 'HEAD')):
                return None
            ip = request.headers.get('CF-Connecting-IP', '')
            try:
                address = ipaddress.ip_address(ip) if '%' not in ip else None
            except ValueError:
                address = None
            if (request.remote_addr != '127.0.0.1' or request.host != app.config['PUBLIC_HOST']
                    or not matches(request.headers.get('X-Raspy-Origin'), app.config['TUNNEL_ORIGIN_SECRET'])
                    or address is None or request.headers.get('X-Raspy-Transport') != 'https'):
                return error('untrusted_origin', 'Untrusted request', 403)
            g.client_ip = str(getattr(address, 'ipv4_mapped', None) or address)
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            if request.headers.get('Origin') != app.config['PUBLIC_ORIGIN']:
                return error('csrf_failed', 'Request origin rejected', 403)
        return None

    @app.after_request
    def security_headers(response):
        response.headers.update({
            'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self'; "
            "style-src-attr 'unsafe-inline'; img-src 'self' data:; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            'X-Content-Type-Options': 'nosniff',
            'X-Frame-Options': 'DENY',
            'Referrer-Policy': 'no-referrer',
        })
        if app.config['PRODUCTION'] and request.environ.get('HTTP_HOST') == app.config['PUBLIC_HOST']:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
        if not request.path.startswith('/assets/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.errorhandler(StorageError)
    @app.errorhandler(RedisError)
    def rate_store_error(_exc):
        return error('temporarily_unavailable', 'Authentication is temporarily unavailable', 503)

    @app.errorhandler(HTTPException)
    def http_error(exc):
        response = exc.get_response()
        response.set_data(app.json.dumps({
            'code': {429: 'rate_limited', 413: 'request_too_large'}.get(exc.code, 'http_error'),
            'error': 'Try again later' if exc.code == 429 else exc.name,
        }))
        response.content_type = 'application/json'
        return response

    @app.errorhandler(Exception)
    def unexpected_error(exc):
        current_app.logger.error('Unhandled %s in endpoint %s', type(exc).__name__, request.endpoint)
        return error('internal_error', 'Request failed', 500)
