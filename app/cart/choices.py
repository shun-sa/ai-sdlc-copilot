# trace: ADDR-009, ENT-008
"""カート状態のコード値（CODE-004。ADDR-009：active・ordered。DB 保存値だけに用い、API 応答に出さない）。"""
from django.db import models


class CartStatus(models.TextChoices):
    ACTIVE = "active", "利用中"
    ORDERED = "ordered", "注文済"
