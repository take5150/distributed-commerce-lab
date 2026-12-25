import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVICE = os.environ["SERVICE"]
SECRET_KEY = os.environ["JWT_SECRET"]
ALLOWED_HOSTS = ["*"]
ROOT_URLCONF = "config.urls"
INSTALLED_APPS = ["rest_framework", "core"]
if os.getenv("DB_HOST"):
    INSTALLED_APPS += ["django.contrib.contenttypes", "django.contrib.auth"]
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": os.environ["DB_HOST"],
            "NAME": SERVICE,
            "USER": "lab",
            "PASSWORD": os.environ["DB_PASSWORD"],
            "OPTIONS": {"connect_timeout": 3},
        }
    }
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
MIDDLEWARE = ["shared.http.Observe"]
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
DATA_UPLOAD_MAX_MEMORY_SIZE = 6000000
