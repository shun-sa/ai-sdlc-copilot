# 実装タスク一覧・進捗

本書は要件・論理DB設計（docs/architecture/db-logical-design.md）・ファイル定義（docs/architecture/files/FILE-001.md）・受領済みプロジェクト指定を根拠に、Implementation Agentが実行する作業単位・依存・Wave・検証方法を整理する。重要方式の判断は含めない。各TaskのRelated ADR欄の候補キー（CK-01〜CK-16）は独立ADDR工程の判断対象であり（CK-01〜CK-15はADDR-001〜ADDR-015で判断済み。CK-16は版1.2で追加し未判断）、Implementationは実装引渡しGate（validate_design.py --check-gate）の成立後、本書とあわせて後続ADDRの正本（docs/addr/）を読んでから着手する。

## 1. 文書情報

| 項目 | 内容 |
| --- | --- |
| Document ID | DOC-IMPL-TASK-001 |
| 対象システム | MiniCommerce（Django 5.2 LTS＋Django REST Framework＋PostgreSQL 16、Docker Compose、app/配下） |
| Baseline / Commit | c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e＋Requirements工程の未コミット整合修正（RUN-20261216T001912-3ab6e572。内容はdesign-manifestのSHA-256で固定） |
| Version | 1.2 |
| Status | DRAFT（CK-16のADDR判断前。実装の再開は新しい設計Gate・ADDR再検査・実装引渡しGateの成立後） |
| Owner | Architecture Agent（作成）／Implementation Agent（進捗更新） |
| Last Updated | 2026-12-16 |

## 2. Source Baseline

| Source Type | ID / Path | Required Status / Version | Purpose |
| --- | --- | --- | --- |
| Requirements | docs/requirements/requirements.md と分割要件一式（functional・non_functional・data・external_interface・ui_report・glossary）、docs/requirements/expected-fr.txt（26件） | Requirements工程 品質PASS（reports/loop-control/phase-REQUIREMENTS.json）。人レビュー未実施のまま基準とする（ASM-REQ-001） | Scope / Requirement |
| Use Case | docs/requirements/use-cases/UC-001.md〜UC-013.md | AC/Pass-Fail RuleはUC詳細が正本 | Behavior / AC |
| ADR | ADDR-001〜ADDR-015（docs/addr/。CK-01〜CK-15の判断、ACTIVE）。CK-16（本番Web/APサーバー・起動方式の切替・静的ファイル配信・本番のHTTPS終端/HSTS/HTTPSリダイレクトの担い手）は後続ADDRの判断対象。旧ADRなし | ACTIVEかつ実装引渡しGate成立後に参照 | Architecture Decision |
| Detailed Design | ENT-001〜ENT-015（docs/architecture/db-logical-design.md 版1.1）、FILE-001（docs/architecture/files/FILE-001.md 版1.1） | REVIEW（Architecture FINAL manifestで固定） | Implementation Detail |
| Project AI Steering | .github/project-context/project-ai-steering.md（版1.5）、inputs/minicommerce/provided-project-constraints.md、docs/requirements/test-execution-scope.json（scope_id FUNCTIONAL_STATIC_20261215） | DRAFT（受領済み前提・制約） | PJ-specific confirmed Preconditions / Constraints |

## 3. Task Decomposition Rules

Taskは以下の条件を満たす単位へ分解する。

- 1 Taskの目的と完了条件を明確に説明できる。
- Related Requirement / ADR / Design Referenceが特定できる。
- 依存Taskを明示できる。
- 実装後にBuild / Test / Validator等で完了を確認できる。
- 複数の独立した変更目的を不必要に1 Taskへまとめない。
- Requirementに存在しない機能追加をTask化しない。
- 新たなArchitecture Decisionが必要なTaskは実装開始前に解決する。
- 本書では、画面とWeb APIが同一の業務ルールに従う（CMN-34、FCN-09）ため、業務ルールとWeb APIを機能群ごとのTaskにまとめ、画面はそれらを呼び出すTaskとして分ける。業務ルールを画面側へ重複実装しない（Steering 5章）。
- 試験の実施範囲はdocs/requirements/test-execution-scope.jsonに従う。性能・負荷・耐久・運用系の実測のためだけの計測ハーネスや大規模データ作成をTaskの完了条件にしない（docs/ai-sdlc/experiment-execution-scope.md）。
- ログ（NFR-OM-11。non_functional_requirements.md 6.3のLOG-01〜LOG-07）は、出力部品と全要求に共通の出力をTASK-003に置き、出力契機を持つTaskが完了条件で出力を確認する。LOG-01〜LOG-03：TASK-003の共通処理（ADDR-010：画面・APIの全要求に共通のミドルウェア）で全機能（画面・Web API）に適用し、各機能Taskは処理名と結果を与える。画面・Web APIの要求を処理する機能TaskはTASK-003を依存先（祖先）に持ち、完了条件でLOG-01の出力を確認する。LOG-04（監査ログ）：TASK-003・TASK-005・TASK-016。LOG-05（ジョブ実行ログ）：TASK-016。LOG-06（外部連携ログ）：TASK-011・TASK-012。LOG-07（注文状態履歴）：TASK-010・TASK-012・TASK-013・TASK-015。出力先・出力の実現方式は後続ADDR（CK-10）に従う。ログの保管期間（NFR-OM-02、NFR-OM-03）はENV-02の運用時に測定する。
- 共有する表現・部品は、それを最初に返す・使うTaskが担当し、後続Taskは依存を宣言して再利用する（例：購入者向け注文詳細表現はTASK-010が担当し、TASK-012・TASK-013が再利用する）。完了条件で他Taskの成果を使う場合は、そのTaskを依存先に宣言する。
- 受領済みプロジェクト指定で値が確定しているもの（エラー応答形式、HTTPステータス対応、エラーコードVALIDATION_ERROR・AUTHENTICATION_REQUIRED・INVALID_CREDENTIALS・PAYMENT_DECLINED・PAYMENT_SERVICE_ERROR、コード値buyer・admin・created・declined・error・login_failure・initial_data_load等）は固定の制約として用いる。後続ADDR（CK-08、CK-09）の判断範囲は未記載の値・詳細に限る。
- 本番環境（ENV-02）で用いるWeb/APサーバー（NFR-EN-08。Django付属の開発用サーバーを使わない）は、コンテナイメージ内部の起動構成で決まり、未決の本番基盤（NOQ-01）に依存しない。本番基盤の構築（対象外）とは区別し、起動構成をTASK-001、環境別設定一覧・READMEでの静的確認手段をTASK-021に割り当てる。NFR-EN-08はdocs/requirements/test-execution-scope.jsonでSTATIC_QUALITY（実施対象）であり、構成・設定レビューの対象から除外しない。製品・ENV-01とENV-02の起動方式の切替・静的ファイル配信・本番のHTTPS終端/HSTS/HTTPSリダイレクトの担い手は後続ADDR（CK-16）に従う。

## 4. Task Summary

| Task ID | Title | Type | Related Requirement | Related ADR | Target Area | Depends On | Priority | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TASK-001 | 実行環境・Djangoプロジェクト基盤 | CONFIG | NFR-EN-01、NFR-EN-02、NFR-EN-03、NFR-EN-04、NFR-EN-05、NFR-EN-08、NFR-EN-09、NFR-EN-11、NFR-OM-05、NFR-OM-17、NFR-SC-02、NFR-SC-07、NFR-SC-10、NFR-SC-15 | None（CK-07、CK-13、CK-15、CK-16を参照） | compose.yaml、app/、.env.example | None | HIGH | TODO |
| TASK-002 | Web API共通基盤（エラー形式・判定順序・ページング・日時/金額・現在日時の取得点） | IMPLEMENT | NFR-SC-04、NFR-SC-10、NFR-SC-21、NFR-PF-08、NFR-EN-04、FR-011、FR-032、FR-040、FR-041 | None（CK-06、CK-08を参照） | app/配下の共通層 | TASK-001 | HIGH | TODO |
| TASK-003 | アプリケーションログ（LOG-01〜LOG-03・LOG-06の出力部品）・要求識別子・監査ログ記録部品 | IMPLEMENT | NFR-OM-01、NFR-OM-11、NFR-OM-18、NFR-SC-06、NFR-SC-22、NFR-SC-23、FR-002、FR-003、FR-060 | None（CK-10を参照） | app/配下の共通層 | TASK-002、TASK-004 | HIGH | TODO |
| TASK-004 | 論理データモデルの実装（モデル・マイグレーション・コード値） | MIGRATION | FR-001、FR-020、FR-030、FR-031、FR-060、NFR-EN-02、NFR-SC-01、NFR-SC-23 | None（CK-03、CK-09、CK-12、CK-15を参照） | app/配下のモデル・migrations | TASK-001 | HIGH | TODO |
| TASK-005 | 認証・ログイン状態・権限判定（ログイン・ログアウト・利用者情報照会） | IMPLEMENT | FR-002、FR-003、FR-004、NFR-SC-03、NFR-SC-08、NFR-SC-09、NFR-SC-12、NFR-SC-18、NFR-SC-19、NFR-PF-16、NFR-OM-11 | None（CK-01、CK-02、CK-15を参照） | app/配下の会員・認証 | TASK-002、TASK-003、TASK-004、TASK-020 | HIGH | TODO |
| TASK-006 | 会員登録 | IMPLEMENT | FR-001、NFR-SC-01、NFR-SC-15、NFR-SC-16、NFR-OM-11 | None（CK-03、CK-08を参照） | app/配下の会員・認証 | TASK-005 | HIGH | TODO |
| TASK-007 | 商品カタログ（商品分類一覧・商品一覧検索・商品詳細） | IMPLEMENT | FR-010、FR-011、FR-012、NFR-PF-08、NFR-LG-02、NFR-SC-04、NFR-SC-24、NFR-OM-11 | None（CK-08、CK-10を参照） | app/配下の商品カタログ | TASK-002、TASK-003、TASK-004 | HIGH | TODO |
| TASK-008 | 注文金額計算・クーポン判定の業務ルール | IMPLEMENT | FR-026、FR-024、FR-030、NFR-LG-02 | None（CK-06、CK-07を参照） | app/配下の業務ルール層 | TASK-002、TASK-004 | HIGH | TODO |
| TASK-009 | カート（照会・明細追加・数量変更・削除・クーポン適用・解除） | IMPLEMENT | FR-020、FR-021、FR-022、FR-023、FR-024、FR-025、FR-026、NFR-US-10、NFR-OM-11 | None（CK-03、CK-08を参照） | app/配下のカート | TASK-005、TASK-007、TASK-008 | HIGH | TODO |
| TASK-010 | 注文確定（在庫一括引当・注文作成・購入者向け注文詳細表現） | IMPLEMENT | FR-030、FR-026、FR-033、NFR-PF-07、NFR-US-10、NFR-SC-03、NFR-OM-06、NFR-OM-11 | None（CK-03、CK-06、CK-08、CK-12を参照） | app/配下の注文 | TASK-008、TASK-009、TASK-020 | HIGH | TODO |
| TASK-011 | 決済サービス（模擬）と応答判定・外部連携ログ | IMPLEMENT | FR-031、NFR-EN-05、NFR-OM-06、NFR-OM-01、NFR-OM-11、NFR-PF-17、NFR-SC-24 | None（CK-04、CK-05、CK-10を参照） | app/配下の決済（模擬） | TASK-002、TASK-003、TASK-004、TASK-020 | HIGH | TODO |
| TASK-012 | 支払（模擬決済） | IMPLEMENT | FR-031、NFR-US-10、NFR-OM-01、NFR-OM-11、NFR-OM-18、NFR-SC-24 | None（CK-03、CK-04、CK-05、CK-10を参照） | app/配下の注文・支払 | TASK-010、TASK-011 | HIGH | TODO |
| TASK-013 | 購入者の注文履歴・注文詳細・注文キャンセル | IMPLEMENT | FR-032、FR-033、FR-034、NFR-SC-03、NFR-SC-24、NFR-OM-11 | None（CK-03、CK-08を参照） | app/配下の注文 | TASK-010 | HIGH | TODO |
| TASK-014 | 在庫単位一覧照会（管理者） | IMPLEMENT | FR-040、NFR-PF-08、NFR-OM-11 | None（CK-08を参照） | app/配下の管理 | TASK-005 | HIGH | TODO |
| TASK-015 | 管理者の注文一覧検索・注文詳細・出荷登録・配達完了登録・注文キャンセル | IMPLEMENT | FR-041、FR-042、FR-043、FR-044、FR-045、NFR-SC-03、NFR-SC-04、NFR-SC-24、NFR-OM-11 | None（CK-03、CK-08を参照） | app/配下の管理 | TASK-013 | HIGH | TODO |
| TASK-016 | 初期データ一括投入コマンドと検証用定義ファイル | IMPLEMENT | FR-060、NFR-OM-04、NFR-OM-11、NFR-OM-13、NFR-SC-01、NFR-SC-06、NFR-SC-15、NFR-SC-16、NFR-SC-25、NFR-EN-04 | None（CK-09、CK-11、CK-13を参照） | app/配下の管理コマンド、app/seed/ | TASK-003、TASK-004、TASK-005 | HIGH | TODO |
| TASK-017 | 画面共通基盤（共通レイアウト・検証用途表示・CSRF・エスケープ・ログイン誘導・エラー画面・二重送信防止） | IMPLEMENT | NFR-SC-05、NFR-SC-09、NFR-SC-10、NFR-SC-21、NFR-US-01、NFR-US-04、NFR-US-10、NFR-EN-05、FR-002 | None（CK-02、CK-14を参照） | app/配下のテンプレート・静的ファイル | TASK-005 | HIGH | TODO |
| TASK-018 | 購入者・来訪者向け画面 | IMPLEMENT | FR-001、FR-002、FR-003、FR-010、FR-011、FR-012、FR-020、FR-021、FR-022、FR-023、FR-024、FR-025、FR-030、FR-031、FR-032、FR-033、FR-034 | None（CK-14を参照） | app/配下の画面 | TASK-006、TASK-007、TASK-009、TASK-010、TASK-012、TASK-013、TASK-017 | HIGH | TODO |
| TASK-019 | 管理者向け画面 | IMPLEMENT | FR-040、FR-041、FR-042、FR-043、FR-044、FR-045 | None（CK-14を参照） | app/配下の画面 | TASK-014、TASK-015、TASK-017 | HIGH | TODO |
| TASK-020 | 試験支援（試験用状態の共通の仕組み・現在日時の設定・pytest基盤） | TEST_SUPPORT | NFR-OM-06、NFR-OM-17、NFR-SC-25、FR-024、FR-030、FR-031 | None（CK-05、CK-06を参照） | app/配下の試験用設定・tests | TASK-002、TASK-004 | MEDIUM | TODO |
| TASK-021 | README・環境別設定一覧・静的品質/セキュリティ確認の整備 | CONFIG | NFR-OM-05、NFR-OM-17、NFR-OM-19、NFR-EN-08、NFR-EN-11、NFR-SC-07、NFR-SC-11、NFR-SC-02、NFR-SC-16、NFR-SC-21、NFR-SC-25 | None（CK-13、CK-16を参照） | README.md、.env.example、依存定義 | TASK-016、TASK-018、TASK-019、TASK-020 | MEDIUM | TODO |

## 5. Execution Order / Dependency

| Wave | Task IDs | Start Condition |
| ---: | --- | --- |
| 1 | TASK-001 | 実装引渡しGate成立（ADDR完了後）。Source Baselineと後続ADDRを読了 |
| 2 | TASK-002、TASK-004 | TASK-001 DONE |
| 3 | TASK-003、TASK-008、TASK-020 | 依存するTASK-002・TASK-004 DONE |
| 4 | TASK-005、TASK-007、TASK-011 | TASK-003 DONE（TASK-005・TASK-011はTASK-020も） |
| 5 | TASK-006、TASK-009、TASK-014、TASK-016、TASK-017 | TASK-005 DONE（TASK-009はTASK-007・TASK-008も、TASK-016はTASK-003・TASK-004も） |
| 6 | TASK-010 | TASK-008・TASK-009・TASK-020 DONE |
| 7 | TASK-012、TASK-013 | TASK-010 DONE（TASK-012はTASK-011も） |
| 8 | TASK-015、TASK-018 | TASK-013 DONE（TASK-018はTASK-006・TASK-007・TASK-009・TASK-010・TASK-012・TASK-017も） |
| 9 | TASK-019 | TASK-014・TASK-015・TASK-017 DONE |
| 10 | TASK-021 | TASK-016・TASK-018・TASK-019・TASK-020 DONE |

## 6. Task Details

### TASK-001 `実行環境・Djangoプロジェクト基盤`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | CONFIG |
| Priority | HIGH |
| Status | TODO |
| Target Area | compose.yaml、app/（Djangoプロジェクト・設定・依存定義）、.env.example |
| Depends On | None |
| Blocks | TASK-002、TASK-004 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | NFR-EN-01、NFR-EN-02、NFR-EN-03、NFR-EN-04、NFR-EN-05、NFR-EN-08、NFR-EN-09、NFR-EN-11、NFR-OM-05、NFR-OM-17、NFR-SC-02、NFR-SC-07、NFR-SC-10、NFR-SC-15 | Python 3.12・Django 5.2 LTS・DRF 3.15以上・PostgreSQL 16・Docker Compose（app・db）・JST・UTF-8・外部接続なし・ruff・1回の起動操作・環境別設定・秘密情報の非格納・内部情報（ライブラリ名等）の非表示・画面/APIに管理者の作成・利用者区分の変更の手段を設けないこと・本番環境で本番運用向けのWeb/APサーバーを用いDjango付属の開発用サーバーを使わないこと（NFR-EN-08、VUL-08）・本番の通信をHTTPSのみとすること（NFR-SC-02） |
| Use Case / AC | UC-001〜UC-013（全UCの実行前提） | 全機能の実行基盤 |
| ADR | None（後続ADDRのCK-07 モジュール構成、CK-13 環境別設定・DBポート公開範囲、CK-15 利用者と認証基盤の対応、CK-16 本番Web/APサーバー・起動方式の切替・静的ファイル配信・本番のHTTPS終端/HSTS/HTTPSリダイレクトの担い手を実装時に参照。CK-07・CK-13・CK-15はADDR-007・ADDR-013・ADDR-015で判断済み） | 内部モジュール分割・環境別設定・本番の起動方式は後続ADDRの判断に従う |
| Detailed Design | inputs/minicommerce/provided-project-constraints.md 2.3.1・2.3.2・2.4、.github/project-context/project-ai-steering.md 3〜6章 | 受領済みのサービス名・ポート・コマンド・配置 |

#### Objective

docker compose up -d の1回でapp（Django）とdb（PostgreSQL 16）が起動し、受領済みのMigrate・Seed・Lintコマンドを実行できる空のDjangoプロジェクト基盤を用意する。

#### Scope

##### In Scope

- compose.yaml（サービスapp・db、appは http://localhost:8000、dbは5432、appの作業ディレクトリはリポジトリのapp/に対応）とappのコンテナ定義
- app/配下の単一Djangoプロジェクト（manage.py、設定、依存定義：Django 5.2 LTS、Django REST Framework 3.15以上、PostgreSQLドライバ、pytest、pytest-django、ruff）
- 環境変数による設定（秘密鍵・DB接続情報・デバッグ有無等）と実値を含まない .env.example
- タイムゾーンAsia/Tokyo、文字コードUTF-8、日本語のみの設定
- ruffの設定（PEP 8準拠、指摘0件を確認できる状態）
- appのコンテナ定義の起動構成：本番環境（ENV-02）ではDjango付属の開発用サーバー（manage.py runserver）ではなく本番運用向けのWeb/APサーバーで起動し、ENV-01の起動方式と区別できること（NFR-EN-08）。製品・切替方法・静的ファイル配信・本番のHTTPS終端/HSTS/HTTPSリダイレクトの担い手は後続ADDR（CK-16）に従う

##### Out of Scope

- 業務機能・モデルの実装（TASK-002以降）
- 本番基盤固有の構成（NFR-EN-03、OQ-PJ-001。クラウド・オンプレミスの基盤、TLS証明書の調達（NOQ-04）等）。ただし、コンテナイメージ内部で決まる本番用Web/APサーバーの起動構成（NFR-EN-08）は本基盤に依存しないため本Taskの対象とする
- 環境別設定一覧の文書化（TASK-021）

#### Expected Change

- 追加：compose.yaml、app/のDjangoプロジェクト一式、.env.example、依存定義ファイル、ruff設定、ENV-01・ENV-02の起動構成（CK-16の判断に従う）
- 変更：なし（新規開発）

#### Constraints

- 起動・動作時に外部インターネット・外部CDNへ接続しない。依存の取得はdocker compose build時のみ（NFR-EN-05）
- .envをリポジトリに含めない。秘密情報の値をソース・設定・記入例に含めない（NFR-SC-07）
- サービス名app・db、ポート8000・5432、受領済みコマンドを変更しない（受領指定2.4）。DBポートの公開範囲は後続ADDR（CK-13）に従う
- モジュール分割・依存方向は後続ADDR（CK-07）に従い、本Taskで独自に確定しない
- Django標準の管理サイト等、画面・APIから利用者の作成・利用者区分の変更ができる手段を公開しない（NFR-SC-15）。DRFのブラウザ表示API等、ライブラリ名を画面に表示する機能を本番で提供しない（NFR-SC-10、VUL-08）。無効化の具体的な方式・環境別の扱いは後続ADDR（CK-07、CK-13、CK-15）に従う
- 本番環境（ENV-02）の起動にDjango付属の開発用サーバーを使わない（NFR-EN-08、VUL-08）。本番用Web/APサーバーとその依存はdocker compose build時にのみ取得し、起動・動作時に外部ネットワークへ接続しない（NFR-EN-05）。製品・起動方式の切替・静的ファイル配信の方式を本Taskで独自に確定せず、後続ADDR（CK-16）に従う

#### Completion Criteria / Definition of Done

- [ ] docker compose build と docker compose up -d が成功し、app・dbの両方が起動する
- [ ] docker compose exec app python manage.py migrate が成功する
- [ ] docker compose exec app ruff check . が指摘0件
- [ ] .env.example に秘密情報の実値がない
- [ ] 外部ネットワーク遮断状態で起動できる構成である
- [ ] 画面・APIから利用者の作成・利用者区分の変更を行える公開手段がない（NFR-SC-15）
- [ ] 本番環境（ENV-02）の起動構成が、CK-16の判断に従う本番運用向けのWeb/APサーバーであり、Django付属の開発用サーバーを使わないことをコンテナ定義・起動コマンドの構成・設定レビューで確認できる（NFR-EN-08）
- [ ] 不要なScope Expansionがない

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS（指摘0件） |
| Unit Test | Unit Test工程で計画（python .github/run_scoped_tests.py --repo-root . --kind unit --spec reports/unit-test/scoped-command-spec.json） | planned |
| Other | docker compose up -d、docker compose exec app python manage.py check、docker compose exec app python manage.py migrate。構成・設定レビュー（app/のコンテナ定義・compose.yamlでENV-02の起動に開発用サーバーを使わないこと。NFR-EN-08はSTATIC_QUALITYの実施対象） | PASS |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None（開始は実装引渡しGate成立後） |
| Required Route | NONE |

#### Notes

- 実装開始前に python .github/skills/architecture/scripts/validate_design.py --check-gate で実装引渡しGateを確認する。

### TASK-002 `Web API共通基盤（エラー形式・判定順序・ページング・日時/金額・現在日時の取得点）`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の共通層（配置はCK-07） |
| Depends On | TASK-001 |
| Blocks | TASK-003、TASK-005、TASK-007、TASK-008、TASK-011、TASK-020 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | NFR-SC-04、NFR-SC-10、NFR-SC-21、NFR-PF-08、NFR-EN-04、FR-011、FR-032、FR-040、FR-041 | 全入力のサーバー側検証、内部情報の非表示、脆弱性対策方針（VUL-04 インジェクション、VUL-06 参照用の要求で更新しない、VUL-13 エラー情報の露出）、一覧件数上限、JST、ページング対象機能 |
| Use Case / AC | UC-003、UC-008、UC-010、UC-011（ページング・入力エラー・判定順序のAC） | 共通の判定順序とエラー通知 |
| ADR | None（後続ADDRのCK-06 現在日時の設定手段、CK-08 API物理設計（エンドポイント・未記載のエラーコード・context）を参照） | 未記載のエラーコード名・contextの具体化は後続ADDRの判断に従う（受領済みのエラーコードは固定） |
| Detailed Design | inputs/minicommerce/provided-project-constraints.md 2.1・2.2.1、functional_requirements.md 7章（CMN-13〜CMN-18、CMN-29〜CMN-35）・10章（ERR-01〜ERR-08） | エラー応答形式、HTTPステータス対応、判定順序、ページング形式、日時・金額の扱い |

#### Objective

全Web APIが共通に使うエラー応答形式・判定順序・入力値の正規化・ページング・日時（JST・秒単位）・金額（整数円・切り捨て）と、業務ルールが参照する単一の現在日時取得点を提供する。

#### Scope

##### In Scope

- エラー応答の共通形式（error.code、message、details、context）とHTTPステータス対応（400・401・403・404・409・500・502）
- 判定順序（認証→権限→入力→対象の存在・所有→状態→業務ルール）を各機能が守れる共通部品
- 入力文字列の前後空白除去（パスワード除く）、入力エラーの全項目列挙
- ページング（page、page_size、total_count、total_pages、範囲外は空配列）
- 日時のISO 8601（+09:00）表現、秒未満切り捨て、現在日時の取得点（試験用の設定はTASK-020）
- 未処理例外を内部情報なしのシステムエラーへ変換する処理

##### Out of Scope

- 個別機能のエンドポイント（各機能Task）
- 認証・権限判定の実体（TASK-005）
- ログ出力（TASK-003）

#### Expected Change

- 追加：共通のエラー表現・例外変換・ページング・日時/金額ユーティリティ・現在日時取得点

#### Constraints

- スタックトレース・SQL・ファイルパス・ライブラリ名を応答に含めない（NFR-SC-10）
- 受領済み指定2.1・2.2.1で確定しているエラー応答形式・HTTPステータス対応・エラーコード（VALIDATION_ERROR、AUTHENTICATION_REQUIRED、INVALID_CREDENTIALS、PAYMENT_DECLINED、PAYMENT_SERVICE_ERROR）は固定の制約として用い、変更しない。未記載のエラーコード名・contextの具体値だけを後続ADDR（CK-08）の決定に従い、Taskで新規に確定しない
- 更新を伴うAPIは参照用の要求（GET）では実行できない（VUL-06）。外部入力をSQL文字列へ連結しない（VUL-04、NFR-SC-04）
- 現在日時は業務ルールが直接OSの時刻を参照せず共通の取得点を通す（NFR-OM-06の(1)を成立させるため。設定手段はCK-06）

#### Completion Criteria / Definition of Done

- [ ] 共通エラー形式・ステータス対応・ページングが受領指定2.1と一致する
- [ ] 入力エラーで不備のある全項目がdetailsに列挙される
- [ ] 内部情報を含まないシステムエラー応答になる
- [ ] Build / Static CheckがPASSする
- [ ] 単体試験で境界（page=0、整数でない、総ページ超過）を確認できる状態である

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | docker compose exec app python manage.py check | PASS |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 複数エラー時の判定順序は各FRの処理手順が正本（CMN-14）。共通部品は順序を強制する手段であり、機能ごとの手順を置き換えない。

### TASK-003 `アプリケーションログ（LOG-01〜LOG-03・LOG-06の出力部品）・要求識別子・監査ログ記録部品`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の共通層（ログ・監査） |
| Depends On | TASK-002、TASK-004 |
| Blocks | TASK-005、TASK-007、TASK-011、TASK-016 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | NFR-OM-01、NFR-OM-11、NFR-OM-18、NFR-SC-06、NFR-SC-22、NFR-SC-23、FR-002、FR-003、FR-060 | LOG-01〜LOG-07の出力・記録（NFR-OM-11、6.3）、JSON Linesの機械解析できる形式と要求ごとログの必須項目（NFR-OM-01）、要求識別子によるLOG-01〜LOG-03・LOG-06の追跡（NFR-OM-18）、禁止項目の非出力、監査ログ（LOG-04）の記録対象と追記のみ |
| Use Case / AC | UC-002、UC-007、UC-013 | ログイン・ログアウト・支払（送信時・受信時の外部連携ログ、連携エラー）・初期データ一括投入の記録 |
| ADR | None（後続ADDRのCK-10 ログ・監査ログの出力方式とX-Request-IDの受信値検証を参照） | 出力先・出力の実現方式は後続ADDRの判断に従う |
| Detailed Design | ENT-015（docs/architecture/db-logical-design.md 7.15、LDC-ENT-015-001〜LDC-ENT-015-004）、DR-015、provided-project-constraints.md 2.1（Request Correlation）・2.2.2、non_functional_requirements.md 6.3（LOG-01〜LOG-07） | 監査ログの属性・規則、ログ種別ごとの出力内容・出力契機、必須項目・禁止項目 |

#### Objective

アプリケーションログ（LOG-01 処理ログ、LOG-02 エラーログ、LOG-03 アクセスログ）を全要求に共通の処理としてJSON Linesで出力し、外部連携ログ（LOG-06）の出力部品を提供し、X-Request-IDを応答とログに付与する。監査ログ（LOG-04、ENT-015）を規則どおりに1件追記する共通部品を提供する。

#### Scope

##### In Scope

- LOG-03（アクセスログ）：画面・APIへの要求ごとに応答の送信時に1件（timestamp、level、request_id、method、path（検索条件を含めない）、status、user_id（ログイン時）、duration_ms）
- LOG-01（処理ログ）：処理の開始時・終了時、業務エラー・入力エラー・認証エラー・権限エラー・対象なしエラーの応答時に、日時・重要度・要求識別子・利用者（ログイン時）・処理名と結果（業務エラー時はエラーの種類）を出力する共通処理。全機能（画面・Web API）に適用し、処理名と結果は各機能Taskが与える
- LOG-02（エラーログ）：システムエラー・外部連携エラーの発生時、データベースへの接続断の発生時に、日時・要求識別子・利用者（ログイン時）・エラーの種類・例外の種類と発生箇所を出力（例外の内容に含まれる項目値・データベースの操作に渡した値は出力しない）
- LOG-06（外部連携ログ）の出力部品：日時、要求識別子、注文番号、決済金額、通貨、結果（承認／否認／連携エラー）、取引参照番号（承認時）、所要時間。出力契機（送信時・応答受信時）の実装はTASK-011・TASK-012
- X-Request-IDの引継ぎ・生成・応答ヘッダー付与と、LOG-01〜LOG-03・LOG-06への同じ要求識別子の出力（NFR-OM-18）
- 監査ログ（LOG-04）の追記部品（イベント種別・結果・対象の利用者・詳細の組合せ規則：DQ-37）

##### Out of Scope

- ログイン・ログアウト・初期データ一括投入の業務処理（TASK-005、TASK-016）。ジョブ実行ログ（LOG-05）の出力内容（TASK-016）。注文状態履歴（LOG-07。業務データとしてTASK-010・TASK-012・TASK-013・TASK-015が記録）
- ログの保管・監視基盤（本番運用。NFR-OM-02、NFR-OM-03の保管期間とNFR-OM-09の監視は運用時に測定で、今回の試験実施範囲の実測対象外）

#### Expected Change

- 追加：アクセスログ・処理ログ・エラーログの共通出力、外部連携ログの出力部品、要求識別子の処理、監査ログ追記部品

#### Constraints

- パスワード・認証トークン・メールアドレス・氏名・住所・電話番号を出力しない。Authorizationヘッダーと要求本文をそのまま出力しない（NFR-SC-06、受領指定2.2.2）
- 監査ログは追記のみで、変更する手段を作らない（NFR-SC-23）
- 受信したX-Request-IDの値検証の要否・方式、ログの出力先・出力の実現方式は後続ADDR（CK-10）に従う

#### Completion Criteria / Definition of Done

- [ ] 全要求のLOG-03が1行1イベントのJSONで必須項目を持つ（NFR-OM-01）
- [ ] LOG-01が処理の開始・終了時と各種エラー応答時に、LOG-02がシステムエラー・外部連携エラー・データベース接続断の発生時に、6.3の項目で出力される（NFR-OM-11）
- [ ] LOG-06の出力部品が6.3の項目を出力できる
- [ ] X-Request-IDの受信時は引継ぎ、未受信時は生成され、応答とLOG-01〜LOG-03・LOG-06で一致する（NFR-OM-18）
- [ ] 禁止項目がログに出力されない
- [ ] 監査ログ部品がDQ-37の組合せ以外を登録しない
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験でログ全行の機械解析と禁止項目検索（NFR-OM-01、NFR-OM-11の出力内容の運用テスト、NFR-SC-06のセキュリティテスト）。保管期間は運用時に測定（ENV-02） | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 監査ログはアプリケーションログとは別にDBへ記録する（受領指定2.2.2）。

### TASK-004 `論理データモデルの実装（モデル・マイグレーション・コード値）`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | MIGRATION |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下のモデル・migrations（配置はCK-07） |
| Depends On | TASK-001 |
| Blocks | TASK-003、TASK-005、TASK-007、TASK-008、TASK-011、TASK-016、TASK-020 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-001、FR-020、FR-030、FR-031、FR-060、NFR-EN-02、NFR-SC-01、NFR-SC-23 | 全データの保持、パスワードの一方向変換、追記専用データ |
| Use Case / AC | UC-001〜UC-013 | 全UCのデータ前提 |
| ADR | None（後続ADDRのCK-03 排他・条件付き一意、CK-09 コード値の外部表現、CK-12 識別子・注文番号の採番、CK-15 利用者と認証基盤の対応を参照） | 物理表現の方式は後続ADDRの判断に従う |
| Detailed Design | ENT-001〜ENT-015（docs/architecture/db-logical-design.md 5〜11章・17章 PHY-HO-001〜PHY-HO-015）、DR-001〜DR-015 | Entity・属性・識別子・関連・制約・コード値・物理設計への引継ぎ |

#### Objective

論理DB設計のENT-001〜ENT-015を、識別子・一意性・必須性・値域・関連・削除時の扱いを保ったDjangoモデルとマイグレーションとして実装する。

#### Scope

##### In Scope

- ENT-001〜ENT-015のモデル定義とマイグレーション（属性・識別子・関連・多重度）
- DB制約で表現できる論理制約（一意、値域、在庫数量0以上、条件付き一意等。表現方式はCK-03）
- コード値（CODE-001〜CODE-010。未確定値はCK-09の決定値）
- 監査ログの対象の利用者を参照先の存在を強制しない値として保持（LDC-REL-006、PHY-HO-009）

##### Out of Scope

- ログイン状態の保持データ（論理DB設計の対象外。CK-01・CK-02の決定でDB保持となる場合はArchitectureへ差し戻し、論理DB設計を更新してから実装する）
- 業務処理（各機能Task）

#### Expected Change

- 追加：各モデル、初期マイグレーション、コード値定義

#### Constraints

- 論理DB設計の識別子・制約を変更しない。変更が必要な場合はArchitectureへの差戻し経路で論理DB設計を更新する
- パスワードは平文・復号可能な形式で保持しない（NFR-SC-01）
- 注文明細・注文のクーポン複写値は注文確定時点の値を保持し、マスタへの参照で置き換えない（LDM-DEC-003）
- 導出値（カート金額・税込価格・最低価格・在庫有無）を保持しない（LDM-DEC-002）

#### Completion Criteria / Definition of Done

- [ ] ENT-001〜ENT-015がすべてモデル化され、migrateが成功する
- [ ] 一意性・値域・必須性の制約が論理DB設計と一致する
- [ ] 監査ログ・注文状態履歴・決済記録を変更する手段を持たない
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（制約違反の登録が拒否されること） | planned |
| Other | docker compose exec app python manage.py makemigrations --check、docker compose exec app python manage.py migrate | PASS（未生成のマイグレーションなし） |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- コード注釈にはENT-xxxを記載し、トレーサビリティの正本IDを維持する。

### TASK-005 `認証・ログイン状態・権限判定（ログイン・ログアウト・利用者情報照会）`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の会員・認証 |
| Depends On | TASK-002、TASK-003、TASK-004、TASK-020 |
| Blocks | TASK-006、TASK-009、TASK-014、TASK-016、TASK-017 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-002、FR-003、FR-004、NFR-SC-03、NFR-SC-08、NFR-SC-09、NFR-SC-12、NFR-SC-18、NFR-SC-19、NFR-PF-16、NFR-OM-11 | ログイン・ログアウト・本人情報照会、メールアドレス＋パスワードによる認証と失敗理由を区別しない応答（NFR-SC-12、VUL-02）、全API・全画面のサーバー側権限判定（VUL-01）、24時間・128ビット以上・多重ログイン・無操作30分・固定化防止、処理能力を増強してもログイン状態が失われないこと（NFR-PF-16。保持方式の判断基準としてCK-01・CK-02へ渡す）、監査ログ（LOG-04） |
| Use Case / AC | UC-002（AC-UC-002-001〜AC-UC-002-021） | ログイン・ログアウトの正常・認証失敗・期限切れ |
| ADR | None（後続ADDRのCK-01 APIのログイン状態の生成・保持・失効、CK-02 画面セッションとログイン後の戻り先、CK-15 利用者と認証基盤の対応を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | ENT-001、ENT-015（docs/architecture/db-logical-design.md 7.1・7.15）、DR-001、DR-015、provided-project-constraints.md 2.1（Authentication Header）・2.3.1 | 利用者・監査ログ、Bearer形式・認証不要API |

#### Objective

メールアドレス＋パスワードによるログイン、APIのBearerトークンと画面のログインセッションによるログイン状態、ログアウト、本人情報照会、利用者区分と所有者による権限判定を全API・全画面で共通に提供する。

#### Scope

##### In Scope

- ログイン（正規化メールアドレスでの照合、失敗時は区別しない通知と監査ログ（ログイン失敗）、成功時の監査ログ）
- APIのログイン状態（有効期間24時間、推測困難、ログアウトで当該状態のみ無効、多重ログイン可）と画面のログイン状態（無操作30分、HttpOnly、本番Secure）
- ログアウト（監査ログ）、ログイン利用者情報照会（FR-004）
- 認証要否の判定（認証不要はFR-001・FR-002・FR-010・FR-011・FR-012）、利用者区分による権限エラー、購入者の所有判定部品（他人の注文は対象なし）

##### Out of Scope

- 会員登録（TASK-006）
- 画面テンプレート（TASK-017、TASK-018）
- アカウントロック・試行回数制限（OOS-11）

#### Expected Change

- 追加：認証・ログイン状態・権限判定の部品、ログイン・ログアウト・本人情報照会のAPI

#### Constraints

- パスワード・ログイン状態を示す情報をログ・監査ログ・応答本文（発行時を除く）に出力しない（NFR-SC-06、CMN-25）
- 判定は画面の表示制御によらずサーバー側で行う（NFR-SC-03）
- Bearer以外の手段でAPIを認証するか（Cookie認証の不受理）とログイン後の戻り先の制限は後続ADDR（CK-01、CK-02）に従う
- 受領済みのエラーコード（ログイン失敗のINVALID_CREDENTIALS、認証要のAPIでのAUTHENTICATION_REQUIRED（401））と監査ログのイベント種別login_failureは固定の制約として用いる（受領指定2.1・2.2.1）
- 初期化指定で削除された利用者のログイン状態は無効になる（FR-060 6.26.9）

#### Completion Criteria / Definition of Done

- [ ] UC-002のAC（ログイン成功・失敗・ログアウト・期限切れ・多重ログイン）を満たせる状態である
- [ ] 有効期限日時ちょうど以降の要求が認証エラーになる（現在日時の設定はTASK-020の仕組みを使用）
- [ ] 監査ログがログイン成功・失敗・ログアウトごとに1件記録される
- [ ] ログイン・ログアウト・本人情報照会のLOG-01（処理の開始・終了、認証エラー・権限エラー時）がTASK-003の共通処理で出力され、パスワード・ログイン状態を示す情報を含まない
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験（Integration Test工程）でUC-002のACとNFR-SC-03・NFR-SC-08のセキュリティテスト | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 受領指定の「認証トークン」は用語集TERM-056（ログイン状態のAPI表現）として扱う（RES-REQ-007）。

### TASK-006 `会員登録`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の会員・認証 |
| Depends On | TASK-005 |
| Blocks | TASK-018 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-001、NFR-SC-01、NFR-SC-15、NFR-SC-16、NFR-OM-11 | 会員登録、パスワードの一方向変換、要求に利用者区分を指定する項目を含めても購入者として登録すること（NFR-SC-15）、パスワードの文字数・文字種、処理ログLOG-01（TASK-003の共通処理に処理名・結果を与える） |
| Use Case / AC | UC-001（AC-UC-001-001〜AC-UC-001-019） | 登録成功・入力エラー・メールアドレス登録済み・同時登録 |
| ADR | None（後続ADDRのCK-03 同一メールアドレスの同時登録の扱い、CK-08 API物理設計を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | ENT-001（docs/architecture/db-logical-design.md 7.1、LDC-ENT-001-001〜LDC-ENT-001-003）、DR-001 | 正規化・一意性・パスワード条件・利用者区分 |

#### Objective

来訪者（ログイン中の購入者・管理者を含む）がメールアドレス・パスワード・氏名で購入者を登録できるWeb APIと業務処理を提供する（成功時201）。

#### Scope

##### In Scope

- 入力の正規化（前後空白除去、メールアドレスの英小文字化。パスワードは除去しない）と全項目の入力エラー列挙
- 正規化後メールアドレスの一意判定（同時登録は1件のみ成立し、後着はメールアドレス登録済みの業務エラー）
- 利用者区分を購入者として登録、成功時の登録した利用者の応答（パスワードを含めない）

##### Out of Scope

- 会員情報の変更・退会・パスワード再設定（OOS-09）
- 登録画面（TASK-018）

#### Expected Change

- 追加：会員登録の業務処理とAPI

#### Constraints

- 管理者を会員登録で作成しない（CMN-08）。要求に利用者区分を指定する項目が含まれても購入者として登録する（NFR-SC-15）
- 監査ログに記録しない（CMN-24）。ログにメールアドレス・氏名・パスワードを出力しない

#### Completion Criteria / Definition of Done

- [ ] UC-001のACを満たせる状態である
- [ ] 同じパスワードの2名の保存値が異なり平文と一致しない（NFR-SC-01）
- [ ] 会員登録の要求で、LOG-01が処理の開始・終了時と入力エラー・業務エラーの応答時にTASK-003の共通処理（ADDR-010）で処理名・結果を付けて出力され、メールアドレス・氏名・パスワードを含まない（NFR-OM-11、NFR-SC-06）
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験でUC-001のAC | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 会員登録の完了表示はSCR-004（ログイン）で行う（MSG-02。TASK-018）。

### TASK-007 `商品カタログ（商品分類一覧・商品一覧検索・商品詳細）`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の商品カタログ |
| Depends On | TASK-002、TASK-003、TASK-004 |
| Blocks | TASK-009、TASK-018 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-010、FR-011、FR-012、NFR-PF-08、NFR-LG-02、NFR-SC-04、NFR-SC-24、NFR-OM-11 | 分類の木構造順全件、分類・キーワード検索と並び順・ページング（20件）、商品詳細の税込価格・在庫、総額表示、検索条件の検証とインジェクション対策（VUL-04）、仕入先（社外秘）を来訪者・購入者に返さないこと、処理ログLOG-01（TASK-003の共通処理に処理名・結果を与える） |
| Use Case / AC | UC-003（AC-UC-003-001〜AC-UC-003-021） | 検索条件・並び順・非公開商品の扱い |
| ADR | None（後続ADDRのCK-08 API物理設計、CK-10 ログの出力方式を参照。CK-10はADDR-010で判断済み：LOG-01・LOG-03は画面・APIの全要求に共通のミドルウェアで出力） | エンドポイント・項目名・ログの出力方式は後続ADDRの判断に従う |
| Detailed Design | ENT-003〜ENT-006（docs/architecture/db-logical-design.md 7.3〜7.6、LDM-DEC-002、PHY-HO-012、PHY-HO-013）、DR-003〜DR-006 | 公開範囲（REF-07〜REF-10）、導出値の算出、登録順 |

#### Objective

来訪者・購入者・管理者が認証なしで商品分類一覧（全件配列）・商品一覧検索（ページング20件）・商品詳細を参照できるWeb APIと業務処理を提供する。

#### Scope

##### In Scope

- 商品分類一覧：深さ優先、同じ親は表示順→分類名→登録順
- 商品一覧検索：公開かつ在庫単位1件以上の商品、分類・キーワード（商品名・商品説明）、並び順（新着・価格の安い/高い・商品名、同値は登録順）、最低税抜価格・最低税込価格・在庫有無
- 商品詳細：在庫単位のSKU昇順、税抜価格・税込価格・在庫数量（仕入先・更新日時を除く）、非公開・存在しない商品は対象なし

##### Out of Scope

- 画面（TASK-018）、管理者の在庫単位一覧（TASK-014）

#### Expected Change

- 追加：商品カタログの照会処理とAPI

#### Constraints

- 税込価格＝税抜価格×110÷100の1円未満切り捨て（DCN-11）。導出値は保持しない
- 名称・コードの並べ替えはUnicodeコードポイント順（CMN-36）
- 来訪者・購入者に仕入先・公開状態・登録日時を提供しない（REF-05、REF-07、NFR-SC-24）
- キーワード等の検索条件をSQL文字列へ連結せず、値としてデータベースの操作に渡す（VUL-04、NFR-SC-04）

#### Completion Criteria / Definition of Done

- [ ] UC-003のACを満たせる状態である
- [ ] 1回の応答件数が上限以下（NFR-PF-08。3年後データ量での性能実測は今回の試験実施範囲で対象外）
- [ ] 商品分類一覧・商品一覧検索・商品詳細の要求で、LOG-01が処理の開始・終了時と入力エラー・対象なしエラーの応答時にTASK-003の共通処理（ADDR-010）で処理名・結果を付けて出力され、検索条件を含まない（NFR-OM-11）
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験でUC-003のAC | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 管理者にも来訪者・購入者と同じ範囲を返す（REF-08）。

### TASK-008 `注文金額計算・クーポン判定の業務ルール`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の業務ルール層（画面・APIで共有。配置はCK-07） |
| Depends On | TASK-002、TASK-004 |
| Blocks | TASK-009、TASK-010 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-026、FR-024、FR-030、NFR-LG-02 | 小計・割引額・割引後小計・送料・消費税額・合計、クーポンの適用可否と理由 |
| Use Case / AC | UC-004、UC-005、UC-006（金額内訳・クーポン適用可否のAC） | 金額計算の境界（送料5,000円、定率の切り捨て、有効期間の秒境界） |
| ADR | None（後続ADDRのCK-06 現在日時の設定手段、CK-07 業務ルールの共有境界を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | ENT-007〜ENT-010（docs/architecture/db-logical-design.md 7.7〜7.10、LDC-ENT-007-003、LDC-ENT-010-004、LDR-010、LDR-023）、DR-007〜DR-010 | 計算式DQ-21〜DQ-26、有効期間判定 |

#### Objective

カートと注文確定で同一の金額計算・クーポン判定を使えるよう、在庫単位の税抜価格と数量・クーポン・処理時刻から金額内訳と適用可否・理由を算出する業務ルールを提供する。

#### Scope

##### In Scope

- 小計、割引額（定額は小計を上限、定率は切り捨て）、割引後小計、送料（5,000円以上0・未満500）、消費税額（10%・切り捨て）、合計、合計点数
- クーポンの適用可否と理由（有効期間前、有効期間終了、最低購入金額未満、カートが空）。条件を満たさない場合は割引額0
- 明細0件の場合の全金額0

##### Out of Scope

- カート・注文の永続化（TASK-009、TASK-010）

#### Expected Change

- 追加：金額計算・クーポン判定の業務ルール部品

#### Constraints

- 金額は整数円、各計算段階で1円未満切り捨て（CMN-30、CMN-31）。明細ごとに消費税を計算しない
- 有効期間は有効開始日時 ≦ 処理時刻（秒） ≦ 有効終了日時（CMN-29）。処理時刻はTASK-002の共通の現在日時取得点から得る
- 画面側に同じ計算を重複実装しない（Steering 5章）

#### Completion Criteria / Definition of Done

- [ ] 計算式がDQ-21〜DQ-26と一致し、境界値で正しい
- [ ] 適用可否の理由がMSG-07の4種類で返る
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（境界値：4,999／5,000円、定率の端数、有効終了日時ちょうど＋0.9秒） | planned |
| Other | 結合試験でUC-004・UC-005・UC-006の金額AC | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- FR-026は単独のAPIを持たず、FR-020〜FR-025・FR-030の実行時に適用する（機能要件5.1）。

### TASK-009 `カート（照会・明細追加・数量変更・削除・クーポン適用・解除）`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下のカート |
| Depends On | TASK-005、TASK-007、TASK-008 |
| Blocks | TASK-010、TASK-018 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-020、FR-021、FR-022、FR-023、FR-024、FR-025、FR-026、NFR-US-10、NFR-OM-11 | カート照会と各操作、更新後のカート表現の返却、二重送信、処理ログLOG-01（TASK-003の共通処理に処理名・結果を与える） |
| Use Case / AC | UC-004（AC-UC-004-001〜AC-UC-004-027）、UC-005（AC-UC-005-001〜AC-UC-005-030） | 数量上限・在庫不足・非公開商品・クーポン判定・利用中カートの作成条件 |
| ADR | None（後続ADDRのCK-03 利用中カート1件・同一カートへの同時操作の排他、CK-08 API物理設計を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | ENT-008、ENT-009（docs/architecture/db-logical-design.md 7.8・7.9、LDC-ENT-008-001〜LDC-ENT-008-004、LDC-ENT-009-001〜LDC-ENT-009-003）、DR-008、DR-009 | 利用中カート1件、同一在庫単位の加算、注文済カートの不変 |

#### Objective

購入者が利用中カートを照会・操作できるWeb APIと業務処理を提供し、全操作の結果として更新後のカート表現（FR-020と同じ形）を返す。

#### Scope

##### In Scope

- カート照会・明細追加・クーポン解除で利用中カートがない場合だけ作成（ST-CART-01）。数量変更・削除・クーポン適用では作成しない
- 明細追加（同一在庫単位は加算、10個以下・在庫数量以下、非公開・存在しない在庫単位は対象なし）、数量変更、削除（クーポンは維持）
- クーポン適用（コードの英大文字化、1枚まで、条件判定）と解除
- 金額内訳・適用可否はTASK-008で算出

##### Out of Scope

- 注文確定（TASK-010）、画面（TASK-018）、ゲスト購入（OOS-10）

#### Expected Change

- 追加：カートの業務処理とAPI

#### Constraints

- 管理者は権限エラー（CMN-03）。カートへの追加では在庫数量を減らさない
- 同時実行は逐次実行と同じ結果（CMN-19）。方式はCK-03に従う
- 適用中クーポンが条件を満たさなくなっても自動で解除しない（LDC-ENT-008-003）

#### Completion Criteria / Definition of Done

- [ ] UC-004・UC-005のACを満たせる状態である
- [ ] 同時のカート照会で利用中カートが1件だけ作成される
- [ ] カートの各操作の要求で、LOG-01が処理の開始・終了時と入力エラー・業務エラー・権限エラー・対象なしエラーの応答時にTASK-003の共通処理（ADDR-010）で処理名・結果（業務エラー時はエラーの種類）を付けて出力される（NFR-OM-11）
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験でUC-004・UC-005のAC | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 注文済カートの明細を指定した数量変更・削除は対象なし（E-022-04、E-023-03）。

### TASK-010 `注文確定（在庫一括引当・注文作成・購入者向け注文詳細表現）`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の注文 |
| Depends On | TASK-008、TASK-009、TASK-020 |
| Blocks | TASK-012、TASK-013、TASK-018 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-030、FR-026、FR-033、NFR-PF-07、NFR-US-10、NFR-SC-03、NFR-OM-06、NFR-OM-11 | 配送先入力、数量上限・公開・クーポン・在庫の再判定、全明細の一括引当、注文・明細・配送先・状態履歴（LOG-07）の同時作成、同一カート二重送信で1件、注文詳細表現（FR-033 6.18.5と同じ形。受領指定2.1 Success Status）、管理者の権限エラー、注文確定途中の障害の再現（NFR-OM-06(3)） |
| Use Case / AC | UC-006（AC-UC-006-001〜AC-UC-006-032。EX-02・AC-UC-006-025 管理者の権限エラーを含む） | 在庫不足・同時確定・途中障害時の無変更・管理者の確定は権限エラー |
| ADR | None（後続ADDRのCK-03 在庫引当と同一カート二重送信の排他、CK-06 途中障害の再現手段、CK-08 API物理設計（注文詳細表現の項目名）、CK-12 注文番号の採番を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | ENT-006、ENT-008、ENT-010〜ENT-014（docs/architecture/db-logical-design.md 7.6・7.8・7.10〜7.14、LDC-REL-005、LDR-006、LDR-019）、DR-006、DR-008、DR-010〜DR-014 | 一括引当、複写値、注文番号、全成功か無変更、注文詳細表現の構成要素（明細・金額・配送先・状態履歴） |

#### Objective

購入者の利用中カートと入力された配送先から注文（注文受付）を作成し、全明細の在庫を一括で引き当て、カートを注文済にする（成功時201、注文詳細表現を返す）。購入者の注文更新系（FR-030、FR-031、FR-034）が共通に返す購入者向け注文詳細表現（FR-033と同じ形）を本Taskで1か所に実装し、TASK-012・TASK-013が再利用する。

#### Scope

##### In Scope

- 判定順：認証→権限（管理者は権限エラー。管理者のカートが無くてもカートが空ではなく権限エラー：AC-UC-006-025）→配送先の入力→カート明細1件以上→全商品公開→各数量10以下→適用中クーポンの有効期間・最低購入金額→全明細の在庫（BR-UC-006-003）
- 配送先の入力検証（全項目まとめて入力エラー）と正規化（ハイフン除去等）
- 注文番号の付与、金額とクーポン複写値の確定、注文明細（追加順の並び順を含む）・配送先・注文状態履歴（値なし→注文受付。LOG-07）の作成、在庫数量の一括減算、カートの注文済化
- 1明細でも不足すれば在庫を減らさず在庫不足の業務エラー（不足する在庫単位ごとの値を含む）
- 購入者向け注文詳細表現（明細は追加順、金額内訳、配送先、状態履歴は変更日時昇順・同値は記録順、実行者は利用者区分のみ）の共通部品
- 注文確定途中（在庫数量の減算・注文の作成の一部が行われた後）の更新障害を再現する差込み点（NFR-OM-06(3)。TASK-020の試験用状態の仕組みで有効にし、本番設定では無効。手段はCK-06）

##### Out of Scope

- 支払（TASK-012）、注文履歴・詳細照会・キャンセル（TASK-013）、画面（TASK-018）

#### Expected Change

- 追加：注文確定の業務処理とAPI、購入者向け注文詳細表現の共通部品、注文確定途中の障害の差込み点

#### Constraints

- 注文確定はトランザクション境界として全成功か無変更（受領指定2.3.2、CMN-21）
- 同一在庫単位への同時確定で在庫数量が0未満にならず、同一カートの二重送信で注文は1件（後着はカートが空の業務エラー）。排他方式はCK-03
- 金額・複写値は確定時点の値で、以後変更しない（DQ-38）
- 注文詳細表現の構成は受領指定2.1（Success Status）とFR-033 6.18.5に従い、項目名の具体化はCK-08に従う。購入者に決済記録の内容を返さず、状態履歴の実行者は利用者区分のみとする（REF-23、NFR-SC-24）

#### Completion Criteria / Definition of Done

- [ ] UC-006のACを満たせる状態である（管理者の注文確定が権限エラーとなるAC-UC-006-025を含む）
- [ ] 成功時に購入者向け注文詳細表現（FR-033と同じ形）を返し、注文更新系・注文詳細照会で再利用できる共通部品として提供されている
- [ ] 途中障害の再現状態（本Taskの差込み点をTASK-020の仕組みで有効化）で在庫・注文・カートが処理前から変化せず、本番設定では差込み点を有効にできない
- [ ] 注文確定の処理名でLOG-01（開始・終了、業務エラー・入力エラー時）が出力され、注文状態履歴（LOG-07）が1件記録される
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験でUC-006のAC。NFR-PF-07の10並列×10回の実測は試験実施範囲で対象外（ケース設計は保持） | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 注文確定の完了表示（注文番号・合計金額）はSCR-007で行う（TASK-018）。

### TASK-011 `決済サービス（模擬）と応答判定・外部連携ログ`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の決済（模擬） |
| Depends On | TASK-002、TASK-003、TASK-004、TASK-020 |
| Blocks | TASK-012 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-031、NFR-EN-05、NFR-OM-06、NFR-OM-01、NFR-OM-11、NFR-PF-17、NFR-SC-24 | 本システム内の模擬機能、外部接続なし、遅延・接続不可・応答不正を試験で再現（NFR-OM-06(2)）、決済要求の送信時と応答受信時の外部連携ログ（LOG-06）、決済サービスとの連携部分だけを差し替えられること（NFR-PF-17。境界の判断基準としてCK-05へ渡す）、決済要求に個人情報を含めないこと |
| Use Case / AC | UC-007（AC-UC-007-014〜AC-UC-007-016） | 10秒以内の応答なし・応答不正・外部へ通信しないこと |
| ADR | None（後続ADDRのCK-04 支払の外部呼出しとトランザクション・応答待ちの実現、CK-05 模擬決済の境界と障害再現手段、CK-10 ログの出力方式を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | IFR-001（external_interface_requirements.md 5.1）、ENT-013（docs/architecture/db-logical-design.md 7.13、15章 MAP-001〜MAP-008）、non_functional_requirements.md 6.3（LOG-06） | 要求・応答項目、正しい形式の判定、応答待ち10秒、自動再送なし、外部連携ログの項目・出力契機 |

#### Objective

決済要求（注文番号・決済金額・通貨JPY・模擬決済指示approve/decline）を受けて1秒以内に承認（approved、取引参照番号MOCK-＋英数字16文字、処理日時）または否認（declined、否認理由、処理日時）を返す模擬機能と、応答待ち10秒・応答不正・接続不可を連携エラーと判定し、送信時と応答受信時に外部連携ログ（LOG-06）を出力する呼出し側の部品を提供する。

#### Scope

##### In Scope

- 模擬機能（指示どおりの結果、取引参照番号の生成、外部ネットワークへの通信なし）
- 呼出し側の応答判定（IF-01-EXC-01〜IF-01-EXC-04）と自動再送なし、10秒経過後に受信した結果を反映しない
- 外部連携ログ（LOG-06）の出力：決済要求の送信時と応答受信時（承認・否認・10秒の応答待ち超過・応答不正を含む）に毎回、TASK-003の出力部品で日時・要求識別子・注文番号・決済金額・通貨・結果・取引参照番号（承認時）・所要時間を出力。接続不可は検出時点で結果＝連携エラーとして出力する（IF-01-EXC-03の仮決め、ARCH-CI-017）
- 試験用の遅延・接続不可・応答不正の状態を設定できる差込み点（NFR-OM-06(2)。TASK-020の試験用状態の仕組みで有効にし、本番設定では無効。手段はCK-05）

##### Out of Scope

- 決済記録・注文状態の更新（TASK-012）
- 実在の決済サービスへの接続（OOS-01、Steering 7章）

#### Expected Change

- 追加：模擬決済機能と呼出し部品（外部連携ログの出力を含む）、障害状態の差込み点

#### Constraints

- 実在の決済サービス・外部APIへ接続しない（NFR-EN-05、Steering 7章）。決済サービスの接続先を利用者の入力で変更できない（VUL-12）
- 送受信データに個人情報を含めない（IF-01-SEC-04、NFR-SC-24）。LOG-06にNFR-SC-06の禁止項目を出力しない
- 模擬承認を実入金・実出荷の証拠として扱わない（BCN-02）
- 呼出し部品は、注文・在庫・金額計算・状態遷移の処理から分離した境界とする（NFR-PF-17。境界の取り方はCK-05に従う）

#### Completion Criteria / Definition of Done

- [ ] approve・decline・省略時approveで期待どおりの応答になる
- [ ] 遅延（10秒超）・接続不可・IF-01-EXC-04の各応答不正が連携エラーと判定される
- [ ] 承認・否認・連携エラーのいずれでも、送信時と応答受信時（接続不可は検出時）のLOG-06が要求識別子付きで出力される
- [ ] NFR-OM-06(2)の各状態をENV-01で設定でき、本番設定では有効にならない
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（応答判定の全パターン） | planned |
| Other | 結合試験でUC-007の連携エラーAC（IF-01-TDT-02の各ケース） | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 接続不可（IF-01-EXC-03）はFR-031・UC-007に明記がないが、IF-01-EXC-03に従い即時に連携エラー（決済記録は連携エラー、注文は注文受付のまま）とする（Requirements Assurance引継ぎQR-REQ-001の仮決め）。

### TASK-012 `支払（模擬決済）`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の注文・支払 |
| Depends On | TASK-010、TASK-011 |
| Blocks | TASK-018 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-031、NFR-US-10、NFR-OM-01、NFR-OM-11、NFR-OM-18、NFR-SC-24 | 承認時の支払済・決済記録・状態履歴（LOG-07）、否認・連携エラー時の決済記録のみ登録、同時支払で承認1件、支払要求1件のLOG-01〜LOG-03・LOG-06を要求識別子で追跡（NFR-OM-18）、決済記録（社外秘）を購入者に返さないこと |
| Use Case / AC | UC-007（AC-UC-007-001〜AC-UC-007-019） | 承認・否認・状態不正・対象なし・権限・同時実行・支払とキャンセルの競合 |
| ADR | None（後続ADDRのCK-03 同一注文の状態遷移の排他、CK-04 外部呼出し中の排他とトランザクション境界、CK-05 模擬決済の境界、CK-10 ログの出力方式を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | ENT-010、ENT-013、ENT-014（docs/architecture/db-logical-design.md 7.10・7.13・7.14、LDC-ENT-010-006、LDC-ENT-013-001〜LDC-ENT-013-005、LDR-015）、DR-010、DR-013、DR-014、IFR-001、non_functional_requirements.md 6.3（LOG-01、LOG-02、LOG-06） | 承認1件、取引参照番号の有無、決済金額＝合計金額、支払のログ出力契機 |

#### Objective

購入者が注文受付の本人の注文について模擬決済を要求し、承認なら注文を支払済にしてTASK-010の購入者向け注文詳細表現を返し、否認・連携エラーなら決済記録だけを残して否認の業務エラー（409、PAYMENT_DECLINED）・外部連携エラー（502、PAYMENT_SERVICE_ERROR）を返すWeb APIと業務処理を提供する。PAYMENT_DECLINED・PAYMENT_SERVICE_ERRORは受領済み指定2.2.1の既存の値であり、CK-08で新規に確定するものではない。

#### Scope

##### In Scope

- 判定順：認証→権限（管理者は不可）→模擬決済指示の入力→本人の注文の存在→注文受付であること
- 決済要求1回の送信（決済金額は確定済みの合計金額。TASK-011の呼出し部品を使用）と結果の反映（承認：決済記録・支払済・支払日時・状態履歴を全成功か無変更、否認：決済記録（否認）、連携エラー：決済記録（連携エラー））
- ログ：支払の処理名でLOG-01（処理の開始・終了時、業務エラー等の応答時）。決済要求の送信時と応答受信時に、承認・否認・連携エラー（10秒の応答待ち超過・応答不正・接続不可を含む）のいずれでも毎回LOG-06（TASK-011の呼出し部品が出力）。連携エラー時はLOG-02（エラーの種類＝決済サービスとの連携エラー）。これらとLOG-03が同じ要求識別子を持つ（NFR-OM-18）
- 同時支払・二重送信・キャンセルとの競合で逐次実行と同じ結果

##### Out of Scope

- 模擬機能そのもの（TASK-011）、注文詳細表現の部品（TASK-010）、画面（TASK-018）、返金（OOS-04）

#### Expected Change

- 追加：支払の業務処理とAPI

#### Constraints

- 決済要求を自動で再送しない（二重決済防止）。注文受付以外では決済要求を送信しない
- 購入者に決済記録の内容を返さない（MSG-04、REF-23、NFR-SC-24）
- 否認・連携エラー時の決済記録はエラー終了後も残す（CMN-21のただし書き）
- 外部呼出し中の排他・トランザクションの扱いはCK-04の決定に従い、独自に確定しない

#### Completion Criteria / Definition of Done

- [ ] UC-007のACを満たせる状態である
- [ ] 同一注文の同時支払で承認の決済記録が1件、状態遷移が1回である
- [ ] 承認・否認・連携エラーの各支払要求で、送信時と応答受信時のLOG-06、LOG-01（開始・終了）、LOG-03が出力され、連携エラーではLOG-02も出力され、1件の支払要求のログを要求識別子で漏れなく抽出できる（NFR-OM-11、NFR-OM-18）
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験でUC-007のAC（遅延・接続不可・応答不正はTASK-011の差込み点をTASK-020の仕組みで有効化して使用）と、NFR-OM-18の運用テスト（支払要求1件のLOG-01〜LOG-03・LOG-06の抽出） | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 支払の承認完了はSCR-010に表示する（MSG-02。TASK-018）。

### TASK-013 `購入者の注文履歴・注文詳細・注文キャンセル`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の注文 |
| Depends On | TASK-010 |
| Blocks | TASK-015、TASK-018 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-032、FR-033、FR-034、NFR-SC-03、NFR-SC-24、NFR-OM-11 | 本人の注文の一覧（20件・注文日時降順）・詳細（明細・金額・配送先・状態履歴）・キャンセル（在庫戻し、状態履歴LOG-07）、他人の注文は対象なし、個人情報を本人以外に返さないこと |
| Use Case / AC | UC-008（AC-UC-008-001〜AC-UC-008-015）、UC-009（AC-UC-009-001〜AC-UC-009-010） | 照会範囲・キャンセル可能な状態・同時キャンセル |
| ADR | None（後続ADDRのCK-03 状態遷移・在庫戻しの排他、CK-08 API物理設計を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | ENT-010〜ENT-014（docs/architecture/db-logical-design.md 7.10〜7.14、LDR-016、LDR-019）、DR-010〜DR-014 | 状態遷移ST-PO-03・ST-PO-04、在庫を1回だけ戻す、履歴の実行者を購入者に返さない |

#### Objective

購入者が本人の注文の履歴と詳細を参照し、注文受付・支払済の注文をキャンセルできるWeb APIと業務処理を提供する。キャンセルは全明細の在庫戻しと状態履歴を全成功か無変更で行い、注文詳細表現を返す。注文詳細（FR-033）とキャンセル（FR-034）の応答には、TASK-010が実装した購入者向け注文詳細表現の共通部品を再利用し、本Taskで重複実装しない。

#### Scope

##### In Scope

- 注文履歴一覧（ページング20件、注文日時降順・注文番号降順）
- 注文詳細（TASK-010の注文詳細表現を使用。明細は追加順、状態履歴は変更日時昇順・同値は記録順、実行者は利用者区分のみ）
- 購入者キャンセル（出荷済・配達完了・キャンセル済は状態不正、支払済からのキャンセルでも決済記録は変更しない）
- 管理者キャンセル（TASK-015）と共有するキャンセルの業務ルール部品

##### Out of Scope

- 画面（TASK-018）、返金（OOS-04）

#### Expected Change

- 追加：注文照会・キャンセルの業務処理とAPI、共通のキャンセル部品

#### Constraints

- 他の購入者の注文は存在しない場合と同じ対象なし（CMN-04、PRM-01）
- キャンセルはトランザクション境界として全成功か無変更（受領指定2.3.2）。二重キャンセルで在庫を2回戻さない

#### Completion Criteria / Definition of Done

- [ ] UC-008・UC-009のACを満たせる状態である
- [ ] 同時キャンセルで在庫が1回分だけ戻る
- [ ] 注文詳細・キャンセルの応答がTASK-010の注文詳細表現と同じ形である
- [ ] キャンセルで注文状態履歴（LOG-07）が1件記録され、LOG-01が処理名付きで出力される
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験でUC-008・UC-009のAC | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 注文状態は表示名（注文受付／支払済／出荷済／配達完了／キャンセル済）で画面表示する（MSG-06）。

### TASK-014 `在庫単位一覧照会（管理者）`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の管理 |
| Depends On | TASK-005 |
| Blocks | TASK-019 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-040、NFR-PF-08、NFR-OM-11 | 非公開商品を含む全在庫単位、SKU・商品名・仕入先・低在庫のみの条件、SKU昇順、50件ページング、処理ログLOG-01（TASK-003の共通処理に処理名・結果を与える） |
| Use Case / AC | UC-010（AC-UC-010-001〜AC-UC-010-011） | 検索条件と低在庫（在庫数量5以下） |
| ADR | None（後続ADDRのCK-08 API物理設計を参照） | 項目名・エンドポイントは後続ADDRの判断に従う |
| Detailed Design | ENT-002、ENT-004、ENT-006（docs/architecture/db-logical-design.md 7.2・7.4・7.6、PHY-HO-013）、DR-002、DR-004、DR-006 | 仕入先・公開状態・在庫数量の参照 |

#### Objective

管理者が全在庫単位の在庫数量と低在庫を条件指定で参照できるWeb APIと業務処理を提供する。

#### Scope

##### In Scope

- 管理者のみ（購入者は権限エラー）、検索条件の「かつ」組合せ、SKU昇順（Unicodeコードポイント順）、ページング50件

##### Out of Scope

- 在庫補充・在庫数量の変更（OOS-03）、画面（TASK-019）

#### Expected Change

- 追加：在庫単位一覧の照会処理とAPI（/api/admin配下）

#### Constraints

- 低在庫は在庫数量5以下の導出値で保持しない（LDM-DEC-002）

#### Completion Criteria / Definition of Done

- [ ] UC-010のACを満たせる状態である
- [ ] 在庫単位一覧照会の要求で、LOG-01が処理の開始・終了時と入力エラー・権限エラーの応答時にTASK-003の共通処理（ADDR-010）で処理名・結果を付けて出力される（NFR-OM-11）
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験でUC-010のAC | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 仕入先IDでの絞り込みを含む（REF-04）。

### TASK-015 `管理者の注文一覧検索・注文詳細・出荷登録・配達完了登録・注文キャンセル`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の管理 |
| Depends On | TASK-013 |
| Blocks | TASK-019 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-041、FR-042、FR-043、FR-044、FR-045、NFR-SC-03、NFR-SC-04、NFR-SC-24、NFR-OM-11 | 全注文の検索（注文番号・状態の複数指定・注文日の範囲・メールアドレス、20件）、購入者情報・決済記録を含む詳細（個人情報・決済記録の返却を管理者に限る）、出荷・配達完了・キャンセル（状態履歴LOG-07）、検索条件の検証とインジェクション対策（VUL-04） |
| Use Case / AC | UC-011（AC-UC-011-001〜AC-UC-011-020）、UC-012（AC-UC-012-001〜AC-UC-012-011） | 状態不正・配送伝票番号の形式・同時更新 |
| ADR | None（後続ADDRのCK-03 状態遷移の排他、CK-08 API物理設計を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | ENT-001、ENT-010〜ENT-014（docs/architecture/db-logical-design.md 7.1・7.10〜7.14、LDC-ENT-010-001、LDC-ENT-010-005）、DR-001、DR-010〜DR-014 | 状態遷移ST-PO-04〜ST-PO-06、配送伝票番号、購入者情報の参照範囲（REF-03） |

#### Objective

管理者が全購入者の注文を検索・確認し、出荷登録・配達完了登録・注文キャンセルを行えるWeb API（/api/admin）と業務処理を提供する。更新系は管理者向け注文詳細表現（FR-042と同じ形）を返す。

#### Scope

##### In Scope

- 注文一覧検索（項目間は「かつ」、注文状態の複数指定は「または」、ordered_from／ordered_toはYYYY-MM-DDでJSTの両端を含む）
- 注文詳細（購入者のメールアドレス・氏名、決済記録は処理日時昇順・同値は記録順）
- 出荷登録（支払済のみ、配送伝票番号は任意で英数字・ハイフン1〜30）、配達完了登録（出荷済のみ）、管理者キャンセル（TASK-013の共通キャンセル部品を使用）

##### Out of Scope

- 画面（TASK-019）、配送業者との連携（OOS-07）

#### Expected Change

- 追加：管理者の注文照会・更新の業務処理とAPI

#### Constraints

- 購入者の利用者区分・登録日時を管理者に返さない（REF-03）。利用者の一覧・検索は提供しない
- 出荷登録・配達完了登録・キャンセルはトランザクション境界として全成功か無変更（受領指定2.3.2）
- アクセスログの要求先に検索条件（メールアドレスを含む）を含めない（NFR-SC-06）
- 検索条件をSQL文字列へ連結せず、値としてデータベースの操作に渡す（VUL-04、NFR-SC-04）

#### Completion Criteria / Definition of Done

- [ ] UC-011・UC-012のACを満たせる状態である
- [ ] 出荷登録・配達完了登録・キャンセルで注文状態履歴（LOG-07）が1件記録され、LOG-01が処理名付きで出力される
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験でUC-011・UC-012のAC | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 出荷済・配達完了は架空注文の検証状態であり実出荷を意味しない（BCN-02）。

### TASK-016 `初期データ一括投入コマンドと検証用定義ファイル`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の管理コマンド（load_initial_data）、app/seed/initial_data.json |
| Depends On | TASK-003、TASK-004、TASK-005 |
| Blocks | TASK-021 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-060、NFR-OM-04、NFR-OM-11、NFR-OM-13、NFR-SC-01、NFR-SC-06、NFR-SC-15、NFR-SC-16、NFR-SC-25、NFR-EN-04 | 定義ファイルの一括投入、1回の操作、初期化指定、違反時の全件取消しと全件通知、ジョブ実行ログ（LOG-05）と監査ログ（LOG-04）、パスワードの一方向変換、機密情報の非出力、管理者の作成は初期データ一括投入のみで運用者だけが実行（NFR-SC-15）、パスワード条件（NFR-SC-16）、検証データは架空の値のみ（NFR-SC-25）、UTF-8 |
| Use Case / AC | UC-013（AC-UC-013-001〜AC-UC-013-011） | 正常・初期化・違反・再実行 |
| ADR | None（後続ADDRのCK-09 コード値（割引方式）の外部表現、CK-11 コマンドの全件取消しと失敗監査ログの記録方式・本番での初期化指定の抑止、CK-13 環境別設定を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | FILE-001（docs/architecture/files/FILE-001.md）、ENT-001〜ENT-007、ENT-015（docs/architecture/db-logical-design.md 15章 MAP-009〜MAP-014、LDC-ENT-015-004、LDR-021）、DR-001〜DR-007、DR-015 | 定義ファイルの構造・項目・変換・異常処理 |

#### Objective

docker compose exec app python manage.py load_initial_data seed/initial_data.json [--reset] で、FILE-001の定義ファイルを検証し、違反0件なら（初期化指定時は監査ログ以外を削除した後に）全件を登録し、成功・失敗とも監査ログを1件記録し、終了コード（成功0、失敗0以外）と結果を運用者に示す管理コマンドと、架空データの検証用定義ファイルを提供する。

#### Scope

##### In Scope

- 実行時指定の判定（定義ファイル、--reset以外は不可）、読込み、UTF-8・JSON構造の解釈（E-060-01〜E-060-03）
- 値域・一意性・参照整合性・階層の全件判定と全件通知（E-060-04、E-060-05。値は示さない）
- 削除（--reset時、監査ログ以外の全データ）と記載順の登録、投入時刻の設定、パスワードの一方向変換
- 監査ログ（initial_data_load、対象の利用者なし、詳細＝データ別件数）を成功・失敗とも記録（LOG-04）
- ジョブ実行ログ（LOG-05）：実行ごとにデータ別の投入件数、検証エラー時の違反内容（データ名・行番号・項目・理由。項目の値は出力しない）を出力。システム障害時はTASK-003の部品でLOG-02を出力（FILE-ERR-006）。バックアップのジョブ実行ログ（LOG-05の後半）はバックアップ（NFR-AV-11）とあわせてENV-02の本番運用で扱い、本Taskに含めない
- app/seed/initial_data.json（全6種類を含む架空データ。管理者・購入者を含め、パスワードは架空値。ENV-01の検証専用）

##### Out of Scope

- 定期実行・Web画面・Web APIからの起動（CMN-37）
- 保存期間経過データの削除機能（運用手順。本リリースの対象外：DCN-03）

#### Expected Change

- 追加：管理コマンド、検証用定義ファイル

#### Constraints

- 削除と投入は全件成功か無変更。違反のある定義ファイルでは--reset指定でも削除しない（DQ-49、NFR-OM-13）
- 失敗の監査ログはデータ変更の取消し後も残す（CMN-21のただし書き。方式はCK-11）
- 本番相当の個人情報を定義ファイル・試験データに使わない（Steering 7章、DCN-15、NFR-SC-25）。本番環境で--resetを実行しない（Steering 7章。抑止手段はCK-11）
- app/seed/initial_data.jsonの固定の架空パスワードはENV-01の検証専用とし、本番相当の投入（本番環境への初期データ一括投入）では使わない。本番の管理者の初期パスワードは運用者が管理者ごとにNFR-SC-16の条件で作成し、共通の値を使わない（VUL-08、NFR-MG-03）。検証用定義ファイルのパスワードもNFR-SC-16の条件を満たす
- Web画面・Web APIから本コマンドを起動する手段を設けない（NFR-SC-15、CMN-37）
- 結果通知・ログにパスワード・メールアドレス・氏名を出力しない（NFR-SC-06）

#### Completion Criteria / Definition of Done

- [ ] UC-013のACとFILE-001のFILE-V-001〜FILE-V-008を満たせる状態である
- [ ] 違反を含む定義ファイルで投入件数0、既存データが変化せず、監査ログ（失敗）が1件増える
- [ ] 実行ごとにLOG-05（データ別件数、違反時は違反内容。値は含まない）が出力される
- [ ] 検証用定義ファイルで投入後に管理者・購入者がログインできる（TASK-005のログインを使用）
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | docker compose exec app python manage.py load_initial_data seed/initial_data.json --reset | 終了コード0、データ別件数を表示 |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 検証用定義ファイルの件数はINI-01〜INI-07の本番件数に合わせる必要はない（大規模データを機能試験の開始条件にしない：試験実施範囲の規約）。

### TASK-017 `画面共通基盤（共通レイアウト・検証用途表示・CSRF・エスケープ・ログイン誘導・エラー画面・二重送信防止）`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下のテンプレート・静的ファイル（Djangoテンプレート、外部CDN不使用） |
| Depends On | TASK-005 |
| Blocks | TASK-018、TASK-019 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | NFR-SC-05、NFR-SC-09、NFR-SC-10、NFR-SC-21、NFR-US-01、NFR-US-04、NFR-US-10、NFR-EN-05、FR-002 | 出力エスケープ（VUL-05）・CSRF（VUL-06。参照用の要求では更新しない）、無操作30分の切断とログイン画面への遷移、内部情報の非表示（VUL-13）、Chrome/Edge・1280px、入力エラー表示、二重送信、外部CDN不使用（VUL-10） |
| Use Case / AC | UC-002（画面のログイン・切断後の復帰のAC） | ログイン誘導・切断メッセージ・元の画面への復帰 |
| ADR | None（後続ADDRのCK-02 画面セッションとログイン後の戻り先の制限、CK-14 画面の二重送信防止方式を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | docs/requirements/ui_report_requirements.md 2章（UI-01〜UI-44）・5.14（SCR-901）、functional_requirements.md 10.2（MSG-01〜MSG-07） | 全画面共通の表示・操作、検証用途表示（UI-44）、エラー画面、確認メッセージ |

#### Objective

全画面が共通に使うレイアウト（購入者・管理者・来訪者の共通表示、UI-44の検証用途表示）、出力エスケープ、全更新操作のCSRF保護、ログイン要求時のSCR-004への誘導と復帰、SCR-901（対象なし・権限なし・システムエラー）、取り消せない操作の確認、二重送信防止を提供する。

#### Scope

##### In Scope

- 共通レイアウトと静的ファイル（外部CDNを参照しない、JavaScriptは最小限）
- ログイン状態で行う画面からの全更新操作へのCSRF保護（NFR-SC-05の最低範囲）。未ログインのログイン・会員登録画面への適用範囲はCK-02の判断待ちとし、ADDRの決定に従う（判断の候補：Requirements Assurance引継ぎ・ARCH-CI-018の「全画面のPOSTに適用」。本Taskでは先取りして確定しない）
- 入力エラーの項目近傍表示と入力値保持（パスワードを除く）、業務エラーの画面上部表示
- 認証エラー時のSCR-004遷移と切断メッセージ、ログイン後の元画面への復帰（戻り先の制限はCK-02）

##### Out of Scope

- 各画面の内容（TASK-018、TASK-019）

#### Expected Change

- 追加：基本テンプレート、共通部品、エラー画面、静的ファイル

#### Constraints

- 画面は業務ルールを持たず、各機能Taskの業務処理を呼び出す（画面からの呼出しはTASK-018・TASK-019。Steering 5章、CMN-34）
- 画面の表示制御にかかわらずサーバー側で権限判定する（NFR-SC-03）
- 画面のログイン状態を示す情報をスクリプトから参照できない（HttpOnly。NFR-SC-19）
- 更新操作は参照用の要求（GET）では実行できない（VUL-06）

#### Completion Criteria / Definition of Done

- [ ] 全画面にUI-44の検証用途表示が出る
- [ ] スクリプトを含む値が実行されずに表示される（NFR-SC-05）
- [ ] 他サイトから送信させた更新要求が拒否され、参照用の要求で更新が行われない（VUL-06）
- [ ] CSRF保護の適用範囲がCK-02の決定と一致する
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験でNFR-SC-05・NFR-SC-09・NFR-US-10のセキュリティ・操作性テスト | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 画面配置・UI部品の専用設計テンプレートは提供されていないため、画面要件（ui_report_requirements.md）を直接の根拠とする。

### TASK-018 `購入者・来訪者向け画面`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の画面（SCR-001〜SCR-010） |
| Depends On | TASK-006、TASK-007、TASK-009、TASK-010、TASK-012、TASK-013、TASK-017 |
| Blocks | TASK-021 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-001、FR-002、FR-003、FR-010、FR-011、FR-012、FR-020、FR-021、FR-022、FR-023、FR-024、FR-025、FR-030、FR-031、FR-032、FR-033、FR-034 | 来訪者・購入者の画面操作 |
| Use Case / AC | UC-001〜UC-009（画面操作のAC） | 画面遷移・完了メッセージ・確認メッセージ |
| ADR | None（後続ADDRのCK-14 画面の二重送信防止方式を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | docs/requirements/ui_report_requirements.md 3〜5章（SCR-001〜SCR-010） | 画面一覧・遷移・画面別要件 |

#### Objective

商品一覧（SCR-001）、商品詳細（SCR-002）、会員登録（SCR-003）、ログイン（SCR-004）、カート（SCR-005）、注文手続き（SCR-006）、注文完了（SCR-007）、支払（SCR-008）、注文履歴一覧（SCR-009）、注文詳細（SCR-010）を、Web APIと同じ業務処理を呼び出して提供する。

#### Scope

##### In Scope

- SCR-001〜SCR-010の表示・入力・遷移・メッセージ（MSG-01〜MSG-07）
- 総額表示（税込を主、税抜併記：CMN-32）、注文状態の表示名（MSG-06）
- 管理者が閲覧する商品詳細では「カートに入れる」を表示しない

##### Out of Scope

- 管理者向け画面（TASK-019）

#### Expected Change

- 追加：購入者・来訪者向けのビュー・テンプレート・URL

#### Constraints

- 業務ルールを画面側へ重複実装しない（Steering 5章）
- 対象ブラウザChrome・Edge最新版（PC）、1280px以上（NFR-US-01、NFR-US-02）。外部CDN不使用

#### Completion Criteria / Definition of Done

- [ ] UC-001〜UC-009の画面操作ACを満たせる状態である
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験で画面操作のAC（Django test clientによる画面要求） | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 画面からの更新はTASK-017のCSRF保護・二重送信防止を通す。

### TASK-019 `管理者向け画面`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | IMPLEMENT |
| Priority | HIGH |
| Status | TODO |
| Target Area | app/配下の画面（SCR-101〜SCR-103） |
| Depends On | TASK-014、TASK-015、TASK-017 |
| Blocks | TASK-021 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | FR-040、FR-041、FR-042、FR-043、FR-044、FR-045 | 管理者の画面操作 |
| Use Case / AC | UC-010〜UC-012（画面操作のAC） | 検索・出荷登録・配達完了登録・キャンセルの画面操作 |
| ADR | None（後続ADDRのCK-14 画面の二重送信防止方式を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | docs/requirements/ui_report_requirements.md 5.11〜5.13（SCR-101〜SCR-103） | 画面別要件 |

#### Objective

在庫単位一覧（SCR-101）、注文一覧（SCR-102、管理者のログイン後トップ）、注文詳細（SCR-103）を、管理者向けWeb APIと同じ業務処理を呼び出して提供する。

#### Scope

##### In Scope

- SCR-101〜SCR-103の表示・検索・ページ移動・出荷登録・配達完了登録・キャンセル（確認メッセージ MSG-01）

##### Out of Scope

- マスタ保守画面（OOS-02）、帳票（OOS-15）

#### Expected Change

- 追加：管理者向けのビュー・テンプレート・URL

#### Constraints

- 購入者が管理者画面を要求した場合は権限エラー（SCR-901）
- 業務ルールを画面側へ重複実装しない

#### Completion Criteria / Definition of Done

- [ ] UC-010〜UC-012の画面操作ACを満たせる状態である
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（run_scoped_tests.py --kind unit） | planned |
| Other | 結合試験で画面操作のAC | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 購入者の個人情報（メールアドレス・氏名・配送先）は画面でマスクせず表示する（CLS-03）。

### TASK-020 `試験支援（試験用状態の共通の仕組み・現在日時の設定・pytest基盤）`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | TEST_SUPPORT |
| Priority | MEDIUM |
| Status | TODO |
| Target Area | app/配下の試験用設定・tests（pytest＋pytest-django、test_*.py） |
| Depends On | TASK-002、TASK-004 |
| Blocks | TASK-005、TASK-010、TASK-011、TASK-021 |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | NFR-OM-06、NFR-OM-17、NFR-SC-25、FR-024、FR-030、FR-031 | 自動テストを1回の操作で外部接続なしに実行、(1)現在日時の任意設定（秒未満を含む）、(2)模擬決済の遅延・接続不可・応答不正、(3)注文確定途中の更新障害、本番では設定不可、試験データは架空の値のみ（NFR-SC-25） |
| Use Case / AC | UC-002、UC-005、UC-006、UC-007（境界・障害のAC） | ログイン状態の有効期限の境界、クーポン有効期間の境界、注文確定途中の障害、連携エラー |
| ADR | None（後続ADDRのCK-05 模擬決済の障害再現手段、CK-06 試験用状態（現在日時・注文確定途中の障害）の設定手段と本番無効化を参照） | 方式は後続ADDRの判断に従う |
| Detailed Design | docs/requirements/test-execution-scope.json、docs/ai-sdlc/experiment-execution-scope.md、provided-project-constraints.md 2.4 | 実施対象の明示ノード実行（run_scoped_tests.py）、除外ケースを収集する全体実行の禁止 |

#### Objective

NFR-OM-06の(1)〜(3)の試験用状態をENV-01で設定し本番設定では無効にする共通の仕組みと、(1)現在日時の設定、pytest＋pytest-djangoの試験基盤（設定・共通fixture・架空データ）を用意する。(2)模擬決済の障害状態の差込み点はTASK-011、(3)注文確定途中の障害状態の差込み点はTASK-010が、本Taskの仕組みを使って実装する。

#### Scope

##### In Scope

- 試験用状態をENV-01で有効にし、本番設定で無効にする共通の仕組み（NFR-OM-06、NFR-OM-17。手段はCK-05・CK-06）
- (1)現在日時の設定（TASK-002の取得点を置き換える）
- pytest設定、DB利用の共通fixture、架空の試験データ

##### Out of Scope

- (2)模擬決済の障害状態の差込み点（TASK-011）、(3)注文確定途中の障害状態の差込み点（TASK-010）
- 個々の試験ケースの作成（Unit Test・Integration Test工程）
- 性能・負荷・耐久の測定ハーネス（試験実施範囲で対象外）

#### Expected Change

- 追加：試験用状態の共通の仕組み、現在日時の設定部品、pytest設定・conftest

#### Constraints

- 自動テストは外部インターネットに接続せずに実行できる（NFR-OM-06）
- 試験は .github/run_scoped_tests.py の明示ノード／実検査コマンドで実施対象だけを実行する。除外ケースを収集するpytest全体実行を前提にしない
- 試験データに本番相当の個人情報を使わない（Steering 7章、NFR-SC-25）

#### Completion Criteria / Definition of Done

- [ ] (1)の現在日時をENV-01で任意の日時（秒未満を含む）に設定でき、本番設定では設定できない
- [ ] (2)・(3)の差込み点を登録できる共通の仕組みがあり、本番設定では有効にならない（(2)・(3)の再現の確認は本Taskの完了条件に含めず、差込み点を実装するTaskの完了条件で確認する）
- [ ] pytestで任意の試験ノードを外部接続なしに実行できる
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS |
| Unit Test | Unit Test工程で計画・実施（python .github/run_scoped_tests.py --repo-root . --kind unit --spec reports/unit-test/scoped-command-spec.json） | planned |
| Other | 結合試験（python .github/run_scoped_tests.py --repo-root . --kind integration --spec reports/integration-test/scoped-command-spec.json） | planned |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- execution_scope：scope_id FUNCTIONAL_STATIC_20261215、path docs/requirements/test-execution-scope.json、completion_basis EXPERIMENT_EXECUTION_TARGETS。

### TASK-021 `README・環境別設定一覧・静的品質/セキュリティ確認の整備`

#### Metadata

| 項目 | 内容 |
| --- | --- |
| Type | CONFIG |
| Priority | MEDIUM |
| Status | TODO |
| Target Area | README.md、.env.example、依存定義 |
| Depends On | TASK-016、TASK-018、TASK-019、TASK-020 |
| Blocks | None |

#### Source References

| Type | ID / Path | Relevant Section / Reason |
| --- | --- | --- |
| Requirement | NFR-OM-05、NFR-OM-17、NFR-OM-19、NFR-EN-08、NFR-EN-11、NFR-SC-07、NFR-SC-11、NFR-SC-02、NFR-SC-16、NFR-SC-21、NFR-SC-25 | 起動手順、環境ごとに異なる設定値の一覧と秘密情報なしの記入例、運用手順、規約違反0件、依存ライブラリの重大な脆弱性0件（VUL-09）、本番HTTPS（Cookie Secure属性、HTTPS終端・HSTS・HTTPSリダイレクトの担い手）、本番環境でDjango付属の開発用サーバーを使わないこと（NFR-EN-08、VUL-08）、管理者の初期パスワードの作成方法（VUL-08、NFR-SC-16）、VUL-01〜VUL-13のうち静的に確認できる項目の確認手順、検証データは架空の値のみ |
| Use Case / AC | UC-013（初期データ一括投入の運用手順） | 投入・初期化の操作手順 |
| ADR | None（後続ADDRのCK-13 環境別設定一覧（本番のCookie Secure・デバッグ無効・試験用状態の無効化・DBポートの公開範囲）、CK-16 本番Web/APサーバー・ENV-01とENV-02の起動方式の切替・静的ファイル配信・本番のHTTPS終端/HSTS/HTTPSリダイレクトの担い手を参照。CK-13はADDR-013で判断済み） | 方式は後続ADDRの判断に従う |
| Detailed Design | provided-project-constraints.md 2.4、FILE-001 | 受領済みコマンドと定義ファイルの扱い |

#### Objective

受領済みのBuild・Start・Migrate・Seed・Lint・試験コマンドと、環境別設定値の一覧（秘密情報の値を含まない）をREADME.mdと.env.exampleに整備し、ruff指摘0件・秘密情報の非格納・依存ライブラリの既知脆弱性を静的に確認できる状態にする。

#### Scope

##### In Scope

- README.md（起動・投入・試験・静的解析の手順、本番で--resetを使わない注意、app/seed/initial_data.jsonの架空パスワードはENV-01専用で本番相当の投入に使わず、本番の管理者の初期パスワードは管理者ごとにNFR-SC-16の条件で作成する注意）
- 環境別設定一覧（開発・検証と本番で異なる値、本番のSecure属性・デバッグ無効・試験用状態の無効）
- 環境別設定一覧・READMEへのENV-01とENV-02の起動方式（ENV-02は本番運用向けのWeb/APサーバーで、Django付属の開発用サーバーを使わない。NFR-EN-08）と、本番のHTTPS終端・HSTS・HTTPSリダイレクトの担い手（CK-16の判断）の記載
- 依存のバージョン固定と既知脆弱性の確認方法の記載

##### Out of Scope

- 本番基盤の構築・監視・バックアップ（OQ-PJ-001。今回の実験の対象外）。ただし、本番で用いるWeb/APサーバーの選定結果と起動方式（NFR-EN-08）の記載は本基盤に依存しないため対象とする

#### Expected Change

- 追加・更新：README.md、.env.example

#### Constraints

- 秘密情報の値を記入例・README・履歴に含めない（NFR-SC-07）
- 受領済みコマンドの内容・終了コードを変更しない（受領指定2.4）
- NFR-EN-08を本比較実験の対象外・本番基盤とあわせて後で選定する事項として記載しない（docs/requirements/test-execution-scope.jsonでSTATIC_QUALITYの実施対象）。選定内容はCK-16の判断に従う

#### Completion Criteria / Definition of Done

- [ ] README.mdの手順だけで起動・投入・試験・静的解析を実行できる
- [ ] 環境別設定一覧で本番のCookie Secure属性等を静的に確認できる
- [ ] 環境別設定一覧・READMEで、ENV-02の起動に本番運用向けのWeb/APサーバーを用いDjango付属の開発用サーバーを使わないこと、ENV-01との起動方式の切替、本番のHTTPS終端・HSTS・HTTPSリダイレクトの担い手を静的に確認できる（NFR-EN-08、NFR-SC-02、CK-16）
- [ ] READMEに検証用定義ファイルの架空パスワードをENV-01専用とする注意と、VUL-01〜VUL-13のうち構成・設定レビュー／静的解析で確認する項目（VUL-08、VUL-09、VUL-10、VUL-12等）の確認手順がある
- [ ] ruff指摘0件、リポジトリに秘密情報の値がない
- [ ] Build / Static CheckがPASSする

#### Validation

| Validation Type | Command / Method | Expected Result |
| --- | --- | --- |
| Build | docker compose build | PASS |
| Static Check | docker compose exec app ruff check . | PASS（指摘0件） |
| Unit Test | N/A（文書・設定の整備） | N/A |
| Other | 品質／セキュリティレビューで秘密情報の検索と依存ライブラリの脆弱性照合（NFR-SC-07、NFR-SC-11）、構成・設定レビューで本番の起動方式とHTTPS関連の担い手の記載（NFR-EN-08、NFR-SC-02） | PASS |

#### Progress / Result

| 項目 | 内容 |
| --- | --- |
| Started At | None |
| Completed At | None |
| Result | None |
| Evidence | None |
| Blocked Reason | None |
| Required Route | NONE |

#### Notes

- 運用手順書（NFR-OM-19）のうち本番運用に依存する部分は将来の商用運用の検討事項として扱う。

## 7. Coverage / Scope Check

| Source ID | Source Type | Required Implementation | Related Task IDs | Planning Status |
| --- | --- | --- | --- | --- |
| FR-001 | REQUIREMENT | YES | TASK-006、TASK-018 | COVERED |
| FR-002 | REQUIREMENT | YES | TASK-005、TASK-017、TASK-018 | COVERED |
| FR-003 | REQUIREMENT | YES | TASK-005、TASK-018 | COVERED |
| FR-004 | REQUIREMENT | YES | TASK-005 | COVERED |
| FR-010 | REQUIREMENT | YES | TASK-007、TASK-018 | COVERED |
| FR-011 | REQUIREMENT | YES | TASK-007、TASK-018 | COVERED |
| FR-012 | REQUIREMENT | YES | TASK-007、TASK-018 | COVERED |
| FR-020 | REQUIREMENT | YES | TASK-009、TASK-018 | COVERED |
| FR-021 | REQUIREMENT | YES | TASK-009、TASK-018 | COVERED |
| FR-022 | REQUIREMENT | YES | TASK-009、TASK-018 | COVERED |
| FR-023 | REQUIREMENT | YES | TASK-009、TASK-018 | COVERED |
| FR-024 | REQUIREMENT | YES | TASK-008、TASK-009、TASK-018 | COVERED |
| FR-025 | REQUIREMENT | YES | TASK-009、TASK-018 | COVERED |
| FR-026 | REQUIREMENT | YES | TASK-008、TASK-009、TASK-010 | COVERED |
| FR-030 | REQUIREMENT | YES | TASK-010、TASK-018 | COVERED |
| FR-031 | REQUIREMENT | YES | TASK-011、TASK-012、TASK-018 | COVERED |
| FR-032 | REQUIREMENT | YES | TASK-013、TASK-018 | COVERED |
| FR-033 | REQUIREMENT | YES | TASK-010（注文詳細表現の共通部品）、TASK-013、TASK-018 | COVERED |
| FR-034 | REQUIREMENT | YES | TASK-013、TASK-018 | COVERED |
| FR-040 | REQUIREMENT | YES | TASK-014、TASK-019 | COVERED |
| FR-041 | REQUIREMENT | YES | TASK-015、TASK-019 | COVERED |
| FR-042 | REQUIREMENT | YES | TASK-015、TASK-019 | COVERED |
| FR-043 | REQUIREMENT | YES | TASK-015、TASK-019 | COVERED |
| FR-044 | REQUIREMENT | YES | TASK-015、TASK-019 | COVERED |
| FR-045 | REQUIREMENT | YES | TASK-015、TASK-019 | COVERED |
| FR-060 | REQUIREMENT | YES | TASK-016 | COVERED |
| NFR-OM-11（LOG-01〜LOG-07） | REQUIREMENT | YES | LOG-01〜LOG-03：TASK-003（全機能に共通適用。TASK-005〜TASK-019が処理名を与える）。LOG-04：TASK-003、TASK-005、TASK-016。LOG-05：TASK-016（バックアップ分はENV-02の本番運用）。LOG-06：TASK-003（出力部品）、TASK-011、TASK-012。LOG-07：TASK-010、TASK-012、TASK-013、TASK-015 | COVERED（出力はENV-01で確認。保管期間はENV-02の運用時に測定） |
| NFR-OM-01、NFR-OM-18 | REQUIREMENT | YES | TASK-003、TASK-011、TASK-012 | COVERED |
| NFR-SC-12 | REQUIREMENT | YES | TASK-005 | COVERED |
| NFR-SC-15 | REQUIREMENT | YES | TASK-001、TASK-006、TASK-016 | COVERED |
| NFR-SC-21（VUL-01〜VUL-13） | REQUIREMENT | YES | VUL-01：TASK-005ほか全機能Task。VUL-02：TASK-005、TASK-006。VUL-03：TASK-004、TASK-005、TASK-021。VUL-04：TASK-002、TASK-007、TASK-015。VUL-05・VUL-06：TASK-002、TASK-017。VUL-07：TASK-008〜TASK-013。VUL-08：TASK-001、TASK-016、TASK-021。VUL-09：TASK-021。VUL-10：TASK-001、TASK-016、TASK-017。VUL-11：TASK-003、TASK-005、TASK-016。VUL-12：TASK-011。VUL-13：TASK-002、TASK-017 | COVERED（脆弱性診断NFR-SC-29は試験実施範囲に従う） |
| NFR-SC-24 | REQUIREMENT | YES | TASK-007、TASK-010、TASK-011、TASK-012、TASK-013、TASK-015 | COVERED |
| NFR-SC-25 | REQUIREMENT | YES | TASK-016、TASK-020、TASK-021 | COVERED |
| NFR-PF-16、NFR-PF-17 | REQUIREMENT | YES（ADDRの判断基準） | TASK-005（CK-01、CK-02）、TASK-011（CK-05） | COVERED |
| NFR-EN-08 | REQUIREMENT | YES（STATIC_QUALITYの実施対象） | TASK-001（ENV-02の起動構成）、TASK-021（環境別設定一覧・READMEでの静的確認） | COVERED（製品・起動方式の切替・静的ファイル配信はCK-16の判断後に実装） |
| NFR-SC-02（ENV-02のHTTPSのみ。HTTPS終端・HSTS・HTTPSリダイレクト） | REQUIREMENT | YES | TASK-001、TASK-021 | COVERED（担い手が本番基盤かアプリの設定口かはCK-16。TLS 1.2以上の確認はENV-02の構築時の運用時測定） |
| ENT-001〜ENT-015 | DESIGN | YES | TASK-004（各機能Taskが参照） | COVERED |
| FILE-001 | DESIGN | YES | TASK-016 | COVERED |
| 後続ADDR（CK-01〜CK-16） | ADR | YES（ADDRの要否判断後） | 各TaskのRelated ADR欄 | N/A（CK-01〜CK-15はADDR-001〜ADDR-015で判断済み。CK-16（TASK-001、TASK-021）はADDR未判断。実装引渡し時に後続ADDRの明示参照で接続） |

## 8. Progress Summary

| Status | Count |
| --- | ---: |
| TODO | 21 |
| READY | 0 |
| IN_PROGRESS | 0 |
| BLOCKED | 0 |
| DONE | 0 |
| CANCELLED | 0 |

### Overall Progress

- Total Tasks: 21
- Completed Tasks: 0
- Completion Rate: 0%
- Blocking Tasks: 0（全Taskの開始条件は実装引渡しGateの成立。未判断の重要判断は9章のBLK-004（CK-16））

## 9. Blockers / Open Decisions

| Blocker ID | Related Task | Classification | Description | Impact | Recommended Route | Status |
| --- | --- | --- | --- | --- | --- | --- |
| BLK-001 | TASK-001〜TASK-021 | ARCHITECTURE | 重要判断CK-01〜CK-15（design-manifestのunresolved_design_decisions）が後続ADDR工程で未判断。解決：ADDR-001〜ADDR-015（ACTIVE）で判断済み | 各Taskの方式（認証・排他・模擬決済・モジュール構成・API物理設計・コード値等）が確定しない。実装開始は実装引渡しGate成立後 | ARCHITECTURE（独立ADDR工程。SDLC Orchestratorが起動） | RESOLVED |
| BLK-002 | TASK-004、TASK-005 | ARCHITECTURE | ログイン状態の保持データがデータ要件・論理DB設計の対象外（OQ-LDB-001）。解決：ADDR-001・ADDR-002でDjango標準のセッション機構（DB保存、フレームワーク管理のセッション表でありEntity外）と確定し、論理DB設計・TASK-004の変更は不要（db-logical-design.md 版1.1 LDM-DEC-007、OQ-LDB-001） | CK-01・CK-02でDB保持となる場合は論理DB設計とTASK-004の変更が必要 | ARCHITECTURE（ADDRのdesign_change_requests経由で差戻し） | RESOLVED |
| BLK-003 | TASK-016 | ARCHITECTURE | 割引方式の外部表現値が未確定（OQ-LDB-002、OQ-FILE-001）。解決：ADDR-009で判断済み（OQ-LDB-002の解決） | クーポンを含む定義ファイル・試験データを作成できない | ARCHITECTURE（ADDR CK-09） | RESOLVED |
| BLK-004 | TASK-001、TASK-021 | ARCHITECTURE | 重要判断CK-16（本番Web/APサーバーの選定、ENV-01とENV-02の起動方式の切替、静的ファイル配信方式、依存取得をビルド時に限ること、本番のHTTPS終端・HSTS・HTTPSリダイレクトを本番基盤が担うかアプリに設定口を設けるか）が未判断（独立Quality Review QR-IMPL-001、Security Review SR-IMPL-003） | NFR-EN-08（本番で開発用サーバーを使わない）を満たす起動構成と、環境別設定一覧の本番列が確定しない。実装の再開は新しい設計Gate・ADDR判断・実装引渡しGateの成立後 | ARCHITECTURE（独立ADDR工程。SDLC Orchestratorが起動） | OPEN |

## 10. Change History

| Version | Date | Change | Reason | Related ID |
| --- | --- | --- | --- | --- |
| 1.0 | 2026-12-16 | 初版作成（TASK-001〜TASK-021、Wave 1〜10） | Architecture工程の新規Run（RUN-20261216T001912-3ab6e572） | FR-001〜FR-060、ENT-001〜ENT-015、FILE-001 |
| 1.1 | 2026-12-16 | NFR-OM-11（LOG-01〜LOG-07）の出力契機・項目をTASK-003・TASK-005・TASK-010〜TASK-013・TASK-015・TASK-016へ割当て（TASK-012のLOG-06を送信時・受信時に毎回出力へ修正）。購入者向け注文詳細表現をTASK-010の担当へ移動。依存の追加（TASK-005・TASK-010・TASK-011→TASK-020、TASK-011→TASK-003、TASK-016→TASK-005、TASK-008→TASK-002）とWave再計算。TASK-020を共通の仕組みと(1)に限定し(2)(3)の差込み点をTASK-011・TASK-010へ移動。受領済みエラーコードを固定の制約と明記（CK-08の範囲を未記載分に限定）。TASK-017のCSRF適用範囲をCK-02判断待ちに修正。NFR-SC-12・NFR-SC-15・NFR-SC-21（VUL-01〜VUL-13）・NFR-SC-24・NFR-SC-25・NFR-PF-16・NFR-PF-17の参照追加。検証用定義ファイルの架空パスワードをENV-01専用と明記 | 独立Quality Review（QR-ARCH-002〜QR-ARCH-006）とSecurity Review（SR-ARCH-001、SR-ARCH-002）の指摘。共通ループcycle=1 | NFR-OM-11、NFR-OM-01、NFR-OM-18、FR-030、FR-031、FR-033、FR-060、NFR-OM-06、NFR-SC-05、NFR-SC-21 |
| 1.2 | 2026-12-16 | NFR-EN-08（本番で本番運用向けWeb/APサーバーを用い開発用サーバーを使わない）をTASK-001（ENV-02の起動構成、範囲・制約・完了条件・検証）とTASK-021（環境別設定一覧・READMEでの静的確認）に割当て、3章の規則・7章のカバレッジにNFR-EN-08とNFR-SC-02（HTTPS終端・HSTS・HTTPSリダイレクト）の行を追加。判断候補CK-16を参照に追加し、BLK-004（OPEN）を登録。TASK-007の依存にTASK-003を追加してWave 4へ移動し、TASK-006・TASK-007・TASK-009・TASK-014の完了条件にLOG-01の確認を追加（ADDR-010）。2章の参照版をFILE-001 版1.1・論理DB設計 版1.1に更新し、ADRの参照をADDR-001〜ADDR-015へ更新。BLK-001〜BLK-003を解決済みに更新 | Implementation工程の独立Quality Review（QR-IMPL-001、QR-ARCH-007、QR-ARCH-008、QR-ADDR-008）とSecurity Review（SR-IMPL-003）。共通ループcycle=1（issue UNRESOLVED-92c56ab6eb65f7f2） | NFR-EN-08、NFR-EN-05、NFR-SC-02、NFR-OM-11、FR-010、FR-011、FR-012、TASK-001、TASK-003、TASK-007、TASK-021 |

