# trace: FR-060, NFR-SC-04, NFR-OM-11, NFR-OM-13, NFR-SC-06, FILE-001, ADDR-011, ADDR-010
"""初期データ一括投入の使用できない文字・入れ子の深い定義ファイル・LOG-05 の出力の単体テスト（一時DBコンテナ）。

期待値の根拠：FR-060（E-060-03 定義ファイルを解釈できない（記載形式の誤り）、E-060-04 値域の違反は全件を通知し
何も投入しない）、NFR-SC-04（初期データ一括投入の投入データを含む全外部入力を検証し、データベースの操作のエラーを
起こさない）、NFR-OM-13（失敗時は何も投入せず違反を全件通知）、NFR-OM-11・ADDR-010（LOG-05 はデータ名・行番号・
項目・理由を1行1件の JSON で出す）、NFR-SC-06（項目の値を出さない）、FILE-001（定義ファイルは UTF-8 の JSON）。
使用できない文字の理由の文言は SR-IMPL-006 の修正仕様（SDLC Orchestrator の指示）による。
"""
import io
import json
import logging

import pytest

from accounts.models import User
from audit.choices import AuditResult, EventType
from audit.models import AuditLog
from catalog.models import Category, Product, Supplier
from common import jsonlog
from operations import services

pytestmark = pytest.mark.django_db

UNUSABLE_REASON = "使用できない文字（NUL 文字または不正な文字コード）が含まれています。"
DEEP = 100000


# trace: FR-060, FILE-001
def _write(tmp_path, document):
    # ensure_ascii（既定）で書くため、NUL・対になっていないサロゲートは \u0000・\ud800 のエスケープとして UTF-8 のファイルに入る
    path = tmp_path / "initial_data.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


# trace: FR-060, NFR-OM-11, ADDR-010
@pytest.fixture
def job_lines():
    """本番と同じフォーマッタで UTF-8（不正な文字は例外）のバイト列へ書き出した LOG-05 の行。"""
    raw = io.BytesIO()
    handler = logging.StreamHandler(io.TextIOWrapper(raw, encoding="utf-8", errors="strict", write_through=True))
    handler.setFormatter(jsonlog.JsonLinesFormatter())
    logger = logging.getLogger(jsonlog.LOGGER_NAME)
    previous = logger.level
    logger.setLevel(logging.DEBUG)
    logger.addHandler(handler)

    def lines():
        rows = [json.loads(line) for line in raw.getvalue().decode("utf-8").splitlines()]
        return [row for row in rows if row.get("log_type") == "job"]

    yield lines
    logger.removeHandler(handler)
    logger.setLevel(previous)


# trace: FR-060, NFR-SC-04, NFR-OM-13, NFR-SC-06, FILE-001
def test_values_with_unusable_characters_are_value_violations(tmp_path, job_lines):
    document = {
        "users": [
            {"email": "ops@example.com", "password": "SeedPass123", "name": "運用\x00管理者", "role": "admin"},
            {"email": "x\ud800@example.com", "password": "Seed\x00Pass123", "name": "検証 購入者", "role": "buyer"},
        ],
        "suppliers": [{"code": "SUP-001", "name": "\udfff"}],
        "categories": [{"code": "kitchen", "name": "キッチン"}, {"code": "kit\x00chen", "name": "カップ"}],
        "products": [{"code": "KC-0101", "name": "陶器マグ", "category_codes": ["kitchen\x00"]}],
    }
    outcome = services.load_initial_data(_write(tmp_path, document))
    assert not outcome.success and outcome.exit_code == 1
    assert outcome.error_id == "E-060-04"
    unusable = {(v.dataset, v.row, v.field) for v in outcome.violations if v.reason == UNUSABLE_REASON}
    assert unusable == {("users", 1, "name"), ("users", 2, "email"), ("users", 2, "password"),
                        ("suppliers", 1, "name"), ("categories", 2, "code"), ("products", 1, "category_codes")}
    assert not User.objects.exists() and not Supplier.objects.exists()
    assert not Category.objects.exists() and not Product.objects.exists()
    failure = AuditLog.objects.get(event_type=EventType.INITIAL_DATA_LOAD)
    assert failure.result == AuditResult.FAILURE
    job = job_lines()[-1]
    assert job["result"] == "failure" and len(job["violations"]) == len(outcome.violations)
    text = json.dumps(job, ensure_ascii=False)
    for value in ("運用", "SeedPass123", "Seed", "kitchen\\u0000"):
        assert value not in text


# trace: FR-060, NFR-SC-04, NFR-OM-13, FILE-001
@pytest.mark.parametrize(
    "content",
    [b'{"users": ' + b"[" * DEEP + b"]" * DEEP + b"}", b'{"suppliers": [{"code": ' + b'{"a": ' * DEEP + b"1" + b"}" * DEEP
     + b"}]}"],
    ids=["deep_array", "deep_object"],
)
def test_deeply_nested_definition_file_is_rejected_as_format_error(tmp_path, content):
    # 入れ子が深すぎて解釈できない JSON は E-060-03（記載形式の誤り）。システムエラーにせず、何も投入しない
    path = tmp_path / "deep.json"
    path.write_bytes(content)
    outcome = services.load_initial_data(str(path))
    assert not outcome.success and outcome.exit_code == 1
    assert outcome.error_id == "E-060-03"
    assert "記載形式の誤り" in outcome.message
    assert not Supplier.objects.exists() and not User.objects.exists()
    assert AuditLog.objects.filter(event_type=EventType.INITIAL_DATA_LOAD, result=AuditResult.FAILURE).count() == 1


# trace: FR-060, NFR-OM-11, ADDR-010
def test_job_log_for_unknown_item_name_with_lone_surrogate_is_one_line(tmp_path, job_lines):
    # 定義ファイルのキー（項目名）に対になっていないサロゲートがあっても、LOG-05 は欠落せず1件1行で出力される
    document = {"suppliers": [{"code": "SUP-001", "name": "架空仕入先", "x\ud800": 1}]}
    outcome = services.load_initial_data(_write(tmp_path, document))
    assert not outcome.success and outcome.error_id == "E-060-04"
    assert ("suppliers", 1, "x\ud800") in {(v.dataset, v.row, v.field) for v in outcome.violations}
    jobs = job_lines()
    assert len(jobs) == 1
    assert {"dataset": "suppliers", "row": 1, "field": "x\ud800", "reason": "未定義の項目です。"} in jobs[0]["violations"]
