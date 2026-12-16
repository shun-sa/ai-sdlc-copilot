# trace: FR-010, FR-011, FR-012, FR-040, NFR-SC-04, ADDR-008, ADDR-011, ADDR-012
"""商品カタログの業務サービス（catalog.services）の単体テスト（一時DBコンテナで ORM・照合順序を確認）。

期待値の根拠：FR-010（深さ優先・表示順→分類名→登録順）、FR-011（公開かつ在庫単位ありの商品、分類配下の絞込み、
キーワードの大文字・小文字を区別しない部分一致、並び順と同値時の順、1ページ20件、E-011-01）、
FR-012（E-012-01：存在しない・非公開・在庫単位なしを区別しない、SKU 昇順）、FR-040（全在庫単位・前方一致・部分一致・
完全一致・低在庫5以下・SKU 昇順・1ページ50件・E-040-03）、NFR-SC-04（入力値を値として扱い SQL として解釈しない）。
"""
from datetime import timedelta

import pytest

from catalog import services
from common.errors import AuthenticationRequired, NotFoundError, ValidationFailed
from common.tests.unit._helpers import (
    BASE_TIME,
    make_admin,
    make_category,
    make_product,
    make_sku,
    make_supplier,
)

pytestmark = pytest.mark.django_db


# trace: FR-011, ADDR-008
def _fields(error):
    return [item["field"] for item in error.details]


# trace: FR-010, ADDR-012
def test_categories_are_depth_first_by_display_order_name_and_registration():
    top_b = make_category("top-b", "B", display_order=1)
    top_a = make_category("top-a", "A", display_order=1)
    first = make_category("first", "Z", display_order=0)
    child2 = make_category("child2", "子", parent=top_a, display_order=0)
    child1 = make_category("child1", "子A", parent=top_a, display_order=0)
    grandchild = make_category("grand", "孫", parent=child2)
    same_name = make_category("same", "B2", display_order=1)
    nodes = services.list_categories()
    # 最上位：表示順0の Z → 表示順1の A,B,B2（分類名のコードポイント順）。A の配下は 子 → 孫 → 子A
    assert [node.code for node in nodes] == ["first", "top-a", "child2", "grand", "child1", "top-b", "same"]
    by_code = {node.code: node for node in nodes}
    assert by_code["grand"].level == 3
    assert by_code["grand"].parent_category_id == child2.pk
    assert by_code["first"].parent_category_id is None
    assert {top_b.pk, first.pk, child1.pk, grandchild.pk, same_name.pk} <= {node.category_id for node in nodes}


# trace: FR-010
def test_categories_empty_list():
    assert services.list_categories() == []


# trace: FR-011, ADDR-012
def test_search_targets_published_products_with_skus_including_out_of_stock():
    visible = make_product("見える")
    make_sku(visible, stock=0)
    hidden = make_product("非公開", published=False)
    make_sku(hidden)
    make_product("在庫単位なし")
    page = services.search_products()
    assert [product.name for product in page.results] == ["見える"]
    assert page.results[0].in_stock is False
    assert page.page_size == 20


# trace: FR-011, ADDR-012
def test_min_price_and_in_stock_are_derived_from_all_skus():
    product = make_product()
    make_sku(product, price=1200, stock=0)
    make_sku(product, price=800, stock=0)
    make_sku(product, price=1500, stock=1)
    item = services.search_products().results[0]
    assert item.min_price == 800
    assert item.in_stock is True


# trace: FR-011
def test_category_filter_includes_descendants():
    parent = make_category()
    child = make_category(parent=parent)
    grandchild = make_category(parent=child)
    other = make_category()
    in_parent = make_product("親", categories=[parent])
    in_grandchild = make_product("孫", categories=[grandchild])
    in_other = make_product("他", categories=[other])
    for product in (in_parent, in_grandchild, in_other):
        make_sku(product)
    names = {item.name for item in services.search_products(category_id=str(parent.pk)).results}
    assert names == {"親", "孫"}
    assert {item.name for item in services.search_products(category_id=child.pk).results} == {"孫"}


# trace: FR-011, NFR-SC-04
def test_keyword_matches_name_or_description_case_insensitively():
    by_name = make_product("Blue Mug")
    by_description = make_product("皿", description="BLUE glaze")
    neither = make_product("Red Cup")
    for product in (by_name, by_description, neither):
        make_sku(product)
    names = {item.name for item in services.search_products(keyword="  blue ").results}
    assert names == {"Blue Mug", "皿"}


# trace: FR-011, NFR-SC-04
@pytest.mark.parametrize("keyword", ["' OR '1'='1", "%", "_", "\\", "; DROP TABLE catalog_product; --"])
def test_keyword_is_treated_as_literal_value(keyword):
    make_sku(make_product("普通の商品"))
    page = services.search_products(keyword=keyword)
    assert page.total_count == 0


# trace: FR-011, ADDR-012
def test_sort_orders_and_ties():
    early = make_product("b-name", registered_at=BASE_TIME)
    late = make_product("a-name", registered_at=BASE_TIME + timedelta(days=1))
    tie = make_product("c-name", registered_at=BASE_TIME + timedelta(days=1))
    make_sku(early, price=500)
    make_sku(late, price=500)
    make_sku(tie, price=900)
    # 新着順：登録日時の新しい順、同値は後に登録された商品から
    assert [p.name for p in services.search_products().results] == ["c-name", "a-name", "b-name"]
    assert [p.name for p in services.search_products(sort="newest").results] == ["c-name", "a-name", "b-name"]
    # 価格の安い順・高い順：同値は先に登録された商品から
    assert [p.name for p in services.search_products(sort="price_asc").results] == ["b-name", "a-name", "c-name"]
    assert [p.name for p in services.search_products(sort="price_desc").results] == ["c-name", "b-name", "a-name"]
    assert [p.name for p in services.search_products(sort="name").results] == ["a-name", "b-name", "c-name"]


# trace: FR-011, ADDR-012
def test_name_sort_uses_code_point_order():
    for name in ("あ", "B", "a", "ア"):
        make_sku(make_product(name))
    assert [p.name for p in services.search_products(sort="name").results] == ["B", "a", "あ", "ア"]


# trace: FR-011
def test_search_paging_twenty_per_page():
    for index in range(21):
        make_sku(make_product(f"P{index:02d}", registered_at=BASE_TIME + timedelta(minutes=index)))
    first = services.search_products(page="1")
    second = services.search_products(page="2")
    beyond = services.search_products(page="3")
    assert len(first.results) == 20 and first.total_count == 21 and first.total_pages == 2
    assert [p.name for p in second.results] == ["P00"]
    assert beyond.results == [] and beyond.total_pages == 2


# trace: FR-011, ADDR-008
@pytest.mark.parametrize(("keyword", "accepted"), [("あ" * 50, True), ("あ" * 51, False)])
def test_keyword_length_boundary(keyword, accepted):
    if accepted:
        assert services.search_products(keyword=keyword).total_count == 0
    else:
        with pytest.raises(ValidationFailed) as error:
            services.search_products(keyword=keyword)
        assert _fields(error.value) == ["keyword"]


# trace: FR-011, ADDR-008
def test_all_invalid_conditions_are_reported_together():
    with pytest.raises(ValidationFailed) as error:
        services.search_products(category_id="abc", keyword="x" * 51, sort="cheap", page="0")
    assert set(_fields(error.value)) == {"category_id", "keyword", "sort", "page"}


# trace: FR-011, ADDR-008
def test_unregistered_category_is_validation_error():
    with pytest.raises(ValidationFailed) as error:
        services.search_products(category_id="999999")
    assert _fields(error.value) == ["category_id"]


# trace: FR-011, ADDR-008
def test_non_string_keyword_and_sort_are_validation_errors():
    with pytest.raises(ValidationFailed) as error:
        services.search_products(keyword=1, sort=2)
    assert set(_fields(error.value)) == {"keyword", "sort"}


# trace: FR-012, ADDR-012
def test_get_product_returns_skus_in_sku_order():
    product = make_product(description="説明")
    supplier = make_supplier()
    make_sku(product, sku="SKU-B", supplier=supplier)
    make_sku(product, sku="SKU-A", supplier=supplier)
    make_sku(product, sku="SKU-a", supplier=supplier)
    found = services.get_product(str(product.pk))
    assert [sku.sku for sku in found.skus.all()] == ["SKU-A", "SKU-B", "SKU-a"]


# trace: FR-012, ADDR-008
@pytest.mark.parametrize("kind", ["missing", "unpublished", "no_sku", "uninterpretable"])
def test_get_product_not_found_cases_are_indistinguishable(kind):
    product = make_product(published=kind != "unpublished")
    if kind != "no_sku":
        make_sku(product)
    target = {"missing": "999999", "unpublished": product.pk, "no_sku": product.pk, "uninterpretable": "1x"}[kind]
    with pytest.raises(NotFoundError) as error:
        services.get_product(target)
    assert error.value.code == "NOT_FOUND"


# trace: FR-040, ADDR-008
def test_admin_sku_list_includes_unpublished_and_filters_and_orders():
    admin = make_admin()
    supplier = make_supplier("SUP-X")
    other_supplier = make_supplier("SUP-Y")
    hidden = make_product("Kitchen Cup", published=False)
    shown = make_product("Bath Towel")
    make_sku(hidden, sku="KC-0101-BL", stock=5, supplier=supplier)
    make_sku(hidden, sku="KC-0101-WH", stock=6, supplier=other_supplier)
    make_sku(shown, sku="BT-0001", stock=0, supplier=supplier)
    every = services.list_skus_for_admin(user_id=admin.pk)
    assert [sku.sku for sku in every.results] == ["BT-0001", "KC-0101-BL", "KC-0101-WH"]
    assert every.page_size == 50
    # SKU は前方一致・英字の大文字小文字を区別しない（例：kc-01 は KC-0101-BL に一致）
    assert [s.sku for s in services.list_skus_for_admin(user_id=admin.pk, sku="kc-01").results] == [
        "KC-0101-BL", "KC-0101-WH"]
    assert [s.sku for s in services.list_skus_for_admin(user_id=admin.pk, sku="0101").results] == []
    assert [s.sku for s in services.list_skus_for_admin(user_id=admin.pk, product_name="cup").results] == [
        "KC-0101-BL", "KC-0101-WH"]
    assert [s.sku for s in services.list_skus_for_admin(user_id=admin.pk, supplier_code="SUP-X").results] == [
        "BT-0001", "KC-0101-BL"]
    # 低在庫のみ：在庫数量5以下（0を含む）
    assert [s.sku for s in services.list_skus_for_admin(user_id=admin.pk, low_stock_only="true").results] == [
        "BT-0001", "KC-0101-BL"]
    assert len(services.list_skus_for_admin(user_id=admin.pk, low_stock_only="false").results) == 3
    combined = services.list_skus_for_admin(user_id=admin.pk, sku="KC", supplier_code="SUP-X", low_stock_only="true")
    assert [s.sku for s in combined.results] == ["KC-0101-BL"]


# trace: FR-040, ADDR-008
def test_admin_sku_list_fifty_per_page():
    admin = make_admin()
    product = make_product()
    supplier = make_supplier()
    for index in range(51):
        make_sku(product, sku=f"S-{index:03d}", supplier=supplier)
    assert len(services.list_skus_for_admin(user_id=admin.pk).results) == 50
    second = services.list_skus_for_admin(user_id=admin.pk, page=2)
    assert [s.sku for s in second.results] == ["S-050"] and second.total_pages == 2


# trace: FR-040, ADDR-008
@pytest.mark.parametrize(
    ("kwargs", "field"),
    [
        ({"sku": "S" * 33}, "sku"),
        ({"product_name": "名" * 101}, "product_name"),
        ({"supplier_code": "NOPE"}, "supplier_code"),
        ({"low_stock_only": "yes"}, "low_stock_only"),
        ({"page": "0"}, "page"),
        ({"sku": 1}, "sku"),
        ({"product_name": 1}, "product_name"),
        ({"supplier_code": 1}, "supplier_code"),
    ],
)
def test_admin_sku_list_validation(kwargs, field):
    admin = make_admin()
    with pytest.raises(ValidationFailed) as error:
        services.list_skus_for_admin(user_id=admin.pk, **kwargs)
    assert _fields(error.value) == [field]


# trace: FR-040, ADDR-008
def test_admin_sku_list_length_boundaries_are_inclusive():
    admin = make_admin()
    assert services.list_skus_for_admin(user_id=admin.pk, sku="S" * 32, product_name="名" * 100).total_count == 0


# trace: FR-040, ADDR-011
def test_admin_sku_list_for_deleted_user_is_authentication_error():
    with pytest.raises(AuthenticationRequired):
        services.list_skus_for_admin(user_id=999999)


# trace: FR-040, FR-012
@pytest.mark.parametrize(("stock", "low", "in_stock"), [(0, True, False), (1, True, True), (5, True, True),
                                                         (6, False, True)])
def test_low_stock_and_in_stock_thresholds(stock, low, in_stock):
    assert services.is_low_stock(stock) is low
    assert services.is_in_stock(stock) is in_stock


# trace: FR-040
def test_suppliers_ordered_by_code():
    make_supplier("SUP-B")
    make_supplier("SUP-A")
    assert [s.code for s in services.list_suppliers()] == ["SUP-A", "SUP-B"]
