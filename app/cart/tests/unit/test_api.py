# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, NFR-SC-03, NFR-SC-24, ADDR-008, ADDR-001
"""カートの Web API（/api/cart、/api/cart/items、/api/cart/coupon）の単体テスト。

期待値の根拠：FR-020〜FR-025 の手順1・2（認証エラー・管理者は権限エラー）と出力（カート内容 6.8.5）、
NFR-SC-03（権限外の要求は拒否しデータを変更しない）、ADDR-008（カート表現の項目名・状態コード）。
"""
import json

import pytest

from cart.models import Cart, CartItem
from common.tests.unit._helpers import BASE_TIME, bearer, make_admin, make_coupon, make_sku, make_user

pytestmark = pytest.mark.django_db

CART_KEYS = {"items", "total_quantity", "coupon", "subtotal", "discount_amount", "discounted_subtotal", "shipping_fee",
             "tax_amount", "total_amount"}


# trace: FR-020, ADDR-001
@pytest.fixture
def buyer_header(test_support):
    test_support.set_now(BASE_TIME)
    user = make_user()
    header, _ = bearer(user)
    return user, header


# trace: FR-021, ADDR-008
def _json(client, method, path, payload, header):
    return getattr(client, method)(path, data=json.dumps(payload), content_type="application/json",
                                   HTTP_AUTHORIZATION=header)


# trace: FR-020, ADDR-008
def test_get_cart_returns_cart_representation_without_cart_id(client, buyer_header):
    _, header = buyer_header
    body = client.get("/api/cart", HTTP_AUTHORIZATION=header).json()
    assert set(body) == CART_KEYS
    assert body["items"] == [] and body["coupon"] is None and body["total_amount"] == 0
    assert "cart_id" not in body and "status" not in body


# trace: FR-021, FR-022, FR-023, ADDR-008
def test_item_lifecycle_through_api(client, buyer_header):
    _, header = buyer_header
    sku = make_sku(price=1000, stock=10, sku="API-1", spec_name="青")
    added = _json(client, "post", "/api/cart/items", {"sku_id": sku.pk, "quantity": 2}, header)
    assert added.status_code == 200
    line = added.json()["items"][0]
    assert line == {"cart_item_id": line["cart_item_id"], "sku_id": sku.pk, "sku": "API-1",
                    "product_id": sku.product_id, "product_name": sku.product.name, "spec_name": "青",
                    "unit_price": 1000, "quantity": 2, "line_amount": 2000, "stock_quantity": 10}
    assert added.json()["shipping_fee"] == 500 and added.json()["tax_amount"] == 250
    changed = _json(client, "patch", f"/api/cart/items/{line['cart_item_id']}", {"quantity": 5}, header)
    assert changed.json()["items"][0]["quantity"] == 5
    assert changed.json()["subtotal"] == 5000 and changed.json()["shipping_fee"] == 0
    removed = client.delete(f"/api/cart/items/{line['cart_item_id']}", HTTP_AUTHORIZATION=header)
    assert removed.status_code == 200 and removed.json()["items"] == []


# trace: FR-021, ADDR-008
def test_add_item_business_errors_have_context(client, buyer_header):
    _, header = buyer_header
    sku = make_sku(stock=2)
    response = _json(client, "post", "/api/cart/items", {"sku_id": sku.pk, "quantity": 3}, header)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    assert response.json()["error"]["context"]["items"][0]["stock_quantity"] == 2
    missing = _json(client, "post", "/api/cart/items", {"sku_id": 999999, "quantity": 1}, header)
    assert missing.status_code == 404


# trace: FR-024, FR-025, ADDR-008
def test_coupon_apply_and_remove_through_api(client, buyer_header):
    _, header = buyer_header
    make_coupon("API10", discount_type="percentage", value=10)
    _json(client, "post", "/api/cart/items", {"sku_id": make_sku(price=2000).pk, "quantity": 1}, header)
    applied = _json(client, "post", "/api/cart/coupon", {"coupon_code": "api10"}, header).json()
    assert applied["coupon"] == {
        "code": "API10", "name": "試験クーポン", "discount_type": "percentage", "discount_value": 10,
        "min_purchase_amount": 0, "valid_from": "2027-03-02T10:00:00+09:00", "valid_to": "2027-05-01T10:00:00+09:00",
        "applicable": True, "inapplicable_reason": None,
    }
    assert applied["discount_amount"] == 200
    again = _json(client, "post", "/api/cart/coupon", {"coupon_code": "API10"}, header)
    assert again.status_code == 409
    assert again.json()["error"]["context"] == {"applied_coupon_code": "API10"}
    removed = client.delete("/api/cart/coupon", HTTP_AUTHORIZATION=header).json()
    assert removed["coupon"] is None


# trace: FR-024, ADDR-008
def test_inapplicable_coupon_reason_is_reported(client, buyer_header):
    _, header = buyer_header
    make_coupon("GONE")
    item = _json(client, "post", "/api/cart/items", {"sku_id": make_sku(price=1000).pk, "quantity": 1},
                 header).json()["items"][0]
    _json(client, "post", "/api/cart/coupon", {"coupon_code": "GONE"}, header)
    body = client.delete(f"/api/cart/items/{item['cart_item_id']}", HTTP_AUTHORIZATION=header).json()
    assert body["coupon"]["applicable"] is False
    assert body["coupon"]["inapplicable_reason"] == "cart_empty"


# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, NFR-SC-03, ADDR-008
@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("get", "/api/cart", None),
        ("post", "/api/cart/items", {"sku_id": 1, "quantity": 1}),
        ("patch", "/api/cart/items/1", {"quantity": 1}),
        ("delete", "/api/cart/items/1", None),
        ("post", "/api/cart/coupon", {"coupon_code": "X"}),
        ("delete", "/api/cart/coupon", None),
    ],
)
def test_cart_api_rejects_anonymous_and_admin_without_changes(client, test_support, method, path, payload):
    test_support.set_now(BASE_TIME)
    kwargs = {"data": json.dumps(payload), "content_type": "application/json"} if payload is not None else {}
    anonymous = getattr(client, method)(path, **kwargs)
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    header, _ = bearer(make_admin())
    forbidden = getattr(client, method)(path, HTTP_AUTHORIZATION=header, **kwargs)
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "PERMISSION_DENIED"
    assert not Cart.objects.exists() and not CartItem.objects.exists()


# trace: FR-022, ADDR-008
def test_patch_validation_error(client, buyer_header):
    _, header = buyer_header
    response = _json(client, "patch", "/api/cart/items/abc", {"quantity": "two"}, header)
    assert response.status_code == 400
    assert response.json()["error"]["details"][0]["field"] == "quantity"
