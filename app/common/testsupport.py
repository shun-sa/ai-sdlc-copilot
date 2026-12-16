# trace: ADDR-006, ADDR-005
"""試験支援レジストリ（ADDR-006・ADDR-005）。

試験用の固定日時、模擬決済の障害状態、注文確定途中の障害点をプロセス内メモリだけに保持する。
設定は TEST_SUPPORT_ENABLED が真のときに同一プロセス内の Python API（pytest の fixture）からだけ行える。
偽のときは設定操作が例外となり、参照操作は常に「通常動作」を返す。HTTP・管理コマンド・画面の設定口は持たない。
"""
import threading
from dataclasses import dataclass

from django.conf import settings

from common import clock
from common.clock import TestSupportDisabledError

# 模擬決済の障害の種類（ADDR-005）
FAULT_DELAY = "delay"
FAULT_CONNECTION_ERROR = "connection_error"
FAULT_INVALID_RESPONSE = "invalid_response"
PAYMENT_FAULT_KINDS = (FAULT_DELAY, FAULT_CONNECTION_ERROR, FAULT_INVALID_RESPONSE)

# 応答不正の種類（IF-01-EXC-04）
INVALID_UNKNOWN_RESULT = "unknown_result"
INVALID_MISSING_RESULT = "missing_result"
INVALID_MISSING_PROCESSED_AT = "missing_processed_at"
INVALID_MISSING_REFERENCE = "missing_reference"
INVALID_BAD_REFERENCE = "bad_reference"
INVALID_MISSING_DECLINE_REASON = "missing_decline_reason"
INVALID_RESPONSE_VARIANTS = (
    INVALID_UNKNOWN_RESULT,
    INVALID_MISSING_RESULT,
    INVALID_MISSING_PROCESSED_AT,
    INVALID_MISSING_REFERENCE,
    INVALID_BAD_REFERENCE,
    INVALID_MISSING_DECLINE_REASON,
)

# 注文確定途中の障害点（ADDR-006、TASK-010 が差込み点を置く）
FAILURE_POINT_ORDER_AFTER_STOCK = "order_place.after_stock_decrement"
FAILURE_POINT_ORDER_AFTER_ORDER = "order_place.after_order_insert"
FAILURE_POINTS = (FAILURE_POINT_ORDER_AFTER_STOCK, FAILURE_POINT_ORDER_AFTER_ORDER)


# trace: ADDR-005
@dataclass(frozen=True)
class PaymentFault:
    kind: str
    delay_seconds: float = 0.0
    variant: str | None = None


# trace: ADDR-006
class SupportRegistry:
    """試験用状態の保持。全スレッドで共有する（同時実行の試験のため）。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._payment_fault = None
        self._failure_points = set()
        self._payment_requests = []

    @staticmethod
    def enabled():
        return bool(getattr(settings, "TEST_SUPPORT_ENABLED", False))

    def _require_enabled(self):
        if not self.enabled():
            raise TestSupportDisabledError("試験支援が無効な設定では試験用の状態を設定できません。")

    # ---- (1) 現在日時 ----
    def set_now(self, value):
        """現在日時を固定する（秒未満を含む任意の日時。タイムゾーン付き）。"""
        self._require_enabled()
        if value.tzinfo is None:
            raise ValueError("固定日時はタイムゾーン付きで与えてください。")
        clock.override_provider(lambda: value)

    def clear_now(self):
        clock.restore_provider()

    # ---- (2) 模擬決済の障害 ----
    def set_payment_fault(self, kind, *, delay_seconds=0.0, variant=None):
        self._require_enabled()
        if kind not in PAYMENT_FAULT_KINDS:
            raise ValueError(f"未定義の障害の種類です: {kind}")
        if kind == FAULT_INVALID_RESPONSE and variant not in INVALID_RESPONSE_VARIANTS:
            raise ValueError(f"未定義の応答不正の種類です: {variant}")
        with self._lock:
            self._payment_fault = PaymentFault(kind=kind, delay_seconds=float(delay_seconds), variant=variant)

    def clear_payment_fault(self):
        with self._lock:
            self._payment_fault = None

    def payment_fault(self):
        if not self.enabled():
            return None
        with self._lock:
            return self._payment_fault

    def record_payment_request(self, request):
        """試験支援が有効なときだけ、模擬実装が受けた決済要求を記録する（AC-UC-007-014 の証跡）。"""
        if not self.enabled():
            return
        with self._lock:
            self._payment_requests.append(request)

    def payment_requests(self):
        with self._lock:
            return list(self._payment_requests)

    # ---- (3) 注文確定途中の障害 ----
    def enable_failure_point(self, name):
        self._require_enabled()
        if name not in FAILURE_POINTS:
            raise ValueError(f"未定義の障害点です: {name}")
        with self._lock:
            self._failure_points.add(name)

    def disable_failure_point(self, name):
        with self._lock:
            self._failure_points.discard(name)

    def failure_point_active(self, name):
        if not self.enabled():
            return False
        with self._lock:
            return name in self._failure_points

    # ---- 全体 ----
    def reset(self):
        clock.restore_provider()
        with self._lock:
            self._payment_fault = None
            self._failure_points.clear()
            self._payment_requests.clear()


registry = SupportRegistry()
