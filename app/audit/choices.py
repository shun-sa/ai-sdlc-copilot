# trace: ADDR-009, ENT-015
"""監査ログのコード値（CODE-007 イベント種別・CODE-008 結果。ADDR-009）。"""
from django.db import models


# trace: ADDR-009
class EventType(models.TextChoices):
    LOGIN_SUCCESS = "login_success", "ログイン成功"
    LOGIN_FAILURE = "login_failure", "ログイン失敗"
    LOGOUT = "logout", "ログアウト"
    INITIAL_DATA_LOAD = "initial_data_load", "初期データ一括投入"


# trace: ENT-015
class AuditResult(models.TextChoices):
    SUCCESS = "success", "成功"
    FAILURE = "failure", "失敗"
