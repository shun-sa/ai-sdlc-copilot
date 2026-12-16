# trace: ADDR-002, ADDR-008, ADDR-010
"""SCR-901（エラー）とフレームワーク由来のエラー応答（ADDR-002：CSRF 失敗、ADDR-008：/api 配下の JSON 応答）。

対象なし・権限なし・システムエラーを内部情報なしで通知する（NFR-SC-10、VUL-13）。
"""
from django.http import HttpResponse
from django.shortcuts import render
from django.template.loader import render_to_string

from common.api import api_error_json, api_not_found, api_server_error
from common.errors import ErrorCode

KIND_NOT_FOUND = "not_found"
KIND_PERMISSION = "permission"
KIND_SYSTEM = "system"

_PAGES = {
    KIND_NOT_FOUND: (404, "お探しのページ・データが見つかりません",
                     "指定されたページまたはデータは存在しないか、表示できません。一覧から選び直してください。"),
    KIND_PERMISSION: (403, "この画面・操作を利用する権限がありません", "権限のある利用者でログインしてください。"),
    KIND_SYSTEM: (500, "システムエラーが発生しました",
                  "時間をおいて再度操作してください。解消しない場合は当社までお問い合わせください。"),
}


# trace: ADDR-002
def render_error(request, kind, status=None):
    default_status, heading, message = _PAGES[kind]
    return render(request, "web/error.html", {"heading": heading, "message": message, "kind": kind},
                  status=status or default_status)


# trace: ADDR-008
def _is_api(request):
    return request.path.startswith("/api/")


# trace: ADDR-008, ADDR-002
def page_not_found(request, exception=None):
    if _is_api(request):
        return api_not_found(request)
    return render_error(request, KIND_NOT_FOUND)


# trace: ADDR-008, ADDR-010
def server_error(request):
    """handler500。LOG-02 は got_request_exception の受信（common.middleware）で記録済みのため、ここでは記録しない。

    共通表示（ログイン利用者の氏名・カートの点数）の取得自体が DB 障害で失敗した場合は、エラーハンドラーから
    例外を送出せず（LOG-02 の重複・応答の欠落を防ぐ）、要求の情報・DB を使わない SCR-901 を返す。
    """
    if _is_api(request):
        return api_server_error(request)
    try:
        return render_error(request, KIND_SYSTEM)
    except Exception:  # 共通表示の取得失敗（DB 障害等）。原因の例外は記録済み
        _, heading, message = _PAGES[KIND_SYSTEM]
        body = render_to_string("web/error.html", {"heading": heading, "message": message, "kind": KIND_SYSTEM})
        return HttpResponse(body, status=500)


# trace: ADDR-002, ADDR-008
def permission_denied(request, exception=None):
    if _is_api(request):
        return api_error_json(ErrorCode.PERMISSION_DENIED)
    return render_error(request, KIND_PERMISSION)


# trace: ADDR-002, ADDR-008
def bad_request(request, exception=None):
    if _is_api(request):
        return api_error_json(ErrorCode.VALIDATION_ERROR)
    return render_error(request, KIND_SYSTEM, status=400)


# trace: ADDR-002, ADDR-008
def csrf_failure(request, reason=""):
    """CSRF 検証の失敗。データを変更せず、内部情報なしで通知する（ADDR-002）。/api 配下は JSON（ADDR-008）。"""
    if _is_api(request):
        return api_error_json(ErrorCode.PERMISSION_DENIED)
    return render_error(request, KIND_SYSTEM, status=403)
