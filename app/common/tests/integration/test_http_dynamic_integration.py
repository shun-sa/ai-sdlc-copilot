# trace: NFR-SC-04, NFR-SC-05, NFR-SC-10, NFR-SC-19, NFR-SC-21, NFR-LG-07, NFR-OM-05, NFR-EN-03, NFR-SC-03, FR-002, FR-011, FR-021, FR-024, FR-030, FR-033, ADDR-002, ADDR-008, ADDR-010, ADDR-013, ADDR-014, ADDR-017
"""HTTP 経由の結合試験と動的な脆弱性診断（本番と同じ waitress → Django → DB、および ENV-01 の compose 構成）。

- 試験プロセス内の waitress（config.serve.server_options）へ実際の HTTP 要求・実ブラウザで攻撃パターンを送る。
- ENV-01 の compose 構成（リポジトリの compose.yaml を別プロジェクト名・別ポートで起動した一時スタック）で、
  起動操作1回での全構成要素の起動（NFR-OM-05）とデータベース停止時の応答（NFR-SC-10）を確かめる。
期待値は NFR-SC-04/05/10/19/21・NFR-LG-07（VUL-01〜VUL-13）・NFR-OM-05 と ADDR-002/008/010/013/017 から導出する。
"""
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from accounts.models import User
from cart.models import Cart
from common.tests.integration import _helpers as h
from orders.models import Order

pytestmark = pytest.mark.django_db(transaction=True)

STORED_XSS = {
    "name": '<script>window.__xss="name"</script>',
    "product": '<img src=x onerror="window.__xss=\'product\'">',
    "address": '"><svg onload="window.__xss=\'address\'">',
    "spec": "<script>window.__xss='spec'</script>",
}


# trace: NFR-SC-10, ADDR-017
@pytest.fixture
def live(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    data = h.definition(
        extra_users=[{"email": "xss-live@example.com", "password": "XssLive-2027", "name": STORED_XSS["name"],
                      "role": "buyer"}],
        extra_products=[{"code": "XSS-LIVE", "name": STORED_XSS["product"], "description": STORED_XSS["spec"],
                         "category_codes": ["living"], "registered_at": "2027-03-30T10:00:00+09:00"}],
        extra_skus=[{"sku": "XSS-LIVE-A", "product_code": "XSS-LIVE", "supplier_code": "SUP-IT1",
                     "spec_name": STORED_XSS["spec"], "price": 1000, "stock_quantity": 20}])
    ok, _, err = h.load(tmp_path, data)
    assert ok, err
    with h.live_waitress() as base_url:
        yield base_url, test_support


# trace: NFR-SC-10, NFR-SC-21, ADDR-017
def _clean(status, headers, body):
    assert status != 500 or "INTERNAL_ERROR" in body or "<title>" in body
    assert "Server" not in headers and "X-Powered-By" not in headers and "Via" not in headers
    return h.internal_info(body + json.dumps(headers))


# trace: NFR-SC-10, ADDR-008, ADDR-017
def test_http_probes_against_waitress_never_disclose_internal_information(live):
    base, _ = live
    session = h.HttpSession(base)
    probes = [
        ("GET", "/api/no-such-api", None, {}), ("GET", "/no-such-screen", None, {}),
        ("GET", "/static/../config/settings.py", None, {}), ("GET", "/static/rest_framework/css/default.css", None, {}),
        ("GET", "/static/web/css/missing.css", None, {}), ("DELETE", "/api/products", None, {}),
        ("TRACE", "/", None, {}), ("OPTIONS", "/api/products", None, {}), ("PUT", "/", None, {}),
        ("POST", "/api/auth/login", None, {"Content-Type": "application/json"}),
        ("POST", "/api/auth/login", b"{\"email\":", {"Content-Type": "application/json"}),
        ("POST", "/api/auth/login", b"\xff\xfe\x00", {"Content-Type": "application/json"}),
        ("POST", "/api/auth/login", b"email=a", {"Content-Type": "text/plain"}),
        ("GET", "/api/products?page=abc&sort=%00", None, {}), ("GET", "/api/orders", None,
                                                              {"Authorization": "Bearer ../../etc/passwd"}),
        ("GET", "/api/orders", None, {"Authorization": "Basic YWRtaW46YWRtaW4="}),
        ("GET", "/", None, {"Host": "evil.example"}), ("GET", "/admin/", None, {}), ("GET", "/.env", None, {}),
        ("GET", "/api/", None, {}), ("POST", "/login", b"email=x", {"Content-Type": "application/x-www-form-urlencoded"}),
    ]
    statuses = []
    for method, path, raw, headers in probes:
        status, response_headers, _, body = session.request(method, path, raw=raw, headers=headers)
        statuses.append(status)
        assert status != 500, (method, path)
        assert _clean(status, response_headers, body) == [], (method, path)
        assert "Traceback" not in body and "settings.py" not in body
    assert 404 in statuses and 405 in statuses and 400 in statuses and 401 in statuses and 403 in statuses


# trace: NFR-SC-10, ADDR-008, ADDR-010, ADDR-013
def test_stopping_the_env01_database_returns_system_errors_without_internal_information():
    stack = h.stack_settings()
    assert stack["base_url"] and stack["compose_args"], "ENV-01 の一時スタックの指定（MC_STACK_*）が必要"
    base, compose = stack["base_url"], ["docker", "compose", *stack["compose_args"]]
    login = json.dumps({"email": "buyer1@example.com", "password": "EnvOneBuyer01"}).encode("utf-8")
    token = json.loads(urllib.request.urlopen(urllib.request.Request(
        base + "/api/auth/login", data=login, method="POST", headers={"Content-Type": "application/json"}),
        timeout=10).read())["token"]
    stopped_at = time.monotonic()
    assert subprocess.run([*compose, "stop", "db"], capture_output=True, timeout=120).returncode == 0
    try:
        results = [h.http_get(base + "/api/products"), h.http_get(base + "/"), h.http_get(base + "/products/1"),
                   h.http_get(base + "/api/auth/me", headers={"Authorization": "Bearer " + token}),
                   h.http_get(base + "/cart", headers={"Cookie": "sessionid=" + "a" * 32})]
    finally:
        assert subprocess.run([*compose, "start", "db"], capture_output=True, timeout=120).returncode == 0
    database_user = os.environ.get("POSTGRES_USER", "")
    assert database_user, "試験環境に DB の利用者名（POSTGRES_USER）が必要"
    for status, headers, body in results:
        assert status == 500
        assert _clean(status, headers, body) == []
        # DB の利用者名は秘密情報（NFR-SC-07）のため試験コードに書かず、試験環境の値で確かめる。
        assert database_user not in body and "db:5432" not in body and "port 5432" not in body
    assert json.loads(results[0][2])["error"]["code"] == "INTERNAL_ERROR"
    assert json.loads(results[3][2])["error"]["code"] == "INTERNAL_ERROR"
    assert "<title>" in results[1][2] and "システムエラー" in results[1][2]
    since = f"{int(time.monotonic() - stopped_at) + 5}s"
    logs = subprocess.run([*compose, "logs", "app", "--no-color", "--since", since], capture_output=True,
                          timeout=120).stdout.decode("utf-8", "replace")
    events = [json.loads(line.split("|", 1)[1].strip()) for line in logs.splitlines()
              if "|" in line and line.split("|", 1)[1].strip().startswith("{")]
    errors = [event for event in events if event.get("log_type") == "error"]
    assert len(errors) >= 5 and all(event["error_kind"] == "system_error" for event in errors)
    assert all("message" not in event and "traceback" not in json.dumps(event).lower() for event in errors)
    assert token not in logs and "a" * 32 not in logs
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        if h.http_get(base + "/api/products")[0] == 200:
            break
        time.sleep(2)
    assert h.http_get(base + "/api/products")[0] == 200


# trace: NFR-SC-04, ADDR-008, ADDR-010
def test_injection_payloads_sent_over_http_cause_no_database_error_or_header_injection(live):
    base, _ = live
    session = h.HttpSession(base)
    status, _, _, body = session.request("POST", "/api/auth/login", {"email": h.BUYER_A,
                                                                      "password": h.PASSWORDS[h.BUYER_A]},
                                         headers={"Content-Type": "application/json"})
    token = json.loads(body)["token"]
    auth = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    payloads = ["' OR 1=1--", "1;SELECT pg_sleep(3)--", "'; DROP TABLE catalog_sku; --", "${jndi:ldap://x/a}",
                "&& whoami", "|| ping -n 3 127.0.0.1", "\" onmouseover=\"x", "../../../../etc/passwd", "%0d%0aSet-Cookie:x=1"]
    session.request("GET", "/api/cart", headers={"Authorization": "Bearer " + token})
    counts = (User.objects.count(), Order.objects.count(), Cart.objects.count())
    for payload in payloads:
        quoted = urllib.parse.quote(payload, safe="")
        requests = [
            ("GET", f"/api/products?keyword={quoted}&sort={quoted}", None, {}),
            ("GET", f"/api/products/{quoted}", None, {}),
            ("GET", f"/?keyword={quoted}", None, {}),
            ("POST", "/api/cart/coupon", {"coupon_code": payload}, auth),
            ("POST", "/api/cart/items", {"sku_id": payload, "quantity": payload}, auth),
            ("POST", "/api/orders", {key: payload for key in h.SHIPPING}, auth),
            ("GET", f"/api/orders?page={quoted}", None, {"Authorization": "Bearer " + token}),
            ("GET", "/api/products", None, {"X-Request-ID": payload}),
        ]
        for method, path, body, headers in requests:
            started = time.monotonic()
            status, response_headers, cookies, text_value = session.request(method, path, body, headers=headers)
            assert time.monotonic() - started < 2.5, (payload, path)
            assert status in (200, 400, 404, 409), (payload, path, status)
            assert not re.search(r"(?i)syntax error|psycopg|sqlstate|ProgrammingError", text_value)
            assert all("x=1" not in cookie for cookie in cookies)
            assert "\r" not in response_headers.get("X-Request-ID", "") and payload != response_headers.get(
                "X-Request-ID")
    assert (User.objects.count(), Order.objects.count(), Cart.objects.count()) == counts
    assert h.sku("MUG-001-BL").stock_quantity == 20


# trace: NFR-SC-05, ADDR-002, ADDR-014
def test_stored_scripts_do_not_run_in_a_real_browser_and_cross_site_posts_are_rejected(live):
    base, _ = live
    buyer = h.api("xss-live@example.com", "XssLive-2027")
    order = h.buy(buyer, ("XSS-LIVE-A", 1), recipient_name=STORED_XSS["name"], address1=STORED_XSS["address"],
                  address2=STORED_XSS["spec"])
    h.add_item(buyer, "XSS-LIVE-A", 1)
    product = h.product_id("XSS-LIVE")
    buyer_paths = ["/", f"/?keyword={'img'}", f"/products/{product}", "/cart", "/checkout",
                   f"/orders/{order['order_id']}/complete", f"/orders/{order['order_id']}/payment", "/orders",
                   f"/orders/{order['order_id']}"]
    admin_paths = ["/admin/skus", "/admin/orders", f"/admin/orders/{order['order_id']}"]

    class Attacker(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - http.server の規約
            page = (f"<html><body><form id='f' method='post' action='{base}/cart/coupon'>"
                    "<input name='coupon_code' value='SPRING10'></form>"
                    f"<form id='g' method='post' action='{base}/orders/{order['order_id']}/cancel'></form>"
                    "<script>document.getElementById(location.hash === '#g' ? 'g' : 'f').submit()</script>"
                    "</body></html>")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page.encode("utf-8"))

        def log_message(self, *args):
            return

    attacker = ThreadingHTTPServer(("127.0.0.1", 0), Attacker)
    threading.Thread(target=attacker.serve_forever, daemon=True).start()
    dialogs = []
    try:
        with h.browser_page("chrome") as page:
            page.on("dialog", lambda box: (dialogs.append(box.message), box.dismiss()))
            h.browser_login(page, base, "xss-live@example.com", "XssLive-2027")
            for path in buyer_paths:
                page.goto(base + path)
                assert page.evaluate("typeof window.__xss") == "undefined", path
                assert page.locator("svg[onload], img[onerror]").count() == 0, path
            for fragment in ("#f", "#g"):
                page.goto(f"http://localhost:{attacker.server_address[1]}/{fragment}")
                page.wait_for_url(re.compile("^" + re.escape(base)))
            page.context.clear_cookies()
            h.browser_login(page, base, h.ADMIN_X, h.PASSWORDS[h.ADMIN_X])
            for path in admin_paths:
                page.goto(base + path)
                assert page.evaluate("typeof window.__xss") == "undefined", path
            assert page.errors == []
    finally:
        attacker.shutdown()
    assert dialogs == []
    assert Cart.objects.get(user__email="xss-live@example.com", status="active").coupon is None
    assert Order.objects.get(pk=order["order_id"]).status == "created"


# trace: NFR-SC-19, ADDR-002
def test_session_cookie_is_http_only_rotated_at_login_and_unreadable_from_scripts(live):
    base, _ = live
    session = h.HttpSession(base)
    planted = "p" * 32
    form_token = session.csrf_token("/login")
    status, _, cookies, _ = session.request(
        "POST", "/login", {"email": h.BUYER_A, "password": h.PASSWORDS[h.BUYER_A], "next": "",
                           "csrfmiddlewaretoken": form_token},
        headers={"Cookie": f"csrftoken={session.cookie('csrftoken')}; sessionid={planted}", "Origin": base,
                 "Referer": base + "/login"})
    assert status == 302
    session_cookie = next(cookie for cookie in cookies if cookie.startswith("sessionid="))
    assert "HttpOnly" in session_cookie and "SameSite=Lax" in session_cookie
    assert session.cookie("sessionid") != planted
    csrf_cookie = [cookie for cookie in cookies if cookie.startswith("csrftoken=")]
    assert all("HttpOnly" in cookie for cookie in csrf_cookie)
    assert session.request("GET", "/cart")[0] == 200
    attacker = h.HttpSession(base)
    attacker.request("GET", "/cart", headers={"Cookie": f"sessionid={planted}"})
    assert attacker.request("GET", "/cart", headers={"Cookie": f"sessionid={planted}"})[0] == 302
    with h.browser_page("chrome") as page:
        h.browser_login(page, base, h.BUYER_A, h.PASSWORDS[h.BUYER_A])
        names = {cookie["name"]: cookie for cookie in page.context.cookies()}
        assert names["sessionid"]["httpOnly"] is True
        assert "sessionid" not in page.evaluate("document.cookie") and "csrftoken" not in page.evaluate(
            "document.cookie")


# trace: NFR-SC-21, NFR-LG-07, NFR-SC-03, ADDR-008, ADDR-013, ADDR-017
def test_dynamic_probe_for_vul_01_to_vul_13_over_http(live):
    base, support = live
    owner, other = h.HttpSession(base), h.HttpSession(base)

    def api_login(session, email):
        _, _, _, body = session.request("POST", "/api/auth/login", {"email": email, "password": h.PASSWORDS[email]},
                                        headers={"Content-Type": "application/json"})
        return {"Authorization": "Bearer " + json.loads(body)["token"], "Content-Type": "application/json"}

    owner_auth, other_auth = api_login(owner, h.BUYER_A), api_login(other, h.BUYER_B)
    owner.request("POST", "/api/cart/items", {"sku_id": h.sku("MUG-001-BL").pk, "quantity": 1}, headers=owner_auth)
    _, _, _, created = owner.request("POST", "/api/orders", dict(h.SHIPPING), headers=owner_auth)
    order = json.loads(created)
    findings = {}
    findings["VUL-01"] = [other.request(method, f"/api/orders/{order['order_id']}{suffix}", {}, headers=other_auth)[0]
                          for method, suffix in (("GET", ""), ("POST", "/payment"), ("POST", "/cancel"))]
    failures = [owner.request("POST", "/api/auth/login", body, headers={"Content-Type": "application/json"})[3]
                for body in ({"email": h.BUYER_A, "password": "Wrong-0000"},
                             {"email": "none@example.com", "password": "Wrong-0000"})]
    findings["VUL-02"] = failures[0] == failures[1]
    findings["VUL-03"] = h.PASSWORDS[h.BUYER_A] not in created and User.objects.get(email=h.BUYER_A).password.startswith(
        "pbkdf2_sha256$")
    findings["VUL-04"] = owner.request("GET", "/api/products?keyword=%27%20OR%201%3D1--")[0]
    findings["VUL-05"] = "<script>window.__xss" not in owner.request("GET", "/?keyword=%3Cscript%3Ewindow.__xss")[3]
    findings["VUL-06"] = [owner.request("GET", f"/orders/{order['order_id']}/cancel")[0],
                          owner.request("POST", "/cart/coupon", {"coupon_code": "SPRING10"})[0]]
    findings["VUL-07"] = json.loads(owner.request("POST", "/api/cart/items", {"sku_id": h.sku("MUG-001-BL").pk,
                                                                             "quantity": 11},
                                                  headers=owner_auth)[3])["error"]["code"]
    status, headers, _, page = owner.request("GET", "/")
    findings["VUL-08"] = (headers.get("X-Frame-Options"), headers.get("X-Content-Type-Options"),
                          "Server" in headers, "DEBUG" in page)
    findings["VUL-09"] = not re.search(r"Django/\d|Python/\d|waitress/\d", json.dumps(headers) + page)
    findings["VUL-10"] = re.findall(r'(?:src|href)="(https?://[^"]+)"', page)
    support.clear_payment_fault()
    owner.request("POST", f"/api/orders/{order['order_id']}/payment",
                  {"mock_instruction": "approve", "callback_url": "http://169.254.169.254/"}, headers=owner_auth)
    findings["VUL-12"] = sorted(asdict(support.payment_requests()[-1]))
    findings["VUL-13"] = owner.request("GET", "/api/orders/abc%00", headers=owner_auth)[0]
    from audit.models import AuditLog
    findings["VUL-11"] = AuditLog.objects.filter(event_type="login_failure").count()
    assert findings["VUL-01"] == [404, 404, 404]
    assert findings["VUL-02"] is True and findings["VUL-03"] is True and findings["VUL-04"] == 200
    assert findings["VUL-05"] is True and findings["VUL-06"][0] == 405 and findings["VUL-06"][1] == 403
    assert findings["VUL-07"] == "QUANTITY_LIMIT_EXCEEDED"
    assert findings["VUL-08"] == ("DENY", "nosniff", False, False)
    assert findings["VUL-09"] is True and findings["VUL-10"] == []
    assert findings["VUL-11"] == 2
    assert findings["VUL-12"] == ["amount", "currency", "mock_instruction", "order_number"]
    assert findings["VUL-13"] in (400, 404)
    assert Order.objects.get(pk=order["order_id"]).status == "paid"


# trace: NFR-OM-05, NFR-EN-03, ADDR-013, ADDR-017
def test_one_start_operation_brings_up_all_env01_components_and_the_product_list():
    stack = h.stack_settings()
    assert stack["base_url"] and stack["compose_args"], "ENV-01 の一時スタックの指定（MC_STACK_*）が必要"
    compose = ["docker", "compose", *stack["compose_args"]]
    assert subprocess.run([*compose, "stop"], capture_output=True, timeout=180).returncode == 0
    state = subprocess.run([*compose, "ps", "--format", "json"], capture_output=True, timeout=60).stdout.decode()
    assert '"State":"running"' not in state.replace(" ", "")
    started = subprocess.run([*compose, "up", "-d"], capture_output=True, timeout=600)
    assert started.returncode == 0, started.stderr.decode("utf-8", "replace")
    deadline, status, body = time.monotonic() + 180, None, ""
    while time.monotonic() < deadline:
        try:
            status, _, body = h.http_get(stack["base_url"] + "/")
            if status == 200:
                break
        except OSError:
            pass
        time.sleep(2)
    assert status == 200 and "<title>商品一覧｜MiniCommerce</title>" in body
    services = subprocess.run([*compose, "ps", "--services", "--status", "running"], capture_output=True,
                              timeout=60).stdout.decode().split()
    assert sorted(services) == ["app", "db"]
    api_status, _, api_body = h.http_get(stack["base_url"] + "/api/products")
    assert api_status == 200 and json.loads(api_body)["total_count"] >= 1
