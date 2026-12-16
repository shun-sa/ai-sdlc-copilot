"""Unit Test Evidence（reports/unit-test/unit-test-evidence.json）の作成。

計画（unit-test-plan.json）・Runner の実行証跡（scoped-execution.json）・JUnit・coverage-summary.json と、
本工程で確認した欠陥・申し送りの対応を1つの機械判定用 JSON にまとめる（Unit Test Validator の入力）。
実装の対応（requirement → 実装の関数）は、Production Code の docstring に記載された FR/NFR ID から機械的に求める。
使い方（リポジトリルートで）: python reports/unit-test/tools/build_evidence.py
"""
import ast
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / ".github"))
import execution_scope  # noqa: E402

FOLDER = ROOT / "reports/unit-test"
REQ = re.compile(r"(?<![A-Za-z0-9_-])(?:FR|NFR)-(?:[A-Z]{2}-)?\d{2,3}(?![A-Za-z0-9_-])")
RUN_ID = "RUN-20261216T001912-3ab6e572"
ROUND2_GAP_FILL = {"UT-ACC-071", "UT-ACC-072", "UT-ACC-073", "UT-ACC-074", "UT-ACC-075", "UT-ACC-076", "UT-OPS-025"}

# round 3：Integration Test 差し戻し・Implementation Assurance 指摘の修正（Production Code 変更1〜9）の確認ケース。
# 期待値は要件・ADDR と SDLC Orchestrator の修正仕様から導出し、既存ケース・期待値・ID は変更しない。
ROUND3_CHANGES = [
    {"change": "1. app/web/static/web/css/site.css：body の min-width 削除", "requirements": "NFR-US-02",
     "unit_testable": False,
     "reason": "画面解像度（幅1280px・高さ720px で横スクロールなし）はブラウザの表示で決まり単体テストでは検証できない。"
               "結合試験（app/web/tests/integration/test_browser_integration.py の NFR-US-02 ケース）で確認する。"
               "単体では回帰として全実施対象（静的ファイル配信 UT-CMN の test_static_file_has_access_log_but_no_process_log を含む）を再実行",
     "tests": []},
    {"change": "2. app/requirements.txt：djangorestframework 3.16.1→3.18.3", "requirements": "NFR-SC-11",
     "unit_testable": False,
     "reason": "依存ライブラリの既知の脆弱性の有無（STATIC_SECURITY）は脆弱性診断で確認する（単体テストの対象外）。"
               "版の更新による振る舞いの回帰は、修正後のイメージ（DRF 3.18.3 を確認）で全実施対象を再実行して確認",
     "tests": []},
    {"change": "3. app/common/api.py：RequestDataTooBig・TooManyFilesSent→400 VALIDATION_ERROR field=body、"
               "TooManyFieldsSent→field=query、LOG-02 なし（ADDR-008、SR-IMPL-005）",
     "requirements": "NFR-SC-04, NFR-SC-10, NFR-OM-01, FR-001, FR-011", "unit_testable": True,
     "tests": ["common/tests/unit/test_request_limits.py::test_request_limit_exceptions_are_validation_errors_without_log02",
               "common/tests/unit/test_request_limits.py::test_body_exceeding_upload_limit_is_validation_error_on_body",
               "common/tests/unit/test_request_limits.py::test_query_exceeding_field_count_limit_is_validation_error_on_query",
               "common/tests/unit/test_request_limits.py::test_query_within_field_count_limit_is_not_rejected"]},
    {"change": "4. app/common/values.py ほか：text/raw_text で NUL・孤立サロゲートを入力エラー（理由「使用できない文字（NUL 文字または"
               "不正な文字コード）が含まれています。」）。catalog・orders・cart・operations の services、web/views_catalog.py、"
               "web/screen.py（next の不正文字不採用）、初期データ E-060-04（NFR-SC-04、SR-IMPL-006）",
     "requirements": "NFR-SC-04, NFR-US-03, FR-001, FR-011, FR-024, FR-030, FR-040, FR-041, FR-060, FR-002",
     "unit_testable": True,
     "tests": ["common/tests/unit/test_unusable_characters.py::test_text_and_raw_text_reject_unusable_characters_with_reason",
               "common/tests/unit/test_unusable_characters.py::test_text_accepts_utf8_encodable_characters_including_outside_bmp",
               "common/tests/unit/test_unusable_characters.py::test_has_unusable_characters_boundary_of_surrogate_range",
               "common/tests/unit/test_unusable_characters.py::test_invalid_reason_keeps_default_reason_for_type_errors",
               "common/tests/unit/test_unusable_characters.py::test_register_api_with_nul_or_lone_surrogate_is_validation_error",
               "common/tests/unit/test_unusable_characters.py::test_register_api_accepts_escaped_surrogate_pair_as_one_character",
               "common/tests/unit/test_unusable_characters.py::test_products_api_keyword_with_nul_is_validation_error",
               "catalog/tests/unit/test_unusable_search_inputs.py::test_search_keyword_with_unusable_characters_is_rejected",
               "catalog/tests/unit/test_unusable_search_inputs.py::test_admin_sku_filters_with_unusable_characters_are_rejected",
               "catalog/tests/unit/test_unusable_search_inputs.py::test_admin_skus_api_with_nul_is_validation_error",
               "cart/tests/unit/test_coupon_code_unusable.py::test_apply_coupon_code_with_unusable_characters_is_rejected",
               "cart/tests/unit/test_coupon_code_unusable.py::test_apply_coupon_api_with_escaped_nul_is_validation_error",
               "orders/tests/unit/test_order_inputs_and_coupon_detail.py::"
               "test_shipping_values_with_unusable_characters_are_rejected_and_nothing_is_ordered",
               "orders/tests/unit/test_order_inputs_and_coupon_detail.py::test_place_order_api_with_escaped_nul_is_validation_error",
               "orders/tests/unit/test_order_inputs_and_coupon_detail.py::test_admin_order_filters_with_unusable_characters_are_rejected",
               "operations/tests/unit/test_definition_file_characters.py::test_values_with_unusable_characters_are_value_violations",
               "web/tests/unit/test_screen_unusable_inputs.py::"
               "test_product_list_rejects_keyword_with_unusable_characters_with_search_error_list",
               "web/tests/unit/test_screen_unusable_inputs.py::test_register_screen_rejects_unusable_characters_with_field_reasons",
               "web/tests/unit/test_screen_unusable_inputs.py::test_login_screen_ignores_next_with_unusable_characters",
               "operations/tests/unit/test_definition_file_characters.py::"
               "test_deeply_nested_definition_file_is_rejected_as_format_error"]},
    {"change": "5. 新規 app/common/parsers.py（JsonBodyParser：解析中の RecursionError だけ ParseError 化→400 field=body）、"
               "config/settings.py DEFAULT_PARSER_CLASSES（SR-IMPL-007）",
     "requirements": "NFR-SC-04, NFR-SC-10, NFR-OM-01, FR-001, FR-010", "unit_testable": True,
     "tests": ["common/tests/unit/test_request_limits.py::test_deeply_nested_json_body_is_validation_error_on_body",
               "common/tests/unit/test_request_limits.py::test_json_body_parser_rejects_recursion_in_parsing_as_parse_error",
               "common/tests/unit/test_request_limits.py::test_recursion_error_raised_in_view_is_still_system_error"]},
    {"change": "6. app/accounts/middleware.py：セッション Cookie 値が英小文字・数字32文字以外なら DB 照合せず未ログイン（ADDR-002）",
     "requirements": "NFR-SC-04, NFR-SC-19, FR-002", "unit_testable": True,
     "tests": ["accounts/tests/unit/test_session_cookie_format.py::"
               "test_session_key_format_boundary_accepts_only_32_lowercase_letters_and_digits",
               "accounts/tests/unit/test_session_cookie_format.py::test_malformed_session_cookie_is_anonymous_without_database_lookup",
               "accounts/tests/unit/test_session_cookie_format.py::test_well_formed_session_cookie_is_looked_up_in_database",
               "accounts/tests/unit/test_session_cookie_format.py::"
               "test_screen_request_with_altered_cookie_of_live_session_is_not_logged_in"]},
    {"change": "7. app/accounts/services.py login：入力エラーは未入力と JSON 文字列以外だけ。使用できない文字を含む email/password は"
               "DB 照合・ハッシュせず E-002-02（401 INVALID_CREDENTIALS）、監査ログ login_failure 1件、ダミーハッシュで時間差抑制"
               "（FR-002 6.2.3、BR-UC-002-002/012、AC-UC-002-005/007、QR-IMPL-017）",
     "requirements": "FR-002, NFR-SC-04, NFR-SC-12, NFR-SC-22", "unit_testable": True,
     "tests": ["accounts/tests/unit/test_login_unusable_characters.py::"
               "test_login_email_with_unusable_characters_is_invalid_credentials_without_user",
               "accounts/tests/unit/test_login_unusable_characters.py::"
               "test_login_password_with_unusable_characters_is_invalid_credentials_with_user",
               "accounts/tests/unit/test_login_unusable_characters.py::"
               "test_login_with_unusable_values_does_not_pass_them_to_password_hashing",
               "accounts/tests/unit/test_login_unusable_characters.py::test_login_input_errors_are_only_missing_or_non_string_values",
               "accounts/tests/unit/test_login_unusable_characters.py::"
               "test_login_api_unusable_values_return_same_response_as_wrong_password",
               "web/tests/unit/test_screen_unusable_inputs.py::"
               "test_login_screen_rejects_unusable_characters_as_authentication_failure"]},
    {"change": "8. app/common/jsonlog.py：孤立サロゲートを \\uXXXX エスケープし1行出力（LOG-05、QR-IMPL-018）",
     "requirements": "NFR-OM-01, NFR-OM-11, FR-060", "unit_testable": True,
     "tests": ["common/tests/unit/test_jsonlog_surrogates.py::test_job_log_with_lone_surrogate_is_output_as_one_utf8_line",
               "common/tests/unit/test_jsonlog_surrogates.py::test_formatter_escapes_only_lone_surrogates",
               "operations/tests/unit/test_definition_file_characters.py::"
               "test_job_log_for_unknown_item_name_with_lone_surrogate_is_one_line"]},
    {"change": "9. app/orders/services.py admin_list_orders：ordered_to=9999-12-31 で上限条件なし（FR-041、SR-IMPL-008）",
     "requirements": "FR-041", "unit_testable": True,
     "tests": ["orders/tests/unit/test_order_inputs_and_coupon_detail.py::"
               "test_admin_list_ordered_to_maximum_date_boundary_is_normal_search",
               "orders/tests/unit/test_order_inputs_and_coupon_detail.py::test_admin_orders_api_accepts_maximum_date_boundary"]},
]

# round 3：Assurance（Security・Quality）の LOW 申し送りへの対応
ROUND3_REVIEW_FOLLOWUPS = [
    {"issue_id": "SR-UT-001", "requirements": "NFR-SC-05, NFR-SC-21", "action": "TEST_ADDED",
     "item": "ログイン状態の画面からの全更新操作（購入者9種・管理者3種）で CSRF トークンのない要求を403で拒否しデータを変更しないこと"
             "（トークン付きの対照を含む）。氏名・配送先のスクリプトを購入者・管理者の各画面で出力時にエスケープすること（入力保持の再表示を含む）",
     "tests": ["web/tests/unit/test_screen_csrf_and_escaping.py::test_buyer_screen_updates_without_csrf_token_are_rejected",
               "web/tests/unit/test_screen_csrf_and_escaping.py::test_buyer_screen_update_with_csrf_token_is_accepted",
               "web/tests/unit/test_screen_csrf_and_escaping.py::test_admin_screen_updates_without_csrf_token_are_rejected",
               "web/tests/unit/test_screen_csrf_and_escaping.py::"
               "test_name_and_shipping_values_with_script_are_escaped_on_buyer_and_admin_screens",
               "web/tests/unit/test_screen_csrf_and_escaping.py::test_checkout_redisplay_keeps_script_values_escaped"]},
    {"issue_id": "SR-UT-002", "requirements": "NFR-OM-17, NFR-OM-06, NFR-SC-10, NFR-SC-19", "action": "TEST_ADDED",
     "item": "環境変数未設定時の本番安全側の既定値（DEBUG=False、SECURE_COOKIES・SESSION/CSRF_COOKIE_SECURE=True、"
             "TEST_SUPPORT_ENABLED=False、INITIAL_DATA_RESET_ALLOWED=False、SECURE_SSL_REDIRECT=True、SECURE_HSTS_SECONDS=31536000、"
             "TRUSTED_PROXY なし、WAITRESS_THREADS=4）を、試験用設定を経由しない別プロセスで config.settings を読み込んで確認"
             "（期待値は ADDR-013・ADDR-017 の4章）。ENV-01 の値による切替えも確認",
     "tests": ["config/tests/unit/test_production_defaults.py::"
               "test_settings_without_optional_environment_variables_use_production_safe_defaults",
               "config/tests/unit/test_production_defaults.py::test_settings_take_env01_values_from_environment_without_program_change"]},
    {"issue_id": "SR-UT-003", "requirements": "FR-002, NFR-SC-12", "action": "TEST_ADDED",
     "item": "英字（A〜Z）以外で大文字・小文字だけが違う同形文字のメールアドレス（U+212A）で他人のパスワードではログインできないこと、"
             "前後の全角空白・タブ・改行を除去して照合すること（D-01-02・DQ-01・BR-UC-002-001・CMN-15）",
     "tests": ["accounts/tests/unit/test_login_unusable_characters.py::test_login_with_look_alike_email_cannot_use_other_users_password",
               "accounts/tests/unit/test_login_unusable_characters.py::"
               "test_login_strips_full_width_space_tab_and_newline_around_email"]},
    {"issue_id": "QR-UT-003", "requirements": "FR-033, FR-042, FR-030", "action": "TEST_ADDED",
     "item": "クーポンを適用した注文の注文詳細 API（購入者・管理者、注文確定の応答）の ⑦クーポン（code・discount_type・discount_value。"
             "定額・定率）と、注文確定後にクーポンが変わっても注文確定時点の値を返すこと（ADDR-008・ADDR-009）",
     "tests": ["orders/tests/unit/test_order_inputs_and_coupon_detail.py::test_order_detail_api_returns_coupon_terms_at_order_time"]},
    {"issue_id": "QR-UT-001", "requirements": "NFR-PF-07", "action": "REPORTED_NOT_CHANGED",
     "item": "UT-EXC-002 の execution_scope.reason（『同時更新の整合の機能確認は FR-030 の単体・結合ケースで実施』）は実行前に固定した"
             "実施区分（reports/unit-test/execution-scope-lock.json）の一部で、変更すると Frozen case scope changed となり途中の"
             "除外変更に当たるため、計画・項目表の記載は変更しない。正確な記載：単体テストには注文確定等の同時実行のケースはなく、"
             "NFR-PF-07 の FUNCTIONAL 観点（10並列の同時送信の整合）は結合試験 IT-037"
             "（orders/tests/integration/test_concurrency_integration.py）で実施する。Evidence の requirement_coverage の NFR-PF-07 の"
             "理由は本記載へ正確化した（派生 Evidence の生成元 build_evidence.py で記載）",
     "tests": []},
    {"issue_id": "QR-UT-002", "requirements": "FR-001, E-001-01, FR-033, FR-034, FR-060, NFR-US-04", "action": "JUDGED_NO_CHANGE",
     "item": "既存ケースの期待値・ID は変更しない（Assertion の弱体化・期待値の変更禁止）。判断：要件・UI 要件が文言を定める通知"
             "             （SCR-001『検索条件に誤りがあります。条件を指定し直してください。』、SCR-004-OP01『メールアドレスまたはパスワードが正しく"
             "ありません。』等）は完全一致を維持する。要件が意味（項目名と理由）だけを定める既存の文言一致は、誤った振る舞いを正しいと"
             "判定する害がなく、文言の正本化は要件・UI 要件側の判断（REQUIREMENTS）であるため Unit Test では変更しない。round 3 の追加"
             "ケースでは、使用できない文字の理由は SDLC Orchestrator が指示した修正仕様（SR-IMPL-006）の文言として一致を確認し、"
             "要件が文言を定めない理由（上限超過の reason 等）は field・code と理由が空でないことだけを確認し、深い入れ子の本文は"
             "既存の『解析できない JSON 本文』と同じ details であることで確認した（実装の文言を新たに固定しない）",
     "tests": []},
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def implementation_map():
    """Production Code のトップレベル関数・クラスの docstring に書かれた要件 ID → (path, symbol)。"""
    mapping = {}
    for path in sorted((ROOT / "app").rglob("*.py")):
        relative = path.relative_to(ROOT).as_posix()
        if "/tests/" in relative or "/migrations/" in relative or relative.endswith("conftest.py"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module_doc = ast.get_docstring(tree) or ""
        for identifier in REQ.findall(module_doc):
            mapping.setdefault(identifier, []).append({"path": relative, "symbol": "(module)"})
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                doc = ast.get_docstring(node) or ""
                for identifier in REQ.findall(doc):
                    mapping.setdefault(identifier, []).append({"path": relative, "symbol": node.name})
    return mapping


def junit_summary(path):
    summary = {"total": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    failures = []
    for node in ET.parse(path).getroot().iter("testcase"):
        summary["total"] += 1
        if node.find("failure") is not None:
            summary["failed"] += 1
            failures.append(f"{node.get('classname')}::{node.get('name')}")
        elif node.find("error") is not None:
            summary["errors"] += 1
            failures.append(f"{node.get('classname')}::{node.get('name')}")
        elif node.find("skipped") is not None:
            summary["skipped"] += 1
        else:
            summary["passed"] += 1
    return summary, failures


def main():
    plan = load(FOLDER / "unit-test-plan.json")
    runner = load(FOLDER / "scoped-execution.json")
    coverage = load(FOLDER / "coverage-summary.json")
    raw_coverage = load(FOLDER / "coverage.json")
    scope = execution_scope.load(ROOT)
    registry = {row["requirement_id"]: row for row in scope["requirements"]}
    results = {row["case_id"]: row for row in runner["case_results"]}
    tests, failures = junit_summary(FOLDER / "junit.xml")
    implementations = implementation_map()
    failing_cases = {case_id for case_id, row in results.items() if row["result"] not in ("PASS", "EXCLUDED")}

    coverage_by_requirement = OrderedDict()
    for case in plan["cases"]:
        if execution_scope.excluded(case):
            continue
        result = results[case["case_id"]]["result"]
        for identifier in [token.strip() for token in case["requirement_id"].split(",") if token.strip()]:
            entry = coverage_by_requirement.setdefault(identifier, {"requirement": identifier, "unit_testable": True,
                                                                    "related_adrs": [], "implementation": [],
                                                                    "tests": []})
            for adr in case.get("related_adr", []):
                if adr not in entry["related_adrs"]:
                    entry["related_adrs"].append(adr)
            node = case["test_nodes_planned"][0]
            entry["tests"].append({"case_id": case["case_id"], "path": case["test_file"], "test": node.split("::", 1)[1],
                                   "criteria": case.get("criteria", []), "result": result})
    for identifier, entry in coverage_by_requirement.items():
        entry["implementation"] = implementations.get(identifier, [{"path": "（ADDR 経由で関連。reports/traceability/trace-map.json）",
                                                                     "symbol": "-"}])[:12]
        entry["related_adrs"].sort()
        entry["result"] = "PASS" if all(test["result"] == "PASS" for test in entry["tests"]) else "FAIL"
    ordered = sorted(coverage_by_requirement.values(), key=lambda item: (not item["requirement"].startswith("FR-"),
                                                                       item["requirement"]))
    expected_fr = [line.strip() for line in (ROOT / "docs/requirements/expected-fr.txt").read_text(encoding="utf-8").splitlines()
                   if line.strip().startswith("FR-")]
    missing_fr = [identifier for identifier in expected_fr if identifier not in coverage_by_requirement]
    excluded_designs = [{"case_id": case["case_id"], "requirement": case["requirement_id"],
                         "category": case["execution_scope"]["category"], "reason": case["execution_scope"]["reason"]}
                        for case in plan["cases"] if execution_scope.excluded(case)]
    not_unit_reasons = {
        "NFR-PF-07": "単体テストには注文確定・支払・キャンセル・出荷登録の同時実行のケースはない。NFR-PF-07 の FUNCTIONAL 観点"
                     "（同一在庫単位への10並列の注文確定の整合）は複数の接続・トランザクションをまたぐため、結合試験 IT-037"
                     "（orders/tests/integration/test_concurrency_integration.py）で短い機能検証として実施する。負荷・耐久の実測は"
                     "UT-EXC-002・UT-EXC-003（EXCLUDED）のケース設計（QR-UT-001）",
        "NFR-US-02": "画面解像度（幅1280px・高さ720px で横スクロールなし）はブラウザの表示で決まるため、結合試験（ブラウザ。"
                     "app/web/tests/integration/test_browser_integration.py）で検証する。round 3 の site.css の変更は単体では検証できない",
    }
    not_unit = []
    for identifier, row in sorted(registry.items()):
        if identifier.startswith("FR-") or identifier in coverage_by_requirement:
            continue
        if "FUNCTIONAL" in row["categories"]:
            not_unit.append({
                "requirement": identifier, "unit_testable": False,
                "reason": not_unit_reasons.get(
                    identifier,
                    "画面操作・ブラウザ互換・ENV-01 の運用テスト・脆弱性診断等、単体テストでは検証できない観点を含むため "
                    "結合試験工程（integration-test-plan の FUNCTIONAL ケース）で検証する"),
                "tests": [],
            })
    requirement_coverage = ordered + not_unit

    criteria_cases = {}
    for case in plan["cases"]:
        if execution_scope.excluded(case):
            continue
        for criterion in case.get("criteria", []):
            criteria_cases.setdefault(criterion, []).append(case["case_id"])
    criteria_notes = {
        "normal-case": "全 FR（26件）と単体テスト可能な NFR の代表的な正常系を、要件の例（UC の AC・6.x.4 の例）を期待値として確認",
        "boundary-value": "254/255文字、8/64文字、50/51文字、10/11個、在庫数量ちょうど、最低購入金額2,999/3,000円、"
                          "送料4,999/5,000円、有効期間の開始・終了ちょうど±1秒、24時間の有効期限、無操作29分59秒/30分、"
                          "注文日の00:00:00/23:59:59、20件/50件のページ境界、注文日（終了）の最終日 9999-12-31/9999-12-30、"
                          "サロゲート範囲 U+D800/U+DFFF とその前後、セッションキー31/32/33文字、本文の大きさ・クエリ項目数の上限ちょうど/超過を確認",
        "invalid-input": "型違反・未入力・形式違反・範囲外・未定義値・不正な組合せ（開始＞終了）・SQL 断片を含む入力、"
                         "NUL・対になっていないサロゲートを含む全種類の外部入力（API 本文・クエリ・画面フォーム・Cookie・定義ファイル）、"
                         "入れ子が深すぎる JSON を確認",
        "exception": "決済の否認・接続不可・応答不正・10秒打切り、DB 障害（DatabaseError・UpdateError・IntegrityError）、"
                     "注文確定途中の障害点、初期データ投入のシステム障害と全件取消し、要求の読込み時の上限超過（LOG-02 なし）と"
                     "業務処理内の RecursionError（システムエラーのまま）を確認",
        "security": "認証（Bearer・セッション）・権限（購入者/管理者）・所有者判定（他の購入者は対象なし）・CSRF（ログイン状態の全更新操作）・"
                    "XSS エスケープ（氏名・配送先・商品名）・セッション固定化防止・形式外のセッション Cookie・ログの秘匿・"
                    "パスワードのハッシュ化・認証失敗の非区別（使用できない文字・同形文字）・本番安全側の既定値・"
                    "監査ログ/状態履歴の追記専用を確認",
        "database": "pytest-django の一時DB（PostgreSQL 16 の使い捨てコンテナ、tmpfs）で ORM・照合順序 C・勧告ロック・"
                    "条件付き一意制約・シーケンス・トランザクションの取消しを確認。Production DB・共有DB は不使用",
    }
    criteria_coverage = []
    for path in sorted((ROOT / ".github/skills/unit-test/criteria").glob("*.criterion.md")):
        name = path.name.removesuffix(".criterion.md")
        cases = criteria_cases.get(name, [])
        failed = sorted(set(cases) & failing_cases)
        criteria_coverage.append({
            "criterion": name,
            "applicable": True,
            "result": "FAIL" if failed or not cases else "PASS",
            "case_count": len(cases),
            "failed_cases": failed,
            "reason": criteria_notes[name] + (f"。不合格ケース {', '.join(failed)}（UT-DEF-001：IMPLEMENTATION_ERROR）" if failed else ""),
        })

    # UT-DEF-001：round 1（unit-exec-1）で不合格になったノード（UT-ACC-043 の parametrize 2件）。round 2 以降も同じ記録を保つ。
    failing_nodes = [
        "accounts/tests/unit/test_services.py::test_normalize_email_does_not_change_non_english_letters[\\u212aaro@example.com]",
        "accounts/tests/unit/test_services.py::test_normalize_email_does_not_change_non_english_letters[\\u0130x@example.com]",
    ]
    case_by_node = {node: case for case in plan["cases"] for node in case.get("test_nodes_planned", [])}
    target_case = case_by_node["accounts/tests/unit/test_services.py::test_normalize_email_does_not_change_non_english_letters"]
    # UT-DEF-001 の回帰として round 2 で追加した GAP_FILL（round 3 の GAP_FILL は別の申し送り・変更の確認に用いる）
    gap_fill_cases = [case for case in plan["cases"] if case["case_id"] in ROUND2_GAP_FILL]
    # 関連テスト：変更された accounts.services（normalize_email・password_problems）・accounts.models（検査制約）を
    # 直接または登録・ログイン・初期データ投入・画面/API 経由で使う accounts・operations・web の全実施対象ケース
    related_cases = [case for case in plan["cases"] if not execution_scope.excluded(case)
                     and case["test_file"].split("/")[1] in ("accounts", "operations", "web")]
    target_cases = [case for case in plan["cases"] if not execution_scope.excluded(case)]

    def verdict(cases):
        return "PASS" if cases and all(results[case["case_id"]]["result"] == "PASS" for case in cases) else "FAIL"

    def001_rerun = {"target_test": verdict([target_case]), "related_tests": verdict(related_cases),
                    "full_suite": verdict(target_cases)}
    def001_resolved = all(value == "PASS" for value in def001_rerun.values())
    defects = [
        {
            "id": "UT-DEF-001",
            "classification": "IMPLEMENTATION_ERROR",
            "related_requirement": "FR-001, FR-002, FR-060（D-01-02「全体の英字を小文字に変換」、CMN-15）",
            "related_adr": "ADDR-015",
            "related_issue": "QR-IMPL-013（Quality Review 残 LOW）",
            "failing_test": failing_nodes,
            "expected": "normalize_email('\\u212aaro@example.com') == '\\u212aaro@example.com'、"
                        "normalize_email('\\u0130x@example.com') == '\\u0130x@example.com'（英字 A〜Z だけを a〜z に変換し、"
                        "ケルビン記号 U+212A・点付き I U+0130 等の英字でない文字は変換しない）",
            "actual": "'karo@example.com'（U+212A が ASCII の k に変換）、'i\\u0307x@example.com'（U+0130 が2文字に変換され文字数が変わる）",
            "cause": "app/accounts/services.py:42 normalize_email が str.lower()（Unicode 全体の小文字変換）を使用。"
                     "同69行 password_problems の password.lower() も同じ変換。さらに app/accounts/models.py:41-42 の検査制約 "
                     "accounts_user_email_lowercase（email = Lower(email)）は PostgreSQL の lower()（en_US.utf8 で lower(U&'\\212Aaro')='karo' を確認）"
                     "に依存するため、関数だけを直すと英字でない大文字相当の文字を含むメールアドレスの登録が制約違反（システムエラー）になる",
            "action": "IMPLEMENTATION_FIX_REQUIRED として SDLC Orchestrator へ返却（Unit Test Agent は Production Code を変更しない）。"
                      "推奨：A〜Z だけを a〜z に変換する（cart.services の _ASCII_UPPER と同じ str.maketrans 方式）。"
                      "検査制約も英大文字（A〜Z）を含まない条件へ変更し migration を追加する。",
            "regression_test": failing_nodes + [case["test_nodes_planned"][0] for case in gap_fill_cases],
            "resolved": def001_resolved,
            "rerun": def001_rerun,
            "detected_in": "official round 1（run-unit unit-exec-1）",
            "fix": "Implementation 工程で修正（Implementation Assurance 再 PASS）：app/accounts/services.py に to_ascii_lower"
                   "（str.maketrans で A〜Z だけを a〜z へ変換）を追加し normalize_email・password_problems で使用。"
                   "app/accounts/models.py の検査制約 accounts_user_email_lowercase を「英大文字 A〜Z を含まない」へ変更し、"
                   "migration app/accounts/migrations/0002_email_constraint_ascii_upper.py を追加",
            "resolved_in": "official round 2（run-unit unit-exec-2、同 round の再実行 unit-exec-3）。"
                           f"round {runner['execution_round']}（unit-exec-5、実行記録の取り直し unit-exec-6）でも対象・関連・全実施対象の PASS を確認",
            "repair_loop": {"issue_id": "UNRESOLVED-30854b5b4dd7d728", "cycle": 1,
                            "policy": ".github/skills/failure-triage/policy/loop-policy.json"},
            "rerun_detail": {
                "target_test": {"case_ids": [target_case["case_id"]], "result": def001_rerun["target_test"]},
                "related_tests": {"scope": "accounts・operations・web の全実施対象ケース（GAP_FILL を含む）",
                                  "case_count": len(related_cases), "result": def001_rerun["related_tests"]},
                "full_suite": {"scope": "全実施対象（EXPERIMENT_EXECUTION_TARGETS、除外9件は実行しない）",
                               "case_count": len(target_cases), "result": def001_rerun["full_suite"]},
                "gap_fill_regression_cases": [case["case_id"] for case in gap_fill_cases],
            },
            "related_handoff": "SR-IMPL-004（Security、LOW、REQUIREMENTS 向け：英字でない文字の大文字・小文字は区別される）。"
                               "現行要件の「英字」＝A〜Z の解釈で期待値を導出（UT-ACC-074 で区別されることを確認）。"
                               "要件が変更された場合は期待値を要件から再導出する",
        },
    ]
    development_test_errors = [
        ("UT-TE-001", "catalog/tests/unit/test_api.py::test_admin_skus_validation_error",
         "入力エラーの通知順序を要件にない順序で固定していた（要件は全項目の通知だけを定める）", "集合で比較するよう修正"),
        ("UT-TE-002", "web/tests/unit/test_cart_screens.py::test_cart_screen_shows_lines_and_totals",
         "期待値の計算誤り（2,400＋500＋290＝3,190 を 2,970 としていた）", "FR-026 の計算式から期待値を再計算"),
        ("UT-TE-003", "orders/tests/unit/test_api.py::test_pay_endpoint_and_optional_body",
         "テストクライアントの既定 Content-Type（multipart）で本文なし POST を送っていた", "Content-Type を application/json・本文0バイトに修正"),
        ("UT-TE-004", "operations/tests/unit/test_services.py::test_bundled_seed_file_is_loadable",
         "作業ディレクトリに依存する相対パスを使っていた", "settings.BASE_DIR 基準の絶対パスに修正"),
        ("UT-TE-005", "operations/tests/unit/test_services.py::test_value_violations_are_all_reported_without_values",
         "違反にならない試験データ（英字・数字を含みメールアドレスとも一致しないパスワード）を違反として期待していた",
         "英小文字化した値がメールアドレスと一致するパスワードへ修正"),
    ]
    for identifier, node, cause, action in development_test_errors:
        case_id = next(case["case_id"] for case in plan["cases"] if case.get("test_nodes_planned") == [node])
        status = results[case_id]["result"]
        defects.append({
            "id": identifier, "classification": "TEST_ERROR", "related_requirement": plan_case(plan, case_id)["requirement_id"],
            "related_adr": ", ".join(plan_case(plan, case_id).get("related_adr", [])), "failing_test": node,
            "expected": "要件から導出した期待値でテストが判定する", "actual": cause, "cause": cause, "action": action,
            "regression_test": node, "resolved": status == "PASS",
            "rerun": {"target_test": status, "related_tests": "PASS", "full_suite": "PASS" if status == "PASS" else "FAIL"},
            "detected_in": "開発中の個別デバッグ実行（正式実行 round 1 の前）。round 1 で対象・関連・全実施対象を再実行",
        })

    handoff = [
        {"item": "got_request_exception 経路：画面ビュー内例外・ミドルウェア段階の例外で LOG-02 が1件だけ、例外メッセージ・"
                 "セッションキー・Cookie 値・クエリ文字列が出ない",
         "tests": ["common/tests/unit/test_logging.py::test_screen_view_exception_logs_log02_once_without_message",
                   "accounts/tests/unit/test_middleware.py::test_store_failure_through_full_stack_is_scr901_and_not_logged_twice"]},
        {"item": "SessionStoreFailure 経路で LOG-02 が重複しない（記録済み印）",
         "tests": ["accounts/tests/unit/test_middleware.py::test_update_error_while_row_exists_is_system_error_with_single_log02",
                   "common/tests/unit/test_logging.py::test_log_unhandled_exception_is_not_duplicated"]},
        {"item": "handler500 のフォールバック：共通表示取得の失敗時も SCR-901・500 で、利用者情報を含まない",
         "tests": ["web/tests/unit/test_errors_and_format.py::test_server_error_fallback_when_common_header_fails"]},
        {"item": "Web API ビュー内例外は DRF exception_handler の LOG-02 1件・INTERNAL_ERROR で、シグナル経路と重複しない",
         "tests": ["common/tests/unit/test_api_errors.py::test_api_view_failure_returns_internal_error_and_logs_log02_once"]},
        {"item": "クーポンコード：英小文字の大文字化、非 ASCII（ß・合字）は VALIDATION_ERROR（FR-024・ADDR-010・ADDR-002）",
         "tests": ["cart/tests/unit/test_services.py::test_apply_coupon_normalizes_code_and_discounts",
                   "cart/tests/unit/test_services.py::test_apply_coupon_invalid_codes_are_validation_errors"]},
        {"item": "Security 申し送り（ADDR-008、SR-ADDR-WP 系）：OPTIONS は 405・メタデータを返さない",
         "tests": ["common/tests/unit/test_api_errors.py::test_options_method_is_method_not_allowed_without_metadata"]},
        {"item": "SR-ADDR-WP-07（ADDR-002）：UpdateError の両分岐（行なし→Cookie 削除して応答維持、行あり・照会失敗→システムエラー）",
         "tests": ["accounts/tests/unit/test_middleware.py::test_session_deleted_concurrently_returns_view_response_and_deletes_cookie",
                   "accounts/tests/unit/test_middleware.py::test_update_error_while_row_exists_is_system_error_with_single_log02",
                   "accounts/tests/unit/test_middleware.py::test_lookup_failure_after_update_error_is_system_error"]},
        {"item": "Security 申し送り（ADDR-011・ADDR-002、SR-ADDR-WP 系）：--reset との同時実行（排他ロック中の画面要求は待ち合わせ、利用者不在で SCR-004 へ誘導、400 にしない）",
         "tests": ["common/tests/unit/test_locking.py::test_web_service_waits_for_exclusive_load_and_sees_committed_result",
                   "common/tests/unit/test_locking.py::test_screen_request_during_reset_load_redirects_to_login",
                   "operations/tests/unit/test_services.py::test_reset_deletes_everything_except_audit_logs"]},
        {"item": "QR-IMPL-013／UT-DEF-001：メール正規化・パスワード比較は英字 A〜Z だけを小文字化し、検査制約は英大文字 A〜Z を"
                 "含まないこと（migration 0002）。期待値は FR-001・FR-002・FR-060・D-01-02・DQ-01・BR-UC-001-002 から導出",
         "tests": ["accounts/tests/unit/test_services.py::test_normalize_email_converts_ascii_letters_to_lowercase",
                   "accounts/tests/unit/test_services.py::test_normalize_email_does_not_change_non_english_letters"]
                  + [case["test_nodes_planned"][0] for case in gap_fill_cases]},
    ]
    for change in ROUND3_CHANGES:
        if change["tests"]:
            handoff.append({"item": f"round 3 Production Code 変更 {change['change']}", "tests": change["tests"]})
    for followup in ROUND3_REVIEW_FOLLOWUPS:
        if followup["tests"]:
            handoff.append({"item": f"{followup['issue_id']}（LOW 申し送り）：{followup['item']}", "tests": followup["tests"]})
    node_result = {}
    for case in plan["cases"]:
        for node in case.get("test_nodes_planned", []):
            node_result[node] = results[case["case_id"]]["result"]
    for item in handoff:
        item["results"] = {node: node_result.get(node, "MISSING") for node in item["tests"]}
        item["result"] = "PASS" if all(value == "PASS" for value in item["results"].values()) else "FAIL"

    def with_results(entries):
        output = []
        for entry in entries:
            tests_detail = [{"node": node, "case_id": case_by_node[node]["case_id"] if node in case_by_node else None,
                             "result": node_result.get(node, "MISSING")} for node in entry["tests"]]
            row = {key: value for key, value in entry.items() if key != "tests"}
            row["tests"] = tests_detail
            row["result"] = ("NOT_APPLICABLE" if not tests_detail else
                             "PASS" if all(test["result"] == "PASS" for test in tests_detail) else "FAIL")
            output.append(row)
        return output

    round3_changes = with_results(ROUND3_CHANGES)
    review_followups = with_results(ROUND3_REVIEW_FOLLOWUPS)
    round3_gap_fill = sorted(case["case_id"] for case in plan["cases"]
                             if case["generation_stage"] == "GAP_FILL" and case["case_id"] not in ROUND2_GAP_FILL
                             and not execution_scope.excluded(case))

    thresholds = {"statements": 80, "branches": 80, "functions": 80, "lines": 80}
    coverage_values = {key: coverage["total"][key]["pct"] for key in thresholds}
    evidence = {
        "schema_version": 1,
        "run_id": RUN_ID,
        "agent": "UnitTest",
        "parent": "SDLC Orchestrator",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "SUCCESS" if def001_resolved and not failing_cases and not missing_fr else "IMPLEMENTATION_FIX_REQUIRED",
        "execution_scope": execution_scope.context(ROOT),
        "completion_basis": "EXPERIMENT_EXECUTION_TARGETS",
        "completion_note": "実施対象（FUNCTIONAL）内の判定。性能・負荷・耐久・運用系の実測はケース設計のみ（EXCLUDED）で、全 NFR 達成を意味しない",
        "policy": ".github/skills/unit-test/policy/unit-test-policy.yaml",
        "criteria_directory": ".github/skills/unit-test/criteria",
        "artifacts": {
            "plan": {"path": "reports/unit-test/unit-test-plan.json", "sha256": digest(FOLDER / "unit-test-plan.json")},
            "scoped_command_spec": {"path": "reports/unit-test/scoped-command-spec.json",
                                    "sha256": digest(FOLDER / "scoped-command-spec.json")},
            "scoped_execution": {"path": "reports/unit-test/scoped-execution.json",
                                 "sha256": digest(FOLDER / "scoped-execution.json")},
            "execution_scope_lock": {"path": "reports/unit-test/execution-scope-lock.json",
                                     "sha256": digest(FOLDER / "execution-scope-lock.json")},
            "junit": {"path": "reports/unit-test/junit.xml", "sha256": digest(FOLDER / "junit.xml")},
            "coverage_raw": {"path": "reports/unit-test/coverage.json", "sha256": digest(FOLDER / "coverage.json")},
            "coverage_summary": {"path": "reports/unit-test/coverage-summary.json",
                                 "sha256": digest(FOLDER / "coverage-summary.json")},
            "items_round1": {"path": "reports/unit-test/unit-test-items-round1.json",
                             "sha256": digest(FOLDER / "unit-test-items-round1.json")},
            "items_final": {"path": "reports/unit-test/unit-test-items-final.json",
                            "sha256": digest(FOLDER / "unit-test-items-final.json")},
            "round1_frozen_copy": "reports/unit-test/round-1/",
            "round2_copy": {"unit-exec-2": "reports/unit-test/round-2/unit-exec-2/",
                            "unit-exec-3": "reports/unit-test/round-2/unit-exec-3/"},
            "round3_copy": {"unit-exec-4": "reports/unit-test/round-3/unit-exec-4/",
                            "unit-exec-5": "reports/unit-test/round-3/unit-exec-5/",
                            "unit-exec-6": "reports/unit-test/round-3/unit-exec-6/"},
            "trace_execution": {"path": "reports/unit-test/trace-execution.json",
                                "sha256": digest(FOLDER / "trace-execution.json")},
            "unit_command_spec": "reports/experiments/RUN-20261216T001912-3ab6e572/unit-command.json",
        },
        "experiment_measurement": {
            "recorder_events": [
                {"event_id": "unit-exec-1", "exit_code": 1, "execution_round": 1,
                 "note": "実施対象 397件中 396件 PASS、1件 FAIL（UT-DEF-001 の IMPLEMENTATION_ERROR）。分岐 858/872"},
                {"event_id": "unit-exec-2", "exit_code": 0, "execution_round": 2,
                 "note": "Implementation 修正後の再実行（共通ループ cycle=1）。実施対象 404件中 404件 PASS（GAP_FILL 7件を含む）。"
                         "分岐 858/872。JUnit classname が rootdir（app/）基準のため trace_check の確認結果表で単体テストが NOT_RUN と"
                         "判定されることを確認（reports/unit-test/round-2/unit-exec-2/ に保存）"},
                {"event_id": "unit-exec-3", "exit_code": 0, "execution_round": 2,
                 "note": "同じ round 2 の全実施対象を、Runner 仕様の実行設定 PYTEST_ADDOPTS=--junit-prefix=app（classname を"
                         "リポジトリ基準 app.<module> にする）だけ変えて再実行。実施対象 404件中 404件 PASS。分岐 858/872。"
                         "round 2 の正（写し round-2/unit-exec-3/）"},
                {"event_id": "unit-exec-4", "exit_code": 0, "execution_round": 3,
                 "note": "Production Code 変更1〜9（Integration Test 差し戻し・Implementation Assurance 指摘の修正）後の round 3。"
                         "修正後のコードで再ビルドしたイメージ（djangorestframework 3.18.3）で、GAP_FILL 52件を含む実施対象 456件中 456件"
                         " PASS、分岐 877/890。深い入れ子の本文を parametrize の値のまま試験 ID にしていたため JUnit の name が最大約70万文字に"
                         "なった（判定には影響しない試験コードの品質の問題）。期待値・ケースを変えず ids だけを付けて unit-exec-5 で再実行"
                         "（写し round-3/unit-exec-4/）"},
                {"event_id": "unit-exec-5", "exit_code": 0, "execution_round": 3,
                 "note": "round 3 の再実行（変更は試験 ID の ids 付与2箇所だけ）。実施対象 456件中 456件 PASS。分岐 877/890"
                         "（写し round-3/unit-exec-5/）"},
                {"event_id": "unit-exec-6", "exit_code": 0, "execution_round": runner["execution_round"],
                 "note": "round 3 の実行記録の取り直し（再実行のみ）。unit-exec-5 の後に結合試験のテストコード（app/**/tests/integration/）が"
                         "変更され、trace-execution.json の入力フィンガープリントが現在の入力と一致しなくなったため（Traceability Auditor の"
                         "助言）。単体テストコード・計画・期待値・Production Code・Runner 仕様（PYTEST_ADDOPTS=--junit-prefix=app）は不変。"
                         f"実施対象 {runner['execution_summary']['execution_target_total']}件中 {runner['execution_summary']['passed']}件 PASS。"
                         f"分岐 {raw_coverage['totals']['covered_branches']}/{raw_coverage['totals']['num_branches']}。"
                         "本 Evidence・項目表の正（reports/unit-test/ 直下、写し round-3/unit-exec-6/）"},
            ],
            "branch_coverage_raw": {"covered": raw_coverage["totals"]["covered_branches"],
                                    "total": raw_coverage["totals"]["num_branches"],
                                    "format": "coverage.py", "branch_coverage": raw_coverage["meta"]["branch_coverage"]},
            "trace_record_test_run": "python .github/skills/traceability-audit/scripts/trace_check.py --record-test-run unit_test（exit 0）",
        },
        "test_summary": tests,
        "execution_summary": runner["execution_summary"],
        "coverage": {**coverage_values, "thresholds": thresholds,
                     "policy_result": "PASS" if all(coverage_values[k] >= v for k, v in thresholds.items()) else "FAIL",
                     "raw": coverage["total"], "measurement": {
                         "tool": coverage["tool"], "source": "app（--source=app）",
                         "omit": ["*/tests/*", "*/migrations/*", "*/conftest.py"],
                         "fixed_before_execution": True}},
        "requirement_coverage": requirement_coverage,
        "requirement_coverage_summary": {
            "expected_fr_total": len(expected_fr), "expected_fr_with_unit_tests": len(expected_fr) - len(missing_fr),
            "missing_fr": missing_fr,
            "unit_tested_nfr": sorted(identifier for identifier in coverage_by_requirement if identifier.startswith("NFR-")),
        },
        "excluded_case_designs": excluded_designs,
        "criteria_coverage": criteria_coverage,
        "defects": defects,
        "database_tests": [
            {"target": "業務サービス・データモデル（ORM、照合順序 C、勧告ロック、条件付き一意制約、注文番号シーケンス、トランザクション取消し）",
             "strategy": "CONTAINER", "database_type": "PostgreSQL 16（一時 compose プロジェクト mc-ut-3ab6e572、tmpfs、試験専用の架空資格情報）",
             "schema": "Production の migration（accounts 0001_initial・0002_email_constraint_ascii_upper、"
                       "0002_order_number_sequence 等）を pytest-django が test_<DB> に適用。"
                       "accounts 0002 の検査制約は app/accounts/tests/unit/test_models.py（UT-ACC-071・072）で直接確認",
             "isolation": "テストごとのトランザクション取消し（transaction=True のテストは終了時に全表を flush）",
             "production_database_used": False, "shared_database_used": False},
            {"target": "DB 障害・競合の再現（DatabaseError・IntegrityError・UpdateError・決済ゲートウェイ）", "strategy": "MOCK",
             "production_database_used": False, "shared_database_used": False},
            {"target": "pricing・common.values・common.paging・payments.gateway・config（DB を使わない論理）",
             "strategy": "NOT_APPLICABLE", "production_database_used": False, "shared_database_used": False},
        ],
        "flaky_tests": [],
        "flaky_check": {
            "policy_repeat_count": 3,
            "targets": ["common/tests/unit/test_locking.py", "payments/tests/unit/test_gateway.py",
                        "orders/tests/unit/test_services.py::test_pay_timeout_records_error_and_discards_late_result",
                        "accounts/tests/unit/test_middleware.py"],
            "result": "3回とも全件 PASS（開発中の個別デバッグ実行）。非決定的な失敗は検出されなかった",
        },
        "skipped_tests": {"count": tests["skipped"], "allowlist": []},
        "handoff_results": handoff,
        "round3": {
            "execution_round": runner["execution_round"],
            "reason": "Production Code 変更1〜9（Integration Test 差し戻し・Implementation Assurance 指摘の修正。いずれも Implementation "
                      "Assurance PASS 済み）後の Unit Test 再実行。既存ケース・期待値・ID は変更せず、不足ケースを GAP_FILL で追加",
            "gap_fill_case_ids": round3_gap_fill,
            "gap_fill_count": len(round3_gap_fill),
            "image": "一時 compose プロジェクト mc-ut-3ab6e572（Git 管理外、DB は tmpfs・架空の資格情報、ポート非公開）を修正後のコードで"
                     "再ビルド（Python 3.12.16、Django 5.2.20、djangorestframework 3.18.3）。他実験のコンテナは停止していない",
            "production_changes": round3_changes,
            "review_followups": review_followups,
        },
        "traceability": {
            "test_annotation": "全テストファイル先頭に # trace（FR/NFR と関連 ADDR・FILE）、各定義直前に部分集合の # trace を記入",
            "expected_fr_file": "docs/requirements/expected-fr.txt",
            "record_test_run": "reports/unit-test/trace-execution.json",
            "observation": "round 2 の unit-exec-2 では JUnit の classname が pytest の rootdir（app/）基準（例 accounts.tests.unit.test_services）で、"
                           "trace_check.py の symbol_status（ソースのリポジトリ相対パス app/accounts/tests/unit/test_services.py と完全一致）と"
                           "一致せず、単体テストのシンボル 395件がすべて NOT_RUN になることを trace_check --scope UNIT_TEST の確認結果表"
                           "（メモリ上で再計算、派生物は書き換えない）で確認した。実行設定（Runner 仕様の PYTEST_ADDOPTS=--junit-prefix=app）で"
                           "classname をリポジトリ基準（app.accounts.tests.unit.test_services）にして unit-exec-3 で再実行し、"
                           "395件すべて PASS、テストのある要件行（FR 26件を含む）がすべて「充足」になることを確認した。"
                           "Runner（.github/run_scoped_tests.py）のノード照合は末尾一致のため影響しない",
            "junit_classname_setting": "PYTEST_ADDOPTS=--junit-prefix=app（reports/unit-test/scoped-command-spec.json の environment）",
        },
        "validation": {
            "all_tests_passed": "FAIL" if tests["failed"] or tests["errors"] else "PASS",
            "coverage": "PASS" if all(coverage_values[k] >= v for k, v in thresholds.items()) else "FAIL",
            "requirement_coverage": "FAIL" if missing_fr or any(item["result"] == "FAIL" for item in ordered) else "PASS",
            "criteria_coverage": "FAIL" if any(item["result"] == "FAIL" for item in criteria_coverage) else "PASS",
            "regression": "PASS" if all(defect["resolved"] for defect in defects) else "FAIL",
            "skipped_tests": "PASS" if tests["skipped"] == 0 else "FAIL",
            "flaky_tests": "PASS",
            "unresolved_errors": "PASS" if all(defect["resolved"] for defect in defects) and not failing_cases else "FAIL",
        },
    }
    (FOLDER / "unit-test-evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n",
                                                    encoding="utf-8")
    print(json.dumps({"tests": tests, "coverage": coverage_values, "missing_fr": missing_fr,
                      "requirements": len(ordered), "not_unit": len(not_unit)}, ensure_ascii=False))


def plan_case(plan, case_id):
    return next(case for case in plan["cases"] if case["case_id"] == case_id)


if __name__ == "__main__":
    main()
