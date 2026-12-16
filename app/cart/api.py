# trace: ADDR-008, ADDR-001
"""カートの Web API（FR-020〜FR-025。すべて200で、更新後も同じ形のカート表現を返す。ADDR-008）。

カート表現はこのモジュールの cart_payload 1つで定義し、各エンドポイントで再利用する（ADDR-007）。
カートID・カート状態は返さない。管理者は権限エラー（CMN-03）。
"""
from rest_framework.response import Response

from accounts.choices import Role
from cart import services
from common import values
from common.api import ApiView, json_body


# trace: ADDR-008
def cart_payload(snapshot):
    breakdown = snapshot.breakdown
    coupon = None
    if snapshot.coupon is not None:
        coupon = {
            "code": snapshot.coupon.code,
            "name": snapshot.coupon.name,
            "discount_type": snapshot.coupon.discount_type,
            "discount_value": snapshot.coupon.discount_value,
            "min_purchase_amount": snapshot.coupon.min_purchase_amount,
            "valid_from": values.iso_datetime(snapshot.coupon.valid_from),
            "valid_to": values.iso_datetime(snapshot.coupon.valid_to),
            "applicable": snapshot.coupon.applicable,
            "inapplicable_reason": None if snapshot.coupon.applicable else snapshot.coupon.inapplicable_reason,
        }
    return {
        "items": [
            {
                "cart_item_id": line.cart_item_id,
                "sku_id": line.sku_id,
                "sku": line.sku,
                "product_id": line.product_id,
                "product_name": line.product_name,
                "spec_name": line.spec_name,
                "unit_price": line.unit_price,
                "quantity": line.quantity,
                "line_amount": line.line_amount,
                "stock_quantity": line.stock_quantity,
            }
            for line in snapshot.items
        ],
        "total_quantity": breakdown.total_quantity,
        "coupon": coupon,
        "subtotal": breakdown.subtotal,
        "discount_amount": breakdown.discount_amount,
        "discounted_subtotal": breakdown.discounted_subtotal,
        "shipping_fee": breakdown.shipping_fee,
        "tax_amount": breakdown.tax_amount,
        "total_amount": breakdown.total_amount,
    }


# trace: ADDR-008, ADDR-001
class CartView(ApiView):
    """GET /api/cart（FR-020）。"""

    action_name = "cart.view"

    def get(self, request):
        user = self.require_user(request, Role.BUYER)
        return Response(cart_payload(services.view_cart(user.pk)))


# trace: ADDR-008, ADDR-001
class CartItemCollectionView(ApiView):
    """POST /api/cart/items（FR-021）。"""

    action_name = "cart.add_item"

    def post(self, request):
        user = self.require_user(request, Role.BUYER)
        body = json_body(request)
        snapshot = services.add_item(user.pk, sku_id=body.get("sku_id"), quantity=body.get("quantity"))
        return Response(cart_payload(snapshot))


# trace: ADDR-008, ADDR-001
class CartItemView(ApiView):
    """PATCH /api/cart/items/{cart_item_id}（FR-022）、DELETE /api/cart/items/{cart_item_id}（FR-023）。"""

    action_name = "cart.item"
    action_names = {"patch": "cart.change_quantity", "delete": "cart.remove_item"}

    def patch(self, request, cart_item_id):
        user = self.require_user(request, Role.BUYER)
        body = json_body(request)
        return Response(cart_payload(services.change_quantity(user.pk, cart_item_id, quantity=body.get("quantity"))))

    def delete(self, request, cart_item_id):
        user = self.require_user(request, Role.BUYER)
        return Response(cart_payload(services.remove_item(user.pk, cart_item_id)))


# trace: ADDR-008, ADDR-001
class CartCouponView(ApiView):
    """POST /api/cart/coupon（FR-024）、DELETE /api/cart/coupon（FR-025）。"""

    action_name = "cart.coupon"
    action_names = {"post": "cart.apply_coupon", "delete": "cart.remove_coupon"}

    def post(self, request):
        user = self.require_user(request, Role.BUYER)
        body = json_body(request)
        return Response(cart_payload(services.apply_coupon(user.pk, coupon_code=body.get("coupon_code"))))

    def delete(self, request):
        user = self.require_user(request, Role.BUYER)
        return Response(cart_payload(services.remove_coupon(user.pk)))
