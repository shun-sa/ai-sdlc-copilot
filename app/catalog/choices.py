# trace: ADDR-009, ENT-007
"""割引方式のコード値（CODE-003。ADDR-009：fixed_amount・percentage）。"""
from django.db import models


class DiscountType(models.TextChoices):
    FIXED_AMOUNT = "fixed_amount", "定額"
    PERCENTAGE = "percentage", "定率"
