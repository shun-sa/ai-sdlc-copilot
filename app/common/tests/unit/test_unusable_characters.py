# trace: NFR-SC-04, NFR-US-03, FR-001, FR-011, ADDR-008
"""使用できない文字（NUL・対になっていないサロゲート）を含む外部入力の判定（common.values、ADDR-008）の単体テスト。

期待値の根拠：NFR-SC-04（全ての外部入力を型・桁数・値域・形式で検証し、データベースの操作のエラーを起こさない）、
NFR-US-03（入力・保存・表示できる文字は UTF-8 で符号化できる文字。JIS 第3・第4水準の漢字を含む）、
ADDR-008（入力形式の誤りは VALIDATION_ERROR（400）、details は要求項目名の field と日本語の reason）、
FR-001 E-001-01（条件を満たさない全項目の項目名と理由）、FR-011（キーワード）。
理由の文言は SR-IMPL-006 の修正仕様（SDLC Orchestrator の指示）による。
"""
import json

import pytest

from accounts.models import User
from common import values
from common.tests.unit._helpers import log_events

UNUSABLE_REASON = "使用できない文字（NUL 文字または不正な文字コード）が含まれています。"
# NUL（U+0000）と、UTF-8 で符号化できない対になっていないサロゲート（U+D800〜U+DFFF）を含む値
UNUSABLE_VALUES = ["a\x00b", "\x00", "abc\ud800", "\udfff", "\udbff\udc00x", " \x00 "]


# trace: NFR-SC-04, NFR-US-03, ADDR-008
@pytest.mark.parametrize("raw", UNUSABLE_VALUES)
def test_text_and_raw_text_reject_unusable_characters_with_reason(raw):
    # 前後の空白除去の前に判定し、型の誤りとは別の理由を通知する
    for parse in (values.text, values.raw_text):
        parsed = parse(raw)
        assert values.is_invalid(parsed)
        assert not parsed
        assert values.invalid_reason(parsed, "文字列で指定してください。") == UNUSABLE_REASON


# trace: NFR-US-03, NFR-SC-04, ADDR-008
@pytest.mark.parametrize("raw", ["\U00020bb7野 家", "髙橋 﨑", "①㈱", "\U0001f600", "abc"])
def test_text_accepts_utf8_encodable_characters_including_outside_bmp(raw):
    # NFR-US-03：UTF-8 で符号化できる文字（JIS 第3・第4水準の漢字、BMP 外の文字を含む）は使用できない文字に当たらない
    assert values.text(f"\u3000{raw}\t") == raw
    assert values.raw_text(raw) == raw
    assert not values.has_unusable_characters(raw)


# trace: NFR-SC-04, ADDR-008
@pytest.mark.parametrize(("raw", "expected"), [("a\x00", True), ("\ud800", True), ("\udfff", True), ("\ud7ff", False),
                                               ("\ue000", False), ("", False), (None, False), (1, False)])
def test_has_unusable_characters_boundary_of_surrogate_range(raw, expected):
    # U+D800〜U+DFFF の両端は使用できない文字、直前の U+D7FF・直後の U+E000 は使用できる文字
    assert values.has_unusable_characters(raw) is expected


# trace: NFR-SC-04, ADDR-008
def test_invalid_reason_keeps_default_reason_for_type_errors():
    # JSON 文字列以外（型の誤り）は従来どおり呼出し元の既定の理由を通知する
    assert values.invalid_reason(values.text(1), "文字列で指定してください。") == "文字列で指定してください。"
    assert values.invalid_reason(values.raw_text(["x"]), "既定") == "既定"
    assert values.invalid_reason("abc", "既定") == "既定"


# trace: FR-001, NFR-SC-04, NFR-US-03, ADDR-008
@pytest.mark.django_db
def test_register_api_with_nul_or_lone_surrogate_is_validation_error(client, caplog):
    # JSON の \u0000・\ud800 で届く値は VALIDATION_ERROR（400）とし、DB エラー（500・LOG-02）にしない
    caplog.set_level("INFO")
    body = ('{"email": "a\\u0000@example.com", "password": "Passw0rd\\ud800", '
            '"password_confirmation": "Passw0rd", "name": "\\udfff"}')
    response = client.post("/api/auth/register", data=body, content_type="application/json")
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    details = {(item["field"], item["reason"]) for item in error["details"]}
    assert {("email", UNUSABLE_REASON), ("password", UNUSABLE_REASON), ("name", UNUSABLE_REASON)} <= details
    assert User.objects.count() == 0
    assert log_events(caplog, "error") == []


# trace: FR-001, NFR-US-03, ADDR-008
@pytest.mark.django_db
def test_register_api_accepts_escaped_surrogate_pair_as_one_character(client):
    # 対になったサロゲートの JSON エスケープ（\ud842\udfb7）は1文字（U+20BB7）であり、使用できる文字として登録される
    body = ('{"email": "kichi@example.com", "password": "Passw0rd", "password_confirmation": "Passw0rd", '
            '"name": "\\ud842\\udfb7野 家"}')
    response = client.post("/api/auth/register", data=body, content_type="application/json")
    assert response.status_code == 201
    assert User.objects.get(email="kichi@example.com").name == "\U00020bb7野 家"


# trace: FR-011, NFR-SC-04, ADDR-008
@pytest.mark.django_db
@pytest.mark.parametrize("keyword", ["\x00", "マグ\x00"])
def test_products_api_keyword_with_nul_is_validation_error(client, caplog, keyword):
    caplog.set_level("INFO")
    response = client.get("/api/products", {"keyword": keyword})
    assert response.status_code == 400
    error = json.loads(response.content.decode("utf-8"))["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"] == [{"field": "keyword", "reason": UNUSABLE_REASON}]
    assert log_events(caplog, "error") == []
