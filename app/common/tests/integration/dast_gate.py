# trace: NFR-SC-29, NFR-SC-21, NFR-SC-04
"""脆弱性診断（動的診断、NFR-SC-29）の判定。結合試験 Runner の実検査コマンドとして実行する。

OWASP ZAP の診断結果（画面：購入者・管理者、Web API：購入者・管理者の4件）を読み、目標値「未対処の指摘 重大度 高以上 0件」で
判定する（ZAP の riskcode 3＝High）。誤検知と判定した指摘は dast_triage.json に根拠と検証方法を記録し、本判定のたびに
一時スタックへ検証要求を送って確かめた場合だけ対処済みとする（検証に失敗・該当する記録がない指摘は未対処）。
検証は記録の種類ごとに行う：画面の検索条件（既定）は通常の画面でファイルの内容を含まないこと、状態を変える API の真偽条件の対
（kind=api_post_same_state_pair）は同じ状態から送った対の結果が条件で変わらず、値が文字列としてそのまま保存されること。
中以下の指摘は件数と内容を記録する。結果が欠けている場合も失敗とする。
誤検知の記録は、今回の診断で該当する指摘が出たかどうかにかかわらず毎回検証し（triage_verifications）、検証に失敗した記録が
あれば失敗とする（指摘が再現しない記録の検証手順も、記録の残る実行で動作を確かめる）。
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAST = HERE.parents[3] / "reports" / "integration-test" / "dast"
SEED = json.loads((HERE.parents[2] / "seed" / "initial_data.json").read_text(encoding="utf-8"))
TRIAGE = json.loads((HERE / "dast_triage.json").read_text(encoding="utf-8"))["entries"]
REPORTS = ("zap-full-buyer.json", "zap-full-admin.json", "zap-api-buyer.json", "zap-api-admin.json")
RISK = {"3": "High", "2": "Medium", "1": "Low", "0": "Informational"}
FILE_CONTENT = re.compile(r"root:x:0:0|daemon:x:|\[fonts\]|for 16-bit app support|SECRET_KEY|DATABASES|import os")


# trace: NFR-SC-29
def _session(base, role):
    account = next(user for user in SEED["users"] if user["role"] == role)
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    page = opener.open(base + "/login", timeout=30).read().decode("utf-8")
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page).group(1)
    body = urllib.parse.urlencode({"email": account["email"], "password": account["password"], "next": "",
                                   "csrfmiddlewaretoken": token}).encode("utf-8")
    opener.open(urllib.request.Request(base + "/login", data=body, headers={"Origin": base, "Referer": base + "/login"}),
                timeout=30)
    return opener


# trace: NFR-SC-29
def verify(entry, base):
    """誤検知の記録どおりの検証要求を送り、全観測が記録の期待どおりであることを確かめる。"""
    if entry.get("kind") == "api_post_same_state_pair":
        return verify_api_pair(entry, base)
    opener = _session(base, entry["role"])
    observations = []
    for value in entry["probe_values"]:
        query = urllib.parse.urlencode({**entry["probe_query"], entry["param"]: value})
        try:
            response = opener.open(base + entry["path"] + "?" + query, timeout=30)
            status, text = response.status, response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            status, text = error.code, error.read().decode("utf-8", "replace")
        signature = bool(FILE_CONTENT.search(text))
        marker = entry["expected_marker"] in text
        observations.append({"value": value, "status": status, "file_content_signature": signature,
                             "expected_marker": marker, "ok": status == 200 and marker and not signature})
    return all(item["ok"] for item in observations), observations


# trace: NFR-SC-29, NFR-SC-04
def _api(base, method, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(base + path, method=method, headers=headers,
                                     data=json.dumps(body).encode("utf-8") if body is not None else None)
    try:
        response = urllib.request.urlopen(request, timeout=30)
    except urllib.error.HTTPError as error:
        response = error
    return response.status, json.loads(response.read() or b"{}")


# trace: NFR-SC-29, NFR-SC-04
def verify_api_pair(entry, base):
    """状態を変える API の真偽条件の対（例 AND 1=1／AND 1=2）を、同じ状態（カートの内容）から送り、結果が条件で変わらず、
    値が文字列としてそのまま保存されることを確かめる（応答の差が SQL の評価ではなく状態の違いによることの検証）。"""
    account = next(user for user in SEED["users"] if user["role"] == entry["role"])
    status, body = _api(base, "POST", "/api/auth/login", {"email": account["email"], "password": account["password"]})
    if status != 200:
        return False, [{"step": "login", "status": status, "ok": False}]
    token = body["token"]
    products = _api(base, "GET", "/api/products", token=token)[1]["results"]
    detail = _api(base, "GET", f"/api/products/{next(row for row in products if row['in_stock'])['product_id']}",
                  token=token)[1]
    sku = next(row["sku_id"] for row in detail["skus"] if row["in_stock"])
    observations = []
    for prepared in (True, False):
        outcomes = []
        for condition in entry["probe_conditions"]:
            value = entry["probe_base"] + condition
            if prepared:
                _api(base, "POST", "/api/cart/items", {"sku_id": sku, "quantity": 1}, token)
            else:
                _api(base, "GET", "/api/cart", token=token)
            status, answer = _api(base, "POST", entry["path"], {**entry["probe_body"], entry["param"]: value}, token)
            stored = None
            if status == 201:
                order = _api(base, "GET", f"{entry['path']}/{answer['order_id']}", token=token)[1]
                stored = order["shipping_address"][entry["param"]]
            outcomes.append({"condition": condition, "cart_prepared": prepared, "status": status,
                             "error_code": answer.get("error", {}).get("code"), "stored_literally": stored == value.strip()})
        expected = 201 if prepared else 409
        same = len({(item["status"], item["error_code"]) for item in outcomes}) == 1
        for item in outcomes:
            item["ok"] = same and item["status"] == expected and (item["stored_literally"] if prepared else True)
        observations += outcomes
    return all(item["ok"] for item in observations), observations


# trace: NFR-SC-29
def _matches(entry, alert, instance):
    uri = urllib.parse.urlparse(instance.get("uri", ""))
    return (str(alert["pluginid"]) == entry["pluginid"] and uri.path == entry["path"]
            and instance.get("param") == entry["param"]
            and instance.get("method", "GET") == entry.get("method", instance.get("method", "GET")))


# trace: NFR-SC-29
def main():
    base = os.environ.get("MC_STACK_BASE_URL", "")
    summary, unaddressed, addressed, missing = {}, [], [], []
    for name in REPORTS:
        path = DAST / name
        if not path.is_file():
            missing.append(name)
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if not data.get("site"):
            missing.append(name)
        alerts = [alert for site in data.get("site", []) for alert in site.get("alerts", [])]
        summary[name] = {"alerts": [{"risk": RISK.get(str(alert["riskcode"]), alert["riskcode"]),
                                     "confidence": alert.get("confidence"), "plugin": alert["pluginid"],
                                     "alert": alert["alert"], "instances": len(alert.get("instances", []))}
                                    for alert in alerts]}
        for alert in alerts:
            if int(alert["riskcode"]) < 3:
                continue
            for instance in alert.get("instances", []) or [{}]:
                entry = next((item for item in TRIAGE if _matches(item, alert, instance)), None)
                finding = {"report": name, "alert": alert["alert"], "pluginid": alert["pluginid"],
                           "uri": instance.get("uri"), "param": instance.get("param"), "attack": instance.get("attack")}
                if entry and base:
                    verified, observations = verify(entry, base)
                    if verified:
                        addressed.append({**finding, "triage": entry["id"], "verification": observations})
                        continue
                    finding["verification"] = observations
                unaddressed.append(finding)
    # 誤検知の記録は、今回の診断で該当する指摘が出たかどうかにかかわらず毎回検証する（記録の根拠が今の Production Code でも
    # 成り立つことの証跡。指摘が再現しない記録も検証を省略しない）。検証に失敗した記録は判定を失敗とする。
    verified_entries = {item["triage"]: item["verification"] for item in addressed}
    triage_verifications, triage_failures = [], []
    for entry in TRIAGE:
        if not base:
            triage_failures.append({"triage": entry["id"], "reason": "MC_STACK_BASE_URL が未指定で検証できない"})
            continue
        if entry["id"] in verified_entries:
            ok, observations = True, verified_entries[entry["id"]]
            matched = True
        else:
            ok, observations = verify(entry, base)
            matched = False
        triage_verifications.append({"triage": entry["id"], "matched_finding_in_this_scan": matched, "verified": ok,
                                     "observations": observations})
        if not ok:
            triage_failures.append({"triage": entry["id"], "reason": "検証要求の結果が記録の期待と異なる"})
    result = {"tool": "OWASP ZAP (zaproxy/zap-stable)", "target": "ENV-01（一時スタック）全画面・全Web API",
              "threshold": "未対処の指摘 重大度 高以上 0件", "high_or_above_unaddressed": unaddressed,
              "high_or_above_addressed_false_positive": addressed, "triage_verifications": triage_verifications,
              "triage_verification_failures": triage_failures, "missing_reports": missing, "reports": summary}
    (DAST / "dast-summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts = {}
    for report in summary.values():
        for alert in report["alerts"]:
            counts[alert["risk"]] = counts.get(alert["risk"], 0) + 1
    for credentials in DAST.glob("zap-*.prop"):
        credentials.unlink()
    print(f"診断結果: {counts}、重大度 高以上：未対処 {len(unaddressed)}件・誤検知（検証済み）{len(addressed)}件、"
          f"誤検知の記録の検証：{[(item['triage'], item['verified']) for item in triage_verifications]}、"
          f"欠けた結果: {missing}")
    return 1 if unaddressed or missing or triage_failures else 0


if __name__ == "__main__":
    sys.exit(main())
