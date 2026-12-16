# trace: ADDR-008
"""会員・認証の API ルーティング（/api/auth/...）。"""
from django.urls import path

from accounts import api

urlpatterns = [
    path("auth/register", api.RegisterView.as_view(), name="api-auth-register"),
    path("auth/login", api.LoginView.as_view(), name="api-auth-login"),
    path("auth/logout", api.LogoutView.as_view(), name="api-auth-logout"),
    path("auth/me", api.MeView.as_view(), name="api-auth-me"),
]
