# trace: ADDR-008
"""注文・支払・管理者の注文管理の API ルーティング（/api/orders...、/api/admin/orders...）。"""
from django.urls import path

from orders import api

urlpatterns = [
    path("orders", api.OrderCollectionView.as_view(), name="api-orders"),
    path("orders/<str:order_id>", api.OrderDetailView.as_view(), name="api-order-detail"),
    path("orders/<str:order_id>/payment", api.OrderPaymentView.as_view(), name="api-order-payment"),
    path("orders/<str:order_id>/cancel", api.OrderCancelView.as_view(), name="api-order-cancel"),
    path("admin/orders", api.AdminOrderListView.as_view(), name="api-admin-orders"),
    path("admin/orders/<str:order_id>", api.AdminOrderDetailView.as_view(), name="api-admin-order-detail"),
    path("admin/orders/<str:order_id>/ship", api.AdminOrderShipView.as_view(), name="api-admin-order-ship"),
    path("admin/orders/<str:order_id>/deliver", api.AdminOrderDeliverView.as_view(), name="api-admin-order-deliver"),
    path("admin/orders/<str:order_id>/cancel", api.AdminOrderCancelView.as_view(), name="api-admin-order-cancel"),
]
