# trace: NFR-SC-05, FR-021, FR-022, FR-023, FR-024, FR-025, FR-030, FR-031, FR-034, FR-003, FR-043, FR-044, FR-045, FR-004, FR-033, FR-042, ADDR-002, ADDR-014
"""ログイン状態の画面からの更新操作の CSRF 対策と、利用者が入力した値の出力時のエスケープ（NFR-SC-05）の単体テスト。

期待値の根拠：NFR-SC-05（ログイン状態で行う画面からの全ての更新操作について、他のサイトから送信させた意図しない更新要求を
受け付けない（データ変更0件）。画面に出力する全ての値について、値に含まれるスクリプトが実行されない。氏名・配送先を
管理者画面に表示する）、ADDR-002（CSRF 保護は全画面の POST に適用）、各 FR の画面操作（FR-021〜FR-025 カート、
FR-030 注文確定、FR-031 支払、FR-034・FR-045 キャンセル、FR-003 ログアウト、FR-043 出荷登録、FR-044 配達完了登録）、
FR-004（共通表示の氏名）、FR-033・FR-042（注文詳細の配送先・購入者）。SR-UT-001 の回帰。
"""
import pytest
from django.conf import settings
from django.contrib.sessions.models import Session
from django.test import Client

from cart import services as cart
from cart.models import CartItem
from catalog.models import Sku
from common.tests.unit._helpers import BASE_TIME, make_admin, make_coupon, make_sku, make_user, shipping
from orders import services as orders
from orders.models import Order, PaymentRecord

pytestmark = pytest.mark.django_db

SCRIPT_NAME = "<script>alert('name')</script>"
SCRIPT_RECIPIENT = "<script>alert('r')</script>"
SCRIPT_ADDRESS1 = "<img src=x onerror=alert(1)>"
SCRIPT_ADDRESS2 = '"><svg onload=alert(2)>'


# trace: NFR-SC-05, ADDR-002
def _text(response):
    return response.content.decode("utf-8")


# trace: NFR-SC-05, FR-021, FR-030, ADDR-002
@pytest.fixture
def buyer_state(test_support):
    """CSRF 検査を有効にした購入者のクライアント（CSRF Cookie 取得済み）と、カート・注文・クーポンのデータ。"""
    test_support.set_now(BASE_TIME)
    user = make_user("csrf.buyer@example.com")
    cart.add_item(user.pk, sku_id=make_sku(stock=10).pk, quantity=1)
    order = orders.place_order(user.pk, shipping()).order
    in_cart = make_sku(stock=10)
    other = make_sku(stock=10)
    item_id = cart.add_item(user.pk, sku_id=in_cart.pk, quantity=2).items[0].cart_item_id
    make_coupon("CSRFCPN")
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    assert client.get("/cart").status_code == 200
    assert settings.CSRF_COOKIE_NAME in client.cookies
    return {"client": client, "user": user, "order": order, "item_id": item_id, "other": other}


# trace: NFR-SC-05, ADDR-002
def _buyer_snapshot(state):
    client = state["client"]
    return {
        "items": sorted(CartItem.objects.filter(cart__user=state["user"]).values_list("sku_id", "quantity", "cart__status")),
        "coupon": sorted(state["user"].carts.values_list("pk", "coupon_id")),
        "orders": sorted(Order.objects.values_list("pk", "status")),
        "payments": PaymentRecord.objects.count(),
        "session": Session.objects.filter(session_key=client.cookies[settings.SESSION_COOKIE_NAME].value).exists(),
    }


# trace: NFR-SC-05, FR-021, FR-022, FR-023, FR-024, FR-025, FR-030, FR-031, FR-034, FR-003, ADDR-002
def _buyer_operations(state):
    order_id = state["order"].pk
    item_id = state["item_id"]
    other = state["other"]
    return {
        "add_to_cart": (f"/products/{other.product_id}/cart", {"sku_id": str(other.pk), "quantity": "1"}),
        "change_quantity": (f"/cart/items/{item_id}/quantity", {"quantity": "3"}),
        "remove_item": (f"/cart/items/{item_id}/delete", {}),
        "apply_coupon": ("/cart/coupon", {"coupon_code": "CSRFCPN"}),
        "remove_coupon": ("/cart/coupon/delete", {}),
        "checkout": ("/checkout", shipping()),
        "pay": (f"/orders/{order_id}/payment", {"mock_instruction": "approve"}),
        "cancel": (f"/orders/{order_id}/cancel", {}),
        "logout": ("/logout", {"return_to": "/cart"}),
    }


# trace: NFR-SC-05, FR-021, FR-022, FR-023, FR-024, FR-025, FR-030, FR-031, FR-034, FR-003, ADDR-002
@pytest.mark.parametrize("operation", ["add_to_cart", "change_quantity", "remove_item", "apply_coupon", "remove_coupon",
                                       "checkout", "pay", "cancel", "logout"])
def test_buyer_screen_updates_without_csrf_token_are_rejected(buyer_state, operation):
    # 他のサイトから送信させた要求（Cookie は送られるがフォームの CSRF トークンを持たない）を拒否し、データを変更しない
    before = _buyer_snapshot(buyer_state)
    path, form = _buyer_operations(buyer_state)[operation]
    response = buyer_state["client"].post(path, form)
    assert response.status_code == 403
    assert _buyer_snapshot(buyer_state) == before


# trace: NFR-SC-05, FR-022, ADDR-002
def test_buyer_screen_update_with_csrf_token_is_accepted(buyer_state):
    # 対照：画面のフォームが持つ CSRF トークンを付けた同じ要求は受け付ける
    client = buyer_state["client"]
    token = client.cookies[settings.CSRF_COOKIE_NAME].value
    response = client.post(f"/cart/items/{buyer_state['item_id']}/quantity",
                           {"quantity": "3", "csrfmiddlewaretoken": token})
    assert response.status_code == 302
    assert CartItem.objects.get(pk=buyer_state["item_id"]).quantity == 3


# trace: NFR-SC-05, FR-043, FR-044, FR-045, ADDR-002
@pytest.mark.parametrize("action", ["ship", "deliver", "cancel"])
def test_admin_screen_updates_without_csrf_token_are_rejected(test_support, action):
    test_support.set_now(BASE_TIME)
    buyer = make_user()
    sku = make_sku(stock=5)
    cart.add_item(buyer.pk, sku_id=sku.pk, quantity=1)
    order = orders.place_order(buyer.pk, shipping()).order
    orders.pay(buyer.pk, order.pk)
    if action == "deliver":
        orders.ship(make_admin().pk, order.pk)
    before = Order.objects.filter(pk=order.pk).values_list("status", "tracking_number").get()
    client = Client(enforce_csrf_checks=True)
    client.force_login(make_admin())
    assert client.get(f"/admin/orders/{order.pk}").status_code == 200
    response = client.post(f"/admin/orders/{order.pk}/{action}", {"tracking_number": "TR-1", "back": ""})
    assert response.status_code == 403
    assert Order.objects.filter(pk=order.pk).values_list("status", "tracking_number").get() == before
    # キャンセルが受け付けられていない（在庫を戻していない）
    assert Sku.objects.get(pk=sku.pk).stock_quantity == 4


# trace: NFR-SC-05, FR-004, FR-033, FR-042, ADDR-014
def test_name_and_shipping_values_with_script_are_escaped_on_buyer_and_admin_screens(test_support):
    # 氏名・配送先にスクリプトを含む値を登録して購入者・管理者の各画面に表示し、スクリプトとして出力されないことを確認する
    test_support.set_now(BASE_TIME)
    buyer = make_user("xss.buyer@example.com", name=SCRIPT_NAME)
    cart.add_item(buyer.pk, sku_id=make_sku(stock=5).pk, quantity=1)
    order = orders.place_order(buyer.pk, shipping(recipient_name=SCRIPT_RECIPIENT, address1=SCRIPT_ADDRESS1,
                                                  address2=SCRIPT_ADDRESS2)).order
    buyer_client = Client()
    buyer_client.force_login(buyer)
    admin_client = Client()
    admin_client.force_login(make_admin())
    pages = {
        "buyer_home": buyer_client.get("/"),
        "buyer_orders": buyer_client.get("/orders"),
        "buyer_detail": buyer_client.get(f"/orders/{order.pk}"),
        "buyer_complete": buyer_client.get(f"/orders/{order.pk}/complete"),
        "buyer_payment": buyer_client.get(f"/orders/{order.pk}/payment"),
        "admin_orders": admin_client.get("/admin/orders"),
        "admin_detail": admin_client.get(f"/admin/orders/{order.pk}"),
    }
    for name, response in pages.items():
        assert response.status_code == 200, name
        text = _text(response)
        for raw in (SCRIPT_NAME, SCRIPT_RECIPIENT, SCRIPT_ADDRESS1, SCRIPT_ADDRESS2):
            assert raw not in text, (name, raw)
    escaped_name = "&lt;script&gt;alert(&#x27;name&#x27;)&lt;/script&gt;"
    assert escaped_name in _text(pages["buyer_home"])
    for name in ("buyer_detail", "admin_detail"):
        text = _text(pages[name])
        assert "&lt;script&gt;alert(&#x27;r&#x27;)&lt;/script&gt;" in text, name
        assert "&lt;img src=x onerror=alert(1)&gt;" in text, name
        assert "&quot;&gt;&lt;svg onload=alert(2)&gt;" in text, name
    assert escaped_name in _text(pages["admin_detail"])


# trace: NFR-SC-05, FR-030, ADDR-014
def test_checkout_redisplay_keeps_script_values_escaped(test_support):
    # 入力エラーで入力値を保持して再表示する場合も、値はスクリプトとして出力されない
    test_support.set_now(BASE_TIME)
    buyer = make_user()
    cart.add_item(buyer.pk, sku_id=make_sku(stock=5).pk, quantity=1)
    client = Client()
    client.force_login(buyer)
    response = client.post("/checkout", shipping(recipient_name=SCRIPT_RECIPIENT, address1=SCRIPT_ADDRESS2,
                                                 phone_number="x"))
    assert response.status_code == 200
    text = _text(response)
    assert SCRIPT_RECIPIENT not in text and SCRIPT_ADDRESS2 not in text
    assert 'value="&lt;script&gt;alert(&#x27;r&#x27;)&lt;/script&gt;"' in text
    assert 'value="&quot;&gt;&lt;svg onload=alert(2)&gt;"' in text
    assert Order.objects.count() == 0
