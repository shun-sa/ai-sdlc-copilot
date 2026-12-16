# trace: FR-002, NFR-SC-04, NFR-SC-12, NFR-SC-22, ADDR-015, ADDR-001, ADDR-008, ADDR-010
"""ログイン（accounts.services.login、Web API）の使用できない文字・正規化の扱いの単体テスト（一時DBコンテナ）。

期待値の根拠：FR-002 6.2.3・BR-UC-002-002（ログインの入力エラーは未入力と JSON 文字列以外だけ。形式は検証せず、
該当する利用者がない場合として扱う）、AC-UC-002-005（どちらが誤りかを区別しない同一の通知）、BR-UC-002-012・
AC-UC-002-007（ログイン失敗の監査ログ。利用者を特定できる場合だけ対象利用者を記録）、NFR-SC-04（全外部入力を検証し
データベースの操作のエラーを起こさない）、NFR-SC-12（メールアドレス＋パスワードで認証）、BR-UC-002-001・CMN-15
（前後の空白（半角・全角スペース、タブ、改行）を除去し、英字を小文字にした値で照合）、D-01-02・DQ-01（英字 A〜Z だけを
小文字化）、ADDR-001・ADDR-015（認証失敗の理由を応答時間で区別させない）。SR-UT-003・QR-IMPL-017 の回帰。
"""
import json
from unittest import mock

import pytest

from accounts import services
from audit.choices import AuditResult, EventType
from audit.models import AuditLog
from common import values
from common.errors import ErrorCode, InvalidCredentials, ValidationFailed
from common.tests.unit._helpers import PASSWORD, make_user

pytestmark = pytest.mark.django_db

UNUSABLE_EMAILS = ["buyer\x00@example.com", "buyer@example.com\x00", "\ud800buyer@example.com", "\udfff"]
UNUSABLE_PASSWORDS = [PASSWORD + "\x00", "\x00", "\ud800" + PASSWORD, "Passw0rd\udfff"]


# trace: FR-002, ADDR-015
def _no_session(*_):
    raise AssertionError("ログイン状態を開始してはいけない")


# trace: FR-002, NFR-SC-22, ADDR-015
def _failure_logs():
    return list(AuditLog.objects.values_list("event_type", "result", "user_id"))


# trace: FR-002, NFR-SC-04, NFR-SC-22, ADDR-015
@pytest.mark.parametrize("email", UNUSABLE_EMAILS)
def test_login_email_with_unusable_characters_is_invalid_credentials_without_user(email):
    # 入力エラーにせず、該当する利用者がない場合（E-002-02）として扱う。対象の利用者は記録しない
    make_user("buyer@example.com")
    with pytest.raises(InvalidCredentials) as error:
        services.login(email=email, password=PASSWORD, start_session=_no_session)
    assert error.value.code == ErrorCode.INVALID_CREDENTIALS
    assert _failure_logs() == [(EventType.LOGIN_FAILURE, AuditResult.FAILURE, None)]


# trace: FR-002, NFR-SC-04, NFR-SC-22, ADDR-015
@pytest.mark.parametrize("password", UNUSABLE_PASSWORDS)
def test_login_password_with_unusable_characters_is_invalid_credentials_with_user(password):
    # メールアドレスで利用者を特定できる場合は、対象の利用者を記録して E-002-02
    user = make_user("buyer@example.com")
    with pytest.raises(InvalidCredentials) as error:
        services.login(email="buyer@example.com", password=password, start_session=_no_session)
    assert error.value.message == "メールアドレスまたはパスワードが正しくありません。"
    assert _failure_logs() == [(EventType.LOGIN_FAILURE, AuditResult.FAILURE, user.pk)]


# trace: FR-002, NFR-SC-04, ADDR-015, ADDR-001
@pytest.mark.parametrize(
    ("email", "password", "registered"),
    [("buyer@example.com", PASSWORD + "\x00", True), ("buyer\x00@example.com", PASSWORD, True),
     ("buyer\x00@example.com", "\ud800", True), ("nobody@example.com", "\udfff", False)],
)
def test_login_with_unusable_values_does_not_pass_them_to_password_hashing(email, password, registered):
    # 使用できない文字を含む値は照合・ハッシュ化に渡さず、照合と同程度の処理（1回のハッシュ化）で応答時間の差を抑える
    if registered:
        make_user("buyer@example.com")
    from django.contrib.auth import base_user, hashers

    with mock.patch.object(base_user, "make_password", wraps=hashers.make_password) as hashed, \
            mock.patch.object(base_user, "check_password", wraps=hashers.check_password) as checked:
        with pytest.raises(InvalidCredentials):
            services.login(email=email, password=password, start_session=_no_session)
    assert hashed.call_count + checked.call_count == 1
    for call in hashed.call_args_list + checked.call_args_list:
        assert isinstance(call.args[0], str) and call.args[0]
        assert not values.has_unusable_characters(call.args[0])


# trace: FR-002, NFR-SC-04, ADDR-015
@pytest.mark.parametrize(
    ("email", "password", "fields"),
    [("", "\x00", ["email"]), ("  ", "\ud800", ["email"]), (1, "\x00", ["email"]), ("\x00", "", ["password"]),
     ("\ud800", None, ["password"]), ("\x00", 1, ["password"])],
)
def test_login_input_errors_are_only_missing_or_non_string_values(email, password, fields):
    # E-002-01：入力エラーは未入力（0文字）と JSON 文字列以外だけ。使用できない文字を含む値は入力エラーにしない
    with pytest.raises(ValidationFailed) as error:
        services.login(email=email, password=password, start_session=_no_session)
    assert [item["field"] for item in error.value.details] == fields
    assert AuditLog.objects.count() == 0


# trace: FR-002, NFR-SC-04, NFR-SC-12, ADDR-015, ADDR-001, ADDR-008
def test_login_api_unusable_values_return_same_response_as_wrong_password(client):
    # AC-UC-002-005：誤パスワード・未登録と同一の通知（401 INVALID_CREDENTIALS）で、ログイン状態にならない
    make_user("hanako.sato@example.com")
    bodies = [
        json.dumps({"email": "hanako.sato@example.com", "password": "Wrong1234"}),
        json.dumps({"email": "nobody@example.com", "password": PASSWORD}),
        '{"email": "hanako.sato@example.com\\u0000", "password": "Passw0rd123"}',
        '{"email": "hanako.sato@example.com", "password": "Passw0rd123\\ud800"}',
        '{"email": "\\udfff", "password": "\\u0000"}',
    ]
    responses = [client.post("/api/auth/login", data=body, content_type="application/json") for body in bodies]
    assert {response.status_code for response in responses} == {401}
    contents = {response.content for response in responses}
    assert len(contents) == 1
    error = responses[0].json()["error"]
    assert error["code"] == "INVALID_CREDENTIALS" and error["details"] == []
    assert {response.get("WWW-Authenticate") for response in responses} == {responses[0].get("WWW-Authenticate")}
    assert "token" not in responses[2].json() and "expires_at" not in responses[2].json()
    assert AuditLog.objects.filter(event_type=EventType.LOGIN_FAILURE).count() == len(bodies)


# trace: FR-002, NFR-SC-12, NFR-SC-22, ADDR-015
def test_login_with_look_alike_email_cannot_use_other_users_password():
    # D-01-02：英字（A〜Z）以外は小文字化しないため、ケルビン記号（U+212A）のメールアドレスは「karo@example.com」の
    # 利用者を特定せず、その利用者のパスワードでもログインできない（SR-UT-003）
    karo = make_user("karo@example.com", password=PASSWORD)
    with pytest.raises(InvalidCredentials):
        services.login(email="\u212aaro@example.com", password=PASSWORD, start_session=_no_session)
    assert _failure_logs() == [(EventType.LOGIN_FAILURE, AuditResult.FAILURE, None)]
    look_alike = make_user("\u212aaro@example.com", password="Other1234x")
    with pytest.raises(InvalidCredentials):
        services.login(email="\u212aARO@EXAMPLE.COM", password=PASSWORD, start_session=_no_session)
    assert _failure_logs()[-1] == (EventType.LOGIN_FAILURE, AuditResult.FAILURE, look_alike.pk)
    logged_in, _ = services.login(email="KARO@EXAMPLE.COM", password=PASSWORD, start_session=lambda *_: None)
    assert logged_in.pk == karo.pk
    other, _ = services.login(email="\u212aaro@example.com", password="Other1234x", start_session=lambda *_: None)
    assert other.pk == look_alike.pk


# trace: FR-002, NFR-SC-12, ADDR-015
@pytest.mark.parametrize("email", ["\u3000karo@example.com\u3000", "\tkaro@example.com\t", "\nKaro@Example.com\r\n",
                                   " \u3000\t\nkaro@example.com \n"])
def test_login_strips_full_width_space_tab_and_newline_around_email(email):
    # BR-UC-002-001・CMN-15：前後の空白（半角・全角スペース、タブ、改行）を除去し英字を小文字にした値で照合する
    user = make_user("karo@example.com")
    logged_in, _ = services.login(email=email, password=PASSWORD, start_session=lambda *_: None)
    assert logged_in.pk == user.pk
    assert AuditLog.objects.get().event_type == EventType.LOGIN_SUCCESS
