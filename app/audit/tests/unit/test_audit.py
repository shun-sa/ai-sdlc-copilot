# trace: NFR-SC-22, NFR-SC-23, FR-002, FR-060, ADDR-010
"""監査ログ（ENT-015、LOG-04）の記録部品と追記専用の単体テスト（一時DBコンテナ）。

期待値の根拠：NFR-SC-22（ログイン成功・ログイン失敗・ログアウト・初期データ一括投入を記録項目で記録）、
NFR-SC-23（監査ログは追記のみで、変更する手段 0件）、FR-002 手順4・6・8（記録項目の組合せ）、FR-060 手順11。
"""
import pytest

from audit import services as audit
from audit.choices import AuditResult, EventType
from audit.models import AppendOnlyError, AuditLog
from common.tests.unit._helpers import BASE_TIME

pytestmark = pytest.mark.django_db


# trace: NFR-SC-22, FR-002, ADDR-010
def test_record_truncates_sub_seconds_and_stores_fields():
    log = audit.record(event_type=EventType.LOGIN_SUCCESS, result=AuditResult.SUCCESS,
                       occurred_at=BASE_TIME.replace(microsecond=123456), user_id=7)
    stored = AuditLog.objects.get(pk=log.pk)
    assert stored.occurred_at == BASE_TIME
    assert (stored.event_type, stored.result, stored.user_id, stored.detail) == ("login_success", "success", 7, None)


# trace: NFR-SC-22, FR-060, ADDR-010
def test_initial_data_load_is_recorded_without_user():
    log = audit.record(event_type=EventType.INITIAL_DATA_LOAD, result=AuditResult.FAILURE, occurred_at=BASE_TIME,
                       detail='{"users":0}')
    assert log.user_id is None and log.detail == '{"users":0}'


# trace: NFR-SC-22, FR-002, ADDR-010
def test_login_failure_may_have_no_user():
    assert audit.record(event_type=EventType.LOGIN_FAILURE, result=AuditResult.FAILURE,
                        occurred_at=BASE_TIME).user_id is None


# trace: NFR-SC-22, ADDR-010
@pytest.mark.parametrize(
    ("event_type", "result", "user_id"),
    [
        (EventType.LOGIN_SUCCESS, AuditResult.FAILURE, 1),
        (EventType.LOGIN_SUCCESS, AuditResult.SUCCESS, None),
        (EventType.LOGOUT, AuditResult.SUCCESS, None),
        (EventType.LOGIN_FAILURE, AuditResult.SUCCESS, 1),
        (EventType.INITIAL_DATA_LOAD, AuditResult.SUCCESS, 1),
        ("unknown", AuditResult.SUCCESS, 1),
    ],
)
def test_invalid_combinations_are_rejected(event_type, result, user_id):
    with pytest.raises(ValueError):
        audit.record(event_type=event_type, result=result, occurred_at=BASE_TIME, user_id=user_id)
    assert AuditLog.objects.count() == 0


# trace: NFR-SC-22, ADDR-010
def test_detail_longer_than_1000_is_rejected():
    with pytest.raises(ValueError):
        audit.record(event_type=EventType.INITIAL_DATA_LOAD, result=AuditResult.SUCCESS, occurred_at=BASE_TIME,
                     detail="x" * 1001)
    assert audit.record(event_type=EventType.INITIAL_DATA_LOAD, result=AuditResult.SUCCESS, occurred_at=BASE_TIME,
                        detail="x" * 1000).pk


# trace: NFR-SC-23, ADDR-010
def test_audit_log_cannot_be_updated_or_deleted():
    log = audit.record(event_type=EventType.LOGOUT, result=AuditResult.SUCCESS, occurred_at=BASE_TIME, user_id=1)
    log.result = AuditResult.FAILURE
    with pytest.raises(AppendOnlyError):
        log.save()
    with pytest.raises(AppendOnlyError):
        log.delete()
    assert AuditLog.objects.get(pk=log.pk).result == AuditResult.SUCCESS
