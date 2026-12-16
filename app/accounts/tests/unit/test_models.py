# trace: FR-001, FR-060, ADDR-015
"""利用者（ENT-001、accounts.models.User）の DB 検査制約の単体テスト（一時DBコンテナ）。

pytest-django が Production の migration（accounts 0001・0002_email_constraint_ascii_upper）を適用した試験DBで、
検査制約 accounts_user_email_lowercase を直接確認する。期待値は D-01-02「英字は小文字のみ」（FR-001 の会員登録・
FR-060 の初期データ一括投入が設定するメールアドレス）から導出する。英字は A〜Z／a〜z であり、英字でない文字は対象外。
"""
import pytest
from django.db import IntegrityError, transaction

from accounts.models import User
from common.tests.unit._helpers import make_user

pytestmark = pytest.mark.django_db


# trace: FR-001, FR-060, ADDR-015
@pytest.mark.parametrize(
    "email",
    ["A@example.com", "Z@example.com", "hanako.Sato@example.com", "taro@EXAMPLE.COM"],
)
def test_email_check_constraint_rejects_english_uppercase_letters_boundary(email):
    # D-01-02：英大文字（範囲の両端 A・Z を含む）を含むメールアドレスは DB でも保存できない
    with pytest.raises(IntegrityError) as error:
        with transaction.atomic():
            make_user(email)
    assert "accounts_user_email_lowercase" in str(error.value)
    assert not User.objects.exists()


# trace: FR-001, FR-060, ADDR-015
@pytest.mark.parametrize(
    "email",
    [
        "a@example.com",
        "z@example.com",
        "x@[192.0.2.1]",  # A の直前（@ U+0040）・Z の直後（[ U+005B）の文字は英字ではない
        "\u212aaro@example.com",  # ケルビン記号（PostgreSQL の lower() では「k」になる）
        "\u0130x@example.com",  # 点付き I
        "\u00c9mile@example.com",  # ラテン文字の大文字（英字 A〜Z ではない）
        "\uff21@example.com",  # 全角 A
    ],
)
def test_email_check_constraint_boundary_allows_lowercase_and_letters_outside_a_to_z(email):
    # D-01-02 の「英字は小文字のみ」は英字（A〜Z）だけを制約する。英字でない文字を含むメールアドレスは保存できる
    # （QR-IMPL-013／UT-DEF-001：旧制約 email = lower(email) では U+212A 等が制約違反になっていた）
    user = make_user(email)
    assert User.objects.get(pk=user.pk).email == email
