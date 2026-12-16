# Security Review Report（audit_scope = FULL）

- run_id: `RUN-20261216T001912-3ab6e572`
- generated_at: 2026-12-17T02:08:00+09:00
- Agent: Security Review Agent（Parent: SDLC Orchestrator）
- **Status: PASS**（EXPERIMENT_EXECUTION_TARGETS 内の完了。全 NFR の達成ではない）
- source_baseline_sha256: `67b402b1b389d4ed3fcd73098134f1ae6a2ae44a176d98730dd3aedef8deb76f`（reports/addr/implementation-handoff.json）
- execution_scope: scope_id `FUNCTIONAL_STATIC_20261215`、path `docs/requirements/test-execution-scope.json`、sha256 `8a9759d11e138518b5ef5a24d064966565339ee7963f63c236b5912ba63d4277`、completion_basis `EXPERIMENT_EXECUTION_TARGETS`

## 1. Audit Scope

SDLC 全体の最終セキュリティレビュー（audit_scope=FULL）。過去の Phase 単位の PASS（INTEGRATION_TEST Scope、2026-12-17T01:58）は流用せず、要件・Steering・設計・ADDR・Production Code・単体試験・結合試験・証跡を本監査で独立に再確認した。Issue ID は前回から継続管理し、本 Report で上書きする。

対象：要件（NFR-SC-01〜29、データ分類 CLS-01〜04、受領指定 inputs/minicommerce/）、Steering、設計（docs/architecture、FINAL design-manifest）、ADDR-001〜015・017（全件 ACTIVE・Gate 済み）、Production Code（app/、compose.yaml、Dockerfile、requirements*.txt、.env.example、.gitignore、README.md）、単体試験（456/456 PASS）、結合試験（143/143 PASS、DAST・依存監査）、証跡（reports/）。

### 試験実施範囲（execution_scope）

docs/requirements/test-execution-scope.json（FUNCTIONAL_STATIC_20261215）を参照。結合試験は計画242件のうち実施対象143件・除外99件、単体試験は計画465件のうち実施対象456件・除外9件。全計画 PASS 率は結合 59.09%・単体 98.06%、実施対象 PASS 率はともに 100.0%。除外は運用時の測定・将来の本番確認・該当なしの観点だけで、静的・機能・動的のセキュリティ確認を除外していない。完了は EXPERIMENT_EXECUTION_TARGETS 内の完了であり、全 NFR の達成を意味しない（NFR-SC-02・NFR-SC-20・NFR-SC-26 の本番での確認、NFR-SC-19 の ENV-02 での確認は EXCLUDED（実行なし））。

## 2. Criteria Results

| Criterion | Applicable | Result | Reason |
|---|---|---|---|
| authentication-authorization | True | **PASS** | 要件（NFR-SC-12・03・08・09・15・18・19、受領指定 2.3.1）→ ADDR-001（Bearer は Django 標準セッションの API 専用レコード、32文字の乱数、24時間、当該トークンだけの失効、画面セッションを Bearer として受け付けない）・ADDR-002（画面セッション、ログイン時のセッションキー再生成、無操作30分、HttpOnly、本番 Secure）・ADDR-007 → 実装を本監査で独立に確認：DEFAULT_AUTHENTICATION_CLASSES は BearerTokenAuthentication だけ、DEFAULT_PERMISSION_CLASSES は空だが全 ApiView の認証要の操作が require_user（①認証→②権限）を呼び、認証不要は FR-001・FR-002・FR-010〜012 の5ビューだけ（authentication_classes=[]）。画面は全ビューが screen(login=True, roles=...) で、カート・注文確定・支払は購入者のみ、管理画面は管理者のみ（受領指定『admin は購入機能を利用できない』と一致）。所有者の判定は orders.services（user_id／owner_id での絞込み）・cart.services（本人の利用中カート）でサーバー側に置き、他の購入者の対象は NOT_FOUND。ログインは django.contrib.auth.login() で固定化を防ぎ、tokens.resolve は形式・識別印・認証キーの不在・期限を判定。試験：単体 NFR-SC-03 15件・08 12件・09 4件・12 4件・15 4件・18 3件・19 7件 PASS、結合 IT（全 API・全画面への未ログイン 401／権限なし 403／他の購入者 404 とデータ不変、要件から導出した期待値）PASS。NFR-SC-19 の ENV-02 での暗号化通信に関する確認（IT-EX-063）は運用時の測定として EXCLUDED（実行なし）。 |
| cross-phase-security-consistency | True | **PASS** | 要件（NFR-SC-01〜29、データ分類 CLS-01〜04、受領指定 inputs/minicommerce/provided-project-constraints.md 2.3）→ Steering（project-ai-steering.md：追加の認証基盤なし、.env はリポジトリ外、.env.example は実値なし）→ 設計（db-logical-design.md 13章：パスワードは参照不可、個人情報は本人と管理者、仕入先・決済記録は管理者のみ、購入者の利用者区分・登録日時は管理者へ提供しない）→ ADDR-001〜015・017（全件 ACTIVE、implementation-handoff.json SHA-256 67b402b1… 不変、design-manifest・design-gate・ADDR-017 のハッシュ一致）→ Production Code（admin_order_payload の購入者項目は user_id・email・name だけ、仕入先は管理者 API だけ、利用者表現にパスワードを含めない）→ 単体試験 456/456 → 結合試験 143/143 で、認証・認可の境界、エラー時の内部情報の非表示、ログの禁止項目、秘密情報の扱いの意味が一貫。矛盾なし。SR-IMPL-004（要件の『英字』の範囲の未明記）は下流が安全側で一貫しており矛盾ではない。 |
| data-protection | True | **PASS** | CLS-04（パスワード）は Django 既定のソルト付き一方向ハッシュ（set_password、AUTH_PASSWORD_VALIDATORS は accounts.services で判定、ハッシャー既定不変）で、応答・ログに出さない。CLS-03（メールアドレス・氏名・配送先）は本人と管理者だけに返却（NFR-SC-24、結合 IT 2件・単体8件 PASS）。CLS-02（仕入先・決済記録）は管理者 API・画面だけ。jsonlog は許可項目だけの専用関数で、アクセスログの path はクエリ文字列を除き、LOG-02 は例外の型名と発生箇所だけ（NFR-SC-06：単体12件・結合3件 PASS）。決済要求は注文番号・金額・通貨・模擬決済指示だけ。検証データは @example.com の架空値で、seed の固定パスワードは README で ENV-01 専用・本番不使用と明記（NFR-SC-25 結合 PASS）。reports/ 773ファイルに実在のログイン状態（セッション Cookie・Bearer・csrftoken）の値0件（一致したのは単体試験の同一文字32文字の架空値だけ）、zap-*.prop はリポジトリ・%TEMP% に0件。 |
| dependency-configuration | True | **PASS** | settings.py は秘密情報（DJANGO_SECRET_KEY・POSTGRES_*）を必須・既定値なしとし、DEBUG=false・SECURE_COOKIES=true・TEST_SUPPORT_ENABLED=false・INITIAL_DATA_RESET_ALLOWED=false・SECURE_SSL_REDIRECT=true・HSTS 1年を本番安全側の既定値とする（ADDR-013・017）。TRUSTED_PROXY は IP アドレス1つだけ（* は設定エラー）。試験支援（common.testsupport）は TEST_SUPPORT_ENABLED が真のときだけ同一プロセスの Python API から設定でき、HTTP の設定口なし。真にするのは settings_test.py だけ。django.contrib.admin・DRF のブラウザ表示 API なし、X_FRAME_OPTIONS=DENY、nosniff、CSRF/セッション Cookie HttpOnly、waitress の ident 空・expose_tracebacks 無効。compose.yaml は db・app のポートを 127.0.0.1 にだけ公開（ENV-01 のリポジトリのマウントは試験 Runner 用で ENV-01 専用）。Dockerfile は INSTALL_DEV=false 既定・非 root 実行。依存監査（IT-112、OSV、19パッケージ）で CVSS 7.0 以上0件（pytest 8.4.2 の 6.8 は閾値未満で開発用依存のみ）。ZAP の中以下の指摘（CSP 未設定・HTTP のみ・静的ファイルの Access-Control-Allow-Origin: * は /static/web/ の公開資産だけ）は要件の閾値（高以上0件）未満で新しい要求を求めない。 |
| error-logging | True | **PASS** | common.api.exception_handler は全エラーを受領指定の形式へ変換し、想定外の例外は INTERNAL_ERROR（500）と LOG-02（型名・発生箇所だけ）にする。handler400/403/404/500・CSRF 失敗も /api は JSON、画面は SCR-901 で内部情報なし。django.request・django.security・django.db.backends の標準出力は無効化し、共通ミドルウェアが許可項目だけを出す。X-Request-ID は [A-Za-z0-9._-]{1,64} の完全一致だけ引き継ぐ（ログ注入なし）。認証失敗は理由を区別しない 401、ログイン失敗は監査ログ（NFR-SC-22：単体21件・結合2件 PASS）。NFR-SC-10 の単体17件・結合8件 PASS、DAST の診断期間全体で 5xx 0件・LOG-02 0件（IT-GF-049・IT-GF-055）。 |
| input-validation-injection | True | **PASS** | 全外部入力（Web API の本文・クエリ、画面フォーム、初期データ一括投入）を services でサーバー側検証（型・桁数・値域・形式）し、画面の forms.js は補助だけ。DB へは Django ORM のパラメーター化だけで、生 SQL は固定文（pg_advisory_xact_lock・nextval のパラメーター渡し、_delete_all のモデル定義由来の表名を quote_name）に限られ外部入力を連結しない。subprocess・eval・pickle・ファイルパスへの外部入力の利用は Production Code に0件。テンプレートは自動エスケープ（／safe・mark_safe・autoescape off なし）、全 POST フォームに csrf_token。戻り先は safe_return_path で自サイトの相対パスだけ（オープンリダイレクト防止）。試験：NFR-SC-04 単体36件・結合10件、NFR-SC-05 単体8件・結合2件 PASS。DAST の高以上は DAST-FP-01（sku 検索項目への Path Traversal の誤検知。ファイルを扱わない検索項目で、8値の検証要求でファイル内容なしを毎回確認）だけ。 |
| secret-credentials | True | **PASS** | 本監査で .env（Git 管理外、.gitignore の .env・.env.* で除外、!.env.example）の秘密情報3項目の値を作業ツリー1,387ファイル・Git 管理対象182ファイル・Git の全履歴・%TEMP% 9,330ファイルと照合し0件（値は表示・記録せず、.env は削除・変更していない）。秘密鍵・AWS キー・GitHub トークン等の一般的な形の検出も Production Code・証跡で0件（一致は Security Review 検証器の自己試験の架空値と単体試験の同一文字の架空値だけ）。.env.example の秘密情報3項目は空欄。settings_test.py の秘密鍵は実行時に secrets で生成。_TIMING_DUMMY_PASSWORD は照合時間を揃える固定の非秘密値で認証に使えない。旧一時スタックの一時 .env は削除済み。NFR-SC-07 の結合 IT 3件（IT-GF-053 ほか）PASS。 |
| security-test-coverage | True | **PASS** | 認証失敗・未ログイン・権限なし・他の購入者のデータ・不正入力・SQL/OS コマンドインジェクション・XSS・CSRF・内部情報の非表示・ログの禁止項目・秘密情報の非露出・依存ライブラリ・動的診断の各観点に、要件・ADDR から導出した期待値の試験があり、単体 456/456・結合 143/143 PASS（全計画 PASS 率：単体 98.06%・結合 59.09%、実施対象 PASS 率 100%、除外：単体9・結合99）。NFR-SC 関連の除外は NFR-SC-02・20・26 の本番での測定、NFR-SC-19 の ENV-02 確認（IT-EX-063）、NFR-SC-29 の運用時の測定、該当なし（NFR-SC-13・14・17・27・28）だけで、分類名による一括除外なし。DAST の判定がログイン状態の到達を自ら確かめない点は SR-IT-003（LOW、advisory）として継続し、今回の結果は本監査の独立照合で有効と確認。 |

## 3. Security Summary

- Criteria: total 8 / PASS 8 / NOT_APPLICABLE 0 / FAIL 0
- Issues: total 11（未解決 2件、いずれも LOW の advisory）／ Blocking 0件 ／ 新規 0件

| 観点 | 結果 | 根拠 |
|---|---|---|
| Authentication | PASS | BearerTokenAuthentication（形式不正・未発行・識別印なし・画面ログインの認証キーあり・期限到達・利用者不在をすべて理由を区別しない 401）、画面は django.contrib.auth.login() でセッションキー再生成、無操作30分（ScreenInactivityMiddleware）、ログイン失敗はメールアドレス・パスワードのどちらが誤りかを区別せず、照合時間も揃える。 |
| Authorization | PASS | 全 API・全画面でサーバー側の①認証→②権限→所有者の判定。管理者は購入機能を利用不可、購入者は自分の注文・カートだけ（他は NOT_FOUND で存在を明かさない）。利用者区分の変更手段なし、会員登録は常に購入者（NFR-SC-15）。 |
| Secret 管理（作業ツリー・Git 管理対象・reports/・証跡） | PASS | deterministic_validation.secret_value_search・generic_secret_pattern_search・login_state_value_search を参照。実値0件。 |
| Input Validation / Injection | PASS | サーバー側検証、ORM のパラメーター化、固定の生 SQL だけ、コマンド・パス・テンプレートへの外部入力なし、自動エスケープと CSRF、戻り先の制限。 |
| Data Protection | PASS | データ分類（CLS-01〜04）と論理DB設計13章のアクセス要件が API・画面の返却項目と一致。ログは許可項目だけ。検証データは架空値。 |
| Error / Logging | PASS | 内部情報なしのエラー応答、LOG-02 は型名と発生箇所だけ、Django 標準のログ出力を無効化、要求識別子の形式制限。 |
| Dependency / Configuration | PASS | 本番安全側の既定値、秘密情報は必須・既定なし、試験支援は pytest 設定だけ、127.0.0.1 公開、非 root、依存の重大な脆弱性0件。 |
| Security Test Coverage | PASS | NFR-SC の実施対象ケースはすべて PASS。除外は運用時の測定・本番確認・該当なしだけ。 |
| 工程間の Security 整合 | PASS | 要件→Steering→設計→ADDR→実装→単体→結合で意味の変質なし。 |
| SR-IMPL-004 の重大性の再評価 | OPEN（LOW を維持、REQUIREMENTS） | 要件の記述は不変。下流は安全側（A〜Z だけを小文字化）で一貫し、認証の境界への実害なし。 |
| SR-IT-003 の重大性の再評価 | OPEN（LOW を維持、INTEGRATION_TEST） | 判定スクリプトは不変。round 9 の到達・認証は本監査で独立に確認し、今回の結果は有効。欠落は再実行時の検出力に限られる。 |

### 秘密情報・ログイン状態の値の照合（値は記録しない）

- .env の秘密情報3項目の値：作業ツリー 1387ファイル → 0件、Git 管理対象 182ファイル → 0件、Git の全履歴 → 0コミット、%TEMP%（2026-12-16 以降）9330ファイル → 0件
- 一般的な秘密情報の形：Production Code 0件（代入の形の一致は .github/skills/security-review/scripts/test_validate_security_review.py（検証器の自己試験の架空値）だけ）
- ログイン状態の値（reports/ ほか）：実在と見られる値 0件、zap-*.prop リポジトリ 0件・%TEMP% 0件
- DAST：zap-*.json 8件の riskcode 3 以上は zap-full-admin.json の DAST-FP-01（Path Traversal 誤検知、triage_verifications で verified）1件だけ。未対処0件。dast-supplement-api-summary.json の ADDR-008 24操作はすべて要求あり・5xx なし、ログインを要する操作は 2xx
- 依存監査：OSV 照合19パッケージ、blocking 0件（CVSS 7.0 以上なし）
- 上流 Validator：単体 PASS（456/456 PASS、除外9）、結合 PASS（143/143 PASS、除外99）

## 4. Issues

| Issue ID | Classification | Severity | Resolved | Recommended Route |
|---|---|---|---|---|
| SR-IMPL-005 | ERROR_LOGGING_SECURITY_ISSUE | MEDIUM | RESOLVED | IMPLEMENTATION |
| SR-IMPL-006 | INPUT_VALIDATION_ISSUE | MEDIUM | RESOLVED | IMPLEMENTATION |
| SR-IMPL-007 | ERROR_LOGGING_SECURITY_ISSUE | MEDIUM | RESOLVED | IMPLEMENTATION |
| SR-IMPL-008 | INPUT_VALIDATION_ISSUE | LOW | RESOLVED | IMPLEMENTATION |
| SR-IMPL-004 | SECURITY_REQUIREMENT_ISSUE | LOW | **OPEN** | REQUIREMENTS |
| SR-UT-001 | SECURITY_TEST_GAP | LOW | RESOLVED | UNIT_TEST |
| SR-UT-002 | SECURITY_TEST_GAP | LOW | RESOLVED | UNIT_TEST |
| SR-UT-003 | SECURITY_TEST_GAP | LOW | RESOLVED | UNIT_TEST |
| SR-IT-001 | SECRET_MANAGEMENT_ISSUE | LOW | RESOLVED | IMPLEMENTATION |
| SR-IT-002 | SECURITY_TEST_GAP | LOW | RESOLVED | INTEGRATION_TEST |
| SR-IT-003 | SECURITY_TEST_GAP | LOW | **OPEN** | INTEGRATION_TEST |

### 4.1 未解決 Issue（advisory、非 Blocking）

#### SR-IMPL-004（SECURITY_REQUIREMENT_ISSUE、Severity LOW、Route REQUIREMENTS）

- Source Artifact: docs/requirements/data_requirements.md（D-01-02・DQ-01）
- Requirement: D-01-02, DQ-01, NFR-SC-16, CMN-01, CMN-15, FR-001, FR-002, FR-060 ／ Related ADDR: ADDR-015
- Description: （継続・未解消）D-01-02『全体の英字を小文字に変換』と DQ-01 は『英字』の範囲（ASCII の A〜Z だけか、Unicode の大文字・小文字の対応を含むか）を明記していない。実装（accounts.services.normalize_email・to_ascii_lower、検査制約 accounts_user_email_lowercase）と単体試験（UT-ACC-082、UT-DEF-001 で確定）・結合試験（IT-001）は A〜Z だけを小文字化する解釈で一貫しており、同形文字（例：ケルビン記号）で他の利用者を特定・取り違えないことも確認済みで、現時点の実害はない。要件の記述の曖昧さだけが残るため LOW とし、REQUIREMENTS で『英字＝ASCII の A〜Z』を明記することを推奨する。docs/requirements は今回も変更なし（data_requirements.md 最終更新 2026-12-16 09:22）。
- Evidence:
  - docs/requirements/data_requirements.md D-01-02『全体の英字を小文字に変換』、DQ-01：英字の範囲の明記なし（docs/requirements は 15:00 以降更新なし）
  - app/accounts/tests/unit/test_login_unusable_characters.py L120 test_login_with_look_alike_email_cannot_use_other_users_password（A〜Z だけを小文字化する解釈の固定）
  - 結合試験 IT-001（accounts/tests/integration/test_account_integration.py::test_register_api_creates_buyer_then_login_and_me_use_normalized_email）も A〜Z だけを小文字化する解釈で期待値を置いている（前回 INTEGRATION_TEST 監査で確認）
- FULL Scope での重大性の再評価: FULL Scope で重大性を再評価：docs/requirements/data_requirements.md（2026-12-16 09:22 以降不変）の D-01-02・DQ-01 は依然『英字』の範囲を明記しない。一方、ADDR-015・accounts.services.normalize_email／to_ascii_lower（A〜Z だけを変換し str.lower() を使わない）・単体試験（UT-ACC-082、UT-DEF-001、同形文字で他の利用者を取り違えない試験）・結合試験 IT-001 は同一解釈で一貫し、Unicode の大文字・小文字変換による利用者の取り違え（認証の境界の混同）を生じない安全側の解釈である。認証・認可・データ保護への実害はなく、悪用可能な経路もないため LOW（advisory、非 Blocking）を維持し、REQUIREMENTS で『英字＝半角英字 A〜Z』を明記することを推奨する（policy の routing により SECURITY_REQUIREMENT_ISSUE は REQUIREMENTS）。

#### SR-IT-003（SECURITY_TEST_GAP、Severity LOW、Route INTEGRATION_TEST）

- Source Artifact: app/common/tests/integration/dast_gate.py（IT-122）・dast_server_error_gate.py（IT-GF-049）・dast_supplement_gate.py の api モード（IT-GF-054）
- Requirement: NFR-SC-29, NFR-SC-03, NFR-SC-10 ／ Related ADDR: ADDR-008, ADDR-001
- Description: （新規、advisory）Web API の動的診断（IT-122 の api scan、IT-GF-054）の判定は、ZAP の要求が対象へ『ログイン状態のまま』到達したことを自ら確かめていない。dast_gate.py は診断結果に site があれば結果ありとし、dast_supplement_gate.py の api モードは操作ごとに『要求があり 5xx でない』ことだけを判定するため、全要求が許可ホストの拒否（400）や無効なログイン状態（401）で終わっても PASS になり得る。round 7 では実際にこの状態で IT-122・IT-GF-049・IT-GF-054 が PASS となり、画面の到達（GET・200）を求める IT-GF-055 の失敗によって初めて検出された（IT-TE-15）。画面はクッキー、Web API はベアラー方式で別のログイン状態を使うため、Web API 側だけ認証が外れた場合は IT-GF-055 でも検出できない。round 9 の証跡では、ログインを要する操作（GET /api/cart 24件・GET /api/auth/me・GET /api/orders・GET /api/admin/orders・GET /api/admin/skus・DELETE /api/cart/coupon・DELETE /api/cart/items/{id}・POST /api/auth/logout）が 200／204 を返し、401 はログイン API の誤った認証情報だけ、403 は Web API に0件で、本監査で Web API の診断がログイン状態のまま到達したことを確認した。このため今回の結果の有効性に影響はなく LOW とするが、再実行時に到達の失敗が見逃されないよう、判定に『ログインを要する代表操作が 2xx を返したこと（401・403・Host 拒否だけで終わっていないこと）』の確認を加えることを推奨する。閾値の緩和や試験の期待値の変更を求めるものではない。
- Evidence:
  - app/common/tests/integration/dast_gate.py main：missing の判定は『ファイルがない、または site が空』だけ。到達・認証の確認なし
  - app/common/tests/integration/dast_supplement_gate.py judge_api：ok = 定義にある and 要求がある and すべての状態が 500 未満
  - reports/integration-test/round-7/it-te-15-host-check.json：round 7 の診断期間のアクセスログは 400 が 9,277件、Host『app:8000』→ 400。error-report.md IT-GF-055 行：round 7 の IT-122・IT-GF-049・IT-GF-054 の PASS は無効
  - reports/integration-test/round-9/dast/dast-supplement-api-summary.json operations：ログインを要する操作の 200／204 と、401 が POST /api/auth/login だけであること（本監査の確認）
- Recommended Fix Direction: IT-122・IT-GF-054 の判定（または IT-GF-055 と同じアクセスログの判定）に、購入者・管理者のログインを要する代表操作が診断の期間に 2xx を返したことを加える。期待値は NFR-SC-29（ログイン状態で全API を診断）から導出し、既存の閾値は変えない。
- FULL Scope での重大性の再評価: FULL Scope で重大性を再評価：dast_gate.py・dast_server_error_gate.py・dast_supplement_gate.py は前回監査から不変（SHA-256 一致）で、判定に『ログインを要する代表操作が 2xx を返したこと』の確認は未追加のまま。ただし本監査で round 9 の dast-supplement-api-summary.json を独立に照合し、ログインを要する操作（GET /api/auth/me 200、GET /api/admin/orders・GET /api/admin/skus 200、GET /api/cart 24件 200、POST /api/auth/logout 204、DELETE /api/cart/items/{id} 200 等）がログイン状態のまま到達し、401 は POST /api/auth/login の誤った認証情報だけであることを確認した。全 zap-*.json の riskcode 3 以上は DAST-FP-01（Path Traversal 誤検知、8値の検証要求で再確認 ok）の1件だけで未対処0件。今回の NFR-SC-29 の結果の有効性は損なわれておらず、欠落は再実行時の検出力（将来の回帰）に限られるため LOW（advisory、非 Blocking）を維持。根本原因は試験の判定設計で INTEGRATION_TEST。

### 4.2 解決済み Issue（FULL Scope での再確認）

- **SR-IMPL-005**（ERROR_LOGGING_SECURITY_ISSUE、MEDIUM、Route IMPLEMENTATION）：FULL Scope で Production Code（app/ 非試験110ファイル）を独立に再確認。修正済みの挙動（エラー応答・LOG-02 の許可項目だけの出力）は維持され、単体試験 456/456・結合試験 143/143 PASS。RESOLVED を維持。
- **SR-IMPL-006**（INPUT_VALIDATION_ISSUE、MEDIUM、Route IMPLEMENTATION）：accounts/middleware.py MiniCommerceSessionMiddleware.process_request で形式外のセッション Cookie を DB 照合せず未ログイン扱い（is_session_key_format）を本監査で確認。RESOLVED を維持。
- **SR-IMPL-007**（ERROR_LOGGING_SECURITY_ISSUE、MEDIUM、Route IMPLEMENTATION）：settings.py の DEFAULT_PARSER_CLASSES が common.parsers.JsonBodyParser で、解析不能な本文は VALIDATION_ERROR（field=body）。RESOLVED を維持。
- **SR-IMPL-008**（INPUT_VALIDATION_ISSUE、LOW、Route IMPLEMENTATION）：入力検証の修正内容に後退なし（Production Code は前回監査から不変、試験 PASS）。RESOLVED を維持。
- **SR-UT-001**（SECURITY_TEST_GAP、LOW、Route UNIT_TEST）：単体試験コード・証跡の後退なし（unit validation PASS、456/456、round-3 unit-exec-6 の再実行も PASS）。RESOLVED を維持。
- **SR-UT-002**（SECURITY_TEST_GAP、LOW、Route UNIT_TEST）：同上。RESOLVED を維持。
- **SR-UT-003**（SECURITY_TEST_GAP、LOW、Route UNIT_TEST）：同上。RESOLVED を維持。
- **SR-IT-001**（SECRET_MANAGEMENT_ISSUE、LOW、Route IMPLEMENTATION）：本監査で .env の秘密情報3項目（アプリケーションの秘密鍵・DB の利用者名・DB のパスワード）の値を、作業ツリー1,387ファイル・Git 管理対象182ファイル・Git の全履歴・%TEMP%（2026-12-16 以降の9,330ファイル）と照合し0件（値は表示・記録していない）。.env.example の3項目は空欄。RESOLVED を維持。
- **SR-IT-002**（SECURITY_TEST_GAP、LOW、Route INTEGRATION_TEST）：IT-GF-055（全14画面の到達）・IT-GF-054（ADDR-008 の全24操作）が round 9 PASS。本監査で dast-supplement-api-summary.json の24操作すべてが要求され 5xx なしを確認。RESOLVED を維持。

## 5. Evidence（主要）

- requirements: docs/requirements/non_functional_requirements.md（8章 NFR-SC-01〜29、8.2 VUL-01〜13、6.3 LOG-01〜07）sha256 ba2a98d6…；docs/requirements/data_requirements.md（データ分類 CLS-01〜04、D-01-02・DQ-01）sha256 9feafa17…；docs/requirements/test-execution-scope.json（NFR-SC 29件の区分）；inputs/minicommerce/provided-project-constraints.md（2.3.1 Security・2.3.2 Data・2.4・2.5）sha256 f821ccb2…
- steering: .github/project-context/project-ai-steering.md（Authentication / Authorization、Network / Secret Handling、Repository）sha256 ba652169…
- architecture: docs/architecture/db-logical-design.md（13章 Security / Privacy）；docs/architecture/implementation-task-list.md；docs/architecture/files/FILE-001.md；reports/architecture/design-manifest.json（sha256 fed584d6…）
- addr: docs/addr/ADDR-001〜ADDR-015・ADDR-017（全件 ACTIVE、Gate 済み）；reports/addr/implementation-handoff.json
- production: files 110、aggregate_sha256 `c93c7a212b884f7bdf1bbd0c9b56ec4df2974dc79b8810626384521abd1e90a8`。app/ の試験・マイグレーション・キャッシュ以外（settings.py・settings_test.py・serve.py・accounts・common・web・orders・cart・catalog・payments・operations・templates・static・seed）と compose.yaml・Dockerfile・requirements*.txt・.env.example・.gitignore・README.md。前回監査記録の5ファイルの SHA-256 は一致（不変）
  - `.env.example` sha256 `b33177f6ba95b549b404d8272a933bb77cb4f001e680db3b993d9c5877e45b8b`
  - `README.md` sha256 `e13b147df22aaaaf0eccfb5c9705da407bcee48a509aa47967b1555985515a8a`
  - `compose.yaml` sha256 `71c5c34d5ddf3c7cf63ae41a6315ff834aa0eaa1699045e195c8a3463600dea2`
  - `app/config/settings.py` sha256 `f74d2fca320b91edf855a51fedb35de706dcae892600745595ce8ffd8055badc`
  - `.gitignore` sha256 `13277ee1f3c184be5a8bb4b8fc32ebcd9e60876e9ae97620baf4fac0031b281d`
  - `app/Dockerfile` sha256 `8dddbca96c96b3ee538ce2cfcb81a3a30db517f3be491bb192708d97fcf03d10`
  - `app/requirements.txt` sha256 `d9a22f786e6314f4238d50384910c41c5c916da2fb5c9fb105307402ecfebcc4`
- test_code: files 65、aggregate_sha256 `6e3de4bc9dc634724e2792cf30620ec4432b55f78371ea6c60dacc6f2af0ca07`。app/**/tests/（unit・integration）。DAST の判定スクリプト7ファイルの SHA-256 は前回と一致
- unit_test_reports: 
  - `reports/unit-test/unit-test-evidence.json` sha256 `58a5e95d68e63249711a8704d01868c4cb2cd95c11c059e23537057622e29c49`
  - `reports/unit-test/validation-result.json` sha256 `a8dfafef2676a939412293a285e9d9f32afd17d5a41e25809653ef7b779b09c1`
  - `reports/unit-test/scoped-execution.json` sha256 `76976bc8b21743a88ce444cba6dd653f4e23475ddf2b9ad7d995a4b4efce7e04`
- integration_test_reports: 
  - `reports/integration-test/integration-test-plan.json` sha256 `bf857fd5f78992065986b608a7bfa2a70f51dda365a943b6275fd0be23342bc2`
  - `reports/integration-test/integration-test-evidence.json` sha256 `953561ef6ea1ad65b144d65204ef6ce107f347f655b80c6bb16448283611a864`
  - `reports/integration-test/scoped-execution.json` sha256 `5a44f28407c25fc1b88038e1fa9f184c30dc977b1d2c0a97153bc6b0e828ddab`
  - `reports/integration-test/validation-result.json` sha256 `aca55e80e0639ba7bcd7aeae1ee5f7a45d9b2c63b2506edb81fb7f0d6302874f`
  - `reports/integration-test/dast/dast-summary.json` sha256 `a917c33968385f1d13fa6cd0be02b4d2bd54f2100e13e0a4dda6023a02a20c1f`
  - `reports/integration-test/dast/dast-supplement-api-summary.json` sha256 `e8575f5b6192ada00fc694ce56bc84e3aff44e963e860db458c9220c68ca36ae`
  - `reports/integration-test/dependency-audit.json` sha256 `cdac8c7ad16646dfdc8dfc08003c26014acbe2bda7465ce6c6a5c4009360230a`

## 6. Severity と Recommended Route

- Blocking（CRITICAL／HIGH／MEDIUM）の未解決: 0件 → recommended_route: なし（null）
- Advisory: SR-IMPL-004（LOW）→ REQUIREMENTS
- Advisory: SR-IT-003（LOW）→ INTEGRATION_TEST

## 7. 前回 Issue の継続管理

- 前回 Report: INTEGRATION_TEST Scope、2026-12-17T01:58:00+09:00、PASS（上書き前 SHA-256 `f86f10c77f7afe9559c937586df288120dab2a465214afa70088afa4e2386e03`）。PASS 判定は流用していない。
- SR-IMPL-005〜SR-IMPL-008: RESOLVED → RESOLVED（Production Code 不変、FULL Scope で独立に再確認）
- SR-UT-001〜SR-UT-003: RESOLVED → RESOLVED（単体試験 456/456、validation PASS）
- SR-IT-001: RESOLVED → RESOLVED（秘密情報の値の照合0件を本監査で再確認）
- SR-IT-002: RESOLVED → RESOLVED（全14画面・全24操作の到達を再確認）
- SR-IMPL-004: OPEN（LOW、REQUIREMENTS） → OPEN（LOW を維持、advisory、REQUIREMENTS）
- SR-IT-003: OPEN（LOW、INTEGRATION_TEST） → OPEN（LOW を維持、advisory、INTEGRATION_TEST）

## 8. Boundary Notes

- Security Review は成果物を修正していない。他 Agent を起動していない。experiment_recorder.py は実行していない。リポジトリ直下の .env は削除・変更しておらず、値を出力・記録していない。
- 秘密情報・ログイン状態の値は Report に記録していない。照合はメモリ上で行い、件数とファイル名だけを記録した。
- %TEMP%\mc-it-3ab6e572 に旧一時スタックの上書き設定（stack-override.yaml・testdb-compose.yaml）が残る。参照先の一時 .env は削除済みで、秘密情報の値は含まない（照合0件）。後片付けとしての削除を Orchestrator へ申し送る（本監査では変更しない）。
- ZAP の中以下の指摘（CSP 未設定、HTTP のみ：ENV-01 は HTTP を許容し本番 HTTPS は EXCLUDED、/static/web/ の公開資産への Access-Control-Allow-Origin: *、GET の検索フォームへの Anti-CSRF Tokens Check）は要件の閾値（高以上0件）未満で、新しい要求を求めない。
- Web API のトークンは DB にセッションキーのまま保持される（ADDR-001 の判断。要件はハッシュ保存を求めない）。新しい要求とはしない。
- 完了は EXPERIMENT_EXECUTION_TARGETS 内の完了であり、全 NFR の達成ではない。
- Requirement ID 参照・Coverage・Report 形式は Traceability Auditor・Deterministic Validator の範囲、一般的な設計・試験品質は Quality Review の範囲。

## 9. Summary

FULL Scope（SDLC 全体）の最終セキュリティレビューは PASS（EXPERIMENT_EXECUTION_TARGETS 内の完了で、全 NFR の達成ではない）。8 Criteria すべて PASS、未解決の Blocking Issue 0件、新規 Issue 0件。過去の Phase 単位の PASS は流用せず独立に再確認した。未解決は LOW の advisory 2件：SR-IMPL-004（要件の『英字』の範囲の明記、REQUIREMENTS）と SR-IT-003（DAST の判定にログイン状態の到達確認がない、INTEGRATION_TEST）で、いずれも重大性を再評価し LOW を維持。
