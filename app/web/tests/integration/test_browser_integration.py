# trace: NFR-US-01, NFR-US-02, NFR-US-06, NFR-US-07, NFR-US-09, NFR-US-10, FR-001, FR-002, FR-012, FR-021, FR-022, FR-023, FR-024, FR-025, FR-030, FR-031, FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, ADDR-014, ADDR-017, ADDR-002, ADDR-003, ADDR-004
"""実ブラウザ（Windows 11 の PC にインストールされた Google Chrome・Microsoft Edge）による画面の結合試験。

本番と同じ waitress（ADDR-017）で配信したアプリを、Playwright で操作する（画面 → 同梱 JavaScript（ADDR-014）→
waitress → Django → DB）。期待値は NFR-US-01/02/06/07/09/10 と各 FR の画面操作から導出する。
"""
import sys

import pytest

from cart.models import CartItem
from common.tests.integration import _helpers as h
from orders.models import Order, PaymentRecord

pytestmark = pytest.mark.django_db(transaction=True)


# trace: NFR-US-01, ADDR-017
@pytest.fixture
def served(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    data = h.definition(extra_products=[
        {"code": f"LONG-{index:02d}", "name": f"表示確認用の長い名前の商品{index:02d}" * 3, "description": "説明" * 200,
         "category_codes": ["living"], "registered_at": f"2027-03-{10 + index:02d}T10:00:00+09:00"}
        for index in range(1, 9)], extra_skus=[
        {"sku": f"LONG-{index:02d}-A", "product_code": f"LONG-{index:02d}", "supplier_code": "SUP-IT1",
         "spec_name": "規格名がとても長い在庫単位" * 2, "price": 1234567, "stock_quantity": 50} for index in range(1, 9)])
    ok, _, err = h.load(tmp_path, data)
    assert ok, err
    with h.live_waitress() as base_url:
        yield base_url, test_support


# trace: NFR-US-01, FR-012, FR-021, FR-022, FR-023, FR-024, FR-025, FR-030, FR-031, FR-032, FR-033, FR-034
def _buyer_operations(page, base):
    page.goto(base + "/register")
    page.fill("#email", "browser@example.com")
    page.fill("#password", "Browser2027")
    page.fill("#password_confirmation", "Browser2027")
    page.fill("#name", "画面 操作")
    h.submit(page, "button:has-text('登録する')", dialog=None)
    assert page.url.endswith("/login")
    page.fill("#email", "browser@example.com")
    page.fill("#password", "Browser2027")
    h.submit(page, "form[action='/login'] button", dialog=None)
    page.fill("#header-keyword", "マグ")
    h.submit(page, "form[role=search] button", dialog=None)
    h.submit(page, "a:has-text('ステンレスマグ')", dialog=None)
    page.select_option("#sku_id", str(h.sku("MUG-001-BL").pk))
    page.fill("#quantity", "2")
    h.submit(page, "button:has-text('カートに入れる')", dialog=None)
    assert "（2点）" in page.content()
    page.goto(base + f"/products/{h.product_id('PLATE-002')}")
    page.fill("#quantity", "1")
    h.submit(page, "button:has-text('カートに入れる')", dialog=None)
    page.goto(base + "/cart")
    line = CartItem.objects.get(cart__user__email="browser@example.com", sku__sku="MUG-001-BL").pk
    page.fill(f"#quantity-{line}", "3")
    h.submit(page, f"form[action='/cart/items/{line}/quantity'] button", dialog=None)
    page.fill("#coupon_code", "spring10")
    h.submit(page, "button:has-text('適用する')", dialog=None)
    assert "SPRING10" in page.content()
    h.submit(page, "button:has-text('解除する')", dialog=None)
    plate = CartItem.objects.get(cart__user__email="browser@example.com", sku__sku="PLATE-BLU-02").pk
    h.submit(page, f"form[action='/cart/items/{plate}/delete'] button")
    h.submit(page, "a:has-text('注文手続きへ進む')", dialog=None)
    page.fill("#recipient_name", "画面 操作")
    page.fill("#postal_code", "100-0001")
    page.select_option("#prefecture", "13")
    page.fill("#address1", "テスト区1-2-3")
    page.fill("#phone_number", "03-1234-5678")
    h.submit(page, "button:has-text('注文を確定する')")
    assert page.url.endswith("/complete") and "注文完了" in page.title()
    h.submit(page, "a:has-text('支払へ進む')", dialog=None)
    h.submit(page, "button:has-text('支払う')", dialog=None)
    assert "支払済" in page.content()
    page.goto(base + "/orders")
    order = Order.objects.get(user__email="browser@example.com")
    h.submit(page, f"a:has-text('{order.order_number}')", dialog=None)
    h.submit(page, "button:has-text('キャンセルする')")
    assert "キャンセル済" in page.content()
    page.goto(base + "/products/999999")
    assert "エラー" in page.title()
    return order


# trace: NFR-US-01, FR-040, FR-041, FR-042, FR-043, FR-044, FR-045
def _admin_operations(page, base, order_id, cancel_id):
    h.browser_login(page, base, h.ADMIN_X, h.PASSWORDS[h.ADMIN_X])
    assert page.url.endswith("/admin/orders")
    h.submit(page, "a:has-text('在庫単位一覧')", dialog=None)
    page.fill("#sku", "MUG")
    h.submit(page, "form.search-panel button", dialog=None)
    assert "MUG-001-BL" in page.content()
    page.goto(base + "/admin/orders")
    page.fill("#email", h.BUYER_A)
    h.submit(page, "form.search-panel button", dialog=None)
    h.submit(page, f"a:has-text('{Order.objects.get(pk=order_id).order_number}')", dialog=None)
    page.fill("#tracking_number", "TRK-BROWSER")
    h.submit(page, "button:has-text('出荷登録')")
    h.submit(page, "button:has-text('配達完了登録')")
    page.goto(base + f"/admin/orders/{cancel_id}")
    h.submit(page, "button:has-text('キャンセル')")
    h.submit(page, "button:has-text('ログアウト')", dialog=None)


# trace: NFR-US-01, FR-001, FR-002, FR-030, FR-031, FR-034, FR-043, FR-044, FR-045
@pytest.mark.parametrize("channel", h.BROWSER_CHANNELS)
def test_all_screen_operations_work_in_chrome_and_edge(served, channel):
    base, _ = served
    buyer = h.api(h.BUYER_A)
    paid = h.buy(buyer, ("MUG-001-WH", 1))
    h.pay(buyer, paid["order_id"])
    to_cancel = h.buy(buyer, ("MUG-001-WH", 1))
    with h.browser_page(channel) as page:
        order = _buyer_operations(page, base)
        page.context.clear_cookies()
        _admin_operations(page, base, paid["order_id"], to_cancel["order_id"])
        assert page.errors == []
    order.refresh_from_db()
    assert order.status == "cancelled" and order.paid_at is not None
    assert PaymentRecord.objects.filter(order=order, result="approved").count() == 1
    assert Order.objects.get(pk=paid["order_id"]).status == "delivered"
    assert Order.objects.get(pk=paid["order_id"]).tracking_number == "TRK-BROWSER"
    assert Order.objects.get(pk=to_cancel["order_id"]).status == "cancelled"


# trace: NFR-US-02, NFR-US-06
def _all_screen_paths(served_base):
    buyer = h.api(h.BUYER_A)
    order = h.buy(buyer, *[(f"LONG-{index:02d}-A", 1) for index in range(1, 9)])
    for index in range(1, 9):
        h.add_item(buyer, f"LONG-{index:02d}-A", 1)
    product = h.product_id("LONG-01")
    buyer_paths = ["/", f"/products/{product}", "/cart", "/checkout", f"/orders/{order['order_id']}/complete",
                   f"/orders/{order['order_id']}/payment", "/orders", f"/orders/{order['order_id']}",
                   "/products/999999"]
    admin_paths = ["/admin/skus", "/admin/orders", f"/admin/orders/{order['order_id']}"]
    return buyer_paths, admin_paths


# trace: NFR-US-02
@pytest.mark.parametrize("channel", h.BROWSER_CHANNELS)
def test_every_screen_fits_1280_by_720_without_horizontal_scrollbar(served, channel):
    base, _ = served
    buyer_paths, admin_paths = _all_screen_paths(base)
    overflow = []
    with h.browser_page(channel, 1280, 720) as page:
        for path in ("/register", "/login"):
            page.goto(base + path)
            overflow.append((path,) + tuple(page.evaluate(
                "[document.documentElement.scrollWidth, document.documentElement.clientWidth]")))
        h.browser_login(page, base, h.BUYER_A, h.PASSWORDS[h.BUYER_A])
        for path in buyer_paths:
            page.goto(base + path)
            overflow.append((path,) + tuple(page.evaluate(
                "[document.documentElement.scrollWidth, document.documentElement.clientWidth]")))
        page.context.clear_cookies()
        h.browser_login(page, base, h.ADMIN_X, h.PASSWORDS[h.ADMIN_X])
        for path in admin_paths:
            page.goto(base + path)
            overflow.append((path,) + tuple(page.evaluate(
                "[document.documentElement.scrollWidth, document.documentElement.clientWidth]")))
    assert len(overflow) == 14
    assert [item for item in overflow if item[1] > item[2]] == []


# trace: NFR-US-06, NFR-US-01
def test_screens_render_without_script_errors_on_a_windows_11_pc_in_both_browsers(served):
    base, _ = served
    assert sys.platform == "win32" and sys.getwindowsversion().build >= 22000
    buyer_paths, admin_paths = _all_screen_paths(base)
    for channel in h.BROWSER_CHANNELS:
        with h.browser_page(channel) as page:
            h.browser_login(page, base, h.BUYER_A, h.PASSWORDS[h.BUYER_A])
            for path in buyer_paths:
                response = page.goto(base + path)
                assert response.status in (200, 404) and "MiniCommerce" in page.title(), (channel, path)
            page.context.clear_cookies()
            h.browser_login(page, base, h.ADMIN_X, h.PASSWORDS[h.ADMIN_X])
            for path in admin_paths:
                assert page.goto(base + path).status == 200, (channel, path)
            assert page.errors == [], channel
            assert page.evaluate("navigator.userAgent").find("Windows NT 10.0") >= 0


# trace: NFR-US-07, ADDR-014
def _tab_to(page, condition, limit=150):
    for _ in range(limit):
        page.keyboard.press("Tab")
        if page.evaluate(f"(() => {{ const e = document.activeElement; return !!e && ({condition}); }})()"):
            return
    raise AssertionError(f"Tab キーで到達できない: {condition}")


# trace: NFR-US-07, ADDR-014
def _press_enter_and_wait(page, key="Enter", dialog=None):
    if dialog:
        page.once("dialog", lambda box: box.accept())
    with page.expect_navigation():
        page.keyboard.press(key)


# trace: NFR-US-07, ADDR-014
def _type_into(page, element_id, value):
    _tab_to(page, f"e.id === '{element_id}'")
    page.keyboard.type(value)


# trace: NFR-US-07, FR-001, FR-002, FR-021, FR-030, FR-031, FR-043, ADDR-014
def test_keyboard_only_from_registration_to_payment_and_admin_login_to_shipment(served):
    base, _ = served
    with h.browser_page("chrome") as page:
        page.goto(base + "/")
        _tab_to(page, "e.tagName === 'A' && e.textContent.trim() === 'ログイン'")
        _press_enter_and_wait(page)
        _tab_to(page, "e.tagName === 'A' && e.textContent.trim() === '会員登録'")
        _press_enter_and_wait(page)
        for element_id, value in (("email", "keyboard@example.com"), ("password", "Keyboard2027"),
                                  ("password_confirmation", "Keyboard2027"), ("name", "鍵盤 操作")):
            _type_into(page, element_id, value)
        _tab_to(page, "e.tagName === 'BUTTON' && e.textContent.trim() === '登録する'")
        _press_enter_and_wait(page)
        _type_into(page, "email", "keyboard@example.com")
        _type_into(page, "password", "Keyboard2027")
        _press_enter_and_wait(page)
        _tab_to(page, "e.tagName === 'A' && e.textContent.trim() === 'ステンレスマグ'")
        _press_enter_and_wait(page)
        _type_into(page, "quantity", "1")
        _tab_to(page, "e.tagName === 'BUTTON' && e.textContent.trim() === 'カートに入れる'")
        _press_enter_and_wait(page, key="Space")
        _tab_to(page, "e.tagName === 'A' && e.textContent.trim().startsWith('カート')")
        _press_enter_and_wait(page)
        _tab_to(page, "e.tagName === 'A' && e.textContent.trim() === '注文手続きへ進む'")
        _press_enter_and_wait(page)
        _type_into(page, "recipient_name", "鍵盤 操作")
        _type_into(page, "postal_code", "1000001")
        _tab_to(page, "e.id === 'prefecture'")
        for _ in range(13):
            page.keyboard.press("ArrowDown")
        assert page.evaluate("document.getElementById('prefecture').value") == "13"
        _type_into(page, "address1", "テスト区1-2-3")
        _type_into(page, "phone_number", "0312345678")
        _tab_to(page, "e.tagName === 'BUTTON' && e.textContent.trim() === '注文を確定する'")
        _press_enter_and_wait(page, dialog="accept")
        _tab_to(page, "e.tagName === 'A' && e.textContent.trim() === '支払へ進む'")
        _press_enter_and_wait(page)
        _tab_to(page, "e.type === 'radio' && e.value === 'approve'")
        page.keyboard.press("Space")
        _tab_to(page, "e.tagName === 'BUTTON' && e.textContent.trim() === '支払う'")
        _press_enter_and_wait(page)
        order = Order.objects.get(user__email="keyboard@example.com")
        assert order.status == "paid"
        page.context.clear_cookies()
        page.goto(base + "/")
        _tab_to(page, "e.tagName === 'A' && e.textContent.trim() === 'ログイン'")
        _press_enter_and_wait(page)
        _type_into(page, "email", h.ADMIN_X)
        _type_into(page, "password", h.PASSWORDS[h.ADMIN_X])
        _press_enter_and_wait(page)
        _tab_to(page, f"e.tagName === 'A' && e.textContent.trim() === '{order.order_number}'")
        _press_enter_and_wait(page)
        _type_into(page, "tracking_number", "KEY-1")
        _tab_to(page, "e.tagName === 'BUTTON' && e.textContent.trim() === '出荷登録'")
        _press_enter_and_wait(page, dialog="accept")
        assert page.errors == []
    order.refresh_from_db()
    assert (order.status, order.tracking_number) == ("shipped", "KEY-1")


# trace: NFR-US-09, FR-023, FR-030, FR-034, FR-043, FR-044, ADDR-014
def test_five_irreversible_operations_ask_for_confirmation_and_change_nothing_when_declined(served):
    base, _ = served
    buyer = h.api(h.BUYER_A)
    to_cancel = h.buy(buyer, ("MUG-001-WH", 1))
    to_ship = h.buy(buyer, ("MUG-001-WH", 1))
    h.pay(buyer, to_ship["order_id"])
    line = h.add_item(buyer, "MUG-001-BL", 1).json()["items"][0]["cart_item_id"]
    messages = []

    def decline_then_accept(page, selector, unchanged, changed):
        page.once("dialog", lambda box: (messages.append((box.type, box.message)), box.dismiss()))
        page.click(selector)
        page.wait_for_timeout(300)
        assert unchanged(), selector
        h.submit(page, selector, dialog="accept")
        assert changed(), selector

    with h.browser_page("chrome") as page:
        h.browser_login(page, base, h.BUYER_A, h.PASSWORDS[h.BUYER_A])
        page.goto(base + "/cart")
        decline_then_accept(page, f"form[action='/cart/items/{line}/delete'] button",
                            lambda: CartItem.objects.filter(pk=line).exists(),
                            lambda: not CartItem.objects.filter(pk=line).exists())
        h.add_item(buyer, "MUG-001-BL", 1)
        page.goto(base + "/checkout")
        for selector, value in (("#recipient_name", "確認 操作"), ("#postal_code", "1000001"),
                                ("#address1", "テスト区1"), ("#phone_number", "0312345678")):
            page.fill(selector, value)
        page.select_option("#prefecture", "13")
        orders_before = Order.objects.count()
        decline_then_accept(page, "button:has-text('注文を確定する')",
                            lambda: Order.objects.count() == orders_before,
                            lambda: Order.objects.count() == orders_before + 1)
        page.goto(base + f"/orders/{to_cancel['order_id']}")
        decline_then_accept(page, "button:has-text('キャンセルする')",
                            lambda: Order.objects.get(pk=to_cancel["order_id"]).status == "created",
                            lambda: Order.objects.get(pk=to_cancel["order_id"]).status == "cancelled")
        page.context.clear_cookies()
        h.browser_login(page, base, h.ADMIN_X, h.PASSWORDS[h.ADMIN_X])
        page.goto(base + f"/admin/orders/{to_ship['order_id']}")
        decline_then_accept(page, "button:has-text('出荷登録')",
                            lambda: Order.objects.get(pk=to_ship["order_id"]).status == "paid",
                            lambda: Order.objects.get(pk=to_ship["order_id"]).status == "shipped")
        decline_then_accept(page, "button:has-text('配達完了登録')",
                            lambda: Order.objects.get(pk=to_ship["order_id"]).status == "shipped",
                            lambda: Order.objects.get(pk=to_ship["order_id"]).status == "delivered")
    assert len(messages) == 5 and all(kind == "confirm" and text for kind, text in messages)


# trace: NFR-US-10, FR-030, FR-031, ADDR-014, ADDR-003, ADDR-004
def test_repeated_clicks_while_processing_create_one_order_and_one_payment_in_browser(served):
    base, support = served
    h.add_item(h.api(h.BUYER_A), "MUG-001-BL", 1)
    with h.browser_page("chrome") as page:
        h.browser_login(page, base, h.BUYER_A, h.PASSWORDS[h.BUYER_A])
        page.goto(base + "/checkout")
        for selector, value in (("#recipient_name", "連打 確認"), ("#postal_code", "1000001"),
                                ("#address1", "テスト区1"), ("#phone_number", "0312345678")):
            page.fill(selector, value)
        page.select_option("#prefecture", "13")
        page.on("dialog", lambda box: box.accept())
        with page.expect_navigation():
            page.evaluate("""() => { const b = [...document.querySelectorAll('button')]
                .find(x => x.textContent.trim() === '注文を確定する'); b.click(); b.click(); b.click(); }""")
        assert Order.objects.filter(user__email=h.BUYER_A).count() == 1
        order = Order.objects.get(user__email=h.BUYER_A)
        page.goto(base + f"/orders/{order.pk}/payment")
        support.set_payment_fault("delay", delay_seconds=1)
        with page.expect_navigation():
            page.evaluate("""() => { const b = [...document.querySelectorAll('button')]
                .find(x => x.textContent.trim() === '支払う'); b.click(); b.click(); b.click(); }""")
        support.clear_payment_fault()
        assert page.errors == []
    assert PaymentRecord.objects.filter(order=order).count() == 1
    assert len([r for r in support.payment_requests() if r.order_number == order.order_number]) == 1
    order.refresh_from_db()
    assert order.status == "paid"


# trace: NFR-US-10, FR-030, FR-031, ADDR-003, ADDR-004
def test_concurrent_resubmission_of_screen_forms_updates_only_once(served):
    _, support = served
    h.add_item(h.api(h.BUYER_A), "MUG-001-BL", 1)
    screen = h.screen(h.BUYER_A)
    twin = h.screen()
    twin.cookies = screen.cookies
    results, _ = h.run_simultaneously([lambda c=c: c.post("/checkout", dict(h.SHIPPING)) for c in (screen, twin)])
    assert sorted(response.status_code for response in results) == [302, 302]
    assert Order.objects.filter(user__email=h.BUYER_A).count() == 1
    order = Order.objects.get(user__email=h.BUYER_A)
    paid, _ = h.run_simultaneously([lambda c=c: c.post(f"/orders/{order.pk}/payment", {"mock_instruction": "approve"})
                                    for c in (screen, twin)])
    assert PaymentRecord.objects.filter(order=order).count() == 1
    assert len([r for r in support.payment_requests() if r.order_number == order.order_number]) == 1
    assert Order.objects.get(pk=order.pk).status == "paid"
