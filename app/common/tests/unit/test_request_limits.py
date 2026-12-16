# trace: NFR-SC-04, NFR-SC-10, NFR-OM-01, FR-001, FR-010, FR-011, ADDR-008, ADDR-010
"""要求の読込み時の上限超過・解析できない本文（ADDR-008）と LOG-02 の有無（ADDR-010）の単体テスト。

期待値の根拠：ADDR-008（③入力形式の誤りは VALIDATION_ERROR（400）、解析できない JSON 本文は details の field を body。
パーサーは JSON だけ）、NFR-SC-04（全外部入力をシステムが検証する）、NFR-SC-10（内部情報を応答に含めない）、
NFR-OM-01・ADDR-010（LOG-02 はシステムエラーの記録であり、利用者起因の入力の誤りでは出さない）、
FR-010 E-010-01（参照中のシステム障害はシステムエラー）。上限超過の field（本文は body、クエリは query）は
SR-IMPL-005 の修正仕様（SDLC Orchestrator の指示）による。
"""
import io
import json

import pytest
from django.conf import settings
from django.core.exceptions import RequestDataTooBig, TooManyFieldsSent, TooManyFilesSent
from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser

from accounts.models import User
from common import api
from common.parsers import JsonBodyParser
from common.tests.unit._helpers import log_events

DEEP = 100000


# trace: NFR-SC-04, ADDR-008
def _details(response):
    return json.loads(response.content.decode("utf-8"))["error"]["details"]


# trace: NFR-SC-04, NFR-OM-01, ADDR-008, ADDR-010
@pytest.mark.parametrize(
    ("exc", "field"),
    [(RequestDataTooBig(), "body"), (TooManyFilesSent(), "body"), (TooManyFieldsSent(), "query")],
)
def test_request_limit_exceptions_are_validation_errors_without_log02(caplog, exc, field):
    caplog.set_level("INFO")
    response = api.exception_handler(exc, {})
    assert response.status_code == 400
    error = response.data["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert [item["field"] for item in error["details"]] == [field]
    assert isinstance(error["details"][0]["reason"], str) and error["details"][0]["reason"]
    assert log_events(caplog, "error") == []


# trace: FR-001, NFR-SC-04, NFR-SC-10, NFR-OM-01, ADDR-008, ADDR-010
@pytest.mark.django_db
def test_body_exceeding_upload_limit_is_validation_error_on_body(client, caplog):
    # 本文の大きさの上限（DATA_UPLOAD_MAX_MEMORY_SIZE）は維持し、超過は入力形式の誤り（システムエラーにしない）
    caplog.set_level("INFO")
    padding = "x" * (settings.DATA_UPLOAD_MAX_MEMORY_SIZE + 1)
    body = json.dumps({"email": "big@example.com", "password": "Passw0rd", "password_confirmation": "Passw0rd",
                       "name": padding})
    response = client.post("/api/auth/register", data=body, content_type="application/json")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert [item["field"] for item in _details(response)] == ["body"]
    assert User.objects.count() == 0
    assert log_events(caplog, "error") == []
    for marker in ("Traceback", "RequestDataTooBig", "django"):
        assert marker not in response.content.decode("utf-8")


# trace: FR-011, NFR-SC-04, NFR-OM-01, ADDR-008, ADDR-010
@pytest.mark.django_db
def test_query_exceeding_field_count_limit_is_validation_error_on_query(client, caplog):
    # クエリの項目数の上限（DATA_UPLOAD_MAX_NUMBER_FIELDS）を超える要求は field=query の入力形式の誤り
    caplog.set_level("INFO")
    query = "&".join(f"x{number}=1" for number in range(settings.DATA_UPLOAD_MAX_NUMBER_FIELDS + 1))
    response = client.get(f"/api/products?{query}")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert [item["field"] for item in _details(response)] == ["query"]
    assert log_events(caplog, "error") == []


# trace: FR-011, NFR-SC-04, ADDR-008
@pytest.mark.django_db
def test_query_within_field_count_limit_is_not_rejected(client):
    # 上限ちょうどの項目数（未定義の項目は無視）は通常の処理となる
    query = "&".join(f"x{number}=1" for number in range(settings.DATA_UPLOAD_MAX_NUMBER_FIELDS))
    assert client.get(f"/api/products?{query}").status_code == 200


# trace: FR-001, NFR-SC-04, NFR-OM-01, ADDR-008, ADDR-010
@pytest.mark.django_db
@pytest.mark.parametrize("body", ["[" * DEEP, '{"a": ' * DEEP, '{"name": ' + "[" * DEEP],
                         ids=["deep_array", "deep_object", "deep_array_in_field"])
def test_deeply_nested_json_body_is_validation_error_on_body(client, caplog, body):
    # 入れ子が深すぎて解析できない本文も「解析できない JSON 本文」として VALIDATION_ERROR（field=body）、LOG-02 なし
    caplog.set_level("INFO")
    malformed = client.post("/api/auth/register", data="{bad json", content_type="application/json")
    response = client.post("/api/auth/register", data=body, content_type="application/json")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert _details(response) == _details(malformed)
    assert [item["field"] for item in _details(response)] == ["body"]
    assert log_events(caplog, "error") == []


# trace: NFR-SC-04, ADDR-008
def test_json_body_parser_rejects_recursion_in_parsing_as_parse_error():
    parser = JsonBodyParser()
    assert isinstance(parser, JSONParser)
    assert parser.media_type == "application/json"
    assert parser.parse(io.BytesIO(b'{"a": [1, {"b": null}]}'), "application/json", {}) == {"a": [1, {"b": None}]}
    with pytest.raises(ParseError):
        parser.parse(io.BytesIO(b"[" * DEEP), "application/json", {})
    with pytest.raises(ParseError):
        parser.parse(io.BytesIO(b"{bad"), "application/json", {})
    # ADDR-008：Web API のパーサーは JSON だけ
    assert settings.REST_FRAMEWORK["DEFAULT_PARSER_CLASSES"] == ["common.parsers.JsonBodyParser"]


# trace: FR-010, NFR-SC-10, NFR-OM-01, ADDR-008, ADDR-010
@pytest.mark.django_db
def test_recursion_error_raised_in_view_is_still_system_error(client, monkeypatch, caplog):
    # 本文の解析以外（業務処理）で生じた RecursionError はシステムエラー（500・LOG-02 1件）のまま
    from catalog import services

    def broken():
        raise RecursionError("secret-detail")

    monkeypatch.setattr(services, "list_categories", broken)
    caplog.set_level("INFO")
    response = client.get("/api/categories")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret-detail" not in response.content.decode("utf-8")
    errors = log_events(caplog, "error")
    assert [error["exception_type"] for error in errors] == ["RecursionError"]
