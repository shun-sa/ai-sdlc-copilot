# trace: ADDR-006
"""単体テスト共通の試験データ作成部品（架空データのみ。Production Data・固定レコードに依存しない）。

各テストは pytest-django の一時DB（test_<POSTGRES_DB>）上で、このモジュールの関数により必要なデータだけを作成する。
"""
from datetime import datetime, timedelta

from accounts import tokens
from accounts.choices import Role
from accounts.models import User
from catalog.choices import DiscountType
from catalog.models import Category, Coupon, Product, ProductCategory, Sku, Supplier
from common.clock import JST

PASSWORD = "Passw0rd123"
BASE_TIME = datetime(2027, 4, 1, 10, 0, 0, tzinfo=JST)

_counter = {"value": 0}


def _next():
    _counter["value"] += 1
    return _counter["value"]


def make_user(email=None, *, password=PASSWORD, name="試験 太郎", role=Role.BUYER, registered_at=BASE_TIME):
    email = email or f"user{_next()}@example.com"
    user = User(email=email, name=name, role=role, registered_at=registered_at)
    user.set_password(password)
    user.save()
    return user


def make_admin(email=None, **kwargs):
    kwargs.setdefault("name", "試験 管理者")
    return make_user(email or f"admin{_next()}@example.com", role=Role.ADMIN, **kwargs)


def bearer(user, at=BASE_TIME):
    """Web API のログイン状態（ADDR-001）を発行し、(Authorization ヘッダー値, トークン) を返す。"""
    token, _ = tokens.issue(user.pk, at)
    return f"Bearer {token}", token


def make_supplier(code=None, name="架空仕入先"):
    return Supplier.objects.create(code=code or f"SUP-{_next():03d}", name=name)


def make_category(code=None, name=None, *, parent=None, display_order=0):
    number = _next()
    return Category.objects.create(
        code=code or f"cat-{number}", name=name or f"分類{number}", parent=parent,
        depth=(parent.depth + 1) if parent else 1, display_order=display_order,
    )


def make_product(name=None, *, code=None, description="", published=True, registered_at=BASE_TIME, categories=()):
    number = _next()
    product = Product.objects.create(code=code or f"PRD-{number}", name=name or f"商品{number}", description=description,
                                     is_published=published, registered_at=registered_at)
    for category in categories:
        ProductCategory.objects.create(product=product, category=category)
    return product


def make_sku(product=None, *, price=1000, stock=10, sku=None, spec_name="標準", supplier=None):
    product = product or make_product()
    supplier = supplier or make_supplier()
    return Sku.objects.create(product=product, supplier=supplier, sku=sku or f"SKU-{_next():04d}", spec_name=spec_name,
                              price=price, stock_quantity=stock, updated_at=BASE_TIME)


def make_coupon(code=None, *, discount_type=DiscountType.FIXED_AMOUNT, value=500, minimum=0,
                valid_from=BASE_TIME - timedelta(days=30), valid_to=BASE_TIME + timedelta(days=30), name="試験クーポン"):
    return Coupon.objects.create(code=code or f"CPN{_next()}", name=name, discount_type=discount_type,
                                 discount_value=value, min_purchase_amount=minimum, valid_from=valid_from,
                                 valid_to=valid_to)


def shipping(**overrides):
    payload = {
        "recipient_name": "試験 花子",
        "postal_code": "123-4567",
        "prefecture": "13",
        "address1": "架空区架空町1-2-3",
        "address2": "架空ビル101",
        "phone_number": "03-1234-5678",
    }
    payload.update(overrides)
    return payload


def log_events(caplog, log_type=None):
    """caplog が捕捉した MiniCommerce の JSON ログ事象（ADDR-010 の mc_event）。"""
    events = [getattr(record, "mc_event", None) for record in caplog.records]
    events = [event for event in events if isinstance(event, dict)]
    if log_type is not None:
        events = [event for event in events if event.get("log_type") == log_type]
    return events
