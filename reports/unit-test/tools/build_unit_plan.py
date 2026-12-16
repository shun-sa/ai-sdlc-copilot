"""Unit Test 計画（reports/unit-test/unit-test-plan.json）と Runner 仕様（scoped-command-spec.json）の生成。

RUN-20261216T001912-3ab6e572 の Unit Test Agent が作成。テストコードの `# trace:` 注釈（要件・ADDR の正本参照）と
pytest の関数定義から、ケース（1テスト関数＝1ケース）を機械的に組み立てる。人が項目表を入力しない。

- 既存の計画があれば、ノード→case_id の対応と各ケースの内容（execution_scope を含む）を変更しない（初回固定の上書き禁止）。
  新しいノードは generation_stage=GAP_FILL として末尾の番号で追加する。
- 対象外（EXCLUDED）のケース設計は EXCLUDED_DESIGNS に定義し、実行ノードを持たない。
使い方（リポジトリルートで）: python reports/unit-test/tools/build_unit_plan.py --round N
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".github"))
import execution_scope  # noqa: E402

RUN_ID = "RUN-20261216T001912-3ab6e572"
PLAN = ROOT / "reports/unit-test/unit-test-plan.json"
SPEC = ROOT / "reports/unit-test/scoped-command-spec.json"
TRACE = re.compile(r"^\s*#\s*trace:\s*(?P<v>.+?)\s*$")
REQ = re.compile(r"^(?:FR|NFR)-[A-Z0-9-]*\d{2,}$")
DESIGN = re.compile(r"^(?:ADDR|ENT|FILE)-\d{2,}$")
APP_CODES = {"accounts": "ACC", "audit": "AUD", "cart": "CRT", "catalog": "CAT", "common": "CMN", "config": "CFG",
             "operations": "OPS", "orders": "ORD", "payments": "PAY", "pricing": "PRC", "web": "WEB"}
TIME_FIXTURES = {"test_support", "now", "admin", "actors", "shopper", "ordered", "buyer_header", "admin_client",
                 "buyer_client"}
CRITERIA_ORDER = ["normal-case", "boundary-value", "invalid-input", "exception", "security", "database"]

EXCLUDED_DESIGNS = [
    {
        "case_id": "UT-EXC-001", "requirement_id": "NFR-PF-01", "related_adr": ["ADDR-011", "ADDR-003"],
        "category": "PERFORMANCE",
        "title": "業務サービス（商品一覧検索・注文確定）の応答時間を API 種別ごとに測定する",
        "conditions": ["ENV-01 に NFR-PF-05 の操作内容で負荷をかける", "起動直後の影響を除くため各 API を1回以上要求してから測定"],
        "expected": "NFR-PF-01 の目標値（API 種別ごとの応答時間）を満たす",
        "reason": "応答時間の性能実測。今回の比較実験ではケース設計まで（実施対象外）",
    },
    {
        "case_id": "UT-EXC-002", "requirement_id": "NFR-PF-07", "related_adr": ["ADDR-003", "ADDR-011"],
        "category": "LOAD",
        "title": "同一在庫単位への注文確定を10並列で10回送信し、在庫数量・注文件数・注文明細の数量合計の整合を確認する",
        "conditions": ["10並列の同時送信を10回", "各回の終了後に在庫数量・注文件数・明細数量合計を照合"],
        "expected": "引当数量の合計が在庫数量を超えず、在庫数量が0未満にならない",
        "reason": "負荷テストとしての実測。今回の比較実験ではケース設計まで（同時更新の整合の機能確認は FR-030 の単体・結合ケースで実施）",
    },
    {
        "case_id": "UT-EXC-003", "requirement_id": "NFR-PF-07", "related_adr": ["ADDR-003"],
        "category": "ENDURANCE",
        "title": "同時送信の整合を耐久条件（繰返し）で確認する",
        "conditions": ["NFR-PF-07 の耐久テスト条件"],
        "expected": "全回で在庫数量・注文件数・明細数量合計が整合する",
        "reason": "耐久テストの実測。今回の比較実験ではケース設計まで（実施対象外）",
    },
    {
        "case_id": "UT-EXC-004", "requirement_id": "NFR-PF-08", "related_adr": ["ADDR-008"],
        "category": "PERFORMANCE",
        "title": "3年後データ量で商品一覧・注文一覧・在庫単位一覧の先頭ページ・最終ページを照会し、件数が上限以下であることを確認する",
        "conditions": ["3年後データ量を投入", "各一覧の先頭ページ・最終ページ"],
        "expected": "1ページの件数が上限（20件・50件）以下",
        "reason": "大規模データを用いる性能テスト。今回の比較実験ではケース設計まで（ページ件数の機能確認は FR-011・FR-040 の単体ケースで実施）",
    },
    {
        "case_id": "UT-EXC-005", "requirement_id": "NFR-PF-11", "related_adr": ["ADDR-003"],
        "category": "LOAD",
        "title": "負荷終了後に全在庫単位の在庫数量と全注文の金額整合を確認する",
        "conditions": ["NFR-PF-05 の負荷の終了後"],
        "expected": "全在庫単位の在庫数量・全注文の金額が整合する",
        "reason": "負荷テストの実測。今回の比較実験ではケース設計まで（実施対象外）",
    },
    {
        "case_id": "UT-EXC-006", "requirement_id": "NFR-PF-15", "related_adr": ["ADDR-017"],
        "category": "ENDURANCE",
        "title": "2時間の連続負荷で応答時間とメモリ使用量の推移を記録する",
        "conditions": ["2時間の連続負荷"],
        "expected": "応答時間・メモリ使用量が増加し続けない",
        "reason": "長時間の耐久テスト。今回の比較実験ではケース設計まで（実施対象外）",
    },
    {
        "case_id": "UT-EXC-007", "requirement_id": "NFR-OM-13", "related_adr": ["ADDR-011"],
        "category": "OPERATIONS_MEASUREMENT",
        "title": "ENV-01 で違反行を1件含む定義ファイルを投入し投入件数0件を確認、修正後の再実行で件数一致を確認する運用テスト",
        "conditions": ["ENV-01 の運用操作（管理コマンド）", "違反行1件を含む定義ファイル→修正版"],
        "expected": "1回目は投入件数0件、2回目は定義ファイルの件数と一致",
        "reason": "ENV-01 での運用テストの実測。今回の比較実験ではケース設計まで（全件取消し・再実行で重複しないことの機能確認は FR-060 の単体ケースで実施）",
    },
    {
        "case_id": "UT-EXC-008", "requirement_id": "NFR-OM-04", "related_adr": ["ADDR-011"],
        "category": "OPERATIONS_MEASUREMENT",
        "title": "注文作成後の ENV-01 で既存データを削除してから投入する指定で実行し、ENV-01 が初期状態に戻ることを確認する運用テスト",
        "conditions": ["ENV-01 の運用操作（--reset）"],
        "expected": "注文・カートが0件、定義ファイルの件数で投入され、監査ログは1件追記",
        "reason": "ENV-01 での運用テストの実測。今回の比較実験ではケース設計まで（--reset の削除範囲の機能確認は FR-060 の単体ケースで実施）",
    },
    {
        "case_id": "UT-EXC-009", "requirement_id": "NFR-MG-07", "related_adr": ["ADDR-011"],
        "category": "OPERATIONS_MEASUREMENT",
        "title": "移行リハーサルで違反行を含む定義ファイルで失敗させた後、修正版で再実行して所要時間を計測する",
        "conditions": ["移行リハーサル（VDC-04）"],
        "expected": "NFR-MG-07 の所要時間の目標を満たす",
        "reason": "移行リハーサルの所要時間計測。今回の比較実験ではケース設計まで（実施対象外）",
    },
]


def parse_ids(line):
    match = TRACE.match(line)
    if not match:
        return []
    return [token.strip() for token in match.group("v").split(",") if token.strip()]


def preceding_trace(lines, index):
    """定義（decorator を含む）の直前の `# trace:` 行の ID 一覧。index は decorator または def の 0 始まり行番号。"""
    cursor = index - 1
    return parse_ids(lines[cursor]) if cursor >= 0 else []


def first_comment(lines, node):
    for number in range(node.body[0].lineno - 1, node.end_lineno):
        stripped = lines[number].strip()
        if stripped.startswith("#") and not stripped.startswith("# trace"):
            return stripped.lstrip("#").strip()
    return None


def criteria_for(name, uses_db):
    lowered = name.lower()
    result = set()
    if any(key in lowered for key in ("invalid", "validation", "rejected", "reject", "missing", "bad", "malformed",
                                       "unreadable", "non_", "violation", "errors", "unknown", "unsafe", "ignores",
                                       "wrong", "requires")):
        result.add("invalid-input")
    if any(key in lowered for key in ("boundary", "length", "threshold", "expiry", "ten", "fifty", "twenty",
                                       "minimum", "inactivity", "window", "254", "above", "exceeding", "beyond",
                                       "huge", "thirty", "limit", "extends")):
        result.add("boundary-value")
    if any(key in lowered for key in ("not_found", "forbidden", "anonymous", "access", "unauthenticated", "csrf",
                                       "escaped", "password", "hash", "token", "session", "log", "secret",
                                       "authorization", "role", "other", "admin", "without_values", "only_allowed",
                                       "internal", "fixation", "cookie", "safe_return", "append_only", "cannot_be",
                                       "bearer", "disallowed", "permission")):
        result.add("security")
    if any(key in lowered for key in ("failure", "exception", "rolls_back", "rollback", "system_error", "timeout",
                                       "connection", "fallback", "integration_error", "exhausted", "integrity",
                                       "cannot_be_recorded", "broken", "deleted", "declin", "interrupted",
                                       "lookup", "store", "waits")):
        result.add("exception")
    if uses_db:
        result.add("database")
    if not result & {"invalid-input", "exception", "boundary-value"} or "success" in lowered:
        result.add("normal-case")
    return [item for item in CRITERIA_ORDER if item in result]


def collect():
    cases = []
    for path in sorted((ROOT / "app").glob("*/tests/unit/test_*.py")):
        relative = path.relative_to(ROOT / "app").as_posix()
        source = path.read_text(encoding="utf-8")
        lines = source.split("\n")
        tree = ast.parse(source)
        module_db = "pytestmark = pytest.mark.django_db" in source
        header = parse_ids(lines[0])
        entries = []
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                entries.append((node, None))
            elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                for child in node.body:
                    if isinstance(child, ast.FunctionDef) and child.name.startswith("test"):
                        entries.append((child, node))
        for node, owner in entries:
            start = (node.decorator_list[0].lineno if node.decorator_list else node.lineno) - 1
            ids = preceding_trace(lines, start)
            if not ids and owner is not None:
                owner_start = (owner.decorator_list[0].lineno if owner.decorator_list else owner.lineno) - 1
                ids = preceding_trace(lines, owner_start)
            ids = ids or header
            requirement_ids = [identifier for identifier in ids if REQ.match(identifier)]
            design_ids = [identifier for identifier in ids if DESIGN.match(identifier)]
            body = ast.get_source_segment(source, node) or ""
            decorator_text = " ".join(ast.unparse(d) for d in node.decorator_list)
            params = {arg.arg for arg in node.args.args}
            uses_db = module_db or "django_db" in decorator_text
            uses_mock = any(word in body for word in ("mock.", "monkeypatch", "_Stub", "SlowGateway", "_Slow"))
            variants = 0
            parametrized = False
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and ast.unparse(decorator.func).endswith("parametrize"):
                    parametrized = True
                    try:
                        variants = max(variants, 1) * len(ast.literal_eval(decorator.args[1]))
                    except (ValueError, SyntaxError, TypeError):
                        pass
            node_id = f"{relative}::{owner.name}::{node.name}" if owner else f"{relative}::{node.name}"
            conditions = [
                "DB：一時DBコンテナ（pytest-django が test_<POSTGRES_DB> を作成・破棄）" if uses_db else "DB：使用しない",
                "現在日時：試験支援（ADDR-006）で固定" if TIME_FIXTURES & params else "現在日時：固定しない（判定に用いない）",
            ]
            if uses_mock:
                conditions.append("外部依存・障害：Mock/Stub で再現")
            if parametrized:
                conditions.append(f"入力パターン：{variants}通り（parametrize）" if variants else "入力パターン：parametrize")
            if "transaction=True" in decorator_text:
                conditions.append("DB：トランザクション分離（別スレッド・別接続の勧告ロック）")
            comment = first_comment(lines, node)
            title = node.name.removeprefix("test_").replace("_", " ")
            cases.append({
                "node": node_id,
                "app": relative.split("/", 1)[0],
                "test_file": f"app/{relative}",
                "requirement_ids": requirement_ids,
                "design_ids": design_ids,
                "title": f"{title}（{comment}）" if comment else title,
                "conditions": conditions,
                "criteria": criteria_for(node.name, uses_db),
                "database": "CONTAINER" if uses_db else ("MOCK" if uses_mock else "NOT_APPLICABLE"),
            })
    return cases


def basis(requirement_ids, registry):
    for identifier in requirement_ids:
        row = registry.get(identifier)
        if row and "FUNCTIONAL" in row["categories"]:
            return identifier
    raise ValueError(f"No FUNCTIONAL basis requirement in {requirement_ids}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", type=int, required=True)
    args = parser.parse_args()
    context = execution_scope.context(ROOT)
    registry = {row["requirement_id"]: row for row in execution_scope.load(ROOT)["requirements"]}
    previous = json.loads(PLAN.read_text(encoding="utf-8")) if PLAN.exists() else None
    known = {}
    counters = {}
    if previous:
        for case in previous["cases"]:
            for node in case.get("test_nodes_planned", []):
                known[node] = case
            prefix, number = case["case_id"].rsplit("-", 1)
            counters[prefix] = max(counters.get(prefix, 0), int(number))
    cases = []
    nodes = {}
    for item in collect():
        if item["node"] in known:
            existing = known[item["node"]]
            cases.append(existing)
            nodes[existing["case_id"]] = [item["node"]]
            continue
        prefix = f"UT-{APP_CODES[item['app']]}"
        counters[prefix] = counters.get(prefix, 0) + 1
        case_id = f"{prefix}-{counters[prefix]:03d}"
        case = {
            "case_id": case_id,
            "origin": "AI_GENERATED",
            "generation_stage": "GAP_FILL" if previous else "INITIAL",
            "requirement_id": ", ".join(item["requirement_ids"]),
            "related_adr": item["design_ids"],
            "title": item["title"],
            "conditions": item["conditions"],
            "criteria": item["criteria"],
            "database_strategy": item["database"],
            "test_file": item["test_file"],
            "execution_type": "AUTOMATED",
            "test_nodes_planned": [item["node"]],
            "execution_scope": {"category": "FUNCTIONAL", "basis_requirement_id": basis(item["requirement_ids"], registry),
                                "reason": "機能検証（単体テスト）。比較実験の実施対象"},
        }
        cases.append(case)
        nodes[case_id] = [item["node"]]
    if previous:
        missing = [case["case_id"] for case in previous["cases"]
                   if case.get("test_nodes_planned") and case["case_id"] not in nodes]
        if missing:
            raise SystemExit("Planned test functions were removed; deleting cases is forbidden: " + ", ".join(missing))
    existing_designs = {case["case_id"]: case for case in (previous or {}).get("cases", [])}
    for design in EXCLUDED_DESIGNS:
        if design["case_id"] in existing_designs:
            cases.append(existing_designs[design["case_id"]])
            continue
        cases.append({
            "case_id": design["case_id"],
            "origin": "AI_GENERATED",
            "generation_stage": "GAP_FILL" if previous else "INITIAL",
            "requirement_id": design["requirement_id"],
            "related_adr": design["related_adr"],
            "title": design["title"],
            "conditions": design["conditions"],
            "expected": design["expected"],
            "criteria": [],
            "execution_type": "AUTOMATABLE",
            "execution_scope": {"category": design["category"], "basis_requirement_id": design["requirement_id"],
                                "reason": design["reason"]},
        })
    plan = {
        "schema_version": 1,
        "run_id": RUN_ID,
        "kind": "unit",
        "execution_scope": context,
        "generated_by": "Unit Test Agent（reports/unit-test/tools/build_unit_plan.py）",
        "source_of_expected_results": "docs/requirements（FR・NFR・UC の AC）、docs/addr（ADDR-001〜ADDR-015・ADDR-017）",
        "cases": cases,
    }
    errors = execution_scope.plan_errors(ROOT, plan, complete=False)
    if errors:
        raise SystemExit("; ".join(errors))
    PLAN.parent.mkdir(parents=True, exist_ok=True)
    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    spec = {
        "plan": "reports/unit-test/unit-test-plan.json",
        "execution_round": args.round,
        "working_directory": "app",
        "environment": {"DJANGO_SETTINGS_MODULE": "config.settings_test",
                        # JUnit の classname をリポジトリ基準のモジュール名（app.accounts.tests.unit.test_x）にする。
                        # pytest の rootdir は app/ のため既定は accounts.tests.unit.test_x となり、trace_check.py の
                        # symbol_status（ソースのリポジトリ相対パスと完全一致）で単体テストが NOT_RUN になるのを防ぐ。
                        "PYTEST_ADDOPTS": "--junit-prefix=app"},
        "case_nodes": nodes,
        "case_checks": {},
    }
    SPEC.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    targets = sum(1 for case in cases if not execution_scope.excluded(case))
    print(f"cases={len(cases)} targets={targets} excluded={len(cases) - targets}")


if __name__ == "__main__":
    main()
