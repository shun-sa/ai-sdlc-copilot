# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, NFR-SC-03, NFR-US-04, ADDR-008, ADDR-003, ADDR-014
"""管理者向け画面（SCR-101 在庫単位一覧、SCR-102 注文一覧、SCR-103 注文詳細・出荷登録・配達完了登録・キャンセル）の単体テスト。

期待値の根拠：FR-040〜FR-045 の画面表示と例外時の画面（入力値を保持して再表示、SCR-901、SCR-103 に理由を表示）、
NFR-SC-03（購入者は権限エラー）、FR-041 E-041-03（注文日（開始）＞注文日（終了）等の理由表示）。
"""
import pytest
from django.test import Client

from cart import services as cart
from common.tests.unit._helpers import BASE_TIME, make_admin, make_sku, make_supplier, make_user, shipping
from orders import services as orders
from orders.choices import OrderStatus
from orders.models import Order

pytestmark = pytest.mark.django_db


# trace: FR-040, ADDR-008
def _text(response):
    return response.content.decode("utf-8")


# trace: FR-040, ADDR-003
@pytest.fixture
def admin_client(test_support):
    test_support.set_now(BASE_TIME)
    client = Client()
    client.force_login(make_admin())
    return client


# trace: FR-041, ADDR-003
def _paid_order():
    buyer = make_user("orderer@example.com")
    cart.add_item(buyer.pk, sku_id=make_sku(stock=5).pk, quantity=1)
    order = orders.place_order(buyer.pk, shipping()).order
    orders.pay(buyer.pk, order.pk)
    return order


# trace: FR-040, ADDR-008
def test_sku_list_screen(admin_client):
    supplier = make_supplier("SUP-A", "仕入A")
    low = make_sku(stock=5, sku="LOW-1", supplier=supplier)
    make_sku(stock=6, sku="OK-1", supplier=supplier)
    response = admin_client.get("/admin/skus", {"supplier_code": "SUP-A"})
    assert response.status_code == 200
    assert response.context["low_stock_ids"] == {low.pk}
    assert [s.code for s in response.context["suppliers"]] == ["SUP-A"]
    invalid = admin_client.get("/admin/skus", {"low_stock_only": "maybe", "sku": "S" * 33})
    assert invalid.context["error_message"] == "検索条件に誤りがあります。条件を指定し直してください。"
    assert {item.split("：")[0] for item in invalid.context["search_errors"]} == {"SKU", "低在庫のみ"}


# trace: FR-041, ADDR-008
def test_order_list_screen_and_paging_query(admin_client):
    order = _paid_order()
    response = admin_client.get("/admin/orders", {"status": ["paid", "created"], "email": "orderer", "page": "1"})
    assert response.status_code == 200
    assert order.order_number in _text(response)
    assert response.context["paging_query"] == "email=orderer&status=paid&status=created"
    assert response.context["back_query"].endswith("&page=1")


# trace: FR-041, NFR-US-04, ADDR-008
@pytest.mark.parametrize(
    ("params", "field", "message"),
    [
        ({"ordered_from": "2027-04-10", "ordered_to": "2027-04-09"}, "ordered_from",
         "注文日（開始）には注文日（終了）以前の日付を指定してください。"),
        ({"ordered_from": "2027-13-01"}, "ordered_from", "日付を正しく入力してください。"),
        ({"ordered_to": "x"}, "ordered_to", "日付を正しく入力してください。"),
        ({"order_number": "PO-1"}, "order_number", "注文番号は「PO-」と数字8桁で入力してください。"),
        ({"status": "bogus"}, "status", "注文状態に未定義の値があります。"),
        ({"email": "e" * 255}, "email", "メールアドレスは254文字以内で指定してください。"),
    ],
)
def test_order_list_validation_messages(admin_client, params, field, message):
    response = admin_client.get("/admin/orders", params)
    assert response.context["field_errors"][field] == [message]
    assert response.context["page"] is None


# trace: FR-041, ADDR-008
def test_order_list_page_error_shows_search_error(admin_client):
    response = admin_client.get("/admin/orders", {"page": "0"})
    assert response.context["error_message"] == "検索条件に誤りがあります。条件を指定し直してください。"


# trace: FR-042, ADDR-008
def test_order_detail_screen_with_back_link(admin_client):
    order = _paid_order()
    response = admin_client.get(f"/admin/orders/{order.pk}", {"back": "status=paid"})
    assert response.status_code == 200
    assert response.context["back_url"] == "/admin/orders?status=paid"
    assert "orderer@example.com" in _text(response)
    assert admin_client.get("/admin/orders/999999").status_code == 404


# trace: FR-043, ADDR-014
def test_ship_screen(admin_client):
    order = _paid_order()
    invalid = admin_client.post(f"/admin/orders/{order.pk}/ship", {"tracking_number": "bad value", "back": ""})
    assert invalid.status_code == 200
    assert invalid.context["tracking_error"] == "配送伝票番号は英数字とハイフンの30文字以内で入力してください。"
    assert invalid.context["tracking_input"] == "bad value"
    ok = admin_client.post(f"/admin/orders/{order.pk}/ship", {"tracking_number": "Tr-01", "back": "page=2"})
    assert ok.status_code == 302 and ok["Location"] == f"/admin/orders/{order.pk}?back=page%3D2"
    assert Order.objects.get(pk=order.pk).tracking_number == "Tr-01"
    again = admin_client.post(f"/admin/orders/{order.pk}/ship", {"tracking_number": ""})
    assert again["Location"] == f"/admin/orders/{order.pk}"
    assert "この注文は出荷登録できません（現在の状態：出荷済）。" in _text(admin_client.get(again["Location"]))


# trace: FR-044, FR-045, ADDR-014
def test_deliver_and_cancel_screens(admin_client):
    order = _paid_order()
    early = admin_client.post(f"/admin/orders/{order.pk}/deliver")
    assert "この注文は配達完了登録できません（現在の状態：支払済）。" in _text(admin_client.get(early["Location"]))
    cancelled = admin_client.post(f"/admin/orders/{order.pk}/cancel")
    assert "注文をキャンセルしました。在庫を戻しました。" in _text(admin_client.get(cancelled["Location"]))
    assert Order.objects.get(pk=order.pk).status == OrderStatus.CANCELLED
    again = admin_client.post(f"/admin/orders/{order.pk}/cancel")
    assert "この注文はキャンセルできません（現在の状態：キャンセル済）。" in _text(admin_client.get(again["Location"]))


# trace: FR-044, ADDR-014
def test_deliver_screen_success(admin_client):
    order = _paid_order()
    admin_client.post(f"/admin/orders/{order.pk}/ship", {"tracking_number": ""})
    response = admin_client.post(f"/admin/orders/{order.pk}/deliver")
    assert "配達完了を登録しました。" in _text(admin_client.get(response["Location"]))
    assert Order.objects.get(pk=order.pk).status == OrderStatus.DELIVERED


# trace: FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, NFR-SC-03
def test_admin_screens_reject_buyer_and_anonymous(test_support):
    test_support.set_now(BASE_TIME)
    order = _paid_order()
    buyer = Client()
    buyer.force_login(make_user())
    for path in ("/admin/skus", "/admin/orders", f"/admin/orders/{order.pk}"):
        response = buyer.get(path)
        assert response.status_code == 403
        assert "この画面・操作を利用する権限がありません" in _text(response)
    for action in ("ship", "deliver", "cancel"):
        assert buyer.post(f"/admin/orders/{order.pk}/{action}").status_code == 403
    anonymous = Client().get("/admin/orders")
    assert anonymous.status_code == 302 and anonymous["Location"] == "/login?next=/admin/orders"
    assert Order.objects.get(pk=order.pk).status == OrderStatus.PAID
