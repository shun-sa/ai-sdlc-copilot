# trace: ADDR-015, ENT-001
"""利用者（ENT-001）を Django 認証基盤の利用者モデルとして実装する（ADDR-015）。

正規化後のメールアドレスを USERNAME_FIELD、パスワードは set_password による Django 標準のソルト付きハッシュ。
PermissionsMixin・is_staff・is_superuser・last_login は持たない。利用者IDは IDENTITY（bigint）で採番する。
"""
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from accounts.choices import Role

# D-01-02「英字は小文字のみ」：英大文字（A〜Z）を含まないことを検査する。PostgreSQL の lower() は英字以外も変換するため
# 「email = lower(email)」では英字以外を含むメールアドレスが違反になる（QR-IMPL-013）。範囲指定を使わず文字を列挙する。
_ASCII_UPPER_PATTERN = "[ABCDEFGHIJKLMNOPQRSTUVWXYZ]"


# trace: ADDR-015
class UserManager(BaseUserManager):
    """利用者の検索だけを提供する（createsuperuser 等で管理者を作る手段を持たない）。"""

    use_in_migrations = False


# trace: ENT-001
class User(AbstractBaseUser):
    email = models.CharField("メールアドレス", max_length=254, unique=True)
    name = models.CharField("氏名", max_length=50)
    role = models.CharField("利用者区分", max_length=16, choices=Role.choices, default=Role.BUYER)
    registered_at = models.DateTimeField("登録日時")

    last_login = None

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    objects = UserManager()

    class Meta:
        db_table = "accounts_user"
        verbose_name = "利用者"
        constraints = [
            models.CheckConstraint(condition=models.Q(role__in=Role.values), name="accounts_user_role_valid"),
            models.CheckConstraint(condition=~models.Q(email__regex=_ASCII_UPPER_PATTERN),
                                   name="accounts_user_email_lowercase"),
        ]

    def __str__(self):
        return f"User({self.pk})"

    @property
    def is_buyer(self):
        return self.role == Role.BUYER

    @property
    def is_admin(self):
        return self.role == Role.ADMIN
