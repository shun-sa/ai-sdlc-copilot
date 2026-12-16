# trace: FR-031, NFR-SC-24, NFR-OM-18, NFR-OM-06, ADDR-005, ADDR-010
"""決済サービス（模擬）の境界・模擬実装・呼出し部品（payments.gateway、ADDR-005）の単体テスト（DBを使わない）。

期待値の根拠：FR-031 手順6・7（決済要求の内容、正しい形式の決済結果：承認は「MOCK-」＋半角英数字16文字の取引参照番号と
処理日時、否認は否認理由と処理日時。10秒以内に結果がない・応答不正は連携エラー。自動再送しない）、
NFR-SC-24（送信項目は注文番号・決済金額・通貨・模擬決済指示に限る）、NFR-OM-18（LOG-06 を要求の識別子で関連付け）。
"""
import re
import threading
from datetime import datetime

import pytest

from common import testsupport
from common.clock import JST
from common.tests.unit._helpers import log_events
from payments import gateway
from payments.choices import PaymentResult

REQUEST = gateway.PaymentRequest(order_number="PO-00000001", amount=1100, currency="JPY", mock_instruction="approve")
REFERENCE = re.compile(r"MOCK-[A-Za-z0-9]{16}")


# trace: FR-031, ADDR-005
class _StubGateway:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = 0

    def send(self, request):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.response


# trace: FR-031, ADDR-005
def _response(result="approved", reference="MOCK-ABCDEFGHIJ123456", reason=None,
              processed=datetime(2027, 4, 1, 10, 0, 0, 500000, tzinfo=JST)):
    return gateway.PaymentResponse(result, reference, reason, processed)


# trace: FR-031, ADDR-005
def test_mock_gateway_approves_with_valid_reference(test_support):
    response = gateway.MockPaymentGateway().send(REQUEST)
    assert response.result == PaymentResult.APPROVED
    assert REFERENCE.fullmatch(response.transaction_reference)
    assert response.processed_at.tzinfo is not None


# trace: FR-031, ADDR-005
def test_mock_gateway_declines_with_reason(test_support):
    request = gateway.PaymentRequest("PO-00000002", 500, "JPY", "decline")
    response = gateway.MockPaymentGateway().send(request)
    assert (response.result, response.transaction_reference, response.decline_reason) == ("declined", None,
                                                                                          "DECLINED")


# trace: FR-031, NFR-SC-24, ADDR-005
def test_payment_request_carries_only_allowed_fields():
    assert set(vars(REQUEST)) == {"order_number", "amount", "currency", "mock_instruction"}


# trace: FR-031, NFR-OM-18, ADDR-005, ADDR-010
def test_caller_returns_approved_outcome_and_logs_request_and_response(caplog):
    caplog.set_level("INFO")
    outcome = gateway.PaymentCaller(gateway=_StubGateway(_response())).request_payment(REQUEST)
    assert outcome.result == "approved"
    assert outcome.transaction_reference == "MOCK-ABCDEFGHIJ123456"
    assert outcome.processed_at == datetime(2027, 4, 1, 10, 0, 0, tzinfo=JST)
    payments = log_events(caplog, "payment")
    assert [p["phase"] for p in payments] == ["request", "response"]
    assert payments[0] == {"log_type": "payment", "phase": "request", "order_number": "PO-00000001", "amount": 1100,
                           "currency": "JPY"}
    assert payments[1]["result"] == "approved"
    assert payments[1]["transaction_reference"] == "MOCK-ABCDEFGHIJ123456"


# trace: FR-031, ADDR-005
def test_caller_returns_declined_outcome():
    outcome = gateway.PaymentCaller(gateway=_StubGateway(_response("declined", None, "DECLINED"))).request_payment(
        REQUEST)
    assert (outcome.result, outcome.transaction_reference, outcome.error_kind) == ("declined", None, None)


# trace: FR-031, ADDR-005
@pytest.mark.parametrize(
    "response",
    [
        _response(result="pending"),
        _response(result=None),
        _response(processed=None),
        _response(processed="2027-04-01"),
        _response(reference=None),
        _response(reference="MOCK-SHORT"),
        _response(reference="mock-ABCDEFGHIJ123456"),
        _response(reference="MOCK-ABCDEFGHIJ12345!"),
        _response(result="declined", reference=None, reason=None),
        "not a response",
    ],
)
def test_invalid_responses_are_integration_errors(test_support, response):
    test_support.set_now(datetime(2027, 4, 1, 10, 0, 5, 300000, tzinfo=JST))
    stub = _StubGateway(response)
    outcome = gateway.PaymentCaller(gateway=stub).request_payment(REQUEST)
    assert outcome.result == "error"
    assert outcome.error_kind == gateway.ERROR_INVALID_RESPONSE
    assert outcome.transaction_reference is None
    assert outcome.processed_at == datetime(2027, 4, 1, 10, 0, 5, tzinfo=JST)
    assert stub.calls == 1


# trace: FR-031, ADDR-005
def test_connection_error_is_integration_error_without_retry():
    stub = _StubGateway(error=gateway.PaymentConnectionError())
    outcome = gateway.PaymentCaller(gateway=stub).request_payment(REQUEST)
    assert (outcome.result, outcome.error_kind) == ("error", gateway.ERROR_CONNECTION)
    assert stub.calls == 1


# trace: FR-031, ADDR-005
def test_unexpected_gateway_failure_is_invalid_response():
    outcome = gateway.PaymentCaller(gateway=_StubGateway(error=RuntimeError("x"))).request_payment(REQUEST)
    assert outcome.error_kind == gateway.ERROR_INVALID_RESPONSE


# trace: FR-031, ADDR-005
def test_timeout_is_integration_error_and_late_result_is_discarded(caplog):
    release = threading.Event()

    class _Slow:
        def send(self, request):
            release.wait(5)
            return _response()

    caplog.set_level("INFO")
    try:
        outcome = gateway.PaymentCaller(gateway=_Slow(), timeout_seconds=0.05).request_payment(REQUEST)
    finally:
        release.set()
    assert (outcome.result, outcome.error_kind, outcome.transaction_reference) == ("error", gateway.ERROR_TIMEOUT,
                                                                                    None)
    responses = [p for p in log_events(caplog, "payment") if p["phase"] == "response"]
    assert len(responses) == 1 and responses[0]["result"] == "error"


# trace: FR-031, ADDR-005
def test_response_timeout_is_ten_seconds():
    assert gateway.RESPONSE_TIMEOUT_SECONDS == 10.0
    assert gateway.payment_caller()._timeout == 10.0


# trace: FR-031, NFR-OM-06, ADDR-005
@pytest.mark.parametrize("variant", testsupport.INVALID_RESPONSE_VARIANTS)
def test_injected_invalid_response_variants_are_detected(test_support, variant):
    test_support.set_payment_fault(testsupport.FAULT_INVALID_RESPONSE, variant=variant)
    instruction = "decline" if variant == testsupport.INVALID_MISSING_DECLINE_REASON else "approve"
    request = gateway.PaymentRequest("PO-00000003", 100, "JPY", instruction)
    outcome = gateway.PaymentCaller().request_payment(request)
    assert outcome.result == "error" and outcome.error_kind == gateway.ERROR_INVALID_RESPONSE
    assert test_support.payment_requests() == [request]


# trace: FR-031, NFR-OM-06, ADDR-005
def test_injected_delay_shorter_than_timeout_still_succeeds(test_support):
    test_support.set_payment_fault(testsupport.FAULT_DELAY, delay_seconds=0.01)
    assert gateway.PaymentCaller().request_payment(REQUEST).result == "approved"


# trace: FR-031, NFR-OM-06, ADDR-005
def test_injected_connection_error(test_support):
    test_support.set_payment_fault(testsupport.FAULT_CONNECTION_ERROR)
    assert gateway.PaymentCaller().request_payment(REQUEST).error_kind == gateway.ERROR_CONNECTION
