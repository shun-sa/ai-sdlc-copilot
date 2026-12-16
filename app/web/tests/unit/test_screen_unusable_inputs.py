# trace: FR-011, FR-001, FR-002, NFR-SC-04, ADDR-008, ADDR-002, ADDR-015
"""画面（SCR-001・SCR-003・SCR-004）の使用できない文字を含む入力の単体テスト（一時DBコンテナ）。

期待値の根拠：NFR-SC-04（画面のフォームを含む全外部入力をシステムが検証し、データベースの操作のエラーを起こさない）、
SCR-001（検索条件に誤りがある場合は「検索条件に誤りがあります。条件を指定し直してください。」と項目名・理由を表示。
キーワードが文字数の上限を超える場合だけ SCR-001-OP01 の失敗時の表示）、FR-001 E-001-01（項目名と理由）、
FR-002 6.2.3・BR-UC-002-002（ログインの入力エラーは未入力だけ。それ以外は認証失敗の通知）、ADDR-002（戻り先は
自サイト内の相対パスだけ）。理由の文言は SR-IMPL-006 の修正仕様（SDLC Orchestrator の指示）による。
"""
import pytest
from django.test import RequestFactory

from accounts.models import User
from audit.choices import EventType
from audit.models import AuditLog
from common.tests.unit._helpers import BASE_TIME, PASSWORD, make_user
from web import screen

pytestmark = pytest.mark.django_db

UNUSABLE_REASON = "使用できない文字（NUL 文字または不正な文字コード）が含まれています。"


# trace: FR-011, ADDR-008
def _text(response):
    return response.content.decode("utf-8")


# trace: FR-011, NFR-SC-04, ADDR-008
@pytest.mark.parametrize("keyword", ["\x00", "マグ\x00"])
def test_product_list_rejects_keyword_with_unusable_characters_with_search_error_list(client, keyword):
    response = client.get("/", {"keyword": keyword})
    assert response.status_code == 200
    assert response.context["error_message"] == "検索条件に誤りがあります。条件を指定し直してください。"
    assert response.context["search_errors"] == [f"キーワード：{UNUSABLE_REASON}"]
    assert response.context["page"] is None
    assert "キーワードは50文字以内で入力してください。" not in _text(response)


# trace: FR-001, NFR-SC-04, ADDR-015
def test_register_screen_rejects_unusable_characters_with_field_reasons(client):
    response = client.post("/register", {"email": "nul@example.com", "password": "Passw0rd",
                                         "password_confirmation": "Passw0rd", "name": "画面\x00登録"})
    assert response.status_code == 200
    assert response.context["field_errors"] == {"name": [UNUSABLE_REASON]}
    assert not User.objects.exists()


# trace: FR-002, NFR-SC-04, ADDR-002, ADDR-015
@pytest.mark.parametrize(
    ("email", "password", "identified"),
    [("screen\x00@example.com", PASSWORD, False), ("screen@example.com", PASSWORD + "\x00", True)],
)
def test_login_screen_rejects_unusable_characters_as_authentication_failure(client, test_support, email, password,
                                                                            identified):
    test_support.set_now(BASE_TIME)
    user = make_user("screen@example.com")
    response = client.post("/login", {"email": email, "password": password})
    assert response.status_code == 200
    assert response.context["error_message"] == "メールアドレスまたはパスワードが正しくありません。"
    assert response.context["field_errors"] == {}
    assert response.context["header_user"] is None
    log = AuditLog.objects.get()
    assert (log.event_type, log.user_id) == (EventType.LOGIN_FAILURE, user.pk if identified else None)


# trace: FR-002, NFR-SC-04, ADDR-002
@pytest.mark.parametrize("target", ["/cart\x00", "/\x00/evil.example", "/orders?page=1\x00"])
def test_login_screen_ignores_next_with_unusable_characters(client, test_support, target):
    # 使用できない文字を含む戻り先は採用せず、利用者区分ごとの既定の画面へ遷移する
    test_support.set_now(BASE_TIME)
    make_user("next.nul@example.com")
    request = RequestFactory().get("/")
    assert screen.safe_return_path(request, target) is None
    # フォームでは送れない（UTF-8 で符号化できない）対になっていないサロゲートも採用しない
    assert screen.safe_return_path(request, target.replace("\x00", "\ud800")) is None
    response = client.post("/login", {"email": "next.nul@example.com", "password": PASSWORD, "next": target})
    assert response.status_code == 302 and response["Location"] == "/"
    assert client.get("/login", {"next": target}).context["next_path"] == ""
