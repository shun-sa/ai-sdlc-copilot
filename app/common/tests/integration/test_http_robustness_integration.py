# trace: NFR-SC-04, NFR-SC-10, NFR-OM-11, FR-001, FR-002, FR-011, FR-021, FR-024, FR-030, FR-040, FR-041, FR-043, ADDR-001, ADDR-002, ADDR-008, ADDR-010, ADDR-017
"""外部入力の頑健性の動的確認（GAP_FILL：実際の HTTP → 本番と同じ waitress → Django → DB）。

上限超過（Content-Length 指定・chunked 転送）・深い入れ子・使用できない文字（NUL・対になっていないサロゲート・
過長符号化・UTF-8 のサロゲートの符号）を、認証不要の経路と認証が必要な経路（Bearer なし・無効・権限違い・本人）へ送る。
期待値は NFR-SC-04（入力エラーまたは通常の処理、DB の操作のエラー・意図しない変更0件）、NFR-SC-10（内部情報なし）、
ADDR-008（解析できない本文は VALIDATION_ERROR・field=body、判定順序 401→403→400）、LOG-02（NFR-OM-11：利用者が原因の入力では
エラーログを出さない）、FR-002（ログインの使用できない文字は認証失敗 401）から導出する。
"""
import json
import urllib.error
import urllib.request

import pytest

from accounts.models import User
from common.tests.integration import _helpers as h
from orders.models import Order

pytestmark = pytest.mark.django_db(transaction=True)

THREE_MIB = 3 * 1024 * 1024


# trace: NFR-SC-04, ADDR-017
@pytest.fixture
def served(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    ok, _, err = h.load(tmp_path)
    assert ok, err
    with h.live_waitress() as base_url:
        yield base_url


# trace: NFR-SC-04, ADDR-017
def _send(base, method, path, body=None, headers=None, chunked=False):
    """HTTP 要求を送り (状態, ヘッダー, 本文) を返す。chunked=True は Content-Length なしの chunked 転送で送る。"""
    data = body
    if chunked and body is not None:
        data = (body[index:index + 65536] for index in range(0, len(body), 65536))
    request = urllib.request.Request(base + path, data=data, method=method, headers=dict(headers or {}))
    try:
        response = urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as error:
        response = error
    return response.status, dict(response.headers.items()), response.read().decode("utf-8", "replace")


# trace: NFR-SC-04, ADDR-001
def _token(base, email):
    status, _, body = _send(base, "POST", "/api/auth/login",
                            json.dumps({"email": email, "password": h.PASSWORDS[email]}).encode("utf-8"),
                            {"Content-Type": "application/json"})
    assert status == 200, body
    return json.loads(body)["token"]


# trace: NFR-SC-04, NFR-SC-10, ADDR-008
def _expect(result, status, code=None, field=None):
    actual, headers, body = result
    assert actual == status, (actual, status, body[:200])
    assert h.internal_info(body + json.dumps(headers)) == []
    if code:
        error = json.loads(body)["error"]
        assert error["code"] == code, error
        if field:
            assert field in {item["field"] for item in error["details"]}, error


# trace: NFR-SC-04, NFR-SC-10, NFR-OM-11, FR-001, FR-002, FR-011, FR-021, FR-024, FR-030, FR-040, FR-041, FR-043, ADDR-001, ADDR-008, ADDR-010
def test_oversized_nested_and_unusable_inputs_over_http_are_rejected_without_system_errors(served):
    base = served
    buyer, admin = _token(base, h.BUYER_A), _token(base, h.ADMIN_X)
    json_type = {"Content-Type": "application/json"}
    as_buyer, as_admin = dict(json_type, Authorization="Bearer " + buyer), dict(json_type, Authorization="Bearer " + admin)
    invalid = dict(json_type, Authorization="Bearer " + "0" * 32)
    big = json.dumps({"email": "a" * THREE_MIB + "@example.com", "password": "x"}).encode("utf-8")
    nested = ("[" * 100_000 + "]" * 100_000).encode("utf-8")
    sku_id = h.sku("MUG-001-BL").pk
    status, _, body = _send(base, "POST", "/api/cart/items",
                            json.dumps({"sku_id": sku_id, "quantity": 1}).encode("utf-8"), as_buyer)
    assert status == 200, body
    _send(base, "GET", "/api/cart", headers=as_buyer)
    counts = (User.objects.count(), Order.objects.count())
    stock = h.sku("MUG-001-BL").stock_quantity
    statuses = []
    with h.captured_logs() as lines:
        for payload in (big, nested):
            for chunked in (False, True) if payload is big else (False,):
                _expect(_send(base, "POST", "/api/auth/login", payload, json_type, chunked), 400, "VALIDATION_ERROR", "body")
                _expect(_send(base, "POST", "/api/auth/register", payload, json_type, chunked), 400, "VALIDATION_ERROR",
                        "body")
            _expect(_send(base, "POST", "/api/cart/items", payload, json_type), 401, "AUTHENTICATION_REQUIRED")
            _expect(_send(base, "POST", "/api/cart/items", payload, invalid), 401, "AUTHENTICATION_REQUIRED")
            _expect(_send(base, "POST", "/api/cart/items", payload, as_admin), 403, "PERMISSION_DENIED")
            _expect(_send(base, "POST", "/api/cart/items", payload, as_buyer), 400, "VALIDATION_ERROR", "body")
            _expect(_send(base, "POST", "/api/orders", payload, as_buyer), 400, "VALIDATION_ERROR", "body")
            _expect(_send(base, "POST", "/api/admin/orders/1/ship", payload, as_buyer), 403, "PERMISSION_DENIED")
        _expect(_send(base, "POST", "/api/auth/login", b"a" * THREE_MIB, {"Content-Type": "text/plain"}), 400,
                "VALIDATION_ERROR", "body")
        many = "&".join(f"k{index}=1" for index in range(1100))
        _expect(_send(base, "GET", "/api/products?" + many), 400, "VALIDATION_ERROR", "query")
        _expect(_send(base, "GET", "/api/admin/orders?" + many), 401, "AUTHENTICATION_REQUIRED")
        _expect(_send(base, "GET", "/api/admin/orders?" + many, headers=as_buyer), 403, "PERMISSION_DENIED")
        _expect(_send(base, "GET", "/api/admin/orders?" + many, headers=as_admin), 400, "VALIDATION_ERROR", "query")
        # 使用できない文字（JSON の \u0000・\ud800 のエスケープ、クエリの %00）
        for escaped in ("\\u0000", "a\\u0000b", "\\ud800", "\\udfff"):
            login = ('{"email": "' + h.BUYER_A + escaped + '", "password": "' + h.PASSWORDS[h.BUYER_A] + '"}')
            _expect(_send(base, "POST", "/api/auth/login", login.encode("utf-8"), json_type), 401, "INVALID_CREDENTIALS")
            register = ('{"email": "x@example.com", "password": "Passw0rd123", "password_confirmation": "Passw0rd123", '
                        '"name": "n' + escaped + '"}')
            _expect(_send(base, "POST", "/api/auth/register", register.encode("utf-8"), json_type), 400,
                    "VALIDATION_ERROR", "name")
            order = json.dumps(h.SHIPPING).replace('"address1": "', '"address1": "' + escaped, 1)
            _expect(_send(base, "POST", "/api/orders", order.encode("utf-8"), as_buyer), 400, "VALIDATION_ERROR",
                    "address1")
            coupon = '{"coupon_code": "' + escaped + '"}'
            _expect(_send(base, "POST", "/api/cart/coupon", coupon.encode("utf-8"), as_buyer), 400, "VALIDATION_ERROR",
                    "coupon_code")
        for query in ("keyword=%00", "keyword=a%00b", "sort=%00", "category_id=%00"):
            _expect(_send(base, "GET", "/api/products?" + query), 400, "VALIDATION_ERROR")
        for query in ("sku=%00", "product_name=%00", "supplier_code=%00"):
            _expect(_send(base, "GET", "/api/admin/skus?" + query, headers=as_admin), 400, "VALIDATION_ERROR")
        for query in ("email=%00", "order_number=%00", "ordered_to=%00"):
            _expect(_send(base, "GET", "/api/admin/orders?" + query, headers=as_admin), 400, "VALIDATION_ERROR")
        # UTF-8 のサロゲートの符号・過長符号化は復号で置換文字になり、通常の検索になる（DB エラーにならない）
        for query in ("keyword=%ED%A0%80", "keyword=%C0%80", "keyword=%FF"):
            status, _, body = _send(base, "GET", "/api/products?" + query)
            statuses.append(status)
            assert status in (200, 400) and h.internal_info(body) == []
        # 画面：検索・セッション Cookie・ログインの使用できない文字
        for path, headers in (("/?keyword=%00", {}), ("/", {"Cookie": "sessionid=%00abc"}),
                              ("/", {"Cookie": "sessionid=" + "a" * 4000}), ("/", {"Cookie": "sessionid=" + "A" * 32})):
            status, _, body = _send(base, "GET", path, headers=headers)
            statuses.append(status)
            assert status == 200 and h.internal_info(body) == [], path
        status, response_headers, _, _ = h.HttpSession(base).request("GET", "/orders", headers={"Cookie": "sessionid=%00"})
        assert status == 302 and response_headers["Location"].startswith("/login")
        session = h.HttpSession(base)
        status, _, _, body = session.post_form("/login", {"email": h.BUYER_A + "\x00",
                                                          "password": h.PASSWORDS[h.BUYER_A], "next": ""})
        assert status == 200 and "メールアドレスまたはパスワードが正しくありません。" in body
        status, _, _, body = session.post_form("/register", {"email": "n@example.com", "password": "Passw0rd123",
                                                             "password_confirmation": "Passw0rd123",
                                                             "name": "a\x00b"})
        assert status == 200 and 'class="field-error"' in body and h.internal_info(body) == []
    assert 500 not in statuses
    assert [event for event in (json.loads(line) for line in lines) if event.get("log_type") == "error"] == []
    assert (User.objects.count(), Order.objects.count()) == counts
    assert h.sku("MUG-001-BL").stock_quantity == stock
