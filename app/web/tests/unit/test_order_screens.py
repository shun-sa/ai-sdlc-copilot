# trace: FR-031, FR-032, FR-033, FR-034, NFR-SC-03, NFR-SC-24, ADDR-008, ADDR-004, ADDR-014
"""購入者の注文画面（SCR-007 注文完了、SCR-008 支払、SCR-009 注文履歴一覧、SCR-010 注文詳細・キャンセル）の単体テスト。

期待値の根拠：FR-031（E-031-03 入力値を保持して再表示、E-031-05 SCR-010 へ遷移して理由を表示、E-031-06・07 SCR-008 に表示）、
FR-032（E-032-03 理由を表示）、FR-033（他の購入者の注文は SCR-901 対象なし）、FR-034（E-034-04 SCR-010 に理由を表示）、
NFR-SC-24（購入者に決済記録を表示しない）。
"""
import pytest
from django.test import Client

from cart import services as cart
from common.tests.unit._helpers import BASE_TIME, make_admin, make_sku, make_user, shipping
from orders import services as orders
from orders.choices import OrderStatus
from orders.models import Order, PaymentRecord

pytestmark = pytest.mark.django_db


# trace: FR-033, ADDR-008
def _text(response):
    return response.content.decode("utf-8")


# trace: FR-031, ADDR-004
@pytest.fixture
def ordered(test_support):
    test_support.set_now(BASE_TIME)
    user = make_user()
    client = Client()
    client.force_login(user)
    cart.add_item(user.pk, sku_id=make_sku(price=1000, stock=5).pk, quantity=1)
    order = orders.place_order(user.pk, shipping()).order
    return client, user, order


# trace: FR-033, ADDR-008
def test_order_complete_and_detail_pages(ordered):
    client, _, order = ordered
    complete = client.get(f"/orders/{order.pk}/complete")
    assert complete.status_code == 200 and order.order_number in _text(complete)
    detail = client.get(f"/orders/{order.pk}")
    assert detail.status_code == 200
    assert "MOCK-" not in _text(detail)


# trace: FR-033, NFR-SC-03, ADDR-008
def test_other_buyers_order_pages_are_not_found(ordered):
    _, _, order = ordered
    stranger = Client()
    stranger.force_login(make_user())
    for path in (f"/orders/{order.pk}", f"/orders/{order.pk}/complete", f"/orders/{order.pk}/payment"):
        response = stranger.get(path)
        assert response.status_code == 404
        assert "お探しのページ・データが見つかりません" in _text(response)
    assert stranger.post(f"/orders/{order.pk}/cancel").status_code == 404
    assert Order.objects.get(pk=order.pk).status == OrderStatus.CREATED


# trace: FR-031, ADDR-004, ADDR-014
def test_payment_screen_approve(ordered):
    client, _, order = ordered
    page = client.get(f"/orders/{order.pk}/payment")
    assert page.status_code == 200 and page.context["selected"] == "approve"
    response = client.post(f"/orders/{order.pk}/payment", {"mock_instruction": "approve"})
    assert response.status_code == 302 and response["Location"] == f"/orders/{order.pk}"
    assert "支払が完了しました。" in _text(client.get(response["Location"]))
    assert Order.objects.get(pk=order.pk).status == OrderStatus.PAID
    again = client.get(f"/orders/{order.pk}/payment")
    assert again.status_code == 302
    assert "この注文は支払できません（現在の状態：支払済）。" in _text(client.get(again["Location"]))
    post_again = client.post(f"/orders/{order.pk}/payment", {"mock_instruction": "approve"})
    assert post_again.status_code == 302
    assert PaymentRecord.objects.filter(order=order).count() == 1


# trace: FR-031, ADDR-004
def test_payment_screen_decline_and_service_error(ordered, test_support):
    client, _, order = ordered
    declined = client.post(f"/orders/{order.pk}/payment", {"mock_instruction": "decline"})
    assert declined.status_code == 200
    assert "決済が承認されませんでした。お支払いは完了していません。再度お支払いください。" in _text(declined)
    assert declined.context["selected"] == "decline"
    test_support.set_payment_fault("connection_error")
    failed = client.post(f"/orders/{order.pk}/payment", {"mock_instruction": "approve"})
    assert "決済サービスとの通信でエラーが発生しました。" in _text(failed)
    invalid = client.post(f"/orders/{order.pk}/payment", {"mock_instruction": "maybe"})
    assert invalid.context["field_error"] == "模擬決済の結果を選択してください。"
    assert Order.objects.get(pk=order.pk).status == OrderStatus.CREATED


# trace: FR-032, ADDR-008
def test_order_list_screen(ordered):
    client, _, order = ordered
    page = client.get("/orders")
    assert page.status_code == 200 and order.order_number in _text(page)
    invalid = client.get("/orders", {"page": "x"})
    assert invalid.context["search_errors"] == ["ページ：ページ番号は1以上の整数で指定してください。"]


# trace: FR-034, ADDR-014
def test_cancel_screen_messages(ordered):
    client, user, order = ordered
    response = client.post(f"/orders/{order.pk}/cancel")
    assert response.status_code == 302
    assert "注文をキャンセルしました。" in _text(client.get(response["Location"]))
    again = client.post(f"/orders/{order.pk}/cancel")
    assert "この注文はキャンセルできません（現在の状態：キャンセル済）。" in _text(client.get(again["Location"]))


# trace: FR-034, ADDR-014
def test_cancel_paid_order_shows_refund_note(ordered):
    client, user, order = ordered
    orders.pay(user.pk, order.pk)
    response = client.post(f"/orders/{order.pk}/cancel")
    assert "注文をキャンセルしました。返金は当社が5営業日以内に行います。" in _text(client.get(response["Location"]))


# trace: FR-031, FR-032, FR-033, FR-034, NFR-SC-03
def test_order_screens_reject_anonymous_and_admin(ordered):
    _, _, order = ordered
    anonymous = Client()
    response = anonymous.get(f"/orders/{order.pk}")
    assert response.status_code == 302 and response["Location"] == f"/login?next=/orders/{order.pk}"
    admin = Client()
    admin.force_login(make_admin())
    for path in ("/orders", f"/orders/{order.pk}", f"/orders/{order.pk}/payment"):
        assert admin.get(path).status_code == 403
    assert admin.post(f"/orders/{order.pk}/cancel").status_code == 403
    assert Order.objects.get(pk=order.pk).status == OrderStatus.CREATED
