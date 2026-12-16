# trace: FR-001, FR-002, FR-003, NFR-SC-05, NFR-SC-22, NFR-US-04, NFR-SC-18, ADDR-002, ADDR-015, ADDR-014
"""会員登録（SCR-003）・ログイン（SCR-004）・ログアウトの画面の単体テスト。

期待値の根拠：FR-001 6.1.5（SCR-004 へ遷移し登録完了を表示、自動ログインしない）・E-001-01（入力値を保持して再表示、
パスワードを除く）、FR-002 手順9（戻り先、購入者は SCR-001・管理者は SCR-102）、FR-003 手順2〜4（当該ログイン状態だけ終了し
SCR-001 へ遷移）、NFR-SC-05（他サイトから送信させた更新要求を受け付けない）、ADDR-002（戻り先は自サイト内の相対パスだけ）。
"""
import pytest
from django.conf import settings
from django.contrib.sessions.models import Session
from django.test import Client, RequestFactory

from accounts.models import User
from audit.choices import EventType
from audit.models import AuditLog
from common.tests.unit._helpers import BASE_TIME, PASSWORD, make_admin, make_user
from web import screen

pytestmark = pytest.mark.django_db


# trace: FR-001, ADDR-015
def _text(response):
    return response.content.decode("utf-8")


# trace: FR-001, ADDR-015
def test_register_screen_success_goes_to_login_without_logging_in(client, test_support):
    test_support.set_now(BASE_TIME)
    assert client.get("/register").status_code == 200
    response = client.post("/register", {"email": "Screen@Example.com", "password": "Passw0rd",
                                         "password_confirmation": "Passw0rd", "name": "画面 登録"})
    assert response.status_code == 302 and response["Location"] == "/login"
    assert User.objects.get().email == "screen@example.com"
    page = client.get("/login")
    assert "会員登録が完了しました。ログインしてください。" in _text(page)
    assert page.context["header_user"] is None
    assert not AuditLog.objects.exists()


# trace: FR-001, NFR-US-04, ADDR-015
def test_register_screen_errors_keep_inputs_except_password(client):
    response = client.post("/register", {"email": "keep@example.com", "password": "Secret1x",
                                         "password_confirmation": "Other1xx", "name": "名" * 51})
    assert response.status_code == 200
    text = _text(response)
    assert 'value="keep@example.com"' in text
    assert "Secret1x" not in text and "Other1xx" not in text
    errors = response.context["field_errors"]
    assert set(errors) == {"password_confirmation", "name"}


# trace: FR-001, ADDR-015
def test_register_screen_duplicate_message(client):
    make_user("taken@example.com")
    response = client.post("/register", {"email": "taken@example.com", "password": "Passw0rd",
                                         "password_confirmation": "Passw0rd", "name": "重複"})
    assert "このメールアドレスは既に登録されています。" in _text(response)


# trace: FR-002, ADDR-002
@pytest.mark.parametrize(("role", "home"), [("buyer", "/"), ("admin", "/admin/orders")])
def test_login_screen_redirects_by_role(client, test_support, role, home):
    test_support.set_now(BASE_TIME)
    (make_admin if role == "admin" else make_user)("who@example.com")
    response = client.post("/login", {"email": "WHO@example.com", "password": PASSWORD})
    assert response.status_code == 302 and response["Location"] == home
    assert AuditLog.objects.get().event_type == EventType.LOGIN_SUCCESS


# trace: FR-002, ADDR-002
def test_login_screen_returns_to_safe_next(client, test_support):
    test_support.set_now(BASE_TIME)
    make_user("next@example.com")
    assert client.get("/login", {"next": "/cart"}).context["next_path"] == "/cart"
    response = client.post("/login", {"email": "next@example.com", "password": PASSWORD, "next": "/orders?page=2"})
    assert response["Location"] == "/orders?page=2"


# trace: FR-002, ADDR-002
@pytest.mark.parametrize("target", ["//evil.example/x", "https://evil.example/", "/logout", "/login?next=/",
                                    "/api/cart", "evil", "/\\evil.example", ""])
def test_login_screen_ignores_unsafe_next(client, test_support, target):
    test_support.set_now(BASE_TIME)
    make_user("unsafe@example.com")
    response = client.post("/login", {"email": "unsafe@example.com", "password": PASSWORD, "next": target})
    assert response["Location"] == "/"


# trace: FR-002, NFR-US-04, ADDR-002
def test_login_screen_failures(client):
    make_user("fail@example.com")
    wrong = client.post("/login", {"email": "fail@example.com", "password": "Wrong1234"})
    assert wrong.status_code == 200
    assert "メールアドレスまたはパスワードが正しくありません。" in _text(wrong)
    assert 'value="fail@example.com"' in _text(wrong)
    missing = client.post("/login", {"email": "", "password": ""})
    assert set(missing.context["field_errors"]) == {"email", "password"}


# trace: FR-003, NFR-SC-22, NFR-SC-18, ADDR-002
def test_logout_screen_ends_only_this_session(test_support):
    test_support.set_now(BASE_TIME)
    user = make_user("out@example.com")
    first = Client()
    second = Client()
    for client in (first, second):
        client.post("/login", {"email": "out@example.com", "password": PASSWORD})
    first_key = first.cookies[settings.SESSION_COOKIE_NAME].value
    response = first.post("/logout", {"return_to": "/cart"})
    assert response.status_code == 302 and response["Location"] == "/"
    assert not Session.objects.filter(session_key=first_key).exists()
    assert "ログアウトしました。" in _text(first.get("/"))
    assert second.get("/cart").status_code == 200
    assert AuditLog.objects.filter(event_type=EventType.LOGOUT, user_id=user.pk).count() == 1


# trace: FR-003, ADDR-002
def test_logout_requires_login_and_post(client):
    assert client.get("/logout").status_code == 405
    response = client.post("/logout", {"return_to": "/orders"})
    assert response.status_code == 302 and response["Location"] == "/login?next=/orders"


# trace: FR-003, ADDR-002
def test_logout_when_session_already_deleted_redirects_to_login(test_support):
    test_support.set_now(BASE_TIME)
    make_user("gone@example.com")
    client = Client()
    client.post("/login", {"email": "gone@example.com", "password": PASSWORD})
    from unittest import mock

    from accounts import services as accounts
    from common.errors import AuthenticationRequired

    with mock.patch.object(accounts, "logout_screen", side_effect=AuthenticationRequired()):
        response = client.post("/logout")
    assert response.status_code == 302 and response["Location"].startswith("/login")


# trace: NFR-SC-05, ADDR-002
def test_csrf_protection_applies_to_screen_posts():
    make_user("csrf@example.com")
    client = Client(enforce_csrf_checks=True)
    response = client.post("/login", {"email": "csrf@example.com", "password": PASSWORD})
    assert response.status_code == 403
    assert "システムエラーが発生しました" in _text(response)
    assert not AuditLog.objects.exists()
    registration = client.post("/register", {"email": "x@example.com", "password": "Passw0rd",
                                             "password_confirmation": "Passw0rd", "name": "x"})
    assert registration.status_code == 403 and User.objects.count() == 1


# trace: NFR-SC-05, ADDR-002
def test_csrf_protected_post_with_token_succeeds(test_support):
    test_support.set_now(BASE_TIME)
    make_user("token@example.com")
    client = Client(enforce_csrf_checks=True)
    page = client.get("/login")
    token = page.context["csrf_token"]
    response = client.post("/login", {"email": "token@example.com", "password": PASSWORD,
                                      "csrfmiddlewaretoken": str(token)})
    assert response.status_code == 302


# trace: FR-002, ADDR-002
@pytest.mark.parametrize(
    ("candidate", "expected"),
    [("/cart", "/cart"), ("/products/1?x=1", "/products/1?x=1"), (None, None), ("", None), ("cart", None),
     ("//x", None), ("/a\\b", None), ("http://testserver/cart", None), ("/logout", None), ("/api/x", None)],
)
def test_safe_return_path(candidate, expected):
    request = RequestFactory().get("/")
    assert screen.safe_return_path(request, candidate) == expected


# trace: FR-002, ADDR-002
def test_form_helpers():
    assert screen.form_int(None) is None
    assert screen.form_int("  ") is None
    assert screen.form_int(" 12 ") == 12
    assert screen.form_int("１２") == "１２"
    assert screen.form_int("-1") == "-1"
    assert screen.field_error_map([{"field": "a", "reason": "1"}, {"field": "a", "reason": "2"}]) == {"a": ["1", "2"]}
