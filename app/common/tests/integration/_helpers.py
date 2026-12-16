# trace: ADDR-006, ADDR-011, ADDR-001, ADDR-002, ADDR-010, ADDR-017, ADDR-008, FILE-001
"""結合試験の共通部品（架空データのみ。Production Data・手動投入データ・前回の残データに依存しない）。

- 試験データは初期データ一括投入（FR-060 の管理コマンド）で定義ファイルから投入し、画面・Web API・DB を連携させて確認する。
- DB は pytest-django が POSTGRES_* の接続先（一時コンテナ）に作成・破棄する test_<POSTGRES_DB> を使う。
- 同時実行の試験は同一プロセス内のスレッドから要求を送り、試験支援レジストリ（ADDR-006）を共有する。
- HTTP 経由の試験は本番と同じ waitress（ADDR-017 の server_options）を試験プロセス内で起動して要求する。
"""
import io
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta
from http.cookiejar import CookieJar
from pathlib import Path

from django.core.management import call_command
from django.db import connections

from common.clock import JST

PASSWORD = "Passw0rd123"
BASE_TIME = datetime(2027, 4, 10, 10, 0, 0, tzinfo=JST)
REPO_ROOT = Path(__file__).resolve().parents[4]
APP_ROOT = REPO_ROOT / "app"

BUYER_A = "buyer-a@example.com"
BUYER_B = "buyer-b@example.com"
ADMIN_X = "admin-x@example.com"
ADMIN_Y = "admin-y@example.com"

SHIPPING = {
    "recipient_name": "青葉 太郎",
    "postal_code": "100-0001",
    "prefecture": "13",
    "address1": "テスト区青葉町1-2-3",
    "address2": "青葉ハイツ101",
    "phone_number": "03-1234-5678",
}


# trace: ADDR-006
def _iso(value):
    return value.isoformat(timespec="seconds")


# trace: ADDR-011, FILE-001
def definition(extra_users=(), extra_products=(), extra_skus=(), extra_coupons=()):
    """結合試験の標準の定義ファイル（FILE-001 の形式、架空の値）。"""
    users = [
        {"email": BUYER_A, "password": "BuyerA-Pass1", "name": "購入者 青葉", "role": "buyer"},
        {"email": BUYER_B, "password": "BuyerB-Pass2", "name": "購入者 若葉", "role": "buyer"},
        {"email": ADMIN_X, "password": "AdminX-Pass3", "name": "管理者 甲", "role": "admin"},
        {"email": ADMIN_Y, "password": "AdminY-Pass4", "name": "管理者 乙", "role": "admin"},
        *extra_users,
    ]
    return {
        "users": users,
        "suppliers": [
            {"code": "SUP-IT1", "name": "架空雑貨卸 株式会社"},
            {"code": "SUP-IT2", "name": "架空木工 合同会社"},
        ],
        "categories": [
            {"code": "kitchen", "name": "キッチン", "display_order": 10},
            {"code": "kitchen-cup", "name": "カップ・マグ", "parent_code": "kitchen", "display_order": 10},
            {"code": "kitchen-cup-glass", "name": "グラス", "parent_code": "kitchen-cup", "display_order": 20},
            {"code": "kitchen-plate", "name": "皿", "parent_code": "kitchen", "display_order": 20},
            {"code": "living", "name": "リビング", "display_order": 20},
        ],
        "products": [
            {"code": "MUG-001", "name": "ステンレスマグ", "description": "架空の検証用商品です。",
             "category_codes": ["kitchen-cup"], "registered_at": "2027-03-01T10:00:00+09:00"},
            {"code": "PLATE-002", "name": "木製プレート", "description": "",
             "category_codes": ["kitchen-plate"], "registered_at": "2027-03-02T10:00:00+09:00"},
            {"code": "TRV-009", "name": "竹製トレー", "description": "架空の検証用商品です。",
             "category_codes": ["living"], "registered_at": "2027-03-03T10:00:00+09:00"},
            {"code": "GLS-003", "name": "耐熱グラス", "description": "",
             "category_codes": ["kitchen-cup-glass"], "registered_at": "2027-03-04T10:00:00+09:00"},
            {"code": "HID-004", "name": "非公開の検証用ペン", "description": "", "is_published": False,
             "category_codes": ["living"], "registered_at": "2027-03-05T10:00:00+09:00"},
            {"code": "NOS-005", "name": "在庫単位なしの商品", "description": "",
             "category_codes": ["living"], "registered_at": "2027-03-06T10:00:00+09:00"},
            *extra_products,
        ],
        "skus": [
            {"sku": "MUG-001-BL", "product_code": "MUG-001", "supplier_code": "SUP-IT1", "spec_name": "ブルー",
             "price": 1500, "stock_quantity": 20},
            {"sku": "MUG-001-WH", "product_code": "MUG-001", "supplier_code": "SUP-IT1", "spec_name": "ホワイト",
             "price": 2500, "stock_quantity": 30},
            {"sku": "PLATE-BLU-02", "product_code": "PLATE-002", "supplier_code": "SUP-IT2",
             "spec_name": "ブルー／24cm", "price": 1850, "stock_quantity": 12},
            {"sku": "TRV-009-NA", "product_code": "TRV-009", "supplier_code": "SUP-IT2", "spec_name": "ナチュラル",
             "price": 1000, "stock_quantity": 1},
            {"sku": "GLS-003-S", "product_code": "GLS-003", "supplier_code": "SUP-IT1", "spec_name": "S",
             "price": 999, "stock_quantity": 5},
            {"sku": "GLS-003-L", "product_code": "GLS-003", "supplier_code": "SUP-IT1", "spec_name": "L",
             "price": 1200, "stock_quantity": 0},
            {"sku": "HID-004-BK", "product_code": "HID-004", "supplier_code": "SUP-IT1", "spec_name": "黒",
             "price": 300, "stock_quantity": 50},
            *extra_skus,
        ],
        "coupons": [
            {"code": "SPRING10", "name": "春の10%引き", "discount_type": "percentage", "discount_value": 10,
             "valid_from": "2027-01-01T00:00:00+09:00", "valid_to": "2027-12-31T23:59:59+09:00"},
            {"code": "FIX1000", "name": "1,000円引き", "discount_type": "fixed_amount", "discount_value": 1000,
             "valid_from": "2027-01-01T00:00:00+09:00", "valid_to": "2027-12-31T23:59:59+09:00"},
            {"code": "MIN3000", "name": "3,000円以上で500円引き", "discount_type": "fixed_amount",
             "discount_value": 500, "min_purchase_amount": 3000,
             "valid_from": "2027-01-01T00:00:00+09:00", "valid_to": "2027-12-31T23:59:59+09:00"},
            {"code": "FUTURE", "name": "有効期間前", "discount_type": "fixed_amount", "discount_value": 100,
             "valid_from": _iso(BASE_TIME + timedelta(days=1)), "valid_to": "2027-12-31T23:59:59+09:00"},
            {"code": "ENDSOON", "name": "まもなく終了", "discount_type": "percentage", "discount_value": 15,
             "valid_from": "2027-01-01T00:00:00+09:00", "valid_to": _iso(BASE_TIME + timedelta(minutes=30))},
            *extra_coupons,
        ],
    }


PASSWORDS = {BUYER_A: "BuyerA-Pass1", BUYER_B: "BuyerB-Pass2", ADMIN_X: "AdminX-Pass3", ADMIN_Y: "AdminY-Pass4"}


# trace: ADDR-011, FILE-001
def write_definition(directory, data, name="definition.json", bom=False):
    path = Path(directory) / name
    text_value = json.dumps(data, ensure_ascii=False, indent=1)
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + text_value.encode("utf-8"))
    return path


# trace: ADDR-011
def load(directory, data=None, *, reset=False, name="definition.json"):
    """初期データ一括投入（管理コマンド load_initial_data）で投入する。戻り値は (成功, 標準出力, 標準エラー)。"""
    from django.core.management.base import CommandError

    path = write_definition(directory, data if data is not None else definition(), name=name)
    out, err = io.StringIO(), io.StringIO()
    try:
        if reset:
            call_command("load_initial_data", str(path), reset=True, stdout=out, stderr=err)
        else:
            call_command("load_initial_data", str(path), stdout=out, stderr=err)
        return True, out.getvalue(), err.getvalue()
    except CommandError:
        return False, out.getvalue(), err.getvalue()


# trace: ADDR-006
def sku(code):
    from catalog.models import Sku

    return Sku.objects.get(sku=code)


# trace: ADDR-006
def product_id(code):
    from catalog.models import Product

    return Product.objects.get(code=code).pk


# trace: ADDR-006
def user_id(email):
    from accounts.models import User

    return User.objects.get(email=email).pk


# trace: ADDR-001, ADDR-008
def api(email=None, password=None):
    """Web API の利用者（Authorization: Bearer）。email を省略すると未ログインのクライアント。"""
    from rest_framework.test import APIClient

    client = APIClient()
    if email is None:
        return client
    response = client.post("/api/auth/login", {"email": email, "password": password or PASSWORDS[email]},
                           format="json")
    assert response.status_code == 200, response.content
    client.credentials(HTTP_AUTHORIZATION="Bearer " + response.json()["token"])
    client.token = response.json()["token"]
    return client


# trace: ADDR-002
def screen(email=None, password=None, *, enforce_csrf=False):
    """画面の利用者（ログイン画面 SCR-004 からログインしたブラウザ相当のクライアント）。"""
    from django.test import Client

    client = Client(enforce_csrf_checks=enforce_csrf)
    if email is not None:
        response = client.post("/login", {"email": email, "password": password or PASSWORDS[email], "next": ""})
        assert response.status_code == 302, response.content
    return client


# trace: ADDR-008
def add_item(client, sku_code, quantity):
    return client.post("/api/cart/items", {"sku_id": sku(sku_code).pk, "quantity": quantity}, format="json")


# trace: ADDR-008
def place_order(client, **overrides):
    return client.post("/api/orders", {**SHIPPING, **overrides}, format="json")


# trace: ADDR-008
def buy(client, *lines, coupon=None, **shipping):
    """カート投入→（クーポン適用）→注文確定を Web API で行い、注文詳細表現を返す。"""
    for code, quantity in lines:
        response = add_item(client, code, quantity)
        assert response.status_code == 200, response.content
    if coupon:
        response = client.post("/api/cart/coupon", {"coupon_code": coupon}, format="json")
        assert response.status_code == 200, response.content
    response = place_order(client, **shipping)
    assert response.status_code == 201, response.content
    return response.json()


# trace: ADDR-008
def pay(client, order_id, instruction="approve"):
    return client.post(f"/api/orders/{order_id}/payment", {"mock_instruction": instruction}, format="json")


# trace: ADDR-008
def error_code(response):
    return response.json()["error"]["code"]


# trace: ADDR-006
def text(response):
    return response.content.decode("utf-8")


# trace: ADDR-006
def db_snapshot():
    """拒否された要求でデータが変わらないことを確かめるための主要データの写し。"""
    from accounts.models import User
    from cart.models import Cart, CartItem
    from catalog.models import Sku
    from orders.models import Order, OrderStatusHistory, PaymentRecord, ShippingAddress

    return {
        "users": sorted(User.objects.values_list("email", "role", "name")),
        "stock": sorted(Sku.objects.values_list("sku", "stock_quantity", "price")),
        "carts": sorted(Cart.objects.values_list("pk", "status", "coupon_id")),
        "cart_items": sorted(CartItem.objects.values_list("pk", "sku_id", "quantity")),
        "orders": sorted(Order.objects.values_list("pk", "status", "tracking_number", "total_amount")),
        "addresses": sorted(ShippingAddress.objects.values_list("order_id", "recipient_name", "address1")),
        "payments": sorted(PaymentRecord.objects.values_list("pk", "result")),
        "history": OrderStatusHistory.objects.count(),
    }


# ---------------------------------------------------------------- 同時実行


# trace: ADDR-006
def run_simultaneously(functions, timeout=60):
    """各関数を別スレッドで同時に開始する。戻り値は (結果の一覧, 送信開始時刻の最大差（秒）)。"""
    count = len(functions)
    barrier = threading.Barrier(count)
    results, starts, errors = [None] * count, [None] * count, []

    def worker(index, function):
        try:
            barrier.wait(timeout)
            starts[index] = time.perf_counter()
            results[index] = function()
        except BaseException as error:  # noqa: BLE001 - スレッドの例外を呼出し元へ伝える
            errors.append(error)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker, args=(index, function)) for index, function in enumerate(functions)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout)
    if errors:
        raise errors[0]
    assert all(start is not None for start in starts), "同時要求が開始されなかった"
    return results, max(starts) - min(starts)


# ---------------------------------------------------------------- ログ


# trace: ADDR-010
@contextmanager
def captured_logs():
    """アプリケーションログ（ADDR-010 の JSON Lines、標準出力と同じフォーマッタ）を捕捉する。"""
    from common.jsonlog import JsonLinesFormatter

    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonLinesFormatter())
    root = logging.getLogger()
    root.addHandler(handler)
    previous = root.level
    root.setLevel(logging.INFO)
    lines = []
    try:
        yield lines
    finally:
        root.removeHandler(handler)
        root.setLevel(previous)
        lines.extend(line for line in stream.getvalue().splitlines() if line.strip())


# ---------------------------------------------------------------- HTTP（waitress）


# trace: ADDR-017
@contextmanager
def live_waitress():
    """本番と同じ waitress の起動設定（config.serve.server_options）で試験DBに接続したアプリを配信する。"""
    from django.conf import settings
    from waitress.server import create_server

    from config import serve
    from config.wsgi import application

    options = serve.server_options(settings)
    options["listen"] = "127.0.0.1:0"
    server = create_server(application, **options)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.effective_port}"
    finally:
        server.close()
        thread.join(5)


# trace: ADDR-017
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# trace: ADDR-017, ADDR-002
class HttpSession:
    """Cookie を保持し、リダイレクトを追わない HTTP クライアント（診断の要求送信に用いる）。"""

    def __init__(self, base_url):
        self.base_url = base_url
        self.cookies = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies), _NoRedirect)

    def request(self, method, path, body=None, headers=None, raw=None):
        data = raw
        all_headers = dict(headers or {})
        if body is not None and raw is None:
            if all_headers.get("Content-Type", "").startswith("application/json"):
                data = json.dumps(body).encode("utf-8")
            else:
                data = urllib.parse.urlencode(body).encode("utf-8")
                all_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
        request = urllib.request.Request(self.base_url + path, data=data, method=method, headers=all_headers)
        try:
            response = self.opener.open(request, timeout=30)
        except urllib.error.HTTPError as error:
            response = error
        body_bytes = response.read()
        return (response.status, dict(response.headers.items()), response.headers.get_all("Set-Cookie") or [],
                body_bytes.decode("utf-8", "replace"))

    def csrf_token(self, path):
        _, _, _, body = self.request("GET", path)
        match = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', body)
        assert match, f"CSRF トークンが画面にない: {path}"
        return match.group(1)

    def post_form(self, path, fields, form_path=None):
        token = self.csrf_token(form_path or path)
        return self.request("POST", path, {**fields, "csrfmiddlewaretoken": token},
                            headers={"Origin": self.base_url, "Referer": self.base_url + (form_path or path)})

    def cookie(self, name):
        for item in self.cookies:
            if item.name == name:
                return item.value
        return None


# 内部情報（NFR-SC-10）：スタックトレース・SQL 文・ファイルパス・ライブラリの名称とバージョン
INTERNAL_INFO_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"Traceback \(most recent call last\)", r"File \"[^\"]+\.py\"", r"\bline \d+, in\b",
        r"\bSELECT\b.+\bFROM\b", r"\bINSERT INTO\b", r"\bUPDATE\b.+\bSET\b", r"psycopg", r"OperationalError",
        r"IntegrityError", r"ProgrammingError", r"django\.(db|core|http|urls)", r"Django/\d", r"Django \d",
        r"Python/\d", r"Python \d\.\d", r"waitress", r"whitenoise", r"rest_framework", r"/workspace/",
        r"site-packages", r"[A-Za-z]:\\\\", r"Request Method:", r"DEBUG = True", r"Exception Value",
    )
]


# trace: ADDR-006
def internal_info(text_value):
    """応答本文・ヘッダーに含まれる内部情報のパターン（なければ空）。"""
    return [pattern.pattern for pattern in INTERNAL_INFO_PATTERNS if pattern.search(text_value)]


# ---------------------------------------------------------------- 一時スタック（ENV-01 の compose 構成）


# trace: ADDR-017
def stack_settings():
    """結合試験の実行環境が与える一時スタック（リポジトリの compose.yaml を別プロジェクト名・別ポートで起動）。"""
    return {
        "base_url": os.environ.get("MC_STACK_BASE_URL", ""),
        "compose_args": json.loads(os.environ.get("MC_STACK_COMPOSE_ARGS", "[]")),
    }


# trace: ADDR-017
def http_get(url, timeout=10, headers=None):
    request = urllib.request.Request(url, method="GET", headers=headers or {})
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        response = error
    return response.status, dict(response.headers.items()), response.read().decode("utf-8", "replace")


# ---------------------------------------------------------------- ブラウザ（Google Chrome・Microsoft Edge）

BROWSER_CHANNELS = ("chrome", "msedge")


# trace: ADDR-006
@contextmanager
def browser_page(channel="chrome", width=1280, height=720):
    """PC にインストール済みの Chrome／Edge をヘッドレスで起動する（スクロールバーは実ブラウザと同じく表示する）。"""
    from playwright.sync_api import sync_playwright

    previous = os.environ.get("DJANGO_ALLOW_ASYNC_UNSAFE")
    os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=channel, headless=True,
                                                 ignore_default_args=["--hide-scrollbars"])
            context = browser.new_context(viewport={"width": width, "height": height}, locale="ja-JP")
            page = context.new_page()
            page.errors = []
            page.on("pageerror", lambda error: page.errors.append(str(error)))
            try:
                yield page
            finally:
                browser.close()
    finally:
        if previous is None:
            os.environ.pop("DJANGO_ALLOW_ASYNC_UNSAFE", None)
        else:
            os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = previous


# trace: ADDR-002
def submit(page, selector, *, dialog="accept"):
    """送信ボタンを押して遷移を待つ。確認ダイアログ（MSG-01）は accept／dismiss で応答する。"""
    if dialog:
        page.once("dialog", lambda box: box.accept() if dialog == "accept" else box.dismiss())
    with page.expect_navigation():
        page.click(selector)


# trace: ADDR-002
def browser_login(page, base_url, email, password):
    page.goto(base_url + "/login")
    page.fill("#email", email)
    page.fill("#password", password)
    submit(page, "button:has-text('ログイン')", dialog=None)
