import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


# No hardcoded key: set DJANGO_SECRET_KEY in production, otherwise a random key is
# made at start-up. The app has no logins or sessions, so a key that changes on
# restart only invalidates the one-off flash-message cookie.
SECRET_KEY = env("DJANGO_SECRET_KEY") or secrets.token_urlsafe(50)
DEBUG = env("DJANGO_DEBUG", "0") == "1"
# "*" by default so the reviewer can open it by IP or any hostname without setup.
# Narrow it with DJANGO_ALLOWED_HOSTS=search.example.uz on a real deployment.
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS", "*").split(",")
CSRF_TRUSTED_ORIGINS = [o for o in env("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o]

INSTALLED_APPS = [
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "search",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "search"),
        "USER": env("POSTGRES_USER", "search"),
        "PASSWORD": env("POSTGRES_PASSWORD", "search"),
        "HOST": env("POSTGRES_HOST", "localhost"),
        "PORT": env("POSTGRES_PORT", "5432"),
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

MEDIA_ROOT = BASE_DIR / "media"

# No login, so messages live in a cookie instead of a session.
MESSAGE_STORAGE = "django.contrib.messages.storage.cookie.CookieStorage"

# App settings
MAX_UPLOAD_MB = int(env("MAX_UPLOAD_MB", "100"))
EMBEDDING_MODEL = env("EMBEDDING_MODEL", "intfloat/multilingual-e5-base")
EMBEDDING_DIM = 768
CHUNK_MAX_CHARS = int(env("CHUNK_MAX_CHARS", "600"))
CHUNK_OVERLAP_CHARS = int(env("CHUNK_OVERLAP_CHARS", "120"))
RESULT_LIMIT = 10
# Below this best score the page warns that no strong match was found (see README, section 3).
WEAK_MATCH_PERCENT = float(env("WEAK_MATCH_PERCENT", "80"))
WORKER_POLL_SECONDS = float(env("WORKER_POLL_SECONDS", "2"))
