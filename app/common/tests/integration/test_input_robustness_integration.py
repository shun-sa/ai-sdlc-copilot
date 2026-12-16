# trace: NFR-SC-04, NFR-SC-10, NFR-OM-11, FR-001, FR-002, FR-011, FR-021, FR-022, FR-024, FR-030, FR-031, FR-032, FR-040, FR-041, FR-043, FR-060, AC-UC-002-005, AC-UC-002-007, ADDR-001, ADDR-002, ADDR-006, ADDR-008, ADDR-010, ADDR-011
"""外部入力の頑健性の結合試験（GAP_FILL：上限超過・深い入れ子・使用できない文字・形式外のセッション Cookie・LOG-05）。

画面・Web API の要求 → 認証・権限 → 入力検証（common の共通検証・JSON 解析）→ services → DB・ログを連携させて確かめる。
期待値の出典：
- NFR-SC-04：全外部入力をシステムが検証し、攻撃的な入力でも入力エラーまたは通常の処理となり、DB の操作のエラー・
  意図しないデータ変更が0件。
- ADDR-008：解析できない JSON 本文・オブジェクトでない本文は VALIDATION_ERROR（details の field は body）、
  判定順序は ①認証（401）→ ②権限（403）→ ③入力（400）。全エラーを受領指定の形式にし内部情報を含めない（NFR-SC-10）。
- LOG-02（NFR-OM-11）：エラーログはシステムエラー・外部連携エラー・DB 接続断の発生時だけ。利用者が原因の入力では出さない。
- FR-002・E-002-01／E-002-02・AC-UC-002-005・AC-UC-002-007（BR-UC-002-012）：ログインの入力エラーは未入力（と JSON 文字列以外）
  だけ。それ以外の誤りは区別しない認証失敗（401 INVALID_CREDENTIALS、画面は SCR-004-OP01 の共通の文言）で監査ログ1件。
- FR-041：注文日（終了）は年月日の形式の実在する日付で、その日を含む（9999-12-31 も実在する日付）。※別ファイルで確認
- LOG-05（ADDR-010）：初期データ一括投入の結果は1件1行の UTF-8 の JSON、違反内容はデータ名・行番号・項目・理由（値なし）。
クエリの項目数の上限超過を field=query とする扱いは SR-IMPL-005 の修正仕様（ADDR-008 のクエリの範囲）による。
"""
import io
import json
import logging

import pytest
from django.conf import settings
from django.test import Client

from accounts.models import User
from audit.models import AuditLog
from catalog.models import Supplier
from common.tests.integration import _helpers as h
from orders.models import Order

pytestmark = pytest.mark.django_db

UNUSABLE_JSON = ["\x00", "a\x00b", "\ud800", "x\udfff"]  # JSON の \u0000・\ud800 等で届く使用できない文字
UNUSABLE_QUERY = ["\x00", "a\x00b"]  # クエリ・フォームは %00 で届く
LOGIN_FAILURE = "メールアドレスまたはパスワードが正しくありません。"


# trace: NFR-SC-04, ADDR-006
@pytest.fixture
def world(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    ok, _, err = h.load(tmp_path)
    assert ok, err
    buyer = h.api(h.BUYER_A)
    created = h.buy(buyer, ("MUG-001-WH", 1))
    paid = h.buy(buyer, ("MUG-001-BL", 1))
    assert h.pay(buyer, paid["order_id"]).status_code == 200
    item = h.add_item(buyer, "PLATE-BLU-02", 1).json()["items"][0]["cart_item_id"]
    return {"support": test_support, "buyer": buyer, "admin": h.api(h.ADMIN_X), "created": created["order_id"],
            "paid": paid["order_id"], "item": item}


# trace: NFR-SC-04, ADDR-008
def _raw(client, method, path, body, content_type="application/json"):
    """本文をそのまま送る（JSON は ensure_ascii で書き、対になっていないサロゲートを \\ud800 のエスケープで送る）。"""
    data = body if isinstance(body, (bytes, str)) else json.dumps(body)
    return getattr(client, method)(path, data=data, content_type=content_type)


# trace: NFR-SC-04, ADDR-001
def _bearer(token):
    from rest_framework.test import APIClient

    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer " + token)
    return client


# trace: NFR-OM-11, ADDR-010
def _errors(lines):
    """LOG-02（エラーログ）の行。"""
    return [line for line in (json.loads(item) for item in lines) if line.get("log_type") == "error"]


# trace: NFR-SC-04, ADDR-008
def _validation(response, field):
    assert response.status_code == 400, (field, response.status_code, response.content[:300])
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    fields = {item["field"] for item in body["details"]}
    assert field in fields, (field, fields)
    assert h.internal_info(h.text(response)) == []
    return fields


# trace: NFR-SC-04, ADDR-006
def _same_data(before):
    after = h.db_snapshot()
    after["carts"] = [row for row in after["carts"] if row in before["carts"]]
    assert after == before


# trace: NFR-SC-04, NFR-SC-10, NFR-OM-11, FR-001, FR-002, FR-021, FR-022, FR-030, FR-031, FR-041, FR-043, ADDR-008, ADDR-010
def test_oversized_body_and_query_are_input_errors_after_authentication_and_permission(world):
    limit = settings.DATA_UPLOAD_MAX_MEMORY_SIZE
    big = json.dumps({"email": "a" * (3 * 1024 * 1024) + "@example.com", "password": "x"})
    anonymous, buyer, admin = h.api(), world["buyer"], world["admin"]
    invalid = _bearer("0" * 32)
    paid, item = world["paid"], world["item"]
    before, audits = h.db_snapshot(), AuditLog.objects.count()
    with h.captured_logs() as lines:
        # 認証不要の API：入力（本文）の誤り
        _validation(_raw(anonymous, "post", "/api/auth/login", big), "body")
        _validation(_raw(anonymous, "post", "/api/auth/register", big), "body")
        _validation(_raw(anonymous, "post", "/api/auth/login", big, "text/plain"), "body")
        # 認証が必要な API：①認証 → ②権限 → ③入力の順
        for method, path in (("post", "/api/cart/items"), ("post", "/api/orders"), ("patch", f"/api/cart/items/{item}"),
                             ("post", f"/api/orders/{world['created']}/payment")):
            for client in (anonymous, invalid):
                response = _raw(client, method, path, big)
                assert response.status_code == 401 and h.error_code(response) == "AUTHENTICATION_REQUIRED", path
            denied = _raw(admin, method, path, big)
            assert denied.status_code == 403 and h.error_code(denied) == "PERMISSION_DENIED", path
            _validation(_raw(buyer, method, path, big), "body")
        ship = f"/api/admin/orders/{paid}/ship"
        assert _raw(anonymous, "post", ship, big).status_code == 401
        assert h.error_code(_raw(buyer, "post", ship, big)) == "PERMISSION_DENIED"
        _validation(_raw(admin, "post", ship, big), "body")
        # クエリの項目数の上限超過
        many = "&".join(f"k{index}=1" for index in range(settings.DATA_UPLOAD_MAX_NUMBER_FIELDS + 100))
        _validation(anonymous.get("/api/products?" + many), "query")
        assert anonymous.get("/api/admin/orders?" + many).status_code == 401
        assert h.error_code(buyer.get("/api/admin/orders?" + many)) == "PERMISSION_DENIED"
        _validation(admin.get("/api/admin/orders?" + many), "query")
        # 画面のフォームの上限超過
        screen = Client(raise_request_exception=False)
        page = screen.post("/login", data="email=" + "a" * (3 * 1024 * 1024) + "&password=x",
                           content_type="application/x-www-form-urlencoded")
        assert page.status_code == 400 and h.internal_info(h.text(page)) == []
    assert _errors(lines) == []
    _same_data(before)
    assert AuditLog.objects.count() == audits
    # 境界：上限ちょうどは通常の処理（E-002-02 の認証失敗）、上限＋1バイトは入力エラー
    prefix, suffix = '{"email": "', '@example.com", "password": "x"}'
    exact = prefix + "a" * (limit - len(prefix) - len(suffix)) + suffix
    assert len(exact.encode("utf-8")) == limit
    normal = _raw(anonymous, "post", "/api/auth/login", exact)
    assert normal.status_code == 401 and h.error_code(normal) == "INVALID_CREDENTIALS"
    over = prefix + "a" * (limit - len(prefix) - len(suffix) + 1) + suffix
    _validation(_raw(anonymous, "post", "/api/auth/login", over), "body")
    fields = "&".join(f"k{index}=1" for index in range(settings.DATA_UPLOAD_MAX_NUMBER_FIELDS))
    assert anonymous.get("/api/products?" + fields).status_code == 200


# trace: NFR-SC-04, NFR-SC-10, NFR-OM-11, FR-001, FR-002, FR-021, FR-022, FR-030, FR-031, FR-043, ADDR-008, ADDR-010
def test_deeply_nested_json_body_is_input_error_after_authentication_and_permission(world):
    depth = 100_000
    bodies = ["[" * depth + "]" * depth, '{"a":' * (depth // 2) + "1" + "}" * (depth // 2),
              '{"email": ' + "[" * depth + "]" * depth + ', "password": "x"}', "[" * (2 * depth)]
    anonymous, buyer, admin, invalid = h.api(), world["buyer"], world["admin"], _bearer("0" * 32)
    before, audits = h.db_snapshot(), AuditLog.objects.count()
    with h.captured_logs() as lines:
        for body in bodies:
            assert len(body.encode("utf-8")) < settings.DATA_UPLOAD_MAX_MEMORY_SIZE
            _validation(_raw(anonymous, "post", "/api/auth/login", body), "body")
            _validation(_raw(anonymous, "post", "/api/auth/register", body), "body")
            for client in (anonymous, invalid):
                assert _raw(client, "post", "/api/cart/items", body).status_code == 401
            assert h.error_code(_raw(admin, "post", "/api/cart/items", body)) == "PERMISSION_DENIED"
            for method, path in (("post", "/api/cart/items"), ("post", "/api/orders"),
                                 ("patch", f"/api/cart/items/{world['item']}"),
                                 ("post", f"/api/orders/{world['created']}/payment")):
                _validation(_raw(buyer, method, path, body), "body")
            ship = f"/api/admin/orders/{world['paid']}/ship"
            assert _raw(anonymous, "post", ship, body).status_code == 401
            assert h.error_code(_raw(buyer, "post", ship, body)) == "PERMISSION_DENIED"
            _validation(_raw(admin, "post", ship, body), "body")
        # 解析できる程度の入れ子が項目値にある場合は、その項目の型の誤り（本文は解析できる）
        nested = '{"email": ' + "[" * 500 + "]" * 500 + ', "password": "x"}'
        assert _validation(_raw(anonymous, "post", "/api/auth/register", nested), "email")
    assert _errors(lines) == []
    _same_data(before)
    assert AuditLog.objects.count() == audits


# trace: NFR-SC-04, NFR-OM-11, FR-001, FR-011, FR-021, FR-022, FR-024, FR-030, FR-031, FR-032, FR-040, FR-041, FR-043, ADDR-008, ADDR-010
def test_unusable_characters_in_every_api_input_are_input_errors_without_database_error(world):
    buyer, admin, anonymous = world["buyer"], world["admin"], h.api()
    register = {"email": "nul-check@example.com", "password": "Passw0rd123", "password_confirmation": "Passw0rd123",
                "name": "検証 太郎"}
    before = h.db_snapshot()
    users, orders = User.objects.count(), Order.objects.count()
    with h.captured_logs() as lines:
        for value in UNUSABLE_JSON:
            for field in register:
                body = dict(register, **{field: value})
                if field == "password":
                    body["password_confirmation"] = value
                _validation(_raw(anonymous, "post", "/api/auth/register", body), field)
            for field in h.SHIPPING:
                _validation(_raw(buyer, "post", "/api/orders", dict(h.SHIPPING, **{field: value})), field)
            _validation(_raw(buyer, "post", "/api/cart/coupon", {"coupon_code": value}), "coupon_code")
            _validation(_raw(buyer, "post", "/api/cart/items", {"sku_id": value, "quantity": 1}), "sku_id")
            _validation(_raw(buyer, "patch", f"/api/cart/items/{world['item']}", {"quantity": value}), "quantity")
            _validation(_raw(buyer, "post", f"/api/orders/{world['created']}/payment", {"mock_instruction": value}),
                        "mock_instruction")
            _validation(_raw(admin, "post", f"/api/admin/orders/{world['paid']}/ship", {"tracking_number": value}),
                        "tracking_number")
        for value in UNUSABLE_QUERY:
            for field in ("keyword", "sort", "category_id", "page"):
                _validation(anonymous.get("/api/products", {field: value}), field)
            for field in ("sku", "product_name", "supplier_code", "low_stock_only", "page"):
                _validation(admin.get("/api/admin/skus", {field: value}), field)
            for field in ("order_number", "status", "ordered_from", "ordered_to", "email", "page"):
                _validation(admin.get("/api/admin/orders", {field: value}), field)
            _validation(buyer.get("/api/orders", {"page": value}), "page")
    assert _errors(lines) == []
    _same_data(before)
    assert (User.objects.count(), Order.objects.count()) == (users, orders)
    # 対になったサロゲート（1文字）は使用できる文字として通常どおり登録される
    paired = _raw(anonymous, "post", "/api/auth/register", dict(register, name="\U00020bb7田 花子"))
    assert paired.status_code == 201 and User.objects.get(email="nul-check@example.com").name == "\U00020bb7田 花子"


# trace: NFR-SC-04, NFR-OM-11, FR-001, FR-002, FR-011, FR-024, FR-030, FR-040, FR-041, FR-043, ADDR-002, ADDR-010
def test_unusable_characters_in_screen_forms_and_malformed_session_cookies_change_nothing(world):
    h.add_item(world["buyer"], "MUG-001-BL", 1)
    buyer, admin = h.screen(h.BUYER_A), h.screen(h.ADMIN_X)
    visitor = Client(raise_request_exception=False)
    register = {"email": "nul-screen@example.com", "password": "Passw0rd123", "password_confirmation": "Passw0rd123",
                "name": "検証 花子"}
    marks = ('class="field-error"', 'class="field-errors"', 'class="message message-error"')
    before = h.db_snapshot()
    with h.captured_logs() as lines:
        for value in UNUSABLE_QUERY:
            pages = [visitor.get("/", {"keyword": value}), admin.get("/admin/skus", {"sku": value}),
                     admin.get("/admin/skus", {"product_name": value}), admin.get("/admin/orders", {"email": value}),
                     admin.get("/admin/orders", {"order_number": value}),
                     buyer.post("/cart/coupon", {"coupon_code": value}),
                     admin.post(f"/admin/orders/{world['paid']}/ship", {"tracking_number": value})]
            for field in register:
                pages.append(visitor.post("/register", dict(register, **{field: value})))
            for field in h.SHIPPING:
                pages.append(buyer.post("/checkout", dict(h.SHIPPING, **{field: value})))
            for page in pages:
                assert page.status_code == 200, (value, page.status_code)
                assert any(mark in h.text(page) for mark in marks), value
                assert h.internal_info(h.text(page)) == []
        # 形式外のセッション Cookie は照合せず未ログインとして扱う（画面は表示でき、ログインが必要な画面はログインへ誘導）
        for cookie in ("\x00abc", "%00", "a" * 8000, "A" * 32, "a" * 31 + "\x00", "a" * 31, "a" * 33,
                       "' OR '1'='1", "a" * 32):
            top = visitor.get("/", HTTP_COOKIE="sessionid=" + cookie)
            assert top.status_code == 200 and 'class="user-name"' not in h.text(top), repr(cookie[:10])
            orders = visitor.get("/orders", HTTP_COOKIE="sessionid=" + cookie)
            assert orders.status_code == 302 and orders["Location"].startswith("/login"), repr(cookie[:10])
        for name in ("csrftoken", "messages", "django_language"):
            assert visitor.get("/", HTTP_COOKIE=f"{name}=a\x00b").status_code == 200
        # 戻り先に使用できない文字を含めても採用しない（既定の遷移先）
        assert visitor.get("/login", {"next": "/\x00"}).status_code == 200
        login = Client().post("/login", {"email": h.BUYER_A, "password": h.PASSWORDS[h.BUYER_A], "next": "/\x00"})
        assert login.status_code == 302 and login["Location"] == "/"
    assert _errors(lines) == []
    _same_data(before)
    assert not User.objects.filter(email="nul-screen@example.com").exists()


# trace: FR-002, NFR-SC-04, NFR-OM-11, AC-UC-002-005, AC-UC-002-007, ADDR-001, ADDR-002, ADDR-010
def test_login_with_unusable_characters_is_authentication_failure_with_one_audit_record(world):
    anonymous = h.api()
    password, buyer_id = h.PASSWORDS[h.BUYER_A], h.user_id(h.BUYER_A)
    wrong = _raw(anonymous, "post", "/api/auth/login", {"email": h.BUYER_A, "password": "Wrong1234"})
    assert wrong.status_code == 401
    attempts = [({"email": h.BUYER_A + "\x00", "password": password}, None),
                ({"email": "\x00", "password": password}, None),
                ({"email": "\ud800" + h.BUYER_A, "password": password}, None),
                ({"email": h.BUYER_A, "password": password + "\x00"}, buyer_id),
                ({"email": h.BUYER_A, "password": "\udfff" + password}, buyer_id)]
    with h.captured_logs() as lines:
        for body, expected_user in attempts:
            start = AuditLog.objects.count()
            response = _raw(anonymous, "post", "/api/auth/login", body)
            assert response.status_code == 401 and response.json() == wrong.json(), body.keys()
            assert "token" not in response.json() and h.internal_info(h.text(response)) == []
            records = list(AuditLog.objects.order_by("pk")[start:].values_list("event_type", "user_id", "result"))
            assert records == [("login_failure", expected_user, "failure")]
        # 未入力との組合せは E-002-01（未入力の項目だけ）で監査ログなし
        start = AuditLog.objects.count()
        missing = _raw(anonymous, "post", "/api/auth/login", {"email": "", "password": "\x00"})
        assert missing.status_code == 400 and h.error_code(missing) == "VALIDATION_ERROR"
        assert [item["field"] for item in missing.json()["error"]["details"]] == ["email"]
        assert AuditLog.objects.count() == start
        # 画面（SCR-004）：共通の認証失敗の文言で本画面に留まり、ログイン状態にならない
        expected = Client().post("/login", {"email": h.BUYER_A, "password": "Wrong1234", "next": ""})
        for email, pw, expected_user in ((h.BUYER_A + "\x00", password, None), ("\x00", password, None),
                                         (h.BUYER_A, password + "\x00", buyer_id)):
            start = AuditLog.objects.count()
            client = Client()
            page = client.post("/login", {"email": email, "password": pw, "next": ""})
            assert page.status_code == 200 and LOGIN_FAILURE in h.text(page)
            assert expected.status_code == 200 and LOGIN_FAILURE in h.text(expected)
            assert client.get("/orders").status_code == 302
            records = list(AuditLog.objects.order_by("pk")[start:].values_list("event_type", "user_id", "result"))
            assert records == [("login_failure", expected_user, "failure")]
    assert _errors(lines) == []
    log_text = "\n".join(lines)
    assert h.BUYER_A not in log_text and password not in log_text


# trace: NFR-OM-11, FR-060, ADDR-010, ADDR-011
def test_job_log_with_lone_surrogate_item_name_is_one_utf8_json_line_and_nothing_is_loaded(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    data = h.definition()
    data["suppliers"][0]["x\ud800"] = 1
    data["users"][0]["name"] = "秘匿値ZQ7\x00X"
    path = tmp_path / "surrogate.json"
    path.write_bytes(json.dumps(data, ensure_ascii=True).encode("utf-8"))
    from common.jsonlog import JsonLinesFormatter

    # 本番の標準出力と同じく UTF-8 で厳格に符号化する出力先（符号化できない行は欠落する）
    stream = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="strict", newline="\n")
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonLinesFormatter())
    root = logging.getLogger()
    previous = root.level
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    try:
        from django.core.management import call_command
        from django.core.management.base import CommandError

        out, err = io.StringIO(), io.StringIO()
        with pytest.raises(CommandError):
            call_command("load_initial_data", str(path), stdout=out, stderr=err)
        handler.flush()
        written = stream.buffer.getvalue().decode("utf-8")
    finally:
        root.removeHandler(handler)
        root.setLevel(previous)
    jobs = [json.loads(line) for line in written.splitlines() if line.strip() and '"log_type":"job"' in line]
    assert len(jobs) == 1 and jobs[0]["result"] == "failure"
    violations = {(item["dataset"], item["row"], item["field"]) for item in jobs[0]["violations"]}
    assert ("suppliers", 1, "x\ud800") in violations and ("users", 1, "name") in violations
    assert all(set(item) == {"dataset", "row", "field", "reason"} and item["reason"] for item in jobs[0]["violations"])
    assert "秘匿値ZQ7" not in written and "秘匿値ZQ7" not in out.getvalue() + err.getvalue()
    assert User.objects.count() == 0 and Supplier.objects.count() == 0
    assert AuditLog.objects.filter(event_type="initial_data_load", result="failure").count() == 1
