# trace: ADDR-010
"""監査記録部品（ADDR-010、LOG-04）。ENT-015 への監査ログ1件の追記だけを行う。

入力メールアドレス・パスワード・トークンを受け取らない。イベント種別・結果・対象の利用者の組合せは DQ-37 に従う。
"""
from audit.choices import AuditResult, EventType
from audit.models import AuditLog


def _check_combination(event_type, result, user_id):
    if event_type in (EventType.LOGIN_SUCCESS, EventType.LOGOUT):
        if result != AuditResult.SUCCESS or user_id is None:
            raise ValueError("ログイン成功・ログアウトは結果＝成功、対象の利用者ありで記録します。")
    elif event_type == EventType.LOGIN_FAILURE:
        if result != AuditResult.FAILURE:
            raise ValueError("ログイン失敗は結果＝失敗で記録します。")
    elif event_type == EventType.INITIAL_DATA_LOAD:
        if user_id is not None:
            raise ValueError("初期データ一括投入は対象の利用者なしで記録します。")
    else:
        raise ValueError("未定義のイベント種別です。")


def record(*, event_type, result, occurred_at, user_id=None, detail=None):
    """監査ログを1件追記する（呼出し元のトランザクションで確定する）。"""
    _check_combination(event_type, result, user_id)
    if detail is not None and len(detail) > 1000:
        raise ValueError("詳細は1000文字以内です。")
    return AuditLog.objects.create(
        occurred_at=occurred_at.replace(microsecond=0),
        event_type=event_type,
        user_id=int(user_id) if user_id is not None else None,
        result=result,
        detail=detail,
    )
