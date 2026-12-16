# trace: FR-030, FR-031, FR-032, FR-033, FR-034, FR-041, FR-042, FR-043, FR-044, FR-045, NFR-SC-03, NFR-SC-24, ADDR-008, ADDR-001, ADDR-009
"""注文・支払・管理者の注文管理の Web API の単体テスト。

期待値の根拠：各 FR の手順1・2（未ログインは認証エラー、購入者向け機能に管理者・管理者向け機能に購入者は権限エラー）と
出力（6.18.5 注文詳細・6.22.5 注文詳細（管理者））、NFR-SC-24（購入者向けに決済記録・実行者の利用者ID・購入者情報を返さない）、
ADDR-008（状態コード・項目名）、ADDR-009（コード値の外部表現）。
"""
import json

import pytest

from cart import services as cart
from common.tests.unit._helpers import BASE_TIME, bearer, make_admin, make_sku, make_user, shipping
from orders.models import Order, PaymentRecord

pytestmark = pytest.mark.django_db

BUYER_KEYS = {"order_id", "order_number", "status", "ordered_at", "paid_at", "shipped_at", "delivered_at",
              "cancelled_at", "tracking_number", "items", "coupon", "subtotal", "discount_amount",
              "discounted_subtotal", "shipping_fee", "tax_amount", "total_amount", "shipping_address",
              "status_history", "can_pay", "can_cancel"}


# trace: FR-030, ADDR-001
@pytest.fixture
def actors(test_support):
    test_support.set_now(BASE_TIME)
    buyer = make_user("buyer@example.com", name="購入 者")
    admin = make_admin()
    return {"buyer": buyer, "buyer_header": bearer(buyer)[0], "admin": admin, "admin_header": bearer(admin)[0]}


# trace: FR-030, ADDR-008
def _post(client, path, payload, header):
    return client.post(path, data=json.dumps(payload), content_type="application/json", HTTP_AUTHORIZATION=header)


# trace: FR-030, ADDR-008
def _place(client, actors, price=1000):
    sku = make_sku(price=price, stock=5, sku=f"OR-{price}")
    cart.add_item(actors["buyer"].pk, sku_id=sku.pk, quantity=1)
    return _post(client, "/api/orders", shipping(), actors["buyer_header"])


# trace: FR-030, FR-033, NFR-SC-24, ADDR-008, ADDR-009
def test_place_order_returns_201_buyer_representation(client, actors):
    response = _place(client, actors)
    assert response.status_code == 201
    body = response.json()
    assert set(body) == BUYER_KEYS
    assert body["status"] == "created" and body["ordered_at"] == "2027-04-01T10:00:00+09:00"
    assert body["paid_at"] is None and body["coupon"] is None
    assert body["items"][0] == {"sku_id": body["items"][0]["sku_id"], "sku": "OR-1000",
                                "product_name": body["items"][0]["product_name"], "spec_name": "標準",
                                "unit_price": 1000, "quantity": 1, "line_amount": 1000}
    assert body["shipping_address"] == {"recipient_name": "試験 花子", "postal_code": "1234567", "prefecture": "13",
                                        "address1": "架空区架空町1-2-3", "address2": "架空ビル101",
                                        "phone_number": "0312345678"}
    assert body["status_history"] == [{"from_status": None, "to_status": "created",
                                       "changed_at": "2027-04-01T10:00:00+09:00", "actor_role": "buyer"}]
    assert body["can_pay"] is True and body["can_cancel"] is True
    text = json.dumps(body, ensure_ascii=False)
    assert "payments" not in body and "actor_user_id" not in text and "buyer@example.com" not in text


# trace: FR-030, ADDR-008
def test_place_order_errors(client, actors):
    empty = _post(client, "/api/orders", shipping(), actors["buyer_header"])
    assert empty.status_code == 409 and empty.json()["error"]["code"] == "CART_EMPTY"
    invalid = _post(client, "/api/orders", shipping(phone_number="x"), actors["buyer_header"])
    assert invalid.status_code == 400
    assert invalid.json()["error"]["details"][0]["field"] == "phone_number"


# trace: FR-031, NFR-SC-24, ADDR-008
def test_pay_endpoint_and_optional_body(client, actors):
    order_id = _place(client, actors).json()["order_id"]
    # 本文を省略した要求（Content-Type は JSON、本文0バイト）は模擬決済指示の省略＝承認として扱う
    response = client.post(f"/api/orders/{order_id}/payment", content_type="application/json",
                           HTTP_AUTHORIZATION=actors["buyer_header"])
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "paid" and body["paid_at"] == "2027-04-01T10:00:00+09:00"
    assert body["can_pay"] is False
    assert "transaction_reference" not in json.dumps(body)


# trace: FR-031, ADDR-008
def test_pay_declined_and_service_error_status_codes(client, actors, test_support):
    order_id = _place(client, actors).json()["order_id"]
    declined = _post(client, f"/api/orders/{order_id}/payment", {"mock_instruction": "decline"},
                     actors["buyer_header"])
    assert declined.status_code == 409 and declined.json()["error"]["code"] == "PAYMENT_DECLINED"
    test_support.set_payment_fault("connection_error")
    failed = _post(client, f"/api/orders/{order_id}/payment", {}, actors["buyer_header"])
    assert failed.status_code == 502 and failed.json()["error"]["code"] == "PAYMENT_SERVICE_ERROR"
    assert PaymentRecord.objects.count() == 2


# trace: FR-032, ADDR-008
def test_order_history_list(client, actors):
    _place(client, actors, price=1000)
    _place(client, actors, price=2000)
    body = client.get("/api/orders", HTTP_AUTHORIZATION=actors["buyer_header"]).json()
    assert body["total_count"] == 2 and body["page_size"] == 20
    assert set(body["results"][0]) == {"order_id", "order_number", "ordered_at", "status", "total_amount",
                                       "total_quantity"}
    assert body["results"][0]["total_quantity"] == 1
    assert client.get("/api/orders?page=0", HTTP_AUTHORIZATION=actors["buyer_header"]).status_code == 400


# trace: FR-033, FR-034, NFR-SC-03, NFR-SC-24, ADDR-008
def test_detail_and_cancel_and_other_buyer_access(client, actors, test_support):
    order_id = _place(client, actors).json()["order_id"]
    assert client.get(f"/api/orders/{order_id}", HTTP_AUTHORIZATION=actors["buyer_header"]).status_code == 200
    other_header, _ = bearer(make_user())
    for method, path in (("get", f"/api/orders/{order_id}"), ("post", f"/api/orders/{order_id}/cancel"),
                         ("post", f"/api/orders/{order_id}/payment")):
        response = getattr(client, method)(path, content_type="application/json", HTTP_AUTHORIZATION=other_header)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"
        assert response.json()["error"]["context"] == {}
    cancelled = client.post(f"/api/orders/{order_id}/cancel", HTTP_AUTHORIZATION=actors["buyer_header"])
    assert cancelled.json()["status"] == "cancelled"
    again = client.post(f"/api/orders/{order_id}/cancel", HTTP_AUTHORIZATION=actors["buyer_header"])
    assert again.status_code == 409
    assert again.json()["error"] == {"code": "INVALID_ORDER_STATUS", "message": "現在の注文状態ではキャンセルできません。",
                                     "details": [], "context": {"current_status": "cancelled"}}


# trace: FR-041, FR-042, FR-043, FR-044, ADDR-008, ADDR-009
def test_admin_flow_and_admin_representation(client, actors):
    order_id = _place(client, actors).json()["order_id"]
    client.post(f"/api/orders/{order_id}/payment", content_type="application/json",
                HTTP_AUTHORIZATION=actors["buyer_header"])
    listing = client.get("/api/admin/orders", {"status": ["paid", "created"], "email": "BUYER"},
                         HTTP_AUTHORIZATION=actors["admin_header"]).json()
    assert listing["results"][0]["buyer_email"] == "buyer@example.com"
    assert listing["results"][0]["buyer_name"] == "購入 者"
    detail = client.get(f"/api/admin/orders/{order_id}", HTTP_AUTHORIZATION=actors["admin_header"]).json()
    assert set(detail) == BUYER_KEYS | {"buyer", "payments", "can_ship", "can_deliver"}
    assert detail["buyer"] == {"user_id": actors["buyer"].pk, "email": "buyer@example.com", "name": "購入 者"}
    assert detail["payments"][0]["result"] == "approved"
    assert detail["payments"][0]["transaction_reference"].startswith("MOCK-")
    assert detail["status_history"][0]["actor_user_id"] == actors["buyer"].pk
    assert detail["can_ship"] is True and detail["can_deliver"] is False
    shipped = _post(client, f"/api/admin/orders/{order_id}/ship", {"tracking_number": "Tr-1"}, actors["admin_header"])
    assert shipped.json()["status"] == "shipped" and shipped.json()["tracking_number"] == "Tr-1"
    delivered = client.post(f"/api/admin/orders/{order_id}/deliver", HTTP_AUTHORIZATION=actors["admin_header"])
    assert delivered.json()["status"] == "delivered"
    cancel = client.post(f"/api/admin/orders/{order_id}/cancel", HTTP_AUTHORIZATION=actors["admin_header"])
    assert cancel.status_code == 409


# trace: FR-045, ADDR-008
def test_admin_cancel_endpoint(client, actors):
    order_id = _place(client, actors).json()["order_id"]
    response = client.post(f"/api/admin/orders/{order_id}/cancel", HTTP_AUTHORIZATION=actors["admin_header"])
    assert response.status_code == 200 and response.json()["status"] == "cancelled"
    assert response.json()["status_history"][-1]["actor_role"] == "admin"


# trace: FR-041, FR-043, ADDR-008
def test_admin_validation_errors(client, actors):
    listing = client.get("/api/admin/orders", {"order_number": "PO-1"}, HTTP_AUTHORIZATION=actors["admin_header"])
    assert listing.status_code == 400
    ship = _post(client, "/api/admin/orders/1/ship", {"tracking_number": "x y"}, actors["admin_header"])
    assert ship.status_code == 400 and ship.json()["error"]["details"][0]["field"] == "tracking_number"


# trace: FR-030, FR-031, FR-032, FR-033, FR-034, FR-041, FR-042, FR-043, FR-044, FR-045, NFR-SC-03, ADDR-008
@pytest.mark.parametrize(
    ("method", "path", "role"),
    [
        ("post", "/api/orders", "buyer"), ("get", "/api/orders", "buyer"), ("get", "/api/orders/1", "buyer"),
        ("post", "/api/orders/1/payment", "buyer"), ("post", "/api/orders/1/cancel", "buyer"),
        ("get", "/api/admin/orders", "admin"), ("get", "/api/admin/orders/1", "admin"),
        ("post", "/api/admin/orders/1/ship", "admin"), ("post", "/api/admin/orders/1/deliver", "admin"),
        ("post", "/api/admin/orders/1/cancel", "admin"),
    ],
)
def test_order_endpoints_enforce_authentication_and_role(client, actors, method, path, role):
    kwargs = {"data": "{}", "content_type": "application/json"} if method == "post" else {}
    assert getattr(client, method)(path, **kwargs).status_code == 401
    wrong = actors["admin_header"] if role == "buyer" else actors["buyer_header"]
    forbidden = getattr(client, method)(path, HTTP_AUTHORIZATION=wrong, **kwargs)
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "PERMISSION_DENIED"
    assert not Order.objects.exists()
