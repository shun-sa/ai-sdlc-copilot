# trace: ADDR-010
"""アプリケーションログの出力部品（ADDR-010、NFR-OM-01、NFR-OM-11、NFR-OM-18、NFR-SC-06）。

Python 標準 logging で、許可項目だけを1行1件の JSON（UTF-8）にして標準出力へ出す。
各ログ種別は専用の関数で出力し、禁止項目（パスワード・トークン・メールアドレス・氏名・住所・電話番号・
要求本文・クエリ文字列・例外メッセージ等）を受け付ける汎用の引数を持たない。
"""
import contextvars
import json
import logging
import re
import traceback
from datetime import datetime

from common.clock import JST

LOGGER_NAME = "minicommerce"
_logger = logging.getLogger(LOGGER_NAME)

_request_id = contextvars.ContextVar("minicommerce_request_id", default=None)
_user_id = contextvars.ContextVar("minicommerce_user_id", default=None)

LOG_TYPE_ACCESS = "access"  # LOG-03
LOG_TYPE_APPLICATION = "application"  # LOG-01
LOG_TYPE_ERROR = "error"  # LOG-02
LOG_TYPE_PAYMENT = "payment"  # LOG-06
LOG_TYPE_JOB = "job"  # LOG-05

ERROR_KIND_SYSTEM = "system_error"
ERROR_KIND_PAYMENT = "payment_service_error"


def bind_request(request_id):
    """要求識別子を現在のコンテキストへ設定する。戻り値は reset 用のトークン。"""
    return _request_id.set(request_id), _user_id.set(None)


def unbind_request(tokens):
    request_token, user_token = tokens
    _request_id.reset(request_token)
    _user_id.reset(user_token)


def bind_user(user_id):
    """ログイン中の利用者IDを現在のコンテキストへ設定する（整数だけ）。"""
    _user_id.set(int(user_id) if user_id is not None else None)


def current_request_id():
    return _request_id.get()


def current_user_id():
    return _user_id.get()


class JsonLinesFormatter(logging.Formatter):
    """定義した項目だけを出力するフォーマッタ。例外の内容・任意の extra は出力しない。"""

    def format(self, record):
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, JST).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "request_id": getattr(record, "mc_request_id", None) or _request_id.get(),
        }
        event = getattr(record, "mc_event", None)
        if isinstance(event, dict):
            payload.update(event)
        else:
            # 他ライブラリの出力は内容（値を含み得る）を出さず、発生元だけを記録する。
            payload["log_type"] = LOG_TYPE_APPLICATION
            payload["logger"] = record.name
            payload["event"] = "library_log"
        return _escape_surrogates(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))


# 対になっていないサロゲート（U+D800〜U+DFFF）は UTF-8 で出力できず、行全体が出力されなくなる（QR-IMPL-018）。
_SURROGATES = re.compile(r"[\ud800-\udfff]")


def _escape_surrogates(line):
    """JSON の文字列中の対になっていないサロゲートを \\uXXXX のエスケープにして、1行を出力可能にする（他の文字は変えない）。"""
    if _SURROGATES.search(line) is None:
        return line
    return _SURROGATES.sub(lambda match: f"\\u{ord(match.group()):04x}", line)


def _emit(level, event):
    _logger.log(level, event.get("log_type", ""), extra={"mc_event": event})


def _user_field(user_id):
    value = user_id if user_id is not None else _user_id.get()
    return int(value) if value is not None else None


def access(*, method, path, status, duration_ms, user_id=None):
    """LOG-03 アクセスログ（応答の送信時に1件）。path はクエリ文字列を含めない。"""
    event = {
        "log_type": LOG_TYPE_ACCESS,
        "method": str(method),
        "path": str(path).split("?", 1)[0],
        "status": int(status),
        "duration_ms": int(duration_ms),
    }
    user = _user_field(user_id)
    if user is not None:
        event["user_id"] = user
    _emit(logging.INFO, event)


def process(*, action, phase, result=None, error_code=None):
    """LOG-01 処理ログ（処理の開始・終了時、各種エラーの応答時）。"""
    event = {"log_type": LOG_TYPE_APPLICATION, "action": str(action), "phase": str(phase)}
    if result is not None:
        event["result"] = str(result)
    if error_code is not None:
        event["error_code"] = str(error_code)
    user = _user_field(None)
    if user is not None:
        event["user_id"] = user
    level = logging.INFO if error_code is None else logging.WARNING
    _emit(level, event)


def _location(exc):
    frames = traceback.extract_tb(exc.__traceback__) if exc is not None and exc.__traceback__ else []
    if not frames:
        return {"module": None, "function": None, "line": None}
    last = frames[-1]
    return {"module": last.filename.replace("\\", "/").rsplit("/", 1)[-1], "function": last.name, "line": last.lineno}


def error(*, error_kind, exc=None, action=None):
    """LOG-02 エラーログ。例外は型名と発生箇所だけを出す（メッセージ・トレースバック本文・SQL を出さない）。"""
    event = {"log_type": LOG_TYPE_ERROR, "error_kind": str(error_kind)}
    if action is not None:
        event["action"] = str(action)
    if exc is not None:
        event["exception_type"] = type(exc).__name__
        event.update(_location(exc))
    user = _user_field(None)
    if user is not None:
        event["user_id"] = user
    _emit(logging.ERROR, event)


def payment(*, phase, order_number, amount, currency, result=None, transaction_reference=None, duration_ms=None):
    """LOG-06 外部連携ログ（決済要求の送信時と応答受信時。打切り・接続不可・応答不正の検出時を含む）。"""
    event = {
        "log_type": LOG_TYPE_PAYMENT,
        "phase": str(phase),
        "order_number": str(order_number),
        "amount": int(amount),
        "currency": str(currency),
    }
    if result is not None:
        event["result"] = str(result)
    if transaction_reference is not None:
        event["transaction_reference"] = str(transaction_reference)
    if duration_ms is not None:
        event["duration_ms"] = int(duration_ms)
    _emit(logging.INFO if result != "error" else logging.WARNING, event)


def job(*, job_name, result, counts, violations=()):
    """LOG-05 ジョブ実行ログ。違反内容はデータ名・行番号・項目・理由だけ（値を出さない）。"""
    event = {
        "log_type": LOG_TYPE_JOB,
        "job": str(job_name),
        "result": str(result),
        "counts": {str(key): int(value) for key, value in counts.items()},
        "violations": [
            {
                "dataset": str(item["dataset"]),
                "row": int(item["row"]) if item.get("row") is not None else None,
                "field": str(item["field"]) if item.get("field") is not None else None,
                "reason": str(item["reason"]),
            }
            for item in violations
        ],
    }
    _emit(logging.INFO if result == "success" else logging.WARNING, event)
