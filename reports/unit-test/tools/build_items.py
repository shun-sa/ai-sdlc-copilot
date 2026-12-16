"""Unit Test の項目表 JSON（初回 round=1 後・完了時）を、計画と Runner の実行証跡から作る。

- 初回（--stage initial）：reports/unit-test/round-1/ に固定した scoped-execution.json・junit.xml から作り、
  reports/unit-test/unit-test-items-round1.json に保存する。既に存在する場合は上書きしない（初回結果の上書き禁止）。
- 完了時（--stage final）：reports/unit-test/ の最新の scoped-execution.json・junit.xml から作り、
  reports/unit-test/unit-test-items-final.json に保存する（初回との比較・同じ初回コホートの完了時率を併記）。
従来の summary.pass_rate／all_planned_pass_rate は「実施対象 PASS 数 ÷ 対象外を含む全計画ケース数 ×100」、
execution_summary.execution_pass_rate は「実施対象 PASS 数 ÷ 全実施対象数 ×100」（.github/execution_scope.py の counts）。
使い方（リポジトリルートで）: python reports/unit-test/tools/build_items.py --stage initial|final
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".github"))
import execution_scope  # noqa: E402

FOLDER = ROOT / "reports/unit-test"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(plan, results):
    mapped = {row["case_id"]: row for row in results["case_results"]}
    items = []
    for case in plan["cases"]:
        result = mapped[case["case_id"]]
        item = {
            "テスト項目番号": case["case_id"],
            "テスト項目概要": case["title"],
        }
        for index, condition in enumerate(case.get("conditions", []), start=1):
            item[f"実施条件{index}"] = condition
        item.update({
            "要件参照": case["requirement_id"],
            "設計参照": ", ".join(case.get("related_adr", [])),
            "適用Criterion": ", ".join(case.get("criteria", [])),
            "実施区分": case["execution_scope"]["category"],
            "実施区分の根拠要件": case["execution_scope"]["basis_requirement_id"],
            "実施区分の理由": case["execution_scope"]["reason"],
            "生成段階": case["generation_stage"],
            "結果": result["result"],
            "実施": result["executed"],
        })
        if case.get("expected"):
            item["期待結果"] = case["expected"]
        if result.get("junit"):
            item["JUnit"] = [f"{row['classname']}::{row['name']}" for row in result["junit"]]
        items.append(item)
    return items


def summary_of(plan, results):
    counts = execution_scope.counts(plan["cases"], results["case_results"])
    return {
        "pass_rate": counts["all_planned_pass_rate"],
        "all_planned_pass_rate": counts["all_planned_pass_rate"],
        "execution_pass_rate": counts["execution_pass_rate"],
        "planned_total": counts["planned_total"],
        "execution_target_total": counts["execution_target_total"],
        "excluded_total": counts["excluded_total"],
        "passed": counts["passed"],
    }, counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("initial", "final"), required=True)
    args = parser.parse_args()
    plan_path = FOLDER / "unit-test-plan.json"
    plan = load(plan_path)
    if args.stage == "initial":
        source = FOLDER / "round-1"
        output = FOLDER / "unit-test-items-round1.json"
        if output.exists():
            raise SystemExit("Initial round-1 item table already exists; overwriting is forbidden")
    else:
        source = FOLDER
        output = FOLDER / "unit-test-items-final.json"
    results = load(source / "scoped-execution.json")
    summary, counts = summary_of(plan, results)
    document = {
        "schema_version": 1,
        "run_id": plan["run_id"],
        "kind": "unit",
        "stage": "INITIAL_ROUND_1" if args.stage == "initial" else "COMPLETION",
        "execution_round": results["execution_round"],
        "execution_scope": execution_scope.context(ROOT),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "plan": {"path": "reports/unit-test/unit-test-plan.json", "sha256": digest(plan_path)},
            "scoped_execution": {"path": (source / "scoped-execution.json").relative_to(ROOT).as_posix(),
                                 "sha256": digest(source / "scoped-execution.json")},
            "junit": {"path": (source / "junit.xml").relative_to(ROOT).as_posix(),
                      "sha256": digest(source / "junit.xml"), "runner_junit_sha256": results["junit_sha256"]},
        },
        "summary": summary,
        "execution_summary": counts,
        "columns": ["テスト項目番号", "テスト項目概要", "実施条件1", "実施条件2", "実施条件3", "実施条件4", "要件参照", "設計参照",
                    "適用Criterion", "実施区分", "結果"],
        "items": rows(plan, results),
    }
    if args.stage == "final":
        initial = load(FOLDER / "unit-test-items-round1.json")
        initial_ids = {item["テスト項目番号"] for item in initial["items"]}
        gap_fill = sorted(case["case_id"] for case in plan["cases"] if case["generation_stage"] == "GAP_FILL")
        cohort = [case for case in plan["cases"] if case["case_id"] in initial_ids]
        cohort_results = {"case_results": [row for row in results["case_results"] if row["case_id"] in initial_ids]}
        _, cohort_counts = summary_of({"cases": cohort}, cohort_results)
        document["comparison"] = {
            "initial_round_1": initial["summary"],
            "completion": summary,
            "initial_cohort_at_completion": {
                "all_planned_pass_rate": cohort_counts["all_planned_pass_rate"],
                "execution_pass_rate": cohort_counts["execution_pass_rate"],
                "planned_total": cohort_counts["planned_total"],
                "execution_target_total": cohort_counts["execution_target_total"],
                "excluded_total": cohort_counts["excluded_total"],
            },
            "gap_fill_case_ids": gap_fill,
            "note": "ケース追加（GAP_FILL）がある場合は単純な率の増減だけで評価しない",
        }
    output.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(document["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
