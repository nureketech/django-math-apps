"""ТүсінМат баптаулары.

Барлық құпия мән .env файлынан оқылады (.env.example үлгісін қараңыз).
"""

import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def env_list(name):
    return [item.strip() for item in os.environ.get(name, "").split(",") if item.strip()]


DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-change-me"
    else:
        raise ImproperlyConfigured(".env файлында DJANGO_SECRET_KEY толтырылмаған.")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS")
if DEBUG and not ALLOWED_HOSTS:
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]

SITE_URL = os.environ.get("SITE_URL", "").rstrip("/")
CSRF_TRUSTED_ORIGINS = [SITE_URL] if SITE_URL.startswith("http") else []

INSTALLED_APPS = [
    # core бірінші тұрады: registration/* шаблондарымыз admin-нің шаблондарын жабуы үшін
    "core",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "django_tailwind_cli",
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

ROOT_URLCONF = "tusinmat.urls"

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
                "core.context_processors.platform",
            ],
        },
    },
]

WSGI_APPLICATION = "tusinmat.wsgi.application"

# PostgreSQL-ге ауысу үшін тек осы баптауды өзгерту жеткілікті.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        # Бір сынып бірден жауап бергенде «database is locked» болмауы үшін: WAL, күту уақыты, IMMEDIATE
        "OPTIONS": {
            "timeout": 20,
            "transaction_mode": "IMMEDIATE",
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
        },
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "core.validators.MinimumLengthValidator"},
    {"NAME": "core.validators.NumericPasswordValidator"},
]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "home"

# Интерфейс тілі — қазақша
LANGUAGE_CODE = "kk"
LANGUAGES = [("kk", "Қазақша")]
TIME_ZONE = "Asia/Almaty"
USE_I18N = True
USE_TZ = True
LOCALE_PATHS = [BASE_DIR / "locale"]

# Статикалық файлдар: бәрі жергілікті, CDN жоқ
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# Tailwind дайын CSS-ін осы папкаға жазады (assets/dist/css/tailwind.css).
STATICFILES_DIRS = [BASE_DIR / "assets" / "dist"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
WHITENOISE_MANIFEST_STRICT = False
# Тесттерде collectstatic іске қосылмайды, сондықтан қарапайым сақтау қолданылады.
if len(sys.argv) > 1 and sys.argv[1] == "test":
    STORAGES["staticfiles"] = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}

# Мұғалім жүктеген суреттер (есептің суреті). Хостингте /media/ папкасын веб-сервер береді
# (PythonAnywhere: Web → Static files). SERVE_MEDIA=True болса, Django өзі береді.
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
SERVE_MEDIA = env_bool("SERVE_MEDIA", DEBUG)
CARD_IMAGE_MAX_MB = 10

# Tailwind CSS 4 (django-tailwind-cli, Node.js-сіз)
TAILWIND_CLI_VERSION = "4.3.5"
TAILWIND_CLI_SRC_CSS = "assets/css/source.css"
TAILWIND_CLI_DIST_CSS = "css/tailwind.css"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Хаттар: EMAIL_HOST бос болса, хат консольге шығады
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
if EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587") or 587)
    EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
    DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "") or EMAIL_HOST_USER
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    DEFAULT_FROM_EMAIL = "webmaster@localhost"

# Хостингте (DEBUG=False) қауіпсіздік
if not DEBUG:
    SESSION_COOKIE_SECURE = SITE_URL.startswith("https")
    CSRF_COOKIE_SECURE = SITE_URL.startswith("https")
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"

# Сайт nginx артында тұрса (deploy/nginx.conf): HTTPS пен оқушының IP-і прокси тақырыптарынан алынады.
# Тек прокси өзі осы тақырыптарды қоятын болса ғана True қойыңыз — әйтпесе оларды кез келген адам жасай алады.
BEHIND_PROXY = env_bool("BEHIND_PROXY", False)
if BEHIND_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Қателер журналға (gunicorn → systemd journal) шығады: journalctl -u tusinmat
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {"django": {"handlers": ["console"], "level": "WARNING", "propagate": False}},
}

# ЖИ — кілттер тек серверде. AI_PROVIDER: anthropic (Claude) немесе openai (ChatGPT)
AI_PROVIDER = (os.environ.get("AI_PROVIDER", "") or "anthropic").strip().lower()
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "") or "gpt-5.4-mini"
# Ойлайтын модельдер үшін (gpt-5, o-сериясы): low — жылдам, medium/high — баяу, бірақ мұқият
OPENAI_REASONING_EFFORT = os.environ.get("OPENAI_REASONING_EFFORT", "") or "low"

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "") or "claude-sonnet-5-5"
# Ойлану тереңдігі: low — жылдам (60 секундқа сыю үшін), medium/high — баяу, бірақ мұқият
ANTHROPIC_EFFORT = os.environ.get("ANTHROPIC_EFFORT", "") or "low"
DAILY_GENERATION_LIMIT = int(os.environ.get("DAILY_GENERATION_LIMIT", "30") or 30)

# Тіркелуге шақыру коды: бос болса, тіркелу ашық. Бірнеше код — үтірмен (мысалы, әр мектепке бөлек).
# Кодты білетін мұғалім ғана тіркеліп, ЖИ кілтін қолдана алады. Бас/кіші әріп пен бос орын ескерілмейді.
REGISTRATION_CODES = env_list("REGISTRATION_CODE")

# Футер мен «Платформа туралы», «Байланыс» беттері. Байланыс деректері тек .env арқылы (кодта сақталмайды).
SITE_AUTHOR = os.environ.get("SITE_AUTHOR", "") or "Адасова Камила"
SITE_ORGANIZATION = os.environ.get("SITE_ORGANIZATION", "") or "№97 жалпы орта білім беретін мектеп, Шымкент"
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "").strip()
CONTACT_PHONE = os.environ.get("CONTACT_PHONE", "").strip()

# Тесттерде нақты ЖИ ешқашан шақырылмайды (ақша жұмсалмайды): кілттер бос, провайдер әдепкі
if len(sys.argv) > 1 and sys.argv[1] == "test":
    AI_PROVIDER = "anthropic"
    OPENAI_API_KEY = ""
    ANTHROPIC_API_KEY = ""
    REGISTRATION_CODES = []  # серверде шақыру коды қойылса да, тесттер әрқашан бірдей жүрсін

# Оқушы беті үшін rate limit. LocMemCache әр процесте бөлек санайды — шамамен шектеуге жеткілікті.
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}
