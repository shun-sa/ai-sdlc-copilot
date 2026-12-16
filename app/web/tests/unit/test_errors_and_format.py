# trace: NFR-SC-10, NFR-LG-02, NFR-EN-04, FR-004, NFR-SC-06, ADDR-002, ADDR-008, ADDR-009, ADDR-010, ADDR-007, ADDR-011
"""SCR-901・フレームワーク由来のエラー応答（web.errors）、共通表示（web.context）、表示規約フィルタ（mc_format）の単体テスト。

期待値の根拠：NFR-SC-10（内部情報を含めず利用者向けの文言のみ）、NFR-LG-02（税込価格の表示）、NFR-EN-04（日本時間で表示）、
FR-004（共通表示の氏名はログイン利用者情報照会の結果）、Security 申し送り（handler500 のフォールバックは SCR-901・500 で
利用者情報を含まない）。
"""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import Client, RequestFactory

from common.tests.unit._helpers import BASE_TIME, make_admin, make_sku, make_user
from web import context, errors, screen
from web.templatetags import mc_format

pytestmark = pytest.mark.django_db


# trace: NFR-SC-10, ADDR-008
def _request(path, user=None):
    request = RequestFactory().get(path)
    request.user = user or AnonymousUser()
    return request


# trace: NFR-SC-10, ADDR-002
def test_screen_not_found_is_scr901(client):
    response = client.get("/no-such-page")
    assert response.status_code == 404
    assert "お探しのページ・データが見つかりません" in response.content.decode("utf-8")


# trace: NFR-SC-10, ADDR-008
def test_permission_denied_and_bad_request_handlers():
    assert errors.permission_denied(_request("/api/x")).status_code == 403
    assert b"PERMISSION_DENIED" in errors.permission_denied(_request("/api/x")).content
    assert errors.permission_denied(_request("/x")).status_code == 403
    assert b"VALIDATION_ERROR" in errors.bad_request(_request("/api/x")).content
    assert errors.bad_request(_request("/x")).status_code == 400
    assert errors.csrf_failure(_request("/api/x")).status_code == 403
    assert b"PERMISSION_DENIED" in errors.csrf_failure(_request("/api/x")).content
    assert errors.server_error(_request("/api/x")).status_code == 500


# trace: NFR-SC-10, ADDR-008
def test_disallowed_host_is_rejected_without_details():
    response = Client(raise_request_exception=False).get("/api/categories", HTTP_HOST="evil.example")
    assert response.status_code == 400
    assert b"evil.example" not in response.content


# trace: NFR-SC-10, NFR-SC-06, ADDR-010
def test_server_error_fallback_when_common_header_fails():
    user = make_user(name="漏洩 しない")
    request = _request("/cart", user)
    with mock.patch.object(errors, "render_error", side_effect=RuntimeError("db down")):
        response = errors.server_error(request)
    body = response.content.decode("utf-8")
    assert response.status_code == 500
    assert "システムエラーが発生しました" in body
    assert "漏洩 しない" not in body and "db down" not in body


# trace: NFR-SC-10, ADDR-002
def test_server_error_regular_page_for_screen():
    response = errors.server_error(_request("/x"))
    assert response.status_code == 500
    assert "時間をおいて再度操作してください。" in response.content.decode("utf-8")


# trace: FR-004, ADDR-007
def test_common_header_values():
    assert context.common_header(_request("/")) == {"header_user": None, "header_is_admin": False,
                                                   "header_cart_quantity": None}
    buyer = make_user(name="表示 名")
    values = context.common_header(_request("/", buyer))
    assert values["header_user"].name == "表示 名" and values["header_cart_quantity"] == 0
    admin = make_admin()
    admin_values = context.common_header(_request("/", admin))
    assert admin_values["header_is_admin"] is True and admin_values["header_cart_quantity"] is None
    assert context.common_header(_request("/api/cart", buyer))["header_user"] is None
    ghost = SimpleNamespace(pk=999999, is_authenticated=True)
    assert context.common_header(_request("/", ghost))["header_user"] is None


# trace: FR-004, ADDR-002, ADDR-011
def test_view_detecting_deleted_user_logs_out_and_redirects(test_support):
    test_support.set_now(BASE_TIME)
    user = make_user()
    client = Client()
    client.force_login(user)
    from common.errors import AuthenticationRequired
    from cart import services as cart

    with mock.patch.object(cart, "view_cart", side_effect=AuthenticationRequired()):
        response = client.get("/cart")
    assert response.status_code == 302 and response["Location"] == "/login?next=/cart"
    assert client.get("/cart").status_code == 302


# trace: FR-004, ADDR-007
def test_screen_decorator_maps_permission_error():
    from common.errors import PermissionDeniedError

    @screen.screen("x.test")
    def view(request):
        raise PermissionDeniedError()

    request = _request("/x")
    from django.contrib.messages.storage.fallback import FallbackStorage

    request.session = {}
    request._messages = FallbackStorage(request)
    response = view(request)
    assert response.status_code == 403
    assert request.mc_error_code == "PERMISSION_DENIED"
    assert view.mc_action == "x.test"


# trace: NFR-LG-02, NFR-EN-04, ADDR-009
def test_format_filters():
    assert mc_format.yen(1234567) == "1,234,567円"
    assert mc_format.yen(None) == "－"
    assert mc_format.price_pair(1000) == "1,100円（税込）／1,000円（税抜）"
    assert mc_format.datetime_jp(datetime(2027, 4, 1, 1, 2, tzinfo=timezone.utc)) == "2027/04/01 10:02"
    assert mc_format.datetime_jp(None) == "－"
    assert mc_format.status_label("paid") == "支払済"
    assert mc_format.status_label(None) == "－"
    assert mc_format.payment_label("declined") == "否認"
    assert mc_format.discount_label("percentage") == "定率"
    assert mc_format.role_label("admin") == "管理者"
    assert mc_format.prefecture_label("13") == "東京都"
    assert mc_format.prefecture_label("99") == "99"
    assert mc_format.inapplicable_label("expired") == "有効期間が終了しています"
    assert mc_format.discount_text(SimpleNamespace(discount_type="percentage", discount_value=10)) == "10%引き"
    assert mc_format.discount_text(SimpleNamespace(discount_type="fixed_amount", discount_value=1000)) == "1,000円引き"
    assert mc_format.discount_text(None) == "－"
    assert mc_format.postal("1234567") == "123-4567"
    assert mc_format.postal("") == "－"
    assert mc_format.dash(None) == "－" and mc_format.dash("") == "－" and mc_format.dash("a") == "a"
    assert mc_format.field_errors({"a": ["x"]}, "a") == ["x"] and mc_format.field_errors(None, "a") == []
    assert mc_format.get_item({"k": "v"}, "k") == "v" and mc_format.get_item(None, "k") == ""


# trace: NFR-LG-02, ADDR-009
def test_cart_page_prices_render(test_support):
    test_support.set_now(BASE_TIME)
    user = make_user()
    client = Client()
    client.force_login(user)
    from cart import services as cart

    cart.add_item(user.pk, sku_id=make_sku(price=1000).pk, quantity=1)
    text = client.get("/cart").content.decode("utf-8")
    assert "1,000円" in text and "1,650円" in text
