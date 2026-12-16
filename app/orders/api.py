# trace: ADDR-008, ADDR-001, ADDR-009
"""注文・支払の Web API（FR-030〜FR-034、FR-041〜FR-045。ADDR-008）。

購入者向け注文詳細表現（buyer_order_payload）と管理者向け注文詳細表現（admin_order_payload）は、
それぞれこのモジュールの1つの関数で定義し、各エンドポイントで再利用する（ADDR-007）。
購入者向けには決済記録・実行者の利用者ID・購入者情報を含めない（MSG-04）。
"""
from rest_framework import status
from rest_framework.response import Response

from accounts.choices import Role
from common import values
from common.api import ApiView, json_body
from common.paging import page_payload
from orders import services


# trace: ADDR-008
def _items_payload(bundle):
    return [
        {
            "sku_id": item.sku_id,
            "sku": item.sku_code,
            "product_name": item.product_name,
            "spec_name": item.spec_name,
            "unit_price": item.unit_price,
            "quantity": item.quantity,
            "line_amount": item.line_amount,
        }
        for item in bundle.items
    ]


# trace: ADDR-008
def _coupon_payload(order):
    if order.coupon_code is None:
        return None
    return {"code": order.coupon_code, "discount_type": order.discount_type, "discount_value": order.discount_value}


# trace: ADDR-008
def _address_payload(address):
    return {
        "recipient_name": address.recipient_name,
        "postal_code": address.postal_code,
        "prefecture": address.prefecture,
        "address1": address.address1,
        "address2": address.address2,
        "phone_number": address.phone_number,
    }


# trace: ADDR-008, ADDR-009
def buyer_order_payload(bundle):
    """購入者向け注文詳細表現（FR-030・FR-031・FR-033・FR-034 で同じ形）。"""
    order = bundle.order
    return {
        "order_id": order.pk,
        "order_number": order.order_number,
        "status": order.status,
        "ordered_at": values.iso_datetime(order.ordered_at),
        "paid_at": values.iso_datetime(order.paid_at),
        "shipped_at": values.iso_datetime(order.shipped_at),
        "delivered_at": values.iso_datetime(order.delivered_at),
        "cancelled_at": values.iso_datetime(order.cancelled_at),
        "tracking_number": order.tracking_number,
        "items": _items_payload(bundle),
        "coupon": _coupon_payload(order),
        "subtotal": order.subtotal,
        "discount_amount": order.discount_amount,
        "discounted_subtotal": order.discounted_subtotal,
        "shipping_fee": order.shipping_fee,
        "tax_amount": order.tax_amount,
        "total_amount": order.total_amount,
        "shipping_address": _address_payload(bundle.address),
        "status_history": [
            {
                "from_status": entry.from_status,
                "to_status": entry.to_status,
                "changed_at": values.iso_datetime(entry.changed_at),
                "actor_role": entry.actor_role,
            }
            for entry in bundle.history
        ],
        "can_pay": bundle.can_pay,
        "can_cancel": bundle.can_cancel,
    }


# trace: ADDR-008, ADDR-009
def admin_order_payload(bundle):
    """管理者向け注文詳細表現（FR-042〜FR-045 で同じ形）。購入者向けの項目は同じ名前・型。"""
    payload = buyer_order_payload(bundle)
    for entry, item in zip(bundle.history, payload["status_history"], strict=True):
        item["actor_user_id"] = entry.actor_user_id
    buyer = bundle.order.user
    payload["buyer"] = {"user_id": buyer.pk, "email": buyer.email, "name": buyer.name}
    payload["payments"] = [
        {
            "result": record.result,
            "amount": record.amount,
            "transaction_reference": record.transaction_reference,
            "processed_at": values.iso_datetime(record.processed_at),
        }
        for record in bundle.payments
    ]
    payload["can_ship"] = bundle.can_ship
    payload["can_deliver"] = bundle.can_deliver
    return payload


# trace: ADDR-008
def buyer_order_summary(order):
    return {
        "order_id": order.pk,
        "order_number": order.order_number,
        "ordered_at": values.iso_datetime(order.ordered_at),
        "status": order.status,
        "total_amount": order.total_amount,
        "total_quantity": order.total_quantity or 0,
    }


# trace: ADDR-008
def admin_order_summary(order):
    return {
        "order_id": order.pk,
        "order_number": order.order_number,
        "ordered_at": values.iso_datetime(order.ordered_at),
        "buyer_email": order.user.email,
        "buyer_name": order.user.name,
        "status": order.status,
        "total_amount": order.total_amount,
        "total_quantity": order.total_quantity or 0,
    }


# trace: ADDR-008, ADDR-001
class OrderCollectionView(ApiView):
    """POST /api/orders（FR-030、201）、GET /api/orders（FR-032）。"""

    action_name = "orders"
    action_names = {"post": "orders.place", "get": "orders.list"}

    def post(self, request):
        user = self.require_user(request, Role.BUYER)
        body = json_body(request)
        bundle = services.place_order(user.pk, body)
        return Response(buyer_order_payload(bundle), status=status.HTTP_201_CREATED)

    def get(self, request):
        user = self.require_user(request, Role.BUYER)
        page = services.list_my_orders(user.pk, page=request.query_params.get("page"))
        return Response(page_payload(page, [buyer_order_summary(order) for order in page.results]))


# trace: ADDR-008, ADDR-001
class OrderDetailView(ApiView):
    """GET /api/orders/{order_id}（FR-033）。"""

    action_name = "orders.detail"

    def get(self, request, order_id):
        user = self.require_user(request, Role.BUYER)
        return Response(buyer_order_payload(services.get_my_order(user.pk, order_id)))


# trace: ADDR-008, ADDR-001
class OrderPaymentView(ApiView):
    """POST /api/orders/{order_id}/payment（FR-031）。本文自体も省略可（省略時 approve）。"""

    action_name = "orders.pay"

    def post(self, request, order_id):
        user = self.require_user(request, Role.BUYER)
        body = json_body(request)
        bundle = services.pay(user.pk, order_id, mock_instruction=body.get("mock_instruction"))
        return Response(buyer_order_payload(bundle))


# trace: ADDR-008, ADDR-001
class OrderCancelView(ApiView):
    """POST /api/orders/{order_id}/cancel（FR-034）。"""

    action_name = "orders.cancel"

    def post(self, request, order_id):
        user = self.require_user(request, Role.BUYER)
        return Response(buyer_order_payload(services.cancel_my_order(user.pk, order_id)))


# trace: ADDR-008, ADDR-001
class AdminOrderListView(ApiView):
    """GET /api/admin/orders（FR-041）。status はクエリの繰返しで複数指定できる。"""

    action_name = "admin.orders.list"

    def get(self, request):
        user = self.require_user(request, Role.ADMIN)
        params = request.query_params
        page = services.admin_list_orders(
            user.pk,
            order_number=params.get("order_number"),
            statuses=params.getlist("status"),
            ordered_from=params.get("ordered_from"),
            ordered_to=params.get("ordered_to"),
            email=params.get("email"),
            page=params.get("page"),
        )
        return Response(page_payload(page, [admin_order_summary(order) for order in page.results]))


# trace: ADDR-008, ADDR-001
class AdminOrderDetailView(ApiView):
    """GET /api/admin/orders/{order_id}（FR-042）。"""

    action_name = "admin.orders.detail"

    def get(self, request, order_id):
        user = self.require_user(request, Role.ADMIN)
        return Response(admin_order_payload(services.admin_get_order(user.pk, order_id)))


# trace: ADDR-008, ADDR-001
class AdminOrderShipView(ApiView):
    """POST /api/admin/orders/{order_id}/ship（FR-043）。"""

    action_name = "admin.orders.ship"

    def post(self, request, order_id):
        user = self.require_user(request, Role.ADMIN)
        body = json_body(request)
        bundle = services.ship(user.pk, order_id, tracking_number=body.get("tracking_number"))
        return Response(admin_order_payload(bundle))


# trace: ADDR-008, ADDR-001
class AdminOrderDeliverView(ApiView):
    """POST /api/admin/orders/{order_id}/deliver（FR-044）。"""

    action_name = "admin.orders.deliver"

    def post(self, request, order_id):
        user = self.require_user(request, Role.ADMIN)
        return Response(admin_order_payload(services.deliver(user.pk, order_id)))


# trace: ADDR-008, ADDR-001
class AdminOrderCancelView(ApiView):
    """POST /api/admin/orders/{order_id}/cancel（FR-045）。"""

    action_name = "admin.orders.cancel"

    def post(self, request, order_id):
        user = self.require_user(request, Role.ADMIN)
        return Response(admin_order_payload(services.admin_cancel(user.pk, order_id)))
