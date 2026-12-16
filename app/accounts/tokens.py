# trace: ADDR-001
"""Web API のログイン状態（Bearer トークン）の発行・照合・失効（ADDR-001）。

Django 標準セッション機構（DB バックエンド）へ API 専用の識別印・利用者ID・有効期限日時（ログイン時刻（秒）＋24時間）
だけを持つレコードを新規作成し、そのセッションキー（secrets による英小文字・数字32文字）をトークンとして返す。
失効判定は ADDR-006 の現在日時取得点で「処理時刻（秒）＜有効期限日時」を判定し、Django のセッション有効期限は清掃用。
"""
import re
from datetime import timedelta

from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session

# API 専用の識別印（画面のセッションと区別する）
API_TOKEN_MARK = "mc_api_token"
_USER_KEY = "mc_api_user_id"
_EXPIRES_KEY = "mc_api_expires_at"

TOKEN_LIFETIME = timedelta(hours=24)
# 清掃用の Django 側の有効期限（24時間以上。判定には使わない）
_STORAGE_EXPIRY_SECONDS = int(TOKEN_LIFETIME.total_seconds()) + 3600

_TOKEN_PATTERN = re.compile(r"[a-z0-9]{32}")
_AUTH_KEYS = (SESSION_KEY, BACKEND_SESSION_KEY, HASH_SESSION_KEY)


def issue(user_id, issued_at):
    """ログインのたびに新しいレコードを作る。戻り値は (トークン, 有効期限日時)。"""
    issued_at = issued_at.replace(microsecond=0)
    expires_at = issued_at + TOKEN_LIFETIME
    store = SessionStore()
    store[API_TOKEN_MARK] = True
    store[_USER_KEY] = int(user_id)
    store[_EXPIRES_KEY] = int(expires_at.timestamp())
    store.set_expiry(_STORAGE_EXPIRY_SECONDS)
    store.create()
    return store.session_key, expires_at


def resolve(token, at):
    """有効なトークンなら利用者IDを、そうでなければ None を返す（理由を区別しない）。"""
    if not isinstance(token, str) or not _TOKEN_PATTERN.fullmatch(token):
        return None
    data = SessionStore(session_key=token).load()
    if data.get(API_TOKEN_MARK) is not True:
        return None
    if any(key in data for key in _AUTH_KEYS):
        # 画面ログインの認証キーを持つレコードは Bearer として受け付けない（ADDR-001）
        return None
    user_id = data.get(_USER_KEY)
    expires = data.get(_EXPIRES_KEY)
    if not isinstance(user_id, int) or not isinstance(expires, int):
        return None
    if int(at.replace(microsecond=0).timestamp()) >= expires:
        return None
    return user_id


def revoke(token):
    """当該トークンのレコードだけを削除する。削除できた場合 True。"""
    deleted, _ = Session.objects.filter(session_key=token).delete()
    return deleted > 0


def is_api_session(session):
    """画面の要求で受信したセッションが API 専用の識別印を持つか。"""
    return session.get(API_TOKEN_MARK) is True
