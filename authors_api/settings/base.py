from datetime import timedelta
from pathlib import Path

import environ

env = environ.Env()

ROOT_DIR = Path(__file__).resolve().parent.parent.parent

APPS_DIR = ROOT_DIR / "core_apps"


# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = env.bool("DJANGO_DEBUG", False)


# Application definition

DJANGO_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.sites",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.admin",
]


THIRD_PARTY_APPS = [
    "rest_framework",
    "django_filters",
    "django_countries",
    "phonenumber_field",
    "drf_yasg",
    "corsheaders",
    "djcelery_email",
    "djoser",
    "rest_framework_simplejwt",
    "haystack",
    "drf_haystack",
    'rest_framework.authtoken',
    'dj_rest_auth',
    'dj_rest_auth.registration',
        'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',
]

LOCAL_APPS = [
    "core_apps.common",
     "core_apps.chat",
      "core_apps.analytics",

]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.common.BrokenLinkEmailsMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",  # ✅ AJOUT ICI
    "core_apps.common.middleware.DisableCSRFMiddleware",  # ✅ désactive CSRF sur /api/

    
]

ROOT_URLCONF = "authors_api.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [str(APPS_DIR / "templates")],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.template.context_processors.i18n",
                "django.template.context_processors.static",
                "django.template.context_processors.tz",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "authors_api.wsgi.application"


DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["ATOMIC_REQUESTS"] = True

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
]


# Password validation
# https://docs.djangoproject.com/en/3.2/ref/settings/#auth-password-validators
"""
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
"""
# Redis - Channel Layer pour WebSockets
CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {
            'hosts': [('redis', 6379)],
        },
    },
}


AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]



# Internationalization
# https://docs.djangoproject.com/en/3.2/topics/i18n/

LANGUAGE_CODE = "en-us"

TIME_ZONE = 'UTC'

USE_I18N = True

USE_L10N = True

USE_TZ = True

SITE_ID = 1

ADMIN_URL = "supersecret/"
ADMINS = [("""Noel NJUGNONG""", "noel.njugnong@gmail.com")]

MANAGERS = ADMINS


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/3.2/howto/static-files/

STATIC_URL = "/staticfiles/"
STATIC_ROOT = str(ROOT_DIR / "staticfiles")
STATICFILES_DIRS = []
STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
]

MEDIA_URL = "/mediafiles/"
MEDIA_ROOT = str(ROOT_DIR / "mediafiles")
# Default primary key field type
# https://docs.djangoproject.com/en/3.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


CORS_URLS_REGEX = r"^/api/.*$"

CELERY_BROKER_URL = env("CELERY_BROKER")
CELERY_RESULT_BACKEND = env("CELERY_BACKEND")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"

REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "core_apps.common.exceptions.common_exception_handler",
    "NON_FIELD_ERRORS_KEY": "error",
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
         "rest_framework.authentication.TokenAuthentication",
    ),
}


CSRF_TRUSTED_ORIGINS = [
    "http://localhost:3005",
    "https://ongolaba.com",
    "https://www.ongolaba.com",
    "https://api.ongolaba.com",
]


SIMPLE_JWT = {
    "AUTH_HEADER_TYPES": (
        "Bearer",
        "JWT",
    ),
    "ACCESS_TOKEN_LIFETIME": timedelta(days=360),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=360),
    "SIGNING_KEY": env("SIGNING_KEY"),
    "AUTH_HEADER_NAME": "HTTP_AUTHORIZATION",
    "AUTH_TOKEN_CLASSES": ("rest_framework_simplejwt.tokens.AccessToken",),
}

SOCIALACCOUNT_PROVIDERS = {
    'google': {
        'APP': {
            'client_id': '488486495321-485dhif4ab97eukun3dj2gc0j111kadp.apps.googleusercontent.com',
            'secret': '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',
            'key': ''
        }
    }
}


   # 'EMAIL_VERIFICATION': 'app_name.emails.email_verification.EmailVerificationSerializer',
   # 'PASSWORD_RESET_CONFIRM': 'app_name.emails.verification.PasswordResetSerializer',

HAYSTACK_CONNECTIONS = {
    "default": {
        "ENGINE": "haystack.backends.whoosh_backend.WhooshEngine",
        "PATH": ROOT_DIR / "whoosh_index",
    }
}
HAYSTACK_SEARCH_RESULTS_PER_PAGE = 10

HAYSTACK_SIGNAL_PROCESSOR = "haystack.signals.RealtimeSignalProcessor"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "%(levelname)s %(name)-12s %(asctime)s %(module)s "
            "%(process)d %(thread)d %(message)s"
        }
    },
    "handlers": {
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        }
    },
    "root": {"level": "INFO", "handlers": ["console"]},
}


CORS_ORIGIN_ALLOW_ALL = False
CORS_ALLOW_CREDENTIALS = True
CORS_ORIGIN_WHITELIST = (
    'https://ongolaba.com',
    'http://localhost:3005',
    'https://accounts.google.com',
    "https://www.ongolaba.com",
)

# ── Headers personnalisés autorisés (en plus de la liste par défaut) ─────────
# Sans ça, le préflight CORS refuse X-Session-Id et bloque les appels
# driver-profile / driver-documents.
from corsheaders.defaults import default_headers
CORS_ALLOW_HEADERS = (
    'x-session-id',
)



STRIPE_PUBLIC_KEY="pk_test_51MMknIEeXLHhnSMeW3mTfSXVMKH9SIxKgYjGoP9qA2N5PrDESafPoadZMFvF5N4XFNUxPAADYrrs1tdf2lbTNDTi004hrxDM0h"
STRIPE_SECRET_KEY="sk_test_51MMknIEeXLHhnSMe8KGAV2Wjmqo1f4WwJ33uFYX0ynJRH9nRjzDmG8YqlkFQINzZZp0c9vVbz12PkThzYXOrKQpU00hgscn0Uf"

STRIPE_SECRET_WEBHOOK="whsec_mwXBR7ZwLZe5XTFPlDekNrQeFaqrXkNj"

EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"


FILE_UPLOAD_MAX_MEMORY_SIZE = 5242880000


# Configuration Ghost.io
GHOSTIO = {
    # Durée de vie des messages (en heures)
    'MESSAGE_TTL_HOURS': 24,
    # Durée de vie des médias (en heures)
    'MEDIA_TTL_HOURS': 24,
    # Nombre de signalements avant masquage
    'REPORT_THRESHOLD': 3,
    # Anti-spam : messages max par minute par session
    'RATE_LIMIT_PER_MINUTE': 20,
    # Taille max des fichiers uploadés (en Mo)
    'MAX_UPLOAD_SIZE_MB': 10,
    
    'MAX_VIDEO_SIZE_MB': 50,

    # Salons par défaut
    'DEFAULT_ROOMS': [
        {'slug': 'trading-live', 'name': 'TradingLive', 'description': 'Finance & marchés en temps réel'},
        {'slug': 'legal-talk', 'name': 'LegalTalk', 'description': 'Droit & réglementation'},
        {'slug': 'tech-hub', 'name': 'TechHub', 'description': 'Développement & technologie'},
        {'slug': 'general', 'name': 'Général', 'description': 'Discussion libre'},
    ],
    # Mots bannis (filtre middleware)
    'BANNED_WORDS': [
        'spam', 'idiot', 'hate',
    ],
}

# Celery - Tâches asynchrones (nettoyage automatique)
CELERY_TIMEZONE = 'Europe/Paris'
CELERY_BEAT_SCHEDULE = {
    'cleanup-expired-messages': {
        'task': 'chat.tasks.cleanup_expired_messages',
        'schedule': 3600.0,  # toutes les heures
    },
    'cleanup-expired-media': {
        'task': 'chat.tasks.cleanup_expired_media',
        'schedule': 3600.0,
    },
}

WHATSAPP_PROVIDER = 'stub'   # 'stub' | 'meta' | 'twilio'