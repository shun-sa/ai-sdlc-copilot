# trace: ADDR-002, ADDR-008, ADDR-015, ADDR-014
"""会員登録（SCR-003）・ログイン（SCR-004）・ログアウトの画面（FR-001〜FR-003）。

ログイン成功時は django.contrib.auth.login() でセッションキーを再生成する（固定化防止。ADDR-002）。
CSRF 保護は未ログイン画面を含む全画面の POST に適用する（ADDR-002）。
"""
from django.contrib import messages
from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from accounts import services as accounts
from accounts.choices import Role
from accounts.middleware import mark_seen
from common.errors import AuthenticationRequired, BusinessError, InvalidCredentials, ValidationFailed
from web.screen import field_error_map, form_value, note_error, safe_return_path, screen

BUYER_HOME = "/"
ADMIN_HOME = "/admin/orders"


# trace: ADDR-015, ADDR-008
@require_http_methods(["GET", "POST"])
@screen("web.register")
def register(request):
    """SCR-003 会員登録（FR-001）。成功時は SCR-004 へ遷移し、自動ログインしない。"""
    form = {"email": "", "name": ""}
    errors = {}
    error_message = None
    if request.method == "POST":
        form = {"email": form_value(request, "email") or "", "name": form_value(request, "name") or ""}
        try:
            accounts.register(email=form_value(request, "email"), password=form_value(request, "password"),
                              password_confirmation=form_value(request, "password_confirmation"),
                              name=form_value(request, "name"))
        except ValidationFailed as error:
            note_error(request, error)
            errors = field_error_map(error.details)
        except BusinessError as error:
            # 業務エラーは画面上部のメッセージ領域（UI-08）に表示する（UI-29）。
            note_error(request, error)
            error_message = "このメールアドレスは既に登録されています。"
        else:
            messages.success(request, "会員登録が完了しました。ログインしてください。")
            return redirect("web:login")
    return render(request, "web/register.html", {"form": form, "field_errors": errors,
                                                 "error_message": error_message})


# trace: ADDR-002, ADDR-015
@require_http_methods(["GET", "POST"])
@screen("web.login")
def login(request):
    """SCR-004 ログイン（FR-002）。戻り先は自サイト内の相対パスだけ（ADDR-002）。"""
    next_path = safe_return_path(request, request.POST.get("next") if request.method == "POST"
                                 else request.GET.get("next"))
    form = {"email": ""}
    errors = {}
    error_message = None
    if request.method == "POST":
        form = {"email": form_value(request, "email") or ""}

        def start_session(user, logged_in_at):
            django_login(request, user)
            mark_seen(request)
            return None

        try:
            user, _ = accounts.login(email=form_value(request, "email"), password=form_value(request, "password"),
                                     start_session=start_session)
        except ValidationFailed as error:
            note_error(request, error)
            errors = field_error_map(error.details)
        except InvalidCredentials as error:
            note_error(request, error)
            error_message = "メールアドレスまたはパスワードが正しくありません。"
        else:
            if next_path:
                return redirect(next_path)
            return redirect(ADMIN_HOME if user.role == Role.ADMIN else BUYER_HOME)
    return render(request, "web/login.html", {
        "form": form, "field_errors": errors, "error_message": error_message, "next_path": next_path or "",
    })


# trace: ADDR-002, ADDR-014
@require_POST
@screen("web.logout", login=True)
def logout(request):
    """共通表示の「ログアウト」（FR-003）。当該セッションだけを破棄し、SCR-001 へ遷移する。"""
    try:
        accounts.logout_screen(user_id=request.user.pk, session_key=request.session.session_key)
    except AuthenticationRequired:
        django_logout(request)
        raise
    django_logout(request)
    messages.success(request, "ログアウトしました。")
    return redirect(BUYER_HOME)
