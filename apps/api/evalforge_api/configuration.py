import ipaddress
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
    trusted_proxy_config()
    return mode


def production():
    return os.getenv("EVALFORGE_ENV", "development") == "production"


def reserved_demo_email(email):
    return production() and email.lower() == "demo@evalforge.local"


def registration_allowed():
    return not production() or os.getenv("EVALFORGE_ALLOW_REGISTRATION", "false").lower() == "true"


def live_request_limit():
    return int(os.getenv("EVALFORGE_LIVE_REQUEST_LIMIT", "200" if production() else "100000"))


def trusted_proxy_config():
    """Validated (hops, networks) from EVALFORGE_TRUSTED_PROXY_HOPS and EVALFORGE_TRUSTED_PROXY_CIDRS.

    Defaults are 0 and empty, which trust no forwarding header.
    """
    raw_hops = os.getenv("EVALFORGE_TRUSTED_PROXY_HOPS", "0").strip() or "0"
    if not raw_hops.isascii() or not raw_hops.isdigit():
        raise RuntimeError("EVALFORGE_TRUSTED_PROXY_HOPS must be an integer of 0 or more")
    networks = []
    for item in os.getenv("EVALFORGE_TRUSTED_PROXY_CIDRS", "").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            raise RuntimeError(f"EVALFORGE_TRUSTED_PROXY_CIDRS contains an invalid CIDR: {item!r}") from None
    return int(raw_hops), tuple(networks)
