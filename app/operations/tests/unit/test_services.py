# trace: FR-060, NFR-OM-04, NFR-OM-13, NFR-SC-06, NFR-SC-01, NFR-SC-15, NFR-SC-22, NFR-SC-23, FILE-001, ADDR-011, ADDR-012, ADDR-015, ADDR-010
"""初期データ一括投入（operations.services、管理コマンド load_initial_data）の単体テスト（一時DBコンテナ）。

期待値は FR-060（6.26 の手順1〜12・E-060-01〜06）、FILE-001（定義ファイルの形式）、NFR-OM-04（--reset で監査ログ以外を
削除してから投入、監査ログは削除せず実行ごとに1件追記）、NFR-OM-13（失敗時は何も削除・投入せず違反を全件通知、
修正後の再実行で重複しない）、NFR-SC-06（結果通知・ログに項目の値を出さない）から導出する。
"""
import io
import json
from datetime import datetime
from unittest import mock

import pytest
from django.contrib.sessions.models import Session
from django.db import DatabaseError, IntegrityError
from django.test import override_settings

from accounts import services as accounts
from accounts.models import User
from audit.choices import AuditResult, EventType
from audit.models import AuditLog
from cart.models import Cart
from catalog.models import Category, Coupon, Product, ProductCategory, Sku, Supplier
from common.clock import JST
from common.tests.unit._helpers import BASE_TIME, log_events, make_sku, make_user
from operations import services
from operations.management.commands import load_initial_data as command_module
from orders.models import Order

pytestmark = pytest.mark.django_db

SECRET_PASSWORD = "SeedPass123"


# trace: FR-060, FILE-001
def _document(**overrides):
    document = {
        "users": [
            {"email": " Ops.Admin@Example.com ", "password": SECRET_PASSWORD, "name": " 運用 管理者 ", "role": "admin"},
            {"email": "seed.buyer@example.com", "password": SECRET_PASSWORD, "name": "検証 購入者", "role": "buyer"},
        ],
        "suppliers": [{"code": "SUP-001", "name": "架空仕入先"}],
        "categories": [
            {"code": "kitchen", "name": "キッチン", "display_order": 10},
            {"code": "kitchen-cup", "name": "カップ", "parent_code": "kitchen"},
            {"code": "kitchen-cup-mug", "name": "マグ", "parent_code": "kitchen-cup"},
        ],
        "products": [
            {"code": "KC-0101", "name": "陶器マグ", "description": "説明", "category_codes": ["kitchen-cup-mug", "kitchen"],
             "registered_at": "2027-03-01T10:00:00+09:00"},
            {"code": "KC-0102", "name": "非公開品", "is_published": False},
        ],
        "skus": [
            {"sku": "KC-0101-WH", "product_code": "KC-0101", "supplier_code": "SUP-001", "spec_name": "白",
             "price": 1500, "stock_quantity": 20},
            {"sku": "KC-0102-BK", "product_code": "KC-0102", "supplier_code": "SUP-001", "spec_name": "黒",
             "price": 0, "stock_quantity": 0},
        ],
        "coupons": [
            {"code": "WELCOME500", "name": "500円引き", "discount_type": "fixed_amount", "discount_value": 500,
             "min_purchase_amount": 3000, "valid_from": "2027-01-01T00:00:00+09:00",
             "valid_to": "2027-12-31T23:59:59+09:00"},
            {"code": "PCT10", "name": "10%引き", "discount_type": "percentage", "discount_value": 100,
             "valid_from": "2027-01-01T00:00:00+09:00", "valid_to": "2027-01-01T00:00:00+09:00"},
        ],
    }
    document.update(overrides)
    return document


# trace: FR-060, FILE-001
def _write(tmp_path, document, name="initial_data.json"):
    path = tmp_path / name
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return str(path)


# trace: FR-060, FILE-001
def _violations(outcome):
    return {(v.dataset, v.row, v.field) for v in outcome.violations}


# trace: FR-060, NFR-SC-22, ADDR-011
def _failure_audits():
    return AuditLog.objects.filter(event_type=EventType.INITIAL_DATA_LOAD, result=AuditResult.FAILURE).count()


# trace: FR-060, NFR-SC-01, NFR-SC-15, NFR-SC-22, FILE-001, ADDR-012, ADDR-015
def test_successful_load_registers_all_data_in_file_order(tmp_path, test_support, caplog):
    test_support.set_now(BASE_TIME.replace(microsecond=400000))
    caplog.set_level("INFO")
    outcome = services.load_initial_data(_write(tmp_path, _document()))
    assert outcome.success and outcome.exit_code == 0 and outcome.error_id is None
    assert outcome.counts == {"users": 2, "suppliers": 1, "categories": 3, "products": 2, "product_categories": 2,
                              "skus": 2, "coupons": 2}
    admin = User.objects.get(email="ops.admin@example.com")
    assert admin.role == "admin" and admin.name == "運用 管理者" and admin.registered_at == BASE_TIME
    assert admin.password != SECRET_PASSWORD and admin.check_password(SECRET_PASSWORD)
    # 投入した利用者は記載したパスワードでログインできる
    user, _ = accounts.login(email="ops.admin@example.com", password=SECRET_PASSWORD, start_session=lambda *_: None)
    assert user.pk == admin.pk
    categories = list(Category.objects.order_by("id"))
    assert [(c.code, c.depth, c.display_order) for c in categories] == [("kitchen", 1, 10), ("kitchen-cup", 2, 0),
                                                                        ("kitchen-cup-mug", 3, 0)]
    assert categories[2].parent_id == categories[1].pk
    products = list(Product.objects.order_by("id"))
    assert [p.code for p in products] == ["KC-0101", "KC-0102"]
    assert products[0].registered_at == datetime(2027, 3, 1, 10, 0, tzinfo=JST)
    assert products[1].registered_at == BASE_TIME and products[1].description == "" and not products[1].is_published
    assert ProductCategory.objects.filter(product=products[0]).count() == 2
    assert Sku.objects.get(sku="KC-0101-WH").updated_at == BASE_TIME
    assert Coupon.objects.get(code="PCT10").min_purchase_amount == 0
    audit = AuditLog.objects.get(event_type=EventType.INITIAL_DATA_LOAD)
    assert (audit.result, audit.user_id, audit.occurred_at) == (AuditResult.SUCCESS, None, BASE_TIME)
    assert json.loads(audit.detail) == outcome.counts
    jobs = log_events(caplog, "job")
    assert jobs[-1]["result"] == "success" and jobs[-1]["counts"] == outcome.counts
    for secret in (SECRET_PASSWORD, "ops.admin@example.com", "運用 管理者"):
        assert secret not in json.dumps(jobs, ensure_ascii=False) + audit.detail


# trace: FR-060, FILE-001, ADDR-015
def test_load_lowercases_only_english_letters_in_email(tmp_path):
    # FR-060・INI-01：メールアドレスは前後の空白を除去し英字（A〜Z）だけを小文字に変換して投入する。英字でない文字（U+212A）は
    # 変換せず、検査制約「英字は小文字のみ」にも違反しない（UT-DEF-001 の回帰）
    users = [{"email": " \u212aELVIN.Ops@Example.com ", "password": SECRET_PASSWORD, "name": "運用 管理者", "role": "admin"}]
    outcome = services.load_initial_data(_write(tmp_path, _document(users=users)))
    assert outcome.success and outcome.counts["users"] == 1
    assert list(User.objects.values_list("email", flat=True)) == ["\u212aelvin.ops@example.com"]


# trace: FR-060, FILE-001
def test_bundled_seed_file_is_loadable(test_support):
    from django.conf import settings

    test_support.set_now(BASE_TIME)
    outcome = services.load_initial_data(str(settings.BASE_DIR / "seed" / "initial_data.json"))
    assert outcome.success, [v.as_log() for v in outcome.violations]
    assert outcome.counts["users"] == User.objects.count()


# trace: FR-060, FILE-001
def test_empty_document_loads_nothing_but_succeeds(tmp_path):
    outcome = services.load_initial_data(_write(tmp_path, {}))
    assert outcome.success and set(outcome.counts.values()) == {0}


# trace: FR-060, NFR-OM-13, FILE-001
@pytest.mark.parametrize(
    ("content", "error_id"),
    [
        (b"\xef\xbb\xbf{}", "E-060-03"),
        (b"\xff\xfe{}", "E-060-03"),
        (b"{not json", "E-060-03"),
        (b'{"suppliers": [{"code": "A", "name": NaN}]}', "E-060-03"),
        (b"[]", "E-060-03"),
        (b'{"stores": []}', "E-060-03"),
        (b'{"users": {}}', "E-060-03"),
        (b'{"users": [1]}', "E-060-03"),
    ],
)
def test_unreadable_definition_files(tmp_path, content, error_id):
    path = tmp_path / "bad.json"
    path.write_bytes(content)
    outcome = services.load_initial_data(str(path))
    assert not outcome.success and outcome.exit_code == 1
    assert outcome.error_id == error_id
    assert _failure_audits() == 1
    assert not Supplier.objects.exists()


# trace: FR-060, FILE-001
def test_encoding_and_format_reasons_are_distinguished(tmp_path):
    encoding = tmp_path / "sjis.json"
    encoding.write_bytes("{\"users\": []}".encode("utf-8") + b"\x82\xa0")
    assert "文字コードの誤り" in services.load_initial_data(str(encoding)).message
    bom = tmp_path / "bom.json"
    bom.write_bytes(b"\xef\xbb\xbf{}")
    assert "記載形式の誤り" in services.load_initial_data(str(bom)).message


# trace: FR-060, FILE-001
def test_missing_or_unreadable_file_is_e060_02(tmp_path):
    missing = services.load_initial_data(str(tmp_path / "missing.json"))
    assert missing.error_id == "E-060-02"
    assert str(tmp_path / "missing.json") in missing.message
    directory = services.load_initial_data(str(tmp_path))
    assert directory.error_id == "E-060-02"
    with mock.patch("pathlib.Path.read_bytes", side_effect=OSError("denied")):
        path = _write(tmp_path, {})
        assert services.load_initial_data(path).error_id == "E-060-02"
    assert _failure_audits() == 3


# trace: FR-060, NFR-OM-13, NFR-SC-06, FILE-001
def test_value_violations_are_all_reported_without_values(tmp_path, caplog):
    caplog.set_level("INFO")
    document = _document(
        users=[
            {"email": "bad-email", "password": "short", "name": "", "role": "owner"},
            {"email": "x1@example.com", "password": "X1@EXAMPLE.COM", "name": "名" * 51, "role": "buyer", "extra": 1},
            {"password": 12345678, "name": None, "role": None},
        ],
        suppliers=[{"code": "sup-lower", "name": "x" * 101}, {"code": 1}],
        categories=[{"code": "UPPER", "name": "分類", "display_order": 1000}, {"code": "ok", "name": "n",
                                                                                "display_order": "1"}],
        products=[{"code": "P-1", "name": "商品", "is_published": "yes", "registered_at": "2027-03-01 10:00",
                   "category_codes": "kitchen", "description": "d" * 2001}],
        skus=[{"sku": "S-1", "product_code": "P-1", "supplier_code": "SUP-001", "spec_name": "s", "price": -1,
               "stock_quantity": 100000}, {"sku": "S-2", "product_code": "P-1", "supplier_code": "SUP-001",
                                           "spec_name": "s", "price": True, "stock_quantity": 1.5}],
        coupons=[{"code": "C1", "name": "c", "discount_type": "free", "discount_value": 0,
                  "valid_from": "2027-02-30T00:00:00+09:00", "valid_to": "2027-01-01T00:00:00Z"},
                 {"code": "C2", "name": "c", "discount_type": "percentage", "discount_value": 101,
                  "valid_from": "2027-02-01T00:00:00+09:00", "valid_to": "2027-01-01T00:00:00+09:00"}],
    )
    outcome = services.load_initial_data(_write(tmp_path, document))
    assert not outcome.success
    assert "E-060-04" in outcome.error_id
    found = _violations(outcome)
    for expected in [("users", 1, "email"), ("users", 1, "password"), ("users", 1, "name"), ("users", 1, "role"),
                     ("users", 2, "password"), ("users", 2, "name"), ("users", 2, "extra"), ("users", 3, "email"),
                     ("users", 3, "password"), ("users", 3, "name"), ("users", 3, "role"),
                     ("suppliers", 1, "code"), ("suppliers", 1, "name"), ("suppliers", 2, "code"),
                     ("suppliers", 2, "name"), ("categories", 1, "code"), ("categories", 1, "display_order"),
                     ("categories", 2, "display_order"), ("products", 1, "is_published"),
                     ("products", 1, "registered_at"), ("products", 1, "category_codes"),
                     ("products", 1, "description"), ("skus", 1, "price"), ("skus", 1, "stock_quantity"),
                     ("skus", 2, "price"), ("skus", 2, "stock_quantity"), ("coupons", 1, "discount_type"),
                     ("coupons", 1, "discount_value"), ("coupons", 1, "valid_from"), ("coupons", 1, "valid_to"),
                     ("coupons", 2, "discount_value"), ("coupons", 2, "valid_from")]:
        assert expected in found, expected
    assert not User.objects.exists() and not Supplier.objects.exists()
    failure = AuditLog.objects.get(event_type=EventType.INITIAL_DATA_LOAD)
    assert failure.result == AuditResult.FAILURE and set(json.loads(failure.detail).values()) == {0}
    job = log_events(caplog, "job")[-1]
    assert job["result"] == "failure" and len(job["violations"]) == len(outcome.violations)
    text = json.dumps(job, ensure_ascii=False) + outcome.message + json.dumps([v.as_log() for v in outcome.violations],
                                                                              ensure_ascii=False)
    for value in ("bad-email", "x1@example.com", "X1@EXAMPLE.COM", "short", "sup-lower"):
        assert value not in text


# trace: FR-060, NFR-OM-13, FILE-001
def test_integrity_violations_in_file(tmp_path):
    document = _document(
        users=[{"email": "dup@example.com", "password": SECRET_PASSWORD, "name": "a", "role": "buyer"},
               {"email": "DUP@example.com", "password": SECRET_PASSWORD, "name": "b", "role": "buyer"}],
        suppliers=[{"code": "SUP-001", "name": "a"}, {"code": "SUP-001", "name": "b"}],
        categories=[
            {"code": "a", "name": "A"}, {"code": "a", "name": "A2"},
            {"code": "b", "name": "B", "parent_code": "missing"},
            {"code": "c1", "name": "C1", "parent_code": "c2"}, {"code": "c2", "name": "C2", "parent_code": "c1"},
            {"code": "d1", "name": "D1"}, {"code": "d2", "name": "D2", "parent_code": "d1"},
            {"code": "d3", "name": "D3", "parent_code": "d2"}, {"code": "d4", "name": "D4", "parent_code": "d3"},
            {"code": "n1", "name": "同名"}, {"code": "n2", "name": "同名"},
        ],
        products=[{"code": "P-1", "name": "p", "category_codes": ["a", "a", "zzz"]}, {"code": "P-1", "name": "q"}],
        skus=[{"sku": "S-1", "product_code": "NOPE", "supplier_code": "NONE", "spec_name": "s", "price": 1,
               "stock_quantity": 1}],
        coupons=[],
    )
    outcome = services.load_initial_data(_write(tmp_path, document))
    assert outcome.error_id == "E-060-05"
    found = _violations(outcome)
    for expected in [("users", 2, "email"), ("suppliers", 2, "code"), ("categories", 2, "code"),
                     ("categories", 3, "parent_code"), ("categories", 4, "parent_code"),
                     ("categories", 5, "parent_code"), ("categories", 9, "parent_code"), ("categories", 11, "name"),
                     ("products", 1, "category_codes"), ("products", 2, "code"), ("skus", 1, "product_code"),
                     ("skus", 1, "supplier_code")]:
        assert expected in found, expected
    # 業務キーの重複は2回目以降の行だけを違反とする
    assert ("users", 1, "email") not in found and ("categories", 1, "code") not in found
    assert ("categories", 8, "parent_code") not in found
    assert not Category.objects.exists()


# trace: FR-060, NFR-OM-13, FILE-001
def test_existing_data_conflicts_without_reset(tmp_path, test_support):
    test_support.set_now(BASE_TIME)
    assert services.load_initial_data(_write(tmp_path, _document())).success
    again = services.load_initial_data(_write(tmp_path, _document(), "again.json"))
    assert again.error_id == "E-060-05"
    found = _violations(again)
    assert {("users", 1, "email"), ("suppliers", 1, "code"), ("categories", 1, "code"), ("products", 1, "code"),
            ("skus", 1, "sku"), ("coupons", 1, "code")} <= found
    assert User.objects.count() == 2 and Product.objects.count() == 2


# trace: FR-060, FILE-001
def test_references_to_existing_data_are_allowed_without_reset(tmp_path, test_support):
    test_support.set_now(BASE_TIME)
    assert services.load_initial_data(_write(tmp_path, _document())).success
    addition = {
        "categories": [{"code": "kitchen-plate", "name": "皿", "parent_code": "kitchen"},
                       {"code": "deep", "name": "深い", "parent_code": "kitchen-cup-mug"},
                       {"code": "same", "name": "カップ", "parent_code": "kitchen"}],
        "products": [{"code": "KC-0201", "name": "皿", "category_codes": ["kitchen-plate", "kitchen"]}],
        "skus": [{"sku": "KC-0201-A", "product_code": "KC-0102", "supplier_code": "SUP-001", "spec_name": "a",
                  "price": 1, "stock_quantity": 1}],
    }
    outcome = services.load_initial_data(_write(tmp_path, addition, "addition.json"))
    found = _violations(outcome)
    # 既存の分類の配下で4階層目になる分類と、既存分類と同じ親の中での分類名の重複は違反
    assert found == {("categories", 2, "parent_code"), ("categories", 3, "name")}
    addition["categories"] = addition["categories"][:1]
    retry = services.load_initial_data(_write(tmp_path, addition, "addition2.json"))
    assert retry.success
    assert Category.objects.get(code="kitchen-plate").depth == 2
    assert Sku.objects.get(sku="KC-0201-A").product.code == "KC-0102"


# trace: FR-060, NFR-OM-13, ADDR-011
def test_value_and_integrity_violations_are_reported_together(tmp_path):
    document = {"suppliers": [{"code": "S1", "name": "a"}, {"code": "S1", "name": ""}]}
    outcome = services.load_initial_data(_write(tmp_path, document))
    assert outcome.error_id == "E-060-04・E-060-05"


# trace: FR-060, ADDR-011
def test_reset_is_rejected_when_not_allowed(tmp_path):
    make_user("keep@example.com")
    with override_settings(INITIAL_DATA_RESET_ALLOWED=False):
        outcome = services.load_initial_data(_write(tmp_path, _document()), reset=True)
    assert outcome.error_id == "E-060-01"
    assert User.objects.filter(email="keep@example.com").exists()
    assert _failure_audits() == 1


# trace: FR-060, NFR-OM-04, NFR-SC-23, ADDR-011, ADDR-012
def test_reset_deletes_everything_except_audit_logs(tmp_path, test_support):
    test_support.set_now(BASE_TIME)
    from cart import services as cart
    from orders import services as orders
    from common.tests.unit._helpers import shipping

    buyer = make_user("old@example.com")
    sku = make_sku(stock=3)
    cart.add_item(buyer.pk, sku_id=sku.pk, quantity=1)
    orders.place_order(buyer.pk, shipping())
    cart.view_cart(buyer.pk)
    accounts.login(email="old@example.com", password="Passw0rd123", start_session=lambda *_: None)
    from django.contrib.sessions.backends.db import SessionStore

    SessionStore().create()
    audit_before = AuditLog.objects.count()
    with override_settings(INITIAL_DATA_RESET_ALLOWED=True):
        outcome = services.load_initial_data(_write(tmp_path, _document()), reset=True)
    assert outcome.success
    assert not Order.objects.exists() and not Cart.objects.exists() and not Session.objects.exists()
    assert not User.objects.filter(email="old@example.com").exists()
    assert User.objects.count() == 2 and Sku.objects.count() == 2
    assert AuditLog.objects.count() == audit_before + 1
    # 初期化指定の再実行は1回実行と同じデータ状態になる
    with override_settings(INITIAL_DATA_RESET_ALLOWED=True):
        assert services.load_initial_data(_write(tmp_path, _document(), "second.json"), reset=True).success
    assert User.objects.count() == 2 and Product.objects.count() == 2 and Coupon.objects.count() == 2


# trace: FR-060, NFR-OM-13, ADDR-011
def test_reset_with_violations_deletes_nothing_and_fixed_rerun_succeeds(tmp_path, test_support):
    test_support.set_now(BASE_TIME)
    make_user("existing@example.com")
    broken = _document(suppliers=[{"code": "bad code", "name": "x"}])
    with override_settings(INITIAL_DATA_RESET_ALLOWED=True):
        failed = services.load_initial_data(_write(tmp_path, broken), reset=True)
        assert failed.error_id.startswith("E-060-0")
        assert User.objects.filter(email="existing@example.com").exists()
        assert failed.counts == dict.fromkeys(services.COUNT_KEYS, 0)
        fixed = services.load_initial_data(_write(tmp_path, _document(), "fixed.json"), reset=True)
    assert fixed.success and User.objects.count() == 2


# trace: FR-060, NFR-OM-13, ADDR-011, ADDR-010
def test_system_error_during_insert_rolls_back_and_logs(tmp_path, caplog):
    caplog.set_level("INFO")
    with mock.patch.object(services, "_insert_all", side_effect=RuntimeError("secret detail")):
        outcome = services.load_initial_data(_write(tmp_path, _document()))
    assert outcome.error_id == "E-060-06"
    assert "secret detail" not in outcome.message
    assert not User.objects.exists() and _failure_audits() == 1
    errors = log_events(caplog, "error")
    assert errors and errors[0]["action"] == "initial_data_load"


# trace: FR-060, ADDR-011
def test_integrity_error_without_new_violations_is_system_error(tmp_path):
    with mock.patch.object(services, "_insert_all", side_effect=IntegrityError("race")):
        outcome = services.load_initial_data(_write(tmp_path, _document()))
    assert outcome.error_id == "E-060-06"


# trace: FR-060, ADDR-011
def test_integrity_error_with_revalidated_violations_is_reported(tmp_path):
    real_validate = services.validate
    calls = {"count": 0}

    def validate(data, reset, loaded_at):
        calls["count"] += 1
        rows, violations, depths = real_validate(data, reset, loaded_at)
        if calls["count"] == 2:
            violations.append(services.Violation("users", 1, "email", "登録済みのデータと業務キーが重複しています。",
                                                 "integrity"))
        return rows, violations, depths

    with mock.patch.object(services, "validate", validate):
        with mock.patch.object(services, "_insert_all", side_effect=IntegrityError("race")):
            outcome = services.load_initial_data(_write(tmp_path, _document()))
    assert outcome.error_id == "E-060-05"
    assert _violations(outcome) == {("users", 1, "email")}


# trace: FR-060, ADDR-010
def test_failure_audit_that_cannot_be_recorded_is_logged(tmp_path, caplog):
    caplog.set_level("INFO")
    with mock.patch.object(services.audit, "record", side_effect=DatabaseError("down")):
        outcome = services.load_initial_data(str(tmp_path / "none.json"))
    assert outcome.error_id == "E-060-02"
    assert [e["exception_type"] for e in log_events(caplog, "error")] == ["DatabaseError"]


# trace: FR-060, ADDR-011
def test_reject_arguments_records_failure():
    outcome = services.reject_arguments()
    assert outcome.error_id == "E-060-01" and "--reset" in outcome.message
    assert _failure_audits() == 1


# trace: FR-060, NFR-SC-06, ADDR-011
class TestCommand:
    # trace: FR-060, ADDR-011
    def _run(self, argv):
        command = command_module.Command(stdout=io.StringIO(), stderr=io.StringIO())
        with mock.patch.object(command_module, "connections"):
            with pytest.raises(SystemExit) as exit_info:
                command.run_from_argv(["manage.py", "load_initial_data", *argv])
        return exit_info.value.code, command.stdout.getvalue(), command.stderr.getvalue()

    # trace: FR-060, ADDR-011
    def test_success_reports_counts(self, tmp_path):
        code, out, _ = self._run([_write(tmp_path, _document())])
        assert code == 0
        assert "初期データ一括投入が完了しました。" in out and "利用者: 2件" in out and "商品分類所属: 2件" in out

    # trace: FR-060, ADDR-011
    @pytest.mark.parametrize("argv", [[], ["a.json", "b.json"], ["a.json", "--force"], ["a.json", "--reset", "--reset"]])
    def test_invalid_arguments_are_e060_01(self, argv):
        code, _, err = self._run(argv)
        assert code == 1 and "E-060-01" in err
        assert _failure_audits() == 1

    # trace: FR-060, NFR-SC-06, ADDR-011
    def test_violations_are_reported_without_values(self, tmp_path):
        code, _, err = self._run([_write(tmp_path, {"users": [{"email": "leak@example.com", "password": "pw",
                                                               "name": "漏洩 太郎", "role": "buyer"}]})])
        assert code == 1
        assert "[利用者] 1行目 項目 password" in err
        assert "leak@example.com" not in err and "漏洩 太郎" not in err and "pw" not in err.replace("password", "")

    # trace: FR-060, ADDR-011
    def test_reset_option_is_forwarded(self, tmp_path):
        with override_settings(INITIAL_DATA_RESET_ALLOWED=False):
            code, _, err = self._run([_write(tmp_path, _document()), "--reset"])
        assert code == 1 and "E-060-01" in err

    # trace: FR-060, ADDR-011
    def test_handle_via_call_command(self, tmp_path):
        from django.core.management import CommandError, call_command

        with pytest.raises(CommandError):
            call_command("load_initial_data", stdout=io.StringIO(), stderr=io.StringIO())
        out = io.StringIO()
        call_command("load_initial_data", _write(tmp_path, {}), stdout=out, stderr=io.StringIO())
        assert "完了しました" in out.getvalue()
        with pytest.raises(CommandError):
            call_command("load_initial_data", str(tmp_path / "missing.json"), stdout=io.StringIO(),
                         stderr=io.StringIO())
