# trace: FR-041, FR-030, FR-033, FR-042, NFR-SC-04, ADDR-008, ADDR-009, ADDR-003
"""注文の入力値（配送先・管理者の検索条件）と、クーポンを適用した注文の注文詳細表現の単体テスト（一時DBコンテナ）。

期待値の根拠：FR-041（注文日（開始）・注文日（終了）は実在する日付で、終了日を含む。表現できる最終日 9999-12-31 も
通常の検索とする。SR-IMPL-008）、FR-030 手順3（配送先の全項目を判定し不備は全項目まとめて入力エラー）、
NFR-SC-04（全外部入力を検証しデータベースの操作のエラーを起こさない）、FR-033・FR-042 の注文詳細内容 ⑦クーポン
（適用した注文はクーポンコード、割引方式、割引値。注文確定時点の値）、ADDR-008（coupon の項目名 code・discount_type・
discount_value）、ADDR-009（割引方式のコード値 fixed_amount／percentage）。QR-UT-003 の回帰。
"""
from datetime import timedelta

import pytest

from cart import services as cart
from catalog.choices import DiscountType
from catalog.models import Coupon, Sku
from common.errors import ValidationFailed
from common.tests.unit._helpers import (
    BASE_TIME,
    bearer,
    log_events,
    make_admin,
    make_coupon,
    make_sku,
    make_user,
    shipping,
)
from orders import services
from orders.models import Order

pytestmark = pytest.mark.django_db

UNUSABLE_REASON = "使用できない文字（NUL 文字または不正な文字コード）が含まれています。"


# trace: FR-041, ADDR-003
def _order(user, test_support, at):
    test_support.set_now(at)
    cart.add_item(user.pk, sku_id=make_sku(stock=10).pk, quantity=1)
    return services.place_order(user.pk, shipping()).order


# trace: FR-041, ADDR-008
@pytest.mark.parametrize(
    ("ordered_from", "ordered_to", "expected"),
    [(None, "9999-12-31", {"first", "second"}), ("2027-04-01", "9999-12-31", {"first", "second"}),
     ("2027-04-02", "9999-12-31", {"second"}), (None, "9999-12-30", {"first", "second"}),
     ("9999-12-31", "9999-12-31", set()), ("9999-12-31", None, set())],
)
def test_admin_list_ordered_to_maximum_date_boundary_is_normal_search(test_support, ordered_from, ordered_to,
                                                                      expected):
    # 注文日（終了）が表現できる最終日でも入力エラー・システムエラーにせず、終了日以前の全注文を対象とする
    admin = make_admin()
    buyer = make_user()
    orders = {"first": _order(buyer, test_support, BASE_TIME),
              "second": _order(buyer, test_support, BASE_TIME + timedelta(days=1, hours=13))}
    page = services.admin_list_orders(admin.pk, ordered_from=ordered_from, ordered_to=ordered_to)
    assert {order.pk for order in page.results} == {orders[name].pk for name in expected}
    assert page.total_count == len(expected)


# trace: FR-041, ADDR-008
def test_admin_orders_api_accepts_maximum_date_boundary(client, test_support, caplog):
    caplog.set_level("INFO")
    admin = make_admin()
    order = _order(make_user(), test_support, BASE_TIME)
    header, _ = bearer(admin, BASE_TIME)
    response = client.get("/api/admin/orders", {"ordered_to": "9999-12-31"}, HTTP_AUTHORIZATION=header)
    assert response.status_code == 200
    assert [row["order_id"] for row in response.json()["results"]] == [order.pk]
    empty = client.get("/api/admin/orders", {"ordered_from": "9999-12-31", "ordered_to": "9999-12-31"},
                       HTTP_AUTHORIZATION=header)
    assert empty.status_code == 200 and empty.json()["total_count"] == 0
    assert log_events(caplog, "error") == []


# trace: FR-030, NFR-SC-04, ADDR-008
@pytest.mark.parametrize(
    "field", ["recipient_name", "postal_code", "prefecture", "address1", "address2", "phone_number"],
)
@pytest.mark.parametrize("value", ["\x00", "架空\ud800"])
def test_shipping_values_with_unusable_characters_are_rejected_and_nothing_is_ordered(test_support, field, value):
    test_support.set_now(BASE_TIME)
    buyer = make_user()
    sku = make_sku(stock=3)
    cart.add_item(buyer.pk, sku_id=sku.pk, quantity=1)
    with pytest.raises(ValidationFailed) as error:
        services.place_order(buyer.pk, shipping(**{field: value}))
    assert error.value.details == [{"field": field, "reason": UNUSABLE_REASON}]
    assert Order.objects.count() == 0
    assert Sku.objects.get(pk=sku.pk).stock_quantity == 3


# trace: FR-030, NFR-SC-04, ADDR-008
def test_place_order_api_with_escaped_nul_is_validation_error(client, test_support):
    test_support.set_now(BASE_TIME)
    buyer = make_user()
    cart.add_item(buyer.pk, sku_id=make_sku(stock=3).pk, quantity=1)
    header, _ = bearer(buyer, BASE_TIME)
    body = ('{"recipient_name": "試験\\u0000花子", "postal_code": "123-4567", "prefecture": "13", '
            '"address1": "架空区\\udfff", "address2": "", "phone_number": "03-1234-5678"}')
    response = client.post("/api/orders", data=body, content_type="application/json", HTTP_AUTHORIZATION=header)
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"] == [{"field": "recipient_name", "reason": UNUSABLE_REASON},
                                {"field": "address1", "reason": UNUSABLE_REASON}]
    assert Order.objects.count() == 0


# trace: FR-041, NFR-SC-04, ADDR-008
def test_admin_order_filters_with_unusable_characters_are_rejected(test_support):
    test_support.set_now(BASE_TIME)
    admin = make_admin()
    with pytest.raises(ValidationFailed) as error:
        services.admin_list_orders(admin.pk, email="alice\x00", order_number="PO-\x00", statuses=["paid\ud800"],
                                   ordered_from="2027-04-01\x00")
    fields = {item["field"]: item["reason"] for item in error.value.details}
    assert set(fields) == {"email", "order_number", "status", "ordered_from"}
    assert fields["email"] == UNUSABLE_REASON


# trace: FR-033, FR-042, FR-030, ADDR-008, ADDR-009
@pytest.mark.parametrize(
    ("discount_type", "value", "discount_amount"),
    [(DiscountType.FIXED_AMOUNT, 500, 500), (DiscountType.PERCENTAGE, 10, 300)],
)
def test_order_detail_api_returns_coupon_terms_at_order_time(client, test_support, discount_type, value,
                                                             discount_amount):
    # ⑦クーポン：適用した注文はクーポンコード・割引方式・割引値（注文確定時点の値）。管理者向けも同じ内容
    test_support.set_now(BASE_TIME)
    buyer = make_user()
    admin = make_admin()
    coupon = make_coupon("SPRING-10", discount_type=discount_type, value=value, minimum=0)
    cart.add_item(buyer.pk, sku_id=make_sku(price=3000, stock=3).pk, quantity=1)
    cart.apply_coupon(buyer.pk, coupon_code="spring-10")
    buyer_header, _ = bearer(buyer, BASE_TIME)
    admin_header, _ = bearer(admin, BASE_TIME)
    placed = client.post("/api/orders", data=shipping(), content_type="application/json",
                         HTTP_AUTHORIZATION=buyer_header)
    assert placed.status_code == 201
    expected = {"code": "SPRING-10", "discount_type": discount_type.value, "discount_value": value}
    assert placed.json()["coupon"] == expected
    assert placed.json()["discount_amount"] == discount_amount
    order_id = placed.json()["order_id"]
    # 注文確定後にクーポンの割引値・割引方式が変わっても、注文詳細は注文確定時点の値を返す
    Coupon.objects.filter(pk=coupon.pk).update(discount_value=1, discount_type=DiscountType.FIXED_AMOUNT)
    detail = client.get(f"/api/orders/{order_id}", HTTP_AUTHORIZATION=buyer_header)
    assert detail.status_code == 200
    assert detail.json()["coupon"] == expected and detail.json()["discount_amount"] == discount_amount
    admin_detail = client.get(f"/api/admin/orders/{order_id}", HTTP_AUTHORIZATION=admin_header)
    assert admin_detail.status_code == 200
    assert admin_detail.json()["coupon"] == expected
