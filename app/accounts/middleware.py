# trace: ADDR-002, ADDR-001, ADDR-006, ADDR-010
"""画面のログインセッションに関するミドルウェア（ADDR-002）。

- MiniCommerceSessionMiddleware：Django 標準 SessionMiddleware の派生。
  ・画面の要求で API 専用の識別印（ADDR-001）を持つセッションを受信した場合、当該レコードを変更・削除せずに
    要求のセッションを空の新しいセッションへ置き換える（画面では未ログイン）。
  ・発行するセッションキーの形式（英小文字・数字32文字）でないセッション Cookie は DB を照合せず、
    Cookie がない場合と同じく未ログインとして扱う（NUL を含む値で DB エラーとしない。SR-IMPL-006）。
  ・応答時の保存が DB バックエンドの UpdateError（標準では SessionInterrupted・400）となった場合は、当該セッションキーの
    行の有無を改めて照会し、行が無いと確認できた場合だけ、400 にせず、セッションを再作成・再保存せずにセッション Cookie を
    削除して、ビューの応答をそのまま返す。照会の失敗・行が存在する場合（DB 障害）は LOG-02 を記録してシステムエラー
    （画面は SCR-901、Web API は INTERNAL_ERROR・500。handler500）とする。ログ・応答にセッションキー・Cookie 値を含めない。
- ScreenInactivityMiddleware：最終受付時刻から30分0秒以上経過した画面のログイン状態を切断する
  （ADDR-006 の現在日時。秒未満は切り捨てて判定・記録する。CMN-29）。
"""
import re

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.sessions.backends.base import UpdateError
from django.contrib.sessions.exceptions import SessionInterrupted
from django.contrib.sessions.middleware import SessionMiddleware
from django.db import DatabaseError

from accounts import tokens
from common import clock, jsonlog
from common.middleware import mark_error_logged

API_PATH_PREFIX = "/api/"
LAST_SEEN_KEY = "mc_last_seen_at"
INACTIVITY_SECONDS = 30 * 60
# Django の DB セッションが発行するセッションキーの形式（英小文字・数字32文字。SessionBase._get_new_session_key）。
_SESSION_KEY_FORMAT = re.compile(r"[a-z0-9]{32}")


# trace: ADDR-002, ADDR-001
def is_api_path(path):
    return path.startswith(API_PATH_PREFIX)


# trace: ADDR-002
def is_session_key_format(value):
    """セッション Cookie の値が、発行するセッションキーの形式か（形式外は照合せず未ログイン扱い。ADDR-002）。"""
    return isinstance(value, str) and _SESSION_KEY_FORMAT.fullmatch(value) is not None


# trace: ADDR-002, ADDR-010
class SessionStoreFailure(Exception):
    """応答時のセッション保存の失敗が DB 障害によるもの（システムエラー）。セッションキーを含めない。"""


# trace: ADDR-002, ADDR-010
def _raise_store_failure(request, cause):
    """原因の例外の型名と発生箇所で LOG-02 を1件記録し、記録済みの印を付けたシステムエラーを送出する。

    共通の LOG-02（common.middleware.log_unhandled_exception）は記録済みの印を見て重ねて出さない。
    """
    jsonlog.error(error_kind=jsonlog.ERROR_KIND_SYSTEM, exc=cause)
    failure = SessionStoreFailure()
    mark_error_logged(failure)
    mark_error_logged(request)
    raise failure from None


# trace: ADDR-002, ADDR-001, ADDR-010
class MiniCommerceSessionMiddleware(SessionMiddleware):
    def process_request(self, request):
        session_key = request.COOKIES.get(settings.SESSION_COOKIE_NAME)
        if session_key is not None and not is_session_key_format(session_key):
            # 形式外のセッション Cookie（NUL を含む値等）は DB を照合せずに未ログイン扱いとする（SR-IMPL-006）。
            session_key = None
        request.session = self.SessionStore(session_key)
        if not is_api_path(request.path) and tokens.is_api_session(request.session):
            request.session = self.SessionStore()

    def process_response(self, request, response):
        try:
            return super().process_response(request, response)
        except SessionInterrupted as exc:
            update_error = exc.__context__
            if not isinstance(update_error, UpdateError):
                raise
        session = request.session
        try:
            remains = session.exists(session.session_key)
        except DatabaseError as lookup_error:
            _raise_store_failure(request, lookup_error)
        if remains:
            _raise_store_failure(request, update_error)
        # 並行処理（初期化指定の投入・同じセッションのログアウト）で削除済みのログイン状態を復活させない。
        response.delete_cookie(
            settings.SESSION_COOKIE_NAME,
            path=settings.SESSION_COOKIE_PATH,
            domain=settings.SESSION_COOKIE_DOMAIN,
            samesite=settings.SESSION_COOKIE_SAMESITE,
        )
        return response


# trace: ADDR-002, ADDR-006
def _now_seconds():
    """無操作判定・最終受付時刻の記録に使う現在日時（秒。秒未満を切り捨て。CMN-29）。"""
    return int(clock.now_seconds().timestamp())


# trace: ADDR-002, ADDR-006, ADDR-010
class ScreenInactivityMiddleware:
    """AuthenticationMiddleware の後に置く。画面の要求だけを対象とする。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.session_timed_out = False
        if not is_api_path(request.path) and request.user.is_authenticated:
            now = _now_seconds()
            last_seen = request.session.get(LAST_SEEN_KEY)
            if isinstance(last_seen, (int, float)) and now - int(last_seen) >= INACTIVITY_SECONDS:
                logout(request)
                request.session_timed_out = True
            else:
                request.session[LAST_SEEN_KEY] = now
                jsonlog.bind_user(request.user.pk)
        return self.get_response(request)


# trace: ADDR-002, ADDR-006
def mark_seen(request):
    """ログイン直後に最終受付時刻を記録する。"""
    request.session[LAST_SEEN_KEY] = _now_seconds()
