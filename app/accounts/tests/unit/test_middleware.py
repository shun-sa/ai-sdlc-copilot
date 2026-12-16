# trace: NFR-SC-09, NFR-SC-19, FR-002, FR-003, FR-060, NFR-OM-01, NFR-SC-06, ADDR-002, ADDR-001, ADDR-006, ADDR-010
"""画面のログインセッションのミドルウェア（ADDR-002）の単体テスト（一時DBコンテナ）。

期待値の根拠：NFR-SC-09（最後の操作から無操作30分で無効、無効後の操作はログイン画面へ。ADDR-002 の境界は30分0秒以上）、
NFR-SC-19（セッションの固定化防止・スクリプトから参照不可）、FR-060 6.26.9（投入と同時の画面要求は400・競合専用のエラーにしない）、
NFR-OM-01（DB 障害は LOG-02）、NFR-SC-06（ログにセッションキー・Cookie 値を出さない）。
"""
import json
import logging
from datetime import timedelta
from unittest import mock

import pytest
from django.conf import settings
from django.contrib.sessions.backends.base import UpdateError
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.exceptions import SessionInterrupted
from django.contrib.sessions.middleware import SessionMiddleware
from django.contrib.sessions.models import Session
from django.db import DatabaseError
from django.http import HttpResponse
from django.test import Client, RequestFactory

from accounts import tokens
from accounts.middleware import LAST_SEEN_KEY, MiniCommerceSessionMiddleware, SessionStoreFailure
from common.tests.unit._helpers import BASE_TIME, PASSWORD, log_events, make_admin, make_user

pytestmark = pytest.mark.django_db


# trace: NFR-SC-09, ADDR-002
def _middleware():
    return MiniCommerceSessionMiddleware(lambda request: HttpResponse("view body", status=302))


# trace: NFR-SC-09, ADDR-002
def _request_with_saved_session():
    request = RequestFactory().get("/cart")
    store = SessionStore()
    store["k"] = "v"
    store.create()
    request.session = store
    request.COOKIES[settings.SESSION_COOKIE_NAME] = store.session_key
    store["k"] = "changed"
    return request, store


# trace: FR-060, ADDR-002
def test_session_deleted_concurrently_returns_view_response_and_deletes_cookie(caplog):
    # 応答時の保存対象行が並行処理で削除済み：400 にせず、再作成せず、Cookie を削除してビューの応答をそのまま返す
    caplog.set_level(logging.INFO)
    request, store = _request_with_saved_session()
    Session.objects.filter(session_key=store.session_key).delete()
    response = _middleware().process_response(request, HttpResponse("view body", status=302))
    assert response.status_code == 302
    assert response.content == b"view body"
    cookie = response.cookies[settings.SESSION_COOKIE_NAME]
    assert cookie.value == ""
    assert cookie["max-age"] == 0
    assert not Session.objects.filter(session_key=store.session_key).exists()
    assert log_events(caplog, "error") == []


# trace: NFR-OM-01, NFR-SC-06, ADDR-002, ADDR-010
def test_update_error_while_row_exists_is_system_error_with_single_log02(caplog):
    caplog.set_level(logging.INFO)
    request, store = _request_with_saved_session()
    with mock.patch.object(SessionStore, "save", side_effect=UpdateError()):
        with pytest.raises(SessionStoreFailure) as raised:
            _middleware().process_response(request, HttpResponse(status=200))
    errors = log_events(caplog, "error")
    assert len(errors) == 1
    assert errors[0]["exception_type"] == "UpdateError"
    assert store.session_key not in json.dumps(errors[0])
    assert store.session_key not in str(raised.value)
    assert getattr(raised.value, "mc_error_logged") is True
    assert getattr(request, "mc_error_logged") is True


# trace: NFR-OM-01, ADDR-002, ADDR-010
def test_lookup_failure_after_update_error_is_system_error(caplog):
    caplog.set_level(logging.INFO)
    request, store = _request_with_saved_session()
    Session.objects.filter(session_key=store.session_key).delete()
    with mock.patch.object(SessionStore, "exists", side_effect=DatabaseError("db down")):
        with pytest.raises(SessionStoreFailure):
            _middleware().process_response(request, HttpResponse(status=200))
    errors = log_events(caplog, "error")
    assert [error["exception_type"] for error in errors] == ["DatabaseError"]


# trace: NFR-OM-01, ADDR-002
def test_session_interrupted_without_update_error_is_reraised():
    request, _ = _request_with_saved_session()
    with mock.patch.object(SessionMiddleware, "process_response", side_effect=SessionInterrupted()):
        with pytest.raises(SessionInterrupted):
            _middleware().process_response(request, HttpResponse(status=200))


# trace: NFR-OM-01, NFR-SC-06, ADDR-002, ADDR-010
def test_store_failure_through_full_stack_is_scr901_and_not_logged_twice(caplog, test_support):
    test_support.set_now(BASE_TIME)
    user = make_user()
    client = Client(raise_request_exception=False)
    client.force_login(user)
    caplog.set_level(logging.INFO)
    with mock.patch.object(SessionStore, "save", side_effect=UpdateError()):
        response = client.get("/cart")
    assert response.status_code == 500
    assert "システムエラーが発生しました" in response.content.decode("utf-8")
    errors = log_events(caplog, "error")
    assert len(errors) == 1
    assert errors[0]["exception_type"] == "UpdateError"


# trace: NFR-SC-09, ADDR-002, ADDR-006
def test_inactivity_just_below_30_minutes_keeps_login(test_support):
    user = make_user()
    client = Client()
    client.force_login(user)
    test_support.set_now(BASE_TIME)
    assert client.get("/cart").status_code == 200
    test_support.set_now(BASE_TIME + timedelta(minutes=29, seconds=59, microseconds=999999))
    assert client.get("/cart").status_code == 200


# trace: NFR-SC-09, ADDR-002, ADDR-006
@pytest.mark.parametrize("elapsed", [timedelta(minutes=30), timedelta(minutes=31)])
def test_inactivity_of_30_minutes_or_more_redirects_to_login(test_support, elapsed):
    user = make_user()
    client = Client()
    client.force_login(user)
    test_support.set_now(BASE_TIME)
    assert client.get("/cart").status_code == 200
    test_support.set_now(BASE_TIME + elapsed)
    response = client.get("/cart")
    assert response.status_code == 302
    assert response["Location"] == "/login?next=/cart"
    # 切断後は未ログイン（続く要求もログイン画面へ）
    test_support.set_now(BASE_TIME + elapsed + timedelta(seconds=1))
    assert client.get("/cart").status_code == 302


# trace: NFR-SC-09, ADDR-002, ADDR-006
def test_each_operation_extends_inactivity_window(test_support):
    user = make_user()
    client = Client()
    client.force_login(user)
    for minutes in (0, 20, 40, 60):
        test_support.set_now(BASE_TIME + timedelta(minutes=minutes))
        assert client.get("/cart").status_code == 200


# trace: NFR-SC-19, FR-002, ADDR-002
def test_login_rotates_session_key_and_cookie_is_httponly(test_support):
    test_support.set_now(BASE_TIME)
    make_user("fixation@example.com")
    client = Client()
    session = client.session
    session["pre"] = "login"
    session.save()
    before = session.session_key
    client.cookies[settings.SESSION_COOKIE_NAME] = before
    response = client.post("/login", {"email": "fixation@example.com", "password": PASSWORD})
    assert response.status_code == 302
    after = client.cookies[settings.SESSION_COOKIE_NAME].value
    assert after != before
    assert not Session.objects.filter(session_key=before).exists()
    assert response.cookies[settings.SESSION_COOKIE_NAME]["httponly"] is True
    stored = Session.objects.get(session_key=after).get_decoded()
    assert stored[LAST_SEEN_KEY] == int(BASE_TIME.timestamp())


# trace: NFR-SC-19, FR-002, ADDR-002
def test_pre_login_session_value_is_unauthenticated_after_login(test_support):
    test_support.set_now(BASE_TIME)
    make_user("fixation2@example.com")
    attacker = Client()
    session = attacker.session
    session["seed"] = 1
    session.save()
    planted = session.session_key
    victim = Client()
    victim.cookies[settings.SESSION_COOKIE_NAME] = planted
    victim.post("/login", {"email": "fixation2@example.com", "password": PASSWORD})
    attacker.cookies[settings.SESSION_COOKIE_NAME] = planted
    response = attacker.get("/cart")
    assert response.status_code == 302 and response["Location"].startswith("/login")


# trace: FR-003, ADDR-001, ADDR-002
def test_api_token_cookie_on_screen_is_treated_as_anonymous_and_not_modified(test_support):
    test_support.set_now(BASE_TIME)
    user = make_admin()
    token, _ = tokens.issue(user.pk, BASE_TIME)
    before = Session.objects.get(session_key=token).session_data
    client = Client()
    client.cookies[settings.SESSION_COOKIE_NAME] = token
    response = client.get("/admin/orders")
    assert response.status_code == 302 and response["Location"].startswith("/login")
    assert Session.objects.get(session_key=token).session_data == before
    assert tokens.resolve(token, BASE_TIME) == user.pk


# trace: NFR-SC-09, ADDR-002
def test_api_requests_are_not_subject_to_screen_inactivity(test_support):
    user = make_user()
    token, _ = tokens.issue(user.pk, BASE_TIME)
    client = Client()
    test_support.set_now(BASE_TIME + timedelta(hours=2))
    assert client.get("/api/auth/me", HTTP_AUTHORIZATION=f"Bearer {token}").status_code == 200
