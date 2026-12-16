# trace: NFR-SC-10, NFR-SC-29, NFR-SC-04
"""脆弱性診断（OWASP ZAP）の結果にシステムエラーの応答（5xx）が0件であることの判定（GAP_FILL、実検査コマンド）。

同じ結合試験 Runner の実行で IT-122 が出力した診断結果（画面：購入者・管理者、Web API：購入者・管理者の4件）を読み、
ZAP の「A Server Error response code was returned by the server」と、応答の状態が 5xx の指摘を数える（同じ pluginid 100000 の
「A Client Error response code…」（4xx：入力エラー・認証エラー・対象なし等の期待どおりの応答）は数えない）。
期待値：0件（NFR-SC-04：攻撃的な入力でも入力エラーまたは通常の処理となりデータベースの操作のエラー0件、NFR-SC-10：
想定の状況で内部情報を含むシステムエラーにしない、LOG-02：利用者が原因の入力ではシステムエラーにしない）。
診断結果が今回の Runner の実行で作られたこと（pytest の JUnit より新しく、IT-122 の判定結果 dast-summary.json より古い）を
確かめ、古い結果・欠けた結果は失敗とする。
"""
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[3] / "reports" / "integration-test"
DAST = OUT / "dast"
REPORTS = ("zap-full-buyer.json", "zap-full-admin.json", "zap-api-buyer.json", "zap-api-admin.json")
# ZAP の pluginid 100000 は「A Server Error response code…」（5xx）と「A Client Error response code…」（4xx）の両方に使われる。
# 4xx（入力エラー・認証エラー・対象なし等）は期待どおりの応答のため数えず、5xx だけを数える。
SERVER_ERROR_ALERT = "Server Error"
STATUS_5XX = re.compile(r"(HTTP/1\.[01] )?5\d\d")


# trace: NFR-SC-29
def _fresh(path, junit, summary):
    modified = path.stat().st_mtime
    return junit.is_file() and summary.is_file() and junit.stat().st_mtime <= modified <= summary.stat().st_mtime


# trace: NFR-SC-10, NFR-SC-29
def main():
    junit, summary = OUT / "junit.xml", DAST / "dast-summary.json"
    problems, findings, digests = [], [], {}
    for name in REPORTS:
        path = DAST / name
        if not path.is_file():
            problems.append(f"{name}: 診断結果がない")
            continue
        if not _fresh(path, junit, summary):
            problems.append(f"{name}: 今回の実行の診断結果ではない（JUnit・dast-summary.json との前後関係が合わない）")
        digests[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        data = json.loads(path.read_text(encoding="utf-8"))
        if not data.get("site"):
            problems.append(f"{name}: 診断結果が空")
        for site in data.get("site", []):
            for alert in site.get("alerts", []):
                for instance in alert.get("instances", []) or [{}]:
                    evidence = str(instance.get("evidence", "")).strip()
                    if SERVER_ERROR_ALERT in str(alert.get("alert", "")) or STATUS_5XX.fullmatch(evidence):
                        findings.append({"report": name, "alert": alert.get("alert"), "pluginid": alert.get("pluginid"),
                                         "method": instance.get("method"), "uri": instance.get("uri"),
                                         "param": instance.get("param"), "evidence": evidence[:80]})
    result = {"threshold": "システムエラーの応答（5xx）0件", "server_errors": findings, "problems": problems,
              "reports_sha256": digests}
    print(json.dumps(result, ensure_ascii=False, indent=1))
    print(f"システムエラーの応答：{len(findings)}件、結果の問題：{len(problems)}件")
    return 1 if findings or problems else 0


if __name__ == "__main__":
    sys.exit(main())
