# trace: FR-011, FR-040, NFR-SC-04, ADDR-008
"""商品検索・在庫単位一覧の検索条件の使用できない文字の単体テスト（一時DBコンテナ）。

期待値の根拠：NFR-SC-04（全外部入力を型・桁数・値域・形式で検証し、データベースの操作のエラーを起こさない）、
FR-011（キーワード）、FR-040（SKU・商品名・仕入先の検索条件）、ADDR-008（VALIDATION_ERROR の details は項目名 field と
理由 reason）。理由の文言は SR-IMPL-006 の修正仕様（SDLC Orchestrator の指示）による。
"""
import pytest

from catalog import services
from common.errors import ValidationFailed
from common.tests.unit._helpers import bearer, make_admin

pytestmark = pytest.mark.django_db

UNUSABLE_REASON = "使用できない文字（NUL 文字または不正な文字コード）が含まれています。"


# trace: FR-011, NFR-SC-04, ADDR-008
@pytest.mark.parametrize("keyword", ["\x00", "マグ\x00", "\ud800", " マグ\udfff "])
def test_search_keyword_with_unusable_characters_is_rejected(keyword):
    with pytest.raises(ValidationFailed) as error:
        services.search_products(keyword=keyword)
    assert error.value.details == [{"field": "keyword", "reason": UNUSABLE_REASON}]


# trace: FR-040, NFR-SC-04, ADDR-008
def test_admin_sku_filters_with_unusable_characters_are_rejected():
    admin = make_admin()
    with pytest.raises(ValidationFailed) as error:
        services.list_skus_for_admin(user_id=admin.pk, sku="SKU\x00", product_name="\udfff", supplier_code="\x00")
    reasons = {item["field"]: item["reason"] for item in error.value.details}
    assert set(reasons) == {"sku", "product_name", "supplier_code"}
    assert reasons["sku"] == UNUSABLE_REASON and reasons["product_name"] == UNUSABLE_REASON


# trace: FR-040, NFR-SC-04, ADDR-008
def test_admin_skus_api_with_nul_is_validation_error(client):
    header, _ = bearer(make_admin())
    response = client.get("/api/admin/skus", {"sku": "\x00"}, HTTP_AUTHORIZATION=header)
    assert response.status_code == 400
    assert response.json()["error"]["details"] == [{"field": "sku", "reason": UNUSABLE_REASON}]
