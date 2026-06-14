from .base import *
from .base import env

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = True

ALLOWED_HOSTS = ["evenmt.com", "0.0.0.0", "api.ongolaba.com", "www.evenmt.com"]
ADMIN_URL = env("DJANGO_ADMIN_URL")

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["ATOMIC_REQUESTS"] = True

SITE_URL=('https://ongolaba.com/')

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

SECURE_SSL_REDIRECT = True

DEFAULT_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'
CSP_DEFAULT_SRC = ("'self'", 'https:')

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SAMESITE = 'None'
#SECURE_HSTS_SECONDS = 31536000  # 1 an
#CORS_ALLOWED_ORIGINS  = ["https://evenmt.com", "https://api.ongolaba.com", "https://www.evenmt.com"]
SECURE_HSTS_PRELOAD = env.bool("DJANGO_SECURE_HSTS_PRELOAD", default=True)

SECURE_CONTENT_TYPE_NOSNIFF = env.bool(
    "DJANGO_SECURE_CONTENT_TYPE_NOSNIFF", default=True
)

SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool(
    "DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", default=True
)

STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"


CONTACT_EMAIL = "njugnongcyrille@gmail.com"
DEFAULT_FROM_EMAIL = "noreply@meettos.com"
DOMAIN = "meettos.com"
SITE_NAME = "meettos"
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
#EMAIL_BACKEND = "djcelery_email.backends.CeleryEmailBackend"
EMAIL_HOST = 'smtp.zoho.eu'
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = 'noreply@meettos.com'
EMAIL_HOST_PASSWORD = 'to5wccW@'


STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

DEFAULT_FROM_EMAIL = env(
    "DJANGO_DEFAULT_FROM_EMAIL",
    default="Ongolaba Support <noreply@meettos.com>",
)

SITE_NAME = "Ongolaba"
BASE_URL = "https://api.ongolaba.com"

SERVER_EMAIL = env("DJANGO_SERVER_EMAIL", default=DEFAULT_FROM_EMAIL)

EMAIL_SUBJECT_PREFIX = env(
    "DJANGO_EMAIL_SUBJECT_PREFIX",
    default="[Authors Noel]",
)

# settings.py

# LOGGING
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"require_debug_false": {"()": "django.utils.log.RequireDebugFalse"}},
    "formatters": {
        "verbose": {
            "format": "%(levelname)s %(asctime)s %(module)s "
            "%(process)d %(thread)d %(message)s"
        }
    },
    "handlers": {
        "mail_admins": {
            "level": "ERROR",
            "filters": ["require_debug_false"],
            "class": "django.utils.log.AdminEmailHandler",
        },
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },
    "root": {"level": "INFO", "handlers": ["console"]},
    "loggers": {
        "django.request": {
            "handlers": ["mail_admins"],
            "level": "ERROR",
            "propagate": True,
        },
        "django.security.DisallowedHost": {
            "level": "ERROR",
            "handlers": ["console", "mail_admins"],
            "propagate": True,
        },
    },
}

# Option Meta (recommandé) :
WHATSAPP_PROVIDER       = 'meta'
WHATSAPP_META_PHONE_ID  = '...'   # depuis Meta Business
WHATSAPP_META_TOKEN     = '...'

# Option Twilio :
WHATSAPP_PROVIDER       = 'twilio'
TWILIO_ACCOUNT_SID      = '...'
TWILIO_AUTH_TOKEN       = '...'
TWILIO_WHATSAPP_FROM    = 'whatsapp:+14155238886'
