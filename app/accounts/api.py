# trace: ADDR-008, ADDR-001, ADDR-015
"""会員・認証の Web API（FR-001〜FR-004。ADDR-008 4章・5章）。

認証不要の API（FR-001、FR-002）は Bearer 認証クラスを適用せず Authorization ヘッダーを解釈しない（ADDR-001）。
"""
from rest_framework import status
from rest_framework.response import Response

from accounts import services, tokens
from common import values
from common.api import ApiView, json_body


# trace: ADDR-008
def user_payload(user):
    """利用者表現（user_id・email・name・role）。パスワード・パスワードハッシュを含めない。"""
    return {"user_id": user.pk, "email": user.email, "name": user.name, "role": user.role}


# trace: ADDR-008, ADDR-015
class RegisterView(ApiView):
    """POST /api/auth/register（FR-001、201）。"""

    authentication_classes = []
    action_name = "auth.register"

    def post(self, request):
        body = json_body(request)
        user = services.register(
            email=body.get("email"),
            password=body.get("password"),
            password_confirmation=body.get("password_confirmation"),
            name=body.get("name"),
        )
        payload = user_payload(user)
        payload["registered_at"] = values.iso_datetime(user.registered_at)
        return Response(payload, status=status.HTTP_201_CREATED)


# trace: ADDR-008, ADDR-001
class LoginView(ApiView):
    """POST /api/auth/login（FR-002、200）。ログインのたびに新しいトークンを発行する（多重ログイン可）。"""

    authentication_classes = []
    action_name = "auth.login"

    def post(self, request):
        body = json_body(request)
        user, issued = services.login(
            email=body.get("email"),
            password=body.get("password"),
            start_session=lambda account, logged_in_at: tokens.issue(account.pk, logged_in_at),
        )
        token, expires_at = issued
        return Response({"token": token, "expires_at": values.iso_datetime(expires_at), "user": user_payload(user)})


# trace: ADDR-008, ADDR-001
class LogoutView(ApiView):
    """POST /api/auth/logout（FR-003、204 本文なし）。要求に使われたトークンだけを無効化する。"""

    action_name = "auth.logout"

    def post(self, request):
        user = self.require_user(request)
        services.logout_api(user_id=user.pk, token=request.auth)
        return Response(status=status.HTTP_204_NO_CONTENT)


# trace: ADDR-008, ADDR-001
class MeView(ApiView):
    """GET /api/auth/me（FR-004）。"""

    action_name = "auth.me"

    def get(self, request):
        user = self.require_user(request)
        return Response(user_payload(services.get_profile(user.pk)))
