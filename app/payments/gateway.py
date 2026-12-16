# trace: ADDR-005, ADDR-004, ADDR-010
"""決済サービス（模擬）の境界・模擬実装・呼出し部品（ADDR-005、IFR-001）。

- 境界：決済要求（注文番号・決済金額・通貨・模擬決済指示）と決済応答（結果・取引参照番号・否認理由・処理日時）の値オブジェクト。
- 模擬実装：同一プロセス内で動き、外部ネットワークに接続しない。DB にアクセスしない。通常応答は1秒以内。
  遅延・接続不可・応答不正は試験支援レジストリ（ADDR-006）が有効な場合に限り差し込める。
- 呼出し部品：模擬実装を別スレッドで実行し、送信から10秒で待機を打ち切って連携エラーとする。打切り後の結果は破棄する。
  応答判定（IF-01-EXC-04）と LOG-06 の出力を行う。自動再送しない。注文・決済記録を DB 更新しない。
"""
import re
import secrets
import string
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass

from common import clock, jsonlog
from common.testsupport import (
    FAULT_CONNECTION_ERROR,
    FAULT_DELAY,
    FAULT_INVALID_RESPONSE,
    INVALID_BAD_REFERENCE,
    INVALID_MISSING_DECLINE_REASON,
    INVALID_MISSING_PROCESSED_AT,
    INVALID_MISSING_REFERENCE,
    INVALID_MISSING_RESULT,
    INVALID_UNKNOWN_RESULT,
    registry,
)
from payments.choices import MockInstruction, PaymentResult

RESPONSE_TIMEOUT_SECONDS = 10.0
DECLINE_REASON_CODE = "DECLINED"
_REFERENCE_PATTERN = re.compile(r"MOCK-[A-Za-z0-9]{16}")
_REFERENCE_ALPHABET = string.ascii_uppercase + string.digits

# 連携エラーの検出種別
ERROR_TIMEOUT = "timeout"
ERROR_CONNECTION = "connection_error"
ERROR_INVALID_RESPONSE = "invalid_response"


# trace: ADDR-005
@dataclass(frozen=True)
class PaymentRequest:
    order_number: str
    amount: int
    currency: str
    mock_instruction: str


# trace: ADDR-005
@dataclass(frozen=True)
class PaymentResponse:
    result: object
    transaction_reference: object
    decline_reason: object
    processed_at: object


# trace: ADDR-005
@dataclass(frozen=True)
class PaymentOutcome:
    """判定済みの結果（承認＋取引参照番号・処理日時、否認＋処理日時、連携エラー＋検出種別・検出時刻）。"""

    result: str
    transaction_reference: str | None
    processed_at: object
    error_kind: str | None = None


# trace: ADDR-005
class PaymentConnectionError(Exception):
    """決済サービスへ接続できない（IF-01-EXC-03）。"""


# trace: ADDR-005
class MockPaymentGateway:
    """決済サービス（模擬）。本リリースの実装は模擬だけ（利用者入力・環境変数で実装・接続先を切り替えない）。"""

    def send(self, request):
        registry.record_payment_request(request)
        fault = registry.payment_fault()
        if fault is not None and fault.kind == FAULT_CONNECTION_ERROR:
            raise PaymentConnectionError()
        if fault is not None and fault.kind == FAULT_DELAY and fault.delay_seconds > 0:
            time.sleep(fault.delay_seconds)
        processed_at = clock.now_seconds()
        if request.mock_instruction == MockInstruction.DECLINE:
            response = PaymentResponse(PaymentResult.DECLINED.value, None, DECLINE_REASON_CODE, processed_at)
        else:
            reference = "MOCK-" + "".join(secrets.choice(_REFERENCE_ALPHABET) for _ in range(16))
            response = PaymentResponse(PaymentResult.APPROVED.value, reference, None, processed_at)
        if fault is not None and fault.kind == FAULT_INVALID_RESPONSE:
            response = _corrupt(response, fault.variant)
        return response


# trace: ADDR-005
def _corrupt(response, variant):
    """試験支援で応答不正を再現する（IF-01-EXC-04 の各パターン）。"""
    if variant == INVALID_UNKNOWN_RESULT:
        return PaymentResponse("pending", response.transaction_reference, response.decline_reason,
                               response.processed_at)
    if variant == INVALID_MISSING_RESULT:
        return PaymentResponse(None, response.transaction_reference, response.decline_reason, response.processed_at)
    if variant == INVALID_MISSING_PROCESSED_AT:
        return PaymentResponse(response.result, response.transaction_reference, response.decline_reason, None)
    if variant == INVALID_MISSING_REFERENCE:
        return PaymentResponse(PaymentResult.APPROVED.value, None, None, response.processed_at)
    if variant == INVALID_BAD_REFERENCE:
        return PaymentResponse(PaymentResult.APPROVED.value, "MOCK-SHORT", None, response.processed_at)
    if variant == INVALID_MISSING_DECLINE_REASON:
        return PaymentResponse(PaymentResult.DECLINED.value, None, None, response.processed_at)
    return response


# trace: ADDR-005
def _is_valid(response):
    if not isinstance(response, PaymentResponse):
        return False
    if response.processed_at is None or not hasattr(response.processed_at, "tzinfo"):
        return False
    if response.result == PaymentResult.APPROVED:
        return isinstance(response.transaction_reference, str) and bool(
            _REFERENCE_PATTERN.fullmatch(response.transaction_reference)
        )
    if response.result == PaymentResult.DECLINED:
        return bool(response.decline_reason)
    return False


# trace: ADDR-005
def default_gateway():
    return MockPaymentGateway()


# trace: ADDR-005, ADDR-004, ADDR-010
class PaymentCaller:
    """決済ゲートウェイ呼出し部品。1要求につき1回だけ送信し、自動再送しない。"""

    def __init__(self, gateway=None, timeout_seconds=RESPONSE_TIMEOUT_SECONDS):
        self._gateway = gateway or default_gateway()
        self._timeout = timeout_seconds

    def request_payment(self, request):
        jsonlog.payment(phase="request", order_number=request.order_number, amount=request.amount,
                        currency=request.currency)
        started = time.monotonic()
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mock-payment")
        try:
            future = executor.submit(self._gateway.send, request)
            try:
                response = future.result(timeout=self._timeout)
            except FutureTimeoutError:
                future.cancel()
                return self._error(request, started, ERROR_TIMEOUT)
            except PaymentConnectionError:
                return self._error(request, started, ERROR_CONNECTION)
            except Exception:  # 模擬実装の想定外の失敗も連携エラーとする（応答不正）
                return self._error(request, started, ERROR_INVALID_RESPONSE)
        finally:
            # 打切り後に完了した結果は待たずに破棄する
            executor.shutdown(wait=False, cancel_futures=True)
        if not _is_valid(response):
            return self._error(request, started, ERROR_INVALID_RESPONSE)
        outcome = PaymentOutcome(
            result=response.result,
            transaction_reference=response.transaction_reference if response.result == PaymentResult.APPROVED else None,
            processed_at=response.processed_at.astimezone(clock.JST).replace(microsecond=0),
        )
        jsonlog.payment(
            phase="response",
            order_number=request.order_number,
            amount=request.amount,
            currency=request.currency,
            result=outcome.result,
            transaction_reference=outcome.transaction_reference,
            duration_ms=(time.monotonic() - started) * 1000,
        )
        return outcome

    def _error(self, request, started, kind):
        detected_at = clock.now_seconds()
        jsonlog.payment(
            phase="response",
            order_number=request.order_number,
            amount=request.amount,
            currency=request.currency,
            result=PaymentResult.ERROR.value,
            duration_ms=(time.monotonic() - started) * 1000,
        )
        return PaymentOutcome(result=PaymentResult.ERROR.value, transaction_reference=None, processed_at=detected_at,
                              error_kind=kind)


# trace: ADDR-005
def payment_caller():
    """注文側（orders）が利用する呼出し部品。"""
    return PaymentCaller()
