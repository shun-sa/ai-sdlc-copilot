# trace: ADDR-006, ADDR-013, ADDR-017
"""pytest（pytest-django）用の設定。

試験支援（ADDR-006）を真にする唯一の設定。秘密鍵は実行時に生成してよい（ADDR-013）。
DB接続情報は環境変数（POSTGRES_*）から与え、Docker 等で起動した使い捨てDBへ接続する。
pytest-django は接続先サーバーに test_<POSTGRES_DB> の試験DBを作成・破棄する。
"""
import os
import secrets

os.environ.setdefault("DJANGO_SECRET_KEY", secrets.token_urlsafe(50))
os.environ.setdefault("DJANGO_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
# テストクライアントは HTTP で要求する（ENV-01 と同じ）。HTTPS リダイレクトの試験は override_settings で有効にする。
os.environ.setdefault("SECURE_SSL_REDIRECT", "false")

from .settings import *  # noqa: E402,F403

TEST_SUPPORT_ENABLED = True
