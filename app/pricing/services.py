# trace: ADDR-007, ADDR-006
"""注文金額計算・クーポン判定の業務ルール（FR-026。ADDR-007：モデルを持たない純粋な関数）。

カート照会（FR-020〜FR-025）と注文確定（FR-030）が同じ関数を使う。処理時刻は呼出し元が現在日時取得点から得て
引数で渡す（ADDR-006）。金額は整数円、各計算段階で1円未満切り捨て（CMN-30、CMN-31）。
"""
from dataclasses import dataclass

from catalog.choices import DiscountType

TAX_RATE_PERCENT = 10
SHIPPING_FREE_THRESHOLD = 5000
SHIPPING_FEE = 500

# 適用不可理由（ADDR-008 inapplicable_reason の値）
REASON_NOT_YET_VALID = "not_yet_valid"
REASON_EXPIRED = "expired"
REASON_MINIMUM_PURCHASE_NOT_MET = "minimum_purchase_not_met"
REASON_CART_EMPTY = "cart_empty"


# trace: ADDR-007
@dataclass(frozen=True)
class CouponTerms:
    discount_type: str
    discount_value: int
    min_purchase_amount: int
    valid_from: object
    valid_to: object


# trace: ADDR-007
@dataclass(frozen=True)
class Breakdown:
    subtotal: int
    discount_amount: int
    discounted_subtotal: int
    shipping_fee: int
    tax_amount: int
    total_amount: int
    total_quantity: int
    coupon_applicable: bool | None
    inapplicable_reason: str | None


# trace: ADDR-007
def price_including_tax(price):
    """税込価格＝税抜価格×110÷100 の1円未満切り捨て（DCN-11）。"""
    return price * (100 + TAX_RATE_PERCENT) // 100


# trace: ADDR-007, ADDR-006
def coupon_period_problem(coupon, at):
    """有効開始日時 ≦ 処理時刻（秒） ≦ 有効終了日時 の判定。違反の理由（なければ None）。"""
    at = at.replace(microsecond=0)
    if at < coupon.valid_from:
        return REASON_NOT_YET_VALID
    if at > coupon.valid_to:
        return REASON_EXPIRED
    return None


# trace: ADDR-007
def subtotal_of(lines):
    """小計＝Σ（税抜価格×数量）。lines は (税抜単価, 数量) の並び。"""
    return sum(unit_price * quantity for unit_price, quantity in lines)


# trace: ADDR-007
def discount_of(coupon, subtotal):
    """割引額。定額は min（割引値, 小計）、定率は小計×割引率÷100 の1円未満切り捨て。"""
    if coupon.discount_type == DiscountType.FIXED_AMOUNT:
        return min(coupon.discount_value, subtotal)
    return subtotal * coupon.discount_value // 100


# trace: ADDR-007, ADDR-006
def calculate(lines, coupon, at):
    """FR-026 手順1〜8。lines は (税抜単価, 数量) の並び、coupon は CouponTerms または None。"""
    lines = list(lines)
    total_quantity = sum(quantity for _, quantity in lines)
    if not lines:
        return Breakdown(0, 0, 0, 0, 0, 0, 0, False if coupon else None, REASON_CART_EMPTY if coupon else None)
    subtotal = subtotal_of(lines)
    discount = 0
    applicable = None
    reason = None
    if coupon is not None:
        reason = coupon_period_problem(coupon, at)
        if reason is None and subtotal < coupon.min_purchase_amount:
            reason = REASON_MINIMUM_PURCHASE_NOT_MET
        if reason is None:
            discount = discount_of(coupon, subtotal)
            applicable = True
        else:
            applicable = False
    discounted = subtotal - discount
    shipping = 0 if discounted >= SHIPPING_FREE_THRESHOLD else SHIPPING_FEE
    tax = (discounted + shipping) * TAX_RATE_PERCENT // 100
    return Breakdown(
        subtotal=subtotal,
        discount_amount=discount,
        discounted_subtotal=discounted,
        shipping_fee=shipping,
        tax_amount=tax,
        total_amount=discounted + shipping + tax,
        total_quantity=total_quantity,
        coupon_applicable=applicable,
        inapplicable_reason=reason,
    )
