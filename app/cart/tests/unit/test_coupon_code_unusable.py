# trace: FR-024, NFR-SC-04, ADDR-008
"""クーポン適用（cart.services.apply_coupon、POST /api/cart/coupon）の使用できない文字の単体テスト（一時DBコンテナ）。

期待値の根拠：NFR-SC-04（全外部入力を型・桁数・値域・形式で検証し、データベースの操作のエラーを起こさない）、
FR-024（クーポンコードの入力エラーはカートを変更しない）、ADDR-008（VALIDATION_ERROR の details は項目名 field と
理由 reason）。理由の文言は SR-IMPL-006 の修正仕様（SDLC Orchestrator の指示）による。
"""
import pytest

from cart import services as cart
from common.errors import ValidationFailed
from common.tests.unit._helpers import BASE_TIME, bearer, make_coupon, make_sku, make_user

pytestmark = pytest.mark.django_db

UNUSABLE_REASON = "使用できない文字（NUL 文字または不正な文字コード）が含まれています。"


# trace: FR-024, ADDR-008
def _buyer_with_item(test_support):
    test_support.set_now(BASE_TIME)
    buyer = make_user()
    make_coupon("WELCOME")
    cart.add_item(buyer.pk, sku_id=make_sku().pk, quantity=1)
    return buyer


# trace: FR-024, NFR-SC-04, ADDR-008
@pytest.mark.parametrize("code", ["WELCOME\x00", "\x00", "\ud800WELCOME"])
def test_apply_coupon_code_with_unusable_characters_is_rejected(test_support, code):
    buyer = _buyer_with_item(test_support)
    with pytest.raises(ValidationFailed) as error:
        cart.apply_coupon(buyer.pk, coupon_code=code)
    assert error.value.details == [{"field": "coupon_code", "reason": UNUSABLE_REASON}]
    assert cart.find_active_cart(buyer.pk).coupon_id is None


# trace: FR-024, NFR-SC-04, ADDR-008
def test_apply_coupon_api_with_escaped_nul_is_validation_error(client, test_support):
    buyer = _buyer_with_item(test_support)
    header, _ = bearer(buyer, BASE_TIME)
    response = client.post("/api/cart/coupon", data='{"coupon_code": "WELCOME\\u0000"}',
                           content_type="application/json", HTTP_AUTHORIZATION=header)
    assert response.status_code == 400
    assert response.json()["error"]["details"] == [{"field": "coupon_code", "reason": UNUSABLE_REASON}]
    assert cart.find_active_cart(buyer.pk).coupon_id is None
