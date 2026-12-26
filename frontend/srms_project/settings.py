
"""
Django settings for srms_project project.
"""

from pathlib import Path
import os
import sys
from urllib.parse import parse_qs, unquote, urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

sys.path.append(str(BASE_DIR.parent / "backend"))

# SECURITY

DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() in {
    "1", "true", "yes"
}

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")

if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError(
            "DJANGO_SECRET_KEY must be set when DEBUG is disabled."
        )
    SECRET_KEY = "unsafe-local-development-key-change-me"

elif not DEBUG and len(SECRET_KEY) < 50:
    raise RuntimeError(
        "DJANGO_SECRET_KEY must contain at least 50 characters in production."
    )

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1"
    ).split(",")
    if host.strip()
]

# APPLICATION DEFINITION

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "records",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "srms_project.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "srms_project.wsgi.application"

# DATABASE

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

database_url = os.environ.get("DATABASE_URL")

if not database_url and (
    not DEBUG or os.environ.get("VERCEL") == "1"
):
    raise RuntimeError(
        "DATABASE_URL must be set for production deployments; "
        "SQLite is local-development only."
    )

if database_url:
    parsed = urlparse(database_url)

    if parsed.scheme in {"postgres", "postgresql"}:
        query = parse_qs(parsed.query)

        DATABASES["default"] = {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parsed.path.lstrip("/"),
            "USER": unquote(parsed.username or ""),
            "PASSWORD": unquote(parsed.password or ""),
            "HOST": parsed.hostname or "",
            "PORT": parsed.port or "5432",
            "CONN_MAX_AGE": int(
                os.environ.get("DB_CONN_MAX_AGE", "0")
            ),
            "OPTIONS": {
                "sslmode": os.environ.get(
                    "DB_SSLMODE",
                    query.get("sslmode", ["require"])[0]
                ),
                "prepare_threshold": None,
            },
        }

    else:
        raise RuntimeError(
            "DATABASE_URL must use a PostgreSQL URL; "
            "omit it for local SQLite."
        )

# PASSWORD VALIDATION

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# INTERNATIONALIZATION

LANGUAGE_CODE = "en-us"

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True

# STATIC FILES

STATIC_URL = "/static/"

STATIC_ROOT = BASE_DIR / "staticfiles"

# Production uses WhiteNoise's hashed manifest. Django's test client does
# not run collectstatic, so use the regular staticfiles storage during tests.
STATICFILES_STORAGE_BACKEND = (
    "django.contrib.staticfiles.storage.StaticFilesStorage"
    if "test" in sys.argv
    else "whitenoise.storage.CompressedManifestStaticFilesStorage"
)

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": STATICFILES_STORAGE_BACKEND,
    },
}

# DEFAULT PRIMARY KEY

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# CSRF

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "CSRF_TRUSTED_ORIGINS", ""
    ).split(",")
    if origin.strip()
]

# AUTHENTICATION

LOGIN_URL = "records:login"

LOGIN_REDIRECT_URL = "records:dashboard"

LOGOUT_REDIRECT_URL = "records:login"

# PRODUCTION SECURITY

if not DEBUG:
    SECURE_CONTENT_TYPE_NOSNIFF = True

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = True

    CSRF_COOKIE_HTTPONLY = True
    CSRF_COOKIE_SECURE = True

    SECURE_REFERRER_POLICY = "same-origin"

    X_FRAME_OPTIONS = "DENY"

    SECURE_SSL_REDIRECT = os.environ.get(
        "SECURE_SSL_REDIRECT", "true"
    ).lower() in {"1", "true", "yes"}

    SECURE_HSTS_SECONDS = int(
        os.environ.get("SECURE_HSTS_SECONDS", "0")
    )

    SECURE_HSTS_INCLUDE_SUBDOMAINS = os.environ.get(
        "SECURE_HSTS_INCLUDE_SUBDOMAINS", "false"
    ).lower() in {"1", "true", "yes"}

    SECURE_HSTS_PRELOAD = os.environ.get(
        "SECURE_HSTS_PRELOAD", "false"
    ).lower() in {"1", "true", "yes"}
