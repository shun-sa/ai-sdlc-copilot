# trace: NFR-OM-17, NFR-OM-06, NFR-SC-10, NFR-SC-19, ADDR-013, ADDR-017, ADDR-006, ADDR-011
"""環境変数を与えない場合の本番安全側の既定値（config.settings、ADDR-013・ADDR-017）の単体テスト。

期待値の根拠：ADDR-013 4章（DJANGO_DEBUG＝false、SECURE_COOKIES＝true（SESSION_COOKIE_SECURE・CSRF_COOKIE_SECURE に適用）、
TEST_SUPPORT_ENABLED＝false、INITIAL_DATA_RESET_ALLOWED＝false）、ADDR-017 4章（SECURE_SSL_REDIRECT＝true、
SECURE_HSTS_SECONDS＝31536000、TRUSTED_PROXY は空＝プロキシのヘッダーを信頼しない、WAITRESS_THREADS＝4）、
NFR-OM-17（環境ごとに異なる設定値をプログラムを変更せずに変更できる）、NFR-OM-06（試験用の状態は本番環境では設定できない）、
NFR-SC-10（本番でデバッグ情報を出さない）、NFR-SC-19（ログイン状態を示す情報を暗号化されない通信で送らない）、
ADDR-006（試験支援は TEST_SUPPORT_ENABLED が偽なら設定不可）、ADDR-011（--reset は許可した環境だけ）。SR-UT-002 の回帰。
"""
import json
import os
import secrets
import subprocess
import sys

from django.conf import settings as django_settings

SETTING_NAMES = ["DEBUG", "SECURE_COOKIES", "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE", "TEST_SUPPORT_ENABLED",
                 "INITIAL_DATA_RESET_ALLOWED", "SECURE_SSL_REDIRECT", "SECURE_HSTS_SECONDS", "TRUSTED_PROXY",
                 "WAITRESS_THREADS"]
# 本番用設定（config.settings）だけを読み込み、試験用設定（config.settings_test）を経由しない
_SCRIPT = (
    "import json, config.settings as s; "
    f"print(json.dumps({{name: getattr(s, name) for name in {SETTING_NAMES!r}}}))"
)


# trace: NFR-OM-17, ADDR-013
def _load_production_settings(extra=None):
    """必須の環境変数（架空の値）と extra だけを与えた別プロセスで config.settings を読み込み、設定値を返す。"""
    environment = {key: value for key, value in os.environ.items()
                   if key in ("PATH", "HOME", "LANG", "LC_ALL", "SYSTEMROOT", "TZ")}
    environment.update({"DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
                        "DJANGO_ALLOWED_HOSTS": "shop.example.invalid", "POSTGRES_DB": "dummy",
                        "POSTGRES_USER": "dummy", "POSTGRES_PASSWORD": secrets.token_urlsafe(16)})
    environment.update(extra or {})
    result = subprocess.run([sys.executable, "-c", _SCRIPT], cwd=str(django_settings.BASE_DIR), env=environment,
                            capture_output=True, text=True, timeout=120, check=False)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


# trace: NFR-OM-17, NFR-OM-06, NFR-SC-10, NFR-SC-19, ADDR-013, ADDR-017, ADDR-006, ADDR-011
def test_settings_without_optional_environment_variables_use_production_safe_defaults():
    values = _load_production_settings()
    assert values == {
        "DEBUG": False,
        "SECURE_COOKIES": True,
        "SESSION_COOKIE_SECURE": True,
        "CSRF_COOKIE_SECURE": True,
        "TEST_SUPPORT_ENABLED": False,
        "INITIAL_DATA_RESET_ALLOWED": False,
        "SECURE_SSL_REDIRECT": True,
        "SECURE_HSTS_SECONDS": 31536000,
        "TRUSTED_PROXY": None,
        "WAITRESS_THREADS": 4,
    }


# trace: NFR-OM-17, ADDR-013, ADDR-017
def test_settings_take_env01_values_from_environment_without_program_change():
    # .env.example の ENV-01 の値を与えると、プログラムを変更せずに設定値が切り替わる
    values = _load_production_settings({"DJANGO_DEBUG": "false", "SECURE_COOKIES": "false",
                                        "INITIAL_DATA_RESET_ALLOWED": "true", "TEST_SUPPORT_ENABLED": "false",
                                        "SECURE_SSL_REDIRECT": "false", "SECURE_HSTS_SECONDS": "0",
                                        "TRUSTED_PROXY": "", "WAITRESS_THREADS": "8"})
    assert values["SESSION_COOKIE_SECURE"] is False and values["CSRF_COOKIE_SECURE"] is False
    assert values["INITIAL_DATA_RESET_ALLOWED"] is True and values["TEST_SUPPORT_ENABLED"] is False
    assert values["SECURE_SSL_REDIRECT"] is False and values["SECURE_HSTS_SECONDS"] == 0
    assert values["DEBUG"] is False and values["TRUSTED_PROXY"] is None and values["WAITRESS_THREADS"] == 8
