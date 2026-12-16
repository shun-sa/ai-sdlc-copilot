# trace: ADDR-003, ADDR-006, ADDR-007, ADDR-008, ADDR-011, ADDR-012, ENT-008, ENT-009
"""カートの業務サービス（FR-020〜FR-025。金額内訳・適用可否は FR-026 の pricing を使う）。

各トランザクションは「共有勧告ロック（ADDR-011）→利用者行（ADDR-003）」の順にロックしてから判定・更新する。
利用中カートを作成するのはカート照会・明細追加・クーポン解除だけ（ST-CART-01）。
"""
from dataclasses import dataclass

from django.db import transaction

from accounts.services import current_user
from cart.choices import CartStatus
from cart.models import Cart, CartItem
from catalog.models import Coupon, Sku
from common import clock, values
from common.errors import BusinessError, ErrorCode, FieldErrors, NotFoundError
from common.locking import acquire_shared
from pricing import services as pricing

MAX_QUANTITY_PER_SKU = 10
COUPON_CODE_MAX_LENGTH = 20
_COUPON_CODE_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-")
# FR-024 手順3「英字を大文字に変換」：半角英小文字（a〜z）だけを英大文字へ変換する。
# str.upper() は「ß」→「SS」・合字「ﬁ」→「FI」のように英字以外を英大文字へ変えるため使わない（E-024-03 の判定を保つ）。
_ASCII_UPPER = str.maketrans("abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ")


# trace: ENT-009
@dataclass(frozen=True)
class CartLine:
    cart_item_id: int
    sku_id: int
    sku: str
    product_id: int
    product_name: str
    spec_name: str
    unit_price: int
    quantity: int
    line_amount: int
    stock_quantity: int


# trace: ENT-008
@dataclass(frozen=True)
class CartCoupon:
    code: str
    name: str
    discount_type: str
    discount_value: int
    min_purchase_amount: int
    valid_from: object
    valid_to: object
    applicable: bool
    inapplicable_reason: str | None


# trace: ENT-008, ADDR-007
@dataclass(frozen=True)
class CartSnapshot:
    items: list
    coupon: CartCoupon | None
    breakdown: pricing.Breakdown

    @property
    def total_quantity(self):
        return self.breakdown.total_quantity


# trace: ADDR-007
def coupon_terms(coupon):
    return pricing.CouponTerms(
        discount_type=coupon.discount_type,
        discount_value=coupon.discount_value,
        min_purchase_amount=coupon.min_purchase_amount,
        valid_from=coupon.valid_from,
        valid_to=coupon.valid_to,
    )


# trace: ENT-009, ADDR-012
def ordered_items(cart):
    """カートへ追加した順（追加日時、識別子の昇順）の明細。"""
    return list(
        CartItem.objects.filter(cart=cart).select_related("sku__product").order_by("added_at", "id")
    )


# trace: ENT-008, ENT-009, ADDR-007
def snapshot(cart, at):
    """カート表現の元になる内容（現在の税抜価格・在庫数量で算出。FR-020 6.8.5）。"""
    items = ordered_items(cart) if cart is not None else []
    lines = [
        CartLine(
            cart_item_id=item.pk,
            sku_id=item.sku_id,
            sku=item.sku.sku,
            product_id=item.sku.product_id,
            product_name=item.sku.product.name,
            spec_name=item.sku.spec_name,
            unit_price=item.sku.price,
            quantity=item.quantity,
            line_amount=item.sku.price * item.quantity,
            stock_quantity=item.sku.stock_quantity,
        )
        for item in items
    ]
    coupon = cart.coupon if cart is not None else None
    terms = coupon_terms(coupon) if coupon is not None else None
    breakdown = pricing.calculate([(line.unit_price, line.quantity) for line in lines], terms, at)
    cart_coupon = None
    if coupon is not None:
        cart_coupon = CartCoupon(
            code=coupon.code,
            name=coupon.name,
            discount_type=coupon.discount_type,
            discount_value=coupon.discount_value,
            min_purchase_amount=coupon.min_purchase_amount,
            valid_from=coupon.valid_from,
            valid_to=coupon.valid_to,
            applicable=bool(breakdown.coupon_applicable),
            inapplicable_reason=breakdown.inapplicable_reason,
        )
    return CartSnapshot(items=lines, coupon=cart_coupon, breakdown=breakdown)


# trace: ENT-008, ADDR-003
def find_active_cart(user_id):
    return Cart.objects.filter(user_id=user_id, status=CartStatus.ACTIVE).select_related("coupon").first()


# trace: ENT-008, ADDR-003
def _get_or_create_active_cart(user_id, now):
    cart = find_active_cart(user_id)
    if cart is None:
        cart = Cart.objects.create(user_id=user_id, status=CartStatus.ACTIVE, created_at=now, updated_at=now)
    return cart


# trace: ADDR-003, ADDR-011
def _lock_buyer(user_id):
    acquire_shared()
    return current_user(user_id, for_update=True)


# trace: ADDR-008
def _quantity_value(raw, errors):
    value = values.json_int(raw)
    if value is None:
        errors.add("quantity", "数量を入力してください。")
        return None
    if values.is_invalid(value) or value < 1:
        errors.add("quantity", "数量は1以上の整数で指定してください。")
        return None
    return value


# trace: ADDR-008
def quantity_limit_error(sku_id, current_quantity, requested_quantity):
    return BusinessError(
        ErrorCode.QUANTITY_LIMIT_EXCEEDED,
        context={
            "sku_id": sku_id,
            "max_quantity": MAX_QUANTITY_PER_SKU,
            "current_quantity": current_quantity,
            "requested_quantity": requested_quantity,
        },
    )


# trace: ADDR-008
def insufficient_stock_error(entries):
    """entries は (sku_id, sku, requested_quantity, stock_quantity) の並び（追加した順）。"""
    return BusinessError(
        ErrorCode.INSUFFICIENT_STOCK,
        context={
            "items": [
                {"sku_id": sku_id, "sku": sku, "requested_quantity": requested, "stock_quantity": stock}
                for sku_id, sku, requested, stock in entries
            ]
        },
    )


# trace: ADDR-003, ADDR-011
def view_cart(user_id):
    """FR-020 カート照会。利用中カートがない場合は明細0件・クーポンなしの利用中カートを1件作成する。"""
    with transaction.atomic():
        _lock_buyer(user_id)
        now = clock.now_seconds()
        cart = _get_or_create_active_cart(user_id, now)
        return snapshot(cart, now)


# trace: ADDR-011, ENT-008
def header_total_quantity(user_id):
    """画面の共通表示（UI-05）のカート合計点数。照会だけでカートを作成しない。"""
    with transaction.atomic():
        acquire_shared()
        cart = find_active_cart(user_id)
        if cart is None:
            return 0
        return sum(CartItem.objects.filter(cart=cart).values_list("quantity", flat=True))


# trace: ADDR-003, ADDR-008, ADDR-011
def add_item(user_id, *, sku_id, quantity):
    """FR-021 カート明細追加（同一在庫単位は合算。合算数量10個以下かつ在庫数量以下）。在庫は引き当てない。"""
    errors = FieldErrors()
    sku_value = values.json_int(sku_id)
    if sku_value is None:
        errors.add("sku_id", "在庫単位IDを入力してください。")
    elif values.is_invalid(sku_value):
        errors.add("sku_id", "在庫単位IDは整数で指定してください。")
    quantity_value = _quantity_value(quantity, errors)
    errors.raise_if_any()

    with transaction.atomic():
        _lock_buyer(user_id)
        now = clock.now_seconds()
        identifier = values.identifier(sku_value)
        sku = Sku.objects.select_related("product").filter(pk=identifier).first() if identifier else None
        if sku is None or not sku.product.is_published:
            raise NotFoundError(message="指定した商品の規格が見つかりません。")
        cart = _get_or_create_active_cart(user_id, now)
        item = CartItem.objects.filter(cart=cart, sku=sku).first()
        current_quantity = item.quantity if item is not None else 0
        combined = current_quantity + quantity_value
        if combined > MAX_QUANTITY_PER_SKU:
            raise quantity_limit_error(sku.pk, current_quantity, combined)
        if combined > sku.stock_quantity:
            raise insufficient_stock_error([(sku.pk, sku.sku, combined, sku.stock_quantity)])
        if item is None:
            CartItem.objects.create(cart=cart, sku=sku, quantity=combined, added_at=now)
        else:
            item.quantity = combined
            item.save(update_fields=["quantity"])
        cart.updated_at = now
        cart.save(update_fields=["updated_at"])
        return snapshot(cart, now)


# trace: ADDR-003, ADDR-008, ADDR-011
def _locked_item(user_id, cart_item_id):
    """ログイン中の購入者の利用中カートの明細（他の購入者・注文済・削除済み・カートなしは対象なし）。"""
    identifier = values.identifier(cart_item_id)
    cart = find_active_cart(user_id)
    item = None
    if identifier is not None and cart is not None:
        item = CartItem.objects.select_related("sku").filter(pk=identifier, cart=cart).first()
    if item is None:
        raise NotFoundError(message="指定したカート明細が見つかりません。")
    return cart, item


# trace: ADDR-003, ADDR-008, ADDR-011
def change_quantity(user_id, cart_item_id, *, quantity):
    """FR-022 カート明細数量変更（変更後の数量10個以下かつ在庫数量以下）。カートを作成しない。"""
    errors = FieldErrors()
    quantity_value = _quantity_value(quantity, errors)
    errors.raise_if_any()
    with transaction.atomic():
        _lock_buyer(user_id)
        now = clock.now_seconds()
        cart, item = _locked_item(user_id, cart_item_id)
        if quantity_value > MAX_QUANTITY_PER_SKU:
            raise quantity_limit_error(item.sku_id, item.quantity, quantity_value)
        if quantity_value > item.sku.stock_quantity:
            raise insufficient_stock_error([(item.sku_id, item.sku.sku, quantity_value, item.sku.stock_quantity)])
        item.quantity = quantity_value
        item.save(update_fields=["quantity"])
        cart.updated_at = now
        cart.save(update_fields=["updated_at"])
        return snapshot(cart, now)


# trace: ADDR-003, ADDR-008, ADDR-011
def remove_item(user_id, cart_item_id):
    """FR-023 カート明細削除（クーポンの適用は変更しない）。"""
    with transaction.atomic():
        _lock_buyer(user_id)
        now = clock.now_seconds()
        cart, item = _locked_item(user_id, cart_item_id)
        item.delete()
        cart.updated_at = now
        cart.save(update_fields=["updated_at"])
        return snapshot(cart, now)


# trace: ADDR-008
def normalize_coupon_code(raw, errors):
    value = values.text(raw)
    if values.is_invalid(value):
        errors.add("coupon_code", values.invalid_reason(value, "クーポンコードは文字列で指定してください。"))
        return None
    value = (value or "").translate(_ASCII_UPPER)
    if not value or len(value) > COUPON_CODE_MAX_LENGTH or any(ch not in _COUPON_CODE_CHARS for ch in value):
        errors.add("coupon_code", "クーポンコードは英字・数字・ハイフンの20文字以内で指定してください。")
        return None
    return value


# trace: ADDR-003, ADDR-008, ADDR-011, ADDR-006
def apply_coupon(user_id, *, coupon_code):
    """FR-024 クーポン適用（1カートにつき1枚。差し替えは先に解除）。カートを作成しない。"""
    errors = FieldErrors()
    code = normalize_coupon_code(coupon_code, errors)
    errors.raise_if_any()
    with transaction.atomic():
        _lock_buyer(user_id)
        now = clock.now_seconds()
        cart = find_active_cart(user_id)
        if cart is None or not CartItem.objects.filter(cart=cart).exists():
            raise BusinessError(ErrorCode.CART_EMPTY, message="カートに商品がないため、クーポンを適用できません。")
        if cart.coupon_id is not None:
            raise BusinessError(ErrorCode.COUPON_ALREADY_APPLIED, context={"applied_coupon_code": cart.coupon.code})
        coupon = Coupon.objects.filter(code=code).first()
        if coupon is None:
            raise BusinessError(ErrorCode.COUPON_NOT_FOUND)
        period_problem = pricing.coupon_period_problem(coupon_terms(coupon), now)
        period_context = {"valid_from": values.iso_datetime(coupon.valid_from),
                          "valid_to": values.iso_datetime(coupon.valid_to)}
        if period_problem == pricing.REASON_NOT_YET_VALID:
            raise BusinessError(ErrorCode.COUPON_NOT_YET_VALID, context=period_context)
        if period_problem == pricing.REASON_EXPIRED:
            raise BusinessError(ErrorCode.COUPON_EXPIRED, context=period_context)
        subtotal = pricing.subtotal_of((item.sku.price, item.quantity) for item in ordered_items(cart))
        if subtotal < coupon.min_purchase_amount:
            raise BusinessError(ErrorCode.MINIMUM_PURCHASE_NOT_MET,
                                context={"min_purchase_amount": coupon.min_purchase_amount, "subtotal": subtotal})
        cart.coupon = coupon
        cart.updated_at = now
        cart.save(update_fields=["coupon", "updated_at"])
        return snapshot(cart, now)


# trace: ADDR-003, ADDR-011
def remove_coupon(user_id):
    """FR-025 クーポン解除。利用中カートがない場合は作成する。未適用なら変更しない。"""
    with transaction.atomic():
        _lock_buyer(user_id)
        now = clock.now_seconds()
        cart = _get_or_create_active_cart(user_id, now)
        if cart.coupon_id is not None:
            cart.coupon = None
            cart.updated_at = now
            cart.save(update_fields=["coupon", "updated_at"])
        return snapshot(cart, now)
