# trace: FR-020, FR-021, FR-022, FR-023, FR-024, FR-025, FR-026, NFR-SC-03, ADDR-003, ADDR-006, ADDR-008, ADDR-011, ADDR-012
"""カートの業務サービス（cart.services）の単体テスト（一時DBコンテナ）。

期待値は FR-020〜FR-025（6.8〜6.13 の手順・例外・例）と FR-026 の計算規則から導出する。
"""
from datetime import timedelta

import pytest

from cart import services
from cart.choices import CartStatus
from cart.models import Cart, CartItem
from catalog.choices import DiscountType
from common.errors import BusinessError, ErrorCode, NotFoundError, ValidationFailed
from common.tests.unit._helpers import BASE_TIME, make_coupon, make_product, make_sku, make_user
from pricing import services as pricing

pytestmark = pytest.mark.django_db


# trace: FR-020, ADDR-006
@pytest.fixture
def now(test_support):
    test_support.set_now(BASE_TIME)
    return test_support


# trace: FR-020, ADDR-003
@pytest.fixture
def buyer():
    return make_user()


# trace: FR-021, ADDR-008
def _fields(error):
    return [item["field"] for item in error.details]


# trace: FR-020, FR-026, ADDR-003
def test_view_cart_creates_single_empty_active_cart(now, buyer):
    snapshot = services.view_cart(buyer.pk)
    assert snapshot.items == [] and snapshot.coupon is None
    breakdown = snapshot.breakdown
    assert (breakdown.subtotal, breakdown.shipping_fee, breakdown.tax_amount, breakdown.total_amount) == (0, 0, 0, 0)
    services.view_cart(buyer.pk)
    cart = Cart.objects.get(user=buyer)
    assert cart.status == CartStatus.ACTIVE
    assert cart.created_at == BASE_TIME


# trace: FR-021, FR-020, ADDR-003, ADDR-012
def test_add_item_creates_line_and_cart_without_reserving_stock(now, buyer):
    sku = make_sku(price=1200, stock=5)
    snapshot = services.add_item(buyer.pk, sku_id=sku.pk, quantity=2)
    line = snapshot.items[0]
    assert (line.sku_id, line.quantity, line.unit_price, line.line_amount, line.stock_quantity) == (sku.pk, 2, 1200,
                                                                                                    2400, 5)
    assert snapshot.total_quantity == 2
    sku.refresh_from_db()
    assert sku.stock_quantity == 5
    item = CartItem.objects.get()
    assert item.added_at == BASE_TIME


# trace: FR-021, ADDR-003
def test_add_same_sku_merges_quantity_up_to_ten(now, buyer):
    sku = make_sku(stock=20)
    services.add_item(buyer.pk, sku_id=sku.pk, quantity=8)
    snapshot = services.add_item(buyer.pk, sku_id=sku.pk, quantity=2)
    assert [line.quantity for line in snapshot.items] == [10]
    assert CartItem.objects.count() == 1


# trace: FR-021, ADDR-008
def test_add_exceeding_ten_keeps_existing_quantity_and_reports_context(now, buyer):
    # 例：既存8個に3個追加→合算11で E-021-05（明細は8個のまま）
    sku = make_sku(stock=20)
    services.add_item(buyer.pk, sku_id=sku.pk, quantity=8)
    with pytest.raises(BusinessError) as error:
        services.add_item(buyer.pk, sku_id=sku.pk, quantity=3)
    assert error.value.code == ErrorCode.QUANTITY_LIMIT_EXCEEDED
    assert error.value.context == {"sku_id": sku.pk, "max_quantity": 10, "current_quantity": 8,
                                   "requested_quantity": 11}
    assert CartItem.objects.get().quantity == 8


# trace: FR-021, ADDR-008
def test_add_eleven_without_existing_line(now, buyer):
    sku = make_sku(stock=20)
    with pytest.raises(BusinessError) as error:
        services.add_item(buyer.pk, sku_id=sku.pk, quantity=11)
    assert error.value.context["current_quantity"] == 0
    assert error.value.context["requested_quantity"] == 11
    assert CartItem.objects.count() == 0


# trace: FR-021, ADDR-008
def test_different_skus_are_counted_separately(now, buyer):
    product = make_product()
    first = make_sku(product, stock=20)
    second = make_sku(product, stock=20)
    services.add_item(buyer.pk, sku_id=first.pk, quantity=10)
    snapshot = services.add_item(buyer.pk, sku_id=second.pk, quantity=10)
    assert [line.quantity for line in snapshot.items] == [10, 10]


# trace: FR-021, ADDR-008
def test_add_exceeding_stock_reports_shortage(now, buyer):
    # 例：既存3個・在庫数量4で2個追加→合算5で E-021-06
    sku = make_sku(stock=4, sku="ST-4")
    services.add_item(buyer.pk, sku_id=sku.pk, quantity=3)
    with pytest.raises(BusinessError) as error:
        services.add_item(buyer.pk, sku_id=sku.pk, quantity=2)
    assert error.value.code == ErrorCode.INSUFFICIENT_STOCK
    assert error.value.context == {"items": [{"sku_id": sku.pk, "sku": "ST-4", "requested_quantity": 5,
                                              "stock_quantity": 4}]}
    assert CartItem.objects.get().quantity == 3


# trace: FR-021, ADDR-008
def test_add_with_stock_equal_to_quantity_succeeds_and_zero_stock_fails(now, buyer):
    exact = make_sku(stock=3)
    assert services.add_item(buyer.pk, sku_id=exact.pk, quantity=3).items[0].quantity == 3
    empty = make_sku(stock=0)
    with pytest.raises(BusinessError) as error:
        services.add_item(buyer.pk, sku_id=empty.pk, quantity=1)
    assert error.value.code == ErrorCode.INSUFFICIENT_STOCK


# trace: FR-021, ADDR-008
@pytest.mark.parametrize("target", ["missing", "unpublished"])
def test_add_missing_or_unpublished_sku_is_not_found(now, buyer, target):
    sku = make_sku(make_product(published=False))
    sku_id = 999999 if target == "missing" else sku.pk
    with pytest.raises(NotFoundError) as error:
        services.add_item(buyer.pk, sku_id=sku_id, quantity=1)
    assert error.value.message == "指定した商品の規格が見つかりません。"
    assert not Cart.objects.exists()


# trace: FR-021, ADDR-008
@pytest.mark.parametrize(
    ("sku_id", "quantity", "fields"),
    [
        (None, None, ["sku_id", "quantity"]),
        ("1", 1, ["sku_id"]),
        (True, 1, ["sku_id"]),
        (1, 0, ["quantity"]),
        (1, -1, ["quantity"]),
        (1, "1", ["quantity"]),
        (1, 1.5, ["quantity"]),
    ],
)
def test_add_item_input_validation(now, buyer, sku_id, quantity, fields):
    with pytest.raises(ValidationFailed) as error:
        services.add_item(buyer.pk, sku_id=sku_id, quantity=quantity)
    assert set(_fields(error.value)) == set(fields)
    assert not Cart.objects.exists()


# trace: FR-021, ADDR-008
def test_add_with_out_of_range_identifier_is_not_found(now, buyer):
    with pytest.raises(NotFoundError):
        services.add_item(buyer.pk, sku_id=10 ** 30, quantity=1)


# trace: FR-020, FR-026, ADDR-012
def test_snapshot_uses_current_price_and_addition_order(now, buyer):
    first = make_sku(price=1000, stock=10)
    second = make_sku(price=2000, stock=10)
    services.add_item(buyer.pk, sku_id=second.pk, quantity=1)
    services.add_item(buyer.pk, sku_id=first.pk, quantity=1)
    first.price = 1500
    first.save()
    snapshot = services.view_cart(buyer.pk)
    assert [line.sku_id for line in snapshot.items] == [second.pk, first.pk]
    assert snapshot.breakdown.subtotal == 3500


# trace: FR-022, ADDR-003
def test_change_quantity_updates_line(now, buyer):
    sku = make_sku(stock=10)
    item_id = services.add_item(buyer.pk, sku_id=sku.pk, quantity=2).items[0].cart_item_id
    assert services.change_quantity(buyer.pk, str(item_id), quantity=7).items[0].quantity == 7
    # 変更後の数量が現在と同じ場合も正常終了
    assert services.change_quantity(buyer.pk, item_id, quantity=7).items[0].quantity == 7


# trace: FR-022, ADDR-008
def test_change_quantity_above_ten_is_rejected(now, buyer):
    sku = make_sku(stock=20)
    item_id = services.add_item(buyer.pk, sku_id=sku.pk, quantity=10).items[0].cart_item_id
    with pytest.raises(BusinessError) as error:
        services.change_quantity(buyer.pk, item_id, quantity=11)
    assert error.value.context == {"sku_id": sku.pk, "max_quantity": 10, "current_quantity": 10,
                                   "requested_quantity": 11}
    assert CartItem.objects.get().quantity == 10


# trace: FR-022, ADDR-008
def test_decreasing_change_still_checks_stock(now, buyer):
    # 例：明細8個・在庫数量5で6個に変更→E-022-06、5個に変更→成功
    sku = make_sku(stock=8)
    item_id = services.add_item(buyer.pk, sku_id=sku.pk, quantity=8).items[0].cart_item_id
    sku.stock_quantity = 5
    sku.save()
    with pytest.raises(BusinessError) as error:
        services.change_quantity(buyer.pk, item_id, quantity=6)
    assert error.value.code == ErrorCode.INSUFFICIENT_STOCK
    assert error.value.context["items"][0]["requested_quantity"] == 6
    assert services.change_quantity(buyer.pk, item_id, quantity=5).items[0].quantity == 5


# trace: FR-022, ADDR-008
@pytest.mark.parametrize("quantity", [None, 0, -2, "3", 2.0, False])
def test_change_quantity_validation(now, buyer, quantity):
    with pytest.raises(ValidationFailed) as error:
        services.change_quantity(buyer.pk, 1, quantity=quantity)
    assert _fields(error.value) == ["quantity"]


# trace: FR-022, FR-023, NFR-SC-03, ADDR-008
def test_items_of_other_buyers_or_ordered_carts_are_not_found(now, buyer):
    other = make_user()
    sku = make_sku(stock=10)
    other_item = services.add_item(other.pk, sku_id=sku.pk, quantity=1).items[0].cart_item_id
    with pytest.raises(NotFoundError):
        services.change_quantity(buyer.pk, other_item, quantity=2)
    with pytest.raises(NotFoundError):
        services.remove_item(buyer.pk, other_item)
    own_item = services.add_item(buyer.pk, sku_id=sku.pk, quantity=1).items[0].cart_item_id
    Cart.objects.filter(user=buyer).update(status=CartStatus.ORDERED, ordered_at=BASE_TIME)
    with pytest.raises(NotFoundError) as error:
        services.change_quantity(buyer.pk, own_item, quantity=2)
    assert error.value.message == "指定したカート明細が見つかりません。"
    assert CartItem.objects.get(pk=other_item).quantity == 1


# trace: FR-022, FR-023, ADDR-008
@pytest.mark.parametrize("item_id", ["abc", "0", "999999"])
def test_unknown_item_without_cart_is_not_found_and_creates_no_cart(now, buyer, item_id):
    with pytest.raises(NotFoundError):
        services.change_quantity(buyer.pk, item_id, quantity=1)
    with pytest.raises(NotFoundError):
        services.remove_item(buyer.pk, item_id)
    assert not Cart.objects.exists()


# trace: FR-023, FR-026, ADDR-003
def test_remove_item_keeps_coupon_and_reports_cart_empty_reason(now, buyer):
    sku = make_sku(price=4000, stock=5)
    coupon = make_coupon("KEEP", value=500)
    item_id = services.add_item(buyer.pk, sku_id=sku.pk, quantity=1).items[0].cart_item_id
    services.apply_coupon(buyer.pk, coupon_code="KEEP")
    snapshot = services.remove_item(buyer.pk, item_id)
    assert snapshot.items == []
    assert snapshot.coupon.code == "KEEP"
    assert snapshot.coupon.applicable is False
    assert snapshot.coupon.inapplicable_reason == pricing.REASON_CART_EMPTY
    assert Cart.objects.get(user=buyer).coupon_id == coupon.pk
    assert snapshot.breakdown.total_amount == 0


# trace: FR-024, FR-026, ADDR-008
def test_apply_coupon_normalizes_code_and_discounts(now, buyer):
    sku = make_sku(price=4000, stock=5)
    make_coupon("WELCOME-500", value=500, minimum=3000)
    services.add_item(buyer.pk, sku_id=sku.pk, quantity=1)
    snapshot = services.apply_coupon(buyer.pk, coupon_code="  welcome-500 ")
    assert snapshot.coupon.code == "WELCOME-500"
    assert snapshot.coupon.applicable is True
    assert snapshot.breakdown.discount_amount == 500
    assert snapshot.breakdown.discounted_subtotal == 3500


# trace: FR-024, ADDR-008
@pytest.mark.parametrize(
    "code",
    ["", "   ", "A" * 21, "ABC_1", "ABC 1", "ｗｅｌｃｏｍｅ", "stra\u00dfe", "\ufb01ne", 123, None],
)
def test_apply_coupon_invalid_codes_are_validation_errors(now, buyer, code):
    # E-024-03：英大文字・数字・ハイフン以外（ß・合字は英字ではない）、未入力、21文字以上
    with pytest.raises(ValidationFailed) as error:
        services.apply_coupon(buyer.pk, coupon_code=code)
    assert _fields(error.value) == ["coupon_code"]


# trace: FR-024, ADDR-008
def test_apply_coupon_code_of_twenty_characters_is_accepted(now, buyer):
    make_coupon("A" * 20)
    services.add_item(buyer.pk, sku_id=make_sku(price=1000).pk, quantity=1)
    assert services.apply_coupon(buyer.pk, coupon_code="a" * 20).coupon.code == "A" * 20


# trace: FR-024, ADDR-008
def test_apply_coupon_to_empty_or_missing_cart(now, buyer):
    make_coupon("EMPTY")
    with pytest.raises(BusinessError) as missing:
        services.apply_coupon(buyer.pk, coupon_code="EMPTY")
    assert missing.value.code == ErrorCode.CART_EMPTY
    assert not Cart.objects.exists()
    services.view_cart(buyer.pk)
    with pytest.raises(BusinessError) as empty:
        services.apply_coupon(buyer.pk, coupon_code="EMPTY")
    assert empty.value.code == ErrorCode.CART_EMPTY


# trace: FR-024, ADDR-008
@pytest.mark.parametrize("second_code", ["FIRST", "SECOND"])
def test_second_coupon_is_rejected_and_first_kept(now, buyer, second_code):
    make_coupon("FIRST")
    make_coupon("SECOND")
    services.add_item(buyer.pk, sku_id=make_sku(price=1000).pk, quantity=1)
    services.apply_coupon(buyer.pk, coupon_code="FIRST")
    with pytest.raises(BusinessError) as error:
        services.apply_coupon(buyer.pk, coupon_code=second_code)
    assert error.value.code == ErrorCode.COUPON_ALREADY_APPLIED
    assert error.value.context == {"applied_coupon_code": "FIRST"}
    assert Cart.objects.get(user=buyer).coupon.code == "FIRST"


# trace: FR-024, ADDR-008
def test_unknown_coupon(now, buyer):
    services.add_item(buyer.pk, sku_id=make_sku(price=1000).pk, quantity=1)
    with pytest.raises(BusinessError) as error:
        services.apply_coupon(buyer.pk, coupon_code="NOPE")
    assert error.value.code == ErrorCode.COUPON_NOT_FOUND


# trace: FR-024, ADDR-006, ADDR-008
@pytest.mark.parametrize(
    ("offset_from_start", "code"),
    [(timedelta(seconds=-1), ErrorCode.COUPON_NOT_YET_VALID), (timedelta(0), None)],
)
def test_coupon_start_boundary(test_support, buyer, offset_from_start, code):
    start = BASE_TIME + timedelta(days=1)
    make_coupon("START", valid_from=start, valid_to=start + timedelta(days=1))
    test_support.set_now(BASE_TIME)
    services.add_item(buyer.pk, sku_id=make_sku(price=1000).pk, quantity=1)
    test_support.set_now(start + offset_from_start)
    if code:
        with pytest.raises(BusinessError) as error:
            services.apply_coupon(buyer.pk, coupon_code="START")
        assert error.value.code == code
        assert error.value.context == {"valid_from": "2027-04-02T10:00:00+09:00", "valid_to": "2027-04-03T10:00:00+09:00"}
    else:
        assert services.apply_coupon(buyer.pk, coupon_code="START").coupon.applicable is True


# trace: FR-024, ADDR-006, ADDR-008
@pytest.mark.parametrize(
    ("offset_from_end", "code"),
    [(timedelta(0), None), (timedelta(microseconds=999999), None), (timedelta(seconds=1), ErrorCode.COUPON_EXPIRED)],
)
def test_coupon_end_boundary(test_support, buyer, offset_from_end, code):
    end = BASE_TIME + timedelta(hours=1)
    make_coupon("END", valid_from=BASE_TIME - timedelta(days=1), valid_to=end)
    test_support.set_now(BASE_TIME)
    services.add_item(buyer.pk, sku_id=make_sku(price=1000).pk, quantity=1)
    test_support.set_now(end + offset_from_end)
    if code:
        with pytest.raises(BusinessError) as error:
            services.apply_coupon(buyer.pk, coupon_code="END")
        assert error.value.code == code
    else:
        assert services.apply_coupon(buyer.pk, coupon_code="END").coupon.code == "END"


# trace: FR-024, ADDR-008
@pytest.mark.parametrize(("price", "ok"), [(2999, False), (3000, True)])
def test_coupon_minimum_purchase_boundary(now, buyer, price, ok):
    # 例：最低購入金額3,000円で小計2,999円→E-024-09、小計3,000円→適用
    make_coupon("MIN3000", discount_type=DiscountType.PERCENTAGE, value=10, minimum=3000)
    services.add_item(buyer.pk, sku_id=make_sku(price=price).pk, quantity=1)
    if ok:
        assert services.apply_coupon(buyer.pk, coupon_code="MIN3000").breakdown.discount_amount == 300
    else:
        with pytest.raises(BusinessError) as error:
            services.apply_coupon(buyer.pk, coupon_code="MIN3000")
        assert error.value.code == ErrorCode.MINIMUM_PURCHASE_NOT_MET
        assert error.value.context == {"min_purchase_amount": 3000, "subtotal": 2999}
        assert Cart.objects.get(user=buyer).coupon_id is None


# trace: FR-025, ADDR-003
def test_remove_coupon_detaches_and_creates_cart_when_missing(now, buyer):
    assert services.remove_coupon(buyer.pk).coupon is None
    assert Cart.objects.filter(user=buyer, status=CartStatus.ACTIVE).count() == 1
    make_coupon("DETACH")
    services.add_item(buyer.pk, sku_id=make_sku(price=1000).pk, quantity=1)
    services.apply_coupon(buyer.pk, coupon_code="DETACH")
    snapshot = services.remove_coupon(buyer.pk)
    assert snapshot.coupon is None
    assert snapshot.breakdown.discount_amount == 0
    assert services.remove_coupon(buyer.pk).coupon is None


# trace: FR-020, FR-026, ADDR-006
def test_applied_coupon_becomes_inapplicable_after_expiry_without_being_removed(test_support, buyer):
    test_support.set_now(BASE_TIME)
    make_coupon("EXPIRE", valid_to=BASE_TIME + timedelta(minutes=1))
    services.add_item(buyer.pk, sku_id=make_sku(price=1000).pk, quantity=1)
    services.apply_coupon(buyer.pk, coupon_code="EXPIRE")
    test_support.set_now(BASE_TIME + timedelta(minutes=2))
    snapshot = services.view_cart(buyer.pk)
    assert snapshot.coupon.code == "EXPIRE"
    assert snapshot.coupon.applicable is False
    assert snapshot.coupon.inapplicable_reason == pricing.REASON_EXPIRED
    assert snapshot.breakdown.discount_amount == 0


# trace: FR-020, ADDR-011
def test_header_total_quantity_does_not_create_cart(now, buyer):
    assert services.header_total_quantity(buyer.pk) == 0
    assert not Cart.objects.exists()
    services.add_item(buyer.pk, sku_id=make_sku().pk, quantity=2)
    services.add_item(buyer.pk, sku_id=make_sku().pk, quantity=3)
    assert services.header_total_quantity(buyer.pk) == 5
