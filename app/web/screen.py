# trace: ADDR-002, ADDR-007, ADDR-010
"""画面層の共通処理（ADDR-002：ログイン誘導・戻り先の制限、ADDR-007：①認証・②権限の判定、ADDR-010：LOG-01）。

画面は業務判定・入力判定をせず、各アプリの services を呼び出す（CMN-34）。
"""
from functools import wraps
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

from common import values
from common.errors import AuthenticationRequired, ErrorCode, NotFoundError, PermissionDeniedError
from common.middleware import ACTION_ATTRIBUTE, note_error_code
from web import errors as error_pages

LOGIN_PATH = "/login"
LOGIN_REQUIRED_MESSAGE = "ログインが必要です。ログインしていないか、30分間操作がなかったためログインが切れています。"
RETURN_TO_FIELD = "return_to"
_EXCLUDED_RETURN_PREFIXES = ("/login", "/logout", "/api/")


# trace: ADDR-002
def safe_return_path(request, candidate):
    """戻り先は自サイト内の相対パスだけを採用する（ADDR-002）。それ以外は None。"""
    if not isinstance(candidate, str) or not candidate or values.has_unusable_characters(candidate):
        return None
    if not candidate.startswith("/") or candidate.startswith("//") or "\\" in candidate:
        return None
    if not url_has_allowed_host_and_scheme(candidate, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        return None
    if candidate.startswith(_EXCLUDED_RETURN_PREFIXES):
        return None
    return candidate


# trace: ADDR-002
def redirect_to_login(request):
    """SCR-004 へ誘導する。GET は要求パス、POST はフォームを表示した画面のパスを戻り先とし、POST を再実行しない。"""
    if request.method == "GET":
        target = safe_return_path(request, request.get_full_path())
    else:
        target = safe_return_path(request, request.POST.get(RETURN_TO_FIELD))
    messages.info(request, LOGIN_REQUIRED_MESSAGE)
    if target:
        return redirect(f"{LOGIN_PATH}?next={quote(target, safe='/')}")
    return redirect(LOGIN_PATH)


# trace: ADDR-002, ADDR-007, ADDR-010
def screen(action, *, login=False, roles=()):
    """画面ビューの共通処理：①認証 → ②権限 の判定、対象なし・権限なしの SCR-901 表示、LOG-01 の処理名と結果の付与。

    LOG-01 の開始・終了の出力は共通ミドルウェア（common.middleware）が行う（ADDR-010）。
    """

    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            code = None
            if login and not request.user.is_authenticated:
                response = redirect_to_login(request)
                code = ErrorCode.AUTHENTICATION_REQUIRED
            elif login and roles and request.user.role not in roles:
                response = error_pages.render_error(request, error_pages.KIND_PERMISSION)
                code = ErrorCode.PERMISSION_DENIED
            else:
                try:
                    response = view(request, *args, **kwargs)
                except AuthenticationRequired:
                    # 初期化指定の投入で利用者が削除された等。当該セッションを破棄してから誘導する（ADDR-002）。
                    logout(request)
                    response = redirect_to_login(request)
                    code = ErrorCode.AUTHENTICATION_REQUIRED
                except NotFoundError:
                    response = error_pages.render_error(request, error_pages.KIND_NOT_FOUND)
                    code = ErrorCode.NOT_FOUND
                except PermissionDeniedError:
                    response = error_pages.render_error(request, error_pages.KIND_PERMISSION)
                    code = ErrorCode.PERMISSION_DENIED
            if code:
                note_error_code(request, code)
            return response

        setattr(wrapped, ACTION_ATTRIBUTE, action)
        return wrapped

    return decorator


# trace: ADDR-007
def note_error(request, error):
    """画面で業務エラー・入力エラーを表示する場合に、LOG-01 のエラーの種類として記録する。"""
    note_error_code(request, error.code)


# trace: ADDR-007
def form_value(request, name):
    """フォームの値（未加工の文字列）。"""
    return request.POST.get(name)


# trace: ADDR-007
def form_int(value):
    """フォームの数値欄の文字列を JSON 値と同じ形へ変換する（前後空白除去後に半角数字だけなら整数、それ以外は文字列のまま）。

    数値としての妥当性の判定は services が行う。
    """
    if value is None:
        return None
    stripped = value.strip()
    if stripped == "":
        return None
    if stripped.isascii() and stripped.isdigit():
        return values.decimal_int(stripped)
    return stripped


# trace: ADDR-007
def field_error_map(details):
    result = {}
    for item in details:
        result.setdefault(item["field"], []).append(item["reason"])
    return result
