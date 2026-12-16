# trace: ADDR-015, ADDR-001, ADDR-002, ADDR-003, ADDR-010, ADDR-011, ADDR-008
"""会員・認証の業務サービス（FR-001 会員登録、FR-002 ログイン、FR-003 ログアウト、FR-004 利用者情報照会）。

判定順序の③入力〜⑥業務ルールと更新トランザクションをここに置き、画面（web）と API（accounts.api）から共通に呼ぶ。
各トランザクションは最初に直列化の共有勧告ロックを取得し（ADDR-011）、認証で特定した利用者を読み直す。
"""
import re

from django.contrib.sessions.models import Session
from django.db import IntegrityError, transaction

from accounts import tokens
from accounts.choices import Role
from accounts.models import User
from audit import services as audit
from audit.choices import AuditResult, EventType
from common import clock, values
from common.errors import (
    AuthenticationRequired,
    BusinessError,
    ErrorCode,
    FieldErrors,
    InvalidCredentials,
)
from common.locking import acquire_shared

EMAIL_MAX_LENGTH = 254
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 64
NAME_MAX_LENGTH = 50

_EMAIL_FORMAT = re.compile(r"[^@\s]+@[^@\s]+")
_HAS_LETTER = re.compile(r"[A-Za-z]")
_HAS_DIGIT = re.compile(r"[0-9]")
# D-01-02「全体の英字を小文字に変換」・CMN-15：半角英大文字（A〜Z）だけを英小文字へ変換する。
# str.lower() はケルビン記号（U+212A）→「k」、点付き I（U+0130）→2文字のように英字以外も変えるため使わない（QR-IMPL-013）。
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")

TYPE_REASON = "文字列で指定してください。"
# ログインで照合しない値の代わりにハッシュ化する固定値（応答時間で認証失敗の理由を区別させない。ADDR-001・ADDR-015）。
_TIMING_DUMMY_PASSWORD = "timing-dummy-password-0"


# trace: ADDR-015
def normalize_email(value):
    """メールアドレスの正規化（前後の空白除去と全体の英小文字化）。会員登録・ログイン・初期データ一括投入で共通に使う。

    英小文字化は英字（A〜Z）だけを対象とし、英字以外の文字は変換しない。
    """
    return to_ascii_lower(value.strip())


# trace: ADDR-015
def to_ascii_lower(value):
    """英字（A〜Z）だけを英小文字に変換する（英字以外の文字は変換しない）。"""
    return value.translate(_ASCII_LOWER)


# trace: ADDR-015
def email_problem(normalized):
    """正規化後のメールアドレスの条件違反の理由（なければ None）。"""
    if normalized == "":
        return "メールアドレスを入力してください。"
    if len(normalized) > EMAIL_MAX_LENGTH:
        return "メールアドレスは254文字以内で入力してください。"
    if not _EMAIL_FORMAT.fullmatch(normalized):
        return "メールアドレスの形式で入力してください。"
    return None


# trace: ADDR-015
def password_problems(password, normalized_email):
    """パスワード条件（8〜64文字、英字・数字を各1文字以上、英小文字化した値がメールアドレスと一致しない）の違反理由。"""
    if password == "":
        return ["パスワードを入力してください。"]
    problems = []
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        problems.append("パスワードは8文字以上64文字以下で入力してください。")
    if not _HAS_LETTER.search(password):
        problems.append("パスワードには英字を1文字以上含めてください。")
    if not _HAS_DIGIT.search(password):
        problems.append("パスワードには数字を1文字以上含めてください。")
    if normalized_email and to_ascii_lower(password) == normalized_email:
        problems.append("メールアドレスと同じ文字列はパスワードに使用できません。")
    return problems


# trace: ADDR-015
def name_problem(name):
    if name == "":
        return "氏名を入力してください。"
    if len(name) > NAME_MAX_LENGTH:
        return "氏名は50文字以内で入力してください。"
    return None


# trace: ADDR-011, ADDR-003
def current_user(user_id, *, for_update=False):
    """共有ロック取得後に、認証で特定した利用者を読み直す。存在しない場合は認証エラー（ADDR-011）。"""
    queryset = User.objects.filter(pk=user_id)
    if for_update:
        queryset = queryset.select_for_update()
    user = queryset.first()
    if user is None:
        raise AuthenticationRequired()
    return user


# trace: ADDR-015, ADDR-003, ADDR-011
def register(*, email, password, password_confirmation, name):
    """FR-001 会員登録。利用者区分は常に購入者（要求に含まれる区分は無視する）。自動ログインしない。"""
    errors = FieldErrors()
    email_value = values.text(email)
    password_value = values.raw_text(password)
    confirmation_value = values.raw_text(password_confirmation)
    name_value = values.text(name)

    normalized = ""
    if values.is_invalid(email_value):
        errors.add("email", values.invalid_reason(email_value, TYPE_REASON))
    else:
        normalized = normalize_email(email_value or "")
        problem = email_problem(normalized)
        if problem:
            errors.add("email", problem)
    if values.is_invalid(password_value):
        errors.add("password", values.invalid_reason(password_value, TYPE_REASON))
        password_value = None
    else:
        for problem in password_problems(password_value or "", normalized if not errors.has("email") else ""):
            errors.add("password", problem)
    if values.is_invalid(confirmation_value):
        errors.add("password_confirmation", values.invalid_reason(confirmation_value, TYPE_REASON))
    elif not confirmation_value:
        errors.add("password_confirmation", "パスワード（確認）を入力してください。")
    elif password_value is not None and confirmation_value != password_value:
        errors.add("password_confirmation", "パスワード（確認）がパスワードと一致しません。")
    if values.is_invalid(name_value):
        errors.add("name", values.invalid_reason(name_value, TYPE_REASON))
    else:
        problem = name_problem(name_value or "")
        if problem:
            errors.add("name", problem)
    errors.raise_if_any()

    registered_at = clock.now_seconds()
    with transaction.atomic():
        acquire_shared()
        if User.objects.filter(email=normalized).exists():
            raise BusinessError(ErrorCode.EMAIL_ALREADY_REGISTERED)
        user = User(email=normalized, name=name_value, role=Role.BUYER, registered_at=registered_at)
        user.set_password(password_value)
        try:
            with transaction.atomic():
                user.save()
        except IntegrityError:
            # 同一メールアドレスの同時登録（後着）。それ以外の制約違反はロック漏れとしてシステムエラーにする（ADDR-003）。
            if User.objects.filter(email=normalized).exists():
                raise BusinessError(ErrorCode.EMAIL_ALREADY_REGISTERED) from None
            raise
    return user


# trace: ADDR-015, ADDR-001, ADDR-002, ADDR-010, ADDR-011
def login(*, email, password, start_session):
    """FR-002 ログイン。

    start_session(user, logged_in_at) はログイン状態を新たに1件開始する呼出し元の処理
    （API は Bearer トークンの発行、画面は django.contrib.auth.login()）。
    認証失敗はメールアドレス・パスワードのどちらが誤りかを区別しない。失敗の監査ログは独立したトランザクションで確定する。

    入力エラーは未入力（0文字）と JSON 文字列以外の値だけとする（FR-002 6.2.3・BR-UC-002-002・ADDR-008 4章）。
    使用できない文字（NUL・対になっていないサロゲート）を含む値は入力エラーにせず（AC-UC-002-005）、
    データベースの照合・パスワードのハッシュ化に渡さずに認証失敗（E-002-02）として扱う（QR-IMPL-017、NFR-SC-04）。
    """
    errors = FieldErrors()
    email_value = values.text(email)
    password_value = values.raw_text(password)
    email_unusable = email_value is values.UNUSABLE
    password_unusable = password_value is values.UNUSABLE
    # 使用できない文字を含む値は1文字以上の文字列であり、未入力にも JSON 文字列以外にも当たらない。
    if values.is_invalid(email_value) and not email_unusable:
        errors.add("email", TYPE_REASON)
    elif not email_unusable and not email_value:
        errors.add("email", "メールアドレスを入力してください。")
    if values.is_invalid(password_value) and not password_unusable:
        errors.add("password", TYPE_REASON)
    elif not password_unusable and not password_value:
        errors.add("password", "パスワードを入力してください。")
    errors.raise_if_any()
    # 使用できない文字を含むメールアドレスは登録・初期データ投入で拒否されるため、該当する利用者はない。
    normalized = None if email_unusable else normalize_email(email_value)

    logged_in_at = clock.now_seconds()
    failed = False
    failure_user_id = None
    with transaction.atomic():
        acquire_shared()
        user = None if normalized is None else User.objects.filter(email=normalized).first()
        if user is None:
            # 利用者がいない場合も照合と同程度の処理を行い、応答時間で区別させない。
            User().set_password(_TIMING_DUMMY_PASSWORD if password_unusable else password_value)
            failed = True
        elif password_unusable:
            # 使用できない文字を含むパスワードは登録済みのパスワードと一致し得ない。照合に代えて同程度の処理を行う。
            User().set_password(_TIMING_DUMMY_PASSWORD)
            failed = True
            failure_user_id = user.pk
        elif not user.check_password(password_value):
            failed = True
            failure_user_id = user.pk
        else:
            session_result = start_session(user, logged_in_at)
            audit.record(event_type=EventType.LOGIN_SUCCESS, result=AuditResult.SUCCESS,
                         occurred_at=logged_in_at, user_id=user.pk)
    if failed:
        with transaction.atomic():
            acquire_shared()
            audit.record(event_type=EventType.LOGIN_FAILURE, result=AuditResult.FAILURE,
                         occurred_at=logged_in_at, user_id=failure_user_id)
        raise InvalidCredentials()
    return user, session_result


# trace: ADDR-001, ADDR-010, ADDR-011
def logout_api(*, user_id, token):
    """FR-003（Web API）。要求に使われた当該トークンのレコードだけを削除し、ログアウトの監査ログを記録する。"""
    occurred_at = clock.now_seconds()
    with transaction.atomic():
        acquire_shared()
        current_user(user_id)
        if not tokens.revoke(token):
            raise AuthenticationRequired()
        audit.record(event_type=EventType.LOGOUT, result=AuditResult.SUCCESS, occurred_at=occurred_at,
                     user_id=user_id)


# trace: ADDR-002, ADDR-010, ADDR-011
def logout_screen(*, user_id, session_key):
    """FR-003（画面）。当該セッションのレコードだけを削除し、ログアウトの監査ログを記録する。

    呼出し元は成功後に django.contrib.auth.logout() でセッションを破棄する（他の端末のセッションは消さない）。
    """
    occurred_at = clock.now_seconds()
    with transaction.atomic():
        acquire_shared()
        current_user(user_id)
        deleted = 0
        if session_key:
            deleted, _ = Session.objects.filter(session_key=session_key).delete()
        if not deleted:
            raise AuthenticationRequired()
        audit.record(event_type=EventType.LOGOUT, result=AuditResult.SUCCESS, occurred_at=occurred_at,
                     user_id=user_id)


# trace: ADDR-011, ADDR-015
def get_profile(user_id):
    """FR-004 ログイン利用者情報照会。"""
    with transaction.atomic():
        acquire_shared()
        return current_user(user_id)
