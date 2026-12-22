"""
Settings shared by every environment.

Nothing here should hardcode a secret, a host, or a credential — everything
that varies between local/CI/production comes from the environment. See
docs/DECISIONS.md before changing anything here.
"""

import datetime as dt
import mimetypes
import re
from pathlib import Path

import environ
from corsheaders.defaults import default_headers

# backend/config/settings/base.py -> backend/config/settings -> backend/config -> backend/
BASE_DIR = Path(__file__).resolve().parent.parent.parent
REPO_ROOT = BASE_DIR.parent

env = environ.Env()
_env_file = REPO_ROOT / ".env"
if _env_file.exists():
    environ.Env.read_env(str(_env_file))

SECRET_KEY = env("DJANGO_SECRET_KEY")

DEBUG = False
ALLOWED_HOSTS: list[str] = []

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "core",
    "tenants",
    "accounts",
    "catalog",
    "specialists",
    "scheduling",
    "booking",
    "payments",
    "notifications",
    "reviews",
    "gallery",
    "ai_assistant",
]

AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    # As high as possible, and before CommonMiddleware in particular, per
    # django-cors-headers' own docs: it must see the request before any
    # middleware that can short-circuit with a response (CommonMiddleware's
    # APPEND_SLASH / redirect handling), so the CORS headers are attached to
    # those responses too.
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Last: see tenants.middleware.TenantResolutionMiddleware's docstring and
    # docs/DECISIONS.md § Stage 3 decisions for why.
    "tenants.middleware.TenantResolutionMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": env.db("DATABASE_URL"),
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Storage is always UTC. Rendering a salon's local time is an application-
# layer concern (per-Salon timezone field), not a global Django setting —
# see docs/DECISIONS.md.
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"

# --- Media (salon photos) -----------------------------------------------------
#
# docs/DECISIONS.md § Salon onboarding, "Photo storage and processing". In the
# container MEDIA_ROOT is /app/media, which is backend/media/ on the host
# (gitignored, kept out of the image by backend/.dockerignore). MEDIA_URL is
# required and absolute: the API returns photo URLs from the storage, never
# built from the request host, because Next.js server fetches reach the
# backend through the internal container host. The core.E001 system check
# (core/checks.py) refuses a relative value. In development it matches
# HOST_BACKEND_PORT.
MEDIA_ROOT = env("MEDIA_ROOT", default=str(BASE_DIR / "media"))
MEDIA_URL = env("MEDIA_URL")
# Python 3.12 does not know WebP, so photos were served as octet-stream and downloaded.
mimetypes.add_type("image/webp", ".webp")

# Setting STORAGES replaces Django's default, so both keys are listed.
# Production photo storage is decided in Stage 23.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Redis / Celery -------------------------------------------------------

REDIS_URL = env("REDIS_URL")

CELERY_BROKER_URL = env("CELERY_BROKER_URL")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

# --- Cache (DRF throttling) -------------------------------------------------
#
# DRF's throttle classes count requests through the Django cache. A separate
# Redis logical DB from the Celery broker (0) and result backend (1) —
# docs/DECISIONS.md § Stage 3 decisions — to keep throttle keys from ever
# colliding with Celery's own. LocMemCache (the Django default when CACHES is
# unset) is per-process: behind multiple gunicorn/uvicorn workers, each one
# would keep its own counter and the effective rate limit becomes
# (configured rate × worker count), silently. DB 3 holds the AI assistant's
# chat sessions (ASSISTANT_REDIS_URL below), so throttle keys and chat
# history never share a DB.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("REDIS_CACHE_URL"),
    }
}

# --- AI assistant session store ------------------------------------------------
#
# Chat history for ai_assistant.session_store, on its own Redis logical DB
# (3). A direct redis-py client, not the Django cache: the cache API has no
# atomic append (docs/DECISIONS.md § "Sub-step 5 details").
ASSISTANT_REDIS_URL = env("ASSISTANT_REDIS_URL")

# --- AI assistant: model provider ---------------------------------------------
#
# docs/DECISIONS.md § "Sub-step 10 details", "Settings". ASSISTANT_PROVIDER
# is "mock" (default) or "openai"; with "openai", the API key and the
# safety_identifier secret are required (system check in
# ai_assistant/checks.py). The per-call timeout, retries and
# max_output_tokens are constants in the adapter, deliberately not here:
# the timeout is bound by the deadline + timeout < 120 s rule.
ASSISTANT_PROVIDER = env("ASSISTANT_PROVIDER", default="mock")
ASSISTANT_OPENAI_API_KEY = env("ASSISTANT_OPENAI_API_KEY", default="")
ASSISTANT_OPENAI_MODEL = env("ASSISTANT_OPENAI_MODEL", default="gpt-6-luna")
ASSISTANT_OPENAI_REASONING_EFFORT = env("ASSISTANT_OPENAI_REASONING_EFFORT", default="low")
# HMAC key for the safety_identifier sent to the model provider
# (ai_assistant.safety_identifier). Its own secret, never SECRET_KEY.
ASSISTANT_SAFETY_IDENTIFIER_SECRET = env("ASSISTANT_SAFETY_IDENTIFIER_SECRET", default="")

# --- DRF / JWT ---------------------------------------------------------------

REST_FRAMEWORK = {
    # Fail closed: a future view that forgets its permission class requires
    # auth by default rather than being silently open (docs/DECISIONS.md §
    # Stage 3 decisions). Auth endpoints opt out individually with AllowAny.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    # Retargeted onto Account in Stage 3-R.E (docs/DECISIONS.md) — see
    # accounts.authentication.AccountJWTAuthentication for the
    # identity_model claim guard this depends on.
    # Cookie transport first (browser clients, docs/DECISIONS.md § Stage 12),
    # header-based Bearer kept as a fallback for non-browser clients — the
    # cookie class returns None when its cookie is absent so DRF falls through.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.authentication.AccountJWTCookieAuthentication",
        "accounts.authentication.AccountJWTAuthentication",
    ],
    # DRF's defaults, with a JSON parser that refuses infinite numbers and
    # too deep nesting (core/parsers.py).
    "DEFAULT_PARSER_CLASSES": [
        "core.parsers.SafeJSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    # Fixed default page size, overridable up to a capped maximum
    # (docs/ARCHITECTURE.md § 13, core/pagination.py).
    "DEFAULT_PAGINATION_CLASS": "core.pagination.DefaultPagination",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    # Rates and reasoning recorded in docs/DECISIONS.md § Stage 3 decisions
    # (register: § Stage 3-R.D.3). guest_token is predeclared for the Stage 3
    # sub-step that adds the endpoint it applies to. password_reset /
    # resend_verification are dormant from Stage 3-R.D.2 (the User-based
    # endpoints that used them were removed) until 3-R.D.4 / 3-R.D.5 re-mount
    # them under the salon prefix — kept as the same lines rather than
    # deleted-and-re-added. register matches those two: it also triggers a
    # third-party email send on our bill.
    "DEFAULT_THROTTLE_RATES": {
        "login": "5/min",
        "register": "3/hour",
        "password_reset": "3/hour",
        "resend_verification": "3/hour",
        # docs/DECISIONS.md § "Item 8 decisions (change email)": keyed by the
        # account (authenticated view), wrong-password attempts included.
        "email_change": "3/hour",
        # docs/DECISIONS.md § "Item 9 decisions (change password): ending
        # sessions": keyed by the account, every request counts.
        "password_change": "5/hour",
        "guest_token": "20/min",
        # docs/DECISIONS.md § "Sub-step 8 details", 8a: the assistant's
        # message POST (ai_assistant/throttles.py).
        "assistant_session": "10/min",
        "assistant_salon_ip": "200/hour",
    },
    "EXCEPTION_HANDLER": "core.exceptions.exception_handler",
}

SIMPLE_JWT = {
    # 15 min access / 7 day refresh, rotating with blacklist-after-rotation:
    # a stolen refresh token is single-use, dead the moment the legitimate
    # client rotates it. The auth cookies' max-age follows these lifetimes:
    # docs/DECISIONS.md, Session renewal and session lifetime, decided
    # 21.09.2026.
    "ACCESS_TOKEN_LIFETIME": dt.timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": dt.timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
}

# --- Email -------------------------------------------------------------------

EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=25)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=False)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="no-reply@bella-beauty-salon.example")

# Base URL of the (not-yet-built, see docs/DECISIONS.md § Frontend cadence)
# frontend, used only to build clickable links in outgoing email. One-time
# credential tokens (email verification, password reset) travel in the URL
# fragment, never a query string — see docs/DECISIONS.md § Stage 3
# decisions (guest token transport). The guest access token is the
# exception: it travels in the URL path instead, being a persistent,
# long-lived resource link rather than a one-time credential — see
# docs/DECISIONS.md § Step (d) decisions (guest-token delivery).
FRONTEND_URL = env("FRONTEND_URL", default="http://{slug}.localhost:3000")

# The platform's registered domain. Each tenant is served from its own
# subdomain (`<slug>.salonhub.com` in prod, `<slug>.localhost:3000` in dev) —
# docs/DECISIONS.md § "Frontend routing: subdomain-based". "salonhub.com" is a
# placeholder, NOT a confirmed purchased domain — same caveat as FRONTEND_URL;
# update it (here and in .env / .env.example) when the real one is decided.
PLATFORM_DOMAIN = env("PLATFORM_DOMAIN", default="salonhub.com")

# Django's own token generator (used for password reset) reads this directly.
# Short: a live reset token is the highest-value credential in this scheme
# and is normally acted on within minutes of being requested
# (docs/DECISIONS.md § Stage 3 decisions).
PASSWORD_RESET_TIMEOUT = 60 * 60  # 1 hour

# --- Payments: WayForPay -----------------------------------------------------
# Optional, empty-string default — mirrors EMAIL_HOST_USER's pattern above,
# not DJANGO_SECRET_KEY's hard-required one — so `docker compose up` boots
# without real sandbox keys. WayForPayProvider is not wired as any view's
# default provider_class yet; MockPaymentProvider remains the default
# everywhere (docs/DECISIONS.md § "WayForPayProvider: first-time technical
# conventions").
WAYFORPAY_MERCHANT_ACCOUNT = env("WAYFORPAY_MERCHANT_ACCOUNT", default="")
WAYFORPAY_SECRET_KEY = env("WAYFORPAY_SECRET_KEY", default="")
WAYFORPAY_DOMAIN_NAME = env("WAYFORPAY_DOMAIN_NAME", default="")
# Callback URL passed as Create Invoice's serviceUrl — where WayForPay POSTs
# the payment-status webhook. Same optional/empty-default pattern as the
# three settings above.
WAYFORPAY_SERVICE_URL = env("WAYFORPAY_SERVICE_URL", default="")

# --- CORS ------------------------------------------------------------------
#
# The browser frontend calls this API from a different origin and must send
# the httpOnly session cookie, so credentialed cross-origin requests are
# allowed — see docs/DECISIONS.md § Stage 12.
CORS_ALLOW_CREDENTIALS = True
# Each tenant is a distinct origin (`<slug>.salonhub.com` /
# `<slug>.localhost:3000`), so a fixed CORS_ALLOWED_ORIGINS list cannot express
# "any salon subdomain" — docs/DECISIONS.md § "Frontend routing:
# subdomain-based". Both patterns are fully anchored (^...$): an unanchored
# pattern would accept a suffix-spoofed host like
# `bella.localhost:3000.evil.com`. With no allowlist django-cors-headers fails
# safe and blocks every cross-origin request; do NOT substitute
# CORS_ALLOW_ALL_ORIGINS here.
CORS_ALLOWED_ORIGIN_REGEXES = [
    r"^http://[\w-]+\.localhost:3000$",
    rf"^https://[\w-]+\.{re.escape(PLATFORM_DOMAIN)}$",
]

# guestApiRequest (frontend/src/lib/api/guestClient.ts) sends a custom
# X-Guest-Token header on every guest-token-authenticated request
# (detail/cancel/pay), which forces a CORS preflight. django-cors-headers'
# own default_headers list doesn't include it, so the preflight never
# advertised it as allowed and the browser silently blocked the real
# request after a 200 OPTIONS — extend, don't replace, the defaults so
# Content-Type and the rest keep working.
#
# The assistant widget sends and reads X-Assistant-Session (docs/DECISIONS.md
# § "Sub-step 7 details"), so it is allowed here as well.
CORS_ALLOW_HEADERS = [*default_headers, "x-guest-token", "x-assistant-session"]

# A cross-origin fetch can read only the safelisted response headers unless
# others are exposed. The assistant widget must read the new session id from
# X-Assistant-Session on the response; without this it silently gets null.
CORS_EXPOSE_HEADERS = ["x-assistant-session"]

# --- CSRF ------------------------------------------------------------------
#
# The Account session rides an httpOnly cookie, so unsafe cookie-authenticated
# requests are CSRF-checked manually via Django's engine (accounts/csrf.py,
# docs/DECISIONS.md § Stage 12). The csrftoken cookie must be JS-readable —
# the frontend echoes its value in the X-CSRFToken header — so HTTPONLY is
# explicitly False (also the Django default; stated here to make the intent
# visible against the httpOnly session cookies). SameSite matches the auth
# cookies. CSRF_COOKIE_SECURE is set in production.py alongside the other
# _SECURE flags. Cookie/header names stay at their Django defaults
# (csrftoken / X-CSRFToken).
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False
# Django's CSRF origin check must accept unsafe requests coming from any salon
# subdomain — docs/DECISIONS.md § "Frontend routing: subdomain-based". Django
# supports a leading-wildcard host here. Same dev + prod pair as
# CORS_ALLOWED_ORIGIN_REGEXES above: without the dev entry, Django's Origin
# check 403s every local POST/PUT/PATCH/DELETE from the dev frontend
# (`http://<slug>.localhost:3000`) even with a perfectly matching CSRF
# cookie/header — the prod-only `https://*.<PLATFORM_DOMAIN>` entry was
# missing this (found + reproduced 19.09.2026: "CSRF Failed: Origin checking
# failed - http://bella-demo.localhost:3000 does not match any trusted
# origins.").
CSRF_TRUSTED_ORIGINS = ["http://*.localhost:3000", f"https://*.{PLATFORM_DOMAIN}"]

# --- Logging -----------------------------------------------------------------
#
# Without this, app loggers (logging.getLogger(__name__) anywhere outside the
# "django"/"django.server" namespaces — e.g. payments.views,
# payments.providers.wayforpay) have no handler of their own, so they
# propagate to the root logger. Django's own DEFAULT_LOGGING never configures
# a root logger or a catch-all handler, so with no LOGGING setting at all the
# root logger falls back to logging.lastResort, which only emits WARNING and
# above — every logger.info()/logger.debug() call in app code is silently
# dropped, while django.server's own access log line (its own explicitly
# configured logger+handler) keeps appearing regardless. This is not
# PYTHONUNBUFFERED (already set to 1 in Dockerfile) — the record never
# reaches a handler at all, buffered or not.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
}
