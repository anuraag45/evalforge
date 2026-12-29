import os
from urllib.parse import urlsplit


def validate_environment():
    mode = os.getenv("EVALFORGE_ENV", "development")
    if mode not in ("development", "production"):
        raise RuntimeError("EVALFORGE_ENV must be development or production")
    if mode == "production":
        db = urlsplit(os.getenv("DATABASE_URL", ""))
        if not db.hostname or not db.password or db.password == "evalforge-local-dev" or len(db.password) < 20:
            raise RuntimeError("Production requires explicit non-demo database credentials of at least 20 characters")
        if not os.getenv("REDIS_URL"):
            raise RuntimeError("Production requires explicit REDIS_URL")
        origin = urlsplit(os.getenv("WEB_ORIGIN", ""))
        if origin.scheme != "https" or not origin.hostname:
            raise RuntimeError("Production requires an HTTPS WEB_ORIGIN")
    limit = os.getenv("EVALFORGE_LIVE_REQUEST_LIMIT")
    if limit is not None and (not limit.strip().isdigit() or int(limit) < 1):
        raise RuntimeError("EVALFORGE_LIVE_REQUEST_LIMIT must be a positive integer")
    return mode


def production():
    return os.getenv("EVALFORGE_ENV", "development") == "production"


def reserved_demo_email(email):
    return production() and email.lower() == "demo@evalforge.local"


def registration_allowed():
    return not production() or os.getenv("EVALFORGE_ALLOW_REGISTRATION", "false").lower() == "true"


def live_request_limit():
    return int(os.getenv("EVALFORGE_LIVE_REQUEST_LIMIT", "200" if production() else "100000"))
