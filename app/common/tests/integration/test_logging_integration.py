# trace: NFR-SC-06, NFR-OM-01, NFR-OM-11, NFR-OM-18, NFR-SC-22, NFR-SC-23, FR-001, FR-002, FR-003, FR-030, FR-031, FR-041, FR-043, FR-060, AC-UC-001-016, AC-UC-002-008, AC-UC-006-023, ADDR-010, ADDR-005, ADDR-011
"""ログ・監査ログ・注文状態履歴の結合試験（画面・Web API・管理コマンド → 共通ミドルウェア・各 services → JSON Lines・DB）。

期待値は NFR-SC-06・NFR-OM-01・NFR-OM-11（LOG-01〜LOG-07）・NFR-OM-18・NFR-SC-22・NFR-SC-23 と ADDR-010 から導出する。
ログは本番と同じフォーマッタ（common.jsonlog.JsonLinesFormatter）の出力行を捕捉して検査する。
"""
import json
import re
import uuid
from datetime import timedelta

import pytest

from audit.models import AuditLog
from common.tests.integration import _helpers as h
from orders.models import Order, OrderStatusHistory

pytestmark = pytest.mark.django_db

SECRET_PASSWORD = "Zq9-LogSecret-77"
SECRET_EMAIL = "Log.Secret.Person@example.com"
SECRET_NAME = "記録禁止 太郎"
SECRET_ADDRESS = {"recipient_name": "受取禁止 花子", "postal_code": "987-6543", "prefecture": "27",
                  "address1": "非公開市秘匿町9-8-7", "address2": "秘匿ハイツ909", "phone_number": "080-9876-5432"}
ISO_JST = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?\+09:00")


# trace: NFR-SC-06, ADDR-010
@pytest.fixture
def seeded(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    ok, _, err = h.load(tmp_path)
    assert ok, err
    return test_support


# trace: NFR-SC-06, FR-001, FR-002, FR-003, FR-030, FR-031, FR-041, FR-043, FR-060
def _exercise_all_functions(tmp_path, support):
    """全機能を1回以上実行し、使った秘匿値（パスワード・ログイン状態の値・個人情報）を返す。"""
    secrets = [SECRET_PASSWORD, SECRET_EMAIL, SECRET_EMAIL.lower(), SECRET_NAME, *SECRET_ADDRESS.values(),
               "9876543", "08098765432"]
    visitor = h.api()
    visitor.post("/api/auth/register", {"email": SECRET_EMAIL, "password": SECRET_PASSWORD,
                                        "password_confirmation": SECRET_PASSWORD, "name": SECRET_NAME}, format="json")
    visitor.post("/api/auth/login", {"email": SECRET_EMAIL, "password": "Wrong-" + SECRET_PASSWORD}, format="json")
    buyer = h.api(SECRET_EMAIL, SECRET_PASSWORD)
    secrets.append(buyer.token)
    visitor.get("/api/categories")
    visitor.get("/api/products", {"keyword": SECRET_NAME[:4]})
    buyer.get(f"/api/products/{h.product_id('MUG-001')}")
    h.add_item(buyer, "MUG-001-WH", 3)
    item = buyer.get("/api/cart").json()["items"][0]["cart_item_id"]
    buyer.patch(f"/api/cart/items/{item}", {"quantity": 2}, format="json")
    buyer.post("/api/cart/coupon", {"coupon_code": "SPRING10"}, format="json")
    buyer.delete("/api/cart/coupon")
    h.add_item(buyer, "MUG-001-BL", 11)
    h.add_item(buyer, "GLS-003-S", 1)
    buyer.delete(f"/api/cart/items/{buyer.get('/api/cart').json()['items'][-1]['cart_item_id']}")
    order = h.place_order(buyer, **SECRET_ADDRESS).json()
    h.pay(buyer, order["order_id"], "decline")
    h.pay(buyer, order["order_id"])
    buyer.get("/api/orders")
    buyer.get(f"/api/orders/{order['order_id']}")
    second = h.buy(buyer, ("MUG-001-BL", 1), **SECRET_ADDRESS)
    buyer.post(f"/api/orders/{second['order_id']}/cancel")
    screen = h.screen(SECRET_EMAIL, SECRET_PASSWORD)
    secrets.append(screen.cookies["sessionid"].value)
    screen.get("/cart")
    screen.get(f"/orders/{order['order_id']}")
    screen.post("/logout", {"return_to": "/"})
    admin = h.api(h.ADMIN_X)
    secrets += [admin.token, h.PASSWORDS[h.ADMIN_X], h.ADMIN_X]
    admin.get("/api/admin/skus", {"product_name": "マグ"})
    admin.get("/api/admin/orders", {"email": SECRET_EMAIL.lower()})
    admin.get(f"/api/admin/orders/{order['order_id']}")
    admin.post(f"/api/admin/orders/{order['order_id']}/ship", {"tracking_number": "LOG-TRK-1"}, format="json")
    admin.post(f"/api/admin/orders/{order['order_id']}/deliver")
    third = h.buy(buyer, ("MUG-001-BL", 1), **SECRET_ADDRESS)
    admin.post(f"/api/admin/orders/{third['order_id']}/cancel")
    admin_screen = h.screen(h.ADMIN_X)
    admin_screen.get("/admin/orders", {"email": SECRET_EMAIL})
    support.set_payment_fault("connection_error")
    fourth = h.buy(buyer, ("MUG-001-BL", 1), **SECRET_ADDRESS)
    h.pay(buyer, fourth["order_id"])
    support.clear_payment_fault()
    support.enable_failure_point("order_place.after_order_insert")
    h.add_item(buyer, "MUG-001-BL", 1)
    h.place_order(buyer, **SECRET_ADDRESS)
    support.disable_failure_point("order_place.after_order_insert")
    buyer.post("/api/auth/logout")
    loader_data = {"users": [{"email": "loader.secret@example.com", "password": "Loader-Secret-1",
                              "name": "投入 秘匿", "role": "buyer"}],
                   "suppliers": [{"code": "SUP-LOG", "name": "ログ確認用仕入先"}],
                   "categories": [], "products": [], "skus": [], "coupons": []}
    ok, out, err = h.load(tmp_path, loader_data, name="log-load.json")
    bad = h.definition()
    bad["users"][0]["password"] = "Leak-Check-Pw9"
    _, bad_out, bad_err = h.load(tmp_path, bad, name="log-bad.json")
    secrets += ["loader.secret@example.com", "Loader-Secret-1", "投入 秘匿", "Leak-Check-Pw9"]
    return secrets, [out, err, bad_out, bad_err], order


# trace: NFR-SC-06, AC-UC-001-016, AC-UC-002-008, AC-UC-006-023, ADDR-010
def test_no_log_or_operator_output_contains_passwords_tokens_or_personal_data(seeded, tmp_path):
    with h.captured_logs() as lines:
        secrets, outputs, _ = _exercise_all_functions(tmp_path, seeded)
    assert len(lines) > 100
    corpus = "\n".join(lines + outputs + [row or "" for row in AuditLog.objects.values_list("detail", flat=True)])
    prefecture = SECRET_ADDRESS["prefecture"]
    found = [secret for secret in secrets if secret and secret != prefecture and secret in corpus]
    assert found == []
    events = [json.loads(line) for line in lines]
    for event in events:
        if event.get("log_type") == "access":
            assert "?" not in event["path"]
        assert all(value != prefecture for value in event.values() if isinstance(value, str))
    for forbidden in ("password", "token", "email", "name", "recipient_name", "postal_code", "prefecture",
                      "address1", "address2", "phone_number", "Authorization", "Cookie", "sessionid"):
        assert all(forbidden not in event for event in events), forbidden


# trace: NFR-OM-01, ADDR-010
def test_every_log_line_is_json_and_every_access_log_has_required_fields(seeded, tmp_path):
    with h.captured_logs() as lines:
        _exercise_all_functions(tmp_path, seeded)
        buyer = h.api(h.BUYER_A)
        buyer.get("/api/cart")
        h.api().get("/api/products", {"keyword": "マグ"})
    events = [json.loads(line) for line in lines]
    access = [event for event in events if event.get("log_type") == "access"]
    assert access
    per_request = {}
    for event in access:
        per_request[event["request_id"]] = per_request.get(event["request_id"], 0) + 1
    assert all(count == 1 for count in per_request.values())
    requested = {event["request_id"] for event in events if event.get("request_id") and event["log_type"] != "job"}
    assert requested == set(per_request)
    for event in events:
        assert ISO_JST.fullmatch(event["timestamp"]) and event["level"] in ("INFO", "WARNING", "ERROR")
        assert "log_type" in event
    for event in access:
        assert {"timestamp", "level", "request_id", "method", "path", "status", "duration_ms"} <= set(event)
        assert event["request_id"] and isinstance(event["duration_ms"], int) and isinstance(event["status"], int)
    cart = [event for event in access if event["path"] == "/api/cart"][-1]
    assert cart["user_id"] == h.user_id(h.BUYER_A)
    products = [event for event in access if event["path"] == "/api/products"][-1]
    assert "user_id" not in products or products["user_id"] is None


# trace: NFR-OM-11, NFR-SC-22, ADDR-010, ADDR-005, ADDR-011
def test_all_log_types_log01_to_log07_are_produced_with_defined_contents(seeded, tmp_path):
    with h.captured_logs() as lines:
        _, _, order = _exercise_all_functions(tmp_path, seeded)
    events = [json.loads(line) for line in lines]
    by_type = {}
    for event in events:
        by_type.setdefault(event["log_type"], []).append(event)
    application = by_type["application"]
    assert {"start", "end"} <= {event.get("phase") for event in application}
    assert any(event.get("error_code") == "QUANTITY_LIMIT_EXCEEDED" for event in application)
    assert any(event.get("error_code") == "AUTHENTICATION_REQUIRED" or event.get("error_code") ==
               "INVALID_CREDENTIALS" for event in application)
    errors = by_type["error"]
    kinds = {event["error_kind"] for event in errors}
    assert {"system_error", "payment_service_error"} <= kinds
    system = next(event for event in errors if event["error_kind"] == "system_error")
    assert system["exception_type"] and system["module"] and system["function"] and isinstance(system["line"], int)
    assert set(system) <= {"timestamp", "level", "request_id", "log_type", "error_kind", "exception_type", "module",
                           "function", "line", "user_id", "action"}
    assert by_type["access"]
    jobs = by_type["job"]
    assert {event["result"] for event in jobs} == {"success", "failure"}
    failure = next(event for event in jobs if event["result"] == "failure")
    assert failure["violations"] and set(failure["violations"][0]) == {"dataset", "row", "field", "reason"}
    payments = [event for event in by_type["payment"] if event["order_number"] == order["order_number"]]
    sent = [event for event in payments if "result" not in event]
    received = [event for event in payments if "result" in event]
    assert len(sent) == len(received) == 2
    assert [event["result"] for event in received] == ["declined", "approved"]
    approved = next(event for event in payments if event.get("result") == "approved")
    assert re.fullmatch(r"MOCK-[A-Za-z0-9]{16}", approved["transaction_reference"])
    assert approved["currency"] == "JPY" and approved["amount"] == order["total_amount"]
    assert any("duration_ms" in event for event in payments)
    assert any(event.get("result") == "error" for event in by_type["payment"])
    audit = list(AuditLog.objects.values_list("event_type", "result"))
    assert {("login_success", "success"), ("login_failure", "failure"), ("logout", "success"),
            ("initial_data_load", "success"), ("initial_data_load", "failure")} <= set(audit)
    history = list(OrderStatusHistory.objects.filter(order_id=order["order_id"]).order_by("pk").values_list(
        "from_status", "to_status", "actor_role"))
    assert history == [(None, "created", "buyer"), ("created", "paid", "buyer"), ("paid", "shipped", "admin"),
                       ("shipped", "delivered", "admin")]


# trace: NFR-OM-18, ADDR-010, ADDR-005
def test_payment_request_logs_are_traceable_by_request_identifier(seeded):
    buyer = h.api(h.BUYER_A)
    order = h.buy(buyer, ("MUG-001-WH", 2))
    with h.captured_logs() as lines:
        response = buyer.post(f"/api/orders/{order['order_id']}/payment", {"mock_instruction": "approve"},
                              format="json", HTTP_X_REQUEST_ID="it-pay-0001")
        invalid = buyer.get("/api/orders", HTTP_X_REQUEST_ID="bad id\r\ninjected")
    assert response.status_code == 200 and response["X-Request-ID"] == "it-pay-0001"
    events = [json.loads(line) for line in lines]
    traced = [event for event in events if event.get("request_id") == "it-pay-0001"]
    types = {event["log_type"] for event in traced}
    assert {"access", "application", "payment"} <= types
    payment_lines = [event for event in traced if event["log_type"] == "payment"]
    assert len([event for event in payment_lines if "result" not in event]) == 1
    assert [event["result"] for event in payment_lines if "result" in event] == ["approved"]
    assert all(event["order_number"] == order["order_number"] for event in traced if event["log_type"] == "payment")
    others = [event for event in events if event.get("request_id") != "it-pay-0001"]
    assert all(event.get("log_type") != "payment" for event in others)
    generated = invalid["X-Request-ID"]
    assert str(uuid.UUID(generated)) == generated
    assert any(event.get("request_id") == generated and event["log_type"] == "access" for event in events)
    assert not any("injected" in line for line in lines)


# trace: NFR-SC-22, ADDR-010
def test_audit_log_and_status_history_record_each_operation_once_with_defined_fields(seeded):
    before = AuditLog.objects.count()
    seeded.set_now(h.BASE_TIME + timedelta(minutes=1))
    admin = h.api(h.ADMIN_X)
    h.api().post("/api/auth/login", {"email": h.ADMIN_X, "password": "nope-1234"}, format="json")
    h.api().post("/api/auth/login", {"email": "ghost@example.com", "password": "nope-1234"}, format="json")
    admin.post("/api/auth/logout")
    screen = h.screen(h.ADMIN_X)
    screen.post("/logout", {"return_to": "/"})
    rows = list(AuditLog.objects.order_by("pk")[before:].values("event_type", "user_id", "result", "occurred_at",
                                                                 "detail"))
    admin_id = h.user_id(h.ADMIN_X)
    assert [(row["event_type"], row["user_id"], row["result"]) for row in rows] == [
        ("login_success", admin_id, "success"), ("login_failure", admin_id, "failure"),
        ("login_failure", None, "failure"), ("logout", admin_id, "success"), ("login_success", admin_id, "success"),
        ("logout", admin_id, "success")]
    assert all(row["occurred_at"] == h.BASE_TIME + timedelta(minutes=1) for row in rows)
    assert all(h.ADMIN_X not in (row["detail"] or "") and "nope-1234" not in (row["detail"] or "") for row in rows)
    buyer, admin = h.api(h.BUYER_A), h.api(h.ADMIN_X)
    order = h.buy(buyer, ("MUG-001-WH", 1))
    h.pay(buyer, order["order_id"])
    admin.post(f"/api/admin/orders/{order['order_id']}/ship", {}, format="json")
    admin.post(f"/api/admin/orders/{order['order_id']}/deliver")
    other = h.buy(buyer, ("MUG-001-WH", 1))
    buyer.post(f"/api/orders/{other['order_id']}/cancel")
    entries = list(OrderStatusHistory.objects.filter(order_id=order["order_id"]).order_by("pk").values(
        "from_status", "to_status", "actor_role", "actor_user_id", "changed_at"))
    assert [(row["from_status"], row["to_status"], row["actor_role"], row["actor_user_id"]) for row in entries] == [
        (None, "created", "buyer", h.user_id(h.BUYER_A)), ("created", "paid", "buyer", h.user_id(h.BUYER_A)),
        ("paid", "shipped", "admin", admin_id), ("shipped", "delivered", "admin", admin_id)]
    assert OrderStatusHistory.objects.filter(order_id=other["order_id"]).count() == 2
    assert Order.objects.get(pk=order["order_id"]).status == "delivered"


# trace: NFR-SC-23, ADDR-010, ADDR-011
def test_audit_logs_and_status_history_are_append_only_through_all_operations(seeded, tmp_path, settings):
    settings.INITIAL_DATA_RESET_ALLOWED = True
    buyer, admin = h.api(h.BUYER_A), h.api(h.ADMIN_X)
    order = h.buy(buyer, ("MUG-001-WH", 1))
    h.pay(buyer, order["order_id"])
    audit_rows = list(AuditLog.objects.order_by("pk").values_list("pk", "event_type", "user_id", "result",
                                                                    "occurred_at", "detail"))
    history_rows = list(OrderStatusHistory.objects.order_by("pk").values_list("pk", "from_status", "to_status",
                                                                              "changed_at", "actor_user_id"))
    admin.post(f"/api/admin/orders/{order['order_id']}/cancel")
    buyer.post("/api/auth/logout")
    h.api().post("/api/auth/login", {"email": h.BUYER_A, "password": "Wrong-0000"}, format="json")
    assert not h.load(tmp_path, name="duplicate.json")[0]
    current_audit = list(AuditLog.objects.order_by("pk").values_list("pk", "event_type", "user_id", "result",
                                                                       "occurred_at", "detail"))
    assert current_audit[:len(audit_rows)] == audit_rows and len(current_audit) == len(audit_rows) + 3
    current_history = list(OrderStatusHistory.objects.order_by("pk").values_list("pk", "from_status", "to_status",
                                                                                 "changed_at", "actor_user_id"))
    assert current_history[:len(history_rows)] == history_rows and len(current_history) == len(history_rows) + 1
    record = AuditLog.objects.first()
    with pytest.raises(Exception):
        record.result = "failure"
        record.save()
    with pytest.raises(Exception):
        record.delete()
    assert AuditLog.objects.filter(pk=record.pk, result=audit_rows[0][3]).exists()
    ok, _, err = h.load(tmp_path, reset=True, name="reset.json")
    assert ok, err
    assert OrderStatusHistory.objects.count() == 0
    assert list(AuditLog.objects.order_by("pk").values_list("pk", "event_type", "user_id", "result", "occurred_at",
                                                             "detail"))[:len(current_audit)] == current_audit
