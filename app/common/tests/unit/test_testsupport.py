# trace: NFR-OM-06, FR-031, FR-024, ADDR-006, ADDR-005
"""試験支援（ADDR-006）と現在日時取得点の単体テスト。

期待値の根拠：NFR-OM-06（(1) 現在日時を任意の日時（秒未満を含む）に設定、(2) 決済サービス（模擬）の遅延・接続不可・
応答不正、(3) 注文確定途中の障害を ENV-01 で設定・再現でき、本番環境では設定不可）。
"""
from datetime import datetime, timedelta, timezone

import pytest
from django.test import override_settings

from common import clock, testsupport
from common.clock import JST, TestSupportDisabledError
from common.testsupport import SupportRegistry


# trace: NFR-OM-06, FR-024, ADDR-006
def test_set_now_fixes_business_clock_with_sub_second(test_support):
    fixed = datetime(2027, 4, 30, 23, 59, 59, 999000, tzinfo=JST)
    test_support.set_now(fixed)
    assert clock.now() == fixed
    # 業務の判定・記録は秒未満を切り捨てる（CMN-29）
    assert clock.now_seconds() == fixed.replace(microsecond=0)


# trace: NFR-OM-06, ADDR-006
def test_now_is_converted_to_jst(test_support):
    test_support.set_now(datetime(2027, 4, 1, 0, 0, 0, tzinfo=timezone.utc))
    assert clock.now().utcoffset() == timedelta(hours=9)
    assert clock.now().hour == 9


# trace: NFR-OM-06, ADDR-006
def test_naive_datetime_is_rejected(test_support):
    with pytest.raises(ValueError):
        test_support.set_now(datetime(2027, 4, 1, 0, 0, 0))


# trace: NFR-OM-06, ADDR-006
def test_reset_restores_real_clock(test_support):
    test_support.set_now(datetime(2000, 1, 1, tzinfo=JST))
    test_support.reset()
    assert clock.now().year >= 2026


# trace: NFR-OM-06, ADDR-006
def test_provider_returning_naive_datetime_is_error(test_support):
    clock.override_provider(lambda: datetime(2027, 1, 1))
    with pytest.raises(ValueError):
        clock.now()


# trace: NFR-OM-06, ADDR-006, ADDR-005
@override_settings(TEST_SUPPORT_ENABLED=False)
def test_support_state_cannot_be_set_when_disabled():
    # 本番環境（TEST_SUPPORT_ENABLED=false）では設定不可、参照は常に通常動作
    registry = SupportRegistry()
    with pytest.raises(TestSupportDisabledError):
        registry.set_now(datetime(2027, 1, 1, tzinfo=JST))
    with pytest.raises(TestSupportDisabledError):
        registry.set_payment_fault(testsupport.FAULT_CONNECTION_ERROR)
    with pytest.raises(TestSupportDisabledError):
        registry.enable_failure_point(testsupport.FAILURE_POINT_ORDER_AFTER_STOCK)
    with pytest.raises(TestSupportDisabledError):
        clock.override_provider(lambda: datetime(2027, 1, 1, tzinfo=JST))
    assert registry.payment_fault() is None
    assert registry.failure_point_active(testsupport.FAILURE_POINT_ORDER_AFTER_STOCK) is False
    registry.record_payment_request("ignored")
    assert registry.payment_requests() == []


# trace: NFR-OM-06, FR-031, ADDR-005
@pytest.mark.parametrize("variant", testsupport.INVALID_RESPONSE_VARIANTS)
def test_payment_fault_variants_can_be_set(test_support, variant):
    test_support.set_payment_fault(testsupport.FAULT_INVALID_RESPONSE, variant=variant)
    assert test_support.payment_fault() == testsupport.PaymentFault(kind="invalid_response", variant=variant)
    test_support.clear_payment_fault()
    assert test_support.payment_fault() is None


# trace: NFR-OM-06, FR-031, ADDR-005
def test_delay_fault_keeps_seconds(test_support):
    test_support.set_payment_fault(testsupport.FAULT_DELAY, delay_seconds=10.5)
    assert test_support.payment_fault().delay_seconds == 10.5


# trace: NFR-OM-06, FR-031, ADDR-005
def test_undefined_fault_kind_or_variant_is_rejected(test_support):
    with pytest.raises(ValueError):
        test_support.set_payment_fault("unknown")
    with pytest.raises(ValueError):
        test_support.set_payment_fault(testsupport.FAULT_INVALID_RESPONSE, variant="nope")


# trace: NFR-OM-06, ADDR-006
def test_failure_points_enable_disable(test_support):
    point = testsupport.FAILURE_POINT_ORDER_AFTER_ORDER
    test_support.enable_failure_point(point)
    assert test_support.failure_point_active(point)
    test_support.disable_failure_point(point)
    assert not test_support.failure_point_active(point)
    with pytest.raises(ValueError):
        test_support.enable_failure_point("order_place.unknown")
