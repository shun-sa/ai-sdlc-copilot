---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-017"
title: "本番Web/APサーバー・起動方式・静的ファイル配信とHTTPS関連の担い手"
design_type: "非機能"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T04:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "ENV-01・ENV-02とも同じ起動コマンドでWSGIサーバーwaitressがDjangoを配信して開発用サーバーを使わず、静的ファイルはWhiteNoiseが同じプロセスからweb/staticだけを配信し、TLS終端は本番基盤、HTTPSリダイレクト・HSTS・TLS終端配下のHTTPS判定は本番安全側の既定値を持つアプリの環境変数で行う"
---

# ADDR：本番Web/APサーバー・起動方式・静的ファイル配信とHTTPS関連の担い手

## 1. 決定内容

ENV-01・ENV-02とも同じappイメージの起動コマンド（`python -m config.serve`）で、純Python製のWSGIサーバーwaitress（`waitress==3.0.2`）が `config.wsgi:application` を配信し、Django付属の開発用サーバーは起動構成に含めない。静的ファイルはWhiteNoise（`whitenoise==6.12.0`）が同じプロセスから `web/static` だけを配信し、TLS終端（サーバー証明書・TLS 1.2以上）は本番基盤が担い、HTTPSリダイレクト・HSTS・TLS終端配下のHTTPS判定は本番安全側の既定値を持つアプリの環境変数（4章）で行う。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | NFR-EN-08、NFR-EN-03、NFR-EN-05、NFR-EN-12、NFR-OM-01、NFR-OM-05、NFR-OM-17、NFR-SC-02、NFR-SC-06、NFR-SC-10、NFR-SC-11、NFR-SC-19、NFR-SC-21、NFR-SC-26、NFR-PF-16 | 本番で開発用サーバーを使わない（VUL-08）、本番基盤に依存しない実装、依存取得はビルド時のみ・外部CDNなし、AGPL・ライセンス不明のライブラリの不使用、サーバー自身のログの形式と禁止項目（要求先に検索条件を含めない。LOG-02・LOG-03）、1回の起動、環境別設定、本番はHTTPSのみ（DIF-08）、製品名・版の非表示、依存の既知の脆弱性（VUL-09）、ログイン状態を暗号化通信だけで送ること、外部から到達できる範囲、プログラム変更なしの増強 |
| 受入条件 | N/A（構成・設定レビューで検証。NFR-EN-08・NFR-SC-02・NFR-EN-12の検証方法。docs/requirements/test-execution-scope.jsonのSTATIC_QUALITY） | 本番の起動構成、HTTPS関連の担い手と設定値、依存一覧とライセンス |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）3章・4章 | Python 3.12・Django 5.2 LTS、Docker Compose（app・db）、本番基盤に依存しない、外部CDNなし、本番HTTPS・検証環境HTTP可 |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 4章のapp・db） | appはhttp://localhost:8000（コンテナ内は0.0.0.0:8000で待受け）、TLS終端は未決の本番基盤（NOQ-01・NOQ-04） |
| データモデル | N/A（論理DBモデルに影響しない） | 該当する設計要素なし |
| 関連ADDR | ADDR-002、ADDR-006、ADDR-007、ADDR-008、ADDR-010、ADDR-013、ADDR-014 | Cookie Secure・セッションのDB保存（ADDR-002）、試験は同一プロセスのpytest（ADDR-006）、設定パッケージconfigとweb（ADDR-007）、JSONだけのAPIと内部情報の非表示（ADDR-008）、ログのフォーマッタと標準出力（ADDR-010）、環境変数の規則・127.0.0.1への公開・管理サイトなし（ADDR-013。本書は内容を変更せず4章で項目を追加）、同梱の静的JavaScript（ADDR-014） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-001、TASK-021 | ENV-01・ENV-02の起動構成と依存定義（TASK-001）、環境別設定一覧・READMEでの静的確認（TASK-021）。BLK-004の判断 |
| 受領指定 | inputs/minicommerce/provided-project-constraints.md 2.2.2・2.3.1・2.4 | ログの必須・禁止項目、本番HTTPS・外部CDNなし・依存取得時だけの外部接続、Build `docker compose build`・Start `docker compose up -d` |
| Assurance引継ぎ | reports/security-review/security-review-report.json SR-ARCH-004、SR-ARCH-WP-01〜SR-ARCH-WP-04、SR-IMPL-003、reports/quality-review/quality-review-report.json QR-IMPL-001、QR-ARCH-011 | サーバー自身のログ、HSTS・リダイレクトの担い手と既定値、静的配信、製品名・版の露出と版固定、ライセンスの判断基準 |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-030、ARCH-CI-031 | 委譲された未決事項CK-16 |

## 3. 決定理由

NFR-EN-08は製品を設計に委ねるため、pytestのDjangoテストクライアントと同じWSGIの処理経路をそのまま配信でき、追加の依存がない純Pythonでビルド時に取得でき、`Server` ヘッダーと既定のエラー本文から製品名を設定で除ける（NFR-SC-10、SR-ARCH-WP-04）waitressを選び、ENV-01も同じ起動にして開発用サーバーへの切替そのものを無くし、静的ファイルは受領済みのサービス構成（app・db）を変えずに同じプロセスで配信できるWhiteNoiseとした。TLS証明書の調達と終端は未決の本番基盤（NOQ-01・NOQ-04）に属するが、HTTPSリダイレクトとHSTSを基盤に依存させない（NFR-EN-03）ためアプリの設定口に置き、既定値を本番安全側にしてENV-01のHTTP（NFR-SC-02）は `.env.example` で緩める（ADDR-013と同じ方式）。

不採用：gunicornは全応答に `Server: gunicorn` を付け、設定で除けない。uvicorn等のASGIサーバーは本番の処理経路が試験（WSGI）と異なる。nginx等の別コンテナは受領済みのサービス構成を変える。

## 4. 後続AIが守る制約（該当時のみ）

- 起動：Dockerfileの `CMD` は `["python", "-m", "config.serve"]` とし、compose.yamlはappの `command` を定義しない。`config/serve.py`（ADDR-007の設定パッケージ）はDjangoの設定値を読み、waitressの `serve()` を `listen="0.0.0.0:8000"`・`ident=""`・`threads`（`WAITRESS_THREADS`）で呼ぶ。`manage.py runserver`・`--insecure`・`waitress-serve` コマンドをDockerfile・compose.yaml・README・起動手順に書かない。
- ENV-01とENV-02の違いは環境変数（ADDR-013と本書）とビルド引数 `INSTALL_DEV`（ENV-01だけ試験・静的解析ツールを導入）だけとし、起動コマンドを環境で切り替えない（TASK-001の「ENV-01の起動方式と区別できること」はこの区別で満たす）。ENV-01でもコードの自動再読込を行わず、変更は `docker compose restart app` で反映する。
- 依存：`requirements.txt` に `waitress==3.0.2` と `whitenoise==6.12.0`（extrasなし。どちらも追加の依存なし）を版固定で加え、`docker compose build` の時だけ取得する。ライセンスはwaitressがZPL 2.1、WhiteNoiseがMITで、依存一覧・ライセンス・脆弱性の照合（NFR-EN-12、NFR-SC-11、VUL-09。TASK-021）の対象に含める。照合で重大な脆弱性が見つかった場合は同じ製品の修正版へ更新し、製品を替える場合はADDRへ戻す。
- 製品名の非表示：waitressの `ident` は空とし（`Server` ヘッダーを送らず、waitress自身のエラー本文にも製品名を出さない）、`expose_tracebacks` を有効にしない。Django・WhiteNoiseの応答に `Server` ヘッダーを設定しない（設定するとwaitressが製品名入りの `Via` を付ける）。
- サーバー自身のログ：waitressにアクセスログを追加しない（LOG-03はADDR-010のミドルウェアだけが出す）。`waitress` ロガーは警告以上だけをADDR-010のフォーマッタ経由で標準出力へ出し、他ライブラリの出力と同じく発生元と重要度だけを記録して、メッセージ本文・引数（要求パス・接続元・プロキシのヘッダー値を含む）・例外内容を出さない。ルートロガーにADDR-010のハンドラーを置き、waitressの `logging.basicConfig()` による平文のハンドラーを追加させない。
- 静的ファイル：`whitenoise.middleware.WhiteNoiseMiddleware` を `SecurityMiddleware` の直後に置き、`WHITENOISE_USE_FINDERS=True`・`WHITENOISE_AUTOREFRESH=False`、保存方式はDjango標準の `StaticFilesStorage`（manifest・圧縮なし）とする。`STATICFILES_FINDERS` は `FileSystemFinder` だけ、`STATICFILES_DIRS` は `web/static` だけとし、DRF等のライブラリ同梱の静的ファイルを配信しない（NFR-SC-10）。`STATIC_ROOT` を設定せず、`collectstatic` を起動・ビルドの手順に含めない。画面から外部のURL（CDN）を参照しない（NFR-EN-05）。
- HTTPS：waitressはTLSを扱わず、TLS終端は本番基盤が担う（NOQ-04）。`SECURE_HSTS_INCLUDE_SUBDOMAINS=True` と `SECURE_HSTS_PRELOAD=False` を固定し、`SECURE_PROXY_SSL_HEADER` は設定しない。TLS終端の配下でのHTTPS判定は、`TRUSTED_PROXY` を設定した場合だけwaitressの `trusted_proxy`（その値）・`trusted_proxy_headers`（`x-forwarded-proto` だけ）・`clear_untrusted_proxy_headers`（真）で行う。`manage.py check --deploy` の `security.W021`（preload）はドメインの登録判断が本番基盤とあわせて決まるため既知の許容とし、`SILENCED_SYSTEM_CHECKS` で抑止せずREADMEに理由を記載する。
- 追加する環境変数と既定値（ADDR-013の規則に従い、不正値は起動時の設定エラー）：`SECURE_SSL_REDIRECT`（`true`）、`SECURE_HSTS_SECONDS`（`31536000`、0以上の整数。0はHSTSなし）、`TRUSTED_PROXY`（空＝プロキシのヘッダーを信頼しない。TLS終端の送信元IPアドレス1つだけを受け付け、`*` は設定エラー）、`WAITRESS_THREADS`（`4`＝waitressの既定値、1以上の整数）。`.env.example` はENV-01の値（`SECURE_SSL_REDIRECT=false`、`SECURE_HSTS_SECONDS=0`、`TRUSTED_PROXY` は空、`WAITRESS_THREADS=4`）を持つ。
- README（TASK-021）の環境別設定一覧に、ENV-02で `SECURE_SSL_REDIRECT=true`・`SECURE_HSTS_SECONDS=31536000` とし `TRUSTED_PROXY` にTLS終端のアドレスを設定すること、appのポートにはTLS終端だけが到達できるようにすること（ADDR-013の `127.0.0.1` への公開を維持。NFR-SC-26）、ENV-01・ENV-02ともwaitressで起動し開発用サーバーを使わないことを記載する。処理能力の増強は `WAITRESS_THREADS` とappコンテナの追加で行う（NFR-PF-16。ログイン状態はDBのセッション：ADDR-002）。
