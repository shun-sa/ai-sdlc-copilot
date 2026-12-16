# trace: ADDR-003, ADDR-004, ADDR-005, ADDR-006, ADDR-008, ADDR-009, ADDR-011, ADDR-012, ENT-010, ENT-011, ENT-012, ENT-013, ENT-014
"""注文・支払の業務サービス（FR-030〜FR-034、FR-041〜FR-045）。

- 各トランザクションは「共有勧告ロック（ADDR-011）→利用者→注文→在庫単位（ID昇順）」の順にロックする（ADDR-003）。
- ロック取得後に判定対象を読み直し、状態不正は INVALID_ORDER_STATUS とする。
- 支払は注文行ロックを保持したまま決済要求（最大10秒）を行い、承認は決済記録・注文・状態履歴を同時に確定し、
  否認・連携エラーは決済記録だけを確定してから業務エラーを返す（ADDR-004）。
- 注文確定の確定時刻は現在日時取得点から1回だけ取得し、クーポン再判定・金額確定・各日時の記録に同じ値を使う（ADDR-006）。
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from django.db import DatabaseError, connection, transaction
from django.db.models import Sum

from accounts.services import current_user
from cart.choices import CartStatus
from cart.services import (
    MAX_QUANTITY_PER_SKU,
    coupon_terms,
    find_active_cart,
    insufficient_stock_error,
    ordered_items,
    quantity_limit_error,
)
from catalog.models import Sku
from common import clock, jsonlog, values
from common.clock import JST
from common.errors import (
    BusinessError,
    ErrorCode,
    FieldErrors,
    NotFoundError,
    PaymentServiceError,
)
from common.locking import acquire_shared
from common.paging import paginate, parse_page
from common.testsupport import FAILURE_POINT_ORDER_AFTER_ORDER, FAILURE_POINT_ORDER_AFTER_STOCK, registry
from orders.choices import OrderStatus
from orders.models import Order, OrderItem, OrderStatusHistory, PaymentRecord, ShippingAddress
from payments.choices import CURRENCY_JPY, MockInstruction, PaymentResult
from payments.gateway import PaymentRequest, payment_caller
from pricing import services as pricing

ORDER_PAGE_SIZE = 20
ORDER_NUMBER_MAX = 99_999_999
ORDER_NUMBER_SEQUENCE = "orders_order_number_seq"
PREFECTURE_CODES = frozenset(f"{number:02d}" for number in range(1, 48))
NAME_MAX_LENGTH = 50
ADDRESS_MAX_LENGTH = 100
TRACKING_MAX_LENGTH = 30
EMAIL_FILTER_MAX_LENGTH = 254

_POSTAL_PATTERN = re.compile(r"[0-9]{7}|[0-9]{3}-[0-9]{4}")
_PHONE_PATTERN = re.compile(r"[0-9-]+")
_TRACKING_PATTERN = re.compile(r"[A-Za-z0-9-]+")
_ORDER_NUMBER_PATTERN = re.compile(r"PO-[0-9]{8}")
_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
TYPE_REASON = "文字列で指定してください。"


# trace: ENT-010, ENT-011, ENT-012, ENT-013, ENT-014
@dataclass
class OrderBundle:
    """注文詳細表現の元になる内容（購入者向け・管理者向けで共通。表現は orders.api が定義する）。"""

    order: Order
    items: list
    address: ShippingAddress
    history: list
    payments: list = field(default_factory=list)

    @property
    def can_pay(self):
        return self.order.status == OrderStatus.CREATED

    @property
    def can_cancel(self):
        return self.order.status in (OrderStatus.CREATED, OrderStatus.PAID)

    @property
    def can_ship(self):
        return self.order.status == OrderStatus.PAID

    @property
    def can_deliver(self):
        return self.order.status == OrderStatus.SHIPPED


# trace: ENT-010, ENT-011, ENT-012, ENT-013, ENT-014, ADDR-012
def _bundle(order, *, include_payments=False):
    """明細は追加した順（並び順属性）、状態履歴・決済記録は（日時、識別子）の昇順（ADDR-012）。"""
    items = list(OrderItem.objects.filter(order=order).order_by("line_no"))
    history = list(OrderStatusHistory.objects.filter(order=order).order_by("changed_at", "id"))
    payments = []
    if include_payments:
        payments = list(PaymentRecord.objects.filter(order=order).order_by("processed_at", "id"))
    address = ShippingAddress.objects.get(order=order)
    return OrderBundle(order=order, items=items, address=address, history=history, payments=payments)


# trace: ENT-014
def _record_history(order, from_status, to_status, changed_at, actor):
    """LOG-07 注文状態履歴（状態の変更ごとに1件）。"""
    OrderStatusHistory.objects.create(
        order=order, from_status=from_status, to_status=to_status, changed_at=changed_at,
        actor_user=actor, actor_role=actor.role,
    )


# trace: ADDR-008
def invalid_status_error(order, message):
    return BusinessError(ErrorCode.INVALID_ORDER_STATUS, message=message, context={"current_status": order.status})


# trace: ADDR-008, ENT-012
def _text_field(errors, name, raw, *, label, max_length, required=True):
    value = values.text(raw)
    if values.is_invalid(value):
        errors.add(name, values.invalid_reason(value, TYPE_REASON))
        return None
    value = value or ""
    if required and value == "":
        errors.add(name, f"{label}を入力してください。")
        return None
    if len(value) > max_length:
        errors.add(name, f"{label}は{max_length}文字以内で入力してください。")
        return None
    return value


# trace: ADDR-008, ENT-012
def validate_shipping(payload):
    """FR-030 手順3：配送先の全項目を判定する（不備は全項目まとめて入力エラー）。正規化後の値を返す。"""
    errors = FieldErrors()
    recipient = _text_field(errors, "recipient_name", payload.get("recipient_name"), label="受取人氏名",
                            max_length=NAME_MAX_LENGTH)
    postal = values.text(payload.get("postal_code"))
    if values.is_invalid(postal):
        errors.add("postal_code", values.invalid_reason(postal, TYPE_REASON))
        postal = None
    elif not postal:
        errors.add("postal_code", "郵便番号を入力してください。")
        postal = None
    elif not _POSTAL_PATTERN.fullmatch(postal):
        errors.add("postal_code", "郵便番号は「1234567」または「123-4567」の形式で入力してください。")
        postal = None
    prefecture = values.text(payload.get("prefecture"))
    if values.is_invalid(prefecture):
        errors.add("prefecture", values.invalid_reason(prefecture, TYPE_REASON))
    elif prefecture not in PREFECTURE_CODES:
        errors.add("prefecture", "都道府県を47都道府県から選択してください。")
    address1 = _text_field(errors, "address1", payload.get("address1"), label="住所1（市区町村・番地）",
                           max_length=ADDRESS_MAX_LENGTH)
    address2 = _text_field(errors, "address2", payload.get("address2"), label="住所2（建物名・部屋番号）",
                           max_length=ADDRESS_MAX_LENGTH, required=False)
    phone = values.text(payload.get("phone_number"))
    if values.is_invalid(phone):
        errors.add("phone_number", values.invalid_reason(phone, TYPE_REASON))
        phone = None
    elif not phone:
        errors.add("phone_number", "電話番号を入力してください。")
        phone = None
    else:
        digits = phone.replace("-", "")
        if not _PHONE_PATTERN.fullmatch(phone) or len(digits) not in (10, 11):
            errors.add("phone_number", "電話番号は半角数字とハイフンで、数字10桁または11桁で入力してください。")
            phone = None
    errors.raise_if_any()
    return {
        "recipient_name": recipient,
        "postal_code": postal.replace("-", ""),
        "prefecture": prefecture,
        "address1": address1,
        "address2": address2 or None,
        "phone_number": phone.replace("-", ""),
    }


# trace: ADDR-012
def _next_order_number():
    """注文番号は専用シーケンスの値を PO-＋8桁ゼロ埋めで表す（確定の順に大きく、欠番は許容。ADDR-012）。"""
    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval(%s)", [ORDER_NUMBER_SEQUENCE])
        number = cursor.fetchone()[0]
    if number > ORDER_NUMBER_MAX:
        raise DatabaseError("order number sequence exhausted")
    return f"PO-{number:08d}"


# trace: ADDR-006
def _failure_point(name):
    """注文確定途中の障害の差込み点（試験支援が有効で、試験で有効にした点だけ。ADDR-006）。"""
    if registry.failure_point_active(name):
        raise DatabaseError("injected failure")


# trace: ADDR-003, ADDR-006, ADDR-008, ADDR-011, ADDR-012, ENT-010, ENT-011, ENT-012, ENT-014
def place_order(user_id, shipping):
    """FR-030 注文確定。全明細の在庫を一括で引き当て、注文・明細・配送先・状態履歴を作成し、カートを注文済にする。"""
    address = validate_shipping(shipping)
    with transaction.atomic():
        acquire_shared()
        buyer = current_user(user_id, for_update=True)
        confirmed_at = clock.now_seconds()
        cart = find_active_cart(user_id)
        items = ordered_items(cart) if cart is not None else []
        if not items:
            raise BusinessError(ErrorCode.CART_EMPTY, message="カートに商品がないため、注文を確定できません。")
        skus = {
            sku.pk: sku
            for sku in Sku.objects.select_for_update(of=("self",)).select_related("product")
            .filter(pk__in=[item.sku_id for item in items]).order_by("id")
        }
        unavailable = [item.sku_id for item in items if not skus[item.sku_id].product.is_published]
        if unavailable:
            raise BusinessError(ErrorCode.PRODUCT_NOT_AVAILABLE, context={"sku_ids": unavailable})
        for item in items:
            if item.quantity > MAX_QUANTITY_PER_SKU:
                raise quantity_limit_error(item.sku_id, item.quantity, item.quantity)
        lines = [(skus[item.sku_id].price, item.quantity) for item in items]
        coupon = cart.coupon
        terms = coupon_terms(coupon) if coupon is not None else None
        if terms is not None:
            problem = pricing.coupon_period_problem(terms, confirmed_at)
            period = {"valid_from": values.iso_datetime(coupon.valid_from),
                      "valid_to": values.iso_datetime(coupon.valid_to)}
            if problem == pricing.REASON_NOT_YET_VALID:
                raise BusinessError(ErrorCode.COUPON_NOT_YET_VALID, context=period)
            if problem == pricing.REASON_EXPIRED:
                raise BusinessError(ErrorCode.COUPON_EXPIRED, context=period)
            subtotal = pricing.subtotal_of(lines)
            if subtotal < coupon.min_purchase_amount:
                raise BusinessError(ErrorCode.MINIMUM_PURCHASE_NOT_MET,
                                    context={"min_purchase_amount": coupon.min_purchase_amount, "subtotal": subtotal})
        shortages = [
            (item.sku_id, skus[item.sku_id].sku, item.quantity, skus[item.sku_id].stock_quantity)
            for item in items
            if item.quantity > skus[item.sku_id].stock_quantity
        ]
        if shortages:
            raise insufficient_stock_error(shortages)

        for item in items:
            sku = skus[item.sku_id]
            sku.stock_quantity -= item.quantity
            sku.updated_at = confirmed_at
            sku.save(update_fields=["stock_quantity", "updated_at"])
        _failure_point(FAILURE_POINT_ORDER_AFTER_STOCK)

        breakdown = pricing.calculate(lines, terms, confirmed_at)
        order = Order.objects.create(
            order_number=_next_order_number(),
            user=buyer,
            status=OrderStatus.CREATED,
            coupon=coupon,
            coupon_code=coupon.code if coupon else None,
            discount_type=coupon.discount_type if coupon else None,
            discount_value=coupon.discount_value if coupon else None,
            subtotal=breakdown.subtotal,
            discount_amount=breakdown.discount_amount,
            discounted_subtotal=breakdown.discounted_subtotal,
            shipping_fee=breakdown.shipping_fee,
            tax_amount=breakdown.tax_amount,
            total_amount=breakdown.total_amount,
            ordered_at=confirmed_at,
        )
        _failure_point(FAILURE_POINT_ORDER_AFTER_ORDER)
        for line_no, item in enumerate(items, start=1):
            sku = skus[item.sku_id]
            OrderItem.objects.create(
                order=order, sku=sku, sku_code=sku.sku, product_name=sku.product.name, spec_name=sku.spec_name,
                unit_price=sku.price, quantity=item.quantity, line_amount=sku.price * item.quantity, line_no=line_no,
            )
        ShippingAddress.objects.create(order=order, **address)
        _record_history(order, None, OrderStatus.CREATED, confirmed_at, buyer)
        cart.status = CartStatus.ORDERED
        cart.ordered_at = confirmed_at
        cart.updated_at = confirmed_at
        cart.save(update_fields=["status", "ordered_at", "updated_at"])
        return _bundle(order)


# trace: ADDR-003, ADDR-011
def _locked_order(order_id, *, owner_id=None):
    """注文行をロックして取得する（購入者は本人の注文だけ。他人の注文は存在しない場合と同じ対象なし）。"""
    identifier = values.identifier(order_id)
    if identifier is None:
        raise NotFoundError(message="指定した注文が見つかりません。")
    queryset = Order.objects.select_for_update(of=("self",)).filter(pk=identifier)
    if owner_id is not None:
        queryset = queryset.filter(user_id=owner_id)
    order = queryset.first()
    if order is None:
        raise NotFoundError(message="指定した注文が見つかりません。")
    return order


# trace: ADDR-004, ADDR-005, ADDR-003, ADDR-008, ADDR-011, ENT-010, ENT-013, ENT-014
def pay(user_id, order_id, *, mock_instruction=None):
    """FR-031 支払（模擬決済）。決済要求は判定を通過した場合だけ1要求につき1回送る（自動再送しない）。"""
    errors = FieldErrors()
    instruction = values.text(mock_instruction)
    if values.is_invalid(instruction):
        errors.add("mock_instruction", "模擬決済指示は approve または decline で指定してください。")
    else:
        instruction = instruction or MockInstruction.APPROVE.value
        if instruction not in MockInstruction.values:
            errors.add("mock_instruction", "模擬決済指示は approve または decline で指定してください。")
    errors.raise_if_any()

    outcome = None
    with transaction.atomic():
        acquire_shared()
        buyer = current_user(user_id)
        order = _locked_order(order_id, owner_id=user_id)
        if order.status != OrderStatus.CREATED:
            raise invalid_status_error(order, "現在の注文状態では支払えません。")
        request = PaymentRequest(order_number=order.order_number, amount=order.total_amount, currency=CURRENCY_JPY,
                                 mock_instruction=instruction)
        outcome = payment_caller().request_payment(request)
        if outcome.result == PaymentResult.APPROVED:
            paid_at = clock.now_seconds()
            PaymentRecord.objects.create(order=order, result=PaymentResult.APPROVED, amount=order.total_amount,
                                         transaction_reference=outcome.transaction_reference,
                                         processed_at=outcome.processed_at)
            order.status = OrderStatus.PAID
            order.paid_at = paid_at
            order.save(update_fields=["status", "paid_at"])
            _record_history(order, OrderStatus.CREATED, OrderStatus.PAID, paid_at, buyer)
            return _bundle(order)
        PaymentRecord.objects.create(order=order, result=outcome.result, amount=order.total_amount,
                                     transaction_reference=None, processed_at=outcome.processed_at)
    # 否認・連携エラーの決済記録を確定した後に業務エラー・外部連携エラーを返す（ADDR-004）
    if outcome.result == PaymentResult.DECLINED:
        raise BusinessError(ErrorCode.PAYMENT_DECLINED)
    jsonlog.error(error_kind=jsonlog.ERROR_KIND_PAYMENT, action="orders.pay")
    raise PaymentServiceError()


# trace: ADDR-008, ADDR-011, ENT-010
def list_my_orders(user_id, *, page=None):
    """FR-032 注文履歴一覧（本人の注文だけ、注文日時降順・同値は注文番号降順、1ページ20件）。"""
    errors = FieldErrors()
    page_value = parse_page(page, errors)
    errors.raise_if_any()
    with transaction.atomic():
        acquire_shared()
        current_user(user_id)
        queryset = (
            Order.objects.filter(user_id=user_id)
            .annotate(total_quantity=Sum("items__quantity"))
            .order_by("-ordered_at", "-order_number")
        )
        return paginate(queryset, page_value, ORDER_PAGE_SIZE)


# trace: ADDR-008, ADDR-011, ENT-010
def get_my_order(user_id, order_id):
    """FR-033 注文詳細（購入者）。他の購入者の注文・解釈できない値は対象なし。"""
    with transaction.atomic():
        acquire_shared()
        current_user(user_id)
        identifier = values.identifier(order_id)
        order = Order.objects.filter(pk=identifier, user_id=user_id).first() if identifier else None
        if order is None:
            raise NotFoundError(message="指定した注文が見つかりません。")
        return _bundle(order)


# trace: ADDR-003, ADDR-004, ENT-010, ENT-014
def _cancel_locked(order, actor, cancelled_at):
    """購入者・管理者のキャンセルで共有する業務ルール（状態判定後に呼ぶ）。在庫戻しは1回に限られる。"""
    previous = order.status
    order.status = OrderStatus.CANCELLED
    order.cancelled_at = cancelled_at
    order.save(update_fields=["status", "cancelled_at"])
    quantities = {}
    for item in OrderItem.objects.filter(order=order):
        quantities[item.sku_id] = quantities.get(item.sku_id, 0) + item.quantity
    for sku in Sku.objects.select_for_update().filter(pk__in=list(quantities)).order_by("id"):
        sku.stock_quantity += quantities[sku.pk]
        sku.updated_at = cancelled_at
        sku.save(update_fields=["stock_quantity", "updated_at"])
    _record_history(order, previous, OrderStatus.CANCELLED, cancelled_at, actor)


# trace: ADDR-003, ADDR-008, ADDR-011, ENT-010
def cancel_my_order(user_id, order_id):
    """FR-034 注文キャンセル（購入者。注文受付・支払済の本人の注文だけ）。決済記録は変更しない。"""
    with transaction.atomic():
        acquire_shared()
        buyer = current_user(user_id)
        order = _locked_order(order_id, owner_id=user_id)
        if order.status not in (OrderStatus.CREATED, OrderStatus.PAID):
            raise invalid_status_error(order, "現在の注文状態ではキャンセルできません。")
        _cancel_locked(order, buyer, clock.now_seconds())
        return _bundle(order)


# trace: ADDR-008
def _parse_date(raw, name, errors):
    value = values.text(raw)
    if values.is_invalid(value):
        errors.add(name, "年月日（YYYY-MM-DD）の形式で指定してください。")
        return None
    if not value:
        return None
    if not _DATE_PATTERN.fullmatch(value):
        errors.add(name, "年月日（YYYY-MM-DD）の形式で実在する日付を指定してください。")
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        errors.add(name, "年月日（YYYY-MM-DD）の形式で実在する日付を指定してください。")
        return None


# trace: ADDR-008, ADDR-009, ADDR-011, ENT-010
def admin_list_orders(user_id, *, order_number=None, statuses=(), ordered_from=None, ordered_to=None, email=None,
                      page=None):
    """FR-041 注文一覧検索（管理者。項目間は「かつ」、注文状態の複数指定は「または」、1ページ20件）。"""
    errors = FieldErrors()
    number = values.text(order_number)
    if values.is_invalid(number):
        errors.add("order_number", "注文番号は「PO-」と数字8桁で指定してください。")
        number = ""
    number = number or ""
    if number and not _ORDER_NUMBER_PATTERN.fullmatch(number):
        errors.add("order_number", "注文番号は「PO-」と数字8桁で指定してください。")
    status_values = []
    for raw in statuses or ():
        value = values.text(raw)
        if values.is_invalid(value):
            errors.add("status", "注文状態に未定義の値があります。")
            continue
        if not value:
            continue
        if value not in OrderStatus.values:
            errors.add("status", "注文状態に未定義の値があります。")
            continue
        if value not in status_values:
            status_values.append(value)
    date_from = _parse_date(ordered_from, "ordered_from", errors)
    date_to = _parse_date(ordered_to, "ordered_to", errors)
    if date_from and date_to and date_from > date_to:
        errors.add("ordered_from", "注文日（開始）が注文日（終了）より後です。")
    email_value = values.text(email)
    if values.is_invalid(email_value):
        errors.add("email", values.invalid_reason(email_value, TYPE_REASON))
        email_value = ""
    email_value = email_value or ""
    if len(email_value) > EMAIL_FILTER_MAX_LENGTH:
        errors.add("email", "メールアドレスは254文字以内で指定してください。")
    page_value = parse_page(page, errors)
    errors.raise_if_any()

    with transaction.atomic():
        acquire_shared()
        current_user(user_id)
        queryset = Order.objects.select_related("user")
        if number:
            queryset = queryset.filter(order_number=number)
        if status_values:
            queryset = queryset.filter(status__in=status_values)
        if date_from:
            queryset = queryset.filter(ordered_at__gte=datetime.combine(date_from, time.min, tzinfo=JST))
        # 注文日（終了）が表現できる最終日（9999-12-31）の場合は翌日を計算できないため、上限の条件を付けない
        # （それ以降の注文日時は存在しない。FR-041 の実在する日付として通常の検索とする。SR-IMPL-008）。
        if date_to and date_to < date.max:
            queryset = queryset.filter(ordered_at__lt=datetime.combine(date_to + timedelta(days=1), time.min,
                                                                       tzinfo=JST))
        if email_value:
            queryset = queryset.filter(user__email__icontains=email_value)
        queryset = queryset.annotate(total_quantity=Sum("items__quantity")).order_by("-ordered_at", "-order_number")
        return paginate(queryset, page_value, ORDER_PAGE_SIZE)


# trace: ADDR-008, ADDR-011, ENT-010, ENT-013
def admin_get_order(user_id, order_id):
    """FR-042 注文詳細（管理者。購入者情報・決済記録を含む）。"""
    with transaction.atomic():
        acquire_shared()
        current_user(user_id)
        identifier = values.identifier(order_id)
        order = Order.objects.select_related("user").filter(pk=identifier).first() if identifier else None
        if order is None:
            raise NotFoundError(message="指定した注文が見つかりません。")
        return _bundle(order, include_payments=True)


# trace: ADDR-003, ADDR-008, ADDR-011, ENT-010, ENT-014
def ship(user_id, order_id, *, tracking_number=None):
    """FR-043 出荷登録（支払済だけ。配送伝票番号は任意で英数字・ハイフン1〜30文字、大文字・小文字は変換しない）。"""
    errors = FieldErrors()
    tracking = values.text(tracking_number)
    if values.is_invalid(tracking):
        errors.add("tracking_number", "配送伝票番号は英数字とハイフンの30文字以内で指定してください。")
    elif tracking and (len(tracking) > TRACKING_MAX_LENGTH or not _TRACKING_PATTERN.fullmatch(tracking)):
        errors.add("tracking_number", "配送伝票番号は英数字とハイフンの30文字以内で指定してください。")
    errors.raise_if_any()
    with transaction.atomic():
        acquire_shared()
        admin = current_user(user_id)
        order = _locked_order(order_id)
        if order.status != OrderStatus.PAID:
            raise invalid_status_error(order, "出荷登録できるのは支払済の注文に限ります。")
        shipped_at = clock.now_seconds()
        order.status = OrderStatus.SHIPPED
        order.shipped_at = shipped_at
        order.tracking_number = tracking or None
        order.save(update_fields=["status", "shipped_at", "tracking_number"])
        _record_history(order, OrderStatus.PAID, OrderStatus.SHIPPED, shipped_at, admin)
        return _bundle(order, include_payments=True)


# trace: ADDR-003, ADDR-008, ADDR-011, ENT-010, ENT-014
def deliver(user_id, order_id):
    """FR-044 配達完了登録（出荷済だけ）。"""
    with transaction.atomic():
        acquire_shared()
        admin = current_user(user_id)
        order = _locked_order(order_id)
        if order.status != OrderStatus.SHIPPED:
            raise invalid_status_error(order, "配達完了を登録できるのは出荷済の注文に限ります。")
        delivered_at = clock.now_seconds()
        order.status = OrderStatus.DELIVERED
        order.delivered_at = delivered_at
        order.save(update_fields=["status", "delivered_at"])
        _record_history(order, OrderStatus.SHIPPED, OrderStatus.DELIVERED, delivered_at, admin)
        return _bundle(order, include_payments=True)


# trace: ADDR-003, ADDR-008, ADDR-011, ENT-010
def admin_cancel(user_id, order_id):
    """FR-045 注文キャンセル（管理者。注文受付・支払済の注文だけ）。決済記録は変更しない。"""
    with transaction.atomic():
        acquire_shared()
        admin = current_user(user_id)
        order = _locked_order(order_id)
        if order.status not in (OrderStatus.CREATED, OrderStatus.PAID):
            raise invalid_status_error(order, "キャンセルできるのは注文受付・支払済の注文に限ります。")
        _cancel_locked(order, admin, clock.now_seconds())
        return _bundle(order, include_payments=True)
