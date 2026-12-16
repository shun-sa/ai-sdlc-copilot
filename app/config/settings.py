# trace: ADDR-013, ADDR-001, ADDR-002, ADDR-007, ADDR-008, ADDR-010, ADDR-015, ADDR-017
"""MiniCommerce の設定。

環境ごとに異なる値は環境変数だけで与え、未設定時は本番安全側の既定値とする（ADDR-013・ADDR-017）。
秘密情報（DJANGO_SECRET_KEY・POSTGRES_PASSWORD）は既定値を持たず、未設定は起動時の設定エラーとする。
"""
import ipaddress
import os
import re
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# 整数の環境変数は半角数字だけ（桁数を制限して巨大な値の変換を避ける）。
_INTEGER_PATTERN = re.compile(r"[0-9]{1,10}")


# trace: ADDR-013
def _required(name):
    value = os.environ.get(name, "")
    if not value.strip():
        raise ImproperlyConfigured(f"環境変数 {name} が設定されていません。")
    return value


# trace: ADDR-013
def _flag(name, default):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    if value == "true":
        return True
    if value == "false":
        return False
    raise ImproperlyConfigured(f"環境変数 {name} は true または false で指定してください。")


# trace: ADDR-017, ADDR-013
def _integer(name, default, minimum):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    if not _INTEGER_PATTERN.fullmatch(value) or int(value) < minimum:
        raise ImproperlyConfigured(f"環境変数 {name} は {minimum} 以上の整数で指定してください。")
    return int(value)


# trace: ADDR-017, ADDR-013
def _proxy_address(name):
    """TLS 終端の送信元 IP アドレス1つだけ。空は「プロキシのヘッダーを信頼しない」。`*`・複数・名前は設定エラー。"""
    value = os.environ.get(name, "")
    if value == "":
        return None
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        raise ImproperlyConfigured(f"環境変数 {name} は TLS 終端の IP アドレス1つで指定してください。") from None


SECRET_KEY = _required("DJANGO_SECRET_KEY")
DEBUG = _flag("DJANGO_DEBUG", False)
ALLOWED_HOSTS = [host.strip() for host in _required("DJANGO_ALLOWED_HOSTS").split(",") if host.strip()]

# Cookie の Secure 属性（本番は true）。ADDR-002・ADDR-013
SECURE_COOKIES = _flag("SECURE_COOKIES", True)
# 試験支援（現在日時・障害の差込み）。pytest 用設定でだけ真にする（ADDR-006・ADDR-013）
TEST_SUPPORT_ENABLED = _flag("TEST_SUPPORT_ENABLED", False)
# 初期データ一括投入の --reset を許可する環境（ENV-01 だけ真。ADDR-011）
INITIAL_DATA_RESET_ALLOWED = _flag("INITIAL_DATA_RESET_ALLOWED", False)

# HTTPS 関連（ADDR-017）。TLS 終端は本番基盤が担い、リダイレクト・HSTS はアプリの設定で行う（既定は本番安全側）。
SECURE_SSL_REDIRECT = _flag("SECURE_SSL_REDIRECT", True)
SECURE_HSTS_SECONDS = _integer("SECURE_HSTS_SECONDS", 31536000, 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
# SECURE_PROXY_SSL_HEADER は設定しない。TLS 終端配下の HTTPS 判定は waitress の trusted_proxy で行う（config.serve）。
TRUSTED_PROXY = _proxy_address("TRUSTED_PROXY")
# Web/AP サーバー（waitress）のスレッド数（ADDR-017、NFR-PF-16）
WAITRESS_THREADS = _integer("WAITRESS_THREADS", 4, 1)

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "common",
    "accounts",
    "audit",
    "catalog",
    "pricing",
    "cart",
    "payments",
    "orders",
    "operations",
    "web",
]

MIDDLEWARE = [
    "common.middleware.RequestContextMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # 静的ファイル（web/static だけ）を同じプロセスから配信する（ADDR-017）。SecurityMiddleware の直後に置く。
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "accounts.middleware.MiniCommerceSessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.ScreenInactivityMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
APPEND_SLASH = False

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
                "web.context.common_header",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _required("POSTGRES_DB"),
        "USER": _required("POSTGRES_USER"),
        "PASSWORD": _required("POSTGRES_PASSWORD"),
        "HOST": os.environ.get("POSTGRES_HOST") or "db",
        "PORT": os.environ.get("POSTGRES_PORT") or "5432",
        "ATOMIC_REQUESTS": False,
        "CONN_MAX_AGE": 0,
        "OPTIONS": {"client_encoding": "UTF8"},
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
# パスワード条件は accounts.services で判定する（FR-001・NFR-SC-16）。ハッシャーは既定を変更しない（ADDR-015）。
AUTH_PASSWORD_VALIDATORS = []

# 画面のログインセッション（ADDR-002）。保存先はDB。無操作30分の判定は accounts.middleware が行う。
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 12
SESSION_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_HTTPONLY = True
CSRF_FAILURE_VIEW = "web.errors.csrf_failure"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True

LANGUAGE_CODE = "ja"
TIME_ZONE = "Asia/Tokyo"
USE_I18N = True
USE_TZ = True

# 静的ファイル（ADDR-017）：web/static だけを WhiteNoise が配信する。ライブラリ同梱の静的ファイルは配信しない。
# STATIC_ROOT は設定せず、collectstatic を起動・ビルドの手順に含めない。
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "web" / "static"]
STATICFILES_FINDERS = ["django.contrib.staticfiles.finders.FileSystemFinder"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = False

# Web API（ADDR-001・ADDR-008・ADDR-013）：Bearer 専用の認証、JSON だけのレンダラー・パーサー。
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["accounts.authentication.BearerTokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": [],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # 入れ子が深すぎて解析できない本文も VALIDATION_ERROR（field=body）とする JSON パーサー（ADDR-008、SR-IMPL-007）。
    "DEFAULT_PARSER_CLASSES": ["common.parsers.JsonBodyParser"],
    "DEFAULT_CONTENT_NEGOTIATION_CLASS": "common.negotiation.JsonOnlyNegotiation",
    "EXCEPTION_HANDLER": "common.api.exception_handler",
    # OPTIONS も未定義メソッドとして 405 とし、メタデータを返さない（ADDR-008）。
    "DEFAULT_METADATA_CLASS": None,
    "UNAUTHENTICATED_USER": None,
    "UNAUTHENTICATED_TOKEN": None,
    "DEFAULT_THROTTLE_CLASSES": [],
}

# アプリケーションログ（ADDR-010）：許可項目だけの JSON Lines を標準出力へ出す。
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "jsonl": {"()": "common.jsonlog.JsonLinesFormatter"},
    },
    "handlers": {
        "stdout": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "jsonl",
        },
    },
    "root": {"handlers": ["stdout"], "level": "INFO"},
    "loggers": {
        # 要求のクエリ文字列・例外内容を含む Django 標準の出力は使わない（共通ミドルウェアが出力する）。
        # 処理されなかった例外の LOG-02 は got_request_exception の受信（common.middleware）で許可項目だけを出す。
        "django.server": {"handlers": [], "level": "CRITICAL", "propagate": False},
        "django.request": {"handlers": [], "level": "CRITICAL", "propagate": False},
        "django.security": {"handlers": [], "level": "CRITICAL", "propagate": False},
        "django.db.backends": {"handlers": [], "level": "CRITICAL", "propagate": False},
        # Web/AP サーバー自身のログ（ADDR-017）：警告以上だけを、ルートの JSON Lines ハンドラーで発生元と重要度だけ出す。
        # アクセスログは追加しない（LOG-03 は common.middleware が出す）。
        "waitress": {"level": "WARNING", "propagate": True},
    },
}
