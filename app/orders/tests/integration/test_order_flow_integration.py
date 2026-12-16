# trace: FR-002, FR-011, FR-012, FR-021, FR-024, FR-026, FR-030, FR-031, FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, AC-UC-006-001, AC-UC-006-005, AC-UC-006-006, AC-UC-006-008, AC-UC-006-009, AC-UC-006-010, AC-UC-006-011, AC-UC-006-013, AC-UC-006-014, AC-UC-006-016, AC-UC-006-017, AC-UC-006-018, AC-UC-006-022, AC-UC-006-032, AC-UC-007-001, AC-UC-007-003, AC-UC-007-004, AC-UC-007-005, AC-UC-007-006, AC-UC-007-008, AC-UC-007-009, AC-UC-007-010, AC-UC-007-014, AC-UC-007-015, AC-UC-008-001, AC-UC-008-002, AC-UC-008-003, AC-UC-008-004, AC-UC-008-005, AC-UC-008-006, AC-UC-008-010, AC-UC-009-001, AC-UC-009-002, AC-UC-009-005, AC-UC-009-006, AC-UC-009-008, AC-UC-010-008, AC-UC-011-002, AC-UC-011-003, AC-UC-011-004, AC-UC-011-005, AC-UC-011-006, AC-UC-011-009, AC-UC-011-010, AC-UC-011-011, AC-UC-011-012, AC-UC-011-013, AC-UC-011-014, AC-UC-011-015, AC-UC-011-016, AC-UC-011-017, AC-UC-012-001, AC-UC-012-002, AC-UC-012-003, AC-UC-012-004, AC-UC-012-005, AC-UC-012-006, ADDR-002, ADDR-003, ADDR-004, ADDR-005, ADDR-006, ADDR-008, ADDR-009, ADDR-012
"""注文・支払・照会・キャンセル・管理者の注文処理の結合試験（Web API／画面 → orders・cart・pricing・payments → DB）。

期待値は FR-030〜FR-034・FR-040〜FR-045 と UC-006〜UC-012 の AC（金額は要件の例・式で手計算）、
ADDR-003/004/005/008/009/012 から導出する。決済サービスは本システム内の模擬機能で、障害状態は試験支援（ADDR-006）で与える。
"""
import re
from datetime import datetime, timedelta

import pytest
from django.test import Client

from cart.models import Cart
from common.clock import JST
from common.testsupport import (FAILURE_POINT_ORDER_AFTER_ORDER, FAILURE_POINT_ORDER_AFTER_STOCK,
                                INVALID_MISSING_REFERENCE, INVALID_UNKNOWN_RESULT)
from common.tests.integration import _helpers as h
from orders.models import Order, OrderItem, OrderStatusHistory, PaymentRecord, ShippingAddress

pytestmark = pytest.mark.django_db

EXTRA_PRODUCTS = [{"code": "CLO-002", "name": "綿ふきん", "description": "", "category_codes": ["kitchen"],
                   "registered_at": "2027-03-09T10:00:00+09:00"}]
EXTRA_SKUS = [{"sku": "CLO-002-WH", "product_code": "CLO-002", "supplier_code": "SUP-IT1", "spec_name": "ホワイト",
               "price": 400, "stock_quantity": 5}]
STORED_ADDRESS = {"recipient_name": "青葉 太郎", "postal_code": "1000001", "prefecture": "13",
                  "address1": "テスト区青葉町1-2-3", "address2": "青葉ハイツ101", "phone_number": "0312345678"}
AMOUNT_KEYS = ("subtotal", "discount_amount", "discounted_subtotal", "shipping_fee", "tax_amount", "total_amount")


# trace: FR-030, ADDR-006
@pytest.fixture
def store(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    ok, _, err = h.load(tmp_path, h.definition(extra_products=EXTRA_PRODUCTS, extra_skus=EXTRA_SKUS))
    assert ok, err
    return test_support


# trace: FR-030
def _amounts(body):
    return tuple(body[key] for key in AMOUNT_KEYS)


# trace: FR-030, FR-031
def _created_order(client, *lines):
    return h.buy(client, *(lines or [("MUG-001-WH", 2)]))


# trace: FR-030, FR-026, AC-UC-006-001, AC-UC-006-006, ADDR-008, ADDR-012
def test_place_order_allocates_stock_records_order_and_starts_new_cart(store):
    client = h.api(h.BUYER_A)
    h.add_item(client, "MUG-001-BL", 2)
    h.add_item(client, "CLO-002-WH", 3)
    cart_id = Cart.objects.get(user_id=h.user_id(h.BUYER_A), status="active").pk
    response = h.place_order(client, recipient_name="  青葉 太郎  ")
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "created" and re.fullmatch(r"PO-\d{8}", body["order_number"])
    assert body["ordered_at"] == "2027-04-10T10:00:00+09:00"
    assert [body[key] for key in ("paid_at", "shipped_at", "delivered_at", "cancelled_at", "tracking_number")] == [
        None] * 5
    assert body["can_pay"] is True and body["can_cancel"] is True and body["coupon"] is None
    assert [(row["sku"], row["product_name"], row["spec_name"], row["unit_price"], row["quantity"],
             row["line_amount"]) for row in body["items"]] == [
        ("MUG-001-BL", "ステンレスマグ", "ブルー", 1500, 2, 3000), ("CLO-002-WH", "綿ふきん", "ホワイト", 400, 3, 1200)]
    assert _amounts(body) == (4200, 0, 4200, 500, 470, 5170)
    assert body["shipping_address"] == STORED_ADDRESS
    assert [(row["from_status"], row["to_status"], row["actor_role"]) for row in body["status_history"]] == [
        (None, "created", "buyer")]
    assert "payments" not in body and "buyer" not in body
    assert (h.sku("MUG-001-BL").stock_quantity, h.sku("CLO-002-WH").stock_quantity) == (18, 2)
    used = Cart.objects.get(pk=cart_id)
    assert used.status == "ordered" and used.ordered_at == h.BASE_TIME
    assert ShippingAddress.objects.get(order_id=body["order_id"]).postal_code == "1000001"
    fresh = client.get("/api/cart").json()
    assert fresh["items"] == [] and fresh["coupon"] is None and fresh["total_amount"] == 0
    assert Cart.objects.get(user_id=h.user_id(h.BUYER_A), status="active").pk != cart_id
    target = h.sku("MUG-001-BL")
    target.price = 9999
    target.save()
    detail = client.get(f"/api/orders/{body['order_id']}").json()
    assert detail["items"][0]["unit_price"] == 1500 and detail["total_amount"] == 5170


# trace: FR-030, AC-UC-006-008, AC-UC-006-009, AC-UC-006-010, AC-UC-006-011, AC-UC-006-013, ADDR-008
def test_place_order_validates_all_shipping_fields_before_cart_state(store):
    client = h.api(h.BUYER_A)
    empty_invalid = h.place_order(client, postal_code="12-34567")
    assert empty_invalid.status_code == 400 and h.error_code(empty_invalid) == "VALIDATION_ERROR"
    empty = h.place_order(client)
    assert empty.status_code == 409 and h.error_code(empty) == "CART_EMPTY"
    h.add_item(client, "MUG-001-BL", 1)
    payload = {"recipient_name": "   ", "address1": "", "prefecture": "13", "address2": "試験ビル101",
               "phone_number": "0312345678"}
    several = client.post("/api/orders", payload, format="json")
    assert several.status_code == 400
    assert {item["field"] for item in several.json()["error"]["details"]} == {"recipient_name", "address1",
                                                                              "postal_code"}
    for field, value in (("postal_code", "123456"), ("postal_code", "12345678"), ("postal_code", "1234-567"),
                         ("postal_code", "123 4567"), ("postal_code", "〒1234567"), ("prefecture", "00"),
                         ("prefecture", "48"), ("phone_number", "031234567"), ("phone_number", "031234567890"),
                         ("recipient_name", "あ" * 51), ("address1", "あ" * 101), ("address2", "あ" * 101)):
        response = h.place_order(client, **{field: value})
        assert response.status_code == 400, (field, value)
        assert {item["field"] for item in response.json()["error"]["details"]} == {field}
    boundary = h.place_order(client, recipient_name="あ" * 50, address1="い" * 100, address2="う" * 100,
                             prefecture="47", phone_number="09012345678", postal_code="1234567")
    assert boundary.status_code == 201
    assert Order.objects.count() == 1 and h.sku("MUG-001-BL").stock_quantity == 19


# trace: FR-030, AC-UC-006-014, AC-UC-006-016, AC-UC-006-017, AC-UC-006-018, AC-UC-006-032, ADDR-003, ADDR-006
def test_place_order_rechecks_availability_coupon_and_stock_and_changes_nothing_on_failure(store):
    client = h.api(h.BUYER_A)
    h.add_item(client, "MUG-001-BL", 2)
    h.add_item(client, "CLO-002-WH", 3)
    h.add_item(client, "PLATE-BLU-02", 1)
    for code, stock in (("MUG-001-BL", 1), ("CLO-002-WH", 2)):
        target = h.sku(code)
        target.stock_quantity = stock
        target.save()
    before = h.db_snapshot()
    shortage = h.place_order(client)
    assert shortage.status_code == 409 and h.error_code(shortage) == "INSUFFICIENT_STOCK"
    assert shortage.json()["error"]["context"]["items"] == [
        {"sku_id": h.sku("MUG-001-BL").pk, "sku": "MUG-001-BL", "requested_quantity": 2, "stock_quantity": 1},
        {"sku_id": h.sku("CLO-002-WH").pk, "sku": "CLO-002-WH", "requested_quantity": 3, "stock_quantity": 2}]
    assert h.db_snapshot() == before
    client.post("/api/cart/coupon", {"coupon_code": "ENDSOON"}, format="json")
    product = h.sku("PLATE-BLU-02").product
    product.is_published = False
    product.save()
    store.set_now(h.BASE_TIME + timedelta(minutes=31))
    before = h.db_snapshot()
    unavailable = h.place_order(client)
    assert h.error_code(unavailable) == "PRODUCT_NOT_AVAILABLE"
    assert unavailable.json()["error"]["context"] == {"sku_ids": [h.sku("PLATE-BLU-02").pk]}
    product.is_published = True
    product.save()
    expired = h.place_order(client)
    assert h.error_code(expired) == "COUPON_EXPIRED"
    assert set(expired.json()["error"]["context"]) == {"valid_from", "valid_to"}
    assert h.db_snapshot() == before
    store.set_now(h.BASE_TIME)
    other = h.api(h.BUYER_B)
    h.add_item(other, "MUG-001-WH", 2)
    other.post("/api/cart/coupon", {"coupon_code": "MIN3000"}, format="json")
    target = h.sku("MUG-001-WH")
    target.price = 1499
    target.save()
    before = h.db_snapshot()
    minimum = h.place_order(other)
    assert h.error_code(minimum) == "MINIMUM_PURCHASE_NOT_MET"
    assert minimum.json()["error"]["context"] == {"min_purchase_amount": 3000, "subtotal": 2998}
    assert h.db_snapshot() == before and Order.objects.count() == 0


# trace: FR-030, AC-UC-006-022, ADDR-006, ADDR-003
@pytest.mark.parametrize("failure_point", [FAILURE_POINT_ORDER_AFTER_STOCK, FAILURE_POINT_ORDER_AFTER_ORDER])
def test_failure_during_order_placement_rolls_back_everything(store, failure_point):
    client = h.api(h.BUYER_A)
    h.add_item(client, "MUG-001-BL", 2)
    h.add_item(client, "CLO-002-WH", 3)
    store.enable_failure_point(failure_point)
    before = h.db_snapshot()
    response = h.place_order(client)
    assert response.status_code == 500 and h.error_code(response) == "INTERNAL_ERROR"
    assert h.internal_info(h.text(response)) == []
    assert h.db_snapshot() == before
    assert (Order.objects.count(), OrderItem.objects.count(), ShippingAddress.objects.count(),
            OrderStatusHistory.objects.count()) == (0, 0, 0, 0)
    assert len(client.get("/api/cart").json()["items"]) == 2
    store.disable_failure_point(failure_point)
    assert h.place_order(client).status_code == 201


# trace: FR-031, FR-033, AC-UC-007-001, AC-UC-007-003, AC-UC-007-004, AC-UC-007-005, ADDR-004, ADDR-005
def test_payment_approve_decline_and_retry_update_order_and_payment_records(store):
    client = h.api(h.BUYER_A)
    order = _created_order(client)
    assert _amounts(order)[-1] == 5500
    declined = h.pay(client, order["order_id"], "decline")
    assert declined.status_code == 409 and h.error_code(declined) == "PAYMENT_DECLINED"
    assert declined.json()["error"]["context"] == {}
    assert list(PaymentRecord.objects.filter(order_id=order["order_id"]).values_list("result", "amount")) == [
        ("declined", 5500)]
    detail = client.get(f"/api/orders/{order['order_id']}").json()
    assert detail["status"] == "created" and detail["can_pay"] is True and detail["paid_at"] is None
    store.set_now(h.BASE_TIME + timedelta(minutes=5))
    approved = client.post(f"/api/orders/{order['order_id']}/payment", {}, format="json")
    assert approved.status_code == 200
    body = approved.json()
    assert body["status"] == "paid" and body["paid_at"] == "2027-04-10T10:05:00+09:00"
    assert body["can_pay"] is False and body["can_cancel"] is True and "payments" not in body
    assert [(row["from_status"], row["to_status"], row["actor_role"]) for row in body["status_history"]] == [
        (None, "created", "buyer"), ("created", "paid", "buyer")]
    records = list(PaymentRecord.objects.filter(order_id=order["order_id"]).order_by("pk"))
    assert [record.result for record in records] == ["declined", "approved"]
    assert re.fullmatch(r"MOCK-[A-Za-z0-9]{16}", records[1].transaction_reference)
    assert records[1].transaction_reference not in h.text(approved)
    assert h.sku("MUG-001-WH").stock_quantity == 28
    again = h.pay(client, order["order_id"])
    assert again.status_code == 409 and h.error_code(again) == "INVALID_ORDER_STATUS"
    assert again.json()["error"]["context"] == {"current_status": "paid"}
    assert PaymentRecord.objects.filter(order_id=order["order_id"]).count() == 2


# trace: FR-031, AC-UC-007-014, AC-UC-007-015, ADDR-004, ADDR-005, ADDR-006
def test_payment_service_delay_connection_and_invalid_responses_are_integration_errors(store):
    client = h.api(h.BUYER_A)
    slow = _created_order(client)
    quick = _created_order(client, ("MUG-001-WH", 1))
    store.set_payment_fault("delay", delay_seconds=11)
    timed_out = h.pay(client, slow["order_id"])
    assert timed_out.status_code == 502 and h.error_code(timed_out) == "PAYMENT_SERVICE_ERROR"
    store.set_payment_fault("delay", delay_seconds=9)
    assert h.pay(client, quick["order_id"]).status_code == 200
    store.set_payment_fault("connection_error")
    assert h.error_code(h.pay(client, slow["order_id"])) == "PAYMENT_SERVICE_ERROR"
    for variant in (INVALID_MISSING_REFERENCE, INVALID_UNKNOWN_RESULT):
        store.set_payment_fault("invalid_response", variant=variant)
        assert h.error_code(h.pay(client, slow["order_id"])) == "PAYMENT_SERVICE_ERROR"
    store.clear_payment_fault()
    slow_order = Order.objects.get(pk=slow["order_id"])
    assert slow_order.status == "created" and slow_order.paid_at is None
    assert list(PaymentRecord.objects.filter(order_id=slow["order_id"]).values_list("result", "amount")) == [
        ("error", 5500)] * 4
    assert OrderStatusHistory.objects.filter(order_id=slow["order_id"]).count() == 1
    assert list(PaymentRecord.objects.filter(order_id=quick["order_id"]).values_list("result", "amount")) == [
        ("approved", 3300)]
    requests = [request for request in store.payment_requests() if request.order_number == slow["order_number"]]
    assert len(requests) == 4
    assert client.get(f"/api/orders/{slow['order_id']}").json()["can_pay"] is True
    assert h.sku("MUG-001-WH").stock_quantity == 27


# trace: FR-031, AC-UC-007-006, AC-UC-007-008, AC-UC-007-009, AC-UC-007-010, ADDR-008
def test_payment_input_ownership_and_state_errors_follow_requirement_order(store):
    owner, other = h.api(h.BUYER_A), h.api(h.BUYER_B)
    order = _created_order(owner)
    foreign = h.pay(other, order["order_id"])
    assert foreign.status_code == 404 and h.error_code(foreign) == "NOT_FOUND"
    assert h.pay(owner, 999999).status_code == 404 and h.pay(owner, "abc").status_code == 404
    invalid = h.pay(owner, order["order_id"], "maybe")
    assert invalid.status_code == 400 and h.error_code(invalid) == "VALIDATION_ERROR"
    assert h.pay(other, order["order_id"], "maybe").status_code == 400
    assert h.pay(owner, order["order_id"]).status_code == 200
    assert h.pay(owner, order["order_id"], "maybe").status_code == 400
    assert PaymentRecord.objects.filter(order_id=order["order_id"]).count() == 1


# trace: FR-032, AC-UC-008-001, AC-UC-008-002, AC-UC-008-003, AC-UC-008-004, AC-UC-008-005, ADDR-012
def test_order_history_lists_own_orders_newest_first_with_paging(store):
    owner, other = h.api(h.BUYER_A), h.api(h.BUYER_B)
    assert owner.get("/api/orders").json() == {"results": [], "page": 1, "page_size": 20, "total_count": 0,
                                               "total_pages": 0}
    created = []
    for minute in range(20):
        store.set_now(h.BASE_TIME + timedelta(minutes=minute))
        created.append(_created_order(owner, ("MUG-001-WH", 1)))
    store.set_now(h.BASE_TIME + timedelta(minutes=19))
    created.append(_created_order(owner, ("MUG-001-BL", 2)))
    _created_order(other, ("PLATE-BLU-02", 1))
    first = owner.get("/api/orders").json()
    assert (first["total_count"], first["total_pages"], first["page_size"]) == (21, 2, 20)
    numbers = [row["order_number"] for row in first["results"]]
    assert numbers[:2] == [created[20]["order_number"], created[19]["order_number"]]
    assert numbers[-1] == created[1]["order_number"]
    assert first["results"][0] == {"order_id": created[20]["order_id"], "order_number": created[20]["order_number"],
                                   "ordered_at": "2027-04-10T10:19:00+09:00", "status": "created",
                                   "total_amount": 3850, "total_quantity": 2}
    second = owner.get("/api/orders", {"page": 2}).json()
    assert [row["order_number"] for row in second["results"]] == [created[0]["order_number"]]
    assert owner.get("/api/orders", {"page": 3}).json()["results"] == []
    for page in ("0", "abc", "-1"):
        assert h.error_code(owner.get("/api/orders", {"page": page})) == "VALIDATION_ERROR"
    assert other.get("/api/orders").json()["total_count"] == 1


# trace: FR-033, FR-043, AC-UC-008-006, AC-UC-008-010, ADDR-008
def test_buyer_order_detail_shows_coupon_amounts_address_and_dates_without_payment_records(store):
    client = h.api(h.BUYER_A)
    store.set_now(datetime(2027, 4, 3, 15, 30, tzinfo=JST))
    order = h.buy(client, ("PLATE-BLU-02", 3), coupon="SPRING10")
    store.set_now(datetime(2027, 4, 3, 15, 35, tzinfo=JST))
    assert h.pay(client, order["order_id"]).status_code == 200
    store.set_now(datetime(2027, 4, 4, 11, 0, tzinfo=JST))
    shipped = h.api(h.ADMIN_X).post(f"/api/admin/orders/{order['order_id']}/ship",
                                    {"tracking_number": "1234-5678-9012"}, format="json")
    assert shipped.status_code == 200
    detail = client.get(f"/api/orders/{order['order_id']}")
    assert detail.status_code == 200
    body = detail.json()
    assert (body["status"], body["ordered_at"], body["paid_at"], body["shipped_at"]) == (
        "shipped", "2027-04-03T15:30:00+09:00", "2027-04-03T15:35:00+09:00", "2027-04-04T11:00:00+09:00")
    assert body["delivered_at"] is None and body["cancelled_at"] is None
    assert body["tracking_number"] == "1234-5678-9012"
    assert [(row["sku"], row["product_name"], row["spec_name"], row["unit_price"], row["quantity"],
             row["line_amount"]) for row in body["items"]] == [("PLATE-BLU-02", "木製プレート", "ブルー／24cm", 1850,
                                                                  3, 5550)]
    assert body["coupon"] == {"code": "SPRING10", "discount_type": "percentage", "discount_value": 10}
    assert _amounts(body) == (5550, 555, 4995, 500, 549, 6044)
    assert body["shipping_address"] == STORED_ADDRESS
    assert "payments" not in body and "buyer" not in body
    assert all("actor_user_id" not in row for row in body["status_history"])
    page = h.text(h.screen(h.BUYER_A).get(f"/orders/{order['order_id']}"))
    for expected in ("SPRING10", "10%引き", "555円", "4,995円", "549円", "6,044円", "1234-5678-9012", "100-0001",
                     "東京都", "2027/04/03 15:30", "2027/04/04 11:00"):
        assert expected in page
    assert "決済記録" not in page and "MOCK-" not in page
    missing = h.api(h.BUYER_B).get(f"/api/orders/{order['order_id']}")
    assert missing.status_code == 404 and h.error_code(missing) == "NOT_FOUND"


# trace: FR-034, FR-040, AC-UC-009-001, AC-UC-009-002, AC-UC-009-005, AC-UC-009-006, AC-UC-009-008, AC-UC-010-008, ADDR-003
def test_buyer_cancel_returns_stock_once_keeps_payment_and_is_reflected_in_admin_sku_list(store):
    client, admin = h.api(h.BUYER_A), h.api(h.ADMIN_X)
    order = _created_order(client, ("MUG-001-WH", 2), ("PLATE-BLU-02", 3))
    stock = {row["sku"]: row["stock_quantity"] for row in admin.get("/api/admin/skus").json()["results"]}
    assert (stock["MUG-001-WH"], stock["PLATE-BLU-02"]) == (28, 9)
    store.set_now(h.BASE_TIME + timedelta(hours=1))
    cancelled = client.post(f"/api/orders/{order['order_id']}/cancel")
    assert cancelled.status_code == 200
    body = cancelled.json()
    assert body["status"] == "cancelled" and body["cancelled_at"] == "2027-04-10T11:00:00+09:00"
    assert body["can_cancel"] is False and body["can_pay"] is False
    assert body["status_history"][-1] == {"from_status": "created", "to_status": "cancelled",
                                          "changed_at": "2027-04-10T11:00:00+09:00", "actor_role": "buyer"}
    stock = {row["sku"]: row["stock_quantity"] for row in admin.get("/api/admin/skus").json()["results"]}
    assert (stock["MUG-001-WH"], stock["PLATE-BLU-02"]) == (30, 12)
    twice = client.post(f"/api/orders/{order['order_id']}/cancel")
    assert h.error_code(twice) == "INVALID_ORDER_STATUS" and twice.json()["error"]["context"] == {
        "current_status": "cancelled"}
    assert (h.sku("MUG-001-WH").stock_quantity, h.sku("PLATE-BLU-02").stock_quantity) == (30, 12)
    paid = _created_order(client)
    h.pay(client, paid["order_id"])
    assert client.post(f"/api/orders/{paid['order_id']}/cancel").status_code == 200
    assert list(PaymentRecord.objects.filter(order_id=paid["order_id"]).values_list("result", flat=True)) == [
        "approved"]
    shipped = _created_order(client)
    h.pay(client, shipped["order_id"])
    admin.post(f"/api/admin/orders/{shipped['order_id']}/ship", {}, format="json")
    before = h.sku("MUG-001-WH").stock_quantity
    refused = client.post(f"/api/orders/{shipped['order_id']}/cancel")
    assert h.error_code(refused) == "INVALID_ORDER_STATUS"
    assert refused.json()["error"]["context"] == {"current_status": "shipped"}
    assert h.sku("MUG-001-WH").stock_quantity == before
    assert h.api(h.BUYER_B).post(f"/api/orders/{shipped['order_id']}/cancel").status_code == 404


# trace: FR-041, AC-UC-011-002, AC-UC-011-003, AC-UC-011-004, AC-UC-011-005, AC-UC-011-006, ADDR-008
def test_admin_order_search_by_number_status_jst_date_range_and_email(store):
    owner, other, admin = h.api(h.BUYER_A), h.api(h.BUYER_B), h.api(h.ADMIN_X)
    moments = [datetime(2027, 3, 31, 23, 59, 59, tzinfo=JST), datetime(2027, 4, 1, 0, 0, 0, tzinfo=JST),
               datetime(2027, 4, 1, 23, 59, 59, tzinfo=JST), datetime(2027, 4, 2, 0, 0, 0, tzinfo=JST)]
    orders = []
    for index, moment in enumerate(moments):
        store.set_now(moment)
        orders.append(_created_order(owner if index % 2 == 0 else other, ("MUG-001-WH", 1)))
    store.set_now(datetime(2027, 4, 2, 9, 0, tzinfo=JST))
    h.pay(owner, orders[2]["order_id"])
    numbers = [order["order_number"] for order in orders]

    def search(**params):
        response = admin.get("/api/admin/orders", params)
        assert response.status_code == 200, response.content
        return [row["order_number"] for row in response.json()["results"]]

    assert search() == list(reversed(numbers))
    assert search(ordered_from="2027-04-01", ordered_to="2027-04-01") == [numbers[2], numbers[1]]
    assert search(ordered_from="2027-04-01") == [numbers[3], numbers[2], numbers[1]]
    assert search(ordered_to="2027-03-31") == [numbers[0]]
    assert search(order_number=numbers[1]) == [numbers[1]]
    assert search(status=["paid"]) == [numbers[2]]
    assert search(status=["paid", "created", "paid"]) == list(reversed(numbers))
    assert search(email="BUYER-B@EXAMPLE") == [numbers[3], numbers[1]]
    assert search(email="buyer-b", status="paid") == []
    row = admin.get("/api/admin/orders", {"order_number": numbers[0]}).json()["results"][0]
    assert (row["buyer_email"], row["buyer_name"], row["total_quantity"]) == (h.BUYER_A, "購入者 青葉", 1)
    reversed_range = admin.get("/api/admin/orders", {"ordered_from": "2027-04-02", "ordered_to": "2027-04-01"})
    assert reversed_range.status_code == 400
    assert [item["field"] for item in reversed_range.json()["error"]["details"]] == ["ordered_from"]
    invalid = admin.get("/api/admin/orders", {"order_number": "PO-123", "status": "lost", "ordered_to": "2027-02-30",
                                              "page": "0"})
    assert {item["field"] for item in invalid.json()["error"]["details"]} == {"order_number", "status", "ordered_to",
                                                                              "page"}


# trace: FR-042, FR-043, FR-044, AC-UC-011-009, AC-UC-011-010, AC-UC-011-012, AC-UC-011-013, AC-UC-011-014, AC-UC-011-015, AC-UC-011-016, AC-UC-011-017, ADDR-008
def test_admin_detail_ship_and_deliver_record_state_payments_and_tracking_rules(store):
    owner, admin = h.api(h.BUYER_A), h.api(h.ADMIN_X)
    order = _created_order(owner)
    h.pay(owner, order["order_id"], "decline")
    store.set_now(h.BASE_TIME + timedelta(minutes=1))
    h.pay(owner, order["order_id"])
    detail = admin.get(f"/api/admin/orders/{order['order_id']}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["buyer"] == {"user_id": h.user_id(h.BUYER_A), "email": h.BUYER_A, "name": "購入者 青葉"}
    assert [(row["result"], row["amount"]) for row in body["payments"]] == [("declined", 5500), ("approved", 5500)]
    assert body["payments"][0]["transaction_reference"] is None
    assert re.fullmatch(r"MOCK-[A-Za-z0-9]{16}", body["payments"][1]["transaction_reference"])
    assert [row["actor_user_id"] for row in body["status_history"]] == [h.user_id(h.BUYER_A)] * 2
    assert (body["can_ship"], body["can_deliver"], body["can_cancel"]) == (True, False, True)
    unpaid = _created_order(owner, ("MUG-001-WH", 1))
    assert h.error_code(admin.post(f"/api/admin/orders/{unpaid['order_id']}/ship",
                                   {"tracking_number": "A123456789-B123456789-C12345678"}, format="json")) == \
        "VALIDATION_ERROR"
    assert h.error_code(admin.post("/api/admin/orders/999999/ship", {"tracking_number": "ABC_123"},
                                   format="json")) == "VALIDATION_ERROR"
    for tracking in ("A123456789-B123456789-C12345678", "ABC_123", "伝票123"):
        refused = admin.post(f"/api/admin/orders/{order['order_id']}/ship", {"tracking_number": tracking},
                             format="json")
        assert refused.status_code == 400 and refused.json()["error"]["details"][0]["field"] == "tracking_number"
    not_paid = admin.post(f"/api/admin/orders/{unpaid['order_id']}/ship", {}, format="json")
    assert h.error_code(not_paid) == "INVALID_ORDER_STATUS"
    assert not_paid.json()["error"]["context"] == {"current_status": "created"}
    store.set_now(h.BASE_TIME + timedelta(days=1))
    admin, owner = h.api(h.ADMIN_X), h.api(h.BUYER_A)
    shipped = admin.post(f"/api/admin/orders/{order['order_id']}/ship",
                         {"tracking_number": "A123456789-B123456789-C1234567"}, format="json")
    assert shipped.status_code == 200
    assert (shipped.json()["status"], shipped.json()["tracking_number"], shipped.json()["shipped_at"]) == (
        "shipped", "A123456789-B123456789-C1234567", "2027-04-11T10:00:00+09:00")
    assert (shipped.json()["can_ship"], shipped.json()["can_deliver"], shipped.json()["can_cancel"]) == (
        False, True, False)
    assert shipped.json()["status_history"][-1]["actor_user_id"] == h.user_id(h.ADMIN_X)
    assert h.error_code(admin.post(f"/api/admin/orders/{unpaid['order_id']}/deliver")) == "INVALID_ORDER_STATUS"
    delivered = admin.post(f"/api/admin/orders/{order['order_id']}/deliver")
    assert delivered.status_code == 200 and delivered.json()["status"] == "delivered"
    assert delivered.json()["delivered_at"] == "2027-04-11T10:00:00+09:00"
    assert h.error_code(admin.post(f"/api/admin/orders/{order['order_id']}/deliver")) == "INVALID_ORDER_STATUS"
    h.pay(owner, unpaid["order_id"])
    no_tracking = admin.post(f"/api/admin/orders/{unpaid['order_id']}/ship", {"tracking_number": ""}, format="json")
    assert no_tracking.status_code == 200 and no_tracking.json()["tracking_number"] is None
    for target in (999999, "abc"):
        assert admin.get(f"/api/admin/orders/{target}").status_code == 404
        assert admin.post(f"/api/admin/orders/{target}/deliver").status_code == 404
    assert h.sku("MUG-001-WH").stock_quantity == 27


# trace: FR-045, AC-UC-012-001, AC-UC-012-002, AC-UC-012-004, AC-UC-012-005, AC-UC-012-006, ADDR-003
def test_admin_cancel_returns_stock_and_buyer_sees_result(store):
    owner, admin = h.api(h.BUYER_A), h.api(h.ADMIN_X)
    created = _created_order(owner, ("MUG-001-WH", 2))
    paid = _created_order(owner, ("PLATE-BLU-02", 3))
    h.pay(owner, paid["order_id"])
    store.set_now(h.BASE_TIME + timedelta(hours=2))
    for order in (created, paid):
        response = admin.post(f"/api/admin/orders/{order['order_id']}/cancel")
        assert response.status_code == 200 and response.json()["status"] == "cancelled"
        assert response.json()["status_history"][-1]["actor_role"] == "admin"
        assert response.json()["status_history"][-1]["actor_user_id"] == h.user_id(h.ADMIN_X)
    assert (h.sku("MUG-001-WH").stock_quantity, h.sku("PLATE-BLU-02").stock_quantity) == (30, 12)
    assert list(PaymentRecord.objects.filter(order_id=paid["order_id"]).values_list("result", flat=True)) == [
        "approved"]
    seen = owner.get(f"/api/orders/{paid['order_id']}").json()
    assert seen["status"] == "cancelled" and seen["cancelled_at"] == "2027-04-10T12:00:00+09:00"
    assert seen["status_history"][-1]["actor_role"] == "admin"
    again = admin.post(f"/api/admin/orders/{created['order_id']}/cancel")
    assert h.error_code(again) == "INVALID_ORDER_STATUS"
    shipped = _created_order(owner, ("MUG-001-BL", 1))
    h.pay(owner, shipped["order_id"])
    admin.post(f"/api/admin/orders/{shipped['order_id']}/ship", {}, format="json")
    before = h.sku("MUG-001-BL").stock_quantity
    refused = admin.post(f"/api/admin/orders/{shipped['order_id']}/cancel")
    assert h.error_code(refused) == "INVALID_ORDER_STATUS" and refused.json()["error"]["context"] == {
        "current_status": "shipped"}
    admin.post(f"/api/admin/orders/{shipped['order_id']}/deliver")
    assert h.error_code(admin.post(f"/api/admin/orders/{shipped['order_id']}/cancel")) == "INVALID_ORDER_STATUS"
    assert h.sku("MUG-001-BL").stock_quantity == before
    assert admin.post("/api/admin/orders/999999/cancel").status_code == 404


# trace: FR-002, FR-011, FR-012, FR-021, FR-024, FR-030, FR-031, FR-032, FR-033, FR-041, FR-042, FR-043, FR-044, ADDR-008
def test_end_to_end_purchase_and_fulfilment_flow_over_web_api(store):
    visitor = h.api()
    assert visitor.post("/api/auth/register", {"email": "flow@example.com", "password": "Flow2027pass",
                                               "password_confirmation": "Flow2027pass", "name": "通し 試験"},
                        format="json").status_code == 201
    buyer = h.api("flow@example.com", "Flow2027pass")
    product = next(row for row in buyer.get("/api/products", {"keyword": "プレート"}).json()["results"])
    detail = buyer.get(f"/api/products/{product['product_id']}").json()
    sku_id = detail["skus"][0]["sku_id"]
    assert buyer.post("/api/cart/items", {"sku_id": sku_id, "quantity": 3}, format="json").status_code == 200
    assert buyer.post("/api/cart/coupon", {"coupon_code": "spring10"}, format="json").status_code == 200
    order = h.place_order(buyer).json()
    assert order["total_amount"] == 6044
    store.set_now(h.BASE_TIME + timedelta(minutes=3))
    assert h.pay(buyer, order["order_id"]).json()["status"] == "paid"
    assert [row["order_number"] for row in buyer.get("/api/orders").json()["results"]] == [order["order_number"]]
    admin = h.api(h.ADMIN_X)
    listed = admin.get("/api/admin/orders", {"email": "flow@"}).json()["results"]
    assert [(row["order_number"], row["status"]) for row in listed] == [(order["order_number"], "paid")]
    assert admin.get(f"/api/admin/orders/{order['order_id']}").json()["can_ship"] is True
    store.set_now(h.BASE_TIME + timedelta(days=1))
    shipped = h.api(h.ADMIN_X).post(f"/api/admin/orders/{order['order_id']}/ship", {"tracking_number": "TRK-1"},
                                    format="json")
    assert shipped.status_code == 200 and shipped.json()["status"] == "shipped"
    store.set_now(h.BASE_TIME + timedelta(days=2))
    delivered = h.api(h.ADMIN_X).post(f"/api/admin/orders/{order['order_id']}/deliver")
    assert delivered.status_code == 200 and delivered.json()["status"] == "delivered"
    final = h.api("flow@example.com", "Flow2027pass").get(f"/api/orders/{order['order_id']}").json()
    assert final["status"] == "delivered" and final["tracking_number"] == "TRK-1"
    assert [(row["from_status"], row["to_status"], row["actor_role"]) for row in final["status_history"]] == [
        (None, "created", "buyer"), ("created", "paid", "buyer"), ("paid", "shipped", "admin"),
        ("shipped", "delivered", "admin")]
    assert h.sku("PLATE-BLU-02").stock_quantity == 9


# trace: FR-041, FR-042, FR-043, FR-044, FR-045, AC-UC-011-011, AC-UC-012-003, ADDR-002
def test_admin_screens_list_detail_ship_deliver_and_cancel_an_order(store):
    buyer = h.api(h.BUYER_A)
    order = _created_order(buyer)
    h.pay(buyer, order["order_id"])
    other = _created_order(buyer, ("MUG-001-BL", 1))
    admin = h.screen(h.ADMIN_X)
    listing = h.text(admin.get("/admin/orders"))
    assert order["order_number"] in listing and other["order_number"] in listing and "購入者 青葉" in listing
    detail_url = f"/admin/orders/{order['order_id']}"
    detail = h.text(admin.get(detail_url))
    assert "出荷登録" in detail and "購入者 青葉" in detail and h.BUYER_A in detail and "承認" in detail
    shipped = admin.post(f"{detail_url}/ship", {"tracking_number": "TRK-SCREEN-1", "return_to": detail_url})
    assert shipped.status_code == 302 and shipped["Location"].startswith(detail_url)
    assert "TRK-SCREEN-1" in h.text(admin.get(detail_url)) and "出荷済" in h.text(admin.get(detail_url))
    admin.post(f"{detail_url}/deliver", {"return_to": detail_url})
    assert Order.objects.get(pk=order["order_id"]).status == "delivered"
    admin.post(f"/admin/orders/{other['order_id']}/cancel", {"return_to": detail_url})
    assert Order.objects.get(pk=other["order_id"]).status == "cancelled"
    assert h.sku("MUG-001-BL").stock_quantity == 20
    assert Client().get(detail_url)["Location"] == f"/login?next={detail_url}"
