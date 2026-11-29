"""Shared Flask extensions."""
from flask import g
from flask_jwt_extended import JWTManager
from flask_limiter import Limiter

jwt = JWTManager()
limiter = Limiter(lambda: g.client_ip)
