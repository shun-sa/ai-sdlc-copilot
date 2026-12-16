---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-013"
title: "環境別設定の項目・既定値とコンテナのポート公開範囲"
design_type: "非機能"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "環境差分を環境変数だけで与えて未設定時は本番安全側の既定値とし、Composeのdb・appのポートはホストの127.0.0.1にだけ公開し、Django管理サイトとDRFのブラウザ表示APIは全環境で組み込まない"
---

# ADDR：環境別設定の項目・既定値とコンテナのポート公開範囲

## 1. 決定内容

環境ごとに異なる設定は4章の環境変数だけで与え（`.env` はリポジトリに含めず、`.env.example` は実値なし）、未設定時の既定値はデバッグ無効・Cookie Secure有効・試験支援無効・初期化指定不可という本番安全側とし、ENV-01は `.env.example` の値で明示的に緩める。compose.yamlはdbの5432とappの8000をホストの `127.0.0.1` にだけ公開し、Django管理サイトとDRFのブラウザ表示APIは全環境で組み込まない。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | NFR-OM-17、NFR-SC-07、NFR-SC-02、NFR-SC-10、NFR-SC-15、NFR-SC-19、NFR-SC-26、NFR-OM-06、NFR-OM-05、NFR-OM-19 | プログラム変更なしの環境別設定、秘密情報をリポジトリに含めない、本番のCookie Secure・デバッグ無効、管理機能・DBへ外部から到達させない、試験用状態の本番無効、1回の起動、手順書 |
| 受入条件 | N/A（構成・設定レビューで検証。NFR-OM-17・NFR-SC-26の検証方法） | 環境別設定一覧と記入例、外部から到達できる範囲 |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）4章・6.2・6.3 | .envをリポジトリに含めない、.env.exampleは実値なし、dbサービス・ポート5432の保持 |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | appはhttp://localhost:8000、dbは5432 |
| データモデル | N/A（論理DBモデルに影響しない） | 該当する設計要素なし |
| 関連ADDR | ADDR-002、ADDR-006、ADDR-008、ADDR-011、ADDR-017 | Cookie Secure（ADDR-002）、TEST_SUPPORT_ENABLED（ADDR-006）、JSONだけのレンダラー（ADDR-008）、INITIAL_DATA_RESET_ALLOWED（ADDR-011）、本番Web/APサーバー・HTTPS関連の環境変数は本書4章の規則（安全側の既定値、真偽値の受付、`.env.example` の扱い）に従ってADDR-017の4章で追加する（ADDR-017） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-001、TASK-016、TASK-020、TASK-021 | 実行環境・設定、初期化指定の抑止、試験用設定、README・環境別設定一覧に適用 |
| 受領指定 | inputs/minicommerce/provided-project-constraints.md 2.3.1（Secret Management）・2.3.2・2.4 | 秘密鍵・DBパスワードは環境変数、dbのポート5432、起動・投入コマンド |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-013 | 委譲された未決事項CK-13 |

## 3. 決定理由

NFR-OM-17・NFR-SC-07は環境ごとの値をプログラム変更なしで切り替え、秘密情報をリポジトリに含めないことを求めるため、値は環境変数で与え、設定漏れのまま本番で開発用機能が有効になる事故を防ぐため既定値を安全側に置く。受領指定はdbのポート5432を定めるが公開範囲は未記載であり、ENV-01は開発者のPC内からのみ接続（DIF-07）、本番は外部から利用者向けサービスのみ到達可能（NFR-SC-26）であるため、ループバックだけに公開する。

## 4. 後続AIが守る制約（該当時のみ）

- 環境変数と既定値：`DJANGO_SECRET_KEY`（必須・既定なし）、`DJANGO_ALLOWED_HOSTS`（必須）、`POSTGRES_DB`・`POSTGRES_USER`・`POSTGRES_PASSWORD`（必須）、`POSTGRES_HOST`（`db`）、`POSTGRES_PORT`（`5432`）、`DJANGO_DEBUG`（`false`）、`SECURE_COOKIES`（`true`。`SESSION_COOKIE_SECURE`・`CSRF_COOKIE_SECURE` に適用）、`TEST_SUPPORT_ENABLED`（`false`）、`INITIAL_DATA_RESET_ALLOWED`（`false`）。必須値の欠落は起動時の設定エラーとする。
- 真偽値は `true`／`false` だけを受け付け、それ以外は起動時の設定エラーとする。
- `.env.example` はENV-01の値（`DJANGO_DEBUG=false`、`SECURE_COOKIES=false`、`INITIAL_DATA_RESET_ALLOWED=true`、`TEST_SUPPORT_ENABLED=false`）と秘密情報の空の記入欄だけを持つ。`TEST_SUPPORT_ENABLED` はpytest用の設定でだけ真にする。
- 秘密情報の値をsettings・compose.yaml・テスト・README・`.env.example` に書かない。pytest用の秘密鍵は実行時に生成してよい。
- README（TASK-021）の環境別設定一覧に、本番で `DJANGO_DEBUG=false`・`SECURE_COOKIES=true`・`TEST_SUPPORT_ENABLED=false`・`INITIAL_DATA_RESET_ALLOWED=false` とすることを明記する。
- compose.yamlのportsは `127.0.0.1:5432:5432` と `127.0.0.1:8000:8000` とし、appからdbへはComposeの内部ネットワークで接続する。
- `django.contrib.admin` をINSTALLED_APPS・URLに含めず、DRFのレンダラー・パーサーはJSONだけとする（環境により切り替えない）。
