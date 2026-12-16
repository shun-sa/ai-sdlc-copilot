# trace: NFR-SC-10, NFR-OM-01, FR-010, FR-011, FR-001, ADDR-008, ADDR-010
"""Web API の共通エラー応答（ADDR-008）と LOG-02（ADDR-010）の単体テスト。

期待値の根拠：NFR-SC-10（エラー応答に内部情報を含めず、システムエラーは利用者向けの文言のみ）、
NFR-OM-01（アプリケーションログを機械的に解析できる形式で出力）、FR-010 E-010-01・FR-011 E-011-02（システムエラー）、
FR-001 E-001-01（入力エラー）、ADDR-008（エラー形式 {error:{code,message,details,context}}・OPTIONS は 405）。
"""
import json

import pytest
from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework import exceptions as drf

from common import api
from common.errors import DEFAULT_MESSAGES, BusinessError, ErrorCode, ValidationFailed
from common.tests.unit._helpers import log_events

pytestmark = pytest.mark.django_db

INTERNAL_MARKERS = ("Traceback", "File \"", ".py", "psycopg", "django", "SELECT", "RuntimeError", "secret-detail")


# trace: NFR-SC-10, ADDR-008
def _body(response):
    return json.loads(response.content.decode("utf-8"))


# trace: NFR-SC-10, ADDR-008
@pytest.mark.parametrize(
    ("exc", "code", "status"),
    [
        (drf.NotAuthenticated(), ErrorCode.AUTHENTICATION_REQUIRED, 401),
        (drf.AuthenticationFailed(), ErrorCode.AUTHENTICATION_REQUIRED, 401),
        (drf.PermissionDenied(), ErrorCode.PERMISSION_DENIED, 403),
        (PermissionDenied(), ErrorCode.PERMISSION_DENIED, 403),
        (drf.NotFound(), ErrorCode.NOT_FOUND, 404),
        (Http404(), ErrorCode.NOT_FOUND, 404),
        (drf.MethodNotAllowed("PUT"), ErrorCode.METHOD_NOT_ALLOWED, 405),
        (drf.UnsupportedMediaType("text/plain"), ErrorCode.VALIDATION_ERROR, 400),
        (drf.ParseError(), ErrorCode.VALIDATION_ERROR, 400),
        (drf.ValidationError("x"), ErrorCode.VALIDATION_ERROR, 400),
    ],
)
def test_exception_handler_maps_framework_errors_to_error_format(exc, code, status):
    response = api.exception_handler(exc, {})
    assert response.status_code == status
    assert set(response.data["error"]) == {"code", "message", "details", "context"}
    assert response.data["error"]["code"] == code
    assert response.data["error"]["message"] == DEFAULT_MESSAGES[code]
    if code == ErrorCode.AUTHENTICATION_REQUIRED:
        assert response["WWW-Authenticate"] == 'Bearer realm="api"'


# trace: FR-001, ADDR-008
def test_exception_handler_keeps_service_error_details_and_context():
    response = api.exception_handler(ValidationFailed([{"field": "email", "reason": "r"}]), {})
    assert response.status_code == 400
    assert response.data["error"]["details"] == [{"field": "email", "reason": "r"}]
    business = api.exception_handler(BusinessError(ErrorCode.CART_EMPTY, context={"a": 1}), {})
    assert business.status_code == 409
    assert business.data["error"]["context"] == {"a": 1}


# trace: NFR-SC-10, NFR-OM-01, ADDR-008, ADDR-010
def test_unexpected_exception_becomes_internal_error_without_internal_details(caplog):
    caplog.set_level("INFO")
    response = api.exception_handler(RuntimeError("secret-detail SELECT * FROM x"), {})
    assert response.status_code == 500
    assert response.data["error"]["code"] == ErrorCode.INTERNAL_ERROR
    text = json.dumps(response.data, ensure_ascii=False)
    assert "secret-detail" not in text and "SELECT" not in text
    errors = log_events(caplog, "error")
    assert len(errors) == 1
    assert errors[0]["error_kind"] == "system_error"
    assert errors[0]["exception_type"] == "RuntimeError"
    assert "secret-detail" not in json.dumps(errors[0], ensure_ascii=False)


# trace: FR-010, NFR-SC-10, NFR-OM-01, ADDR-008, ADDR-010
def test_api_view_failure_returns_internal_error_and_logs_log02_once(client, monkeypatch, caplog):
    # E-010-01：参照中のシステム障害はシステムエラー（内部の詳細は含めない）
    from catalog import services

    def broken():
        raise RuntimeError("secret-detail")

    monkeypatch.setattr(services, "list_categories", broken)
    caplog.set_level("INFO")
    response = client.get("/api/categories")
    assert response.status_code == 500
    body = _body(response)
    assert body["error"]["code"] == ErrorCode.INTERNAL_ERROR
    assert body["error"]["details"] == [] and body["error"]["context"] == {}
    for marker in INTERNAL_MARKERS:
        assert marker not in response.content.decode("utf-8")
    errors = log_events(caplog, "error")
    assert len(errors) == 1
    assert errors[0]["action"] == "catalog.categories"


# trace: FR-011, ADDR-008
def test_options_method_is_method_not_allowed_without_metadata(client):
    # ADDR-008：OPTIONS は未定義メソッドとして 405、メタデータを返さず Allow にも含めない
    response = client.options("/api/products")
    assert response.status_code == 405
    body = _body(response)
    assert body["error"]["code"] == ErrorCode.METHOD_NOT_ALLOWED
    assert "OPTIONS" not in response.get("Allow", "")
    assert "name" not in body and "renders" not in body


# trace: FR-011, ADDR-008
def test_undefined_method_is_method_not_allowed(client):
    response = client.put("/api/products", data="{}", content_type="application/json")
    assert response.status_code == 405
    assert _body(response)["error"]["code"] == ErrorCode.METHOD_NOT_ALLOWED


# trace: FR-001, ADDR-008
def test_non_json_content_type_is_validation_error_on_body(client):
    response = client.post("/api/auth/register", data="email=a", content_type="application/x-www-form-urlencoded")
    assert response.status_code == 400
    body = _body(response)
    assert body["error"]["code"] == ErrorCode.VALIDATION_ERROR
    assert body["error"]["details"][0]["field"] == "body"


# trace: FR-001, ADDR-008
def test_malformed_json_is_validation_error_on_body(client):
    response = client.post("/api/auth/register", data="{bad json", content_type="application/json")
    assert response.status_code == 400
    assert _body(response)["error"]["details"][0]["field"] == "body"


# trace: FR-001, ADDR-008
def test_json_array_body_is_validation_error_on_body(client):
    response = client.post("/api/auth/register", data="[1, 2]", content_type="application/json")
    assert response.status_code == 400
    assert _body(response)["error"]["details"] == [
        {"field": "body", "reason": "要求本文は JSON オブジェクトで指定してください。"}
    ]


# trace: NFR-SC-10, ADDR-008
def test_unknown_api_path_returns_not_found_json(client):
    response = client.get("/api/no-such-endpoint")
    assert response.status_code == 404
    assert response["Content-Type"].startswith("application/json")
    assert _body(response)["error"]["code"] == ErrorCode.NOT_FOUND


# trace: NFR-SC-10, ADDR-008
def test_api_error_json_helpers():
    assert api.api_server_error(None).status_code == 500
    assert json.loads(api.api_not_found(None).content)["error"]["code"] == ErrorCode.NOT_FOUND


# trace: NFR-SC-10, ADDR-008
def test_api_response_is_json_even_when_browser_requests_html(client):
    # ADDR-013：ブラウザ表示 API を提供せず JSON だけで応答する
    response = client.get("/api/categories", HTTP_ACCEPT="text/html")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
