# trace: FR-020, FR-022, FR-023, FR-024, FR-025, FR-030, NFR-SC-03, NFR-US-04, ADDR-008, ADDR-014, ADDR-003, ADDR-002
"""カート（SCR-005）・注文手続き（SCR-006）の画面の単体テスト。

期待値の根拠：FR-020〜FR-025・FR-030 の画面表示と例外時の画面（入力値を保持して再表示、SCR-005 へ遷移して理由を表示、
SCR-901）、E-030-04（カートが空なら注文を作成せず利用中カートも作成しない）、NFR-SC-03（管理者は権限エラー）。
"""
from datetime import timedelta
from unittest import mock

import pytest
from django.test import Client

from cart import services as cart
from cart.models import Cart, CartItem
from common.tests.unit._helpers import BASE_TIME, make_admin, make_coupon, make_sku, make_user, shipping
from orders.models import Order
from web import views_cart

pytestmark = pytest.mark.django_db


# trace: FR-020, ADDR-008
def _text(response):
    return response.content.decode("utf-8")


# trace: FR-020, ADDR-003
@pytest.fixture
def shopper(test_support):
    test_support.set_now(BASE_TIME)
    user = make_user(name="買物 太郎")
    client = Client()
    client.force_login(user)
    return client, user


# trace: FR-020, ADDR-008
def test_cart_screen_shows_lines_and_totals(shopper):
    client, user = shopper
    cart.add_item(user.pk, sku_id=make_sku(price=1200, stock=9, spec_name="赤").pk, quantity=2)
    response = client.get("/cart")
    assert response.status_code == 200
    # 小計2,400＋送料500＋消費税290（(2,400＋500)×10÷100）＝3,190
    assert response.context["cart"].breakdown.total_amount == 3190
    assert "赤" in _text(response) and "（2点）" in _text(response)


# trace: FR-020, NFR-SC-03, ADDR-002
def test_cart_screen_access_control(client, test_support):
    test_support.set_now(BASE_TIME)
    anonymous = client.get("/cart")
    assert anonymous.status_code == 302 and anonymous["Location"] == "/login?next=/cart"
    admin_client = Client()
    admin_client.force_login(make_admin())
    assert admin_client.get("/cart").status_code == 403
    assert not Cart.objects.exists()


# trace: FR-022, ADDR-014
def test_change_quantity_screen(shopper):
    client, user = shopper
    sku = make_sku(stock=20)
    item_id = cart.add_item(user.pk, sku_id=sku.pk, quantity=10).items[0].cart_item_id
    ok = client.post(f"/cart/items/{item_id}/quantity", {"quantity": "3"})
    assert ok.status_code == 302 and ok["Location"] == "/cart"
    invalid = client.post(f"/cart/items/{item_id}/quantity", {"quantity": "abc"})
    assert invalid.status_code == 200
    assert "数量は1以上の整数で入力してください。" in _text(invalid)
    assert invalid.context["item_inputs"] == {str(item_id): "abc"}
    limit = client.post(f"/cart/items/{item_id}/quantity", {"quantity": "11"})
    assert "同じ規格は1注文につき10個までです（現在のカート内数量：3個）。" in _text(limit)
    sku.stock_quantity = 4
    sku.save()
    shortage = client.post(f"/cart/items/{item_id}/quantity", {"quantity": "5"})
    assert "在庫が不足しています（現在の在庫数量：4個）。" in _text(shortage)
    assert CartItem.objects.get(pk=item_id).quantity == 3


# trace: FR-022, FR-023, ADDR-008
def test_unknown_cart_item_is_scr901_not_found(shopper):
    client, _ = shopper
    assert client.post("/cart/items/999999/quantity", {"quantity": "1"}).status_code == 404
    assert client.post("/cart/items/abc/delete").status_code == 404


# trace: FR-023, ADDR-014
def test_remove_item_screen(shopper):
    client, user = shopper
    item_id = cart.add_item(user.pk, sku_id=make_sku().pk, quantity=1).items[0].cart_item_id
    response = client.post(f"/cart/items/{item_id}/delete")
    assert response.status_code == 302
    assert "カートから削除しました。" in _text(client.get("/cart"))
    assert not CartItem.objects.exists()


# trace: FR-024, FR-025, ADDR-014
def test_coupon_screens(shopper):
    client, user = shopper
    make_coupon("SCREEN")
    cart.add_item(user.pk, sku_id=make_sku(price=1000).pk, quantity=1)
    applied = client.post("/cart/coupon", {"coupon_code": "screen"})
    assert applied.status_code == 302
    assert Cart.objects.get(user=user).coupon.code == "SCREEN"
    again = client.post("/cart/coupon", {"coupon_code": "OTHER"})
    assert "クーポンは1注文につき1枚までです（適用中のクーポン：SCREEN）。" in _text(again)
    removed = client.post("/cart/coupon/delete")
    assert removed.status_code == 302
    assert Cart.objects.get(user=user).coupon is None
    invalid = client.post("/cart/coupon", {"coupon_code": "!!"})
    assert "クーポンコードは英字・数字・ハイフンの20文字以内で入力してください。" in _text(invalid)
    assert invalid.context["coupon_input"] == "!!"


# trace: FR-024, ADDR-008
def test_coupon_business_error_messages(shopper, test_support):
    client, user = shopper
    empty = client.post("/cart/coupon", {"coupon_code": "NONE"})
    assert "カートに商品がないため、クーポンを適用できません。" in _text(empty)
    cart.add_item(user.pk, sku_id=make_sku(price=1000).pk, quantity=1)
    assert "入力したクーポンコードは存在しません。" in _text(client.post("/cart/coupon", {"coupon_code": "NONE"}))
    make_coupon("FUTURE", valid_from=BASE_TIME + timedelta(days=1), valid_to=BASE_TIME + timedelta(days=2))
    future = _text(client.post("/cart/coupon", {"coupon_code": "FUTURE"}))
    assert "このクーポンは有効期間の開始前です（有効期間：2027/04/02 10:00〜2027/04/03 10:00）。" in future
    make_coupon("PAST", valid_from=BASE_TIME - timedelta(days=2), valid_to=BASE_TIME - timedelta(days=1))
    assert "このクーポンは有効期間が終了しています" in _text(client.post("/cart/coupon", {"coupon_code": "PAST"}))
    make_coupon("BIG", minimum=5000)
    big = _text(client.post("/cart/coupon", {"coupon_code": "BIG"}))
    assert "小計が最低購入金額に達していません（最低購入金額：5,000円、現在の小計：1,000円）。" in big


# trace: FR-030, ADDR-008
def test_checkout_get_requires_items_and_prefills_name(shopper):
    client, user = shopper
    empty = client.get("/checkout")
    assert empty.status_code == 302 and empty["Location"] == "/cart"
    cart.add_item(user.pk, sku_id=make_sku(price=5000).pk, quantity=1)
    page = client.get("/checkout")
    assert page.status_code == 200
    assert page.context["form"]["recipient_name"] == "買物 太郎"
    assert page.context["confirm_total"] == "5,500"


# trace: FR-030, ADDR-014
def test_checkout_post_success_redirects_to_complete(shopper):
    client, user = shopper
    cart.add_item(user.pk, sku_id=make_sku().pk, quantity=1)
    response = client.post("/checkout", shipping())
    order = Order.objects.get()
    assert response.status_code == 302 and response["Location"] == f"/orders/{order.pk}/complete"


# trace: FR-030, NFR-US-04, ADDR-008
def test_checkout_post_validation_keeps_inputs(shopper):
    client, user = shopper
    cart.add_item(user.pk, sku_id=make_sku().pk, quantity=1)
    response = client.post("/checkout", shipping(postal_code="12", phone_number="x"))
    assert response.status_code == 200
    assert set(response.context["field_errors"]) == {"postal_code", "phone_number"}
    assert response.context["form"]["address1"] == "架空区架空町1-2-3"
    assert not Order.objects.exists()


# trace: FR-030, ADDR-008
def test_checkout_post_with_empty_cart_creates_nothing(shopper):
    client, user = shopper
    response = client.post("/checkout", shipping())
    assert response.status_code == 302 and response["Location"] == "/cart"
    assert not Cart.objects.filter(user=user).exists() and not Order.objects.exists()


# trace: FR-030, ADDR-008
def test_checkout_business_error_messages(shopper):
    client, user = shopper
    sku = make_sku(stock=5, sku="CHK-1", spec_name="灰")
    cart.add_item(user.pk, sku_id=sku.pk, quantity=3)
    sku.stock_quantity = 1
    sku.save()
    shortage = client.post("/checkout", shipping())
    assert "在庫が不足している商品があります。カートで数量を変更してください。（CHK-1：現在の在庫数量1個）" in _text(shortage)
    assert shortage.context["form"]["recipient_name"] == "試験 花子"
    sku.product.is_published = False
    sku.product.save()
    hidden = _text(client.post("/checkout", shipping()))
    assert f"販売を終了した商品がカートに含まれています。カートから削除してください。（{sku.product.name}（灰））" in hidden


# trace: FR-030, ADDR-008
def test_checkout_coupon_error_messages(shopper, test_support):
    client, user = shopper
    coupon = make_coupon("CHKCPN", valid_to=BASE_TIME + timedelta(minutes=1))
    sku = make_sku(price=1000)
    cart.add_item(user.pk, sku_id=sku.pk, quantity=1)
    cart.apply_coupon(user.pk, coupon_code="CHKCPN")
    test_support.set_now(BASE_TIME + timedelta(minutes=2))
    client.get("/cart")
    expired = _text(client.post("/checkout", shipping()))
    assert "適用中のクーポンは利用できません（有効期間：" in expired
    coupon.valid_to = BASE_TIME + timedelta(days=1)
    coupon.min_purchase_amount = 2000
    coupon.save()
    minimum = _text(client.post("/checkout", shipping()))
    assert "適用中のクーポンは利用できません（最低購入金額：2,000円、現在の小計：1,000円）。" in minimum


# trace: FR-030, ADDR-008
def test_checkout_quantity_limit_message(shopper):
    client, user = shopper
    sku = make_sku(stock=20)
    cart.add_item(user.pk, sku_id=sku.pk, quantity=10)
    from orders import services as orders
    from common.errors import BusinessError

    error = orders.quantity_limit_error(sku.pk, 11, 11)
    with mock.patch.object(orders, "place_order", side_effect=error):
        text = _text(client.post("/checkout", shipping()))
    assert "同じ規格は1注文につき10個までです（対象：" in text and "カート内数量：11個" in text
    with mock.patch.object(orders, "place_order", side_effect=BusinessError("INVALID_ORDER_STATUS", message="別")):
        assert "別" in _text(client.post("/checkout", shipping()))


# trace: FR-030, NFR-SC-03
def test_checkout_access_control(client, test_support):
    test_support.set_now(BASE_TIME)
    response = client.post("/checkout", {"return_to": "/checkout"})
    assert response.status_code == 302 and response["Location"] == "/login?next=/checkout"
    admin_client = Client()
    admin_client.force_login(make_admin())
    assert admin_client.get("/checkout").status_code == 403


# trace: FR-024, ADDR-008
def test_coupon_message_fallback_and_period_text():
    from common.errors import BusinessError

    assert views_cart._coupon_message(BusinessError("INVALID_ORDER_STATUS", message="その他")) == "その他"
    assert views_cart._quantity_business_message(BusinessError("CART_EMPTY", message="空")) == "空"
    assert views_cart._period_text({"valid_from": "2027-04-01T00:00:00+09:00",
                                    "valid_to": "2027-04-30T23:59:59+09:00"}) == "2027/04/01 00:00〜2027/04/30 23:59"
