"""reports/unit-test/coverage.json（coverage.py の生 JSON、分岐計測有効）から coverage-summary.json を作る。

Unit Test Validator（.github/skills/unit-test/scripts/validate_unit_test.py）が読む statements・branches・functions・lines の
pct を、同じ実行の生 JSON の件数だけから算出する（古いレポート・行網羅率から分岐網羅率を補完しない）。
- statements／lines：coverage.py は行単位で計測するため、どちらも num_statements と covered_lines から求める。
- branches：totals.num_branches と covered_branches（meta.branch_coverage が真でなければ失敗する）。
- functions：各ファイルの functions のうち実行文を持つ関数（モジュール直下の "" を除く）を母数とし、1行以上実行された関数を
  covered とする。
使い方（リポジトリルートで）: python reports/unit-test/tools/coverage_summary.py
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "reports/unit-test/coverage.json"
OUTPUT = ROOT / "reports/unit-test/coverage-summary.json"


def metric(covered, total):
    return {"covered": covered, "total": total, "pct": round(100 * covered / total, 2) if total else 100.0}


def main():
    raw = SOURCE.read_bytes()
    data = json.loads(raw)
    if data.get("meta", {}).get("branch_coverage") is not True:
        print("[FAIL] coverage.json is not branch-enabled", file=sys.stderr)
        return 1
    totals = data["totals"]
    functions_total = 0
    functions_covered = 0
    for item in data["files"].values():
        for name, function in item.get("functions", {}).items():
            if not name:
                continue
            summary = function["summary"]
            if summary["num_statements"] == 0:
                continue
            functions_total += 1
            if summary["covered_lines"] > 0:
                functions_covered += 1
    lines = metric(totals["covered_lines"], totals["num_statements"])
    summary = {
        "total": {
            "statements": lines,
            "branches": metric(totals["covered_branches"], totals["num_branches"]),
            "functions": metric(functions_covered, functions_total),
            "lines": dict(lines),
        },
        "tool": f"coverage.py {data['meta']['version']}（branch=True）",
        "source": "reports/unit-test/coverage.json",
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source_timestamp": data["meta"]["timestamp"],
        "measured_files": len(data["files"]),
    }
    OUTPUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary["total"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
