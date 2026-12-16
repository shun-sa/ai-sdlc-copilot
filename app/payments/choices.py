# trace: ADDR-009, ADDR-005
"""決済のコード値（CODE-005 決済結果、CODE-009 模擬決済指示、CODE-010 通貨）。

CODE-005 の approved・declined・error は決済記録・API・ログで共通に用いる（ADDR-009）。
"""
from django.db import models

CURRENCY_JPY = "JPY"


# trace: ADDR-009
class PaymentResult(models.TextChoices):
    APPROVED = "approved", "承認"
    DECLINED = "declined", "否認"
    ERROR = "error", "連携エラー"


# trace: ADDR-005
class MockInstruction(models.TextChoices):
    APPROVE = "approve", "承認"
    DECLINE = "decline", "否認"
