# trace: ADDR-001
"""Web API 専用の Bearer 認証クラス（ADDR-001）。

Authorization ヘッダーなしは未ログイン（None）、形式不正・レコードなし・識別印なし・利用者不在・期限到達は
すべて AuthenticationFailed（AUTHENTICATION_REQUIRED、401）とし、理由を応答で区別しない。
Cookie（画面のセッション）による認証は受け付けない。認証不要の API ではこのクラスを適用しない。
"""
from rest_framework import authentication, exceptions

from accounts import tokens
from accounts.models import User
from common import clock

_SCHEME = b"bearer"


class BearerTokenAuthentication(authentication.BaseAuthentication):
    def authenticate(self, request):
        header = authentication.get_authorization_header(request)
        if not header:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0].lower() != _SCHEME:
            raise exceptions.AuthenticationFailed()
        try:
            token = parts[1].decode("ascii")
        except UnicodeDecodeError:
            raise exceptions.AuthenticationFailed() from None
        user_id = tokens.resolve(token, clock.now())
        if user_id is None:
            raise exceptions.AuthenticationFailed()
        user = User.objects.filter(pk=user_id).first()
        if user is None:
            raise exceptions.AuthenticationFailed()
        return user, token

    def authenticate_header(self, request):
        return 'Bearer realm="api"'
