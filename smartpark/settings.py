"""智慧停车管理系统 Django 配置。"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = "django-insecure-sp#2026-smart-parking-manage-key-8f2a1c"
DEBUG = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "0.0.0.0", "testserver"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "parking",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # 未登录访问业务页面强制跳转登录页（登录页 / 验证码 / 静态资源在白名单）
    "parking.middleware.LoginRequiredMiddleware",
]

ROOT_URLCONF = "smartpark.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "parking" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "parking.context_processors.nav_context",
            ],
        },
    },
]

WSGI_APPLICATION = "smartpark.wsgi.application"

# ---------------------------------------------------------------- 数据库
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.environ.get("SP_DB_NAME", "smart_parking"),
        "USER": os.environ.get("SP_DB_USER", "root"),
        "PASSWORD": os.environ.get("SP_DB_PASSWORD", "123qwe"),
        "HOST": os.environ.get("SP_DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("SP_DB_PORT", "3306"),
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
        },
        "CONN_MAX_AGE": 60,
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 6}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = False  # 统一使用本地时间（停车场计费按自然日）

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "parking" / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
CSRF_COOKIE_HTTPONLY = False
X_FRAME_OPTIONS = "SAMEORIGIN"

# ---------------------------------------------------------------- 业务参数
# 识别阈值、幂等窗口、超时未出场判定、权重目录集中配置，视图层不写死
PARKING = {
    # 识别置信度阈值：低于该值提示收费员人工确认车牌
    "CONFIDENCE_THRESHOLD": float(os.environ.get("SP_CONFIDENCE_THRESHOLD", 0.80)),
    # 同车牌重复请求的幂等窗口（秒）
    "IDEMPOTENT_SECONDS": int(os.environ.get("SP_IDEMPOTENT_SECONDS", 60)),
    # 在场超过该小时数判定为“超时未出场”
    "OVERDUE_HOURS": int(os.environ.get("SP_OVERDUE_HOURS", 24)),
    # 车牌识别权重目录（离线推理）
    "WEIGHTS_DIR": os.environ.get("SP_WEIGHTS_DIR", str(BASE_DIR / "weights")),
    # 识别开关：auto=模型可用时启用；off=强制人工录入
    "RECOGNIZER": os.environ.get("SP_RECOGNIZER", "auto"),
    # 上传图片大小上限（字节）
    "MAX_UPLOAD_SIZE": int(os.environ.get("SP_MAX_UPLOAD_SIZE", 8 * 1024 * 1024)),
    # 计费规则兜底值（数据库中无启用规则时使用）
    "DEFAULT_RULE": {
        "free_minutes": 15,
        "unit_minutes": 15,
        "first_hour_fee": "5.00",
        "extra_hour_fee": "2.00",
        "daily_cap": "30.00",
    },
}

# 免登录白名单（前缀匹配）
LOGIN_WHITELIST = [
    "/login/",
    "/captcha/",
    "/logout/",
    "/static/",
    "/media/",
    "/favicon.ico",
]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "[{asctime}] {levelname} {name} {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
        "file": {
            "class": "logging.FileHandler",
            "filename": str(BASE_DIR / "logs" / "parking.log"),
            "encoding": "utf-8",
            "formatter": "simple",
        },
    },
    "root": {"handlers": ["console", "file"], "level": "INFO"},
    "loggers": {
        "django.request": {"handlers": ["console", "file"], "level": "ERROR", "propagate": False},
    },
}