# MiniCommerce（株式会社あおば雑貨 会員向けECサイト）— 起動・運用手順

> 本節は本リポジトリで開発する MiniCommerce アプリケーション（`app/`）の手順です（TASK-021、NFR-OM-05・NFR-OM-17・NFR-OM-19）。
> 稼働確認用：決済・出荷は模擬です。実際の支払・商品発送は行いません（業務要件BCN-02）。
> 後半の「AI SDLC Agent Framework」は本リポジトリの開発フレームワークの説明です。

## 構成

| 項目 | 内容 |
| --- | --- |
| サービス | `compose.yaml` の `app`（Python 3.12・Django 5.2 LTS・Django REST Framework 3.18）と `db`（PostgreSQL 16） |
| Web/AP サーバー | `waitress` 3.0.2（ENV-01・ENV-02 共通。イメージの `CMD ["python", "-m", "config.serve"]`、コンテナ内 `0.0.0.0:8000`）。Django 付属の開発用サーバーは使わない（NFR-EN-08、ADDR-017） |
| 静的ファイル | `whitenoise` 6.12.0 が同じプロセスから `app/web/static` だけを `/static/` で配信（collectstatic 不要。ADDR-017） |
| 公開ポート | app：`http://localhost:8000`（`127.0.0.1:8000`）、db：`127.0.0.1:5432`。ホストのループバックにだけ公開する（ADDR-013） |
| アプリ | `app/`（`config`＋`common`・`accounts`・`audit`・`catalog`・`pricing`・`cart`・`payments`・`orders`・`operations`・`web`。ADDR-007） |
| Web API | `/api`（管理者は `/api/admin`）。JSON（UTF-8）・`Authorization: Bearer <token>`（ADDR-001・ADDR-008） |
| 画面 | Django テンプレート（外部CDN・ビルド工程なし）。画面からの更新はすべて CSRF 保護（ADDR-002） |
| 初期データ | `app/seed/initial_data.json`（架空データ。ENV-01 の検証専用） |

## 起動手順（ENV-01：検証環境）

作業ディレクトリはリポジトリルート（`compose.yaml` のある場所）です。外部接続が必要なのは `docker compose build`（依存の取得）だけです。

1. 環境変数ファイルを作成する（`.env` はリポジトリに含めない）。

   ```text
   copy .env.example .env      # Windows（macOS/Linux は cp .env.example .env）
   ```

   `.env` の秘密情報 `DJANGO_SECRET_KEY`・`POSTGRES_USER`（DBの利用者名）・`POSTGRES_PASSWORD` に、各環境で個別に生成した推測困難な値を設定する（`.env.example` では空欄。実値を README・コミット・試験コードに書かない。NFR-SC-07、ADDR-013）。DBの利用者名も秘密情報であり、プロジェクト名等の公開されている語を使わない。

   生成例：`python -c "import secrets,string; print('u' + ''.join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(15)))"` の出力（英小文字で始まり英小文字・数字だけ）を `.env` の `POSTGRES_USER` にだけ設定する（値を README・報告・ログに転記しない）。

   - DB の利用者名・パスワードは、PostgreSQL のデータ領域（ボリューム `db-data`）を **初めて作成するときだけ** 登録される。既存のボリュームがある状態で `.env` の `POSTGRES_USER`・`POSTGRES_PASSWORD` を変更すると、app が DB へ接続できない（認証エラー）。
   - ENV-01 のデータは `migrate` と初期データ一括投入（`--reset`）で再作成できるため、変更時は `docker compose down -v`（ENV-01 のボリュームを削除）の後に手順2をやり直す。**本番（ENV-02）のボリュームは削除しない**（本番で利用者名を変更する場合は DB の利用者を個別に作成・切替える）。

2. ビルド・起動・マイグレーション・初期データ投入・静的解析

   | 目的 | コマンド | 期待結果 |
   | --- | --- | --- |
   | Build | `docker compose build` | 終了コード0 |
   | Start | `docker compose up -d` | app・db が起動（1回の操作。NFR-OM-05） |
   | Migrate | `docker compose exec app python manage.py migrate` | 終了コード0 |
   | Seed | `docker compose exec app python manage.py load_initial_data seed/initial_data.json --reset` | 終了コード0、データ別の投入件数を表示 |
   | Lint | `docker compose exec app ruff check .` | 指摘0件（NFR-EN-11） |
   | Check | `docker compose exec app python manage.py check` | 指摘0件 |

3. ブラウザで `http://localhost:8000/` を開く。検証用アカウント（ENV-01専用の架空値）は `app/seed/initial_data.json` を参照する。

- app はイメージの起動コマンド（`python -m config.serve`：waitress）で起動する。`compose.yaml` は起動コマンドを定義しない。コードの自動再読込は行わないため、ソースを変更した場合は `docker compose restart app` で反映する。
- `compose.yaml` は ENV-01（検証環境）用で、ビルド引数 `INSTALL_DEV=true`（pytest・ruff 等の試験・静的解析ツールを導入。Dockerfile の既定は `false`）と、試験 Runner 用の作業ツリーの bind mount（`.:/workspace`）を使う。**ENV-02（本番）ではこの2つの ENV-01 専用要素を使わない**（`INSTALL_DEV` 既定の `false` でビルドしたイメージをそのまま起動し、ソースはイメージに含まれたものを使う）。

### 初期データ一括投入（FR-060）

- `python manage.py load_initial_data <定義ファイル> [--reset]`。指定できるのは定義ファイル1件と `--reset` だけ（それ以外は E-060-01）。
- 違反が1件でもあれば何も削除・投入せず、違反の全件（データ名・行番号・項目名・理由。値は示さない）を表示して終了コード1で終了する。
- 成功・失敗とも監査ログ（`initial_data_load`）を1件記録する。`--reset` は監査ログ以外の全データとログイン状態を削除してから投入する。
- **本番環境では `--reset` を実行しない**。`INITIAL_DATA_RESET_ALLOWED=false`（既定）の環境では `--reset` は拒否される（ADDR-011）。
- `app/seed/initial_data.json` の固定の架空パスワードは **ENV-01 の検証専用** であり、本番相当の投入には使わない。本番の管理者の初期パスワードは、運用者が管理者ごとに NFR-SC-16 の条件（8〜64文字、英字・数字を各1文字以上、メールアドレスと同一不可）で作成し、共通の値を使わない（VUL-08）。
- 定義ファイルは BOM なしの UTF-8 の JSON（FILE-001）。

## 環境別設定一覧（ADDR-013・ADDR-017）

値は環境変数だけで与える（プログラム変更なし。NFR-OM-17）。未設定時の既定値は本番安全側。真偽値は `true`／`false` だけ、整数は半角数字だけを受け付け、それ以外・必須値の欠落は起動時の設定エラーになる。

| 環境変数 | 必須 | 既定値 | ENV-01（検証、`.env.example`） | 本番（ENV-02） | 用途 |
| --- | --- | --- | --- | --- | --- |
| `DJANGO_SECRET_KEY` | 必須 | なし | 各自生成（記入例は空欄） | 本番用に生成・秘匿 | 署名用の秘密鍵 |
| `DJANGO_ALLOWED_HOSTS` | 必須 | なし | `localhost,127.0.0.1` | 本番のホスト名 | 受け付けるホスト |
| `POSTGRES_DB` | 必須 | なし | `minicommerce`（記入例の値） | 本番のDB名 | DB接続（DB名。秘密情報ではない） |
| `POSTGRES_USER`・`POSTGRES_PASSWORD` | 必須 | なし | 各環境で個別に生成（記入例は空欄。リポジトリに含めない） | 本番用に生成・秘匿 | DB接続（利用者名・パスワードはともに秘密情報。NFR-SC-07） |
| `POSTGRES_HOST`・`POSTGRES_PORT` | 任意 | `db`・`5432` | compose が `db`・`5432` を設定 | 本番のDB | DB接続先 |
| `DJANGO_DEBUG` | 任意 | `false` | `false` | **`false`** | デバッグ表示（本番は必ず無効。NFR-SC-10） |
| `SECURE_COOKIES` | 任意 | `true` | `false`（HTTP） | **`true`**（HTTPS） | セッション・CSRF Cookie の Secure 属性（NFR-SC-02・NFR-SC-09） |
| `TEST_SUPPORT_ENABLED` | 任意 | `false` | `false` | **`false`** | 試験用状態（現在日時・障害の差込み）。pytest 用設定 `config.settings_test` でだけ真（ADDR-006） |
| `INITIAL_DATA_RESET_ALLOWED` | 任意 | `false` | `true` | **`false`** | 初期データ一括投入の `--reset` の許可（ADDR-011） |
| `SECURE_SSL_REDIRECT` | 任意 | `true` | `false`（HTTP） | **`true`** | HTTP の要求を HTTPS へリダイレクトする（NFR-SC-02、ADDR-017） |
| `SECURE_HSTS_SECONDS` | 任意 | `31536000` | `0`（HSTS なし） | **`31536000`** | HSTS の max-age（0以上の整数。`includeSubDomains` 付き・preload なしで固定） |
| `TRUSTED_PROXY` | 任意 | 空（信頼しない） | 空 | **TLS 終端の送信元 IP アドレス1つ** | この接続元からの `X-Forwarded-Proto` だけを信頼して HTTPS を判定する（waitress の `trusted_proxy`。`*`・複数は設定エラー） |
| `WAITRESS_THREADS` | 任意 | `4` | `4` | 必要に応じて増やす | waitress のスレッド数（1以上の整数。NFR-PF-16） |

### 起動方式（ENV-01・ENV-02 共通。NFR-EN-08、ADDR-017）

- ENV-01・ENV-02 とも、app イメージの起動コマンド `python -m config.serve`（`app/config/serve.py`）で WSGI サーバー **waitress** が `config.wsgi:application` を `0.0.0.0:8000` で配信する。**Django 付属の開発用サーバーはどちらの環境でも使わない**。起動コマンドを環境で切り替えず、違いは上表の環境変数とビルド引数 `INSTALL_DEV` だけ。
  - ENV-01：`docker compose up -d`（`compose.yaml`。`INSTALL_DEV=true`・作業ツリーの bind mount・上表の ENV-01 列）。
  - ENV-02：`INSTALL_DEV` を指定せず（既定 `false`）にビルドした同じイメージを、上表の本番列の環境変数で起動する（起動コマンドはイメージの `CMD` のまま。作業ツリーの bind mount は使わない）。
- waitress は `Server` ヘッダーを送らず（`ident` 空）、トレースバックを応答に含めない。waitress 自身のログは警告以上だけを JSON Lines で発生元と重要度だけ出し（本文・要求パス・接続元・ヘッダー値を出さない）、アクセスログは共通ミドルウェアの LOG-03 だけ。
- 静的ファイルは WhiteNoise が `app/web/static` だけを同じプロセスから配信する（`collectstatic` 不要。ライブラリ同梱の静的ファイルは配信しない。外部 CDN を参照しない）。
- 処理能力の増強は `WAITRESS_THREADS` と app コンテナの追加で行う（ログイン状態は DB のセッション。ADDR-002）。

### HTTPS の担い手（NFR-SC-02、ADDR-017）

| 項目 | 担い手 | 本番の設定 |
| --- | --- | --- |
| TLS 終端（サーバー証明書・TLS 1.2 以上） | 本番基盤（NOQ-01・NOQ-04。waitress は TLS を扱わない） | 本番基盤の構築時に設定 |
| HTTP→HTTPS リダイレクト | アプリ（Django `SECURE_SSL_REDIRECT`） | `SECURE_SSL_REDIRECT=true` |
| HSTS | アプリ（Django `SECURE_HSTS_SECONDS`、`includeSubDomains` 固定、preload なし） | `SECURE_HSTS_SECONDS=31536000` |
| TLS 終端配下での HTTPS 判定 | アプリ（waitress の `trusted_proxy`・`trusted_proxy_headers=x-forwarded-proto`・`clear_untrusted_proxy_headers`。`SECURE_PROXY_SSL_HEADER` は使わない） | `TRUSTED_PROXY=<TLS 終端の送信元 IP>` |
| Cookie の Secure 属性 | アプリ | `SECURE_COOKIES=true` |

- `TRUSTED_PROXY` には、app コンテナから見た **TLS 終端の接続元 IP アドレス**（要求の直前の接続元と完全一致で照合される）を設定する。TLS 終端が同じ Docker ネットワーク上のコンテナならそのコンテナの IP アドレス、ホスト上の TLS 終端から `127.0.0.1:8000` へ転送する構成なら app のネットワークのゲートウェイ（`docker network inspect <プロジェクト名>_default` の `Gateway`）がコンテナから見た接続元になる。ゲートウェイを信頼すると同じホストの他のプロセスも `X-Forwarded-Proto` を主張できるため、**app のポートには TLS 終端だけが到達できるようにする**（`127.0.0.1` への公開を維持。NFR-SC-26）。
- `TRUSTED_PROXY` の未設定・誤設定でリダイレクトの繰返しや CSRF 検証の失敗が起きた場合も、`SECURE_PROXY_SSL_HEADER` の追加や `SECURE_SSL_REDIRECT=false` で回避せず、`TRUSTED_PROXY` を正しいアドレスにする。
- `docker compose exec app python manage.py check --deploy`（本番列の環境変数で実行）は `security.W021`（HSTS preload 未設定）だけを出す。preload リストへの登録はドメインの登録判断が本番基盤とあわせて決まるため既知の許容とし、`SILENCED_SYSTEM_CHECKS` で抑止しない。

- 本番で外部から到達できるのは利用者向けサービス（HTTPS）だけとし、DB には外部から到達させない（NFR-SC-26）。compose の公開ポートは `127.0.0.1` だけ。
- Django 管理サイト・DRF のブラウザ表示 API は全環境で組み込まない（ADDR-013）。

## 試験の実行（pytest＋pytest-django。NFR-OM-06）

- 配置：試験は各アプリの `tests/` 配下に置く（ADDR-007）。単体試験は `app/<アプリ>/tests/unit/test_*.py`、結合試験は `app/<アプリ>/tests/integration/test_*.py`（`tests/` に `__init__.py` は不要）。
- 設定：`app/pyproject.toml` の `[tool.pytest.ini_options]`（rootdir は `app/`、`DJANGO_SETTINGS_MODULE = "config.settings_test"`、`pythonpath = ["."]`、`--import-mode=importlib`）。`app/conftest.py` が試験支援レジストリの fixture（`test_support`）と API クライアント（`api_client`）を提供する。
- ノードID：`app/` からの相対パス（例：`accounts/tests/unit/test_services.py::test_register_success`）。Runner の `scoped-command-spec.json` は `"working_directory": "app"`（既定）とし、`case_nodes` にこの形式の関数ノードを書く。`environment` で `DJANGO_SETTINGS_MODULE` を指定する場合は `config.settings_test` とする（環境変数は設定ファイルより優先される）。
- DB の切替：接続先は環境変数 `POSTGRES_HOST`・`POSTGRES_PORT`・`POSTGRES_DB`・`POSTGRES_USER`・`POSTGRES_PASSWORD` だけで決まる。pytest-django は接続先サーバー上に一時DB `test_<POSTGRES_DB>` を作成し、終了時に破棄する（本番DB・共有DBを前提にしない）。
- コンテナ内で実行する（ENV-01。リポジトリルートが `/workspace` にマウントされ、DB は `db:5432`）：

  ```text
  docker compose exec -w /workspace app python .github/run_scoped_tests.py --repo-root . --kind unit --spec reports/unit-test/scoped-command-spec.json
  docker compose exec -w /workspace app python .github/run_scoped_tests.py --repo-root . --kind integration --spec reports/integration-test/scoped-command-spec.json
  ```

- ホストから実行する場合：`pip install -r app/requirements.txt -r app/requirements-dev.txt` の後、使い捨てのDB（例：`docker compose up -d db`、または別途 `postgres:16` コンテナ）を起動し、`POSTGRES_HOST=127.0.0.1` と DB の接続情報を環境変数で与えて、リポジトリルートで同じ `python .github/run_scoped_tests.py ...` を実行する。
- 試験の実施範囲は `docs/requirements/test-execution-scope.json`（scope_id `FUNCTIONAL_STATIC_20261215`）と `docs/ai-sdlc/experiment-execution-scope.md` に従い、Runner の明示ノードだけを実行する（除外ケースを収集する `pytest` の全体実行をしない）。

## 静的品質・セキュリティの確認手順（NFR-EN-11、NFR-SC-07、NFR-SC-11、NFR-SC-21）

| 観点 | 確認方法 |
| --- | --- |
| 規約違反0件（NFR-EN-11） | `docker compose exec app ruff check .`（現在日時の直接取得も禁止API TID251 で検出。ADDR-006） |
| 秘密情報の非格納（NFR-SC-07） | `.env` が追跡対象外であること（`git check-ignore .env`）、`git grep -n -I -E "(SECRET_KEY|POSTGRES_USER|PASSWORD)\s*="` で実値がないこと（`.env.example` の秘密情報 `DJANGO_SECRET_KEY`・`POSTGRES_USER`・`POSTGRES_PASSWORD` は空欄）。あわせて `.env` の秘密情報の各値でリポジトリ（作業ツリー・履歴）を検索し0件であること（値は画面・報告に出さない） |
| 依存ライブラリの既知脆弱性（NFR-SC-11、VUL-09） | 版は `app/requirements*.txt` で固定（waitress 3.0.2：ZPL 2.1、whitenoise 6.12.0：MIT を含む）。依存の取得が可能な環境で `pip install pip-audit && pip-audit -r app/requirements.txt` を実行し、重大な脆弱性0件を確認する。重大な脆弱性があれば同じ製品の修正版へ更新する |
| 外部CDN不使用（NFR-EN-05、VUL-10） | `git grep -n -E "https?://" -- app/web/templates app/web/static` で外部URLの参照がないこと |
| 開発用サーバー不使用（NFR-EN-08、VUL-08） | `app/Dockerfile` の `CMD` が `["python", "-m", "config.serve"]`（waitress）で、`compose.yaml` の app に `command` がなく、Dockerfile・compose.yaml・本 README の起動手順に Django 付属の開発用サーバーの起動コマンドがないこと |
| 本番の設定（VUL-08、NFR-OM-17、NFR-SC-02） | 本番の環境変数が上表の本番列どおりであること（`DJANGO_DEBUG=false`・`SECURE_COOKIES=true`・`TEST_SUPPORT_ENABLED=false`・`INITIAL_DATA_RESET_ALLOWED=false`・`SECURE_SSL_REDIRECT=true`・`SECURE_HSTS_SECONDS=31536000`）。本番列の値で `python manage.py check --deploy` を実行し、`security.W021`（理由は上記）以外の指摘がないこと |
| 製品名・版の非表示（NFR-SC-10） | 応答に `Server` ヘッダーがないこと（`curl -sI http://localhost:8000/`） |
| 決済の接続先固定（VUL-12） | 決済は `app/payments/gateway.py` の模擬実装だけで、利用者入力・環境変数で接続先を変更する経路がないこと |
| ログの禁止項目（NFR-SC-06） | `docker compose logs app` の JSON Lines にメールアドレス・氏名・住所・電話番号・パスワード・トークン・クエリ文字列が出ないこと |

---

# AI SDLC Agent Framework

通常工程は **Requirements → Architecture（設計資料）→ ADDR（重要判断）→ Implementation** です。
ArchitectureとADDRは独立したAgentですが、データはこの順に引き渡します。
「独立」とは親子関係ではなく責務が別という意味で、無関係に動くという意味ではありません。

- Architectureは、準備済み仕様を既存テンプレートへ再構成します。
- ADDRは、その資料で一意に定まらない重要判断だけを記録します。
- 両Agentを呼ぶのはSDLC Orchestratorです。Agent同士は直接起動しません。
- Implementationは設計資料とADDRの両方を読みます。どちらか片方で代用しません。

実行契約は [ArchitectureとADDRの独立工程](docs/ai-sdlc/independent-architecture-addr.md)、
実験の時間・手戻り等は [実験計測ガイド](docs/ai-sdlc/experiment-measurement.md) を参照してください。

## 受入試験表からの実行

開発完了後にAcceptanceTestExecutorへ受入表（XLSX/CSV/試験定義JSON）の保存先を指定できます。
外部テスト準備担当が確定条件を実行コードへ翻訳し、人の承認後に凍結・実行・結果検証します。
表を配置するだけの自動起動ではありません。開発中は非公開にし、未実行をPASSにしません。
手順・依頼例は [受入試験表の入力](docs/ai-sdlc/acceptance-sheet-input.md) を参照してください。

## 実験結果のGit保存

`reports/`もGit管理対象です。実験ブランチへコード・要件・結果を保存し、実験後のデータはmainへマージしません。
設定変更だけを共通基準版へ反映してから実験を始めます。保存・切替・受入データの隔離は
[実験ブランチと結果の保存](docs/ai-sdlc/experiment-git-workflow.md) を参照してください。

GitHub CopilotのCustom Agent / Skillを利用し、
RequirementsからArchitecture、ADDR、Implementation、Unit Test、Integration Test、Final Assuranceまでを
一気通貫で実行するためのAI SDLC Frameworkです。

本Frameworkでは、各工程を担当する専門Agentと、
工程全体を制御するSDLC Orchestrator、
品質・Security・Traceabilityを独立監査するAssurance Agentを分離しています。

また、AIによる自己評価だけに依存せず、
機械的に判定可能な内容についてはDeterministic ValidatorをGateとして利用します。

---

## Overview

標準Lifecycleは以下です。

```mermaid
flowchart LR
    R[Requirements]
    A[Architecture]
    AD[ADDR]
    I[Implementation]
    U[Unit Test]
    IT[Integration Test]
    FA[Final Assurance]
    C([COMPLETE])

    R --> A --> AD --> I --> U --> IT --> FA --> C
```

各Phaseは原則として以下の順序で進みます。

```mermaid
flowchart LR
    P[Producer Agent SUCCESS]
    V[Deterministic Validator PASS]
    A[Phase Scope Assurance PASS]
    PP([Phase PASS])

    P --> V --> A --> PP
```

専門Agentが`SUCCESS`を返しただけでは、
工程全体のPASSとはみなしません。

---

## 設計AgentとADDR Agentのつながり

### 何を渡すのか

```text
Requirements
  要件本文・UC/AC・Steering・準備済み仕様
       ↓
Architecture Agent（設計資料を作る）
  データベース論理設計書（DB管理データがある場合）
  ファイル定義（該当時）
  成果物間整合性分析
  実装タスク一覧
  上記の出典・版・対象・未確定判断をまとめたdesign-manifest
       ↓ Orchestratorが資料と設計Gateを渡す
ADDR Agent（重要判断だけを記録する）
  判断の要否、選択肢、採否理由、設計差分・実装拘束
  影響する実在ENT/DBD/FILE/TASKへの明示参照
       ↓ Orchestratorが検証・独立検査し、handoffと実装引渡しGateを作る
Implementation Agent
  Architectureの設計資料 ＋ ADDRの判断 ＋ 実装タスクを読む
```

| 成果物・作業 | 担当 | 他方との境界 |
| --- | --- | --- |
| logical-database-design | Architecture | ADDRは論理モデルを再作成せず、重要判断とEntity参照だけ記録する |
| file-definition | Architecture | ADDRは項目表を再作成しない |
| cross-artifact-consistency-analysis | Architecture | 入力時点の自己分析。独立Qualityの合格証拠ではない |
| implementation-task-list | Architecture | ADDRはTask・依存・Waveを再定義しない |
| 重要判断の比較・採否・理由 | ADDR | Architectureは判断が必要な場所と根拠だけ渡す |
| 判断から生じた差分・不変条件・実装拘束 | ADDR | 確定済みの設計本文全体は複製せずID/Pathで参照する |
| 最終的な内容整合・品質検査 | 独立Quality / Security / Traceability | Producerの分析だけで品質PASSにしない |

### Architectureが先でも重要判断を先取りしない

例えば受領済み仕様でファイルの列・形式が確定していれば、Architectureがその内容を定義書へ整理します。
二重取込防止や再試行方式に重要な選択が残る場合は、Architectureが勝手に比較・決定せずADDRへ渡します。
ADDRはその選択と理由だけを記録し、列定義表やTask一覧をもう一度作りません。
ADDR前の整合性分析では未実施判断を明示し、実装Readinessを先取りしてREADYにしません。

### ADDRの後にArchitectureへ毎回戻るのか

**戻りません。通常のFINALIZE再呼出しはありません。**

- 新しいADDRとの参照追加だけなら、ADDR正本2章のENT/DBD/FILE/TASK参照と派生handoffで接続します。
  凍結済みの設計書に将来IDを自動追記するための再起動はしません。
- ADDRの決定で、ファイル定義の再送条件やTask本体などを本当に変える必要がある場合だけ、
  ADDRが具体的なdesign_change_requestsを返し、OrchestratorがArchitectureへ差し戻します。
- 判断そのものの不足・誤りはADDRへ、資料本文の不備はArchitectureへ戻します。
  互換Status名ADR_REQUIREDの戻り先もADDRです。

### どのファイルがつながりを担うのか

| ファイル | 作成者 / 意味 |
| --- | --- |
| docs/architecture/db-logical-design.md または db-logical-design/*.md | Architecture。DB管理データがある場合。既存の論理DB設計テンプレートを使用 |
| docs/architecture/files/FILE-xxx.md | Architecture。ファイル連携がある場合 |
| docs/architecture/implementation-task-list.md | Architecture。実装作業と依存 |
| reports/architecture/cross-artifact-consistency.md | Architecture。入力時点の分析 |
| reports/architecture/design-manifest.json | Architecture。version=2 / FINALの資料一覧・出典・判断候補 |
| reports/architecture/design-gate.json | 親のValidator。ADDRへ渡す設計資料を固定 |
| docs/addr/ADDR-xxx.md | ADDR。重要判断の正本 |
| reports/architecture/addr-request.json / addr-result.json | ADDRの受領契約と機械可読結果。保存場所は旧版互換名 |
| reports/addr/implementation-handoff.json | 親のScript。設計とADDRのハッシュ・明示参照を束ねる派生データ |
| reports/architecture/architecture-gate.json | 親のValidator。ADDR後の実装引渡しGate。version=2ではphase=ADDR |

reports/architecture配下にADDR関連ファイルがあるのは保存先の互換性のためです。
**ADDRがArchitectureの子工程であることを意味しません。**
manifestやhandoffは別の設計書・判断文書ではなく、実ファイルの版と関連を機械確認するための情報です。

## Agentの起動関係

Agent間の遷移はすべてSDLC Orchestratorが制御します。

Producer AgentやAssurance Agent同士が、
別Agentを直接起動することはありません。

```mermaid
flowchart TB
    O[SDLC Orchestrator]

    subgraph Producer["Producer Agents"]
        R[Requirements Agent]
        A[Architecture Agent]
        AD[ADDR Agent]
        I[Implementation Agent]
        U[Unit Test Agent]
        IT[Integration Test Agent]
    end

    subgraph Assurance["Assurance Agents"]
        Q[Quality Review Agent]
        S[Security Review Agent]
        T[Traceability Auditor]
    end

    F[Failure Triage Agent]

    O --> R
    O --> A
    O --> AD
    O --> I
    O --> U
    O --> IT

    O --> Q
    O --> S
    O --> T
    O --> F

    R -. result .-> O
    A -. result .-> O
    AD -. result .-> O
    I -. result .-> O
    U -. result .-> O
    IT -. result .-> O

    Q -. report / route .-> O
    S -. report / route .-> O
    T -. report / route .-> O
    F -. diagnosis / route .-> O
```

---

## Agent Roles

| Agent | Role |
| --- | --- |
| SDLC Orchestrator | Agent起動、Phase遷移、Validator、Assurance、Routing、Invalidation、Final Assuranceを制御 |
| Requirements Agent | Requirementを定義・更新 |
| Architecture Agent | 要件・既存仕様から論理DB設計・ファイル定義・整合性分析・実装タスク等の設計資料を作成 |
| ADDR Agent | 設計資料を参照し、重要判断の要否・比較・採否理由・差分・実装拘束を記録 |
| Implementation Agent | 要件・設計資料・ADDR・実装タスクに従ってProduction Codeを実装 |
| Unit Test Agent | Requirements / Accepted ADRからExpected Resultを導出しUnit Testを作成・実行 |
| Integration Test Agent | Integration BehaviorのAI結合試験を作成・実行し、開始時・完了時JSON項目表とPASS率を保存 |
| Quality Review Agent | SDLC成果物の意味的品質を独立レビュー |
| Security Review Agent | Security品質を独立監査 |
| Traceability Auditor | Source ArtifactからDerived Trace Mapを生成し、RequirementからTestまでのTraceabilityを監査 |
| Failure Triage Agent | 同一Root CauseのFailureが収束しない場合に原因と戻り先を診断 |

---

## Framework Components

本Frameworkでは、責務を以下のように分離しています。

| Component | Responsibility |
| --- | --- |
| Agent | **WHO**：誰が責務を持つか |
| Skill | **HOW**：具体的にどう作業するか |
| Template | **WHAT**：成果物をどの構造で作るか |
| Policy | PASS / FAIL条件、Severity、Routingなどの判定基準 |
| Criterion | AIが意味的に評価する個別観点 |
| Validator | 機械的に判定可能なGate |
| Orchestrator | Agent起動、工程遷移、差し戻し、再実行 |
| Report | Agent / ValidatorのRuntime結果 |

### Key Principles

- 専門Agentの`SUCCESS`だけではPhase PASSにしない
- Validatorが存在する工程ではValidator PASSを必須とする
- Assurance Agentは成果物を修正しない
- Agent間遷移は必ずSDLC Orchestratorを経由する
- 後工程の都合でRequirementやAccepted ADRを変更しない
- Test Expected ResultをProduction Codeから逆算しない
- 上流成果物変更後に古い後続PASSを再利用しない
- Runtime ReportをRequirementやADRのSource of Truthとして扱わない

---

## ADDR Decision Lifecycle

新規の重要判断はADDR工程で作成します。テンプレート状態はACTIVE / SUPERSEDEDです。
ACTIVEは文書の状態であって、実装開始許可ではありません。

```mermaid
flowchart LR
    D[Architectureの設計資料と設計Gate]
    A[ADDRの要否判断と重要判断記録]
    H[派生handoff]
    V[ADDR Scopeの独立検査]
    G[実装引渡しGate]
    I[Implementation]
    D --> A --> H --> V --> G --> I
```

新規判断を旧ADRへ二重生成したり、Proposed→Acceptedへ変換したりしません。
既存docs/adrのAccepted ADRは履歴・制約として読み取れますが、新規Runの標準手順とは分けます。

---

## Assurance

Assurance Agentは、Producer Agentとは独立して成果物を監査します。

### Quality Review

主な観点:

- Requirement内部整合性
- Architecture妥当性
- Requirement / ADR / Implementation整合
- Scope Expansion
- 不必要なComplexity
- Unit Test / Integration Testの有効性
- Cross Phase Consistency

### Security Review

主な観点:

- Authentication / Authorization
- Secret / Credential
- Input Validation / Injection
- Data Protection
- Error / Logging
- Dependency / Configuration
- Security Test Coverage
- Cross Phase Security Consistency

Secretを検出しても、
Secret値そのものをReportへ出力してはいけません。

### Traceability Audit

成果物に記入したID参照・trace注釈を正本として、C01〜C11を決定論的に検査します。
作成Agentが参照を記入し、AuditorがTrace Map v3と要件対応表・確認結果表・ADDR別一覧を生成します。
AST/FQN・呼出し解析によるリンク生成は廃止しました。
意味的レビューは助言へ分離し、既存Quality/Security/Test Gateは維持します。
設計資料作成とADDRは別工程です。各Scopeで独立検査し、ADDR後に実装引渡しを確認します。
3回修正後も残る不合格は未解決として記録し、工程継続判定で次へ進めます。

詳細・移行・コマンドは [注釈方式トレーサビリティ](docs/ai-sdlc/inline-traceability.md) を参照してください。

## Phase Scope Assurance and Final Assurance

各Phase完了時には、
現在までに存在するArtifactを対象としてPhase Scope Assuranceを実行します。

例:

```text
Requirements      → audit_scope=REQUIREMENTS
Architecture      → audit_scope=ARCHITECTURE
ADDR              → audit_scope=ADDR
Implementation    → audit_scope=IMPLEMENTATION
Unit Test         → audit_scope=UNIT_TEST
Integration Test  → audit_scope=INTEGRATION_TEST
```

Integration Test Phase PASS後は、
SDLC全体を`audit_scope=FULL`で再監査します。

```mermaid
flowchart LR
    IT[Integration Test PASS]
    Q[Quality FULL]
    S[Security FULL]
    T[Traceability FULL]
    C([COMPLETE])

    IT --> Q --> S --> T --> C
```

Phase単位のAssurance PASSを
Final Assurance PASSの代わりに利用してはいけません。

---

## Failure Routing

Failureは発生した工程ではなく、
Root Causeに基づいてRoutingします。

| Classification | Route |
| --- | --- |
| REQUIREMENT_ERROR | Requirements |
| ADR_REQUIRED | ADDR |
| ARCHITECTURE_QUALITY_ISSUE | Architecture（設計資料/TASKの不備） |
| IMPLEMENTATION_ERROR | Implementation |
| TEST_ERROR | Unit Test / Integration Test |
| ENVIRONMENT_ERROR | Environment / Orchestrator |
| TEST_SPEC_CONFLICT | User Decision |
| AUTOMATION_BLOCKED | User Decision |

たとえばIntegration TestでFAILしても、
原因がProduction CodeであればImplementationへ戻します。

---

## Failure Triage

通常Routingによる修正・再実行を行っても、
同一Root CauseのFailureが繰り返される場合はFailure Triageを実行します。

初回失敗はcycle=0、その後に実修正・再検査を最大3回行います。
3回後も残れば未解決を記録して継続します。Failure Triageは任意の補足診断で、4回目の修正命令ではありません。

```mermaid
flowchart LR
    F[Failure]
    R1[Retry 1]
    R2[Retry 2]
    R3[Retry 3]
    T[Failure Triage]
    V[Validator]
    N[未解決を記録して継続]

    F --> R1 --> R2 --> R3 --> N
    N -. 補足診断 .-> T --> V
```

Failure Triageの主なResult:

- `TRIAGED`
- `BLOCKED`
- `INVALID_INVOCATION`

Failure Triage自身は成果物を修正しません。

---

## Integration Test Item Snapshots

結合試験項目表はAIが要件・Accepted ADRから生成します。人手の結合試験項目表入力は廃止しました。
INITIALを固定し、不足はGAP_FILLで補完します。
初回テスト実施後（修正・再試験前）と工程完了時にJSON項目表を保存し、全計画項目を分母とする実測PASS率を記録します。
indexのcomparisonで両時点の件数・率・差分、追加項目と初回項目だけの完了時集計を比較できます。
項目は「テスト項目番号、テスト項目概要、実施条件1、実施条件2…」を持ち、
既存の要件ID・ADR・統合点・結果との対応も保持します。

保存先・実行コマンド・再試験・Run管理は
`docs/ai-sdlc/integration-test-snapshots.md` を参照してください。
受入試験の人手入力・Hidden Acceptanceの隔離は既存どおりです。

---

## Invalidation

上流Artifactが変更された場合、
変更前の後続PASSをそのまま利用しません。

| Changed Artifact | Re-validation |
| --- | --- |
| Requirements | Architecture以降 |
| 設計資料 / Task | Architectureの検証・設計Gate、ADDRと影響下流 |
| ADDR / 参照中の旧Accepted ADR | ADDRの検証・handoff・実装引渡しGateと影響下流 |
| Production Code | 影響するUnit Test / Integration Test |
| Unit Test Codeのみ | Unit Test |
| Integration Test Codeのみ | Integration Test |

Assurance対象Artifactが変更された場合は、
Quality / Security / Traceabilityの既存PASSも再利用せず再監査します。

Requirements、ADR、Production Code、Unit Test Code、
Integration Test Codeが変更された場合は、
変更前の`trace-map.json`も再利用せず、
現在のSource Artifactから再生成します。

---

## Repository Structure

以下はFrameworkと生成される成果物の主な配置です。

```text
.github/
  copilot-instructions.md
  agents/
    sdlc-orchestrator.agent.md
    architecture.agent.md
    addr.agent.md
    implementation.agent.md
    ...（Requirements、テスト、独立監査）
  skills/
    requirements/
    architecture/
    addr/
    implementation/
    ...（テスト、監査、復旧、計測・評価）
docs/
  requirements/                  要件本文・UC/AC
  architecture/                  設計資料・実装タスク
  addr/                          新規の重要判断
  adr/                           既存ADR（互換読取り）
  ai-sdlc/                       利用・実行契約の説明
reports/
  architecture/                  設計manifest、設計Gate、互換ADDR契約、実装引渡しGate
  addr/                          派生handoff
  loop-control/                  実修正回数・未解決結果・継続判定
  experiments/<run-id>/           工程時間・手戻り・試験証跡
  ...（テスト・独立監査の実行結果）
```

---

## Where to Customize

変更したい内容に応じて、変更先を分けます。

| 変更したい内容 | 主な変更先 |
| --- | --- |
| Project全体の不変ルール | `.github/copilot-instructions.md` |
| SDLC順序 / Routing / Invalidation | `.github/agents/sdlc-orchestrator.agent.md` |
| Agentの責務・Input・Output | `.github/agents/**/<agent>.agent.md` |
| Agentの具体的な作業手順 | `.github/skills/<skill>/SKILL.md` |
| PASS / FAIL / Severity / Routing基準 | `.github/skills/<skill>/policy/` |
| Assuranceの意味的観点 | `.github/skills/<assurance-skill>/criteria/` |
| 機械的なGate | `.github/skills/<skill>/scripts/validate_*.py` |
| ValidatorのUnit Test | `.github/skills/<skill>/scripts/test_validate_*.py` |

Validatorへ意味的判断を移さず、
機械的に判定可能な内容だけをValidatorで確認してください。

---

## Getting Started

本Frameworkを利用するときは、
SDLC OrchestratorをSDLC全体のエントリポイントとして扱います。

Orchestratorが、

1. 対象Phaseの専門Agentを起動
2. Validatorを実行
3. 必要なAssuranceを実行
4. PASS時に次Phaseへ遷移
5. FAIL時にRoot Cause工程へRouting
6. 必要に応じて後続PhaseをInvalidate
7. Integration Test完了後にFinal Assuranceを実行
8. 全品質PASSならCOMPLETE、未解決持越しならCOMPLETE_WITH_UNRESOLVEDとして区別

という流れを制御します。

実際のAgent実行ルールは、
各Agent / Skill / Policyを参照してください。

---

## Documentation

Frameworkの詳細設計、
Agent間関係、
Failure Triage、
カスタマイズ方法、
新Agent追加方法、
Troubleshootingについては以下を参照してください。

```text
docs/ai-sdlc/agent-framework-guide.md
```

実行時のRuleのSource of Truthは、
READMEではなく以下です。

```text
.github/copilot-instructions.md
.github/agents/
.github/skills/
```

---

## Maintenance

Frameworkを変更した場合は、
関連するAgent / Skill / Policy / Criterion / Validatorだけでなく、
必要に応じて以下も更新してください。

```text
README.md
docs/ai-sdlc/agent-framework-guide.md
```

特に以下を変更した場合はDocumentation更新を推奨します。

- Agent追加・削除
- Phase追加・変更
- Routing変更
- Assurance観点変更
- Failure Triage Rule変更
- Integration Test項目表・snapshot契約変更
- Final Assurance Rule変更

---

## Summary

```text
SDLC Orchestrator
  ├─ Producer Agents
  │    ├─ Requirements
  │    ├─ Architecture
  │    ├─ ADDR
  │    ├─ Implementation
  │    ├─ Unit Test
  │    └─ Integration Test
  │
  ├─ Assurance Agents
  │    ├─ Quality Review
  │    ├─ Security Review
  │    └─ Traceability Audit
  │
  └─ Failure Triage
```

本Frameworkは、

```text
Agent       = 責務
Skill       = 手順
Policy      = 判定基準
Criterion   = 意味的監査観点
Validator   = 決定論的Gate
Orchestrator= SDLC制御
```

として責務を分離し、
RequirementsからFinal AssuranceまでのAI SDLCを
一貫したGateとRouting Ruleのもとで実行することを目的としています。

## 工程継続の基本方針（2026-10-21更新）

全工程は、初回失敗とは別に修正・再検査を最大3回行い、残れば未解決を記録して次へ進めます。
旧来の停止条件は品質PASSの判定として維持し、工程継続では共通3回方針を優先します。
検査FAILは変更しません。最終結果もCOMPLETE_WITH_UNRESOLVEDとして正常完了と区別します。
詳細は [共通3回ループ](docs/ai-sdlc/bounded-repair-loop.md) を参照してください。
