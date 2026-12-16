# trace: FR-001, FR-012, FR-021, FR-024, FR-030, FR-031, FR-033, NFR-SC-05, NFR-US-03, NFR-US-04, NFR-US-05, NFR-US-08, NFR-LG-02, NFR-LG-06, NFR-LG-08, NFR-LG-09, AC-UC-001-018, AC-UC-003-013, AC-UC-004-023, AC-UC-006-028, ADDR-002, ADDR-008, ADDR-014
"""画面の結合試験（ブラウザ相当の Django テストクライアント → web → 各 services → DB → テンプレート）。

期待値は NFR-SC-05（XSS・CSRF）、NFR-US-03/04/05/08、NFR-LG-02/06/08/09、FR の画面表示の規定（UI 要件）から導出する。
"""
import re
from html.parser import HTMLParser

import pytest
from django.test import Client

from accounts.models import User
from cart.models import CartItem
from common.tests.integration import _helpers as h
from orders.models import Order

pytestmark = pytest.mark.django_db

XSS_NAME = '<script>window.__xss=1</script>"\'&'
XSS_PRODUCT = '<img src=x onerror="window.__xss=2">マグ'
XSS_ADDRESS = "<script>window.__xss=3</script>町1-2"
JIS_NAME = "𠮟野 丂𠂉"
JIS_ADDRESS = "髙﨑市𩸽町1-2"


# trace: FR-001, ADDR-002
@pytest.fixture
def site(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    data = h.definition(
        extra_users=[{"email": "xss@example.com", "password": "XssUser-2027", "name": XSS_NAME, "role": "buyer"}],
        extra_products=[{"code": "XSS-001", "name": XSS_PRODUCT, "description": "<b>説明</b><script>x()</script>",
                         "category_codes": ["living"], "registered_at": "2027-03-20T10:00:00+09:00"}],
        extra_skus=[{"sku": "XSS-001-A", "product_code": "XSS-001", "supplier_code": "SUP-IT1",
                     "spec_name": "<i>規格</i>", "price": 1000, "stock_quantity": 10}])
    ok, _, err = h.load(tmp_path, data)
    assert ok, err
    return test_support


# trace: NFR-SC-05, ADDR-002
def _csrf_client(email, password):
    client = Client(enforce_csrf_checks=True)
    client.get("/login")
    token = client.cookies["csrftoken"].value
    response = client.post("/login", {"email": email, "password": password, "next": "", "csrfmiddlewaretoken": token})
    assert response.status_code == 302
    return client


# trace: NFR-SC-05, NFR-US-05
def _screens_for(order_id, product_pk):
    buyer = [("/", "商品一覧"), (f"/products/{product_pk}", "商品詳細"), ("/cart", "カート"),
             ("/checkout", "注文手続き"), (f"/orders/{order_id}/complete", "注文完了"),
             (f"/orders/{order_id}/payment", "支払"), ("/orders", "注文履歴"), (f"/orders/{order_id}", "注文詳細")]
    admin = [("/admin/skus", "在庫単位一覧"), ("/admin/orders", "注文一覧"), (f"/admin/orders/{order_id}", "注文詳細")]
    return buyer, admin


# trace: NFR-SC-05, ADDR-002
def test_script_values_in_names_products_and_addresses_are_escaped_on_every_screen(site):
    buyer = h.api("xss@example.com", "XssUser-2027")
    order = h.buy(buyer, ("XSS-001-A", 1), recipient_name=XSS_NAME[:40], address1=XSS_ADDRESS, address2=XSS_ADDRESS)
    h.add_item(buyer, "XSS-001-A", 1)
    product_pk = h.product_id("XSS-001")
    buyer_screens, admin_screens = _screens_for(order["order_id"], product_pk)
    pages = []
    buyer_client = h.screen("xss@example.com", "XssUser-2027")
    for path, _ in buyer_screens:
        response = buyer_client.get(path)
        assert response.status_code == 200, path
        pages.append((path, h.text(response)))
    admin_client = h.screen(h.ADMIN_X)
    for path, _ in admin_screens:
        pages.append((path, h.text(admin_client.get(path))))
    pages.append(("/products/999999", h.text(buyer_client.get("/products/999999"))))
    for path, page in pages:
        for raw in ("<script>window.__xss", "<img src=x", "<i>規格</i>", "<b>説明</b>", "<script>x()"):
            assert raw not in page, (path, raw)
    joined = "\n".join(page for _, page in pages)
    assert "&lt;script&gt;window.__xss=1&lt;/script&gt;" in joined
    assert "&lt;img src=x onerror=" in joined and "&lt;script&gt;window.__xss=3" in joined
    assert "&lt;i&gt;規格&lt;/i&gt;" in joined


# trace: NFR-SC-05, ADDR-002, ADDR-014
def test_screen_updates_without_token_or_from_another_origin_are_rejected_and_change_nothing(site):
    buyer = h.api(h.BUYER_A)
    paid = h.buy(buyer, ("MUG-001-WH", 1))
    h.pay(buyer, paid["order_id"])
    created = h.buy(buyer, ("MUG-001-BL", 1))
    item = h.add_item(buyer, "PLATE-BLU-02", 1).json()["items"][0]["cart_item_id"]
    buyer_client = _csrf_client(h.BUYER_A, h.PASSWORDS[h.BUYER_A])
    admin_client = _csrf_client(h.ADMIN_X, h.PASSWORDS[h.ADMIN_X])
    anonymous = Client(enforce_csrf_checks=True)
    anonymous.get("/login")
    product = h.product_id("MUG-001")
    targets = [
        (anonymous, "/register", {"email": "csrf@example.com", "password": "Csrf2027pass",
                                  "password_confirmation": "Csrf2027pass", "name": "偽 登録"}),
        (anonymous, "/login", {"email": h.BUYER_B, "password": h.PASSWORDS[h.BUYER_B], "next": ""}),
        (buyer_client, f"/products/{product}/cart", {"sku_id": h.sku("MUG-001-BL").pk, "quantity": "1"}),
        (buyer_client, f"/cart/items/{item}/quantity", {"quantity": "5"}),
        (buyer_client, f"/cart/items/{item}/delete", {}),
        (buyer_client, "/cart/coupon", {"coupon_code": "SPRING10"}),
        (buyer_client, "/checkout", dict(h.SHIPPING)),
        (buyer_client, f"/orders/{created['order_id']}/payment", {"mock_instruction": "approve"}),
        (buyer_client, f"/orders/{created['order_id']}/cancel", {}),
        (admin_client, f"/admin/orders/{paid['order_id']}/ship", {"tracking_number": "CSRF-1"}),
        (admin_client, f"/admin/orders/{paid['order_id']}/cancel", {}),
        (buyer_client, "/logout", {"return_to": "/"}),
    ]
    before = h.db_snapshot()
    for client, path, fields in targets:
        missing = client.post(path, fields)
        assert missing.status_code == 403, path
        assert h.internal_info(h.text(missing)) == [] and "<title>" in h.text(missing)
        foreign = client.post(path, {**fields, "csrfmiddlewaretoken": client.cookies["csrftoken"].value},
                              HTTP_ORIGIN="http://attacker.example", HTTP_REFERER="http://attacker.example/x")
        assert foreign.status_code == 403, path
    assert h.db_snapshot() == before
    assert not User.objects.filter(email="csrf@example.com").exists()
    assert buyer_client.get("/cart").status_code == 200
    accepted = buyer_client.post(f"/cart/items/{item}/quantity",
                                 {"quantity": "2", "csrfmiddlewaretoken": buyer_client.cookies["csrftoken"].value})
    assert accepted.status_code == 302
    assert CartItem.objects.get(pk=item).quantity == 2


# trace: NFR-US-03, FR-001, FR-030, FR-033
def test_jis_level3_and_level4_kanji_are_stored_and_displayed_identically(site):
    client = Client()
    client.post("/register", {"email": "jis@example.com", "password": "JisChar2027", "password_confirmation":
                              "JisChar2027", "name": JIS_NAME})
    assert User.objects.get(email="jis@example.com").name == JIS_NAME
    api = h.api("jis@example.com", "JisChar2027")
    order = h.buy(api, ("MUG-001-BL", 1), recipient_name=JIS_NAME, address1=JIS_ADDRESS)
    screen = h.screen("jis@example.com", "JisChar2027")
    detail = h.text(screen.get(f"/orders/{order['order_id']}"))
    assert JIS_NAME in detail and JIS_ADDRESS in detail and f"{JIS_NAME}さん" in detail
    assert api.get(f"/api/orders/{order['order_id']}").json()["shipping_address"]["address1"] == JIS_ADDRESS
    admin = h.text(h.screen(h.ADMIN_X).get(f"/admin/orders/{order['order_id']}"))
    assert JIS_NAME in admin and JIS_ADDRESS in admin
    assert '<html lang="ja">' in detail


# trace: NFR-US-04, AC-UC-001-018, AC-UC-006-028
def _field_blocks(page):
    blocks = {}
    for block in re.findall(r"<p>(.*?)</p>", page, flags=re.S):
        match = re.search(r'(?:id|for)="([a-z_0-9]+)"', block)
        if match:
            blocks[match.group(1)] = block
    return blocks


# trace: NFR-US-04, AC-UC-001-018, AC-UC-006-028
def test_multiple_input_errors_are_shown_next_to_each_field_and_inputs_are_kept(site):
    response = Client().post("/register", {"email": "bad-mail", "password": "short", "password_confirmation": "x",
                                           "name": ""})
    assert response.status_code == 200
    blocks = _field_blocks(h.text(response))
    flagged = {name for name, block in blocks.items() if 'class="field-error"' in block}
    assert flagged == {"email", "password", "password_confirmation", "name"}
    assert 'value="bad-mail"' in blocks["email"] and 'value=""' in blocks["password"]
    client = h.screen(h.BUYER_A)
    h.add_item(h.api(h.BUYER_A), "MUG-001-BL", 1)
    page = client.post("/checkout", {**h.SHIPPING, "recipient_name": "", "postal_code": "12-345",
                                     "phone_number": "abc"})
    assert page.status_code == 200
    blocks = _field_blocks(h.text(page))
    flagged = {name for name, block in blocks.items() if 'class="field-error"' in block}
    assert flagged == {"recipient_name", "postal_code", "phone_number"}
    assert 'value="12-345"' in blocks["postal_code"] and 'value="abc"' in blocks["phone_number"]
    assert 'value="テスト区青葉町1-2-3"' in blocks["address1"]
    assert Order.objects.count() == 0


# trace: NFR-US-08, FR-012, FR-021, FR-030, FR-031, FR-033, AC-UC-004-023
def test_logged_in_buyer_reaches_payment_completion_within_seven_screens(site):
    client = h.screen(h.BUYER_A)
    visited = []

    def visit(path):
        response = client.get(path)
        assert response.status_code == 200, path
        visited.append(re.search(r"<title>(.*?)｜MiniCommerce</title>", h.text(response)).group(1))
        return response

    listing = visit("/")
    product_path = re.search(r'href="(/products/\d+)">ステンレスマグ<', h.text(listing)).group(1)
    visit(product_path)
    added = client.post(f"{product_path}/cart", {"sku_id": h.sku("MUG-001-BL").pk, "quantity": "1"})
    assert added.status_code == 302
    assert "（1点）" in h.text(client.get(added["Location"]))
    visit("/cart")
    visit("/checkout")
    placed = client.post("/checkout", dict(h.SHIPPING))
    assert placed.status_code == 302 and placed["Location"].endswith("/complete")
    complete = visit(placed["Location"])
    payment_path = re.search(r'href="(/orders/\d+/payment)"', h.text(complete)).group(1)
    visit(payment_path)
    paid = client.post(payment_path, {"mock_instruction": "approve"})
    assert paid.status_code == 302
    visit(paid["Location"])
    assert visited == ["商品一覧", "商品詳細", "カート", "注文手続き", "注文完了", "支払（模擬決済）", "注文詳細"]
    assert len(visited) <= 7
    assert Order.objects.get().status == "paid"


# trace: NFR-LG-02, AC-UC-003-013
def test_prices_show_tax_inclusive_first_with_tax_exclusive_and_breakdown_shows_tax_and_total(site):
    buyer = h.api(h.BUYER_A)
    order = h.buy(buyer, ("GLS-003-S", 1))
    h.add_item(buyer, "GLS-003-S", 2)
    client = h.screen(h.BUYER_A)
    pair = "1,098円（税込）／999円（税抜）"
    for path in ("/", f"/products/{h.product_id('GLS-003')}", "/cart", "/checkout", f"/orders/{order['order_id']}"):
        page = h.text(client.get(path))
        assert pair in page, path
    for path in ("/cart", "/checkout", f"/orders/{order['order_id']}"):
        page = h.text(client.get(path))
        assert "消費税額" in page and "合計（税込）" in page, path
    complete = h.text(client.get(f"/orders/{order['order_id']}/complete"))
    assert "合計（税込）" in complete and "1,648円" in complete
    admin_page = h.text(h.screen(h.ADMIN_X).get(f"/admin/orders/{order['order_id']}"))
    assert pair in admin_page and "消費税額" in admin_page


# trace: NFR-US-05, NFR-LG-08, ADDR-014
class _Audit(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lang = None
        self.title = ""
        self._in_title = False
        self.ids, self.labels, self.controls, self.images, self.problems = [], set(), [], [], []
        self._label_depth = 0
        self._button = None
        self._link = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "html":
            self.lang = attributes.get("lang")
        if tag == "title":
            self._in_title = True
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if tag == "label":
            self._label_depth += 1
            if attributes.get("for"):
                self.labels.add(attributes["for"])
        if tag in ("input", "select", "textarea") and attributes.get("type") not in ("hidden", "submit"):
            self.controls.append((attributes.get("id"), self._label_depth > 0 or bool(attributes.get("aria-label"))))
        if tag == "img":
            self.images.append(attributes.get("alt"))
        if attributes.get("tabindex") not in (None, "0", "-1") or any(name.startswith("on") for name in attributes):
            self.problems.append((tag, attributes))
        if tag == "button":
            self._button = ""
        if tag == "a":
            self._link = ""

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "label":
            self._label_depth -= 1
        if tag == "button":
            if not (self._button or "").strip():
                self.problems.append(("button-without-name", {}))
            self._button = None
        if tag == "a":
            if not (self._link or "").strip():
                self.problems.append(("link-without-text", {}))
            self._link = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._button is not None:
            self._button += data
        if self._link is not None:
            self._link += data


# trace: NFR-US-05, NFR-LG-08, ADDR-014
def test_every_screen_meets_machine_checkable_jis_x_8341_level_a_criteria(site):
    buyer = h.api(h.BUYER_A)
    order = h.buy(buyer, ("MUG-001-BL", 1))
    h.add_item(buyer, "MUG-001-BL", 1)
    buyer_screens, admin_screens = _screens_for(order["order_id"], h.product_id("MUG-001"))
    pages = [(path, Client().get(path)) for path in ("/register", "/login")]
    client = h.screen(h.BUYER_A)
    pages += [(path, client.get(path)) for path, _ in buyer_screens]
    admin = h.screen(h.ADMIN_X)
    pages += [(path, admin.get(path)) for path, _ in admin_screens]
    pages.append(("SCR-901", client.get("/products/999999")))
    titles = set()
    for path, response in pages:
        audit = _Audit()
        audit.feed(h.text(response))
        assert audit.lang == "ja", path
        assert audit.title.strip() and "MiniCommerce" in audit.title, path
        titles.add(audit.title)
        assert len(audit.ids) == len(set(audit.ids)), (path, audit.ids)
        for control_id, wrapped in audit.controls:
            assert wrapped or control_id in audit.labels, (path, control_id)
        assert all(alt for alt in audit.images), path
        assert audit.problems == [], (path, audit.problems)
    assert len(titles) >= 12


# trace: NFR-LG-09, FR-030
def test_prefecture_uses_the_47_jis_x_0401_codes_on_api_and_screen(site):
    buyer = h.api(h.BUYER_A)
    h.add_item(buyer, "MUG-001-WH", 5)
    for code in ("00", "48", "1", "AB", "013"):
        response = h.place_order(buyer, prefecture=code)
        assert response.status_code == 400 and response.json()["error"]["details"][0]["field"] == "prefecture"
    page = h.text(h.screen(h.BUYER_A).get("/checkout"))
    options = re.findall(r'<option value="(\d{2})"[^>]*>([^<]+)</option>', page)
    assert [code for code, _ in options] == [f"{number:02d}" for number in range(1, 48)]
    assert dict(options)["01"] == "北海道" and dict(options)["13"] == "東京都" and dict(options)["47"] == "沖縄県"
    first = h.place_order(buyer, prefecture="01")
    assert first.status_code == 201 and first.json()["shipping_address"]["prefecture"] == "01"
    h.add_item(buyer, "MUG-001-WH", 1)
    last = h.place_order(buyer, prefecture="47")
    assert last.status_code == 201
    assert "沖縄県" in h.text(h.screen(h.BUYER_A).get(f"/orders/{last.json()['order_id']}"))


# trace: NFR-LG-06, FR-021, FR-024, FR-030, ADDR-008
def test_business_rules_give_the_same_decision_on_screen_and_api(site):
    api, screen = h.api(h.BUYER_A), h.screen(h.BUYER_B)
    product = h.product_id("MUG-001")
    sku_id = h.sku("MUG-001-BL").pk
    assert h.error_code(h.add_item(api, "MUG-001-BL", 11)) == "QUANTITY_LIMIT_EXCEEDED"
    over = screen.post(f"/products/{product}/cart", {"sku_id": sku_id, "quantity": "11"})
    assert over.status_code == 200 and "10個まで" in h.text(over)
    assert h.error_code(h.add_item(api, "TRV-009-NA", 2)) == "INSUFFICIENT_STOCK"
    shortage = screen.post(f"/products/{h.product_id('TRV-009')}/cart", {"sku_id": h.sku("TRV-009-NA").pk,
                                                                         "quantity": "2"})
    assert "在庫が不足" in h.text(shortage)
    for client_value in ("-1", "0", "1.5"):
        assert screen.post(f"/products/{product}/cart", {"sku_id": sku_id, "quantity": client_value}).status_code \
            == 200
    assert h.api(h.BUYER_B).get("/api/cart").json()["items"] == []
    h.add_item(api, "MUG-001-BL", 1)
    assert h.error_code(api.post("/api/cart/coupon", {"coupon_code": "MIN3000"}, format="json")) == \
        "MINIMUM_PURCHASE_NOT_MET"
    screen.post(f"/products/{product}/cart", {"sku_id": sku_id, "quantity": "1"})
    coupon = screen.post("/cart/coupon", {"coupon_code": "MIN3000"})
    assert coupon.status_code == 200 and "3,000円" in h.text(coupon)
    priced = screen.post("/checkout", {**h.SHIPPING, "unit_price": "1", "total_amount": "1"})
    assert priced.status_code == 302
    order = Order.objects.get(user__email=h.BUYER_B)
    assert order.total_amount == 1500 + 500 + 200
