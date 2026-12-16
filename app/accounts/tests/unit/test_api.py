# trace: FR-001, FR-002, FR-003, FR-004, NFR-SC-03, NFR-SC-15, NFR-SC-18, NFR-SC-08, ADDR-008, ADDR-001
"""会員・認証の Web API（POST /api/auth/register・login・logout、GET /api/auth/me）の単体テスト。

期待値の根拠：FR-001〜FR-004 の出力（6.x.5）・例外（6.x.7）、UC-001 AC-UC-001-001、NFR-SC-15（利用者区分の指定は無視して購入者）、
NFR-SC-03（未ログインは認証エラー）、NFR-SC-18（多重ログイン）、ADDR-008（エンドポイント・項目名・状態コード）。
"""
import json

import pytest

from accounts import tokens
from accounts.models import User
from audit.models import AuditLog
from common.tests.unit._helpers import BASE_TIME, PASSWORD, bearer, make_user

pytestmark = pytest.mark.django_db


# trace: FR-001, ADDR-008
def _post(client, path, payload, **extra):
    return client.post(path, data=json.dumps(payload), content_type="application/json", **extra)


# trace: FR-001, NFR-SC-15, ADDR-008
def test_register_returns_201_with_user_without_password_or_token(client, test_support):
    test_support.set_now(BASE_TIME)
    response = _post(client, "/api/auth/register", {
        "email": "hanako.sato@example.com", "password": "Passw0rd", "password_confirmation": "Passw0rd",
        "name": "佐藤 花子", "role": "admin",
    })
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"user_id", "email", "name", "role", "registered_at"}
    assert body["email"] == "hanako.sato@example.com"
    assert body["role"] == "buyer"
    assert body["registered_at"] == "2027-04-01T10:00:00+09:00"
    assert User.objects.get(pk=body["user_id"]).role == "buyer"
    assert AuditLog.objects.count() == 0


# trace: FR-001, ADDR-008
def test_register_validation_error_lists_fields(client):
    response = _post(client, "/api/auth/register", {"email": "x", "password": "a", "password_confirmation": "b",
                                                    "name": ""})
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert {item["field"] for item in error["details"]} == {"email", "password", "password_confirmation", "name"}


# trace: FR-001, ADDR-008
def test_register_duplicate_is_409(client):
    make_user("dup@example.com")
    response = _post(client, "/api/auth/register", {"email": "dup@example.com", "password": "Passw0rd",
                                                    "password_confirmation": "Passw0rd", "name": "重複"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"


# trace: FR-001, ADDR-001
def test_register_ignores_authorization_header(client):
    # 認証不要の API は Authorization ヘッダーを解釈しない（不正なヘッダーでも 201）
    response = _post(client, "/api/auth/register", {"email": "anon@example.com", "password": "Passw0rd",
                                                    "password_confirmation": "Passw0rd", "name": "匿名"},
                     HTTP_AUTHORIZATION="Bearer invalid")
    assert response.status_code == 201


# trace: FR-002, NFR-SC-08, ADDR-008, ADDR-001
def test_login_returns_token_expiry_and_user(client, test_support):
    test_support.set_now(BASE_TIME)
    user = make_user("login@example.com", name="ログイン 太郎")
    response = _post(client, "/api/auth/login", {"email": "LOGIN@example.com ", "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["token"]
    assert body["expires_at"] == "2027-04-02T10:00:00+09:00"
    assert body["user"] == {"user_id": user.pk, "email": "login@example.com", "name": "ログイン 太郎", "role": "buyer"}
    assert tokens.resolve(body["token"], BASE_TIME) == user.pk


# trace: FR-002, ADDR-008
def test_login_failure_is_401_invalid_credentials(client):
    make_user("fail@example.com")
    response = _post(client, "/api/auth/login", {"email": "fail@example.com", "password": "Wrong0000"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "INVALID_CREDENTIALS"


# trace: FR-002, ADDR-008
def test_login_missing_values_is_400(client):
    response = _post(client, "/api/auth/login", {})
    assert response.status_code == 400
    assert {item["field"] for item in response.json()["error"]["details"]} == {"email", "password"}


# trace: FR-002, NFR-SC-18, ADDR-001
def test_multiple_logins_issue_independent_tokens(client, test_support):
    test_support.set_now(BASE_TIME)
    make_user("multi@example.com")
    first = _post(client, "/api/auth/login", {"email": "multi@example.com", "password": PASSWORD}).json()["token"]
    second = _post(client, "/api/auth/login", {"email": "multi@example.com", "password": PASSWORD}).json()["token"]
    assert first != second
    logout = client.post("/api/auth/logout", HTTP_AUTHORIZATION=f"Bearer {first}")
    assert logout.status_code == 204
    assert logout.content == b""
    assert client.get("/api/auth/me", HTTP_AUTHORIZATION=f"Bearer {first}").status_code == 401
    assert client.get("/api/auth/me", HTTP_AUTHORIZATION=f"Bearer {second}").status_code == 200


# trace: FR-004, ADDR-008
def test_me_returns_profile_without_password(client, test_support):
    test_support.set_now(BASE_TIME)
    user = make_user("me@example.com", name="私")
    header, _ = bearer(user)
    response = client.get("/api/auth/me", HTTP_AUTHORIZATION=header)
    assert response.json() == {"user_id": user.pk, "email": "me@example.com", "name": "私", "role": "buyer"}


# trace: FR-003, FR-004, NFR-SC-03, ADDR-008, ADDR-001
@pytest.mark.parametrize(("method", "path"), [("get", "/api/auth/me"), ("post", "/api/auth/logout")])
def test_unauthenticated_requests_are_401_with_www_authenticate(client, method, path):
    response = getattr(client, method)(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert response["WWW-Authenticate"] == 'Bearer realm="api"'


# trace: FR-004, NFR-SC-08, ADDR-001
def test_expired_token_is_401(client, test_support):
    user = make_user()
    header, _ = bearer(user, BASE_TIME)
    test_support.set_now(BASE_TIME.replace(day=2))
    assert client.get("/api/auth/me", HTTP_AUTHORIZATION=header).status_code == 401


# trace: FR-004, NFR-SC-03, ADDR-001
def test_screen_session_cookie_does_not_authenticate_api(client):
    # Cookie（画面のセッション）による認証を API は受け付けない
    user = make_user()
    client.force_login(user)
    assert client.get("/api/auth/me").status_code == 401
