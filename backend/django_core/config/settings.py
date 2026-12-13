"""Django settings for Zariya (primary backend). All configuration comes from environment
variables (`.env` at the repo root is loaded for local development)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent          # backend/django_core
REPO_ROOT = BASE_DIR.parent.parent
load_dotenv(REPO_ROOT / ".env", override=False)


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def env_list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


ZARIYA_ENV = os.environ.get("ZARIYA_ENV", "development")
DEBUG = env_bool("DJANGO_DEBUG", ZARIYA_ENV == "development")
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if ZARIYA_ENV == "production":
        raise RuntimeError("DJANGO_SECRET_KEY must be set in production")
    SECRET_KEY = "dev-insecure-key-not-for-production"
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
# Vercel (ADR-0016) sets these at runtime: this deployment's own URL, its branch URL and the production domain.
# Only this project's hosts are added (not every *.vercel.app).
ON_VERCEL = os.environ.get("VERCEL") == "1"
for _name in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
    _host = os.environ.get(_name, "").strip()
    if _host and _host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_host)
        CSRF_TRUSTED_ORIGINS.append(f"https://{_host}")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.accounts",
    "apps.catalog",
    "apps.sources",
    "apps.prices",
    "apps.ingestion",
    "apps.analytics",
    "apps.weather",
    "apps.forecasts",
    "apps.assistant",
    "rest_framework",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # serves the admin's CSS/JS from the app itself (Vercel deployment, ADR-0016); harmless locally
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"

# PostgreSQL is the project database. If POSTGRES_HOST is not set (e.g. before Docker is
# running), Django falls back to a local SQLite file so unit tests and admin work offline.
if os.environ.get("POSTGRES_HOST"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "zariya"),
        "USER": os.environ.get("POSTGRES_USER", "zariya"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ["POSTGRES_HOST"],
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        # 0 = close after each request. `runserver` starts a thread per request, so persistent connections leak
        # there and fill Supabase's session pooler (15 clients). Raise via env only under a real app server.
        "CONN_MAX_AGE": int(os.environ.get("POSTGRES_CONN_MAX_AGE", "0")),
        "OPTIONS": {"connect_timeout": int(os.environ.get("POSTGRES_CONNECT_TIMEOUT", "10")),
                    # Supabase / managed Postgres require TLS: POSTGRES_SSLMODE=require
                    **({"sslmode": os.environ["POSTGRES_SSLMODE"]} if os.environ.get("POSTGRES_SSLMODE") else {}),
                    # Supabase transaction pooler (port 6543, serverless on Vercel): no prepared statements
                    **({"prepare_threshold": None} if os.environ.get("POSTGRES_POOL_MODE") == "transaction" else {})},
        # a transaction pooler hands each transaction to any server connection: no server-side cursors
        "DISABLE_SERVER_SIDE_CURSORS": os.environ.get("POSTGRES_POOL_MODE") == "transaction",
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = os.environ.get("ZARIYA_TIMEZONE", "Asia/Karachi")
USE_I18N = True
USE_TZ = True  # timestamps stored in UTC

# Vercel (ADR-0016): /api/* is the only path routed to Django besides /admin/, so the admin's files live under
# /api/static/ there (DJANGO_STATIC_URL). WhiteNoise serves them straight from the installed apps (no collectstatic).
STATIC_URL = os.environ.get("DJANGO_STATIC_URL", "static/")
# only needed for `collectstatic` (not used on Vercel: WhiteNoise reads the apps' static folders directly)
STATIC_ROOT = os.environ.get("DJANGO_STATIC_ROOT") or None
WHITENOISE_USE_FINDERS = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

if not DEBUG:
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
if env_bool("DJANGO_BEHIND_PROXY"):        # Vercel terminates HTTPS and forwards the scheme
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
}


# Public API is read-only market data (no personal data): anonymous GET allowed, JSON only.
# Authentication/throttling for write and assistant endpoints come with Sprint 5/6.
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    # the assistant calls a rate-limited LLM (free tier): its own, lower limit per client
    "DEFAULT_THROTTLE_RATES": {"anon": "120/minute", "assistant": os.environ.get("ASSISTANT_RATE", "10/minute")},
    "COERCE_DECIMAL_TO_STRING": False,
}

# FastAPI ML service (internal HTTP, ARCHITECTURE §5.2/5.3). Django calls it only from `regenerate_forecasts` and
# the health check; pages read stored forecasts, so they keep working while it is down.
# `localhost` can hang on Windows (IPv6 first, the service listens on IPv4), so it is pinned to 127.0.0.1.
# Empty = no ML service next to this app (Vercel): forecasts are made by the weekly GitHub Actions job (ADR-0016).
ML_SERVICE_URL = os.environ.get("FASTAPI_ML_BASE_URL", "" if ON_VERCEL else "http://127.0.0.1:8001").rstrip("/").replace("://localhost", "://127.0.0.1")
ML_INTERNAL_TOKEN = os.environ.get("FASTAPI_ML_INTERNAL_TOKEN", "")
ML_TIMEOUT_SECONDS = float(os.environ.get("FASTAPI_ML_TIMEOUT_SECONDS", "30"))   # first request loads history + model
ZARIYA_MODEL_DIR = os.environ.get("ZARIYA_MODEL_DIR", "")
