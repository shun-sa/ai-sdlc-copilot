# trace: NFR-SC-08, NFR-SC-18, FR-002, FR-003, FR-004, ADDR-001, ADDR-002, ADDR-006, ADDR-011
"""Web API のログイン状態（Bearer トークン、ADDR-001）の単体テスト（一時DBコンテナ）。

期待値の根拠：NFR-SC-08（ログインから24時間で無効。有効期限日時＝ログイン時刻＋24時間、ちょうど以降は無効。
ログアウトで無効。128ビット以上相当の推測困難な値）、NFR-SC-18（多重ログイン可）、FR-004 E-004-01。
"""
from datetime import timedelta

import pytest
from django.contrib.sessions.backends.db import SessionStore
from django.test import RequestFactory
from rest_framework import exceptions

from accounts import tokens
from accounts.authentication import BearerTokenAuthentication
from common.tests.unit._helpers import BASE_TIME, make_user

pytestmark = pytest.mark.django_db


# trace: NFR-SC-08, ADDR-001
def test_issue_returns_hard_to_guess_token_and_expiry_24h_from_login_second():
    user = make_user()
    token, expires_at = tokens.issue(user.pk, BASE_TIME.replace(microsecond=999999))
    # 英小文字・数字32文字（36^32 ≒ 2^165 > 2^128）
    assert len(token) == 32 and token.isalnum() and token == token.lower()
    assert expires_at == BASE_TIME + timedelta(hours=24)


# trace: NFR-SC-08, NFR-SC-18, ADDR-001
def test_each_login_gets_distinct_token_and_both_remain_valid():
    user = make_user()
    first, _ = tokens.issue(user.pk, BASE_TIME)
    second, _ = tokens.issue(user.pk, BASE_TIME)
    assert first != second
    assert tokens.resolve(first, BASE_TIME) == user.pk
    assert tokens.resolve(second, BASE_TIME) == user.pk


# trace: NFR-SC-08, ADDR-001, ADDR-006
@pytest.mark.parametrize(
    ("offset", "valid"),
    [(timedelta(hours=24) - timedelta(seconds=1), True),
     (timedelta(hours=24) - timedelta(microseconds=1), True),
     (timedelta(hours=24), False),
     (timedelta(hours=24, seconds=1), False)],
)
def test_token_expiry_boundary(offset, valid):
    # 有効期限日時ちょうど以降は無効（秒単位で判定。23:59:59.999999 は 23:59:59 として有効）
    user = make_user()
    token, _ = tokens.issue(user.pk, BASE_TIME)
    assert (tokens.resolve(token, BASE_TIME + offset) == user.pk) is valid


# trace: NFR-SC-08, FR-003, ADDR-001
def test_revoked_token_is_invalid():
    user = make_user()
    token, _ = tokens.issue(user.pk, BASE_TIME)
    assert tokens.revoke(token) is True
    assert tokens.resolve(token, BASE_TIME) is None
    assert tokens.revoke(token) is False


# trace: NFR-SC-08, ADDR-001
@pytest.mark.parametrize("token", [None, "", "short", "A" * 32, "a" * 33, "a" * 31 + "!", 12345])
def test_malformed_tokens_are_invalid(token):
    assert tokens.resolve(token, BASE_TIME) is None


# trace: NFR-SC-08, ADDR-001
def test_unknown_token_is_invalid():
    assert tokens.resolve("a" * 32, BASE_TIME) is None


# trace: NFR-SC-08, ADDR-001, ADDR-002
def test_screen_session_key_is_not_accepted_as_bearer():
    # 画面のログインセッション（API 専用の識別印なし／認証キーあり）は Bearer として受け付けない
    plain = SessionStore()
    plain["_auth_user_id"] = "1"
    plain.create()
    assert tokens.resolve(plain.session_key, BASE_TIME) is None
    mixed = SessionStore()
    mixed[tokens.API_TOKEN_MARK] = True
    mixed["_auth_user_id"] = "1"
    mixed["mc_api_user_id"] = 1
    mixed["mc_api_expires_at"] = int((BASE_TIME + timedelta(hours=1)).timestamp())
    mixed.create()
    assert tokens.resolve(mixed.session_key, BASE_TIME) is None


# trace: NFR-SC-08, ADDR-001
def test_record_with_broken_payload_is_invalid():
    store = SessionStore()
    store[tokens.API_TOKEN_MARK] = True
    store["mc_api_user_id"] = "1"
    store["mc_api_expires_at"] = "later"
    store.create()
    assert tokens.resolve(store.session_key, BASE_TIME) is None


# trace: FR-004, NFR-SC-08, ADDR-001
class TestBearerAuthentication:
    factory = RequestFactory()

    # trace: FR-004, ADDR-001
    def _request(self, header=None):
        extra = {"HTTP_AUTHORIZATION": header} if header is not None else {}
        return self.factory.get("/api/auth/me", **extra)

    # trace: FR-004, ADDR-001
    def test_no_header_is_anonymous(self):
        assert BearerTokenAuthentication().authenticate(self._request()) is None

    # trace: FR-004, NFR-SC-08, ADDR-001, ADDR-006
    def test_valid_bearer_returns_user(self, test_support):
        user = make_user()
        token, _ = tokens.issue(user.pk, BASE_TIME)
        test_support.set_now(BASE_TIME)
        authenticated, used = BearerTokenAuthentication().authenticate(self._request(f"bearer {token}"))
        assert authenticated.pk == user.pk and used == token

    # trace: FR-004, NFR-SC-08, ADDR-001
    @pytest.mark.parametrize("header", ["Bearer", "Basic abc", "Bearer a b", "Token " + "a" * 32, "Bearer " + "a" * 32])
    def test_invalid_header_or_token_fails(self, header, test_support):
        test_support.set_now(BASE_TIME)
        with pytest.raises(exceptions.AuthenticationFailed):
            BearerTokenAuthentication().authenticate(self._request(header))

    # trace: FR-004, ADDR-001
    def test_non_ascii_token_fails(self):
        request = self._request()
        request.META["HTTP_AUTHORIZATION"] = "Bearer \u00e9\u00e9".encode("latin-1").decode("latin-1")
        with pytest.raises(exceptions.AuthenticationFailed):
            BearerTokenAuthentication().authenticate(request)

    # trace: FR-004, ADDR-001, ADDR-011
    def test_token_of_deleted_user_fails(self, test_support):
        user = make_user()
        token, _ = tokens.issue(user.pk, BASE_TIME)
        user.delete()
        test_support.set_now(BASE_TIME)
        with pytest.raises(exceptions.AuthenticationFailed):
            BearerTokenAuthentication().authenticate(self._request(f"Bearer {token}"))

    # trace: FR-004, ADDR-001
    def test_authenticate_header(self):
        assert BearerTokenAuthentication().authenticate_header(self._request()) == 'Bearer realm="api"'
