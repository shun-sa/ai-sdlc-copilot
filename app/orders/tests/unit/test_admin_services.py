# trace: FR-041, FR-042, FR-043, FR-044, FR-045, NFR-SC-22, NFR-SC-04, ADDR-003, ADDR-008, ADDR-011, ADDR-012
"""管理者の注文管理（orders.services の admin_list_orders・admin_get_order・ship・deliver・admin_cancel）の単体テスト。

期待値は FR-041（6.21 の条件・日付境界の例・並び順）、FR-042（全購入者の注文、決済記録の並び）、
FR-043（支払済だけ、配送伝票番号は英数字・ハイフン1〜30文字で大文字・小文字を変換しない）、
FR-044（出荷済だけ）、FR-045（注文受付・支払済だけ、在庫戻し）、NFR-SC-22（注文状態履歴）から導出する。
"""
from datetime import datetime, timedelta

import pytest

from cart import services as cart
from catalog.models import Sku
from common.clock import JST
from common.errors import (
    AuthenticationRequired,
    BusinessError,
    ErrorCode,
    NotFoundError,
    PaymentServiceError,
    ValidationFailed,
)
from common.tests.unit._helpers import BASE_TIME, make_admin, make_sku, make_user, shipping
from orders import services
from orders.choices import OrderStatus
from orders.models import Order, OrderStatusHistory, PaymentRecord

pytestmark = pytest.mark.django_db


# trace: FR-041, ADDR-011
@pytest.fixture
def admin(test_support):
    test_support.set_now(BASE_TIME)
    return make_admin()


# trace: FR-041, ADDR-003
def _order(user, at=None, test_support=None, quantity=1, stock=10):
    if at is not None:
        test_support.set_now(at)
    sku = make_sku(stock=stock)
    cart.add_item(user.pk, sku_id=sku.pk, quantity=quantity)
    return services.place_order(user.pk, shipping()).order


# trace: FR-041, ADDR-008
def _fields(error):
    return {item["field"] for item in error.details}


# trace: FR-041, ADDR-012
def test_admin_list_covers_all_buyers_sorted_desc(admin, test_support):
    alice = make_user("alice@example.com")
    bob = make_user("bob@example.com")
    first = _order(alice)
    second = _order(bob, BASE_TIME + timedelta(hours=1), test_support)
    third = _order(alice, BASE_TIME + timedelta(hours=1), test_support, quantity=4)
    page = services.admin_list_orders(admin.pk)
    assert [o.pk for o in page.results] == [third.pk, second.pk, first.pk]
    assert page.results[0].total_quantity == 4
    assert page.results[0].user.email == "alice@example.com"


# trace: FR-041, NFR-SC-04
def test_admin_list_filters(admin, test_support):
    alice = make_user("alice.shop@example.com")
    bob = make_user("bob@example.com")
    created = _order(alice)
    paid = _order(bob)
    services.pay(bob.pk, paid.pk)
    cancelled = _order(alice)
    services.cancel_my_order(alice.pk, cancelled.pk)
    by_number = services.admin_list_orders(admin.pk, order_number=f" {paid.order_number} ")
    assert [o.pk for o in by_number.results] == [paid.pk]
    by_status = services.admin_list_orders(admin.pk, statuses=["created", "cancelled", "created", ""])
    assert {o.pk for o in by_status.results} == {created.pk, cancelled.pk}
    # メールアドレスは部分一致で英字の大文字・小文字を区別しない
    by_email = services.admin_list_orders(admin.pk, email="ALICE.SHOP")
    assert {o.pk for o in by_email.results} == {created.pk, cancelled.pk}
    combined = services.admin_list_orders(admin.pk, email="alice", statuses=["cancelled"])
    assert [o.pk for o in combined.results] == [cancelled.pk]
    assert services.admin_list_orders(admin.pk, email="%").total_count == 0


# trace: FR-041, ADDR-008
def test_admin_list_date_boundaries_in_jst(admin, test_support):
    # 例：注文日（終了）2027-04-30 は 23:59:59 の注文を含み、2027-05-01 00:00:00 の注文を含まない
    buyer = make_user()
    before = _order(buyer, datetime(2027, 4, 9, 23, 59, 59, tzinfo=JST), test_support)
    start = _order(buyer, datetime(2027, 4, 10, 0, 0, 0, tzinfo=JST), test_support)
    end = _order(buyer, datetime(2027, 4, 30, 23, 59, 59, tzinfo=JST), test_support)
    after = _order(buyer, datetime(2027, 5, 1, 0, 0, 0, tzinfo=JST), test_support)
    ids = {o.pk for o in services.admin_list_orders(admin.pk, ordered_from="2027-04-10", ordered_to="2027-04-30").results}
    assert ids == {start.pk, end.pk}
    assert before.pk not in ids and after.pk not in ids
    same_day = services.admin_list_orders(admin.pk, ordered_from="2027-04-30", ordered_to="2027-04-30")
    assert [o.pk for o in same_day.results] == [end.pk]
    assert {o.pk for o in services.admin_list_orders(admin.pk, ordered_from=" ", ordered_to="").results} == {
        before.pk, start.pk, end.pk, after.pk}


# trace: FR-041, ADDR-008
@pytest.mark.parametrize(
    ("kwargs", "fields"),
    [
        ({"order_number": "PO-1234567"}, {"order_number"}),
        ({"order_number": "po-12345678"}, {"order_number"}),
        ({"order_number": 12345678}, {"order_number"}),
        ({"statuses": ["paid", "unknown"]}, {"status"}),
        ({"statuses": [1]}, {"status"}),
        ({"ordered_from": "2027-02-30"}, {"ordered_from"}),
        ({"ordered_to": "2027/04/01"}, {"ordered_to"}),
        ({"ordered_from": 20270401}, {"ordered_from"}),
        ({"ordered_from": "2027-04-10", "ordered_to": "2027-04-09"}, {"ordered_from"}),
        ({"email": "a" * 255}, {"email"}),
        ({"email": 1}, {"email"}),
        ({"page": "-1"}, {"page"}),
        ({"order_number": "X", "statuses": ["x"], "ordered_from": "x", "ordered_to": "y", "email": "e" * 255,
          "page": "a"}, {"order_number", "status", "ordered_from", "ordered_to", "email", "page"}),
    ],
)
def test_admin_list_validation(admin, kwargs, fields):
    with pytest.raises(ValidationFailed) as error:
        services.admin_list_orders(admin.pk, **kwargs)
    assert _fields(error.value) == fields


# trace: FR-041, ADDR-008
def test_admin_list_email_of_254_is_accepted(admin):
    assert services.admin_list_orders(admin.pk, email="a" * 254).total_count == 0


# trace: FR-041, ADDR-011
def test_admin_list_for_deleted_user(test_support):
    with pytest.raises(AuthenticationRequired):
        services.admin_list_orders(999999)


# trace: FR-042, ADDR-012
def test_admin_get_order_of_any_buyer_with_payments_in_order(admin, test_support):
    buyer = make_user()
    order = _order(buyer)
    test_support.set_payment_fault("connection_error")
    with pytest.raises(PaymentServiceError):
        services.pay(buyer.pk, order.pk)
    test_support.clear_payment_fault()
    test_support.set_now(BASE_TIME + timedelta(minutes=1))
    services.pay(buyer.pk, order.pk)
    bundle = services.admin_get_order(admin.pk, str(order.pk))
    assert [p.result for p in bundle.payments] == ["error", "approved"]
    assert bundle.order.user.pk == buyer.pk
    assert bundle.can_ship is True


# trace: FR-042, ADDR-008
@pytest.mark.parametrize("order_id", ["999999", "abc", "0"])
def test_admin_get_order_not_found(admin, order_id):
    with pytest.raises(NotFoundError):
        services.admin_get_order(admin.pk, order_id)


# trace: FR-043, NFR-SC-22, ADDR-003
@pytest.mark.parametrize(("tracking", "stored"), [("AbC-123", "AbC-123"), ("  ", None), (None, None),
                                                  ("A" * 30, "A" * 30)])
def test_ship_paid_order(admin, test_support, tracking, stored):
    buyer = make_user()
    order = _order(buyer)
    services.pay(buyer.pk, order.pk)
    test_support.set_now(BASE_TIME + timedelta(hours=2))
    bundle = services.ship(admin.pk, order.pk, tracking_number=tracking)
    assert bundle.order.status == OrderStatus.SHIPPED
    assert bundle.order.shipped_at == BASE_TIME + timedelta(hours=2)
    assert bundle.order.tracking_number == stored
    last = OrderStatusHistory.objects.filter(order=order).order_by("-id").first()
    assert (last.from_status, last.to_status, last.actor_user_id, last.actor_role) == ("paid", "shipped", admin.pk,
                                                                                       "admin")
    assert bundle.can_deliver is True


# trace: FR-043, ADDR-008
@pytest.mark.parametrize("tracking", ["A" * 31, "AB 12", "伝票1", "A_1", 123])
def test_ship_invalid_tracking_number(admin, tracking):
    with pytest.raises(ValidationFailed) as error:
        services.ship(admin.pk, 1, tracking_number=tracking)
    assert _fields(error.value) == {"tracking_number"}


# trace: FR-043, ADDR-008
@pytest.mark.parametrize("status", [OrderStatus.CREATED, OrderStatus.SHIPPED, OrderStatus.DELIVERED,
                                    OrderStatus.CANCELLED])
def test_ship_requires_paid(admin, status):
    order = _order(make_user())
    Order.objects.filter(pk=order.pk).update(status=status)
    with pytest.raises(BusinessError) as error:
        services.ship(admin.pk, order.pk, tracking_number="T1")
    assert error.value.code == ErrorCode.INVALID_ORDER_STATUS
    assert error.value.context == {"current_status": status}
    assert Order.objects.get(pk=order.pk).tracking_number is None


# trace: FR-044, NFR-SC-22, ADDR-003
def test_deliver_shipped_order(admin, test_support):
    buyer = make_user()
    order = _order(buyer)
    services.pay(buyer.pk, order.pk)
    services.ship(admin.pk, order.pk)
    test_support.set_now(BASE_TIME + timedelta(days=1))
    bundle = services.deliver(admin.pk, order.pk)
    assert bundle.order.status == OrderStatus.DELIVERED
    assert bundle.order.delivered_at == BASE_TIME + timedelta(days=1)
    assert OrderStatusHistory.objects.filter(order=order).order_by("-id").first().to_status == "delivered"
    with pytest.raises(BusinessError) as error:
        services.deliver(admin.pk, order.pk)
    assert error.value.context == {"current_status": "delivered"}


# trace: FR-044, ADDR-008
def test_deliver_requires_shipped(admin):
    order = _order(make_user())
    with pytest.raises(BusinessError) as error:
        services.deliver(admin.pk, order.pk)
    assert error.value.code == ErrorCode.INVALID_ORDER_STATUS


# trace: FR-045, NFR-SC-22, ADDR-003
@pytest.mark.parametrize("paid", [False, True])
def test_admin_cancel_restores_stock(admin, paid):
    buyer = make_user()
    order = _order(buyer, quantity=2, stock=2)
    if paid:
        services.pay(buyer.pk, order.pk)
    bundle = services.admin_cancel(admin.pk, order.pk)
    assert bundle.order.status == OrderStatus.CANCELLED
    sku_id = bundle.items[0].sku_id
    assert Sku.objects.get(pk=sku_id).stock_quantity == 2
    last = OrderStatusHistory.objects.filter(order=order).order_by("-id").first()
    assert (last.from_status, last.actor_role) == ("paid" if paid else "created", "admin")
    assert PaymentRecord.objects.filter(order=order).count() == (1 if paid else 0)


# trace: FR-045, ADDR-008
@pytest.mark.parametrize("status", [OrderStatus.SHIPPED, OrderStatus.DELIVERED, OrderStatus.CANCELLED])
def test_admin_cancel_invalid_status(admin, status):
    order = _order(make_user(), quantity=1, stock=1)
    Order.objects.filter(pk=order.pk).update(status=status)
    with pytest.raises(BusinessError) as error:
        services.admin_cancel(admin.pk, order.pk)
    assert error.value.context == {"current_status": status}


# trace: FR-043, FR-044, FR-045, ADDR-008
@pytest.mark.parametrize("operation", ["ship", "deliver", "admin_cancel"])
def test_admin_operations_on_missing_order(admin, operation):
    with pytest.raises(NotFoundError):
        getattr(services, operation)(admin.pk, "nope")
