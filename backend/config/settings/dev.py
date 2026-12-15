"""Local development and tests. Never use in production."""

from .base import *

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

# The dev site runs on plain http://localhost, where a Secure cookie may be dropped.
REFRESH_COOKIE_SECURE = False
