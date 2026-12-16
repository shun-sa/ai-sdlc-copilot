# trace: ADDR-010, ADDR-008
"""要求識別子・LOG-01 処理ログ・LOG-03 アクセスログの共通ミドルウェア（ADDR-010、NFR-OM-01、NFR-OM-18）。

- 受信した X-Request-ID は `[A-Za-z0-9._-]{1,64}` に完全一致（re.fullmatch）する場合だけ引き継ぎ、
  未指定・不一致では UUIDv4 を生成して応答ヘッダーとログに使う。
- LOG-01（開始・終了）は画面・API の全要求に共通のこのミドルウェアで出す。開始はビューの決定後（process_view。
  セッション・認証のミドルウェアの後で、CSRF 検証・メソッドの判定・ビューの前）、終了は応答時に出す。
  ビューに届かない 404・400 等も、エラーの種類を応答の状態から決めて終了のログを出す。
  各機能は処理名（ビューの属性）と結果（業務エラー時はエラーの種類。note_error_code）だけを与える。
- 静的ファイル（WhiteNoise）・HTTPS リダイレクト等の業務処理を伴わない正常応答には LOG-01 を出さない（LOG-03 は出す）。
- LOG-02（処理されなかった例外）は、Django が 500 応答へ変換する全経路（ビュー・ミドルウェア・エラーハンドラー）で
  送られる got_request_exception を受けて1要求につき1件だけ出す（log_unhandled_exception。common.apps が接続する）。
  Web API のビュー内の例外は DRF の例外ハンドラー（common.api）が LOG-02 を出して応答するため、この経路を通らない。
  既に LOG-02 を出した例外（ERROR_LOGGED_ATTRIBUTE を持つもの）は重ねて出さない。
"""
import re
import sys
import time
import uuid

from django.conf import settings

from common import jsonlog
from common.errors import ErrorCode

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,64}")

# ビュー関数が処理名を与える属性（web.screen が設定する。DRF のビュークラスは action_for(method) を持つ）
ACTION_ATTRIBUTE = "mc_action"
# ビューに届かなかった要求の処理名
UNDISPATCHED_ACTION = "http.request"
# LOG-02 を出力済みであることを示す属性（例外・要求に付ける）
ERROR_LOGGED_ATTRIBUTE = "mc_error_logged"

_STATUS_ERROR_CODES = {
    400: ErrorCode.VALIDATION_ERROR,
    401: ErrorCode.AUTHENTICATION_REQUIRED,
    403: ErrorCode.PERMISSION_DENIED,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    500: ErrorCode.INTERNAL_ERROR,
    502: ErrorCode.PAYMENT_SERVICE_ERROR,
}


# trace: ADDR-010
def resolve_request_id(received):
    if isinstance(received, str) and _REQUEST_ID_PATTERN.fullmatch(received):
        return received
    return str(uuid.uuid4())


# trace: ADDR-010
def note_error_code(request, code):
    """LOG-01 の終了ログに出すエラーの種類（業務エラー・入力エラー等のエラーコード）を記録する。"""
    request.mc_error_code = code


# trace: ADDR-010
def action_for(view_func, method):
    """ビューの処理名。DRF のビュークラスは action_for(method)、画面ビューは関数の属性から得る。"""
    view_class = getattr(view_func, "view_class", None)
    resolver = getattr(view_class, "action_for", None)
    if callable(resolver):
        return str(resolver(method))
    return str(getattr(view_func, ACTION_ATTRIBUTE, None) or getattr(view_func, "__name__", UNDISPATCHED_ACTION))


# trace: ADDR-010, ADDR-008
def _error_code(request, response):
    code = getattr(request, "mc_error_code", None)
    if code:
        return code
    status = response.status_code
    if status >= 400:
        return _STATUS_ERROR_CODES.get(status, ErrorCode.INTERNAL_ERROR if status >= 500 else None)
    return None


# trace: ADDR-010
def _is_static(request):
    return request.path.startswith(settings.STATIC_URL)


# trace: ADDR-010, ADDR-008
class RequestContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
        request.request_id = request_id
        request.mc_action = None
        request.mc_error_code = None
        tokens = jsonlog.bind_request(request_id)
        started = time.monotonic()
        try:
            response = self.get_response(request)
            response[REQUEST_ID_HEADER] = request_id
            self._log_process_end(request, response)
            jsonlog.access(
                method=request.method,
                path=request.path,
                status=response.status_code,
                duration_ms=(time.monotonic() - started) * 1000,
            )
            return response
        finally:
            jsonlog.unbind_request(tokens)

    def process_view(self, request, view_func, view_args, view_kwargs):
        """LOG-01 の開始。"""
        if _is_static(request):
            return None
        request.mc_action = action_for(view_func, request.method)
        jsonlog.process(action=request.mc_action, phase="start")
        return None

    @staticmethod
    def _log_process_end(request, response):
        code = _error_code(request, response)
        action = getattr(request, "mc_action", None)
        if action is None:
            if code is None:
                return
            action = UNDISPATCHED_ACTION
        jsonlog.process(action=action, phase="end", result="error" if code else "success", error_code=code)


# trace: ADDR-010
def mark_error_logged(target):
    """LOG-02 を出力済みであることを例外・要求に記録する（二重出力の防止）。"""
    try:
        setattr(target, ERROR_LOGGED_ATTRIBUTE, True)
    except (AttributeError, TypeError):
        pass


# trace: ADDR-010
def log_unhandled_exception(sender, request=None, **kwargs):
    """got_request_exception の受信：500 応答となる処理されなかった例外を LOG-02 として1件記録する。

    Django は対象の例外を処理中（except 節の中）にこのシグナルを送るため、例外は sys.exc_info() から得る。
    出力は例外の型名と発生箇所だけ（ADDR-010。例外メッセージ・セッションキー・Cookie 値を出さない）。
    同じ要求で既に記録した場合（エラーハンドラー自身の失敗等）・記録済みの例外は重ねて出さない。
    """
    exc = sys.exc_info()[1]
    if exc is None or getattr(exc, ERROR_LOGGED_ATTRIBUTE, False) or getattr(request, ERROR_LOGGED_ATTRIBUTE, False):
        return
    action = getattr(request, "mc_action", None)
    jsonlog.error(error_kind=jsonlog.ERROR_KIND_SYSTEM, exc=exc, action=action)
    mark_error_logged(exc)
    if request is not None:
        mark_error_logged(request)
