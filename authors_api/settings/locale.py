from .base import *
from .base import env

DEBUG = True

SITE_URL=('http://localhost:3005/')

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = env(
    "DJANGO_SECRET_KEY",
    default="VoQE5G62Qu1Sk8cmBMa8V8D4nYhWazjaEoH9p9wWGPF4Pv23A3M68Wtme2BpHSwt",
)

ALLOWED_HOSTS = ["localhost", "api.meettobet.fr", "api.meettobet.fr", "0.0.0.0", "127.0.0.1", "207.244.232.38"]


DEFAULT_FROM_EMAIL = "support@evenmt.com"
DOMAIN = "evenmt.com"
SITE_NAME = "evenmt"
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
#EMAIL_BACKEND = "djcelery_email.backends.CeleryEmailBackend"
EMAIL_HOST = 'smtp.zoho.eu'
EMAIL_PORT = 587
EMAIL_USE_TLS = True
EMAIL_HOST_USER = 'support@evenmt.com'
EMAIL_HOST_PASSWORD = 'lj_W3afw'


STATICFILES_STORAGE = "whitenoise.storage.CompressedManifestStaticFilesStorage"

DEFAULT_FROM_EMAIL = env(
    "DJANGO_DEFAULT_FROM_EMAIL",
    default="Evenmt Support <support@evenmt.com>",
)

SITE_NAME = "Evenmt"

SERVER_EMAIL = env("DJANGO_SERVER_EMAIL", default=DEFAULT_FROM_EMAIL)

EMAIL_SUBJECT_PREFIX = env(
    "DJANGO_EMAIL_SUBJECT_PREFIX",
    default="[Authors Noel]",
)
