# trace: ENT-008, ENT-009, ADDR-003, ADDR-012
"""カート（ENT-008）・カート明細（ENT-009）。

利用中カートは購入者1名につき最大1件（条件付き一意 PHY-HO-004、ADDR-003）。
カートへ追加した順は（追加日時、識別子）の昇順で判定する（ADDR-012）。
"""
from django.conf import settings
from django.db import models

from cart.choices import CartStatus


# trace: ENT-008, ADDR-003
class Cart(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="carts")
    coupon = models.ForeignKey("catalog.Coupon", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    status = models.CharField("カート状態", max_length=16, choices=CartStatus.choices, default=CartStatus.ACTIVE)
    created_at = models.DateTimeField("作成日時")
    updated_at = models.DateTimeField("更新日時")
    ordered_at = models.DateTimeField("注文済日時", null=True, blank=True)

    class Meta:
        db_table = "cart_cart"
        verbose_name = "カート"
        constraints = [
            models.UniqueConstraint(fields=["user"], condition=models.Q(status=CartStatus.ACTIVE),
                                    name="cart_cart_one_active_per_user"),
            models.CheckConstraint(condition=models.Q(status__in=CartStatus.values), name="cart_cart_status_valid"),
            models.CheckConstraint(
                condition=(
                    models.Q(status=CartStatus.ACTIVE, ordered_at__isnull=True)
                    | models.Q(status=CartStatus.ORDERED, ordered_at__isnull=False)
                ),
                name="cart_cart_ordered_at_consistent",
            ),
        ]


# trace: ENT-009, ADDR-012
class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    sku = models.ForeignKey("catalog.Sku", on_delete=models.PROTECT, related_name="+")
    quantity = models.PositiveSmallIntegerField("数量")
    added_at = models.DateTimeField("追加日時")

    class Meta:
        db_table = "cart_cart_item"
        verbose_name = "カート明細"
        constraints = [
            models.UniqueConstraint(fields=["cart", "sku"], name="cart_cart_item_sku_uniq"),
            models.CheckConstraint(condition=models.Q(quantity__gte=1, quantity__lte=10),
                                   name="cart_cart_item_quantity_range"),
        ]
