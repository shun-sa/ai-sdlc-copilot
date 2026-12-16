# trace: FR-010, FR-011, FR-012, FR-040, NFR-SC-24, NFR-SC-03, NFR-LG-02, ADDR-008, ADDR-001
"""商品カタログの Web API（/api/categories、/api/products、/api/admin/skus）の単体テスト。

期待値の根拠：FR-010〜FR-012・FR-040 の出力項目（6.x.5）、NFR-SC-24（仕入先・公開状態を購入者・来訪者に返さない）、
NFR-SC-03（未ログインは認証エラー、権限の無い利用者区分は権限エラー）、NFR-LG-02（税込価格の併記）、ADDR-008。
"""
import pytest

from common.tests.unit._helpers import BASE_TIME, bearer, make_admin, make_category, make_product, make_sku, make_user

pytestmark = pytest.mark.django_db


# trace: FR-010, ADDR-008
def test_categories_payload(client):
    parent = make_category("kitchen", "キッチン", display_order=10)
    make_category("kitchen-cup", "カップ", parent=parent)
    body = client.get("/api/categories").json()
    assert body == [
        {"category_id": parent.pk, "code": "kitchen", "name": "キッチン", "parent_category_id": None, "level": 1,
         "display_order": 10},
        {"category_id": body[1]["category_id"], "code": "kitchen-cup", "name": "カップ",
         "parent_category_id": parent.pk, "level": 2, "display_order": 0},
    ]


# trace: FR-011, NFR-SC-24, NFR-LG-02, ADDR-008
def test_product_list_payload_excludes_supplier_and_publication(client):
    category = make_category(name="分類")
    product = make_product("マグ", categories=[category])
    make_sku(product, price=1500, stock=0)
    make_sku(product, price=999, stock=3)
    body = client.get("/api/products").json()
    assert set(body) == {"results", "page", "page_size", "total_count", "total_pages"}
    item = body["results"][0]
    assert item == {"product_id": product.pk, "code": product.code, "name": "マグ", "min_price": 999,
                    "min_price_incl_tax": 1098, "in_stock": True,
                    "categories": [{"category_id": category.pk, "name": "分類"}]}


# trace: FR-011, ADDR-008
def test_product_list_validation_error(client):
    response = client.get("/api/products", {"sort": "bad", "page": "x"})
    assert response.status_code == 400
    assert [d["field"] for d in response.json()["error"]["details"]] == ["sort", "page"]


# trace: FR-012, NFR-SC-24, NFR-LG-02, ADDR-008
def test_product_detail_payload(client):
    product = make_product("皿", description="説明文")
    sku = make_sku(product, price=2000, stock=0, sku="PL-01", spec_name="白")
    body = client.get(f"/api/products/{product.pk}").json()
    assert body == {
        "product_id": product.pk, "code": product.code, "name": "皿", "description": "説明文", "categories": [],
        "skus": [{"sku_id": sku.pk, "sku": "PL-01", "spec_name": "白", "price": 2000, "price_incl_tax": 2200,
                  "stock_quantity": 0, "in_stock": False}],
    }
    assert "supplier" not in str(body)


# trace: FR-012, ADDR-008
@pytest.mark.parametrize("path", ["/api/products/999999", "/api/products/abc", "/api/products/0"])
def test_product_detail_not_found(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


# trace: FR-040, NFR-SC-03, ADDR-008, ADDR-001
def test_admin_skus_payload_for_admin(client, test_support):
    test_support.set_now(BASE_TIME)
    admin = make_admin()
    product = make_product("非公開品", published=False)
    sku = make_sku(product, price=100, stock=5, sku="AD-1")
    header, _ = bearer(admin)
    body = client.get("/api/admin/skus", HTTP_AUTHORIZATION=header).json()
    assert body["page_size"] == 50
    assert body["results"] == [{
        "sku_id": sku.pk, "sku": "AD-1", "product_id": product.pk, "product_code": product.code,
        "product_name": "非公開品", "spec_name": "標準", "product_is_published": False,
        "supplier_name": sku.supplier.name, "price": 100, "stock_quantity": 5, "is_low_stock": True,
    }]


# trace: FR-040, NFR-SC-03, ADDR-008
def test_admin_skus_forbidden_for_buyer_and_requires_login(client, test_support):
    test_support.set_now(BASE_TIME)
    header, _ = bearer(make_user())
    forbidden = client.get("/api/admin/skus", HTTP_AUTHORIZATION=header)
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "PERMISSION_DENIED"
    assert client.get("/api/admin/skus").status_code == 401


# trace: FR-040, ADDR-008
def test_admin_skus_validation_error(client, test_support):
    test_support.set_now(BASE_TIME)
    header, _ = bearer(make_admin())
    response = client.get("/api/admin/skus", {"supplier_code": "NONE", "low_stock_only": "1"},
                          HTTP_AUTHORIZATION=header)
    assert response.status_code == 400
    # 条件を満たさない全項目を通知する（通知の順序は要件で定めていない）
    assert {d["field"] for d in response.json()["error"]["details"]} == {"supplier_code", "low_stock_only"}


# trace: FR-010, FR-011, FR-012, ADDR-001
def test_public_catalog_ignores_invalid_authorization(client):
    # 認証不要の API は Authorization ヘッダーを解釈しない
    assert client.get("/api/categories", HTTP_AUTHORIZATION="Bearer broken").status_code == 200
    assert client.get("/api/products", HTTP_AUTHORIZATION="Bearer broken").status_code == 200
