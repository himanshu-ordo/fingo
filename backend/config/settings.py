"""Django settings for FINGO.

One settings module, driven entirely by the environment. Defaults are the safe
production values, so a missing variable fails loudly instead of opening a hole.
"""

import tempfile
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")  # Real environment variables win over the file.

# --- Core -------------------------------------------------------------------

DEBUG = env.bool("DEBUG", default=False)
SECRET_KEY = env.str("SECRET_KEY")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"] if DEBUG else [])
if railway_domain := env.str("RAILWAY_PUBLIC_DOMAIN", default=""):
    # The second host is the one Railway's health checks use.
    ALLOWED_HOSTS += [railway_domain, "healthcheck.railway.app"]
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# Unauthenticated diagnostic endpoints (/api/v1/system/...). Off in production.
ENABLE_DIAGNOSTICS = env.bool("ENABLE_DIAGNOSTICS", default=DEBUG)

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "rest_framework",
    "apps.accounts",
    "apps.ai",
    "apps.core",
    "apps.exports",
    "apps.jobs",
    "apps.projects",
    "apps.testing",
]

MIDDLEWARE = [
    "apps.core.correlation.CorrelationMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "apps.core.security.SecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# --- Database (Supabase PostgreSQL) -------------------------------------------

DATABASES = {"default": env.db_url("DATABASE_URL", engine="django.db.backends.postgresql")}
_db = DATABASES["default"]
_db["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
_db["CONN_HEALTH_CHECKS"] = True
_db.setdefault("OPTIONS", {}).setdefault("connect_timeout", 5)
if _pool_idle := env.int("DB_POOL_IDLE_SECONDS", default=0):
    # Requests share connections, and one that is unused for so long is closed.
    _db["CONN_MAX_AGE"] = 0
    _db["OPTIONS"]["pool"] = {"min_size": 0, "max_size": 8, "max_idle": _pool_idle, "timeout": 5}
if not DEBUG:
    _db["OPTIONS"].setdefault("sslmode", "require")
if str(_db.get("PORT")) == "6543":
    # Supabase's transaction pooler hands each transaction a different backend,
    # which breaks server-side cursors.
    _db["DISABLE_SERVER_SIDE_CURSORS"] = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Authentication -------------------------------------------------------------

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]

CSRF_FAILURE_VIEW = "apps.core.api.csrf_failure"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
# The host terminates TLS at its edge and forwards the original scheme.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = not DEBUG
# The host's own health checks come without HTTPS.
SECURE_REDIRECT_EXEMPT = [r"^api/v1/health/"]
# Browsers that were here once use nothing but HTTPS for a year.
SECURE_HSTS_SECONDS = 0 if DEBUG else 365 * 24 * 60 * 60
# Subdomains and the preload list are for a domain of our own. This one belongs to the host.
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]

# --- API ------------------------------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.accounts.authentication.SessionAuthentication"],
    # Closed by default: a public endpoint has to say so.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.api.Pagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "apps.core.api.exception_handler",
    # For everything that has no limit of its own.
    "DEFAULT_THROTTLE_CLASSES": ["apps.core.throttling.ApiThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "api": "600/min",
        "login_ip": "30/min",
        "login_email": "30/hour",
        # Automated browser tests register many users from one address.
        "register_ip": env.str("REGISTER_LIMIT", default="1000/hour" if DEBUG else "20/hour"),
        "project_create": "1000/hour" if DEBUG else "60/hour",
        # Per user. All users share Google's daily limit: 20 requests per model on the free plan.
        "ai_generate": "1000/day" if DEBUG else "10/day",
        "job_create": "60/min",
        "export": "1000/hour" if DEBUG else "60/hour",
        "file_write": "240/min",
        "preview": "120/min",
        # Each one keeps a browser busy, and there is only one.
        "website_test": "1000/hour" if DEBUG else "30/hour",
        "file_upload": "1000/hour" if DEBUG else "100/hour",
    },
}
# Railway's edge sets X-Real-IP itself. Anywhere else a client could forge it.
TRUST_X_REAL_IP = bool(railway_domain)

# --- Redis and Celery -------------------------------------------------------------

REDIS_URL = env.str("REDIS_URL")

CACHES = {
    "default": {
        "BACKEND": "apps.core.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "KEY_PREFIX": "fingo",
        "OPTIONS": {"socket_connect_timeout": 2, "socket_timeout": 2},
    }
}

CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_RESULT_EXPIRES = 60 * 60
CELERY_TASK_DEFAULT_QUEUE = env.str("CELERY_QUEUE", default="default")
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 10 * 60
CELERY_TASK_SOFT_TIME_LIMIT = 9 * 60
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
# Workers log in the same format as the API, including the correlation ID.
CELERY_WORKER_HIJACK_ROOT_LOGGER = False
RELAY_SECONDS = 15
CELERY_BEAT_SCHEDULE = {
    # If the worker is busy, old copies are dropped instead of piling up.
    "jobs-relay": {
        "task": "jobs.relay",
        "schedule": RELAY_SECONDS,
        "options": {"expires": RELAY_SECONDS},
    },
    "jobs-clean": {"task": "jobs.clean", "schedule": crontab(hour=3, minute=30)},
}
# Touched every few seconds as long as the worker does its work. Empty turns that off.
WORKER_ALIVE_FILE = env.str("WORKER_ALIVE_FILE", default="")
CELERY_BEAT_SCHEDULE_FILENAME = str(Path(tempfile.gettempdir()) / "fingo-celerybeat")
# Fail fast when Redis is down, so an API request returns 503 instead of hanging.
CELERY_BROKER_TRANSPORT_OPTIONS = {"socket_connect_timeout": 2, "socket_timeout": 5}
CELERY_TASK_PUBLISH_RETRY_POLICY = {"max_retries": 1, "interval_start": 0, "interval_max": 0.2}
CELERY_REDIS_SOCKET_CONNECT_TIMEOUT = 2
CELERY_REDIS_SOCKET_TIMEOUT = 5
CELERY_RESULT_BACKEND_TRANSPORT_OPTIONS = {
    "retry_policy": {"max_retries": 1, "interval_start": 0, "interval_max": 0.2}
}

# --- AI ---------------------------------------------------------------------------------

# "gemini", or "mock" for made-up answers without a key. Empty turns building off.
AI_PROVIDER = env.str("AI_PROVIDER", default="")
AI_MODEL = env.str("AI_MODEL", default="")
# Only the worker needs this. The API never talks to the provider.
GEMINI_API_KEY = env.str("GEMINI_API_KEY", default="")

# --- Supabase Storage -----------------------------------------------------------------

# Optional: without a URL, uploads answer 503 and everything else works.
SUPABASE_URL = env.str("SUPABASE_URL", default="")
SUPABASE_SECRET_KEY = env.str("SUPABASE_SECRET_KEY") if SUPABASE_URL else ""
SUPABASE_STORAGE_BUCKET = env.str("SUPABASE_STORAGE_BUCKET", default="fingo-assets")
# Larger uploads go to a temporary file on disk instead of memory.
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
# JSON bodies. A text file may be 512 KB, and escaping can make it larger.
DATA_UPLOAD_MAX_MEMORY_SIZE = 4 * 1024 * 1024

# --- Internal execution service -----------------------------------------------------

# Optional: without a URL, calls to the service fail cleanly and the rest of the API works.
EXECUTION_SERVICE_URL = env.str("EXECUTION_SERVICE_URL", default="")
if EXECUTION_SERVICE_URL and "://" not in EXECUTION_SERVICE_URL:
    # Private networks usually give a bare host:port.
    EXECUTION_SERVICE_URL = f"http://{EXECUTION_SERVICE_URL}"
EXECUTION_SERVICE_TOKEN = env.str("EXECUTION_SERVICE_TOKEN") if EXECUTION_SERVICE_URL else ""
EXECUTION_SERVICE_TIMEOUT = env.float("EXECUTION_SERVICE_TIMEOUT", default=3.0)
# Where browsers find previews. It must be another website than this one, or generated code would
# share its cookies. Empty turns previews off.
PREVIEW_URL = env.str("PREVIEW_URL", default="")

# --- Internationalisation, static files, logging --------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# The built React app. Set in the Docker image; in development Vite serves it instead.
FRONTEND_DIST = env.str("FRONTEND_DIST", default="")
if FRONTEND_DIST:
    WHITENOISE_ROOT = FRONTEND_DIST
    # Vite puts a content hash in these names, so browsers can keep them for good.
    WHITENOISE_IMMUTABLE_FILE_TEST = r"^/assets/.+-[\w-]{8}\.\w+$"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"correlation": {"()": "apps.core.correlation.LogFilter"}},
    "formatters": {
        "line": {"format": "%(asctime)s %(levelname)s %(name)s [%(correlation_id)s] %(message)s"}
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "line",
            "filters": ["correlation"],
        }
    },
    "root": {"handlers": ["console"], "level": env.str("LOG_LEVEL", default="INFO")},
    # Celery's own lines about every task would bury the rest: the relay alone runs all day.
    "loggers": {
        name: {"level": "WARNING"}
        for name in ("celery.beat", "celery.worker.strategy", "celery.app.trace")
    },
}
