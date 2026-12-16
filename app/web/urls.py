# trace: ADDR-007, ADDR-008
"""画面の URL 定義（URL パスは小文字・ハイフン区切り）。/api と重ならない。"""
from django.urls import path

from web import views_account, views_admin, views_cart, views_catalog, views_orders

app_name = "web"

urlpatterns = [
    path("", views_catalog.product_list, name="product-list"),
    path("products/<str:product_id>", views_catalog.product_detail, name="product-detail"),
    path("products/<str:product_id>/cart", views_catalog.product_add_to_cart, name="product-add-to-cart"),
    path("register", views_account.register, name="register"),
    path("login", views_account.login, name="login"),
    path("logout", views_account.logout, name="logout"),
    path("cart", views_cart.cart_view, name="cart"),
    path("cart/items/<str:cart_item_id>/quantity", views_cart.cart_change_quantity, name="cart-change-quantity"),
    path("cart/items/<str:cart_item_id>/delete", views_cart.cart_remove_item, name="cart-remove-item"),
    path("cart/coupon", views_cart.cart_apply_coupon, name="cart-apply-coupon"),
    path("cart/coupon/delete", views_cart.cart_remove_coupon, name="cart-remove-coupon"),
    path("checkout", views_cart.checkout, name="checkout"),
    path("orders", views_orders.order_list, name="order-list"),
    path("orders/<str:order_id>", views_orders.order_detail, name="order-detail"),
    path("orders/<str:order_id>/complete", views_orders.order_complete, name="order-complete"),
    path("orders/<str:order_id>/payment", views_orders.order_payment, name="order-payment"),
    path("orders/<str:order_id>/cancel", views_orders.order_cancel, name="order-cancel"),
    path("admin/skus", views_admin.sku_list, name="admin-sku-list"),
    path("admin/orders", views_admin.order_list, name="admin-order-list"),
    path("admin/orders/<str:order_id>", views_admin.order_detail, name="admin-order-detail"),
    path("admin/orders/<str:order_id>/ship", views_admin.order_ship, name="admin-order-ship"),
    path("admin/orders/<str:order_id>/deliver", views_admin.order_deliver, name="admin-order-deliver"),
    path("admin/orders/<str:order_id>/cancel", views_admin.order_cancel, name="admin-order-cancel"),
]
