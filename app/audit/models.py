# trace: ENT-015, ADDR-010, ADDR-012
"""監査ログ（ENT-015）。追記のみで、更新・削除の手段を持たない（NFR-SC-23、LDC-ENT-015-003）。

対象の利用者は利用者IDの値として保持し、参照先の存在を強制しない（PHY-HO-009）。
識別子は IDENTITY（bigint）で採番し、初期化指定でも巻き戻さない（ADDR-012）。
"""
from django.db import models

from audit.choices import AuditResult, EventType


# trace: ENT-015, ADDR-010
class AppendOnlyError(RuntimeError):
    """追記専用の記録を更新・削除しようとした。"""


# trace: ENT-015, ADDR-010, ADDR-012
class AuditLog(models.Model):
    occurred_at = models.DateTimeField("発生日時")
    event_type = models.CharField("イベント種別", max_length=32, choices=EventType.choices)
    user_id = models.BigIntegerField("対象の利用者", null=True, blank=True)
    result = models.CharField("結果", max_length=16, choices=AuditResult.choices)
    detail = models.CharField("詳細", max_length=1000, null=True, blank=True)

    class Meta:
        db_table = "audit_log"
        verbose_name = "監査ログ"
        indexes = [models.Index(fields=["occurred_at"], name="audit_log_occurred_idx")]
        constraints = [
            models.CheckConstraint(condition=models.Q(event_type__in=EventType.values), name="audit_log_event_valid"),
            models.CheckConstraint(condition=models.Q(result__in=AuditResult.values), name="audit_log_result_valid"),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise AppendOnlyError("監査ログは更新できません。")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("監査ログは削除できません。")
