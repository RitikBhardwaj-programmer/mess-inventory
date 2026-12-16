"""Production settings for the Render free demo (render.yaml, README "Demo deploy")."""

import os

from django.core.exceptions import ImproperlyConfigured

from .base import *

DEBUG = False

ALLOWED_HOSTS = [
    host.strip() for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if host.strip()
]
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"].strip())
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("Set DJANGO_ALLOWED_HOSTS.")

external_url = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
CSRF_TRUSTED_ORIGINS = [external_url] if external_url else []

# WhiteNoise serves static files; it must sit directly after SecurityMiddleware.
MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
# The built React app at the site root (/assets/...). Other paths get index.html (urls.py).
WHITENOISE_ROOT = FRONTEND_DIST

# Neon sleeps after 5 minutes of inactivity and needs a moment to wake.
DATABASES["default"]["OPTIONS"]["connect_timeout"] = 10

# TLS ends at the host's proxy, which says so in this header. Without it every request looks
# like plain http and SECURE_SSL_REDIRECT loops.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# Short, and no subdomains or preload: the host is a temporary onrender.com name.
# `check --deploy` warns about those two (security.W005, W021); that is intended.
SECURE_HSTS_SECONDS = 60 * 60

# Django prints nothing for a 500 when DEBUG is off; send request errors to the host's log.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"django.request": {"handlers": ["console"], "level": "ERROR"}},
}
