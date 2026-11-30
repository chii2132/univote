import os
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
IS_VERCEL = os.environ.get("VERCEL") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
if IS_VERCEL and not SECRET_KEY:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY in the Vercel project environment.")
SECRET_KEY = SECRET_KEY or "dev-only-change-this-before-deployment"
DEBUG = os.environ.get(
    "DJANGO_DEBUG", "0" if IS_VERCEL else "1"
).lower() in {"1", "true", "yes"}
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]
vercel_origins = []
for vercel_host_var in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
    vercel_host = os.environ.get(vercel_host_var, "").strip()
    if vercel_host:
        parsed_host = urlsplit(
            vercel_host if "://" in vercel_host else f"//{vercel_host}"
        ).hostname
        if parsed_host and parsed_host not in ALLOWED_HOSTS:
            ALLOWED_HOSTS.append(parsed_host)
        if parsed_host:
            vercel_origins.append(f"https://{parsed_host}")
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
CSRF_TRUSTED_ORIGINS.extend(
    origin for origin in vercel_origins if origin not in CSRF_TRUSTED_ORIGINS
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "storages",
    "voting.apps.VotingConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "eboto.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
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
WSGI_APPLICATION = "eboto.wsgi.application"
ASGI_APPLICATION = "eboto.asgi.application"

database_url = os.environ.get("DATABASE_URL", "").strip()
if database_url:
    import dj_database_url

    database_config = dj_database_url.parse(
        database_url,
        conn_max_age=0,
        ssl_require=IS_VERCEL,
    )
    if IS_VERCEL and database_config["ENGINE"] != "django.db.backends.postgresql":
        raise ImproperlyConfigured(
            "DATABASE_URL must use PostgreSQL on Vercel; SQLite is not persistent or writable."
        )
    DATABASES = {"default": database_config}
elif IS_VERCEL:
    raise ImproperlyConfigured(
        "Set DATABASE_URL to a persistent PostgreSQL database; SQLite is not writable on Vercel."
    )
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_USER_MODEL = "voting.User"
AUTHENTICATION_BACKENDS = ["voting.backends.EmailOrStudentIdBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Manila"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
AWS_STORAGE_BUCKET_NAME = os.environ.get("AWS_STORAGE_BUCKET_NAME", "").strip()
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID", "").strip()
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY", "").strip()
AWS_S3_REGION_NAME = os.environ.get("AWS_S3_REGION_NAME", "").strip()
AWS_S3_ENDPOINT_URL = os.environ.get("AWS_S3_ENDPOINT_URL", "").strip() or None
ENROLLMENT_PROOF_UPLOADS_ENABLED = os.environ.get(
    "DJANGO_ENABLE_ENROLLMENT_UPLOADS", "0" if IS_VERCEL else "1"
).lower() in {"1", "true", "yes"}

if IS_VERCEL and ENROLLMENT_PROOF_UPLOADS_ENABLED and not all(
    (
        AWS_STORAGE_BUCKET_NAME,
        AWS_ACCESS_KEY_ID,
        AWS_SECRET_ACCESS_KEY,
        AWS_S3_REGION_NAME,
    )
):
    raise ImproperlyConfigured(
        "Configure AWS_STORAGE_BUCKET_NAME, AWS_ACCESS_KEY_ID, "
        "AWS_SECRET_ACCESS_KEY, and AWS_S3_REGION_NAME to enable persistent enrollment-proof storage."
    )

if ENROLLMENT_PROOF_UPLOADS_ENABLED and AWS_STORAGE_BUCKET_NAME:
    if not all((AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_S3_REGION_NAME)):
        raise ImproperlyConfigured(
            "S3 storage requires AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, "
            "and AWS_S3_REGION_NAME when AWS_STORAGE_BUCKET_NAME is set."
        )
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": AWS_STORAGE_BUCKET_NAME,
                "access_key": AWS_ACCESS_KEY_ID,
                "secret_key": AWS_SECRET_ACCESS_KEY,
                "region_name": AWS_S3_REGION_NAME,
                "endpoint_url": AWS_S3_ENDPOINT_URL,
                "querystring_auth": True,
                "file_overwrite": False,
                "default_acl": None,
                "signature_version": "s3v4",
            },
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = os.environ.get(
    "DJANGO_SECURE_SSL_REDIRECT", "0" if DEBUG else "1"
).lower() in {"1", "true", "yes"}
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if IS_VERCEL else None
SECURE_HSTS_SECONDS = int(
    os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "31536000" if IS_VERCEL else "0")
)
SECURE_HSTS_INCLUDE_SUBDOMAINS = os.environ.get(
    "DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", "1" if IS_VERCEL else "0"
).lower() in {"1", "true", "yes"}
SECURE_HSTS_PRELOAD = os.environ.get(
    "DJANGO_SECURE_HSTS_PRELOAD", "0"
).lower() in {"1", "true", "yes"}
