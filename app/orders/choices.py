# trace: ADDR-009, ENT-010
"""注文状態のコード値（CODE-002。受領済みの created と ADDR-009 の paid・shipped・delivered・cancelled）。"""
from django.db import models


class OrderStatus(models.TextChoices):
    CREATED = "created", "注文受付"
    PAID = "paid", "支払済"
    SHIPPED = "shipped", "出荷済"
    DELIVERED = "delivered", "配達完了"
    CANCELLED = "cancelled", "キャンセル済"
