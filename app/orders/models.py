# trace: ENT-010, ENT-011, ENT-012, ENT-013, ENT-014, ADDR-003, ADDR-012
"""注文（ENT-010）・注文明細（ENT-011）・配送先（ENT-012）・決済記録（ENT-013）・注文状態履歴（ENT-014）。

金額・クーポン・明細の複写値は注文確定時点の値を保持する（LDM-DEC-003）。
承認の決済記録は1注文につき最大1件（条件付き一意 PHY-HO-005、ADDR-003）。
決済記録・注文状態履歴は追記のみ（NFR-SC-23）。記録順は（日時、識別子）の昇順（ADDR-012）。
"""
from django.conf import settings
from django.db import models

from accounts.choices import Role
from catalog.choices import DiscountType
from orders.choices import OrderStatus
from payments.choices import PaymentResult


# trace: ENT-013, ENT-014
class AppendOnlyRecordError(RuntimeError):
    """追記専用の記録を更新・削除しようとした。"""


# trace: ENT-010, ADDR-012
class Order(models.Model):
    order_number = models.CharField("注文番号", max_length=11, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    status = models.CharField("注文状態", max_length=16, choices=OrderStatus.choices, default=OrderStatus.CREATED)
    coupon = models.ForeignKey("catalog.Coupon", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    coupon_code = models.CharField("クーポンコード", max_length=20, null=True, blank=True)
    discount_type = models.CharField("割引方式", max_length=16, choices=DiscountType.choices, null=True, blank=True)
    discount_value = models.IntegerField("割引値", null=True, blank=True)
    subtotal = models.BigIntegerField("小計")
    discount_amount = models.BigIntegerField("割引額", default=0)
    discounted_subtotal = models.BigIntegerField("割引後小計")
    shipping_fee = models.IntegerField("送料")
    tax_amount = models.BigIntegerField("消費税額")
    total_amount = models.BigIntegerField("合計金額")
    ordered_at = models.DateTimeField("注文日時")
    paid_at = models.DateTimeField("支払日時", null=True, blank=True)
    shipped_at = models.DateTimeField("出荷日時", null=True, blank=True)
    delivered_at = models.DateTimeField("配達完了日時", null=True, blank=True)
    cancelled_at = models.DateTimeField("キャンセル日時", null=True, blank=True)
    tracking_number = models.CharField("配送伝票番号", max_length=30, null=True, blank=True)

    class Meta:
        db_table = "orders_order"
        verbose_name = "注文"
        indexes = [
            models.Index(fields=["user", "ordered_at"], name="orders_order_user_ordered_idx"),
            models.Index(fields=["ordered_at"], name="orders_order_ordered_idx"),
            models.Index(fields=["status"], name="orders_order_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=OrderStatus.values), name="orders_order_status_valid"),
            models.CheckConstraint(
                condition=models.Q(discount_amount__gte=0, discount_amount__lte=models.F("subtotal")),
                name="orders_order_discount_range",
            ),
            models.CheckConstraint(condition=models.Q(shipping_fee__in=[0, 500]), name="orders_order_shipping_fee"),
            models.CheckConstraint(
                condition=(
                    models.Q(coupon__isnull=True, coupon_code__isnull=True, discount_type__isnull=True,
                             discount_value__isnull=True, discount_amount=0)
                    | models.Q(coupon__isnull=False, coupon_code__isnull=False, discount_type__isnull=False,
                               discount_value__isnull=False)
                ),
                name="orders_order_coupon_copy_consistent",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(tracking_number__isnull=True)
                    | models.Q(status__in=[OrderStatus.SHIPPED, OrderStatus.DELIVERED])
                ),
                name="orders_order_tracking_status",
            ),
        ]


# trace: ENT-011, ADDR-012
class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    sku = models.ForeignKey("catalog.Sku", on_delete=models.PROTECT, related_name="+")
    sku_code = models.CharField("SKU", max_length=32)
    product_name = models.CharField("商品名", max_length=100)
    spec_name = models.CharField("規格名", max_length=50)
    unit_price = models.IntegerField("税抜単価")
    quantity = models.PositiveSmallIntegerField("数量")
    line_amount = models.BigIntegerField("明細金額")
    line_no = models.PositiveIntegerField("明細の並び順")

    class Meta:
        db_table = "orders_order_item"
        verbose_name = "注文明細"
        constraints = [
            models.UniqueConstraint(fields=["order", "sku"], name="orders_order_item_sku_uniq"),
            models.UniqueConstraint(fields=["order", "line_no"], name="orders_order_item_line_uniq"),
            models.CheckConstraint(condition=models.Q(quantity__gte=1, quantity__lte=10),
                                   name="orders_order_item_quantity_range"),
            models.CheckConstraint(condition=models.Q(line_amount=models.F("unit_price") * models.F("quantity")),
                                   name="orders_order_item_line_amount"),
        ]


# trace: ENT-012
class ShippingAddress(models.Model):
    order = models.OneToOneField(Order, on_delete=models.CASCADE, primary_key=True, related_name="shipping_address")
    recipient_name = models.CharField("受取人氏名", max_length=50)
    postal_code = models.CharField("郵便番号", max_length=7)
    prefecture = models.CharField("都道府県コード", max_length=2)
    address1 = models.CharField("市区町村・番地", max_length=100)
    address2 = models.CharField("建物名・部屋番号", max_length=100, null=True, blank=True)
    phone_number = models.CharField("電話番号", max_length=11)

    class Meta:
        db_table = "orders_shipping_address"
        verbose_name = "配送先"


# trace: ENT-013, ADDR-003, ADDR-012
class PaymentRecord(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payment_records")
    result = models.CharField("決済結果", max_length=16, choices=PaymentResult.choices)
    amount = models.BigIntegerField("決済金額")
    transaction_reference = models.CharField("取引参照番号", max_length=21, null=True, blank=True)
    processed_at = models.DateTimeField("処理日時")

    class Meta:
        db_table = "orders_payment_record"
        verbose_name = "決済記録"
        constraints = [
            # 承認の決済記録は1注文につき最大1件（PHY-HO-005）
            models.UniqueConstraint(fields=["order"], condition=models.Q(result=PaymentResult.APPROVED),
                                    name="orders_payment_one_approved_per_order"),
            models.CheckConstraint(condition=models.Q(result__in=PaymentResult.values),
                                   name="orders_payment_result_valid"),
            models.CheckConstraint(
                condition=(
                    models.Q(result=PaymentResult.APPROVED, transaction_reference__isnull=False)
                    | (~models.Q(result=PaymentResult.APPROVED) & models.Q(transaction_reference__isnull=True))
                ),
                name="orders_payment_reference_consistent",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise AppendOnlyRecordError("決済記録は更新できません。")
        super().save(*args, **kwargs)


# trace: ENT-014, ADDR-012
class OrderStatusHistory(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="status_history")
    from_status = models.CharField("変更前状態", max_length=16, choices=OrderStatus.choices, null=True, blank=True)
    to_status = models.CharField("変更後状態", max_length=16, choices=OrderStatus.choices)
    changed_at = models.DateTimeField("変更日時")
    actor_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    actor_role = models.CharField("実行者の利用者区分", max_length=16, choices=Role.choices)

    class Meta:
        db_table = "orders_order_status_history"
        verbose_name = "注文状態履歴"
        constraints = [
            models.CheckConstraint(condition=models.Q(to_status__in=OrderStatus.values),
                                   name="orders_history_to_status_valid"),
            models.CheckConstraint(condition=models.Q(actor_role__in=Role.values),
                                   name="orders_history_actor_role_valid"),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise AppendOnlyRecordError("注文状態履歴は更新できません。")
        super().save(*args, **kwargs)
