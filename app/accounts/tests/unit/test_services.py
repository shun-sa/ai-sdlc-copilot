# trace: FR-001, FR-002, FR-003, FR-004, FR-060, NFR-SC-01, NFR-SC-15, NFR-SC-16, NFR-SC-22, NFR-SC-12, ADDR-015, ADDR-001, ADDR-002, ADDR-003, ADDR-010, ADDR-011
"""会員・認証の業務サービス（accounts.services）の単体テスト（一時DBコンテナ）。

期待値は FR-001〜FR-004（6.1〜6.4）・UC-001／UC-002 の AC・NFR-SC-01／15／16／22 から導出する。
"""
from unittest import mock

import pytest
from django.contrib.auth.hashers import identify_hasher
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.sessions.models import Session
from django.db import IntegrityError

from accounts import services, tokens
from accounts.choices import Role
from accounts.models import User
from audit.choices import AuditResult, EventType
from audit.models import AuditLog
from common.errors import AuthenticationRequired, BusinessError, ErrorCode, InvalidCredentials, ValidationFailed
from common.tests.unit._helpers import BASE_TIME, PASSWORD, make_admin, make_user

pytestmark = pytest.mark.django_db

EMAIL_254 = "a" * 64 + "@" + "b" * 62 + "." + "c" * 61 + "." + "d" * 61 + ".jp"
EMAIL_255 = "a" * 64 + "@" + "b" * 63 + "." + "c" * 61 + "." + "d" * 61 + ".jp"


# trace: FR-001, ADDR-015
def _register(**overrides):
    values = {"email": "hanako.sato@example.com", "password": "Passw0rd", "password_confirmation": "Passw0rd",
              "name": "佐藤 花子"}
    values.update(overrides)
    return services.register(**values)


# trace: FR-001, ADDR-015
def _fields(error):
    return [item["field"] for item in error.details]


# trace: FR-001, ADDR-015
def _reasons(error, field):
    return [item["reason"] for item in error.details if item["field"] == field]


# trace: FR-001, NFR-SC-15, ADDR-015
def test_register_creates_buyer_with_normalized_values(test_support):
    # AC-UC-001-001／003：正規化（前後空白除去・英小文字）、利用者区分＝購入者、登録日時＝処理時刻、自動ログインしない
    test_support.set_now(BASE_TIME.replace(microsecond=700000))
    user = _register(email="  Hanako.Sato@Example.COM ", name="　佐藤 花子 ")
    assert user.email == "hanako.sato@example.com"
    assert user.name == "佐藤 花子"
    assert user.role == Role.BUYER
    assert user.registered_at == BASE_TIME
    assert User.objects.count() == 1
    assert AuditLog.objects.count() == 0
    assert Session.objects.count() == 0


# trace: FR-001, NFR-SC-01, ADDR-015
def test_password_is_stored_as_salted_hash():
    # NFR-SC-01：平文・復号可能な形式で保存せず、同じパスワードでも保存値が異なる
    first = _register(email="first@example.com")
    second = _register(email="second@example.com")
    assert first.password != "Passw0rd"
    assert "Passw0rd" not in first.password
    assert first.password != second.password
    identify_hasher(first.password)
    assert first.check_password("Passw0rd")


# trace: FR-001, ADDR-015
def test_password_is_not_trimmed():
    # AC-UC-001-019：パスワードの前後空白を除去しない
    user = _register(password=" Passw0rd ", password_confirmation=" Passw0rd ")
    assert user.check_password(" Passw0rd ")
    assert not user.check_password("Passw0rd")


# trace: FR-001, NFR-SC-16, ADDR-015
@pytest.mark.parametrize(
    ("password", "accepted"),
    [("Passw0r", False), ("Passw0rd", True), ("P" + "a" * 62 + "1", True), ("P" + "a" * 63 + "1", False)],
)
def test_password_length_boundaries(password, accepted):
    # AC-UC-001-005／006：7文字×・8文字○・64文字○・65文字×
    if accepted:
        assert _register(password=password, password_confirmation=password).pk
    else:
        with pytest.raises(ValidationFailed) as error:
            _register(password=password, password_confirmation=password)
        assert _fields(error.value) == ["password"]
        assert _reasons(error.value, "password") == ["パスワードは8文字以上64文字以下で入力してください。"]
        assert User.objects.count() == 0


# trace: FR-001, NFR-SC-16, ADDR-015
@pytest.mark.parametrize(
    ("password", "reason"),
    [("Password", "パスワードには数字を1文字以上含めてください。"),
     ("12345678", "パスワードには英字を1文字以上含めてください。")],
)
def test_password_requires_letter_and_digit(password, reason):
    with pytest.raises(ValidationFailed) as error:
        _register(password=password, password_confirmation=password)
    assert _reasons(error.value, "password") == [reason]


# trace: FR-001, NFR-SC-16, ADDR-015
@pytest.mark.parametrize("password", ["hanako1@example.com", "HANAKO1@EXAMPLE.COM"])
def test_password_equal_to_email_case_insensitively_is_rejected(password):
    # AC-UC-001-008：英小文字化した値が正規化後のメールアドレスと一致するパスワードは拒否
    with pytest.raises(ValidationFailed) as error:
        _register(email="Hanako1@Example.com", password=password, password_confirmation=password)
    assert "メールアドレスと同じ文字列はパスワードに使用できません。" in _reasons(error.value, "password")


# trace: FR-001, ADDR-015
def test_confirmation_mismatch():
    with pytest.raises(ValidationFailed) as error:
        _register(password_confirmation="Passw0rD")
    assert _fields(error.value) == ["password_confirmation"]


# trace: FR-001, ADDR-015
@pytest.mark.parametrize(("name", "accepted"), [("", False), ("　 ", False), ("名" * 50, True), ("名" * 51, False)])
def test_name_length_boundaries(name, accepted):
    # AC-UC-001-010：0文字×・50文字○・51文字×（前後空白除去後）
    if accepted:
        assert _register(name=name).name == name
    else:
        with pytest.raises(ValidationFailed) as error:
            _register(name=name)
        assert _fields(error.value) == ["name"]


# trace: FR-001, ADDR-015
def test_email_format_and_length_boundaries():
    # AC-UC-001-012：(a)「@」なし×、(b) 254文字○、(c) 255文字×
    with pytest.raises(ValidationFailed) as missing_at:
        _register(email="hanako.example.com")
    assert _reasons(missing_at.value, "email") == ["メールアドレスの形式で入力してください。"]
    assert _register(email=EMAIL_254).email == EMAIL_254
    with pytest.raises(ValidationFailed) as too_long:
        _register(email=EMAIL_255)
    assert _reasons(too_long.value, "email") == ["メールアドレスは254文字以内で入力してください。"]
    assert User.objects.count() == 1


# trace: FR-001, ADDR-015
@pytest.mark.parametrize("email", ["a b@example.com", "a@@example.com", "@example.com", "a@"])
def test_email_with_space_or_wrong_at_is_rejected(email):
    with pytest.raises(ValidationFailed):
        _register(email=email)


# trace: FR-001, ADDR-015
def test_all_invalid_fields_are_reported_together():
    # AC-UC-001-011：条件を満たさない全項目を通知
    with pytest.raises(ValidationFailed) as error:
        services.register(email="", password="", password_confirmation="", name="")
    assert set(_fields(error.value)) == {"email", "password", "password_confirmation", "name"}


# trace: FR-001, ADDR-015
def test_non_string_values_are_validation_errors():
    with pytest.raises(ValidationFailed) as error:
        services.register(email=1, password=2, password_confirmation=3, name=4)
    assert set(_fields(error.value)) == {"email", "password", "password_confirmation", "name"}


# trace: FR-001, ADDR-015
def test_missing_values_are_validation_errors():
    with pytest.raises(ValidationFailed) as error:
        services.register(email=None, password=None, password_confirmation=None, name=None)
    assert set(_fields(error.value)) == {"email", "password", "password_confirmation", "name"}


# trace: FR-001, ADDR-015, ADDR-003
def test_duplicate_email_after_normalization_is_business_error():
    # AC-UC-001-004：正規化後に同一となるメールアドレスは E-001-02（購入者・管理者を問わない）
    make_admin("hanako.sato@example.com")
    with pytest.raises(BusinessError) as error:
        _register(email=" HANAKO.SATO@example.com")
    assert error.value.code == ErrorCode.EMAIL_ALREADY_REGISTERED
    assert User.objects.count() == 1


# trace: FR-001, ADDR-015
def test_input_errors_take_precedence_over_duplicate():
    # AC-UC-001-013：入力不備は登録済み判定より優先
    make_user("hanako.sato@example.com")
    with pytest.raises(ValidationFailed) as error:
        _register(password="Passw0r", password_confirmation="Passw0r")
    assert _fields(error.value) == ["password"]


# trace: FR-001, ADDR-003
def test_concurrent_duplicate_insert_is_reported_as_already_registered():
    # 6.1.9：同時登録の後着は E-001-02。先着が登録済み判定の後に登録した状況を、1回目の存在判定を
    # 「未登録」と返す Stub で再現し、一意制約違反を登録済みとして扱うことを確認する
    make_user("race@example.com")
    from django.db.models.query import QuerySet

    original_exists = QuerySet.exists
    calls = {"count": 0}

    def first_call_misses(self):
        calls["count"] += 1
        if calls["count"] == 1:
            return False
        return original_exists(self)

    with mock.patch.object(QuerySet, "exists", first_call_misses):
        with pytest.raises(BusinessError) as error:
            _register(email="race@example.com")
    assert error.value.code == ErrorCode.EMAIL_ALREADY_REGISTERED
    assert User.objects.filter(email="race@example.com").count() == 1


# trace: FR-001, ADDR-003
def test_other_integrity_errors_are_not_hidden():
    with mock.patch.object(User, "save", side_effect=IntegrityError("other")):
        with pytest.raises(IntegrityError):
            _register(email="integrity@example.com")


# trace: FR-001, ADDR-015
def test_normalize_email_converts_ascii_letters_to_lowercase():
    # FR-001 手順1・D-01-02：前後の空白を除去し、全体の英字を小文字に変換する（UC-001 の例）
    assert services.normalize_email(" Hanako.Sato@Example.COM ") == "hanako.sato@example.com"


# trace: FR-001, FR-002, FR-060, ADDR-015
@pytest.mark.parametrize("value", ["\u212aaro@example.com", "\u0130x@example.com"])
def test_normalize_email_does_not_change_non_english_letters(value):
    # QR-IMPL-013：D-01-02「全体の英字を小文字に変換」、CMN-15「英字の大文字・小文字の変換は各機能の定め」。
    # ケルビン記号（U+212A）・点付き I（U+0130）は英字ではないため、変換しない（英字だけを小文字にする）。
    assert services.normalize_email(value) == value


# trace: FR-001, ADDR-015
def test_register_keeps_letters_outside_a_to_z_in_email():
    # FR-001 手順1・D-01-02：前後の空白を除去し英字（A〜Z）だけを小文字に変換した値を登録する。英字でない文字（U+212A）は
    # そのまま登録され、検査制約「英字は小文字のみ」（migration 0002）に違反しない（UT-DEF-001 の回帰）
    user = _register(email=" \u212aARO@Example.com ")
    assert user.email == "\u212aaro@example.com"
    assert list(User.objects.values_list("email", flat=True)) == ["\u212aaro@example.com"]


# trace: FR-001, ADDR-015
def test_register_uniqueness_is_judged_after_lowercasing_english_letters_only():
    # DQ-01：一意性は英字を小文字に変換した後の値で判定する。U+212A は英字ではないため「k」と同じ値にならず、
    # 英字の大文字・小文字だけが異なるメールアドレスは登録済みになる
    _register(email="\u212aaro@example.com")
    assert _register(email="Karo@example.com").email == "karo@example.com"
    with pytest.raises(BusinessError) as error:
        _register(email="\u212aARO@EXAMPLE.COM")
    assert error.value.code == ErrorCode.EMAIL_ALREADY_REGISTERED
    assert User.objects.count() == 2


# trace: FR-001, NFR-SC-16, ADDR-015
@pytest.mark.parametrize(
    ("email", "rejected"),
    [("\u212aaro1@example.com", True), ("karo1@example.com", False)],
)
def test_password_equal_to_email_after_lowercasing_english_letters_only_is_rejected(email, rejected):
    # BR-UC-001-002：英小文字化（英字 A〜Z だけを変換）した値が正規化後のメールアドレスと一致するパスワードは拒否する。
    # 英字でない文字（U+212A）は変換しないため、「k」のメールアドレスとは一致しない
    password = "\u212aARO1@EXAMPLE.COM"
    if rejected:
        with pytest.raises(ValidationFailed) as error:
            _register(email=email, password=password, password_confirmation=password)
        assert _reasons(error.value, "password") == ["メールアドレスと同じ文字列はパスワードに使用できません。"]
        assert User.objects.count() == 0
    else:
        assert _register(email=email, password=password, password_confirmation=password).check_password(password)


# trace: FR-002, ADDR-015
def test_login_finds_user_by_email_with_letters_outside_a_to_z():
    # FR-002・D-01-02：ログインでも登録と同じ正規化（前後空白除去・英字 A〜Z だけを小文字化）で利用者を特定する
    user = make_user("\u212aaro@example.com")
    logged_in, _ = services.login(email=" \u212aARO@EXAMPLE.COM ", password=PASSWORD, start_session=lambda *_: None)
    assert logged_in.pk == user.pk


# trace: FR-002, NFR-SC-22, NFR-SC-12, ADDR-015, ADDR-010
def test_login_success_starts_session_and_records_audit(test_support):
    test_support.set_now(BASE_TIME)
    user = make_user("buyer@example.com")
    calls = []
    logged_in, result = services.login(email=" BUYER@example.com ", password=PASSWORD,
                                       start_session=lambda account, at: calls.append((account.pk, at)) or "ok")
    assert logged_in.pk == user.pk
    assert result == "ok"
    assert calls == [(user.pk, BASE_TIME)]
    log = AuditLog.objects.get()
    assert (log.event_type, log.result, log.user_id, log.occurred_at) == (
        EventType.LOGIN_SUCCESS, AuditResult.SUCCESS, user.pk, BASE_TIME)


# trace: FR-002, NFR-SC-22, NFR-SC-15, ADDR-015
def test_admin_login_is_audited():
    admin = make_admin("ops@example.com")
    services.login(email="ops@example.com", password=PASSWORD, start_session=lambda *_: None)
    assert AuditLog.objects.get().user_id == admin.pk


# trace: FR-002, NFR-SC-22, ADDR-015
def test_login_unknown_email_records_failure_without_user():
    # 手順4：対象の利用者＝値なしでログイン失敗を記録し、E-002-02
    start = mock.Mock()
    with pytest.raises(InvalidCredentials) as error:
        services.login(email="nobody@example.com", password=PASSWORD, start_session=start)
    assert error.value.code == ErrorCode.INVALID_CREDENTIALS
    start.assert_not_called()
    log = AuditLog.objects.get()
    assert (log.event_type, log.result, log.user_id) == (EventType.LOGIN_FAILURE, AuditResult.FAILURE, None)
    assert log.detail is None


# trace: FR-002, NFR-SC-22, ADDR-015
def test_login_wrong_password_records_failure_with_user():
    user = make_user("wrongpw@example.com")
    start = mock.Mock()
    with pytest.raises(InvalidCredentials) as error:
        services.login(email="wrongpw@example.com", password="Passw0rd999", start_session=start)
    # どちらが誤りかを区別しない（未登録の場合と同じコード・文言）
    assert error.value.message == "メールアドレスまたはパスワードが正しくありません。"
    start.assert_not_called()
    log = AuditLog.objects.get()
    assert (log.event_type, log.user_id) == (EventType.LOGIN_FAILURE, user.pk)


# trace: FR-002, ADDR-015
def test_login_password_is_case_sensitive_and_not_trimmed():
    make_user("case@example.com")
    with pytest.raises(InvalidCredentials):
        services.login(email="case@example.com", password=PASSWORD.upper(), start_session=lambda *_: None)
    with pytest.raises(InvalidCredentials):
        services.login(email="case@example.com", password=f" {PASSWORD}", start_session=lambda *_: None)


# trace: FR-002, ADDR-015
def test_login_missing_fields_are_validation_errors_without_audit():
    # E-002-01：未入力の全項目を通知し、監査ログは記録しない。形式の判定は行わない
    with pytest.raises(ValidationFailed) as error:
        services.login(email="  ", password="", start_session=lambda *_: None)
    assert set(_fields(error.value)) == {"email", "password"}
    with pytest.raises(ValidationFailed) as typed:
        services.login(email=1, password=2, start_session=lambda *_: None)
    assert set(_fields(typed.value)) == {"email", "password"}
    assert AuditLog.objects.count() == 0
    with pytest.raises(InvalidCredentials):
        services.login(email="not-an-email", password="x", start_session=lambda *_: None)


# trace: FR-003, NFR-SC-22, ADDR-001, ADDR-011
def test_logout_api_revokes_only_used_token_and_audits(test_support):
    test_support.set_now(BASE_TIME)
    user = make_user()
    first, _ = tokens.issue(user.pk, BASE_TIME)
    second, _ = tokens.issue(user.pk, BASE_TIME)
    services.logout_api(user_id=user.pk, token=first)
    assert tokens.resolve(first, BASE_TIME) is None
    assert tokens.resolve(second, BASE_TIME) == user.pk
    log = AuditLog.objects.get()
    assert (log.event_type, log.result, log.user_id) == (EventType.LOGOUT, AuditResult.SUCCESS, user.pk)


# trace: FR-003, ADDR-001
def test_logout_api_with_already_revoked_token_is_authentication_error():
    user = make_user()
    token, _ = tokens.issue(user.pk, BASE_TIME)
    tokens.revoke(token)
    with pytest.raises(AuthenticationRequired):
        services.logout_api(user_id=user.pk, token=token)
    assert AuditLog.objects.count() == 0


# trace: FR-003, NFR-SC-22, ADDR-002
def test_logout_screen_deletes_only_that_session():
    user = make_user()
    sessions = []
    for _ in range(2):
        store = SessionStore()
        store["x"] = 1
        store.create()
        sessions.append(store.session_key)
    services.logout_screen(user_id=user.pk, session_key=sessions[0])
    assert not Session.objects.filter(session_key=sessions[0]).exists()
    assert Session.objects.filter(session_key=sessions[1]).exists()
    assert AuditLog.objects.get().event_type == EventType.LOGOUT


# trace: FR-003, ADDR-002
@pytest.mark.parametrize("session_key", [None, "", "missingkey0000000000000000000000"])
def test_logout_screen_without_live_session_is_authentication_error(session_key):
    user = make_user()
    with pytest.raises(AuthenticationRequired):
        services.logout_screen(user_id=user.pk, session_key=session_key)
    assert AuditLog.objects.count() == 0


# trace: FR-004, ADDR-011
def test_get_profile_returns_current_user():
    user = make_user(name="照会 太郎")
    profile = services.get_profile(user.pk)
    assert (profile.pk, profile.email, profile.name, profile.role) == (user.pk, user.email, "照会 太郎", Role.BUYER)


# trace: FR-004, ADDR-011
def test_get_profile_of_deleted_user_is_authentication_error():
    # ADDR-011：認証で特定した利用者を読み直し、存在しない場合は認証エラー
    with pytest.raises(AuthenticationRequired):
        services.get_profile(999999)


# trace: FR-001, ADDR-015
def test_user_model_properties():
    buyer = make_user()
    admin = make_admin()
    assert buyer.is_buyer and not buyer.is_admin
    assert admin.is_admin and not admin.is_buyer
    assert str(buyer) == f"User({buyer.pk})"
