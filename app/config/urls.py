# trace: ADDR-008, ADDR-007, ADDR-013
"""URL 定義。Web API は /api（管理者は /api/admin）、画面はそれ以外（ADDR-008）。

Django 管理サイト・DRF のブラウザ表示 API は組み込まない（ADDR-013）。
"""
from django.urls import include, path

urlpatterns = [
    path("api/", include("accounts.urls")),
    path("api/", include("catalog.urls")),
    path("api/", include("cart.urls")),
    path("api/", include("orders.urls")),
    path("", include("web.urls")),
]

handler400 = "web.errors.bad_request"
handler403 = "web.errors.permission_denied"
handler404 = "web.errors.page_not_found"
handler500 = "web.errors.server_error"
