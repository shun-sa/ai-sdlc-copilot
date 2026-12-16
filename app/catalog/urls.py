# trace: ADDR-008
"""商品カタログの API ルーティング（/api/categories、/api/products、/api/admin/skus）。

パスの ID は文字列として受け、整数として解釈できない値も対象なしとする（CMN-18）。
"""
from django.urls import path

from catalog import api

urlpatterns = [
    path("categories", api.CategoryListView.as_view(), name="api-categories"),
    path("products", api.ProductListView.as_view(), name="api-products"),
    path("products/<str:product_id>", api.ProductDetailView.as_view(), name="api-product-detail"),
    path("admin/skus", api.AdminSkuListView.as_view(), name="api-admin-skus"),
]
