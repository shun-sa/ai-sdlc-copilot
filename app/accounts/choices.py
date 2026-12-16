# trace: ADDR-009, ENT-001
"""利用者区分のコード値（CODE-001。受領済みの buyer・admin）。"""
from django.db import models


class Role(models.TextChoices):
    BUYER = "buyer", "購入者"
    ADMIN = "admin", "管理者"
