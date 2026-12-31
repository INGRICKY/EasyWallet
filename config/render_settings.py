"""Production-only overrides for the Render Docker deployment."""
from .settings import *  # noqa: F403

if not PRODUCTION or DEBUG:  # noqa: F405
    raise ImproperlyConfigured("Render requires PRODUCTION=1, DEBUG=0.")  # noqa: F405

# Do not inherit old deployment hostnames or accept arbitrary Host headers.
_render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()  # noqa: F405
ALLOWED_HOSTS = [
    host.strip() for host in os.getenv("ALLOWED_HOSTS", "").split(",")  # noqa: F405
    if host.strip()
]
if _render_host and _render_host not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_render_host)
if not ALLOWED_HOSTS or any("*" in host or host.startswith(".") for host in ALLOWED_HOSTS):
    raise ImproperlyConfigured("Provide explicit ALLOWED_HOSTS for Render.")  # noqa: F405

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",")  # noqa: F405
    if origin.strip()
]
if _render_host and f"https://{_render_host}" not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append(f"https://{_render_host}")

_database = DATABASES["default"]  # noqa: F405
for _key in ("NAME", "USER", "PASSWORD"):
    if not _database.get(_key):
        raise ImproperlyConfigured(f"Missing PostgreSQL {_key} for Render.")  # noqa: F405
_database.update(HOST="127.0.0.1", PORT="15432")
_database["OPTIONS"] = {**_database.get("OPTIONS", {}), "connect_timeout": 3}
# Reuse the private TCP/Tailscale connection across requests instead of
# repeating the PostgreSQL authentication handshake on every request.
_database["CONN_MAX_AGE"] = 60
_database["CONN_HEALTH_CHECKS"] = True

# Serve collected static assets only. Never point WhiteNoise at media/KYC files.
MIDDLEWARE = list(MIDDLEWARE)  # noqa: F405
MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
MEDIA_ROOT = os.getenv("MEDIA_ROOT", str(BASE_DIR / "media"))  # noqa: F405
ROOT_URLCONF = "config.render_urls"
SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]

# WebAuthn credentials are domain-bound. Set WEBAUTHN_RP_ID explicitly for a custom domain.
if not WEBAUTHN_RP_ID and _render_host:  # noqa: F405
    WEBAUTHN_RP_ID = _render_host
