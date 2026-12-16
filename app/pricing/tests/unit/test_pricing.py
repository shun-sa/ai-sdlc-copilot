# trace: FR-026, ADDR-007, ADDR-006
"""FR-026 注文金額計算（6.14.4 手順1〜8）の単体テスト。期待値は要件の計算式・例から導出する。"""
from datetime import timedelta

import pytest

from catalog.choices import DiscountType
from common.tests.unit._helpers import BASE_TIME
from pricing import services as pricing


# trace: FR-026, ADDR-007
def _terms(discount_type=DiscountType.FIXED_AMOUNT, value=500, minimum=0, start=None, end=None):
    return pricing.CouponTerms(discount_type=discount_type, discount_value=value, min_purchase_amount=minimum,
                               valid_from=start or BASE_TIME - timedelta(days=1),
                               valid_to=end or BASE_TIME + timedelta(days=1))


# trace: FR-026, ADDR-007
def test_subtotal_tax_shipping_total_without_coupon():
    # 小計 1,000×2＋1,500×1＝3,500（5,000円未満なので送料500）、税＝(3,500＋500)×10÷100＝400
    result = pricing.calculate([(1000, 2), (1500, 1)], None, BASE_TIME)
    assert result.subtotal == 3500
    assert result.discount_amount == 0
    assert result.discounted_subtotal == 3500
    assert result.shipping_fee == 500
    assert result.tax_amount == 400
    assert result.total_amount == 4400
    assert result.total_quantity == 3
    assert result.coupon_applicable is None
    assert result.inapplicable_reason is None


# trace: FR-026, ADDR-007
@pytest.mark.parametrize(
    ("subtotal", "shipping"),
    [(4999, 500), (5000, 0), (5001, 0)],
)
def test_shipping_fee_boundary_at_5000(subtotal, shipping):
    # 手順6：割引後小計が5,000円以上は0円、5,000円未満は500円
    result = pricing.calculate([(subtotal, 1)], None, BASE_TIME)
    assert result.shipping_fee == shipping
    assert result.tax_amount == (subtotal + shipping) * 10 // 100


# trace: FR-026, ADDR-007
def test_tax_is_truncated_below_one_yen():
    # 手順7：（割引後小計＋送料）×10÷100 の1円未満切り捨て。1,239＋500＝1,739 → 173.9 → 173
    result = pricing.calculate([(1239, 1)], None, BASE_TIME)
    assert result.tax_amount == 173
    assert result.total_amount == 1239 + 500 + 173


# trace: FR-026, ADDR-007
def test_fixed_amount_discount_is_capped_by_subtotal():
    # 手順4：定額＝min（割引値, 小計）。割引後小計は0円未満にならない（手順5）
    result = pricing.calculate([(300, 1)], _terms(value=500), BASE_TIME)
    assert result.discount_amount == 300
    assert result.discounted_subtotal == 0
    assert result.shipping_fee == 500
    assert result.coupon_applicable is True
    assert result.inapplicable_reason is None


# trace: FR-026, ADDR-007
def test_fixed_amount_discount_below_subtotal():
    result = pricing.calculate([(6000, 1)], _terms(value=1500), BASE_TIME)
    assert result.discount_amount == 1500
    assert result.discounted_subtotal == 4500
    # 割引後小計で送料を判定する（4,500 < 5,000）
    assert result.shipping_fee == 500
    assert result.tax_amount == (4500 + 500) // 10


# trace: FR-026, ADDR-007
def test_percentage_discount_is_truncated_below_one_yen():
    # 定率＝小計×割引率÷100 の1円未満切り捨て：1,999×15÷100＝299.85 → 299
    result = pricing.calculate([(1999, 1)], _terms(DiscountType.PERCENTAGE, value=15), BASE_TIME)
    assert result.discount_amount == 299
    assert result.discounted_subtotal == 1700


# trace: FR-026, ADDR-007
def test_percentage_discount_of_100_percent():
    result = pricing.calculate([(2000, 1)], _terms(DiscountType.PERCENTAGE, value=100), BASE_TIME)
    assert result.discount_amount == 2000
    assert result.discounted_subtotal == 0


# trace: FR-026, ADDR-007, ADDR-006
@pytest.mark.parametrize(
    ("offset", "reason"),
    [
        (timedelta(seconds=-1), pricing.REASON_NOT_YET_VALID),
        (timedelta(0), None),
    ],
)
def test_coupon_valid_from_boundary_is_inclusive(offset, reason):
    # 手順3①：有効開始日時≦計算時刻（両端を含む）
    terms = _terms(start=BASE_TIME, end=BASE_TIME + timedelta(days=1))
    result = pricing.calculate([(1000, 1)], terms, BASE_TIME + offset)
    assert result.inapplicable_reason == reason
    assert result.coupon_applicable is (reason is None)
    assert result.discount_amount == (0 if reason else 500)


# trace: FR-026, ADDR-007, ADDR-006
@pytest.mark.parametrize(
    ("offset", "reason"),
    [
        (timedelta(0), None),
        (timedelta(seconds=1), pricing.REASON_EXPIRED),
    ],
)
def test_coupon_valid_to_boundary_is_inclusive(offset, reason):
    # 手順3①：計算時刻≦有効終了日時（両端を含む）。終了ちょうどは有効、1秒後は有効期間終了
    terms = _terms(start=BASE_TIME - timedelta(days=1), end=BASE_TIME)
    result = pricing.calculate([(1000, 1)], terms, BASE_TIME + offset)
    assert result.inapplicable_reason == reason
    assert result.discount_amount == (0 if reason else 500)


# trace: FR-026, ADDR-007, ADDR-006
def test_coupon_period_ignores_sub_second_part_of_calculation_time():
    # 秒単位で判定する（CMN-29）。終了日時ちょうど＋0.5秒は終了日時ちょうどとして有効
    terms = _terms(start=BASE_TIME - timedelta(days=1), end=BASE_TIME)
    assert pricing.coupon_period_problem(terms, BASE_TIME + timedelta(microseconds=500000)) is None


# trace: FR-026, ADDR-007
@pytest.mark.parametrize(
    ("subtotal", "reason"),
    [(2999, pricing.REASON_MINIMUM_PURCHASE_NOT_MET), (3000, None), (3001, None)],
)
def test_minimum_purchase_boundary(subtotal, reason):
    # 手順3②：小計≧最低購入金額。例：最低購入金額3,000円で小計2,999円→不可、3,000円→可
    result = pricing.calculate([(subtotal, 1)], _terms(value=100, minimum=3000), BASE_TIME)
    assert result.inapplicable_reason == reason
    assert result.discount_amount == (0 if reason else 100)


# trace: FR-026, ADDR-007, ADDR-006
def test_period_is_judged_before_minimum_purchase():
    # ①を先に判定する：有効期間外かつ最低購入金額未満の場合は「有効期間前」
    terms = _terms(minimum=10000, start=BASE_TIME + timedelta(days=1), end=BASE_TIME + timedelta(days=2))
    result = pricing.calculate([(100, 1)], terms, BASE_TIME)
    assert result.inapplicable_reason == pricing.REASON_NOT_YET_VALID


# trace: FR-026, ADDR-007
def test_empty_lines_return_all_zero_and_cart_empty_reason_when_coupon_applied():
    # 手順1：明細0件は全金額0円、クーポン適用中であれば適用不可理由＝カート明細0件
    result = pricing.calculate([], _terms(), BASE_TIME)
    assert (result.subtotal, result.discount_amount, result.discounted_subtotal, result.shipping_fee,
            result.tax_amount, result.total_amount) == (0, 0, 0, 0, 0, 0)
    assert result.coupon_applicable is False
    assert result.inapplicable_reason == pricing.REASON_CART_EMPTY


# trace: FR-026, ADDR-007
def test_empty_lines_without_coupon_have_no_reason():
    result = pricing.calculate([], None, BASE_TIME)
    assert result.total_amount == 0
    assert result.coupon_applicable is None
    assert result.inapplicable_reason is None


# trace: FR-026, ADDR-007
@pytest.mark.parametrize(("price", "expected"), [(1000, 1100), (999, 1098), (1, 1), (0, 0), (9999999, 10999998)])
def test_price_including_tax_truncates(price, expected):
    # 税込価格＝税抜価格×110÷100 の1円未満切り捨て
    assert pricing.price_including_tax(price) == expected
