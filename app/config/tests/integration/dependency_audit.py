# trace: NFR-SC-11, ADDR-017
"""依存ライブラリの脆弱性診断（NFR-SC-11、VUL-09）。結合試験 Runner の実検査コマンドとして実行する。

app/requirements.txt・app/requirements-dev.txt の全依存（推移的な依存を含む、実際にインストールされた版）を、
公開されている脆弱性情報（OSV：PyPA Advisory Database・GitHub Advisory Database を集約）と照合し、
CVSS 7.0 以上（CVSS v3 の基本値。値がない場合は GitHub の重大度 HIGH／CRITICAL）を1件でも含めば失敗とする。
重大度を判定できない脆弱性も「7.0 未満と確認できない」ため失敗とする。終了コード：0＝該当なし、1＝該当あり、2＝照合不能。
"""
import importlib.metadata as metadata
import json
import math
import re
import sys
import urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parents[3]
REPORT = APP.parent / "reports" / "integration-test" / "dependency-audit.json"
OSV = "https://api.osv.dev/v1"
WEIGHTS = {
    "AV": {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}, "AC": {"L": 0.77, "H": 0.44},
    "UI": {"N": 0.85, "R": 0.62}, "C": {"H": 0.56, "L": 0.22, "N": 0}, "I": {"H": 0.56, "L": 0.22, "N": 0},
    "A": {"H": 0.56, "L": 0.22, "N": 0},
}


# trace: NFR-SC-11
def _roundup(value):
    integer = round(value * 100000)
    return integer / 100000.0 if integer % 10000 == 0 else (math.floor(integer / 10000) + 1) / 10.0


# trace: NFR-SC-11
def cvss3_base_score(vector):
    """CVSS v3.x の基本値（FIRST の計算式）。"""
    metrics = dict(part.split(":", 1) for part in vector.split("/")[1:])
    scope_changed = metrics["S"] == "C"
    privileges = {"N": 0.85, "L": 0.68 if scope_changed else 0.62, "H": 0.5 if scope_changed else 0.27}[metrics["PR"]]
    iss = 1 - (1 - WEIGHTS["C"][metrics["C"]]) * (1 - WEIGHTS["I"][metrics["I"]]) * (1 - WEIGHTS["A"][metrics["A"]])
    impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15 if scope_changed else 6.42 * iss
    exploitability = 8.22 * WEIGHTS["AV"][metrics["AV"]] * WEIGHTS["AC"][metrics["AC"]] * privileges * \
        WEIGHTS["UI"][metrics["UI"]]
    if impact <= 0:
        return 0.0
    if scope_changed:
        return _roundup(min(1.08 * (impact + exploitability), 10))
    return _roundup(min(impact + exploitability, 10))


# trace: NFR-SC-11
def _requirements():
    roots = []
    for name in ("requirements.txt", "requirements-dev.txt"):
        for line in (APP / name).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                roots.append(re.split(r"[=\[]", line)[0])
                if "[binary]" in line:
                    roots.append(line.split("[")[0] + "-binary")
    return roots


# trace: NFR-SC-11
def installed_closure():
    from packaging.markers import Marker

    seen, queue = {}, _requirements()
    while queue:
        name = queue.pop()
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in seen:
            continue
        dist = metadata.distribution(name)
        seen[key] = dist.version
        for requirement in dist.requires or []:
            if "extra ==" in requirement:
                continue
            parts = requirement.split(";", 1)
            if len(parts) == 2 and not Marker(parts[1]).evaluate():
                continue
            queue.append(re.split(r"[\s<>=!~;\[(]", requirement, maxsplit=1)[0])
    return dict(sorted(seen.items()))


# trace: NFR-SC-11
def _post(path, payload):
    request = urllib.request.Request(OSV + path, data=json.dumps(payload).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(request, timeout=60).read())


# trace: NFR-SC-11
def _get(path):
    return json.loads(urllib.request.urlopen(OSV + path, timeout=60).read())


# trace: NFR-SC-11
def severity_of(vulnerability, depth=0):
    scores = [cvss3_base_score(item["score"]) for item in vulnerability.get("severity", [])
              if item.get("type") == "CVSS_V3" and item.get("score", "").startswith("CVSS:3")]
    if scores:
        return max(scores), "CVSS_V3"
    label = str(vulnerability.get("database_specific", {}).get("severity", "")).upper()
    if label in ("LOW", "MODERATE", "MEDIUM", "HIGH", "CRITICAL"):
        return {"LOW": 3.9, "MODERATE": 6.9, "MEDIUM": 6.9, "HIGH": 8.9, "CRITICAL": 10.0}[label], "GHSA_SEVERITY"
    if depth == 0:
        for alias in vulnerability.get("aliases", []):
            if alias.startswith("GHSA-"):
                try:
                    return severity_of(_get("/vulns/" + alias), depth + 1)
                except OSError:
                    continue
    return None, "UNKNOWN"


# trace: NFR-SC-11
def main():
    packages = installed_closure()
    try:
        batch = _post("/querybatch", {"queries": [{"package": {"name": name, "ecosystem": "PyPI"}, "version": version}
                                                  for name, version in packages.items()]})
        findings = []
        for (name, version), result in zip(packages.items(), batch["results"]):
            for item in result.get("vulns", []):
                detail = _get("/vulns/" + item["id"])
                if detail.get("withdrawn"):
                    continue
                score, source = severity_of(detail)
                findings.append({"package": name, "version": version, "id": item["id"], "score": score,
                                 "score_source": source, "aliases": detail.get("aliases", [])})
    except OSError as error:
        print(f"[ENVIRONMENT_ERROR] 脆弱性情報を照合できません: {type(error).__name__}")
        return 2
    blocking = [item for item in findings if item["score"] is None or item["score"] >= 7.0]
    report = {"database": "OSV (https://osv.dev)", "packages": packages, "findings": findings,
              "blocking_threshold": "CVSS 7.0 以上または重大度を判定できない", "blocking": blocking}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"照合した依存ライブラリ: {len(packages)}件、既知の脆弱性: {len(findings)}件、CVSS 7.0 以上: {len(blocking)}件")
    for item in findings:
        print(f"  {item['package']} {item['version']} {item['id']} score={item['score']} ({item['score_source']})")
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
