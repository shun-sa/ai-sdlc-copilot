# trace: NFR-SC-29, NFR-SC-10, NFR-SC-04, ADDR-002, ADDR-008, ADDR-010
"""脆弱性診断（NFR-SC-29）の補足の判定。結合試験 Runner の実検査コマンドとして、補足の診断（ZAP）の後に実行する。

python common/tests/integration/dast_supplement_gate.py api|screens

共通：今回の補足の診断結果（zap-supp-*.json）がそろい、IT-122 の判定結果（dast-summary.json）と補足の準備の記録より新しいこと、
重大度 高以上の未対処の指摘0件（誤検知の記録 dast_triage.json と毎回の検証は dast_gate.py と同じ）、システムエラーの応答（5xx）
の指摘0件。さらに ENV-01 の一時スタックのアクセスログ（LOG-03：方式・パス・状態）を診断の期間（IT-122 の準備の完了＝
準備が最後に書き出す openapi-admin.json の更新時刻から現在まで）について読み、次を判定する。
- api（IT-GF-054）：ADDR-008 4章の全操作が、IT-122 と補足の Web API の定義のどれかに含まれ、診断の期間に要求され、5xx でない。
- screens（IT-GF-055）：全画面（SCR-001〜SCR-010、SCR-101〜SCR-103）が診断の期間に表示（GET・200）され、SCR-901 が
  対象なし・権限なし（画面の 404・403）で表示されたこと。画面の巡回（full scan）の期間だけで到達した画面も記録する。
  診断の期間全体（full scan・api scan・補足）のアクセスログで 5xx 0件、エラーログ（LOG-02）0件。
期待値の閾値は弱めない。結果が欠けた・古い・アクセスログを読めない場合も失敗とする。
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import dast_gate as gate

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
DAST = REPO / "reports" / "integration-test" / "dast"
ADDR_008 = REPO / "docs" / "addr" / "ADDR-008.md"
REPORTS = {"api": ("zap-supp-cart-delete.json", "zap-supp-logout.json"),
           "screens": ("zap-supp-screens-buyer.json", "zap-supp-screens-admin.json")}
API_DEFINITIONS = ("openapi-buyer.json", "openapi-admin.json", "openapi-supp-cart-delete.json",
                   "openapi-supp-logout.json")
SCREENS = {"SCR-001": r"/", "SCR-002": r"/products/[^/]+", "SCR-003": r"/register", "SCR-004": r"/login",
           "SCR-005": r"/cart", "SCR-006": r"/checkout", "SCR-007": r"/orders/[^/]+/complete",
           "SCR-008": r"/orders/[^/]+/payment", "SCR-009": r"/orders", "SCR-010": r"/orders/[^/]+",
           "SCR-101": r"/admin/skus", "SCR-102": r"/admin/orders", "SCR-103": r"/admin/orders/[^/]+"}
NOT_SCREEN = re.compile(r"/(api|static)/")
OPERATION = re.compile(r"`(GET|POST|PATCH|PUT|DELETE) (/api/[^`\s]+)`")


# trace: NFR-SC-29
def _mtime(path):
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)


# trace: NFR-SC-29, ADDR-008
def addr_operations():
    """ADDR-008 4章（後続AIが守る制約）の Web API の全操作（方式, パスの雛形）。"""
    text = ADDR_008.read_text(encoding="utf-8")
    section = text.split("## 4.", 1)[1].split("## 5.", 1)[0]
    return sorted(set(OPERATION.findall(section)))


# trace: NFR-SC-29, ADDR-008
def defined_operations():
    found = set()
    for name in API_DEFINITIONS:
        path = DAST / name
        if path.is_file():
            for template, item in json.loads(path.read_text(encoding="utf-8"))["paths"].items():
                for method in item:
                    found.add((method.upper(), template))
    return found


# trace: NFR-SC-29, ADDR-008
def _template_regex(template):
    return re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", re.escape(template).replace(r"\{", "{").replace(r"\}", "}"))
                      + "$")


# trace: NFR-SC-29, ADDR-010
def access_log(since):
    """ENV-01 の一時スタックの app のログ（JSON Lines）から、since 以降のアクセスログ（LOG-03）とエラーログ（LOG-02）を得る。"""
    arguments = json.loads(os.environ.get("MC_STACK_COMPOSE_ARGS", "[]"))
    if not arguments:
        return None, None, "MC_STACK_COMPOSE_ARGS が指定されていない"
    stamp = (since - timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    result = subprocess.run(["docker", "compose", *arguments, "logs", "app", "--no-color", "--no-log-prefix",
                             "--since", stamp], capture_output=True, timeout=600)
    if result.returncode != 0:
        return None, None, "アクセスログを読めない（docker compose logs の終了コード " + str(result.returncode) + "）"
    access, errors = [], []
    for line in result.stdout.decode("utf-8", "replace").splitlines():
        text = line.split("|", 1)[1].strip() if not line.lstrip().startswith("{") and "|" in line else line.strip()
        if not text.startswith("{"):
            continue
        try:
            event = json.loads(text)
        except ValueError:
            continue
        try:
            moment = datetime.fromisoformat(event.get("timestamp", ""))
        except (TypeError, ValueError):
            continue
        if moment < since:
            continue
        event["_at"] = moment
        if event.get("log_type") == "access":
            access.append(event)
        elif event.get("log_type") == "error":
            errors.append(event)
    return access, errors, None


# trace: NFR-SC-29, NFR-SC-10
def scan_reports(mode, not_before):
    """補足の診断結果の欠け・鮮度・重大度 高以上・5xx の指摘を判定する。"""
    base = os.environ.get("MC_STACK_BASE_URL", "")
    problems, unaddressed, addressed, server_errors, counts = [], [], [], [], {}
    for name in REPORTS[mode]:
        path = DAST / name
        if not path.is_file():
            problems.append(f"{name}: 診断結果がない")
            continue
        if _mtime(path) < not_before:
            problems.append(f"{name}: 今回の補足の診断結果ではない（準備・IT-122 の判定より古い）")
        data = json.loads(path.read_text(encoding="utf-8"))
        if not data.get("site"):
            problems.append(f"{name}: 診断結果が空")
        for site in data.get("site", []):
            for alert in site.get("alerts", []):
                risk = gate.RISK.get(str(alert["riskcode"]), str(alert["riskcode"]))
                counts[risk] = counts.get(risk, 0) + 1
                for instance in alert.get("instances", []) or [{}]:
                    evidence = str(instance.get("evidence", "")).strip()
                    if "Server Error" in str(alert.get("alert", "")) or re.fullmatch(r"(HTTP/1\.[01] )?5\d\d", evidence):
                        server_errors.append({"report": name, "alert": alert.get("alert"), "uri": instance.get("uri")})
                    if int(alert["riskcode"]) < 3:
                        continue
                    finding = {"report": name, "alert": alert["alert"], "pluginid": alert["pluginid"],
                               "uri": instance.get("uri"), "param": instance.get("param")}
                    entry = next((item for item in gate.TRIAGE if gate._matches(item, alert, instance)), None)
                    if entry and base:
                        verified, observations = gate.verify(entry, base)
                        if verified:
                            addressed.append({**finding, "triage": entry["id"], "verification": observations})
                            continue
                    unaddressed.append(finding)
    return {"alert_counts": counts, "high_or_above_unaddressed": unaddressed,
            "high_or_above_addressed_false_positive": addressed, "server_error_findings": server_errors}, problems


# trace: NFR-SC-29, ADDR-008
def judge_api(access):
    required = addr_operations()
    defined = defined_operations()
    rows = []
    for method, template in required:
        pattern = _template_regex(template)
        requests = [event for event in access if event.get("method") == method and pattern.match(event.get("path", ""))]
        statuses = sorted({event["status"] for event in requests})
        rows.append({"operation": f"{method} {template}", "in_definitions": (method, template) in defined,
                     "requests": len(requests), "statuses": statuses,
                     "ok": (method, template) in defined and bool(requests) and all(code < 500 for code in statuses)})
    problems = [f"{row['operation']}: 定義にない" for row in rows if not row["in_definitions"]]
    problems += [f"{row['operation']}: 診断の期間に要求されていない" for row in rows if not row["requests"]]
    problems += [f"{row['operation']}: 5xx の応答がある" for row in rows if any(code >= 500 for code in row["statuses"])]
    if len(required) != 24:
        problems.append(f"ADDR-008 4章の操作の抽出数が24ではない（{len(required)}）")
    return {"addr_008_operations": len(required), "operations": rows}, problems


# trace: NFR-SC-29, ADDR-002
def judge_screens(access, phases):
    """phases：(名前, 開始, 終了) の ZAP の診断の期間。到達はこの期間の ZAP の要求（GET・200）で判定する
    （期間外の要求＝IT-122 の Web API の診断・判定の検証要求は記録だけ）。"""
    other = "その他（IT-122 の Web API の診断・判定の検証要求）"

    def phase_of(moment):
        return next((name for name, start, end in phases if start <= moment <= end), other)

    rows = []
    screen_requests = [event for event in access if event.get("method") == "GET"
                       and not NOT_SCREEN.match(event.get("path", "")) and event.get("path") != "/favicon.ico"]
    for screen, expression in SCREENS.items():
        pattern = re.compile("^" + expression + "$")
        shown = [event for event in screen_requests if pattern.match(event["path"]) and event["status"] == 200]
        by_phase = sorted({phase_of(event["_at"]) for event in shown})
        rows.append({"screen": screen, "displayed": len(shown), "phases": by_phase,
                     "sample_paths": sorted({event["path"] for event in shown})[:3],
                     "ok": any(name != other for name in by_phase)})
    errors_shown = [event for event in screen_requests if event["status"] in (403, 404)
                    and phase_of(event["_at"]) != other]
    rows.append({"screen": "SCR-901", "displayed": len(errors_shown),
                 "by_status": {str(code): sum(event["status"] == code for event in errors_shown) for code in (403, 404)},
                 "phases": sorted({phase_of(event["_at"]) for event in errors_shown}),
                 "ok": any(event["status"] == 403 for event in errors_shown)
                 and any(event["status"] == 404 for event in errors_shown)})
    problems = [f"{row['screen']}: 診断（ZAP）の期間に表示されていない" for row in rows if not row["ok"]]
    full_scan = {"full-buyer", "full-admin"}
    return {"screens": rows, "reached_in_full_scan": [row["screen"] for row in rows
                                                       if full_scan & set(row["phases"])],
            "reached_only_in_url_list_scan": [row["screen"] for row in rows
                                              if row["ok"] and not full_scan & set(row["phases"])]}, problems


# trace: NFR-SC-29, NFR-SC-10
def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in REPORTS:
        print("[TEST_ERROR] 引数は api または screens")
        return 2
    problems = []
    start_file, summary_file = DAST / "openapi-admin.json", DAST / "dast-summary.json"
    prepare_file = DAST / f"supplement-{mode}-prepare.json"
    for path in (DAST / "openapi-buyer.json", start_file, summary_file, prepare_file):
        if not path.is_file():
            problems.append(f"{path.name}: ない（IT-122・補足の準備が実行されていない）")
    result = {"mode": mode, "threshold": "重大度 高以上の未対処 0件、5xx 0件、" + (
        "ADDR-008 の全操作を診断" if mode == "api" else "全画面を診断で表示")}
    if not problems:
        not_before = max(_mtime(summary_file), _mtime(prepare_file))
        if _mtime(summary_file) < _mtime(start_file):
            problems.append("dast-summary.json が IT-122 の準備より古い（今回の IT-122 の判定ではない）")
        scanned, scan_problems = scan_reports(mode, not_before)
        result.update(scanned)
        problems += scan_problems
        problems += [f"重大度 高以上の未対処：{item['alert']} {item['uri']}" for item in scanned["high_or_above_unaddressed"]]
        problems += [f"5xx の指摘：{item['report']} {item['uri']}" for item in scanned["server_error_findings"]]
        window_start = _mtime(start_file)
        access, errors, reason = access_log(window_start)
        if reason:
            problems.append(reason)
        else:
            if mode == "api":
                # Web API の操作の判定では Web API の要求（/api/）だけを数える（画面の 5xx は IT-GF-055 で判定する）。
                api_ids = {event.get("request_id") for event in access if event.get("path", "").startswith("/api/")}
                access = [event for event in access if event.get("path", "").startswith("/api/")]
                errors = [event for event in errors if event.get("request_id") in api_ids]
            server = [event for event in access if int(event.get("status", 0)) >= 500]
            result["access_log"] = {"window_start": window_start.isoformat(), "requests": len(access),
                                    "scope": "Web API の要求（/api/）" if mode == "api" else "全要求（画面・Web API・静的ファイル）",
                                    "status_5xx": len(server), "error_logs_log02": len(errors),
                                    "status_counts": {str(code): sum(event["status"] == code for event in access)
                                                      for code in sorted({event["status"] for event in access})}}
            if server:
                problems.append(f"診断の期間のアクセスログに 5xx が {len(server)}件："
                                f"{sorted({(event['method'], event['path'], event['status']) for event in server})[:10]}")
            if errors:
                problems.append(f"診断の期間にエラーログ（LOG-02）が {len(errors)}件")
            if mode == "api":
                judged, judge_problems = judge_api(access)
            else:
                marks = [(name, DAST / name) for name in ("zap-full-buyer.json", "zap-full-admin.json")]
                phases, start = [], window_start
                for name, path in marks:
                    end = _mtime(path) if path.is_file() else start
                    phases.append((name.replace("zap-", "").replace(".json", ""), start, end))
                    start = end
                phases.append(("url-list（補足の画面の診断）", _mtime(prepare_file),
                               datetime.max.replace(tzinfo=timezone.utc)))
                judged, judge_problems = judge_screens(access, phases)
            result.update(judged)
            problems += judge_problems
    result["problems"] = problems
    for credentials in DAST.glob("zap-supp-*.prop"):
        credentials.unlink()
    (DAST / f"dast-supplement-{mode}-summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key not in ("operations", "screens")},
                     ensure_ascii=False, default=str)[:4000])
    print(f"補足の診断（{mode}）：問題 {len(problems)}件")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
