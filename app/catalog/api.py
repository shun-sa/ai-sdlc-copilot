# trace: ADDR-008, ADDR-001
"""商品カタログの Web API（FR-010・FR-011・FR-012 は認証不要、FR-040 は管理者。ADDR-008）。

来訪者・購入者向けの表現に仕入先・公開状態・登録日時を含めない（REF-07、NFR-SC-24）。
"""
from rest_framework.response import Response

from accounts.choices import Role
from catalog import services
from common.api import ApiView
from common.paging import page_payload
from pricing.services import price_including_tax


# trace: ADDR-008
def category_payload(node):
    return {
        "category_id": node.category_id,
        "code": node.code,
        "name": node.name,
        "parent_category_id": node.parent_category_id,
        "level": node.level,
        "display_order": node.display_order,
    }


# trace: ADDR-008
def product_categories_payload(product):
    return [{"category_id": link.category_id, "name": link.category.name} for link in product.category_links.all()]


# trace: ADDR-008
def product_summary_payload(product):
    return {
        "product_id": product.pk,
        "code": product.code,
        "name": product.name,
        "min_price": product.min_price,
        "min_price_incl_tax": price_including_tax(product.min_price),
        "in_stock": bool(product.in_stock),
        "categories": product_categories_payload(product),
    }


# trace: ADDR-008
def product_detail_payload(product):
    return {
        "product_id": product.pk,
        "code": product.code,
        "name": product.name,
        "description": product.description or "",
        "categories": product_categories_payload(product),
        "skus": [
            {
                "sku_id": sku.pk,
                "sku": sku.sku,
                "spec_name": sku.spec_name,
                "price": sku.price,
                "price_incl_tax": price_including_tax(sku.price),
                "stock_quantity": sku.stock_quantity,
                "in_stock": services.is_in_stock(sku.stock_quantity),
            }
            for sku in product.skus.all()
        ],
    }


# trace: ADDR-008
def admin_sku_payload(sku):
    return {
        "sku_id": sku.pk,
        "sku": sku.sku,
        "product_id": sku.product_id,
        "product_code": sku.product.code,
        "product_name": sku.product.name,
        "spec_name": sku.spec_name,
        "product_is_published": sku.product.is_published,
        "supplier_name": sku.supplier.name,
        "price": sku.price,
        "stock_quantity": sku.stock_quantity,
        "is_low_stock": services.is_low_stock(sku.stock_quantity),
    }


# trace: ADDR-008, ADDR-001
class CategoryListView(ApiView):
    """GET /api/categories（FR-010。ページング形式でない配列）。"""

    authentication_classes = []
    action_name = "catalog.categories"

    def get(self, request):
        return Response([category_payload(node) for node in services.list_categories()])


# trace: ADDR-008, ADDR-001
class ProductListView(ApiView):
    """GET /api/products（FR-011）。"""

    authentication_classes = []
    action_name = "catalog.products"

    def get(self, request):
        params = request.query_params
        page = services.search_products(
            category_id=params.get("category_id"),
            keyword=params.get("keyword"),
            sort=params.get("sort"),
            page=params.get("page"),
        )
        return Response(page_payload(page, [product_summary_payload(item) for item in page.results]))


# trace: ADDR-008, ADDR-001
class ProductDetailView(ApiView):
    """GET /api/products/{product_id}（FR-012）。"""

    authentication_classes = []
    action_name = "catalog.product_detail"

    def get(self, request, product_id):
        return Response(product_detail_payload(services.get_product(product_id)))


# trace: ADDR-008, ADDR-001
class AdminSkuListView(ApiView):
    """GET /api/admin/skus（FR-040、管理者。1ページ50件）。"""

    action_name = "admin.skus"

    def get(self, request):
        user = self.require_user(request, Role.ADMIN)
        params = request.query_params
        page = services.list_skus_for_admin(
            user_id=user.pk,
            sku=params.get("sku"),
            product_name=params.get("product_name"),
            supplier_code=params.get("supplier_code"),
            low_stock_only=params.get("low_stock_only"),
            page=params.get("page"),
        )
        return Response(page_payload(page, [admin_sku_payload(item) for item in page.results]))
