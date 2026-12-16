# trace: ADDR-008, ADDR-011, ADDR-012, ENT-003, ENT-004, ENT-006
"""商品カタログの業務サービス（FR-010 商品分類一覧、FR-011 商品一覧検索、FR-012 商品詳細、FR-040 在庫単位一覧）。

照会も1つの応答を作る全問合せを共有勧告ロックを取得した1つのトランザクションで行う（ADDR-011）。
名称・コードの並べ替えは Unicode コードポイント順（CMN-36。照合順序 "C"）、同値は登録順（識別子の昇順。ADDR-012）。
検索条件は値として問合せに渡し、SQL 文字列へ連結しない（VUL-04）。
"""
from dataclasses import dataclass

from django.db import transaction
from django.db.models import Exists, F, Min, OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Collate

from accounts.services import current_user
from catalog.models import Category, Product, ProductCategory, Sku, Supplier
from common import values
from common.errors import FieldErrors, NotFoundError
from common.locking import acquire_shared
from common.paging import paginate, parse_page

PRODUCT_PAGE_SIZE = 20
SKU_PAGE_SIZE = 50
KEYWORD_MAX_LENGTH = 50
SKU_FILTER_MAX_LENGTH = 32
PRODUCT_NAME_FILTER_MAX_LENGTH = 100
LOW_STOCK_THRESHOLD = 5
# 在庫ありとする在庫数量の下限（在庫数量1以上で在庫あり）
IN_STOCK_MIN_QUANTITY = 1

SORT_NEWEST = "newest"
SORT_PRICE_ASC = "price_asc"
SORT_PRICE_DESC = "price_desc"
SORT_NAME = "name"
SORT_CHOICES = (SORT_NEWEST, SORT_PRICE_ASC, SORT_PRICE_DESC, SORT_NAME)
INVALID_SORT = "\x00invalid"

CODE_POINT_COLLATION = "C"


# trace: ENT-003, ADDR-012
@dataclass(frozen=True)
class CategoryNode:
    category_id: int
    code: str
    name: str
    parent_category_id: int | None
    level: int
    display_order: int


# trace: ENT-003, ADDR-012
def _ordered_categories():
    """全商品分類を深さ優先順に並べる（同じ親の中は 表示順→分類名（コードポイント順）→登録順）。"""
    rows = list(Category.objects.all().values("id", "code", "name", "parent_id", "depth", "display_order"))
    children = {}
    for row in rows:
        children.setdefault(row["parent_id"], []).append(row)
    for siblings in children.values():
        siblings.sort(key=lambda row: (row["display_order"], row["name"], row["id"]))
    ordered = []
    stack = list(reversed(children.get(None, [])))
    seen = set()
    while stack:
        row = stack.pop()
        if row["id"] in seen:
            continue
        seen.add(row["id"])
        ordered.append(CategoryNode(row["id"], row["code"], row["name"], row["parent_id"], row["depth"],
                                    row["display_order"]))
        stack.extend(reversed(children.get(row["id"], [])))
    return ordered


# trace: ENT-003, ADDR-011
def list_categories():
    """FR-010。全件を配列で返す（0件は空配列）。"""
    with transaction.atomic():
        acquire_shared()
        return _ordered_categories()


# trace: ENT-003
def _descendant_ids(nodes, category_id):
    children = {}
    for node in nodes:
        children.setdefault(node.parent_category_id, []).append(node.category_id)
    result = {category_id}
    stack = [category_id]
    while stack:
        for child in children.get(stack.pop(), []):
            if child not in result:
                result.add(child)
                stack.append(child)
    return result


# trace: ENT-004, ENT-006
def _public_products():
    """公開状態が公開で、在庫単位を1件以上持つ商品（在庫数量0の商品を含む。REF-07）。"""
    any_sku = Sku.objects.filter(product=OuterRef("pk"))
    in_stock = Sku.objects.filter(product=OuterRef("pk"), stock_quantity__gte=IN_STOCK_MIN_QUANTITY)
    min_price = (
        Sku.objects.filter(product=OuterRef("pk")).order_by().values("product").annotate(value=Min("price"))
        .values("value")
    )
    return (
        Product.objects.filter(is_published=True)
        .filter(Exists(any_sku))
        .annotate(min_price=Subquery(min_price), in_stock=Exists(in_stock))
    )


# trace: ENT-004, ENT-006
def _with_categories(queryset):
    return queryset.prefetch_related(
        Prefetch("category_links", queryset=ProductCategory.objects.select_related("category").order_by("category_id"))
    )


# trace: ADDR-008, ENT-004, ADDR-011
def search_products(*, category_id=None, keyword=None, sort=None, page=None):
    """FR-011 商品一覧検索（1ページ20件）。"""
    errors = FieldErrors()
    category_value = values.query_int(category_id) if not isinstance(category_id, int) else category_id
    keyword_value = values.text(keyword)
    sort_value = values.text(sort)
    if values.is_invalid(category_value):
        errors.add("category_id", "登録済みの商品分類を指定してください。")
        category_value = None
    if values.is_invalid(keyword_value):
        errors.add("keyword", values.invalid_reason(keyword_value, "文字列で指定してください。"))
        keyword_value = ""
    keyword_value = keyword_value or ""
    if len(keyword_value) > KEYWORD_MAX_LENGTH:
        errors.add("keyword", "キーワードは50文字以内で指定してください。")
    if values.is_invalid(sort_value):
        sort_value = INVALID_SORT
    sort_value = sort_value or SORT_NEWEST
    if sort_value not in SORT_CHOICES:
        errors.add("sort", "並び順は newest・price_asc・price_desc・name のいずれかを指定してください。")
    page_value = parse_page(page, errors)

    with transaction.atomic():
        acquire_shared()
        nodes = _ordered_categories()
        if category_value is not None and not errors.has("category_id"):
            if category_value not in {node.category_id for node in nodes}:
                errors.add("category_id", "登録済みの商品分類を指定してください。")
        errors.raise_if_any()

        queryset = _public_products()
        if category_value is not None:
            queryset = queryset.filter(
                Exists(ProductCategory.objects.filter(product=OuterRef("pk"),
                                                      category_id__in=_descendant_ids(nodes, category_value)))
            )
        if keyword_value:
            queryset = queryset.filter(Q(name__icontains=keyword_value) | Q(description__icontains=keyword_value))
        if sort_value == SORT_NEWEST:
            queryset = queryset.order_by("-registered_at", "-id")
        elif sort_value == SORT_PRICE_ASC:
            queryset = queryset.order_by("min_price", "id")
        elif sort_value == SORT_PRICE_DESC:
            queryset = queryset.order_by("-min_price", "id")
        else:
            queryset = queryset.order_by(Collate(F("name"), CODE_POINT_COLLATION), "id")
        return paginate(_with_categories(queryset), page_value, PRODUCT_PAGE_SIZE)


# trace: ADDR-008, ENT-004, ENT-006, ADDR-011
def get_product(product_id):
    """FR-012。存在しない・非公開・在庫単位なしは区別せず対象なし（E-012-01）。"""
    identifier = values.identifier(product_id)
    with transaction.atomic():
        acquire_shared()
        if identifier is None:
            raise NotFoundError()
        product = (
            _with_categories(Product.objects.filter(pk=identifier, is_published=True))
            .prefetch_related(Prefetch("skus", queryset=Sku.objects.order_by(Collate(F("sku"), CODE_POINT_COLLATION))))
            .first()
        )
        if product is None or not product.skus.all():
            raise NotFoundError()
        return product


# trace: ADDR-008, ENT-006, ADDR-011
def list_skus_for_admin(*, user_id, sku=None, product_name=None, supplier_code=None, low_stock_only=None, page=None):
    """FR-040 在庫単位一覧照会（管理者。非公開商品を含む全在庫単位、SKU 昇順、1ページ50件）。

    仕入先は業務キーの仕入先コードで受け、ORM の完全一致で照会する（ADDR-008、SR-ADDR-WP-10）。
    """
    errors = FieldErrors()
    sku_value = values.text(sku)
    name_value = values.text(product_name)
    supplier_value = values.text(supplier_code)
    low_value = values.text(low_stock_only)
    if values.is_invalid(sku_value):
        errors.add("sku", values.invalid_reason(sku_value, "文字列で指定してください。"))
        sku_value = ""
    sku_value = sku_value or ""
    if len(sku_value) > SKU_FILTER_MAX_LENGTH:
        errors.add("sku", "SKU は32文字以内で指定してください。")
    if values.is_invalid(name_value):
        errors.add("product_name", values.invalid_reason(name_value, "文字列で指定してください。"))
        name_value = ""
    name_value = name_value or ""
    if len(name_value) > PRODUCT_NAME_FILTER_MAX_LENGTH:
        errors.add("product_name", "商品名は100文字以内で指定してください。")
    if values.is_invalid(supplier_value):
        errors.add("supplier_code", "登録済みの仕入先を指定してください。")
        supplier_value = ""
    supplier_value = supplier_value or ""
    if values.is_invalid(low_value) or (low_value or "") not in ("", "true", "false"):
        errors.add("low_stock_only", "低在庫のみは true または false で指定してください。")
        low_value = ""
    low_only = low_value == "true"
    page_value = parse_page(page, errors)

    with transaction.atomic():
        acquire_shared()
        current_user(user_id)
        supplier = None
        if supplier_value and not errors.has("supplier_code"):
            supplier = Supplier.objects.filter(code=supplier_value).first()
            if supplier is None:
                errors.add("supplier_code", "登録済みの仕入先を指定してください。")
        errors.raise_if_any()

        queryset = Sku.objects.select_related("product", "supplier")
        if sku_value:
            queryset = queryset.filter(sku__istartswith=sku_value)
        if name_value:
            queryset = queryset.filter(product__name__icontains=name_value)
        if supplier is not None:
            queryset = queryset.filter(supplier=supplier)
        if low_only:
            queryset = queryset.filter(stock_quantity__lte=LOW_STOCK_THRESHOLD)
        queryset = queryset.order_by(Collate(F("sku"), CODE_POINT_COLLATION))
        return paginate(queryset, page_value, SKU_PAGE_SIZE)


# trace: ENT-006
def is_low_stock(stock_quantity):
    """低在庫（在庫数量5以下）。画面・API で同じ判定を使う（CMN-34）。"""
    return stock_quantity <= LOW_STOCK_THRESHOLD


# trace: ENT-006
def is_in_stock(stock_quantity):
    """在庫あり（在庫数量1以上）。画面・API で同じ判定を使う（CMN-34）。"""
    return stock_quantity >= IN_STOCK_MIN_QUANTITY


# trace: ADDR-011
def list_suppliers():
    """画面（SCR-101）の仕入先の選択肢（仕入先コード昇順）。"""
    with transaction.atomic():
        acquire_shared()
        return list(Supplier.objects.order_by(Collate(F("code"), CODE_POINT_COLLATION)))
