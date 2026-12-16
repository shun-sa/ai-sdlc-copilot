# trace: FR-010, FR-011, FR-012, FR-040, AC-UC-003-001, AC-UC-003-002, AC-UC-003-003, AC-UC-003-004, AC-UC-003-005, AC-UC-003-007, AC-UC-003-008, AC-UC-003-009, AC-UC-003-012, AC-UC-003-013, AC-UC-003-015, AC-UC-003-016, AC-UC-003-017, AC-UC-010-001, AC-UC-010-002, AC-UC-010-004, AC-UC-010-005, AC-UC-010-007, AC-UC-010-009, AC-UC-010-010, AC-UC-010-011, ADDR-008, ADDR-011
"""商品カタログ・在庫単位一覧の結合試験（初期データ一括投入 → DB → catalog.services → Web API／画面）。

期待値は FR-010〜FR-012・FR-040 と UC-003・UC-010 の AC、ADDR-008（項目名・ページング・エラーコード）から導出する。
"""
import pytest
from django.test import Client

from common.tests.integration import _helpers as h

pytestmark = pytest.mark.django_db

EXTRA_PRODUCTS = [
    {"code": "CUP-007", "name": "Bamboo CUP", "description": "", "category_codes": [],
     "registered_at": "2027-03-07T10:00:00+09:00"},
    {"code": "OUT-008", "name": "在庫切れの皿", "description": "", "category_codes": ["kitchen-plate", "kitchen"],
     "registered_at": "2027-03-08T10:00:00+09:00"},
]
EXTRA_SKUS = [
    {"sku": "CUP-007-NA", "product_code": "CUP-007", "supplier_code": "SUP-IT2", "spec_name": "ナチュラル",
     "price": 9999999, "stock_quantity": 1},
    {"sku": "OUT-008-M", "product_code": "OUT-008", "supplier_code": "SUP-IT2", "spec_name": "M",
     "price": 1, "stock_quantity": 0},
]


# trace: FR-011, ADDR-011
@pytest.fixture
def catalog(tmp_path, test_support):
    test_support.set_now(h.BASE_TIME)
    ok, _, err = h.load(tmp_path, h.definition(extra_products=EXTRA_PRODUCTS, extra_skus=EXTRA_SKUS))
    assert ok, err
    return test_support


# trace: FR-011, ADDR-008
def _codes(response):
    return [row["code"] for row in response.json()["results"]]


# trace: FR-010, AC-UC-003-001, ADDR-008
def test_category_tree_from_initial_data_is_returned_in_tree_order_with_levels(catalog):
    response = h.api().get("/api/categories")
    assert response.status_code == 200
    rows = response.json()
    assert [row["code"] for row in rows] == ["kitchen", "kitchen-cup", "kitchen-cup-glass", "kitchen-plate", "living"]
    by_code = {row["code"]: row for row in rows}
    assert by_code["kitchen"]["parent_category_id"] is None and by_code["kitchen"]["level"] == 1
    assert by_code["kitchen-cup"]["parent_category_id"] == by_code["kitchen"]["category_id"]
    assert by_code["kitchen-cup-glass"]["level"] == 3 and by_code["kitchen-plate"]["level"] == 2
    assert set(rows[0]) == {"category_id", "code", "name", "parent_category_id", "level", "display_order"}


# trace: FR-010, AC-UC-003-002
def test_category_list_is_empty_array_without_data(test_support):
    response = h.api().get("/api/categories")
    assert response.status_code == 200 and response.json() == []
    products = h.api().get("/api/products").json()
    assert products == {"results": [], "page": 1, "page_size": 20, "total_count": 0, "total_pages": 0}


# trace: FR-011, AC-UC-003-003, AC-UC-003-004, AC-UC-003-005, AC-UC-003-007, AC-UC-003-013, ADDR-008
def test_product_search_combines_category_subtree_keyword_sort_and_tax_inclusive_minimum(catalog):
    client = h.api()
    default = client.get("/api/products")
    assert default.status_code == 200
    assert _codes(default) == ["OUT-008", "CUP-007", "GLS-003", "TRV-009", "PLATE-002", "MUG-001"]
    assert default.json()["total_count"] == 6 and default.json()["page_size"] == 20
    rows = {row["code"]: row for row in default.json()["results"]}
    assert (rows["MUG-001"]["min_price"], rows["MUG-001"]["min_price_incl_tax"]) == (1500, 1650)
    assert (rows["GLS-003"]["min_price"], rows["GLS-003"]["min_price_incl_tax"]) == (999, 1098)
    assert (rows["CUP-007"]["min_price"], rows["CUP-007"]["min_price_incl_tax"]) == (9999999, 10999998)
    assert (rows["OUT-008"]["min_price"], rows["OUT-008"]["min_price_incl_tax"], rows["OUT-008"]["in_stock"]) == (
        1, 1, False)
    assert rows["GLS-003"]["in_stock"] is True
    kitchen = h.product_id("MUG-001")
    categories = {row["code"]: row["category_id"] for row in client.get("/api/categories").json()}
    in_kitchen = client.get("/api/products", {"category_id": categories["kitchen"]})
    assert set(_codes(in_kitchen)) == {"MUG-001", "PLATE-002", "GLS-003", "OUT-008"}
    assert _codes(in_kitchen).count("OUT-008") == 1 and in_kitchen.json()["total_count"] == 4
    out = {row["code"]: row for row in in_kitchen.json()["results"]}["OUT-008"]
    assert sorted(item["category_id"] for item in out["categories"]) == sorted(
        [categories["kitchen"], categories["kitchen-plate"]])
    cups = client.get("/api/products", {"category_id": categories["kitchen-cup"], "keyword": " マグ "})
    assert _codes(cups) == ["MUG-001"]
    latin = client.get("/api/products", {"keyword": "  bamboo cup "})
    assert _codes(latin) == ["CUP-007"]
    assert _codes(client.get("/api/products", {"keyword": "%"})) == []
    ascending = client.get("/api/products", {"sort": "price_asc"})
    assert _codes(ascending) == ["OUT-008", "GLS-003", "TRV-009", "MUG-001", "PLATE-002", "CUP-007"]
    assert _codes(client.get("/api/products", {"sort": "price_desc"}))[0] == "CUP-007"
    assert client.get("/api/products", {"keyword": "非公開"}).json()["results"] == []
    assert kitchen in [row["product_id"] for row in in_kitchen.json()["results"]]


# trace: FR-011, AC-UC-003-008, AC-UC-003-009, AC-UC-003-012, ADDR-008
def test_product_search_paging_and_reports_every_invalid_condition(catalog):
    client = h.api()
    beyond = client.get("/api/products", {"page": 2})
    assert beyond.status_code == 200 and beyond.json()["results"] == [] and beyond.json()["total_pages"] == 1
    invalid = client.get("/api/products", {"category_id": "999999", "keyword": "あ" * 51, "sort": "cheap",
                                           "page": "0"})
    assert invalid.status_code == 400 and h.error_code(invalid) == "VALIDATION_ERROR"
    assert {item["field"] for item in invalid.json()["error"]["details"]} == {"category_id", "keyword", "sort", "page"}
    assert client.get("/api/products", {"category_id": "abc"}).status_code == 400
    assert client.get("/api/products", {"keyword": "あ" * 50}).status_code == 200


# trace: FR-012, AC-UC-003-015, AC-UC-003-016, ADDR-008
def test_product_detail_lists_skus_by_sku_without_supplier_and_hides_unavailable_products(catalog):
    client = h.api()
    response = client.get(f"/api/products/{h.product_id('MUG-001')}")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"product_id", "code", "name", "description", "categories", "skus"}
    assert [row["sku"] for row in body["skus"]] == ["MUG-001-BL", "MUG-001-WH"]
    assert body["skus"][1] == {"sku_id": h.sku("MUG-001-WH").pk, "sku": "MUG-001-WH", "spec_name": "ホワイト",
                               "price": 2500, "price_incl_tax": 2750, "stock_quantity": 30, "in_stock": True}
    assert "SUP-IT1" not in h.text(response) and "架空雑貨卸" not in h.text(response)
    for target in (h.product_id("HID-004"), h.product_id("NOS-005"), 999999, "abc"):
        missing = client.get(f"/api/products/{target}")
        assert missing.status_code == 404 and h.error_code(missing) == "NOT_FOUND"


# trace: FR-011, FR-012, AC-UC-003-017
def test_visitor_buyer_and_admin_receive_identical_catalog_results(catalog):
    results = []
    for client in (h.api(), h.api(h.BUYER_A), h.api(h.ADMIN_X)):
        results.append((client.get("/api/products").json(), client.get("/api/categories").json(),
                        client.get(f"/api/products/{h.product_id('GLS-003')}").json()))
    assert results[0] == results[1] == results[2]
    screens = [h.text(Client().get("/")), h.text(h.screen(h.BUYER_A).get("/")), h.text(h.screen(h.ADMIN_X).get("/"))]
    for page in screens:
        assert "1,098円（税込）／999円（税抜）" in page and "10,999,998円（税込）／9,999,999円（税抜）" in page


# trace: FR-040, AC-UC-010-001, AC-UC-010-002, AC-UC-010-004, AC-UC-010-005, AC-UC-010-007, AC-UC-010-009, ADDR-008
def test_admin_sku_list_includes_unpublished_and_applies_all_filters(catalog):
    admin = h.api(h.ADMIN_X)
    response = admin.get("/api/admin/skus")
    assert response.status_code == 200 and response.json()["page_size"] == 50
    skus = [row["sku"] for row in response.json()["results"]]
    assert skus == sorted(skus) and "HID-004-BK" in skus and len(skus) == 9
    hidden = {row["sku"]: row for row in response.json()["results"]}["HID-004-BK"]
    assert hidden["product_is_published"] is False and hidden["supplier_name"] == "架空雑貨卸 株式会社"
    assert set(hidden) == {"sku_id", "sku", "product_id", "product_code", "product_name", "spec_name",
                           "product_is_published", "supplier_name", "price", "stock_quantity", "is_low_stock"}
    prefix = admin.get("/api/admin/skus", {"sku": "mug-001"})
    assert [row["sku"] for row in prefix.json()["results"]] == ["MUG-001-BL", "MUG-001-WH"]
    by_name = admin.get("/api/admin/skus", {"product_name": "ブル", "supplier_code": "SUP-IT1"})
    assert by_name.json()["results"] == []
    by_supplier = admin.get("/api/admin/skus", {"supplier_code": "SUP-IT2"})
    assert {row["sku"] for row in by_supplier.json()["results"]} == {"PLATE-BLU-02", "TRV-009-NA", "CUP-007-NA",
                                                                     "OUT-008-M"}
    low = admin.get("/api/admin/skus", {"low_stock_only": "true"})
    assert {row["sku"] for row in low.json()["results"]} == {"TRV-009-NA", "GLS-003-S", "GLS-003-L", "CUP-007-NA",
                                                             "OUT-008-M"}
    stocks = {row["sku"]: row["is_low_stock"] for row in admin.get("/api/admin/skus", {"low_stock_only": "false"})
              .json()["results"]}
    assert stocks["GLS-003-S"] is True and stocks["PLATE-BLU-02"] is False
    combined = admin.get("/api/admin/skus", {"sku": "GLS", "low_stock_only": "true", "product_name": "グラス"})
    assert [row["sku"] for row in combined.json()["results"]] == ["GLS-003-L", "GLS-003-S"]
    assert admin.get("/api/admin/skus", {"page": 2}).json()["results"] == []
    invalid = admin.get("/api/admin/skus", {"supplier_code": "SUP-ZZZ", "low_stock_only": "yes", "page": "x",
                                            "sku": "S" * 33})
    assert invalid.status_code == 400
    assert {item["field"] for item in invalid.json()["error"]["details"]} == {"supplier_code", "low_stock_only",
                                                                              "page", "sku"}


# trace: FR-040, AC-UC-010-010, AC-UC-010-011, ADDR-008
def test_admin_sku_list_rejects_buyer_and_visitor_on_api_and_screen(catalog):
    assert h.error_code(h.api(h.BUYER_A).get("/api/admin/skus")) == "PERMISSION_DENIED"
    assert h.error_code(h.api().get("/api/admin/skus")) == "AUTHENTICATION_REQUIRED"
    assert h.screen(h.BUYER_A).get("/admin/skus").status_code == 403
    assert Client().get("/admin/skus")["Location"] == "/login?next=/admin/skus"
    page = h.text(h.screen(h.ADMIN_X).get("/admin/skus", {"low_stock_only": "true"}))
    assert "TRV-009-NA" in page and "PLATE-BLU-02" not in page
