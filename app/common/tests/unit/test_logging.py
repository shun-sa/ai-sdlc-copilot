# trace: NFR-OM-01, NFR-OM-18, NFR-SC-06, NFR-OM-11, NFR-SC-10, ADDR-010, ADDR-008
"""要求識別子・LOG-01〜LOG-03・LOG-05・LOG-06 の出力（ADDR-010）の単体テスト。

期待値の根拠：NFR-OM-01（日時（日本時間）・重要度・要求の識別子・要求の種類・要求先（検索条件を含めない）・
応答結果・利用者（ログイン時のみ）・処理時間）、NFR-OM-18（要求ごとの識別子で関連付け）、
NFR-SC-06（パスワード・ログイン状態を示す情報・メールアドレス・氏名・住所・電話番号をログに出さない）。
"""
import json
import logging
import re

import pytest
from django.test import Client

from common import jsonlog
from common.middleware import log_unhandled_exception, resolve_request_id
from common.tests.unit._helpers import BASE_TIME, PASSWORD, bearer, make_user

UUID4 = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")


# trace: NFR-OM-01, ADDR-010
class _Capture(logging.Handler):
    """MiniCommerce のロガーへ本番と同じフォーマッタで出力された行を集める。"""

    def __init__(self):
        super().__init__(level=logging.DEBUG)
        self.setFormatter(jsonlog.JsonLinesFormatter())
        self.lines = []

    def emit(self, record):
        self.lines.append(self.format(record))

    def events(self, log_type=None):
        rows = [json.loads(line) for line in self.lines]
        return [row for row in rows if log_type is None or row.get("log_type") == log_type]


# trace: NFR-OM-01, ADDR-010
@pytest.fixture
def captured():
    handler = _Capture()
    logger = logging.getLogger(jsonlog.LOGGER_NAME)
    previous = logger.level
    logger.setLevel(logging.DEBUG)
    logger.addHandler(handler)
    yield handler
    logger.removeHandler(handler)
    logger.setLevel(previous)


# trace: NFR-OM-18, ADDR-010
@pytest.mark.parametrize("value", ["abc-123", "A.b_c-9", "x" * 64])
def test_valid_request_id_is_kept(value):
    assert resolve_request_id(value) == value


# trace: NFR-OM-18, ADDR-010
@pytest.mark.parametrize("value", [None, "", "x" * 65, "abc def", "abc\n", "ｘ", "a;b", 123])
def test_invalid_request_id_is_replaced_with_uuid4(value):
    assert UUID4.fullmatch(resolve_request_id(value))


# trace: NFR-OM-01, NFR-OM-18, NFR-SC-06, ADDR-010
@pytest.mark.django_db
def test_request_logs_share_request_id_and_exclude_query_string(client, captured):
    response = client.get("/api/products?keyword=hanako%40example.com", HTTP_X_REQUEST_ID="req-0001")
    assert response.status_code == 200
    assert response["X-Request-ID"] == "req-0001"
    rows = captured.events()
    assert rows, "ログが出力されていない"
    assert {row["request_id"] for row in rows} == {"req-0001"}
    access = captured.events("access")
    assert len(access) == 1
    assert access[0]["method"] == "GET"
    assert access[0]["path"] == "/api/products"
    assert access[0]["status"] == 200
    assert isinstance(access[0]["duration_ms"], int)
    assert access[0]["timestamp"].endswith("+09:00")
    assert access[0]["level"] == "INFO"
    application = captured.events("application")
    assert [row["phase"] for row in application] == ["start", "end"]
    assert application[0]["action"] == "catalog.products"
    assert application[1]["result"] == "success"
    assert "hanako" not in "\n".join(captured.lines)


# trace: NFR-OM-18, ADDR-010
@pytest.mark.django_db
def test_generated_request_id_is_returned_when_header_invalid(client, captured):
    response = client.get("/api/categories", HTTP_X_REQUEST_ID="bad id!")
    generated = response["X-Request-ID"]
    assert UUID4.fullmatch(generated)
    assert {row["request_id"] for row in captured.events()} == {generated}


# trace: NFR-OM-01, ADDR-010, ADDR-008
@pytest.mark.django_db
def test_business_error_end_log_has_error_code_and_warning_level(client, captured):
    client.get("/api/products?page=0")
    end = [row for row in captured.events("application") if row["phase"] == "end"]
    assert end[0]["result"] == "error"
    assert end[0]["error_code"] == "VALIDATION_ERROR"
    assert end[0]["level"] == "WARNING"


# trace: NFR-OM-01, ADDR-010, ADDR-008
@pytest.mark.django_db
def test_undispatched_not_found_still_logs_process_end(client, captured):
    client.get("/api/not-defined")
    end = [row for row in captured.events("application") if row["phase"] == "end"]
    assert end == [dict(end[0], action="http.request", error_code="NOT_FOUND", result="error")]


# trace: NFR-OM-01, ADDR-010
@pytest.mark.django_db
def test_static_file_has_access_log_but_no_process_log(client, captured):
    response = client.get("/static/web/css/site.css")
    assert response.status_code == 200
    assert captured.events("application") == []
    assert captured.events("access")[0]["path"] == "/static/web/css/site.css"


# trace: NFR-OM-01, NFR-SC-06, ADDR-010
@pytest.mark.django_db
def test_logged_in_request_logs_user_id_only(client, captured, test_support):
    user = make_user("logcheck@example.com", name="秘密 氏名")
    header, token = bearer(user)
    test_support.set_now(BASE_TIME)
    response = client.get("/api/auth/me", HTTP_AUTHORIZATION=header)
    assert response.status_code == 200
    access = captured.events("access")[0]
    assert access["user_id"] == user.pk
    text = "\n".join(captured.lines)
    for secret in ("logcheck@example.com", "秘密 氏名", token):
        assert secret not in text


# trace: NFR-SC-06, ADDR-010
@pytest.mark.django_db
def test_login_request_does_not_log_email_or_password(client, captured):
    make_user("loginlog@example.com")
    client.post("/api/auth/login", data=json.dumps({"email": "loginlog@example.com", "password": PASSWORD}),
                content_type="application/json")
    text = "\n".join(captured.lines)
    assert "loginlog@example.com" not in text
    assert PASSWORD not in text
    assert '"token"' not in text


# trace: NFR-OM-01, NFR-SC-10, NFR-SC-06, ADDR-010
@pytest.mark.django_db
def test_screen_view_exception_logs_log02_once_without_message(monkeypatch, captured):
    from catalog import services

    def broken():
        raise RuntimeError("secret-session-key")

    monkeypatch.setattr(services, "list_categories", broken)
    response = Client(raise_request_exception=False).get("/?keyword=secret-query")
    assert response.status_code == 500
    content = response.content.decode("utf-8")
    assert "システムエラーが発生しました" in content
    assert "secret-session-key" not in content and "Traceback" not in content
    errors = captured.events("error")
    assert len(errors) == 1
    assert errors[0]["exception_type"] == "RuntimeError"
    assert errors[0]["action"] == "web.product_list"
    text = "\n".join(captured.lines)
    assert "secret-session-key" not in text and "secret-query" not in text


# trace: NFR-OM-01, ADDR-010
def test_log_unhandled_exception_is_not_duplicated(captured):
    class _Request:
        mc_action = "x"

    request = _Request()
    try:
        raise ValueError("boom")
    except ValueError:
        log_unhandled_exception(None, request=request)
        log_unhandled_exception(None, request=request)
    assert len(captured.events("error")) == 1


# trace: NFR-OM-01, ADDR-010
def test_log_unhandled_exception_without_active_exception_does_nothing(captured):
    log_unhandled_exception(None, request=None)
    assert captured.events("error") == []


# trace: NFR-SC-06, ADDR-010
def test_library_log_records_only_origin(captured):
    logger = logging.getLogger(jsonlog.LOGGER_NAME + ".lib")
    logger.warning("password=%s", "Passw0rd123")
    row = captured.events()[0]
    assert row["event"] == "library_log"
    assert "Passw0rd123" not in captured.lines[0]


# trace: NFR-OM-11, NFR-SC-06, ADDR-010
def test_job_log_lists_violations_without_values(captured):
    jsonlog.job(job_name="initial_data_load", result="failure", counts={"users": 0},
                violations=[{"dataset": "users", "row": 2, "field": "email", "reason": "r"},
                            {"dataset": "users", "row": None, "field": None, "reason": "r2"}])
    row = captured.events("job")[0]
    assert row["result"] == "failure"
    assert row["level"] == "WARNING"
    assert row["violations"][0] == {"dataset": "users", "row": 2, "field": "email", "reason": "r"}
    assert row["violations"][1]["row"] is None


# trace: NFR-OM-11, NFR-OM-01, ADDR-010
def test_payment_log_fields(captured):
    jsonlog.payment(phase="response", order_number="PO-00000001", amount=1100, currency="JPY", result="error",
                    duration_ms=12.7)
    row = captured.events("payment")[0]
    assert row == dict(row, order_number="PO-00000001", amount=1100, currency="JPY", result="error", duration_ms=12)
    assert row["level"] == "WARNING"


# trace: NFR-OM-01, ADDR-010
def test_error_log_without_exception_has_kind_only(captured):
    jsonlog.error(error_kind=jsonlog.ERROR_KIND_PAYMENT, action="orders.pay")
    row = captured.events("error")[0]
    assert row["error_kind"] == "payment_service_error"
    assert "exception_type" not in row
