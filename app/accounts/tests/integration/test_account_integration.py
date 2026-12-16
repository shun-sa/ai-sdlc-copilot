# trace: FR-001, FR-002, FR-003, FR-004, NFR-SC-01, NFR-SC-08, NFR-SC-09, NFR-SC-12, NFR-SC-15, NFR-SC-16, NFR-SC-18, NFR-SC-19, AC-UC-001-001, AC-UC-001-002, AC-UC-001-011, AC-UC-001-013, AC-UC-001-017, AC-UC-002-005, AC-UC-002-007, AC-UC-002-011, AC-UC-002-013, AC-UC-002-015, AC-UC-002-021, ADDR-001, ADDR-002, ADDR-003, ADDR-010, ADDR-015
"""会員・認証の結合試験（Web API／画面 → accounts.services → DB・監査ログ・セッション）。

期待値は FR-001〜FR-004、NFR-SC-01/08/09/12/15/16/18/19、UC-001/UC-002 の AC と ADDR-001/002/015 から導出する。
試験データは初期データ一括投入（FR-060）で投入した架空の利用者だけを使う。
"""
import re
from datetime import timedelta

import pytest
from django.contrib.sessions.backends.db import SessionStore
from django.test import Client

from accounts.models import User
from audit.models import AuditLog
from common.tests.integration import _helpers as h

pytestmark = pytest.mark.django_db


# trace: FR-001, FR-002, ADDR-001
@pytest.fixture
def seeded(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    ok, _, err = h.load(tmp_path)
    assert ok, err
    return test_support


# trace: FR-001, ADDR-015
def _register(client, email, password="Passw0rd123", confirmation=None, name="佐藤 花子", **extra):
    body = {"email": email, "password": password,
            "password_confirmation": password if confirmation is None else confirmation, "name": name, **extra}
    return client.post("/api/auth/register", body, format="json")


# trace: FR-001, FR-002, FR-004, NFR-SC-15, AC-UC-001-001, ADDR-015, ADDR-001
def test_register_api_creates_buyer_then_login_and_me_use_normalized_email(seeded):
    client = h.api()
    response = _register(client, "  Hanako.Sato@Example.COM ", name="  佐藤 花子  ")
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"user_id", "email", "name", "role", "registered_at"}
    assert body["email"] == "hanako.sato@example.com"
    assert body["name"] == "佐藤 花子"
    assert body["role"] == "buyer"
    assert body["registered_at"] == "2027-04-10T10:00:00+09:00"
    stored = User.objects.get(pk=body["user_id"])
    assert (stored.email, stored.name, stored.role) == ("hanako.sato@example.com", "佐藤 花子", "buyer")
    login = client.post("/api/auth/login", {"email": "HANAKO.SATO@example.com ", "password": "Passw0rd123"},
                        format="json")
    assert login.status_code == 200
    assert login.json()["user"] == {key: body[key] for key in ("user_id", "email", "name", "role")}
    client.credentials(HTTP_AUTHORIZATION="Bearer " + login.json()["token"])
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json() == {key: body[key] for key in ("user_id", "email", "name", "role")}


# trace: FR-001, AC-UC-001-011, AC-UC-001-013, ADDR-015
def test_register_api_reports_all_invalid_fields_and_checks_input_before_duplicate(seeded):
    client = h.api()
    before = User.objects.count()
    invalid = _register(client, "hanako.example.com", password="abcdefg", confirmation="abcdefgh", name="")
    assert invalid.status_code == 400 and h.error_code(invalid) == "VALIDATION_ERROR"
    assert {item["field"] for item in invalid.json()["error"]["details"]} == {
        "email", "password", "password_confirmation", "name"}
    empty = client.post("/api/auth/register", {}, format="json")
    assert empty.status_code == 400
    assert {item["field"] for item in empty.json()["error"]["details"]} == {
        "email", "password", "password_confirmation", "name"}
    assert _register(client, "hanako.sato@example.com").status_code == 201
    duplicate_short = _register(client, "hanako.sato@example.com", password="Passw0r")
    assert duplicate_short.status_code == 400 and h.error_code(duplicate_short) == "VALIDATION_ERROR"
    assert {item["field"] for item in duplicate_short.json()["error"]["details"]} == {"password"}
    duplicate = _register(client, " HANAKO.SATO@EXAMPLE.COM")
    assert duplicate.status_code == 409 and h.error_code(duplicate) == "EMAIL_ALREADY_REGISTERED"
    assert User.objects.count() == before + 1


# trace: FR-001, FR-002, AC-UC-001-002, ADDR-002
def test_register_screen_redirects_to_login_and_new_buyer_can_log_in_on_screen(seeded):
    client = Client()
    response = client.post("/register", {"email": "kenta@example.com", "password": "Kenta2027x",
                                         "password_confirmation": "Kenta2027x", "name": "伊藤 健太"})
    assert response.status_code == 302 and response["Location"] == "/login"
    assert User.objects.get(email="kenta@example.com").role == "buyer"
    login = client.post("/login", {"email": "kenta@example.com", "password": "Kenta2027x", "next": ""})
    assert login.status_code == 302 and login["Location"] == "/"
    assert "伊藤 健太さん" in h.text(client.get("/"))


# trace: FR-002, AC-UC-002-007, ADDR-001, ADDR-010
def test_login_api_issues_24h_tokens_and_records_audit_without_credentials(seeded):
    client = h.api()
    audit_before = AuditLog.objects.count()
    buyer = client.post("/api/auth/login", {"email": h.BUYER_A, "password": h.PASSWORDS[h.BUYER_A]}, format="json")
    admin = client.post("/api/auth/login", {"email": h.ADMIN_X, "password": h.PASSWORDS[h.ADMIN_X]}, format="json")
    assert buyer.status_code == 200 and admin.status_code == 200
    assert buyer.json()["expires_at"] == "2027-04-11T10:00:00+09:00"
    assert buyer.json()["user"]["role"] == "buyer" and admin.json()["user"]["role"] == "admin"
    assert re.fullmatch(r"[a-z0-9]{32}", buyer.json()["token"]) and buyer.json()["token"] != admin.json()["token"]
    wrong = client.post("/api/auth/login", {"email": h.BUYER_A, "password": "Wrong1234"}, format="json")
    unknown = client.post("/api/auth/login", {"email": "nobody@example.com", "password": "Passw0rd"}, format="json")
    assert wrong.status_code == unknown.status_code == 401
    client.credentials(HTTP_AUTHORIZATION="Bearer " + buyer.json()["token"])
    assert client.post("/api/auth/logout").status_code == 204
    records = list(AuditLog.objects.order_by("pk")[audit_before:].values("event_type", "user_id", "result", "detail"))
    buyer_id, admin_id = h.user_id(h.BUYER_A), h.user_id(h.ADMIN_X)
    assert [(row["event_type"], row["user_id"], row["result"]) for row in records] == [
        ("login_success", buyer_id, "success"), ("login_success", admin_id, "success"),
        ("login_failure", buyer_id, "failure"), ("login_failure", None, "failure"), ("logout", buyer_id, "success")]
    for row in records:
        detail = row["detail"] or ""
        for secret in (h.BUYER_A, "nobody@example.com", h.PASSWORDS[h.BUYER_A], "Wrong1234", buyer.json()["token"]):
            assert secret not in detail


# trace: FR-003, FR-004, ADDR-001
def test_logout_api_invalidates_only_used_token_and_me_requires_login(seeded):
    first, second = h.api(h.BUYER_A), h.api(h.BUYER_A)
    assert first.get("/api/auth/me").json()["email"] == h.BUYER_A
    response = first.post("/api/auth/logout")
    assert response.status_code == 204 and response.content == b""
    after = first.get("/api/auth/me")
    assert after.status_code == 401 and h.error_code(after) == "AUTHENTICATION_REQUIRED"
    assert second.get("/api/auth/me").status_code == 200
    anonymous = h.api().get("/api/auth/me")
    assert anonymous.status_code == 401 and h.error_code(anonymous) == "AUTHENTICATION_REQUIRED"
    admin_me = h.api(h.ADMIN_X).get("/api/auth/me").json()
    assert admin_me == {"user_id": h.user_id(h.ADMIN_X), "email": h.ADMIN_X, "name": "管理者 甲", "role": "admin"}


# trace: FR-004, AC-UC-002-013, ADDR-001, ADDR-002
def test_me_api_returns_only_own_four_items_for_buyer_and_admin_without_password(tmp_path, test_support):
    """IT-GF-050（AC-UC-002-013）：ログイン利用者情報照会は本人の利用者ID・メールアドレス・氏名・利用者区分の4項目だけ。"""
    test_support.set_now(h.BASE_TIME)
    accounts = [{"email": "hanako.sato@example.com", "password": "Hanako2027x", "name": "佐藤 花子", "role": "buyer"},
                {"email": "admin01@example.com", "password": "AdminOne2027", "name": "運営 一郎", "role": "admin"}]
    ok, _, err = h.load(tmp_path, h.definition(extra_users=accounts))
    assert ok, err
    for account in accounts:
        client = h.api(account["email"], account["password"])
        response = client.get("/api/auth/me")
        assert response.status_code == 200, account["email"]
        stored = User.objects.get(email=account["email"])
        assert response.json() == {"user_id": stored.pk, "email": account["email"], "name": account["name"],
                                   "role": account["role"]}
        content = h.text(response)
        assert account["password"] not in content and stored.password not in content
        assert "password" not in content
    anonymous = h.api().get("/api/auth/me")
    assert anonymous.status_code == 401 and h.error_code(anonymous) == "AUTHENTICATION_REQUIRED"
    invalid = h.api()
    invalid.credentials(HTTP_AUTHORIZATION="Bearer " + "0" * 32)
    rejected = invalid.get("/api/auth/me")
    assert rejected.status_code == 401 and h.error_code(rejected) == "AUTHENTICATION_REQUIRED"


# trace: NFR-SC-01, ADDR-015
def test_same_password_is_stored_as_distinct_salted_hashes_for_registration_and_initial_load(seeded):
    client = h.api()
    assert _register(client, "same1@example.com", password="Same2027pass").status_code == 201
    assert _register(client, "same2@example.com", password="Same2027pass").status_code == 201
    first = User.objects.get(email="same1@example.com").password
    second = User.objects.get(email="same2@example.com").password
    assert first != second
    for stored in (first, second):
        assert "Same2027pass" not in stored
        assert re.fullmatch(r"pbkdf2_sha256\$\d+\$[^$]+\$[^$]+", stored)
    loaded = User.objects.get(email=h.BUYER_A).password
    assert h.PASSWORDS[h.BUYER_A] not in loaded and loaded.startswith("pbkdf2_sha256$")
    assert User.objects.get(email="same1@example.com").check_password("Same2027pass")


# trace: NFR-SC-08, AC-UC-002-011, ADDR-001
def test_api_token_expires_exactly_24h_after_login_and_after_logout(seeded):
    client = h.api(h.BUYER_A)
    seeded.set_now(h.BASE_TIME + timedelta(hours=24) - timedelta(seconds=1))
    assert client.get("/api/auth/me").status_code == 200
    seeded.set_now(h.BASE_TIME + timedelta(hours=24))
    at_expiry = client.get("/api/cart")
    assert at_expiry.status_code == 401 and h.error_code(at_expiry) == "AUTHENTICATION_REQUIRED"
    seeded.set_now(h.BASE_TIME + timedelta(hours=24, seconds=1))
    assert client.get("/api/auth/me").status_code == 401
    seeded.set_now(h.BASE_TIME)
    fresh = h.api(h.BUYER_A)
    assert fresh.post("/api/auth/logout").status_code == 204
    assert fresh.get("/api/orders").status_code == 401


# trace: NFR-SC-09, AC-UC-002-015, ADDR-002
def test_screen_session_continues_after_29_minutes_and_redirects_to_login_after_31_minutes(seeded):
    client = h.screen(h.BUYER_A)
    seeded.set_now(h.BASE_TIME + timedelta(minutes=29))
    assert client.get("/cart").status_code == 200
    seeded.set_now(h.BASE_TIME + timedelta(minutes=29 + 31))
    expired = client.get("/cart")
    assert expired.status_code == 302 and expired["Location"] == "/login?next=/cart"
    assert client.get("/orders").status_code == 302
    admin = h.screen(h.ADMIN_X)
    seeded.set_now(h.BASE_TIME + timedelta(minutes=29 + 31 + 31))
    assert admin.get("/admin/orders")["Location"].startswith("/login")


# trace: NFR-SC-12, AC-UC-002-005, ADDR-015
def test_wrong_password_and_unknown_email_get_identical_failure_on_api_and_screen(seeded):
    client = h.api()
    ok = client.post("/api/auth/login", {"email": h.BUYER_A, "password": h.PASSWORDS[h.BUYER_A]}, format="json")
    assert ok.status_code == 200
    answers = [client.post("/api/auth/login", body, format="json") for body in (
        {"email": h.BUYER_A, "password": "Wrong1234"}, {"email": "nobody@example.com", "password": "Passw0rd"},
        {"email": "not-an-email", "password": "Passw0rd"})]
    assert {response.status_code for response in answers} == {401}
    assert answers[0].json() == answers[1].json() == answers[2].json()
    assert answers[0].json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert answers[0].json()["error"]["details"] == [] and "expires_at" not in answers[0].json()
    pages = [Client().post("/login", {"email": email, "password": password, "next": ""}) for email, password in (
        (h.BUYER_A, "Wrong1234"), ("nobody@example.com", "Passw0rd"))]
    assert pages[0].status_code == pages[1].status_code == 200
    messages = [re.findall(r'class="message message-error">([^<]+)<', h.text(page)) for page in pages]
    assert messages[0] == messages[1] and messages[0]
    admin = Client().post("/login", {"email": h.ADMIN_X, "password": h.PASSWORDS[h.ADMIN_X], "next": ""})
    assert admin.status_code == 302 and admin["Location"] == "/admin/orders"


# trace: NFR-SC-15, ADDR-015
def test_registration_cannot_create_admin_or_change_role_via_api_or_screen(seeded):
    response = _register(h.api(), "role-api@example.com", role="admin", user_role="admin")
    assert response.status_code == 201 and response.json()["role"] == "buyer"
    Client().post("/register", {"email": "role-screen@example.com", "password": "Passw0rd123",
                                "password_confirmation": "Passw0rd123", "name": "画面 太郎", "role": "admin"})
    assert User.objects.get(email="role-screen@example.com").role == "buyer"
    admin_count = User.objects.filter(role="admin").count()
    buyer = h.api(h.BUYER_A)
    for method in ("put", "patch", "delete"):
        assert getattr(buyer, method)("/api/auth/me", {"role": "admin"}, format="json").status_code == 405
    assert User.objects.filter(role="admin").count() == admin_count == 2
    assert User.objects.get(email=h.BUYER_A).role == "buyer"


# trace: NFR-SC-16, FR-001
@pytest.mark.parametrize("password", ["abc1234", "a1" * 32 + "b", "abcdefgh", "12345678", "user1@example.com",
                                      "USER1@EXAMPLE.COM"])
def test_password_policy_rejects_weak_passwords_on_registration(seeded, password):
    response = _register(h.api(), "user1@example.com", password=password)
    assert response.status_code == 400 and h.error_code(response) == "VALIDATION_ERROR"
    assert "password" in {item["field"] for item in response.json()["error"]["details"]}
    assert not User.objects.filter(email="user1@example.com").exists()


# trace: NFR-SC-16, FR-001
def test_password_policy_accepts_8_and_64_character_boundaries(seeded):
    assert _register(h.api(), "len8@example.com", password="abcd1234").status_code == 201
    assert _register(h.api(), "len64@example.com", password="a1" * 32).status_code == 201


# trace: NFR-SC-18, ADDR-001, ADDR-002
def test_multiple_logins_are_independent_for_api_and_screen(seeded):
    first, second = h.api(h.BUYER_A), h.api(h.BUYER_A)
    assert first.token != second.token
    assert first.get("/api/cart").status_code == second.get("/api/cart").status_code == 200
    assert first.post("/api/auth/logout").status_code == 204
    assert first.get("/api/cart").status_code == 401
    assert second.get("/api/cart").status_code == 200
    pc_home, pc_office = h.screen(h.BUYER_A), h.screen(h.BUYER_A)
    assert pc_home.cookies["sessionid"].value != pc_office.cookies["sessionid"].value
    assert pc_home.post("/logout", {"return_to": "/"}).status_code == 302
    assert pc_home.get("/cart").status_code == 302
    assert pc_office.get("/cart").status_code == 200


# trace: NFR-SC-19, AC-UC-002-021, ADDR-002, ADDR-001
def test_login_rotates_session_key_and_rejects_fixed_or_cross_channel_credentials(seeded):
    planted = SessionStore()
    planted["planted"] = True
    planted.create()
    victim = Client()
    victim.cookies["sessionid"] = planted.session_key
    response = victim.post("/login", {"email": h.BUYER_A, "password": h.PASSWORDS[h.BUYER_A], "next": "/cart"})
    assert response.status_code == 302 and response["Location"] == "/cart"
    cookie = response.cookies["sessionid"]
    assert cookie.value != planted.session_key and cookie["httponly"] is True and cookie["samesite"] == "Lax"
    attacker = Client()
    attacker.cookies["sessionid"] = planted.session_key
    assert attacker.get("/cart")["Location"] == "/login?next=/cart"
    token = h.api(h.BUYER_A).token
    api_as_cookie = Client()
    api_as_cookie.cookies["sessionid"] = token
    assert api_as_cookie.get("/cart").status_code == 302
    screen_key_as_bearer = h.api()
    screen_key_as_bearer.credentials(HTTP_AUTHORIZATION="Bearer " + cookie.value)
    assert screen_key_as_bearer.get("/api/auth/me").status_code == 401


# trace: FR-001, AC-UC-001-017, ADDR-003
@pytest.mark.django_db(transaction=True)
def test_simultaneous_registration_of_same_normalized_email_creates_one_user(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    for trial in range(1, 11):
        email = f"kenta.ito{trial:02d}@example.com"
        variants = [email, email.title(), email.upper(), email.replace("example.com", "EXAMPLE.com"), " " + email]
        clients = [h.api() for _ in variants]
        functions = [lambda c=c, v=v: _register(c, v, password="Passw0rd", name="伊藤 健太")
                     for c, v in zip(clients, variants)]
        results, spread = h.run_simultaneously(functions)
        assert spread <= 0.1, f"送信開始時刻の差 {spread:.3f}s"
        statuses = sorted(response.status_code for response in results)
        assert statuses == [201, 409, 409, 409, 409], (trial, statuses)
        assert all(h.error_code(response) == "EMAIL_ALREADY_REGISTERED" for response in results
                   if response.status_code == 409)
        assert User.objects.filter(email=email).count() == 1
