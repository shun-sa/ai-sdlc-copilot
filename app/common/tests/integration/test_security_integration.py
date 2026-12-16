# trace: NFR-SC-03, NFR-SC-04, NFR-SC-10, NFR-SC-21, NFR-SC-24, NFR-LG-01, NFR-LG-07, FR-001, FR-002, FR-011, FR-012, FR-020, FR-021, FR-024, FR-030, FR-031, FR-032, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, ADDR-001, ADDR-002, ADDR-005, ADDR-006, ADDR-007, ADDR-008, ADDR-010, ADDR-013
"""セキュリティの結合試験（画面の表示制御を経由しない要求 → 認証・認可・入力検証 → services → DB）。

期待値は NFR-SC-03/04/10/21/24、NFR-LG-01/07（VUL-01〜VUL-13）と ADDR-001/002/008/013 から導出する。
"""
import json
from dataclasses import asdict
from unittest import mock
from urllib.parse import quote, quote_plus

import psycopg
import pytest
from django.db import connections
from django.test import Client
from django.utils.html import escape

from accounts.models import User
from common.tests.integration import _helpers as h
from orders.models import Order

pytestmark = pytest.mark.django_db

ATTACKS = ["' OR '1'='1", "1; DROP TABLE accounts_user;--", "\" OR 1=1 --", "1' UNION SELECT password FROM "
           "accounts_user--", "; ls -la /", "| cat /etc/passwd", "`id`", "$(whoami)", "%27%20OR%201%3D1"]


# trace: NFR-SC-03, ADDR-006
@pytest.fixture
def world(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    ok, _, err = h.load(tmp_path)
    assert ok, err
    buyer_a = h.api(h.BUYER_A)
    order = h.buy(buyer_a, ("MUG-001-WH", 2), recipient_name="秘密 花子", address1="秘密区1-2-3",
                  phone_number="09011112222")
    paid = h.buy(buyer_a, ("MUG-001-BL", 1))
    h.pay(buyer_a, paid["order_id"])
    item = h.add_item(buyer_a, "PLATE-BLU-02", 1).json()["items"][0]["cart_item_id"]
    return {"support": test_support, "order": order, "paid": paid, "item": item, "buyer_a": buyer_a}


# trace: NFR-SC-03, ADDR-008
def _api_matrix(world):
    order, paid, item = world["order"]["order_id"], world["paid"]["order_id"], world["item"]
    buyer_only = [("get", "/api/cart", None), ("post", "/api/cart/items", {"sku_id": h.sku("MUG-001-BL").pk,
                                                                          "quantity": 1}),
                  ("patch", f"/api/cart/items/{item}", {"quantity": 2}), ("delete", f"/api/cart/items/{item}", None),
                  ("post", "/api/cart/coupon", {"coupon_code": "SPRING10"}), ("delete", "/api/cart/coupon", None),
                  ("post", "/api/orders", dict(h.SHIPPING)), ("get", "/api/orders", None),
                  ("get", f"/api/orders/{order}", None), ("post", f"/api/orders/{order}/payment", {}),
                  ("post", f"/api/orders/{order}/cancel", None)]
    admin_only = [("get", "/api/admin/skus", None), ("get", "/api/admin/orders", None),
                  ("get", f"/api/admin/orders/{paid}", None), ("post", f"/api/admin/orders/{paid}/ship", {}),
                  ("post", f"/api/admin/orders/{paid}/deliver", None), ("post", f"/api/admin/orders/{paid}/cancel", None)]
    either = [("post", "/api/auth/logout", None), ("get", "/api/auth/me", None)]
    return buyer_only, admin_only, either


# trace: NFR-SC-03, ADDR-001, ADDR-008
def _call(client, method, path, body):
    if body is None:
        return getattr(client, method)(path)
    return getattr(client, method)(path, body, format="json")


# trace: NFR-SC-03, FR-020, FR-030, FR-033, FR-034, FR-040, FR-041, FR-042, FR-043, FR-044, FR-045, ADDR-001, ADDR-008
def test_every_api_rejects_anonymous_wrong_role_and_other_buyers_without_changing_data(world):
    buyer_only, admin_only, either = _api_matrix(world)
    before = h.db_snapshot()
    anonymous, admin, buyer_b = h.api(), h.api(h.ADMIN_X), h.api(h.BUYER_B)
    for method, path, body in buyer_only + admin_only + either:
        response = _call(anonymous, method, path, body)
        assert response.status_code == 401 and h.error_code(response) == "AUTHENTICATION_REQUIRED", path
        assert response.has_header("WWW-Authenticate")
        invalid_body = _call(anonymous, method, path, {"quantity": "x", "coupon_code": "!!"} if body else None)
        assert invalid_body.status_code == 401, path
    for method, path, body in buyer_only:
        response = _call(admin, method, path, body)
        assert response.status_code == 403 and h.error_code(response) == "PERMISSION_DENIED", path
    for method, path, body in admin_only:
        response = _call(buyer_b, method, path, body)
        assert response.status_code == 403 and h.error_code(response) == "PERMISSION_DENIED", path
    order = world["order"]["order_id"]
    for method, path, body in (("get", f"/api/orders/{order}", None), ("post", f"/api/orders/{order}/payment", {}),
                               ("post", f"/api/orders/{order}/cancel", None),
                               ("patch", f"/api/cart/items/{world['item']}", {"quantity": 3}),
                               ("delete", f"/api/cart/items/{world['item']}", None)):
        response = _call(buyer_b, method, path, body)
        assert response.status_code == 404 and h.error_code(response) == "NOT_FOUND", path
        assert response.json() == _call(buyer_b, method, path.replace(str(order), "999999").replace(
            str(world["item"]), "999999"), body).json()
    after = h.db_snapshot()
    after["carts"] = [row for row in after["carts"] if row in before["carts"]]
    assert after == before
    for public in ("/api/categories", "/api/products", f"/api/products/{h.product_id('MUG-001')}"):
        assert anonymous.get(public).status_code == 200


# trace: NFR-SC-03, ADDR-002
def test_every_screen_rejects_anonymous_wrong_role_and_other_buyers_without_changing_data(world):
    order, paid = world["order"]["order_id"], world["paid"]["order_id"]
    buyer_pages = ["/cart", "/checkout", "/orders", f"/orders/{order}", f"/orders/{order}/complete",
                   f"/orders/{order}/payment"]
    admin_pages = ["/admin/skus", "/admin/orders", f"/admin/orders/{paid}"]
    buyer_posts = [(f"/products/{h.product_id('MUG-001')}/cart", {"sku_id": h.sku("MUG-001-BL").pk, "quantity": "1"}),
                   (f"/cart/items/{world['item']}/quantity", {"quantity": "2"}),
                   (f"/cart/items/{world['item']}/delete", {}), ("/cart/coupon", {"coupon_code": "SPRING10"}),
                   ("/cart/coupon/delete", {}), ("/checkout", dict(h.SHIPPING)),
                   (f"/orders/{order}/payment", {"mock_instruction": "approve"}), (f"/orders/{order}/cancel", {})]
    admin_posts = [(f"/admin/orders/{paid}/ship", {"tracking_number": "X-1"}), (f"/admin/orders/{paid}/deliver", {}),
                   (f"/admin/orders/{paid}/cancel", {})]
    before = h.db_snapshot()
    visitor, admin, buyer_b = Client(), h.screen(h.ADMIN_X), h.screen(h.BUYER_B)
    for path in buyer_pages + admin_pages:
        response = visitor.get(path)
        assert response.status_code == 302 and response["Location"].startswith("/login?next="), path
    for path, fields in buyer_posts + admin_posts:
        response = visitor.post(path, fields)
        assert response.status_code == 302 and response["Location"].startswith("/login"), path
    for path in buyer_pages:
        assert admin.get(path).status_code == 403, path
    for path, fields in buyer_posts:
        assert admin.post(path, fields).status_code == 403, path
    for path in admin_pages:
        assert buyer_b.get(path).status_code == 403, path
    for path, fields in admin_posts:
        assert buyer_b.post(path, fields).status_code == 403, path
    for path in (f"/orders/{order}", f"/orders/{order}/complete", f"/orders/{order}/payment"):
        assert buyer_b.get(path).status_code == 404, path
    for path, fields in ((f"/orders/{order}/payment", {"mock_instruction": "approve"}), (f"/orders/{order}/cancel", {}),
                         (f"/cart/items/{world['item']}/quantity", {"quantity": "4"}),
                         (f"/cart/items/{world['item']}/delete", {})):
        assert buyer_b.post(path, fields).status_code == 404, path
    after = h.db_snapshot()
    after["carts"] = [row for row in after["carts"] if row in before["carts"]]
    assert after == before
    assert admin.get(f"/products/{h.product_id('MUG-001')}").status_code == 200


# trace: NFR-SC-04, ADDR-008
def _without_echo(text_value, attack):
    """利用者の入力の再表示（そのまま・HTML エスケープ・JSON・URL エンコード）を除いた応答（内部情報の判定用）。"""
    forms = {attack, escape(attack), json.dumps(attack)[1:-1], quote(attack), quote(attack, safe=""), quote_plus(attack)}
    forms |= {escape(form) for form in list(forms)}
    for form in sorted(forms, key=len, reverse=True):
        text_value = text_value.replace(form, "")
    return text_value


# trace: NFR-SC-04, FR-001, FR-002, FR-011, FR-021, FR-024, FR-030, FR-031, FR-040, FR-041, FR-043, ADDR-008
def test_injection_strings_in_every_input_are_rejected_or_treated_as_text(world, tmp_path):
    marker = tmp_path / "pwned.txt"
    attacks = ATTACKS + [f"; echo x > {marker}", f"$(touch {marker})", f"`touch {marker}`"]
    buyer, admin, anonymous = world["buyer_a"], h.api(h.ADMIN_X), h.api()
    statuses = set()
    order = world["order"]["order_id"]
    for attack in attacks:
        before = h.db_snapshot()
        responses = [
            anonymous.post("/api/auth/login", {"email": attack, "password": attack}, format="json"),
            anonymous.post("/api/auth/register", {"email": attack, "password": attack,
                                                  "password_confirmation": attack, "name": attack}, format="json"),
            anonymous.get("/api/products", {"keyword": attack[:50]}),
            anonymous.get("/api/products", {"category_id": attack, "sort": attack, "page": attack}),
            anonymous.get(f"/api/products/{attack}"),
            buyer.post("/api/cart/items", {"sku_id": attack, "quantity": attack}, format="json"),
            buyer.patch(f"/api/cart/items/{attack}", {"quantity": 1}, format="json"),
            buyer.post("/api/cart/coupon", {"coupon_code": attack}, format="json"),
            buyer.post("/api/orders", {key: attack for key in h.SHIPPING}, format="json"),
            buyer.get("/api/orders", {"page": attack}),
            buyer.get(f"/api/orders/{attack}"),
            buyer.post(f"/api/orders/{order}/payment", {"mock_instruction": attack}, format="json"),
            admin.get("/api/admin/skus", {"sku": attack, "product_name": attack, "supplier_code": attack,
                                          "low_stock_only": attack, "page": attack}),
            admin.get("/api/admin/skus", {"product_name": attack}),
            admin.get("/api/admin/orders", {"order_number": attack, "status": attack, "ordered_from": attack,
                                            "ordered_to": attack, "email": attack, "page": attack}),
            admin.get("/api/admin/orders", {"email": attack}),
            admin.post(f"/api/admin/orders/{world['paid']['order_id']}/ship", {"tracking_number": attack},
                       format="json"),
            Client().get("/", {"keyword": attack[:50]}),
            Client().post("/login", {"email": attack, "password": attack, "next": attack}),
            h.screen(h.ADMIN_X).get("/admin/orders", {"email": attack, "order_number": attack}),
        ]
        for response in responses:
            statuses.add(response.status_code)
            assert response.status_code in (200, 302, 400, 401, 404, 409), (attack, response.status_code)
            assert h.internal_info(_without_echo(h.text(response), attack)) == [], attack
        assert h.db_snapshot() == before, attack
    named = h.api().post("/api/auth/register", {"email": "inject@example.com", "password": "Inject2027x",
                                                "password_confirmation": "Inject2027x", "name": ATTACKS[1]},
                         format="json")
    assert named.status_code == 201 and User.objects.get(email="inject@example.com").name == ATTACKS[1]
    loaded = h.definition(extra_products=[{"code": "INJ-001", "name": ATTACKS[0], "description": ATTACKS[4],
                                           "category_codes": ["living"], "registered_at": "2027-03-20T10:00:00+09:00"}],
                          extra_skus=[{"sku": "INJ-001-A", "product_code": "INJ-001", "supplier_code": "SUP-INJ",
                                       "spec_name": ATTACKS[2], "price": 100, "stock_quantity": 1}])
    loaded["users"] = [{"email": "loader-inject@example.com", "password": "Loader2027x", "name": ATTACKS[3],
                        "role": "buyer"}]
    loaded["suppliers"] = [{"code": "SUP-INJ", "name": ATTACKS[5]}]
    loaded["categories"], loaded["coupons"] = [], []
    loaded["products"] = loaded["products"][-1:]
    loaded["products"][0]["category_codes"] = []
    loaded["skus"] = loaded["skus"][-1:]
    ok, _, err = h.load(tmp_path, loaded, name="inject.json")
    assert ok, err
    assert User.objects.get(email="loader-inject@example.com").name == ATTACKS[3]
    assert h.api().get(f"/api/products/{h.product_id('INJ-001')}").json()["name"] == ATTACKS[0]
    assert not marker.exists()
    assert 500 not in statuses and User.objects.count() == 6 and Order.objects.count() == 2


# trace: NFR-SC-10, ADDR-008, ADDR-013
def test_error_responses_for_unknown_paths_bad_requests_and_system_errors_hide_internals(world):
    client, screen = world["buyer_a"], h.screen(h.BUYER_A)
    checks = [
        (client.get("/api/no-such-resource"), 404, "NOT_FOUND"),
        (client.delete("/api/products"), 405, "METHOD_NOT_ALLOWED"),
        (client.options("/api/products"), 405, "METHOD_NOT_ALLOWED"),
        (client.post("/api/orders", "{broken", content_type="application/json"), 400, "VALIDATION_ERROR"),
        (client.post("/api/orders", "[1, 2]", content_type="application/json"), 400, "VALIDATION_ERROR"),
        (client.get("/api/orders/" + "9" * 40), 404, "NOT_FOUND"),
    ]
    for response, status, code in checks:
        assert response.status_code == status and h.error_code(response) == code
        assert set(response.json()["error"]) == {"code", "message", "details", "context"}
        assert h.internal_info(h.text(response) + json.dumps(dict(response.headers))) == []
    broken = json.loads(h.text(checks[3][0]))["error"]["details"]
    assert broken == [{"field": "body", "reason": broken[0]["reason"]}]
    assert "Allow" in checks[1][0]
    for path in ("/no-such-screen", "/products/abc", "/orders/999999"):
        page = screen.get(path)
        assert page.status_code == 404 and "<title>" in h.text(page) and h.internal_info(h.text(page)) == []
    world["support"].enable_failure_point("order_place.after_stock_decrement")
    h.add_item(client, "MUG-001-BL", 1)
    failed = h.place_order(client)
    assert failed.status_code == 500 and h.error_code(failed) == "INTERNAL_ERROR"
    assert failed.json()["error"]["details"] == [] and failed.json()["error"]["context"] == {}
    assert h.internal_info(h.text(failed)) == []
    screen.raise_request_exception = False
    screen_failed = screen.post("/checkout", dict(h.SHIPPING))
    assert screen_failed.status_code == 500 and h.internal_info(h.text(screen_failed)) == []


# trace: NFR-SC-10, ADDR-008, ADDR-002
@pytest.mark.django_db(transaction=True)
def test_database_outage_returns_system_error_without_internal_information(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    assert h.load(tmp_path)[0]
    token = h.api(h.BUYER_A).token
    connections.close_all()
    outage = psycopg.OperationalError('connection to server at "10.0.0.5", port 5432 failed: password authentication '
                                      'failed for user "secret_db_user"')
    anonymous_api, anonymous_screen, bearer = h.api(), Client(raise_request_exception=False), h.api()
    anonymous_api.raise_request_exception = bearer.raise_request_exception = False
    bearer.credentials(HTTP_AUTHORIZATION="Bearer " + token)
    with mock.patch("django.db.backends.postgresql.base.Database.connect", side_effect=outage):
        responses = [anonymous_api.get("/api/products"), anonymous_screen.get("/")]
        responses += [bearer.get("/api/auth/me"), bearer.post("/api/orders", dict(h.SHIPPING), format="json")]
    for response in responses:
        assert response.status_code == 500
        body = h.text(response) + json.dumps(dict(response.headers))
        assert h.internal_info(body) == [] and "secret_db_user" not in body and "10.0.0.5" not in body
    assert h.error_code(responses[0]) == "INTERNAL_ERROR" and h.error_code(responses[2]) == "INTERNAL_ERROR"
    assert "<title>" in h.text(responses[1])
    assert h.api().get("/api/products").status_code == 200


# trace: NFR-SC-21, NFR-LG-07, FR-021, FR-030, FR-031, ADDR-005, ADDR-008, ADDR-013
def test_owasp_measures_for_safe_methods_server_side_rules_ssrf_and_debug_information(world, settings):
    buyer, screen = world["buyer_a"], h.screen(h.BUYER_A)
    order = world["order"]
    before = h.db_snapshot()
    for path in (f"/orders/{order['order_id']}/cancel", "/cart/coupon", "/cart/coupon/delete", "/logout",
                 f"/cart/items/{world['item']}/delete"):
        assert screen.get(path).status_code == 405, path
    assert buyer.get(f"/api/orders/{order['order_id']}/cancel").status_code == 405
    assert buyer.get(f"/api/orders/{order['order_id']}/payment").status_code == 405
    assert h.db_snapshot() == before
    assert h.error_code(h.add_item(buyer, "MUG-001-BL", 11)) == "QUANTITY_LIMIT_EXCEEDED"
    assert h.error_code(h.add_item(buyer, "MUG-001-BL", -1)) == "VALIDATION_ERROR"
    forged = buyer.post("/api/orders", {**h.SHIPPING, "status": "paid", "total_amount": 1, "unit_price": 1,
                                        "user_id": h.user_id(h.BUYER_B)}, format="json")
    assert forged.status_code == 201
    saved = Order.objects.get(pk=forged.json()["order_id"])
    assert (saved.status, saved.user.email, saved.total_amount) == ("created", h.BUYER_A, 1850 + 500 + 235)
    world["support"].clear_payment_fault()
    response = buyer.post(f"/api/orders/{saved.pk}/payment", {"mock_instruction": "approve",
                                                             "callback_url": "http://169.254.169.254/latest",
                                                             "gateway_url": "http://attacker.example/"},
                          format="json")
    assert response.status_code == 200
    request = world["support"].payment_requests()[-1]
    assert set(asdict(request)) == {"order_number", "amount", "currency", "mock_instruction"}
    assert "169.254" not in json.dumps(asdict(request)) and request.currency == "JPY"
    assert settings.DEBUG is False
    page = h.text(Client().get("/no-such-page"))
    assert "Page not found" not in page and "URLconf" not in page and h.internal_info(page) == []
    headers = Client().get("/")
    assert headers["X-Frame-Options"] == "DENY" and headers["X-Content-Type-Options"] == "nosniff"


# trace: NFR-SC-24, FR-011, FR-012, FR-031, FR-032, FR-033, ADDR-005, ADDR-008
def test_personal_information_is_not_returned_to_visitors_or_other_buyers_or_sent_to_payment(world):
    secrets = (h.BUYER_A, "購入者 青葉", "秘密 花子", "秘密区1-2-3", "09011112222", "1000001", "100-0001")
    order = world["order"]
    visitor_api, other_api = h.api(), h.api(h.BUYER_B)
    responses = [visitor_api.get("/api/products"), visitor_api.get("/api/categories"),
                 visitor_api.get(f"/api/products/{h.product_id('MUG-001')}"), other_api.get("/api/orders"),
                 other_api.get(f"/api/orders/{order['order_id']}"), other_api.get("/api/auth/me"),
                 other_api.get("/api/cart"), Client().get("/"), Client().get(f"/products/{h.product_id('MUG-001')}"),
                 h.screen(h.BUYER_B).get("/orders"), h.screen(h.BUYER_B).get(f"/orders/{order['order_id']}")]
    for response in responses:
        page = h.text(response)
        for secret in secrets:
            assert secret not in page, (response.request["PATH_INFO"], secret)
        assert "SUP-IT1" not in page and "架空雑貨卸" not in page and "MOCK-" not in page
    own = world["buyer_a"].get(f"/api/orders/{order['order_id']}").json()
    assert own["shipping_address"]["recipient_name"] == "秘密 花子" and "payments" not in own
    admin_view = h.api(h.ADMIN_X).get(f"/api/admin/orders/{order['order_id']}").json()
    assert admin_view["buyer"]["email"] == h.BUYER_A
    world["support"].clear_payment_fault()
    assert h.pay(world["buyer_a"], order["order_id"]).status_code == 200
    for request in world["support"].payment_requests():
        values = json.dumps(asdict(request), ensure_ascii=False)
        assert set(asdict(request)) == {"order_number", "amount", "currency", "mock_instruction"}
        for secret in secrets:
            assert secret not in values


# trace: NFR-LG-01, NFR-SC-03, NFR-SC-24, ADDR-010
def test_personal_information_access_is_limited_to_owner_and_admin_and_never_logged(world):
    order = world["order"]["order_id"]
    secrets = (h.BUYER_A, "購入者 青葉", "秘密 花子", "秘密区1-2-3", "09011112222")
    with h.captured_logs() as lines:
        owner = world["buyer_a"].get(f"/api/orders/{order}")
        admin = h.api(h.ADMIN_X).get(f"/api/admin/orders/{order}")
        stranger = h.api(h.BUYER_B).get(f"/api/orders/{order}")
        anonymous = h.api().get(f"/api/orders/{order}")
        owner_screen = h.screen(h.BUYER_A).get(f"/orders/{order}")
        admin_screen = h.screen(h.ADMIN_X).get(f"/admin/orders/{order}")
        stranger_screen = h.screen(h.BUYER_B).get(f"/orders/{order}")
    assert owner.status_code == admin.status_code == 200
    assert "秘密 花子" in h.text(owner) and "秘密 花子" in h.text(admin) and h.BUYER_A in h.text(admin)
    assert "秘密 花子" in h.text(owner_screen) and "秘密 花子" in h.text(admin_screen)
    for denied in (stranger, anonymous, stranger_screen):
        assert denied.status_code in (401, 404)
        assert all(secret not in h.text(denied) for secret in secrets)
    log_text = "\n".join(lines)
    assert lines and all(secret not in log_text for secret in secrets)
    assert not any(url in h.text(admin) for url in ("/export", ".csv"))
