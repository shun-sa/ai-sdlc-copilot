# trace: FR-030, FR-031, FR-032, FR-033, FR-034, FR-026, FR-042, NFR-SC-24, NFR-SC-22, NFR-SC-23, NFR-US-04, NFR-OM-01, ADDR-003, ADDR-004, ADDR-005, ADDR-006, ADDR-008, ADDR-010, ADDR-012
"""注文確定・支払・購入者の注文照会・キャンセル（orders.services）の単体テスト（一時DBコンテナ）。

期待値は FR-030〜FR-034（6.15〜6.19 の手順・例外・例）、FR-026 の計算規則、NFR-SC-24（決済要求の送信項目は
注文番号・決済金額・通貨・模擬決済指示に限る）、NFR-SC-22（注文状態の変更は注文状態履歴に記録）、
NFR-SC-23（決済記録・注文状態履歴は追記のみ）、NFR-US-04（誤りのある全項目分をまとめて通知）から導出する。
"""
from datetime import datetime, timedelta
from unittest import mock

import pytest
from django.db import DatabaseError

from cart import services as cart
from cart.choices import CartStatus
from cart.models import Cart
from catalog.models import Sku
from common import testsupport
from common.clock import JST
from common.errors import BusinessError, ErrorCode, NotFoundError, PaymentServiceError, ValidationFailed
from common.tests.unit._helpers import BASE_TIME, log_events, make_coupon, make_product, make_sku, make_user, shipping
from orders import services
from orders.choices import OrderStatus
from orders.models import AppendOnlyRecordError, Order, OrderItem, OrderStatusHistory, PaymentRecord
from payments import gateway
from payments.choices import PaymentResult

pytestmark = pytest.mark.django_db


# trace: FR-030, ADDR-006
@pytest.fixture
def now(test_support):
    test_support.set_now(BASE_TIME)
    return test_support


# trace: FR-030, ADDR-003
@pytest.fixture
def buyer():
    return make_user()


# trace: FR-030, ADDR-003
def _fill(user, *lines):
    for sku, quantity in lines:
        cart.add_item(user.pk, sku_id=sku.pk, quantity=quantity)


# trace: FR-030, ADDR-003
def _order(user, price=1000, quantity=1, stock=10):
    sku = make_sku(price=price, stock=stock)
    _fill(user, (sku, quantity))
    return services.place_order(user.pk, shipping()).order, sku


# trace: FR-030, NFR-US-04, ADDR-008
def _fields(error):
    return {item["field"] for item in error.details}


# trace: FR-030, ADDR-003, ADDR-012
def test_place_order_allocates_stock_and_records_everything(now, buyer):
    product = make_product("マグ")
    first = make_sku(product, price=1500, stock=5, sku="MUG-W", spec_name="白")
    second = make_sku(price=1000, stock=3, sku="PLATE")
    _fill(buyer, (first, 2), (second, 3))
    now.set_now(BASE_TIME.replace(microsecond=654321))
    bundle = services.place_order(buyer.pk, shipping(recipient_name=" 受取 人 ", address2="  "))
    order = bundle.order
    assert order.order_number.startswith("PO-") and len(order.order_number) == 11
    assert order.status == OrderStatus.CREATED
    assert order.ordered_at == BASE_TIME
    # 小計 1,500×2＋1,000×3＝6,000（送料0）、税 600、合計 6,600
    assert (order.subtotal, order.discount_amount, order.discounted_subtotal, order.shipping_fee, order.tax_amount,
            order.total_amount) == (6000, 0, 6000, 0, 600, 6600)
    assert order.paid_at is None and order.shipped_at is None and order.tracking_number is None
    assert order.coupon_id is None and order.coupon_code is None
    items = list(OrderItem.objects.filter(order=order).order_by("line_no"))
    assert [(i.sku_code, i.product_name, i.spec_name, i.unit_price, i.quantity, i.line_amount) for i in items] == [
        ("MUG-W", "マグ", "白", 1500, 2, 3000), ("PLATE", second.product.name, "標準", 1000, 3, 3000)]
    assert sum(i.line_amount for i in items) == order.subtotal
    first.refresh_from_db()
    second.refresh_from_db()
    assert (first.stock_quantity, second.stock_quantity) == (3, 0)
    assert first.updated_at == BASE_TIME
    address = bundle.address
    assert (address.recipient_name, address.postal_code, address.phone_number, address.address2) == (
        "受取 人", "1234567", "0312345678", None)
    history = OrderStatusHistory.objects.get(order=order)
    assert (history.from_status, history.to_status, history.changed_at, history.actor_user_id, history.actor_role) == (
        None, OrderStatus.CREATED, BASE_TIME, buyer.pk, "buyer")
    old_cart = Cart.objects.get(user=buyer, status=CartStatus.ORDERED)
    assert old_cart.ordered_at == BASE_TIME
    # 以後のカート照会は新しい利用中カートに対して行う
    assert cart.view_cart(buyer.pk).items == []
    assert Cart.objects.filter(user=buyer, status=CartStatus.ACTIVE).count() == 1


# trace: FR-030, ADDR-012
def test_order_numbers_increase_in_confirmation_order(now):
    first, _ = _order(make_user())
    second, _ = _order(make_user())
    assert int(second.order_number[3:]) > int(first.order_number[3:])


# trace: FR-030, FR-026
def test_place_order_with_coupon_copies_coupon_terms(now, buyer):
    coupon = make_coupon("TEN", discount_type="percentage", value=10, minimum=1000)
    _fill(buyer, (make_sku(price=3000), 1))
    cart.apply_coupon(buyer.pk, coupon_code="TEN")
    order = services.place_order(buyer.pk, shipping()).order
    assert (order.coupon_id, order.coupon_code, order.discount_type, order.discount_value) == (
        coupon.pk, "TEN", "percentage", 10)
    # 小計3,000、割引300、割引後2,700＋送料500、税320、合計3,520
    assert (order.discount_amount, order.discounted_subtotal, order.shipping_fee, order.tax_amount,
            order.total_amount) == (300, 2700, 500, 320, 3520)


# trace: FR-030, NFR-US-04, ADDR-008
def test_all_invalid_shipping_fields_are_reported(now, buyer):
    with pytest.raises(ValidationFailed) as error:
        services.place_order(buyer.pk, {"recipient_name": "", "postal_code": "12", "prefecture": "48",
                                        "address1": "", "address2": "x" * 101, "phone_number": "abc"})
    assert _fields(error.value) == {"recipient_name", "postal_code", "prefecture", "address1", "address2",
                                    "phone_number"}


# trace: FR-030, ADDR-008
@pytest.mark.parametrize(
    ("field", "value", "accepted"),
    [
        ("recipient_name", "名" * 50, True), ("recipient_name", "名" * 51, False),
        ("address1", "住" * 100, True), ("address1", "住" * 101, False),
        ("address2", "建" * 100, True), ("address2", "建" * 101, False), ("address2", None, True),
        ("postal_code", "1234567", True), ("postal_code", "123-4567", True), ("postal_code", "123456", False),
        ("postal_code", "12-34567", False), ("postal_code", "１２３４５６７", False), ("postal_code", "", False),
        ("prefecture", "01", True), ("prefecture", "47", True), ("prefecture", "00", False),
        ("prefecture", "1", False), ("prefecture", None, False),
        ("phone_number", "090-1234-5678", True), ("phone_number", "0312345678", True),
        ("phone_number", "031234567", False), ("phone_number", "090123456789", False),
        ("phone_number", "03-1234-567a", False), ("phone_number", "", False),
        ("recipient_name", 1, False), ("postal_code", 1234567, False), ("prefecture", 13, False),
        ("phone_number", 312345678, False), ("address1", ["x"], False),
    ],
)
def test_shipping_field_boundaries(now, buyer, field, value, accepted):
    payload = shipping(**{field: value})
    if accepted:
        assert services.validate_shipping(payload)
    else:
        with pytest.raises(ValidationFailed) as error:
            services.validate_shipping(payload)
        assert _fields(error.value) == {field}


# trace: FR-030, ADDR-008
def test_empty_cart_does_not_create_order_or_cart(now, buyer):
    with pytest.raises(BusinessError) as error:
        services.place_order(buyer.pk, shipping())
    assert error.value.code == ErrorCode.CART_EMPTY
    assert not Cart.objects.exists() and not Order.objects.exists()


# trace: FR-030, ADDR-008
def test_unpublished_products_block_order_without_changes(now, buyer):
    hidden_a = make_sku(stock=5)
    visible = make_sku(stock=5)
    hidden_b = make_sku(stock=5)
    _fill(buyer, (hidden_a, 1), (visible, 1), (hidden_b, 1))
    for sku in (hidden_a, hidden_b):
        sku.product.is_published = False
        sku.product.save()
    with pytest.raises(BusinessError) as error:
        services.place_order(buyer.pk, shipping())
    assert error.value.code == ErrorCode.PRODUCT_NOT_AVAILABLE
    assert error.value.context == {"sku_ids": [hidden_a.pk, hidden_b.pk]}
    assert not Order.objects.exists()
    assert Sku.objects.get(pk=visible.pk).stock_quantity == 5


# trace: FR-030, ADDR-008
def test_line_above_ten_is_quantity_limit_error(now, buyer):
    # E-030-06：数量11以上の明細（DB制約で通常は生じないため、読み出した明細の数量を Stub で11にする）
    sku = make_sku(stock=20)
    _fill(buyer, (sku, 10))
    real = services.ordered_items

    def eleven(cart_object):
        items = real(cart_object)
        items[0].quantity = 11
        return items

    with mock.patch.object(services, "ordered_items", eleven):
        with pytest.raises(BusinessError) as error:
            services.place_order(buyer.pk, shipping())
    assert error.value.code == ErrorCode.QUANTITY_LIMIT_EXCEEDED
    assert error.value.context == {"sku_id": sku.pk, "max_quantity": 10, "current_quantity": 11,
                                   "requested_quantity": 11}


# trace: FR-030, ADDR-006, ADDR-008
@pytest.mark.parametrize(
    ("confirm_at", "code"),
    [(datetime(2027, 4, 30, 23, 59, 59, 999999, tzinfo=JST), None),
     (datetime(2027, 5, 1, 0, 0, 0, tzinfo=JST), ErrorCode.COUPON_EXPIRED)],
)
def test_coupon_end_boundary_at_confirmation(test_support, buyer, confirm_at, code):
    # 例：有効終了日時 2027-04-30 23:59:59 の場合、確定時刻 23:59:59 は確定、2027-05-01 00:00:00 は E-030-08
    test_support.set_now(BASE_TIME)
    make_coupon("APRIL", valid_from=BASE_TIME, valid_to=datetime(2027, 4, 30, 23, 59, 59, tzinfo=JST))
    _fill(buyer, (make_sku(price=1000), 1))
    cart.apply_coupon(buyer.pk, coupon_code="APRIL")
    test_support.set_now(confirm_at)
    if code is None:
        assert services.place_order(buyer.pk, shipping()).order.coupon_code == "APRIL"
    else:
        with pytest.raises(BusinessError) as error:
            services.place_order(buyer.pk, shipping())
        assert error.value.code == code
        assert error.value.context == {"valid_from": "2027-04-01T10:00:00+09:00",
                                       "valid_to": "2027-04-30T23:59:59+09:00"}
        # クーポンは外さない
        assert Cart.objects.get(user=buyer, status=CartStatus.ACTIVE).coupon.code == "APRIL"


# trace: FR-030, ADDR-006, ADDR-008
def test_coupon_not_yet_valid_at_confirmation(test_support, buyer):
    test_support.set_now(BASE_TIME)
    coupon = make_coupon("LATER", valid_from=BASE_TIME, valid_to=BASE_TIME + timedelta(days=1))
    _fill(buyer, (make_sku(price=1000), 1))
    cart.apply_coupon(buyer.pk, coupon_code="LATER")
    coupon.valid_from = BASE_TIME + timedelta(hours=1)
    coupon.save()
    with pytest.raises(BusinessError) as error:
        services.place_order(buyer.pk, shipping())
    assert error.value.code == ErrorCode.COUPON_NOT_YET_VALID


# trace: FR-030, ADDR-008
@pytest.mark.parametrize(("subtotal", "ok"), [(2999, False), (3000, True)])
def test_coupon_minimum_at_confirmation(now, buyer, subtotal, ok):
    # 例：最低購入金額3,000円で小計2,999円→E-030-09、小計3,000円→確定
    make_coupon("MIN", minimum=0, value=100)
    sku = make_sku(price=5000)
    _fill(buyer, (sku, 1))
    cart.apply_coupon(buyer.pk, coupon_code="MIN")
    from catalog.models import Coupon

    Coupon.objects.filter(code="MIN").update(min_purchase_amount=3000)
    Sku.objects.filter(pk=sku.pk).update(price=subtotal)
    if ok:
        assert services.place_order(buyer.pk, shipping()).order.discount_amount == 100
    else:
        with pytest.raises(BusinessError) as error:
            services.place_order(buyer.pk, shipping())
        assert error.value.context == {"min_purchase_amount": 3000, "subtotal": 2999}


# trace: FR-030, ADDR-003, ADDR-008
def test_stock_shortage_reports_all_short_skus_and_reserves_nothing(now, buyer):
    # 例：明細A 3個（在庫5）・B 2個（在庫1）・C 4個（在庫0）→ E-030-10（B と C）、在庫は 5・1・0 のまま
    a = make_sku(stock=5, sku="A")
    b = make_sku(stock=5, sku="B")
    c = make_sku(stock=5, sku="C")
    _fill(buyer, (a, 3), (b, 2), (c, 4))
    Sku.objects.filter(pk=b.pk).update(stock_quantity=1)
    Sku.objects.filter(pk=c.pk).update(stock_quantity=0)
    with pytest.raises(BusinessError) as error:
        services.place_order(buyer.pk, shipping())
    assert error.value.code == ErrorCode.INSUFFICIENT_STOCK
    assert error.value.context == {"items": [
        {"sku_id": b.pk, "sku": "B", "requested_quantity": 2, "stock_quantity": 1},
        {"sku_id": c.pk, "sku": "C", "requested_quantity": 4, "stock_quantity": 0},
    ]}
    assert [Sku.objects.get(pk=s.pk).stock_quantity for s in (a, b, c)] == [5, 1, 0]
    assert Cart.objects.get(user=buyer).status == CartStatus.ACTIVE


# trace: FR-030, ADDR-006
@pytest.mark.parametrize("point", testsupport.FAILURE_POINTS)
def test_failure_during_confirmation_rolls_back_everything(now, buyer, point):
    sku = make_sku(stock=5)
    _fill(buyer, (sku, 2))
    now.enable_failure_point(point)
    with pytest.raises(DatabaseError):
        services.place_order(buyer.pk, shipping())
    assert Sku.objects.get(pk=sku.pk).stock_quantity == 5
    assert not Order.objects.exists() and not OrderStatusHistory.objects.exists()
    assert Cart.objects.get(user=buyer).status == CartStatus.ACTIVE


# trace: FR-030, ADDR-012
def test_exhausted_order_number_sequence_is_system_error(now, buyer):
    _fill(buyer, (make_sku(), 1))
    with mock.patch.object(services, "ORDER_NUMBER_MAX", 0):
        with pytest.raises(DatabaseError):
            services.place_order(buyer.pk, shipping())
    assert not Order.objects.exists()


# trace: FR-031, NFR-SC-24, NFR-SC-22, ADDR-004, ADDR-005
def test_pay_approve_marks_paid_and_sends_only_allowed_fields(now, buyer):
    order, _ = _order(buyer, price=2000)
    now.set_now(BASE_TIME + timedelta(minutes=5))
    bundle = services.pay(buyer.pk, str(order.pk))
    order.refresh_from_db()
    assert order.status == OrderStatus.PAID
    assert order.paid_at == BASE_TIME + timedelta(minutes=5)
    record = PaymentRecord.objects.get(order=order)
    assert record.result == PaymentResult.APPROVED
    assert record.amount == order.total_amount
    assert record.transaction_reference.startswith("MOCK-") and len(record.transaction_reference) == 21
    assert record.processed_at == BASE_TIME + timedelta(minutes=5)
    history = list(OrderStatusHistory.objects.filter(order=order).order_by("changed_at", "id"))
    assert [(h.from_status, h.to_status) for h in history] == [(None, "created"), ("created", "paid")]
    assert bundle.can_pay is False and bundle.can_cancel is True
    requests = now.payment_requests()
    assert len(requests) == 1
    assert vars(requests[0]) == {"order_number": order.order_number, "amount": order.total_amount, "currency": "JPY",
                                 "mock_instruction": "approve"}


# trace: FR-031, ADDR-004
def test_pay_decline_records_and_allows_retry(now, buyer):
    order, _ = _order(buyer)
    with pytest.raises(BusinessError) as error:
        services.pay(buyer.pk, order.pk, mock_instruction=" decline ")
    assert error.value.code == ErrorCode.PAYMENT_DECLINED
    record = PaymentRecord.objects.get(order=order)
    assert (record.result, record.transaction_reference) == (PaymentResult.DECLINED, None)
    order.refresh_from_db()
    assert order.status == OrderStatus.CREATED and order.paid_at is None
    assert OrderStatusHistory.objects.filter(order=order).count() == 1
    services.pay(buyer.pk, order.pk, mock_instruction="approve")
    assert PaymentRecord.objects.filter(order=order).count() == 2


# trace: FR-031, NFR-OM-01, ADDR-004, ADDR-005, ADDR-010
@pytest.mark.parametrize(
    ("kind", "variant"),
    [(testsupport.FAULT_CONNECTION_ERROR, None), (testsupport.FAULT_INVALID_RESPONSE, testsupport.INVALID_UNKNOWN_RESULT)],
)
def test_pay_integration_error_records_error_and_keeps_order(now, buyer, caplog, kind, variant):
    order, _ = _order(buyer)
    now.set_payment_fault(kind, variant=variant)
    caplog.set_level("INFO")
    with pytest.raises(PaymentServiceError) as error:
        services.pay(buyer.pk, order.pk)
    assert error.value.status == 502
    record = PaymentRecord.objects.get(order=order)
    assert (record.result, record.transaction_reference, record.processed_at) == (PaymentResult.ERROR, None, BASE_TIME)
    order.refresh_from_db()
    assert order.status == OrderStatus.CREATED
    assert [e["error_kind"] for e in log_events(caplog, "error")] == ["payment_service_error"]
    # 決済要求は1回だけ送信し、自動再送しない
    assert len(now.payment_requests()) == 1
    assert len([e for e in log_events(caplog, "payment") if e["phase"] == "request"]) == 1


# trace: FR-031, ADDR-004, ADDR-005
def test_pay_timeout_records_error_and_discards_late_result(now, buyer, monkeypatch):
    order, _ = _order(buyer)
    import threading

    release = threading.Event()

    class SlowGateway:
        def send(self, request):
            release.wait(5)
            return gateway.MockPaymentGateway().send(request)

    monkeypatch.setattr(services, "payment_caller",
                        lambda: gateway.PaymentCaller(gateway=SlowGateway(), timeout_seconds=0.05))
    try:
        with pytest.raises(PaymentServiceError):
            services.pay(buyer.pk, order.pk)
    finally:
        release.set()
    assert PaymentRecord.objects.get(order=order).result == PaymentResult.ERROR
    order.refresh_from_db()
    assert order.status == OrderStatus.CREATED


# trace: FR-031, ADDR-008
@pytest.mark.parametrize("instruction", ["maybe", "APPROVE", 1, True])
def test_pay_invalid_instruction_sends_nothing(now, buyer, instruction):
    order, _ = _order(buyer)
    with pytest.raises(ValidationFailed) as error:
        services.pay(buyer.pk, order.pk, mock_instruction=instruction)
    assert _fields(error.value) == {"mock_instruction"}
    assert now.payment_requests() == []


# trace: FR-031, ADDR-004, ADDR-008
@pytest.mark.parametrize("status", [OrderStatus.PAID, OrderStatus.SHIPPED, OrderStatus.DELIVERED,
                                    OrderStatus.CANCELLED])
def test_pay_in_non_created_status_is_invalid_and_sends_nothing(now, buyer, status):
    order, _ = _order(buyer)
    Order.objects.filter(pk=order.pk).update(status=status)
    with pytest.raises(BusinessError) as error:
        services.pay(buyer.pk, order.pk)
    assert error.value.code == ErrorCode.INVALID_ORDER_STATUS
    assert error.value.context == {"current_status": status}
    assert now.payment_requests() == [] and not PaymentRecord.objects.exists()


# trace: FR-031, FR-033, FR-034, NFR-SC-24, ADDR-008
@pytest.mark.parametrize("target", ["other", "missing", "garbage"])
def test_orders_of_others_are_not_found(now, buyer, target):
    other_order, _ = _order(make_user())
    order_id = {"other": other_order.pk, "missing": 999999, "garbage": "x1"}[target]
    with pytest.raises(NotFoundError):
        services.pay(buyer.pk, order_id)
    with pytest.raises(NotFoundError):
        services.get_my_order(buyer.pk, order_id)
    with pytest.raises(NotFoundError) as error:
        services.cancel_my_order(buyer.pk, order_id)
    assert error.value.message == "指定した注文が見つかりません。"
    assert now.payment_requests() == []
    other_order.refresh_from_db()
    assert other_order.status == OrderStatus.CREATED


# trace: FR-032, ADDR-012
def test_list_my_orders_only_own_sorted_desc(now, buyer):
    first, _ = _order(buyer, quantity=2)
    now.set_now(BASE_TIME + timedelta(hours=1))
    second, _ = _order(buyer, quantity=3)
    third, _ = _order(buyer, quantity=1)
    _order(make_user())
    page = services.list_my_orders(buyer.pk)
    # 注文日時の降順、同値は注文番号の降順
    assert [o.pk for o in page.results] == [third.pk, second.pk, first.pk]
    assert [o.total_quantity for o in page.results] == [1, 3, 2]
    assert page.total_count == 3 and page.page_size == 20


# trace: FR-032, ADDR-008
def test_list_my_orders_page_validation_and_empty(now, buyer):
    assert services.list_my_orders(buyer.pk).total_count == 0
    assert services.list_my_orders(buyer.pk, page="5").results == []
    with pytest.raises(ValidationFailed) as error:
        services.list_my_orders(buyer.pk, page="0")
    assert _fields(error.value) == {"page"}


# trace: FR-033, ADDR-012
def test_get_my_order_bundle_flags_and_history_order(now, buyer):
    order, _ = _order(buyer)
    bundle = services.get_my_order(buyer.pk, order.pk)
    assert bundle.can_pay is True and bundle.can_cancel is True
    assert bundle.payments == []
    assert [h.to_status for h in bundle.history] == ["created"]


# trace: FR-033, FR-042
@pytest.mark.parametrize(
    ("status", "pay", "cancel", "ship", "deliver"),
    [(OrderStatus.CREATED, True, True, False, False), (OrderStatus.PAID, False, True, True, False),
     (OrderStatus.SHIPPED, False, False, False, True), (OrderStatus.DELIVERED, False, False, False, False),
     (OrderStatus.CANCELLED, False, False, False, False)],
)
def test_operation_flags_follow_status(status, pay, cancel, ship, deliver):
    bundle = services.OrderBundle(order=Order(status=status), items=[], address=None, history=[])
    assert (bundle.can_pay, bundle.can_cancel, bundle.can_ship, bundle.can_deliver) == (pay, cancel, ship, deliver)


# trace: FR-034, NFR-SC-22, ADDR-003
def test_cancel_created_order_restores_stock_once(now, buyer):
    # 例：明細A 3個（在庫数量2）・明細B 1個（在庫数量0）の注文をキャンセル→在庫数量 A 5・B 1
    a = make_sku(stock=5)
    b = make_sku(stock=1)
    _fill(buyer, (a, 3), (b, 1))
    order = services.place_order(buyer.pk, shipping()).order
    now.set_now(BASE_TIME + timedelta(minutes=1))
    bundle = services.cancel_my_order(buyer.pk, order.pk)
    assert [Sku.objects.get(pk=s.pk).stock_quantity for s in (a, b)] == [5, 1]
    assert bundle.order.status == OrderStatus.CANCELLED
    assert bundle.order.cancelled_at == BASE_TIME + timedelta(minutes=1)
    history = list(OrderStatusHistory.objects.filter(order=order).order_by("changed_at", "id"))
    assert (history[-1].from_status, history[-1].to_status, history[-1].actor_role) == ("created", "cancelled",
                                                                                         "buyer")
    with pytest.raises(BusinessError) as error:
        services.cancel_my_order(buyer.pk, order.pk)
    assert error.value.context == {"current_status": "cancelled"}
    assert [Sku.objects.get(pk=s.pk).stock_quantity for s in (a, b)] == [5, 1]


# trace: FR-034, ADDR-004
def test_cancel_paid_order_keeps_payment_record(now, buyer):
    order, sku = _order(buyer, quantity=2, stock=2)
    services.pay(buyer.pk, order.pk)
    bundle = services.cancel_my_order(buyer.pk, order.pk)
    assert bundle.order.status == OrderStatus.CANCELLED
    assert PaymentRecord.objects.get(order=order).result == PaymentResult.APPROVED
    assert Sku.objects.get(pk=sku.pk).stock_quantity == 2
    assert OrderStatusHistory.objects.filter(order=order).order_by("-id").first().from_status == "paid"


# trace: FR-034, ADDR-008
@pytest.mark.parametrize("status", [OrderStatus.SHIPPED, OrderStatus.DELIVERED])
def test_cancel_after_shipping_is_invalid(now, buyer, status):
    order, sku = _order(buyer, quantity=1, stock=1)
    Order.objects.filter(pk=order.pk).update(status=status)
    with pytest.raises(BusinessError) as error:
        services.cancel_my_order(buyer.pk, order.pk)
    assert error.value.code == ErrorCode.INVALID_ORDER_STATUS
    assert Sku.objects.get(pk=sku.pk).stock_quantity == 0


# trace: NFR-SC-23, ADDR-012
def test_payment_record_and_history_are_append_only(now, buyer):
    order, _ = _order(buyer)
    services.pay(buyer.pk, order.pk)
    record = PaymentRecord.objects.get(order=order)
    record.amount = 1
    with pytest.raises(AppendOnlyRecordError):
        record.save()
    history = OrderStatusHistory.objects.filter(order=order).first()
    history.to_status = OrderStatus.CANCELLED
    with pytest.raises(AppendOnlyRecordError):
        history.save()
