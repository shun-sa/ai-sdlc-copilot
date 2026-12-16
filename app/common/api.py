# trace: ADDR-008, ADDR-001, ADDR-010
"""Web API 層の共通部品（ADDR-008：エラー応答形式・判定順序、ADDR-001：認証、ADDR-010：LOG-01・LOG-02）。

- 共通の例外ハンドラーでフレームワーク由来の 404・405・解析エラーを含む全エラーを受領指定のエラー形式に変換する。
  要求の読込み時の上限超過（本文の大きさ等）も入力形式の誤り（VALIDATION_ERROR）とし、LOG-02 を出さない。
  本文は各ビューが①認証・②権限の判定後に json_body で初めて読むため、判定順序（ADDR-008）は変わらない。
- スタックトレース・SQL・ファイルパス・ライブラリ名と版を応答に含めない（NFR-SC-10）。
- レンダラーは JSON だけ（ブラウザ表示 API を提供しない。ADDR-013）。
"""
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import RequestDataTooBig, TooManyFieldsSent, TooManyFilesSent
from django.http import Http404, JsonResponse
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import APIView

from common import jsonlog
from common.errors import (
    DEFAULT_MESSAGES,
    HTTP_STATUS,
    AuthenticationRequired,
    ErrorCode,
    PermissionDeniedError,
    ServiceError,
    ValidationFailed,
)
from common.middleware import note_error_code

BODY_FIELD = "body"
QUERY_FIELD = "query"
WWW_AUTHENTICATE = 'Bearer realm="api"'

# 要求の読込み時に Django の上限（DATA_UPLOAD_MAX_MEMORY_SIZE・DATA_UPLOAD_MAX_NUMBER_FIELDS・
# DATA_UPLOAD_MAX_NUMBER_FILES）を超えた場合の例外。利用者起因の入力形式の誤り（③入力形式、ERR-01）であり、
# システムエラーではないため VALIDATION_ERROR とし、LOG-02 を出さない（ADDR-008、ADDR-010）。上限自体は維持する。
# 本文は JSON パーサーだけのため、項目数の上限（TooManyFieldsSent）は Web API ではクエリ文字列の解析でだけ生じる。
_REQUEST_LIMIT_FIELDS = (
    (RequestDataTooBig, BODY_FIELD, "要求本文の大きさが上限を超えています。"),
    (TooManyFilesSent, BODY_FIELD, "要求本文の項目数が上限を超えています。"),
    (TooManyFieldsSent, QUERY_FIELD, "クエリの項目数が上限を超えています。"),
)


# trace: ADDR-008
def error_body(code, message=None, details=(), context=None):
    return {
        "error": {
            "code": code,
            "message": message or DEFAULT_MESSAGES[code],
            "details": list(details),
            "context": dict(context or {}),
        }
    }


# trace: ADDR-008
def error_response(code, *, message=None, details=(), context=None):
    response = Response(error_body(code, message, details, context), status=HTTP_STATUS[code])
    if code == ErrorCode.AUTHENTICATION_REQUIRED:
        response["WWW-Authenticate"] = WWW_AUTHENTICATE
    return response


# trace: ADDR-008, ADDR-010
def exception_handler(exc, context):
    """DRF の EXCEPTION_HANDLER。全エラーを受領指定のエラー形式へ変換する。"""
    if isinstance(exc, ServiceError):
        return error_response(exc.code, message=exc.message, details=exc.details, context=exc.context)
    if isinstance(exc, (drf_exceptions.NotAuthenticated, drf_exceptions.AuthenticationFailed)):
        return error_response(ErrorCode.AUTHENTICATION_REQUIRED)
    if isinstance(exc, (drf_exceptions.PermissionDenied, DjangoPermissionDenied)):
        return error_response(ErrorCode.PERMISSION_DENIED)
    if isinstance(exc, (drf_exceptions.NotFound, Http404)):
        return error_response(ErrorCode.NOT_FOUND)
    if isinstance(exc, drf_exceptions.MethodNotAllowed):
        return error_response(ErrorCode.METHOD_NOT_ALLOWED)
    if isinstance(exc, drf_exceptions.UnsupportedMediaType):
        return error_response(
            ErrorCode.VALIDATION_ERROR,
            details=[{"field": BODY_FIELD, "reason": "要求本文は JSON（application/json）で指定してください。"}],
        )
    if isinstance(exc, drf_exceptions.ParseError):
        return error_response(
            ErrorCode.VALIDATION_ERROR,
            details=[{"field": BODY_FIELD, "reason": "要求本文を JSON として解析できません。"}],
        )
    if isinstance(exc, drf_exceptions.ValidationError):
        return error_response(
            ErrorCode.VALIDATION_ERROR,
            details=[{"field": BODY_FIELD, "reason": "要求の内容に誤りがあります。"}],
        )
    for limit_type, field, reason in _REQUEST_LIMIT_FIELDS:
        if isinstance(exc, limit_type):
            return error_response(ErrorCode.VALIDATION_ERROR, details=[{"field": field, "reason": reason}])
    view = context.get("view") if isinstance(context, dict) else None
    jsonlog.error(
        error_kind=jsonlog.ERROR_KIND_SYSTEM,
        exc=exc,
        action=view.current_action() if hasattr(view, "current_action") else None,
    )
    return error_response(ErrorCode.INTERNAL_ERROR)


# trace: ADDR-008
def json_body(request):
    """要求本文（JSON オブジェクト）。解析できない・オブジェクトでない本文は VALIDATION_ERROR（field=body）。"""
    data = request.data
    if not isinstance(data, dict):
        raise ValidationFailed([{"field": BODY_FIELD, "reason": "要求本文は JSON オブジェクトで指定してください。"}])
    return data


# trace: ADDR-008
def api_error_json(code):
    """ビューの外で生じた /api 配下のエラー（Django の handler400/403/404/500・CSRF 失敗から呼ばれる）。"""
    return JsonResponse(error_body(code), status=HTTP_STATUS[code], json_dumps_params={"ensure_ascii": False})


# trace: ADDR-008
def api_not_found(request):
    """URL 定義にない /api 配下のパス（Django の handler404 から呼ばれる）。"""
    return api_error_json(ErrorCode.NOT_FOUND)


# trace: ADDR-008
def api_server_error(request):
    return api_error_json(ErrorCode.INTERNAL_ERROR)


# trace: ADDR-008, ADDR-001, ADDR-010
class ApiView(APIView):
    """各アプリの api が継承する基底。①認証（Bearer）・②権限の判定を共通化し、LOG-01 の処理名と結果を与える。

    LOG-01 の開始・終了の出力は共通ミドルウェア（common.middleware）が行う（ADDR-010）。
    OPTIONS は未定義メソッドとして 405 とし（Allow ヘッダーにも含めない）、メタデータを返さない（ADDR-008）。
    """

    action_name = "api"
    # メソッドごとに処理名が異なる場合（例 {"patch": "cart.change_quantity"}）
    action_names = {}
    http_method_names = [name for name in APIView.http_method_names if name != "options"]
    metadata_class = None

    @classmethod
    def action_for(cls, method):
        return cls.action_names.get((method or "").lower(), cls.action_name)

    def current_action(self):
        return self.action_for(getattr(self.request, "method", "") or "")

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        error_code = None
        if response.status_code >= 400 and isinstance(getattr(response, "data", None), dict):
            error_code = (response.data.get("error") or {}).get("code")
        note_error_code(getattr(request, "_request", request), error_code)
        return response

    def require_user(self, request, *roles):
        """①認証 → ②権限 の順に判定する（CMN-14）。"""
        user = request.user
        if user is None:
            raise AuthenticationRequired()
        jsonlog.bind_user(user.pk)
        if roles and user.role not in roles:
            raise PermissionDeniedError()
        return user
