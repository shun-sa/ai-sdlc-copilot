# trace: ADDR-011, ADDR-012, ADDR-009, ADDR-010, ADDR-015, FILE-001, ENT-001, ENT-002, ENT-003, ENT-004, ENT-005, ENT-006, ENT-007, ENT-015
"""初期データ一括投入（FR-060、FILE-001、ADDR-011）。

- 検証・削除・登録・成功の監査ログを、固定キーの排他勧告ロック付きの1トランザクションで行う。
- 違反・障害で終了する場合はトランザクションを取り消した後に、別トランザクションで失敗の監査ログ1件だけを記録する。
- 初期化指定（--reset）は設定 INITIAL_DATA_RESET_ALLOWED が真の環境でだけ受け付ける。
- BOM で始まるファイルは E-060-03（記載形式の誤り）。UTF-8 として厳密に復号できない場合も E-060-03（文字コードの誤り）。
- 各データは定義ファイルの記載順に登録し、識別子の昇順が記載順と一致するようにする。採番は巻き戻さない（ADDR-012）。
- 結果通知・ログに項目の値（パスワード・メールアドレス・氏名を含む）を出さない（NFR-SC-06）。
"""
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.contrib.sessions.models import Session
from django.db import DatabaseError, IntegrityError, connection, transaction

from accounts.choices import Role
from accounts.models import User
from accounts.services import email_problem, name_problem, normalize_email, password_problems
from audit import services as audit
from audit.choices import AuditResult, EventType
from cart.models import Cart, CartItem
from catalog.choices import DiscountType
from catalog.models import Category, Coupon, Product, ProductCategory, Sku, Supplier
from common import clock, jsonlog, values
from common.clock import JST
from common.locking import acquire_exclusive
from orders.models import Order, OrderItem, OrderStatusHistory, PaymentRecord, ShippingAddress

JOB_NAME = "initial_data_load"
DATASETS = ("users", "suppliers", "categories", "products", "skus", "coupons")
DATASET_LABELS = {
    "users": "利用者",
    "suppliers": "仕入先",
    "categories": "商品分類",
    "products": "商品",
    "skus": "在庫単位",
    "coupons": "クーポン",
}
COUNT_KEYS = ("users", "suppliers", "categories", "products", "product_categories", "skus", "coupons")
COUNT_LABELS = {
    "users": "利用者",
    "suppliers": "仕入先",
    "categories": "商品分類",
    "products": "商品",
    "product_categories": "商品分類所属",
    "skus": "在庫単位",
    "coupons": "クーポン",
}
FIELDS = {
    "users": ("email", "password", "name", "role"),
    "suppliers": ("code", "name"),
    "categories": ("code", "name", "parent_code", "display_order"),
    "products": ("code", "name", "description", "is_published", "category_codes", "registered_at"),
    "skus": ("sku", "product_code", "supplier_code", "spec_name", "price", "stock_quantity"),
    "coupons": ("code", "name", "discount_type", "discount_value", "min_purchase_amount", "valid_from", "valid_to"),
}

E_ARGUMENTS = "E-060-01"
E_NOT_FOUND = "E-060-02"
E_FORMAT = "E-060-03"
E_VALUE = "E-060-04"
E_INTEGRITY = "E-060-05"
E_SYSTEM = "E-060-06"

MAX_CATEGORY_DEPTH = 3
_UTF8_BOM = b"\xef\xbb\xbf"
_UPPER_CODE = re.compile(r"[A-Z0-9-]+")
_LOWER_CODE = re.compile(r"[a-z0-9-]+")
_DATETIME_FORMAT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?\+09:00")

_MISSING = object()


# trace: FILE-001
@dataclass(frozen=True)
class Violation:
    dataset: str
    row: int | None
    field: str | None
    reason: str
    kind: str  # "value"（E-060-04）または "integrity"（E-060-05）

    def as_log(self):
        return {"dataset": self.dataset, "row": self.row, "field": self.field, "reason": self.reason}


# trace: FILE-001, ADDR-011
@dataclass
class LoadOutcome:
    success: bool
    error_id: str | None
    message: str
    counts: dict = field(default_factory=dict)
    violations: list = field(default_factory=list)

    @property
    def exit_code(self):
        return 0 if self.success else 1


# trace: FILE-001, ADDR-011
class LoadFailure(Exception):
    def __init__(self, error_id, message, violations=()):
        super().__init__(error_id)
        self.error_id = error_id
        self.message = message
        self.violations = list(violations)


# trace: FILE-001
def _zero_counts():
    return {key: 0 for key in COUNT_KEYS}


# trace: FILE-001, ADDR-011
def read_document(path_text):
    """定義ファイルを読み込み、UTF-8（BOMなし）の JSON として解釈する（E-060-02、E-060-03）。"""
    path = Path(path_text)
    try:
        if not path.is_file():
            raise LoadFailure(E_NOT_FOUND, f"定義ファイルが見つからない、または読み込めません（指定された定義ファイル：{path_text}）。")
        raw = path.read_bytes()
    except OSError:
        raise LoadFailure(E_NOT_FOUND,
                          f"定義ファイルが見つからない、または読み込めません（指定された定義ファイル：{path_text}）。") from None
    if raw.startswith(_UTF8_BOM):
        raise LoadFailure(E_FORMAT, "定義ファイルを解釈できません（理由：記載形式の誤り。BOM付きのファイルは受け付けません）。")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise LoadFailure(E_FORMAT, "定義ファイルを解釈できません（理由：文字コードの誤り。UTF-8で作成してください）。") from None

    def reject_constant(name):
        raise ValueError(name)

    try:
        document = json.loads(text, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        # 入れ子が深すぎて解析できない JSON も記載形式の誤りとする（SR-IMPL-007 と同じ扱い）。
        raise LoadFailure(E_FORMAT, "定義ファイルを解釈できません（理由：記載形式の誤り。JSONとして解釈できません）。") from None
    if not isinstance(document, dict):
        raise LoadFailure(E_FORMAT, "定義ファイルを解釈できません（理由：記載形式の誤り。ルートはJSONオブジェクトにしてください）。")
    unknown = [key for key in document if key not in DATASETS]
    if unknown:
        raise LoadFailure(E_FORMAT, "定義ファイルを解釈できません（理由：記載形式の誤り。未定義のデータ名があります）。")
    for dataset in DATASETS:
        rows = document.get(dataset, [])
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise LoadFailure(
                E_FORMAT,
                f"定義ファイルを解釈できません（理由：記載形式の誤り。{DATASET_LABELS[dataset]}はオブジェクトの配列にしてください）。",
            )
    return {dataset: document.get(dataset, []) for dataset in DATASETS}


# trace: FILE-001
class _RowReader:
    """1行の値域判定（FILE-RULE-001〜FILE-RULE-003・FILE-RULE-010）。違反は中断せず全件記録する。"""

    def __init__(self, dataset, row_no, data, violations):
        self.dataset = dataset
        self.row_no = row_no
        self.data = data
        self.violations = violations
        for key in data:
            if key not in FIELDS[dataset]:
                self.fail(key, "未定義の項目です。")

    def fail(self, key, reason):
        self.violations.append(Violation(self.dataset, self.row_no, key, reason, "value"))
        return _MISSING

    def string(self, key, *, required, max_length, min_length=1, pattern=None, pattern_reason=None, strip=True,
               nullable=False, default=None):
        if key not in self.data:
            return self.fail(key, "必須項目がありません。") if required else default
        value = self.data[key]
        if value is None:
            if nullable and not required:
                return default
            return self.fail(key, "必須項目がありません。" if required else "文字列で指定してください。")
        if not isinstance(value, str):
            return self.fail(key, "文字列で指定してください。")
        if values.has_unusable_characters(value):
            # NUL・対になっていないサロゲートは保存できないため値域の違反とする（NFR-SC-04、SR-IMPL-006）。
            return self.fail(key, values.UNUSABLE_CHARACTER_REASON)
        if strip:
            value = value.strip()
        if len(value) < min_length:
            return self.fail(key, "必須項目が未入力です。" if min_length == 1 else f"{min_length}文字以上で指定してください。")
        if len(value) > max_length:
            return self.fail(key, f"{max_length}文字以内で指定してください。")
        if pattern is not None and value and not pattern.fullmatch(value):
            return self.fail(key, pattern_reason)
        return value

    def integer(self, key, *, required, minimum, maximum, default=None):
        if key not in self.data:
            return self.fail(key, "必須項目がありません。") if required else default
        value = self.data[key]
        if isinstance(value, bool) or not isinstance(value, int):
            return self.fail(key, "整数で指定してください。")
        if not minimum <= value <= maximum:
            return self.fail(key, f"{minimum}以上{maximum}以下で指定してください。")
        return value

    def boolean(self, key, *, default):
        if key not in self.data:
            return default
        value = self.data[key]
        if not isinstance(value, bool):
            return self.fail(key, "true または false で指定してください。")
        return value

    def timestamp(self, key, *, required, nullable=False, default=None):
        if key not in self.data:
            return self.fail(key, "必須項目がありません。") if required else default
        value = self.data[key]
        if value is None and nullable and not required:
            return default
        if not isinstance(value, str) or not _DATETIME_FORMAT.fullmatch(value.strip()):
            return self.fail(key, "日時は +09:00 付きの ISO 8601 形式（例 2027-04-01T10:00:00+09:00）で指定してください。")
        try:
            parsed = datetime.fromisoformat(value.strip())
        except ValueError:
            return self.fail(key, "実在する日時を指定してください。")
        return parsed.astimezone(JST).replace(microsecond=0)

    def code_list(self, key):
        if key not in self.data:
            return []
        value = self.data[key]
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            return self.fail(key, "分類コードの配列で指定してください。")
        if any(values.has_unusable_characters(item) for item in value):
            return self.fail(key, values.UNUSABLE_CHARACTER_REASON)
        return [item.strip() for item in value]


# trace: FILE-001, ENT-001, ADDR-015
def _read_users(rows, violations):
    result = []
    for row_no, data in enumerate(rows, start=1):
        reader = _RowReader("users", row_no, data, violations)
        email = reader.string("email", required=True, max_length=10000)
        if email is not _MISSING:
            email = normalize_email(email)
            problem = email_problem(email)
            if problem:
                email = reader.fail("email", problem)
        password = reader.string("password", required=True, max_length=10000, strip=False)
        if password is not _MISSING:
            for problem in password_problems(password, email if email is not _MISSING else ""):
                password = reader.fail("password", problem)
        name = reader.string("name", required=True, max_length=10000)
        if name is not _MISSING:
            problem = name_problem(name)
            if problem:
                name = reader.fail("name", problem)
        role = reader.string("role", required=True, max_length=16, strip=True)
        if role is not _MISSING and role not in Role.values:
            role = reader.fail("role", "buyer または admin を指定してください。")
        result.append({"row": row_no, "email": email, "password": password, "name": name, "role": role})
    return result


# trace: FILE-001, ENT-002
def _read_suppliers(rows, violations):
    result = []
    for row_no, data in enumerate(rows, start=1):
        reader = _RowReader("suppliers", row_no, data, violations)
        result.append({
            "row": row_no,
            "code": reader.string("code", required=True, max_length=20, pattern=_UPPER_CODE,
                                  pattern_reason="半角英大文字・数字・ハイフンのみで指定してください。"),
            "name": reader.string("name", required=True, max_length=100),
        })
    return result


# trace: FILE-001, ENT-003
def _read_categories(rows, violations):
    result = []
    for row_no, data in enumerate(rows, start=1):
        reader = _RowReader("categories", row_no, data, violations)
        result.append({
            "row": row_no,
            "code": reader.string("code", required=True, max_length=30, pattern=_LOWER_CODE,
                                  pattern_reason="半角英小文字・数字・ハイフンのみで指定してください。"),
            "name": reader.string("name", required=True, max_length=50),
            "parent_code": reader.string("parent_code", required=False, max_length=30, nullable=True),
            "display_order": reader.integer("display_order", required=False, minimum=0, maximum=999, default=0),
        })
    return result


# trace: FILE-001, ENT-004, ENT-005
def _read_products(rows, violations, loaded_at):
    result = []
    for row_no, data in enumerate(rows, start=1):
        reader = _RowReader("products", row_no, data, violations)
        result.append({
            "row": row_no,
            "code": reader.string("code", required=True, max_length=20, pattern=_UPPER_CODE,
                                  pattern_reason="半角英大文字・数字・ハイフンのみで指定してください。"),
            "name": reader.string("name", required=True, max_length=100),
            "description": reader.string("description", required=False, max_length=2000, min_length=0, default=""),
            "is_published": reader.boolean("is_published", default=True),
            "category_codes": reader.code_list("category_codes"),
            "registered_at": reader.timestamp("registered_at", required=False, nullable=True, default=loaded_at),
        })
    return result


# trace: FILE-001, ENT-006
def _read_skus(rows, violations):
    result = []
    for row_no, data in enumerate(rows, start=1):
        reader = _RowReader("skus", row_no, data, violations)
        result.append({
            "row": row_no,
            "sku": reader.string("sku", required=True, max_length=32, pattern=_UPPER_CODE,
                                 pattern_reason="半角英大文字・数字・ハイフンのみで指定してください。"),
            "product_code": reader.string("product_code", required=True, max_length=20),
            "supplier_code": reader.string("supplier_code", required=True, max_length=20),
            "spec_name": reader.string("spec_name", required=True, max_length=50),
            "price": reader.integer("price", required=True, minimum=0, maximum=9999999),
            "stock_quantity": reader.integer("stock_quantity", required=True, minimum=0, maximum=99999),
        })
    return result


# trace: FILE-001, ENT-007, ADDR-009
def _read_coupons(rows, violations):
    result = []
    for row_no, data in enumerate(rows, start=1):
        reader = _RowReader("coupons", row_no, data, violations)
        code = reader.string("code", required=True, max_length=20, pattern=_UPPER_CODE,
                             pattern_reason="半角英大文字・数字・ハイフンのみで指定してください。")
        name = reader.string("name", required=True, max_length=50)
        discount_type = reader.string("discount_type", required=True, max_length=16)
        if discount_type is not _MISSING and discount_type not in DiscountType.values:
            discount_type = reader.fail("discount_type", "fixed_amount または percentage を指定してください。")
        if discount_type == DiscountType.PERCENTAGE:
            discount_value = reader.integer("discount_value", required=True, minimum=1, maximum=100)
        else:
            discount_value = reader.integer("discount_value", required=True, minimum=1, maximum=9999999)
        minimum = reader.integer("min_purchase_amount", required=False, minimum=0, maximum=9999999, default=0)
        valid_from = reader.timestamp("valid_from", required=True)
        valid_to = reader.timestamp("valid_to", required=True)
        if valid_from is not _MISSING and valid_to is not _MISSING and valid_from > valid_to:
            reader.fail("valid_from", "有効開始日時が有効終了日時より後です。")
        result.append({
            "row": row_no, "code": code, "name": name, "discount_type": discount_type,
            "discount_value": discount_value, "min_purchase_amount": minimum,
            "valid_from": valid_from, "valid_to": valid_to,
        })
    return result


# trace: FILE-001
def _integrity(violations, dataset, row, field_name, reason):
    violations.append(Violation(dataset, row, field_name, reason, "integrity"))


# trace: FILE-001
def _check_unique(violations, dataset, rows, key, existing):
    """業務キーの定義ファイル内の重複は2回目以降の行を違反、登録済みデータとの重複も違反（E-060-05）。"""
    seen = set()
    for row in rows:
        value = row[key]
        if value is _MISSING or value is None:
            continue
        if value in seen:
            _integrity(violations, dataset, row["row"], key, "定義ファイル内で業務キーが重複しています。")
            continue
        seen.add(value)
        if value in existing:
            _integrity(violations, dataset, row["row"], key, "登録済みのデータと業務キーが重複しています。")


# trace: FILE-001, ENT-003
def _check_categories(violations, categories, reset):
    """親分類の参照・同じ親の中の分類名の一意性・階層（最大3階層）・循環（E-060-05）。"""
    existing = {}
    if not reset:
        existing = {row["code"]: row for row in Category.objects.values("id", "code", "name", "parent_id", "depth")}
    existing_by_id = {row["id"]: row for row in existing.values()}
    in_file = {}
    for row in categories:
        if row["code"] is not _MISSING and row["code"] not in in_file:
            in_file[row["code"]] = row

    for row in categories:
        parent = row["parent_code"]
        if parent is _MISSING or parent is None:
            continue
        if parent not in in_file and parent not in existing:
            _integrity(violations, "categories", row["row"], "parent_code", "参照先の分類コードが存在しません。")

    depths = {}
    for row in categories:
        code = row["code"]
        if code is _MISSING or in_file.get(code) is not row:
            continue
        chain = [code]
        current = row
        base = 0
        problem = None
        while True:
            parent = current["parent_code"]
            if parent is _MISSING or parent is None:
                break
            if parent in in_file:
                if parent in chain:
                    problem = "親分類が循環しています。"
                    break
                chain.append(parent)
                current = in_file[parent]
                continue
            if parent in existing:
                base = existing[parent]["depth"]
            else:
                problem = "missing"
            break
        if problem == "missing":
            continue
        if problem:
            _integrity(violations, "categories", row["row"], "parent_code", problem)
            continue
        depth = base + len(chain)
        depths[code] = depth
        if depth > MAX_CATEGORY_DEPTH:
            _integrity(violations, "categories", row["row"], "parent_code", "分類の階層が4階層目以降になります。")

    seen_names = set()
    existing_names = set()
    for row in existing.values():
        parent_row = existing_by_id.get(row["parent_id"])
        existing_names.add((parent_row["code"] if parent_row else None, row["name"]))
    for row in categories:
        if row["name"] is _MISSING or row["parent_code"] is _MISSING:
            continue
        key = (row["parent_code"], row["name"])
        if key in seen_names:
            _integrity(violations, "categories", row["row"], "name", "同じ親分類の中で分類名が重複しています。")
            continue
        seen_names.add(key)
        if key in existing_names:
            _integrity(violations, "categories", row["row"], "name", "同じ親分類の中で分類名が重複しています。")
    return depths, existing


# trace: FILE-001
def validate(data, reset, loaded_at):
    """値域・一意性・参照整合性の全件判定（FR-060 手順4〜7）。戻り値は (正規化後の行, 違反, 補助情報)。"""
    violations = []
    rows = {
        "users": _read_users(data["users"], violations),
        "suppliers": _read_suppliers(data["suppliers"], violations),
        "categories": _read_categories(data["categories"], violations),
        "products": _read_products(data["products"], violations, loaded_at),
        "skus": _read_skus(data["skus"], violations),
        "coupons": _read_coupons(data["coupons"], violations),
    }

    def existing(model, column):
        return set() if reset else set(model.objects.values_list(column, flat=True))

    _check_unique(violations, "users", rows["users"], "email", existing(User, "email"))
    _check_unique(violations, "suppliers", rows["suppliers"], "code", existing(Supplier, "code"))
    _check_unique(violations, "categories", rows["categories"], "code", existing(Category, "code"))
    _check_unique(violations, "products", rows["products"], "code", existing(Product, "code"))
    _check_unique(violations, "skus", rows["skus"], "sku", existing(Sku, "sku"))
    _check_unique(violations, "coupons", rows["coupons"], "code", existing(Coupon, "code"))
    depths, existing_categories = _check_categories(violations, rows["categories"], reset)

    category_codes = {row["code"] for row in rows["categories"] if row["code"] is not _MISSING}
    category_codes |= set(existing_categories)
    for row in rows["products"]:
        codes = row["category_codes"]
        if codes is _MISSING:
            continue
        seen = set()
        for code in codes:
            if code in seen:
                _integrity(violations, "products", row["row"], "category_codes", "同じ商品で所属分類が重複しています。")
                continue
            seen.add(code)
            if code not in category_codes:
                _integrity(violations, "products", row["row"], "category_codes", "参照先の分類コードが存在しません。")

    product_codes = {row["code"] for row in rows["products"] if row["code"] is not _MISSING}
    supplier_codes = {row["code"] for row in rows["suppliers"] if row["code"] is not _MISSING}
    if not reset:
        product_codes |= set(Product.objects.values_list("code", flat=True))
        supplier_codes |= set(Supplier.objects.values_list("code", flat=True))
    for row in rows["skus"]:
        if row["product_code"] is not _MISSING and row["product_code"] not in product_codes:
            _integrity(violations, "skus", row["row"], "product_code", "参照先の商品コードが存在しません。")
        if row["supplier_code"] is not _MISSING and row["supplier_code"] not in supplier_codes:
            _integrity(violations, "skus", row["row"], "supplier_code", "参照先の仕入先コードが存在しません。")
    return rows, violations, depths


# trace: ADDR-011, ADDR-012
def _delete_all():
    """初期化指定：監査ログ以外の全データとログイン状態（セッション）を削除する。採番は巻き戻さない（TRUNCATE を使わない）。"""
    models = (OrderStatusHistory, PaymentRecord, ShippingAddress, OrderItem, Order, CartItem, Cart, ProductCategory,
              Sku, Coupon, Product, Category, Supplier, User, Session)
    with connection.cursor() as cursor:
        for model in models:
            cursor.execute(f"DELETE FROM {connection.ops.quote_name(model._meta.db_table)}")


# trace: ADDR-012
def _allocate_ids(model, count):
    """識別子を記載順に採番する（IDENTITY のシーケンスから取得し、識別子の昇順＝記載順にする）。"""
    if count == 0:
        return []
    table = model._meta.db_table
    column = model._meta.pk.column
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT nextval(pg_get_serial_sequence(%s, %s)) FROM generate_series(1, %s)",
            [table, column, count],
        )
        return [row[0] for row in cursor.fetchall()]


# trace: ADDR-012, ADDR-015, FILE-001
def _insert_all(rows, depths, loaded_at):
    counts = _zero_counts()
    for row in rows["users"]:
        user = User(email=row["email"], name=row["name"], role=row["role"], registered_at=loaded_at)
        user.set_password(row["password"])
        user.save()
        counts["users"] += 1
    suppliers = {}
    for row in rows["suppliers"]:
        suppliers[row["code"]] = Supplier.objects.create(code=row["code"], name=row["name"])
        counts["suppliers"] += 1
    suppliers.update({s.code: s for s in Supplier.objects.exclude(code__in=list(suppliers))})

    category_rows = rows["categories"]
    category_ids = dict(zip((row["code"] for row in category_rows), _allocate_ids(Category, len(category_rows)),
                            strict=True))
    existing_ids = dict(Category.objects.values_list("code", "id"))
    for row in category_rows:
        parent = row["parent_code"]
        parent_id = None
        if parent is not None:
            parent_id = category_ids.get(parent) or existing_ids.get(parent)
        Category.objects.create(id=category_ids[row["code"]], code=row["code"], name=row["name"], parent_id=parent_id,
                                depth=depths[row["code"]], display_order=row["display_order"])
        counts["categories"] += 1
    all_category_ids = {**existing_ids, **category_ids}

    products = {}
    for row in rows["products"]:
        product = Product.objects.create(code=row["code"], name=row["name"], description=row["description"],
                                         is_published=row["is_published"], registered_at=row["registered_at"])
        products[row["code"]] = product
        counts["products"] += 1
        for code in row["category_codes"]:
            ProductCategory.objects.create(product=product, category_id=all_category_ids[code])
            counts["product_categories"] += 1
    product_ids = dict(Product.objects.values_list("code", "id"))
    for row in rows["skus"]:
        Sku.objects.create(product_id=product_ids[row["product_code"]], supplier=suppliers[row["supplier_code"]],
                           sku=row["sku"], spec_name=row["spec_name"], price=row["price"],
                           stock_quantity=row["stock_quantity"], updated_at=loaded_at)
        counts["skus"] += 1
    for row in rows["coupons"]:
        Coupon.objects.create(code=row["code"], name=row["name"], discount_type=row["discount_type"],
                              discount_value=row["discount_value"], min_purchase_amount=row["min_purchase_amount"],
                              valid_from=row["valid_from"], valid_to=row["valid_to"])
        counts["coupons"] += 1
    return counts


# trace: FILE-001
def _counts_detail(counts):
    return json.dumps({key: counts[key] for key in COUNT_KEYS}, ensure_ascii=False, separators=(",", ":"))


# trace: ADDR-010, ADDR-011
def _record_failure(loaded_at, error_id, message, violations):
    """取消し後に別トランザクションで失敗の監査ログ1件を記録し、LOG-05 を出力する。"""
    counts = _zero_counts()
    try:
        with transaction.atomic():
            audit.record(event_type=EventType.INITIAL_DATA_LOAD, result=AuditResult.FAILURE, occurred_at=loaded_at,
                         detail=_counts_detail(counts))
    except DatabaseError as exc:
        # 監査ログを記録できない障害（E-060-06 のただし書き）
        jsonlog.error(error_kind=jsonlog.ERROR_KIND_SYSTEM, exc=exc, action=JOB_NAME)
    jsonlog.job(job_name=JOB_NAME, result="failure", counts=counts, violations=[v.as_log() for v in violations])
    return LoadOutcome(success=False, error_id=error_id, message=message, counts=counts, violations=violations)


# trace: FILE-001
def _violation_failure(violations):
    value_errors = any(item.kind == "value" for item in violations)
    integrity_errors = any(item.kind == "integrity" for item in violations)
    ids = [error_id for error_id, present in ((E_VALUE, value_errors), (E_INTEGRITY, integrity_errors)) if present]
    return LoadFailure(
        "・".join(ids),
        "定義ファイルに違反があるため、何も投入しませんでした（違反の全件を以下に示します。項目の値は示しません）。",
        violations,
    )


# trace: ADDR-011, ADDR-010
def reject_arguments(message=None):
    """E-060-01：定義ファイルの指定がない、または指定できない実行条件が指定された。"""
    return _record_failure(
        clock.now_seconds(),
        E_ARGUMENTS,
        message or ("実行時の指定が誤っています。指定できるのは定義ファイル1件と、--reset"
                    "（既存データ（監査ログを除く）を削除してから投入する指定）だけです。"),
        [],
    )


# trace: ADDR-011, ADDR-012, ADDR-010, FILE-001, ENT-015
def load_initial_data(path_text, *, reset=False):
    """FR-060 初期データ一括投入。成功・失敗とも監査ログ（initial_data_load、対象の利用者なし）を1件記録する。"""
    loaded_at = clock.now_seconds()
    try:
        if reset and not getattr(settings, "INITIAL_DATA_RESET_ALLOWED", False):
            raise LoadFailure(E_ARGUMENTS, "この環境では --reset を指定できません"
                                           "（INITIAL_DATA_RESET_ALLOWED が true の環境だけで指定できます）。")
        data = read_document(path_text)
        with transaction.atomic():
            acquire_exclusive()
            rows, violations, depths = validate(data, reset, loaded_at)
            if violations:
                raise _violation_failure(violations)
            if reset:
                _delete_all()
            try:
                with transaction.atomic():
                    counts = _insert_all(rows, depths, loaded_at)
            except IntegrityError:
                # 登録中の一意制約違反は取り消し、ロック下で検証をやり直して違反を全件通知する（ADDR-011）
                _, violations, _ = validate(data, reset, loaded_at)
                if violations:
                    raise _violation_failure(violations) from None
                raise
            audit.record(event_type=EventType.INITIAL_DATA_LOAD, result=AuditResult.SUCCESS, occurred_at=loaded_at,
                         detail=_counts_detail(counts))
    except LoadFailure as failure:
        return _record_failure(loaded_at, failure.error_id, failure.message, failure.violations)
    except Exception as exc:  # E-060-06：参照・削除・登録・監査ログ記録中のシステム障害
        jsonlog.error(error_kind=jsonlog.ERROR_KIND_SYSTEM, exc=exc, action=JOB_NAME)
        return _record_failure(loaded_at, E_SYSTEM, "システム障害のため何も投入しませんでした。", [])
    jsonlog.job(job_name=JOB_NAME, result="success", counts=counts)
    return LoadOutcome(success=True, error_id=None, message="初期データ一括投入が完了しました。", counts=counts)
