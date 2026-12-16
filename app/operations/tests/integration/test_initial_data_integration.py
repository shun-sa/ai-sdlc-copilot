# trace: FR-060, NFR-OM-04, NFR-OM-13, NFR-EN-04, AC-UC-013-001, AC-UC-013-002, AC-UC-013-003, AC-UC-013-004, AC-UC-013-005, AC-UC-013-006, AC-UC-013-007, AC-UC-013-008, AC-UC-013-009, ADDR-011, ADDR-012, ADDR-010
"""初期データ一括投入の結合試験（定義ファイル → 管理コマンド → operations.services → DB・監査ログ → 画面・Web API）。

期待値は FR-060・NFR-OM-04・NFR-OM-13・NFR-EN-04 と UC-013 の AC、ADDR-011（全件取消し・初期化指定・BOM）から導出する。
"""
import io
import json
import os
import re
import subprocess
import sys

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection

from accounts.models import User
from audit.models import AuditLog
from cart.models import Cart, CartItem
from catalog.models import Category, Coupon, Product, ProductCategory, Sku, Supplier
from common.tests.integration import _helpers as h
from orders.models import Order, OrderItem, OrderStatusHistory, PaymentRecord, ShippingAddress

pytestmark = pytest.mark.django_db

COUNT_LABELS = {"users": "利用者", "suppliers": "仕入先", "categories": "商品分類", "products": "商品",
                "product_categories": "商品分類所属", "skus": "在庫単位", "coupons": "クーポン"}
STANDARD_COUNTS = {"users": 4, "suppliers": 2, "categories": 5, "products": 6, "product_categories": 6, "skus": 7,
                   "coupons": 5}
BUSINESS_MODELS = (Order, OrderItem, ShippingAddress, PaymentRecord, OrderStatusHistory, Cart, CartItem)


# trace: FR-060
def _counts():
    return {"users": User.objects.count(), "suppliers": Supplier.objects.count(),
            "categories": Category.objects.count(), "products": Product.objects.count(),
            "product_categories": ProductCategory.objects.count(), "skus": Sku.objects.count(),
            "coupons": Coupon.objects.count()}


# trace: FR-060, AC-UC-013-001
def _reported_counts(output):
    found = {}
    for key, label in COUNT_LABELS.items():
        match = re.search(rf"(?m)^\s*{label}\s*[:：]\s*(\d+)件\s*$", output)
        found[key] = int(match.group(1)) if match else None
    return found


# trace: FR-060, AC-UC-013-001, AC-UC-013-002, AC-UC-013-003, AC-UC-013-008, ADDR-011, ADDR-010
def test_initial_load_reports_counts_registers_master_data_and_loaded_accounts_can_log_in(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    with h.captured_logs() as lines:
        ok, out, err = h.load(tmp_path)
    assert ok, err
    assert "完了" in out and _reported_counts(out) == STANDARD_COUNTS == _counts()
    assert User.objects.filter(role="admin").count() == 2 and User.objects.filter(role="buyer").count() == 2
    assert {row.code: row.depth for row in Category.objects.all()} == {
        "kitchen": 1, "kitchen-cup": 2, "kitchen-cup-glass": 3, "kitchen-plate": 2, "living": 1}
    assert Sku.objects.get(sku="PLATE-BLU-02").supplier.code == "SUP-IT2"
    assert Coupon.objects.get(code="SPRING10").min_purchase_amount == 0
    assert Product.objects.get(code="MUG-001").is_published is True
    admin = h.api(h.ADMIN_X)
    assert admin.get("/api/admin/skus").status_code == 200
    assert h.api(h.BUYER_A).get("/api/auth/me").json()["role"] == "buyer"
    public = {row["code"] for row in h.api().get("/api/products").json()["results"]}
    assert public == {"MUG-001", "PLATE-002", "TRV-009", "GLS-003"}
    assert "HID-004-BK" in {row["sku"] for row in admin.get("/api/admin/skus").json()["results"]}
    audit = AuditLog.objects.get(event_type="initial_data_load")
    assert (audit.result, audit.user_id) == ("success", None)
    for key, number in STANDARD_COUNTS.items():
        assert re.search(rf"\b{key}\b\D{{0,4}}{number}\b", audit.detail or ""), (key, audit.detail)
    secrets = [*h.PASSWORDS, *h.PASSWORDS.values(), "購入者 青葉", "購入者 若葉", "管理者 甲", "管理者 乙"]
    for text_value in (out, err, audit.detail or "", "\n".join(lines)):
        for secret in secrets:
            assert secret not in text_value
    jobs = [json.loads(line) for line in lines if '"log_type":"job"' in line]
    assert jobs and jobs[-1]["result"] == "success"


# trace: FR-060, AC-UC-013-005, AC-UC-013-006, AC-UC-013-009, ADDR-011
def test_initial_load_with_any_violation_loads_nothing_and_lists_every_violation_without_values(tmp_path,
                                                                                                 test_support):
    test_support.set_now(h.BASE_TIME)
    data = h.definition()
    data["skus"][1]["price"] = -1
    data["skus"][2]["stock_quantity"] = 100000
    data["skus"][3]["supplier_code"] = "SUP-ZZZ"
    data["skus"].append(dict(data["skus"][0], spec_name="重複"))
    data["products"][1]["category_codes"] = ["kitchen-plate", "no-such-code"]
    data["coupons"][0]["valid_from"] = "2028-01-01T00:00:00+09:00"
    ok, out, err = h.load(tmp_path, data)
    assert not ok
    assert _counts() == dict.fromkeys(STANDARD_COUNTS, 0)
    violations = [line for line in err.splitlines() if re.match(r"\s*\[", line)]
    assert len(violations) == 6, err
    for label, row in (("在庫単位", 2), ("在庫単位", 3), ("在庫単位", 4), ("在庫単位", 8), ("商品", 2), ("クーポン", 1)):
        assert any(line.strip().startswith(f"[{label}] {row}行目") for line in violations), (label, row, err)
    for value in ("100000", "SUP-ZZZ", "no-such-code", "2028-01-01"):
        assert value not in err and value not in out
    assert list(AuditLog.objects.values_list("event_type", "result")) == [("initial_data_load", "failure")]
    single = h.definition()
    single["skus"][1]["price"] = -1
    ok, _, err = h.load(tmp_path, single, name="single.json")
    assert not ok and len([line for line in err.splitlines() if re.match(r"\s*\[", line)]) == 1
    ok, _, _ = h.load(tmp_path)
    assert ok and _counts() == STANDARD_COUNTS
    duplicate_ok, _, duplicate_err = h.load(tmp_path, name="again.json")
    assert not duplicate_ok and "[利用者] 1行目" in duplicate_err
    assert _counts() == STANDARD_COUNTS
    with pytest.raises(CommandError):
        call_command("load_initial_data", str(tmp_path / "missing.json"))
    assert AuditLog.objects.filter(result="failure").count() == 4


# trace: NFR-OM-04, AC-UC-013-004, AC-UC-013-007, ADDR-011, ADDR-012
def test_reset_load_after_orders_deletes_business_data_keeps_audit_and_invalidates_logins(tmp_path, test_support,
                                                                                          settings):
    settings.INITIAL_DATA_RESET_ALLOWED = True
    test_support.set_now(h.BASE_TIME)
    assert h.load(tmp_path)[0]
    h.api().post("/api/auth/register", {"email": "buyer-c@example.com", "password": "BuyerC-Pass9",
                                        "password_confirmation": "BuyerC-Pass9", "name": "購入者 丙"}, format="json")
    buyer, admin = h.api(h.BUYER_A), h.api(h.ADMIN_X)
    created = h.buy(buyer, ("MUG-001-WH", 2))
    paid = h.buy(buyer, ("MUG-001-WH", 1))
    h.pay(buyer, paid["order_id"])
    shipped = h.buy(h.api(h.BUYER_B), ("PLATE-BLU-02", 3))
    h.pay(h.api(h.BUYER_B), shipped["order_id"])
    admin.post(f"/api/admin/orders/{shipped['order_id']}/ship", {}, format="json")
    h.add_item(h.api("buyer-c@example.com", "BuyerC-Pass9"), "MUG-001-WH", 1)
    screen = h.screen(h.BUYER_A)
    assert created and all(model.objects.exists() for model in BUSINESS_MODELS)
    audit_before = AuditLog.objects.count()
    violating = h.definition()
    violating["skus"][0]["price"] = -1
    assert not h.load(tmp_path, violating, reset=True, name="bad.json")[0]
    assert Order.objects.count() == 3 and User.objects.filter(email="buyer-c@example.com").exists()
    ok, out, err = h.load(tmp_path, reset=True, name="reset1.json")
    assert ok, err
    assert _reported_counts(out) == STANDARD_COUNTS == _counts()
    assert all(not model.objects.exists() for model in BUSINESS_MODELS)
    assert not User.objects.filter(email="buyer-c@example.com").exists()
    assert (h.sku("MUG-001-WH").stock_quantity, h.sku("PLATE-BLU-02").stock_quantity) == (30, 12)
    assert AuditLog.objects.count() == audit_before + 2
    assert buyer.get("/api/auth/me").status_code == 401
    assert screen.get("/cart").status_code == 302
    ok, out, _ = h.load(tmp_path, reset=True, name="reset2.json")
    assert ok and _counts() == STANDARD_COUNTS and AuditLog.objects.count() == audit_before + 3
    settings.INITIAL_DATA_RESET_ALLOWED = False
    refused, _, refused_err = h.load(tmp_path, reset=True, name="reset3.json")
    assert not refused and "E-060-01" in refused_err and _counts() == STANDARD_COUNTS


# trace: NFR-OM-13, ADDR-011
def test_failed_load_inserts_zero_rows_and_rerun_with_fixed_file_matches_definition(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    broken = h.definition()
    broken["users"][2]["role"] = "operator"
    ok, out, err = h.load(tmp_path, broken, name="broken.json")
    assert not ok and "何も投入しませんでした" in err
    assert _counts() == dict.fromkeys(STANDARD_COUNTS, 0)
    ok, out, err = h.load(tmp_path, h.definition(), name="fixed.json")
    assert ok and _reported_counts(out) == STANDARD_COUNTS == _counts()


# trace: NFR-EN-04, FR-060, ADDR-011
def test_utf8_definition_keeps_japanese_characters_and_api_screens_use_jst(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    data = h.definition(extra_products=[{"code": "JIS-010", "name": "髙橋さんの𠮟り𩸽皿", "description": "旧字体：髙﨑・𠀋",
                                         "category_codes": ["living"], "registered_at": "2027-03-10T10:00:00+09:00"}],
                        extra_skus=[{"sku": "JIS-010-A", "product_code": "JIS-010", "supplier_code": "SUP-IT1",
                                     "spec_name": "𠮷野", "price": 1000, "stock_quantity": 3}])
    assert h.load(tmp_path, data)[0]
    product = Product.objects.get(code="JIS-010")
    assert (product.name, product.description) == ("髙橋さんの𠮟り𩸽皿", "旧字体：髙﨑・𠀋")
    detail = h.api().get(f"/api/products/{product.pk}")
    assert detail["Content-Type"].lower().startswith("application/json")
    assert detail.json()["name"] == "髙橋さんの𠮟り𩸽皿" and detail.json()["skus"][0]["spec_name"] == "𠮷野"
    page = h.screen().get(f"/products/{product.pk}")
    assert "charset=utf-8" in page["Content-Type"].lower() and "髙橋さんの𠮟り𩸽皿" in h.text(page)
    buyer = h.api(h.BUYER_A)
    order = h.buy(buyer, ("JIS-010-A", 1))
    assert order["ordered_at"] == "2027-04-10T10:00:00+09:00"
    assert buyer.get("/api/cart").status_code == 200
    coupon_cart = h.api(h.BUYER_B)
    h.add_item(coupon_cart, "MUG-001-BL", 1)
    coupon = coupon_cart.post("/api/cart/coupon", {"coupon_code": "SPRING10"}, format="json").json()["coupon"]
    assert (coupon["valid_from"], coupon["valid_to"]) == ("2027-01-01T00:00:00+09:00", "2027-12-31T23:59:59+09:00")
    screen = h.text(h.screen(h.BUYER_A).get(f"/orders/{order['order_id']}"))
    assert "2027/04/10 10:00" in screen
    bom_path = h.write_definition(tmp_path, h.definition(), name="with-bom.json", bom=True)
    sjis_path = tmp_path / "sjis.json"
    sjis_path.write_bytes(json.dumps(h.definition(), ensure_ascii=False).encode("shift_jis"))
    for path in (bom_path, sjis_path):
        err = io.StringIO()
        with pytest.raises(CommandError):
            call_command("load_initial_data", str(path), stderr=err)
        assert "E-060-03" in err.getvalue()
    assert Product.objects.filter(code="JIS-010").count() == 1


# trace: FR-060, AC-UC-013-001, ADDR-011
@pytest.mark.django_db(transaction=True)
def test_manage_py_command_line_exit_codes_and_operator_output(tmp_path, test_support):
    path = h.write_definition(tmp_path, h.definition())
    environment = dict(os.environ, POSTGRES_DB=connection.settings_dict["NAME"], PYTHONUTF8="1",
                       PYTHONIOENCODING="utf-8")
    command = [sys.executable, "manage.py", "load_initial_data"]
    success = subprocess.run([*command, str(path)], cwd=h.APP_ROOT, env=environment, capture_output=True,
                             timeout=120, encoding="utf-8")
    assert success.returncode == 0, success.stderr
    assert _reported_counts(success.stdout) == STANDARD_COUNTS == _counts()
    duplicate = subprocess.run([*command, str(path)], cwd=h.APP_ROOT, env=environment, capture_output=True,
                               timeout=120, encoding="utf-8")
    assert duplicate.returncode != 0 and "何も投入しませんでした" in duplicate.stderr
    wrong = subprocess.run([*command, str(path), "--force"], cwd=h.APP_ROOT, env=environment, capture_output=True,
                           timeout=120, encoding="utf-8")
    assert wrong.returncode != 0 and "E-060-01" in wrong.stderr
    assert list(AuditLog.objects.order_by("pk").values_list("result", flat=True)) == ["success", "failure", "failure"]
    assert _counts() == STANDARD_COUNTS
