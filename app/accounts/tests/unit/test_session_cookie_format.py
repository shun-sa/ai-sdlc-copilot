# trace: NFR-SC-04, NFR-SC-19, FR-002, ADDR-002
"""画面のセッション Cookie の形式判定（accounts.middleware、ADDR-002）の単体テスト（一時DBコンテナ）。

期待値の根拠：ADDR-002（発行するセッションキーの形式（英小文字・数字32文字）でないセッション Cookie は DB を照合せず、
Cookie がない場合と同じく未ログインとして扱う）、NFR-SC-04（全外部入力を検証しデータベースの操作のエラーを起こさない）、
NFR-SC-19（ログイン状態を示す情報の乗っ取り・推測を防ぐ）、FR-002（画面のログイン状態）。SR-IMPL-006 の回帰。
"""
import pytest
from django.conf import settings
from django.contrib.sessions.models import Session
from django.db import connection
from django.http import HttpResponse
from django.test import Client, RequestFactory
from django.test.utils import CaptureQueriesContext

from accounts.middleware import MiniCommerceSessionMiddleware, is_session_key_format
from common.tests.unit._helpers import BASE_TIME, make_user

pytestmark = pytest.mark.django_db

MALFORMED_COOKIES = ["a" * 31 + "\x00", "A" * 32, "a" * 31, "a" * 33, "a" * 31 + "-", "ａ" * 32, "a" * 16 + "\ud800" * 16,
                     "'; DROP TABLE django_session; --"]


# trace: NFR-SC-19, ADDR-002
def _process(cookie):
    request = RequestFactory().get("/cart")
    request.COOKIES[settings.SESSION_COOKIE_NAME] = cookie
    MiniCommerceSessionMiddleware(lambda _: HttpResponse()).process_request(request)
    return request


# trace: NFR-SC-04, NFR-SC-19, ADDR-002
@pytest.mark.parametrize(
    ("value", "expected"),
    [("a" * 32, True), ("0123456789abcdefghijklmnopqrstuv", True), ("z9" * 16, True)]
    + [(value, False) for value in MALFORMED_COOKIES] + [("", False), (None, False), (12345, False)],
)
def test_session_key_format_boundary_accepts_only_32_lowercase_letters_and_digits(value, expected):
    assert is_session_key_format(value) is expected


# trace: NFR-SC-04, NFR-SC-19, ADDR-002
@pytest.mark.parametrize("cookie", MALFORMED_COOKIES)
def test_malformed_session_cookie_is_anonymous_without_database_lookup(cookie):
    with CaptureQueriesContext(connection) as queries:
        request = _process(cookie)
        assert request.session.get("_auth_user_id") is None
        assert request.session.session_key is None
    assert len(queries) == 0


# trace: NFR-SC-19, ADDR-002
def test_well_formed_session_cookie_is_looked_up_in_database():
    # 対照：形式どおりの値は照合する（存在しなければ未ログイン）
    with CaptureQueriesContext(connection) as queries:
        request = _process("q" * 32)
        assert request.session.get("_auth_user_id") is None
    assert len(queries) >= 1


# trace: FR-002, NFR-SC-19, ADDR-002
def test_screen_request_with_altered_cookie_of_live_session_is_not_logged_in(test_support):
    # ログイン中のセッションキーを形式外（英大文字）へ変えた Cookie は未ログインとして SCR-004 へ誘導し、元のセッションを変えない
    test_support.set_now(BASE_TIME)
    client = Client()
    client.force_login(make_user())
    key = client.cookies[settings.SESSION_COOKIE_NAME].value
    assert client.get("/cart").status_code == 200
    stored = Session.objects.get(session_key=key).session_data
    altered = Client()
    altered.cookies[settings.SESSION_COOKIE_NAME] = key.upper()
    response = altered.get("/cart")
    assert response.status_code == 302 and response["Location"] == "/login?next=/cart"
    assert Session.objects.get(session_key=key).session_data == stored
    assert client.get("/cart").status_code == 200
