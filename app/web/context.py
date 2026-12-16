# trace: ADDR-007, ADDR-001
"""全画面の共通表示（UI-05・UI-06）のための値。氏名は FR-004（ログイン利用者情報照会）の結果を使う。"""
from accounts import services as accounts
from accounts.choices import Role
from cart import services as cart
from common.errors import AuthenticationRequired


# trace: ADDR-007, ADDR-001
def common_header(request):
    user = getattr(request, "user", None)
    if request.path.startswith("/api/") or user is None or not user.is_authenticated:
        return {"header_user": None, "header_is_admin": False, "header_cart_quantity": None}
    try:
        profile = accounts.get_profile(user.pk)
    except AuthenticationRequired:
        return {"header_user": None, "header_is_admin": False, "header_cart_quantity": None}
    quantity = cart.header_total_quantity(profile.pk) if profile.role == Role.BUYER else None
    return {"header_user": profile, "header_is_admin": profile.role == Role.ADMIN, "header_cart_quantity": quantity}
