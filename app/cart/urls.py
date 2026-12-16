# trace: ADDR-008
"""カートの API ルーティング（/api/cart...）。"""
from django.urls import path

from cart import api

urlpatterns = [
    path("cart", api.CartView.as_view(), name="api-cart"),
    path("cart/items", api.CartItemCollectionView.as_view(), name="api-cart-items"),
    path("cart/items/<str:cart_item_id>", api.CartItemView.as_view(), name="api-cart-item"),
    path("cart/coupon", api.CartCouponView.as_view(), name="api-cart-coupon"),
]
