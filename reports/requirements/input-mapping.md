# 入力対応記録（Requirements工程）：MiniCommerce

| 項目 | 内容 |
| --- | --- |
| run_id | RUN-20261216T001912-3ab6e572 |
| 作成日 | 2026-12-16 |
| 作成者 | Requirements Agent（親：SDLC Orchestrator） |
| 入力の基準 | commit c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e「要件定義書一式の格納」（ブランチ task/aoba_EC_202612） |
| 構造の正本 | `.github/skills/requirements/templates/`（10文書）、`.github/project-context/templates/project-ai-steering.md`（いずれも変更なし） |
| 人レビュー | 未実施（ユーザー指示により実施しない）。`docs/requirements/requirements_quality_checklist.md` は人レビュー未実施（BLOCKED）のまま。本書の照合結果はAgentの自己確認であり、人レビューの代替・PASSではない |
| execution_scope | scope_id `FUNCTIONAL_STATIC_20261215`、path `docs/requirements/test-execution-scope.json`、sha256 `8a9759d11e138518b5ef5a24d064966565339ee7963f63c236b5912ba63d4277`、completion_basis `EXPERIMENT_EXECUTION_TARGETS`（`.github/execution_scope.py` の `context()` の値。Run開始時にRecorderが固定した値と一致） |

本書はRequirements工程の作業記録であり、要求の正本ではない。要求の正本は [要件索引](../../docs/requirements/requirements.md) から参照する分割要件・全UC詳細である。

## 1. 入力一覧

| 入力Path | 版・状態 | 読取結果 |
| --- | --- | --- |
| docs/requirements/business_requirements.md | 1.2 / レビュー中（2026-12-14） | 読取可 |
| docs/requirements/functional_requirements.md | 1.2 / レビュー中（2026-12-14） | 読取可（scope正本のsource。本工程で変更しない） |
| docs/requirements/non_functional_requirements.md | 1.3 / レビュー中（2026-12-15） | 読取可（scope正本のsource。本工程で変更しない） |
| docs/requirements/data_requirements.md | 1.3 / レビュー中（2026-12-14）→本工程で1.4 | 読取可 |
| docs/requirements/external_interface_requirements.md | 1.3 / レビュー中（2026-12-14） | 読取可 |
| docs/requirements/ui_report_requirements.md | 1.2 / レビュー中（2026-12-14） | 読取可 |
| docs/requirements/glossary.md | 1.3 / 作成中（2026-12-14） | 読取可 |
| docs/requirements/use-case-user-story-index.md | 1.3 / 作成中（2026-12-14） | 読取可 |
| docs/requirements/use-cases/UC-001.md〜UC-013.md | 各1.3 / 作成中（2026-12-14） | 13件すべて読取可 |
| docs/requirements/requirements_quality_checklist.md | 1.5 / 作成中（2026-12-15）→本工程で1.6 | 読取可 |
| docs/requirements/requirements.md | 版なし（派生索引） | 読取可 |
| docs/requirements/expected-fr.txt | 版なし（26件） | 読取可 |
| docs/requirements/test-execution-scope-policy.json | schema_version 1、scope_id FUNCTIONAL_STATIC_20261215 | 読取可 |
| docs/requirements/test-execution-scope.json | schema_version 1、141要件（FR 26、NFR 115） | 読取可 |
| .github/project-context/project-ai-steering.md | 1.4 / DRAFT（2026-12-15）→本工程で1.5 | 読取可 |
| inputs/minicommerce/provided-project-constraints.md | 版なし（2026-12-15時点の受領済みPJ指定） | 読取可 |
| docs/ai-sdlc/experiment-execution-scope.md | 2026-12-15 | 読取可（比較実験の試験実施範囲の契約） |

指定資料で読めないものはない。旧成果物（`features/` 等）はリポジトリに存在しない。

## 2. 入力対応表

| 入力Path・版・箇所 | 入力IDまたは要点 | 出力Path・章・ID | 処理 | 根拠・理由 |
| --- | --- | --- | --- | --- |
| business_requirements.md 1.2 2〜6章 | 背景、業務目的 OBJ-01〜OBJ-06、現状 CUR-01〜CUR-04、課題 ISS-01〜ISS-07、対象業務 BP-01〜BP-12、対象外 BEX-01〜BEX-17、業務変更 BCH-01〜BCH-09、期待効果 EFF-01〜EFF-06 | docs/requirements/business_requirements.md 2〜6章（同ID） | 既存参照 | テンプレート構造どおりに記載済み。背景・目的・Scope・成功条件を変更しない |
| business_requirements.md 1.2 7章 | 業務ルール BR-01〜BR-19（金額端数・税込計算・数量上限10・在庫・クーポン・返金期限等） | business_requirements.md 7章。機能要件6章・UC詳細の業務ルールが参照 | 既存参照 | 業務ルールの正本。数値は機能要件・UC・データ要件の記載と一致を確認（数量上限10、税率10%、1円未満切り捨て、低在庫5以下） |
| business_requirements.md 1.2 8〜9章 | 関係者 STK-01〜STK-08、要求 SRQ-01〜SRQ-14、業務量 VOL-01〜VOL-11、利用者数 USN-01〜USN-04、業務時間 BH-01〜BH-06、季節性 SEA-01〜SEA-03 | business_requirements.md 8〜9章。業務量はデータ要件6章・非機能要件5章が参照 | 既存参照 | 件数見込み（注文平均100件/日・ピーク400件/日等）はデータ要件DCN-01と一致 |
| business_requirements.md 1.2 10章 BCN-02 | 模擬決済は実出荷を伴わない稼働確認に限る（本番相当でも適用） | business_requirements.md 10章 BCN-02。UI要件UI-44、外部IF要件IFR-001、Steering 4章・6.1、索引冒頭 | 既存参照 | 今回の利用範囲の正本。全成果物の適用条件として参照済み |
| business_requirements.md 1.2 10章 | 前提・制約 BCN-01、BCN-03〜BCN-09 | business_requirements.md 10章 | 既存参照 | 変更なし |
| business_requirements.md 1.2 11章 | BOQ-01〜BOQ-04、BOQ-06、BOQ-07（BOQ-05は欠番） | business_requirements.md 11章（状態：未着手） | 未決 | すべて後続フェーズ事項。本リリースの業務は確定済みと明記。ASM-REQ-002で仮決め |
| functional_requirements.md 1.2 2.3 | 対象外機能 OOS-01〜OOS-16 | functional_requirements.md 2.3。Steering 7章 | 対象外 | FR IDではない対象外事項。expected-fr.txtに含めない（ファイル冒頭コメントに理由記載） |
| functional_requirements.md 1.2 3章 | 利用者区分 ACT-001〜ACT-005 | functional_requirements.md 3章、use-case-user-story-index.md 2章 | 重複整理 | 同一ID・名称・説明で整合。定義は機能要件3章、Actorと要求の関連は一覧2章 |
| functional_requirements.md 1.2 4章 | 機能一覧 FR-001〜FR-004、FR-010〜FR-012、FR-020〜FR-026、FR-030〜FR-034、FR-040〜FR-045、FR-060（26件、優先度：必須25件・推奨1件 FR-004） | functional_requirements.md 4章、requirements.md「機能要件」、expected-fr.txt、test-execution-scope.json | 既存参照 | 26件すべて6章詳細・5章権限・UC関連あり。expected-fr.txtと完全一致（差分0件）。EXCLUDE対象なし |
| functional_requirements.md 1.2 5章 | 権限表、条件付き権限 PRM-01 | functional_requirements.md 5章 | 既存参照 | 全26機能×Actorの権限が定義済み |
| functional_requirements.md 1.2 6章 | 各FRの基本情報・事前条件・入力・処理・出力・事後条件・例外 E-nnn-nn・検索・排他 | functional_requirements.md 6.1〜6.26 | 既存参照 | テンプレート6.1ブロック（6.x.1〜6.x.9）を全FRで保持 |
| functional_requirements.md 1.2 7〜10章 | 共通機能 CMN-01〜CMN-39、状態遷移 ST-PO-01〜06・ST-CART-01〜02、エラー種別 ERR-01〜ERR-08、メッセージ MSG-01〜MSG-07 | functional_requirements.md 7〜10章 | 既存参照 | 受領済みPJ指定2.1のHTTP Status MappingはERR-01〜ERR-08を参照しており整合 |
| functional_requirements.md 1.2 11〜12章 | 前提・制約 FCN-01〜FCN-11、未決 FOQ-01 | functional_requirements.md 11〜12章 | 未決 | FOQ-01（在庫補充の反映手段）は後続フェーズ。本リリースFRに影響しないと明記。ASM-REQ-002 |
| non_functional_requirements.md 1.3 4〜11章 | NFR-AV-01〜12（AV-06欠番）、NFR-PF-01〜17、NFR-OM-01〜19（OM-07・OM-12欠番）、NFR-MG-01〜08、NFR-SC-01〜29、NFR-US-01〜10、NFR-EN-01〜13、NFR-LG-01〜10（計115件） | non_functional_requirements.md 4〜11章、requirements.md「非機能要件」、test-execution-scope.json | 既存参照 | 115件すべてが索引・scope JSONに1回ずつ存在（差分0件）。代表項目の非該当は理由付き「該当なし」（例：NFR-SC-14、NFR-SC-27） |
| non_functional_requirements.md 1.3 6章・8章・12章 | 監視 MON-01〜10、ログ LOG-01〜07、脆弱性 VUL-01〜13、環境 ENV-01〜02、検証データ VDC-01〜06、差異 DIF-01〜09 | non_functional_requirements.md 同章 | 既存参照 | ENV-01が本比較実験の実行環境。本番（ENV-02）の測定は運用時に測定と明記 |
| non_functional_requirements.md 1.3 13〜14章 | 前提・制約 NCN-01〜10、未決 NOQ-01〜NOQ-07 | non_functional_requirements.md 13〜14章 | 未決 | 全件が本番基盤・運用体制・後続フェーズ事項。本リリースの実装に影響しないと明記。ASM-REQ-002、ASM-REQ-003 |
| non_functional_requirements.md 1.3 0.1改訂履歴 | 1.2行と1.3行の間の空行で表が分断 | non_functional_requirements.md 0.1（未修正） | 矛盾 | 表示上の分断のみで要求内容に影響なし。NFR文書はscope正本のsourceでありRun開始時にscope sha256が固定済みのため本Runでは修正せず、change_request CR-REQ-001で返す |
| data_requirements.md 1.3 2.1 | DR-001〜DR-015 の意味・説明に関連FRの記載なし | data_requirements.md 1.4 2.1（DR-001〜DR-015 の意味・説明に「関連FR」を追記） | 再配置 | テンプレート記入ガイド「2.1の各データ行の意味・説明に対応する既存FRを明記する」への対応。関連FRは同書9.1 UPD-01〜33・9.2 REF-01〜29と機能要件6章の処理内容・出力から転記（推測による追加なし）。RES-REQ-001 |
| data_requirements.md 1.3 2.2〜11章 | 関連 REL-01〜18、項目 D-01-01〜D-15-06、コード CD-01〜CD-08、品質 DQ-01〜50、機密 CLS-01〜04・PI-01〜10、保存 RET-01〜15、更新 UPD-01〜33・DEL-01〜05、参照 REF-01〜29、初期データ INI-01〜08、前提 DCN-01〜15 | data_requirements.md 同章 | 既存参照 | 論理型・桁・値域・保持期間・削除後の参照/復元/消去条件が記載済み。運用ログは非機能要件で扱うと1.2に明記 |
| data_requirements.md 1.3 12章 | DOQ-01〜DOQ-03 | data_requirements.md 12章 | 未決 | 退会・訂正・保存期間の起算日。本リリースの実装に影響しないと明記。ASM-REQ-002 |
| external_interface_requirements.md 1.3 1〜4章 | 連携全体 OVW-01〜04、連携先 EXT-01（決済サービス（模擬））、IFR-001 決済要求（売上確定）（関連FR: FR-031） | external_interface_requirements.md 1〜4章 | 既存参照 | IFR主IDは正規形式。連携目的欄に関連FR記載済み。方式は「設計で決定」 |
| external_interface_requirements.md 1.3 5〜8章 | IF-01-TRG/DAT/PRT/FMT/SEC/PRF/EXC/CON/SUP/TST/TDT、責任分界 RSP-01〜08、運用 OPS-01〜04、前提 XCN-01〜09 | external_interface_requirements.md 5〜8章 | 既存参照 | 模擬機能のため連携先指定のない項目は「指定なし」と根拠を記載済み |
| external_interface_requirements.md 1.3 9章 | XOQ-01〜XOQ-06 | external_interface_requirements.md 9章 | 未決 | 実決済サービス選定後の事項。本リリースの実装に影響しないと明記。ASM-REQ-002 |
| ui_report_requirements.md 1.2 2〜5章 | 共通UI UI-01〜UI-44、画面 SCR-001〜SCR-010・SCR-101〜SCR-103・SCR-901（14画面）、遷移、画面別要件 | ui_report_requirements.md 2〜5章 | 既存参照 | UI-44（検証用途の明示）は全画面適用。配置・UI部品は設計へ（DH-08） |
| ui_report_requirements.md 1.2 6〜8章 | 帳票・メール通知 | ui_report_requirements.md 6〜8章（該当なし） | 対象外 | 帳票・メールは本リリース対象外（SOQ-03・SOQ-04で後続検討） |
| ui_report_requirements.md 1.2 9〜10章 | 前提 SCN-01〜SCN-11、未決 SOQ-01〜SOQ-05 | ui_report_requirements.md 9〜10章 | 未決 | 後続フェーズ事項。本リリースの要件に影響しないと明記。ASM-REQ-002 |
| glossary.md 1.3 3〜5章 | TERM-001〜TERM-057（55件。TERM-042・TERM-047は廃止）、表記ルール TERM-RULE-001〜006、変更履歴 TCH-01〜06 | glossary.md 3〜5章 | 既存参照 | 廃止IDは再利用しない |
| glossary.md 1.3 TCH-01 / provided-project-constraints.md 2.1・2.3.1 | 用語「認証トークン」は用語集で廃止（TERM-056「ログイン状態を示す情報」）。受領済みPJ指定はAPI表現として `Authorization: Bearer <token>`・認証トークンを指定 | 要件本文はTERM-056を維持。受領済みPJ指定はAPI表現の制約として設計へ引継ぎ（DH-05） | 矛盾 | 要求の意味（推測困難な128ビット以上相当の値、24時間、ログアウトで無効、NFR-SC-08）は一致し、表記層が異なるだけ。RES-REQ-007で解決 |
| use-case-user-story-index.md 1.3 2〜5章 | Actor ACT-001〜005、US-001〜US-020、UC-001〜UC-013、関連付け確認 REF-001〜003 | use-case-user-story-index.md 2〜5章 | 既存参照 | 関連Requirement IDはすべて実在（機械照合）。全26FRがいずれかのUCに関連。全USに関連UC、全UCに関連USあり |
| use-case-user-story-index.md 1.3 6〜7章 | 前提・未決：該当なし | use-case-user-story-index.md 6〜7章 | 既存参照 | 一覧上で要求対応が未確定のセルはない |
| use-cases/UC-001〜UC-013 1.3 | フロー、業務ルール BR-UC-nnn-nn、AC-UC-nnn-nnn（計240件）、Pass/Fail Rule、Evidence | docs/requirements/use-cases/UC-001.md〜UC-013.md | 既存参照 | ACの正本。AC欠番（UC-003:020、UC-004:026、UC-005:028、UC-006:029・030、UC-007:017、UC-008:014、UC-010:012、UC-011:021）とBR-UC欠番は各UC内に削除理由（NFRへ移管）を記録済み。再利用しない |
| requirements_quality_checklist.md 1.5 | 人レビュー未実施（QC-001〜QC-024 BLOCKED、ISSUE-REVIEW-001） | requirements_quality_checklist.md 1.6 | 既存参照 | 判定は変更しない。改訂履歴表の空行による分断を修正し、3章のデータ要件の版を1.4へ整合（RES-REQ-004） |
| requirements.md | 全文書・全UC・Steering・expected-fr・scope JSONへのリンク、FR 26件、NFR 115件 | docs/requirements/requirements.md | 既存参照 | 構造検証PASS。ID一覧にUS/UC/ACの混在なし。変更不要 |
| expected-fr.txt | FR 26件（EXCLUDEなし） | docs/requirements/expected-fr.txt | 既存参照 | 機能要件4章の全FRと一致（RES-REQ-005）。Trace Map等からの逆生成ではない。変更なし |
| test-execution-scope-policy.json | scope_id、sources、verification_overrides（実在NFR IDのみ） | docs/requirements/test-execution-scope-policy.json | 既存参照 | `execution_scope.py validate` PASS。変更なし |
| test-execution-scope.json | 141要件のcategories（FUNCTIONAL 69、OPERATIONS_MEASUREMENT 48、FUTURE_OPERATIONS 23、STATIC_QUALITY 20、NOT_APPLICABLE 11、PERFORMANCE 9、STATIC_SECURITY 9、DYNAMIC_SECURITY 7、ENDURANCE 4、LOAD 4。1要件に複数観点あり） | docs/requirements/test-execution-scope.json | 既存参照 | `build` で再生成したsha256が既存と同一（8a9759d1…4277）。`validate` PASS。既存scopeを維持（RES-REQ-006） |
| project-ai-steering.md 1.4 2.2 | Glossary参照の範囲「TERM-001〜TERM-053」 | project-ai-steering.md 1.5 2.2 | 矛盾 | 用語集の実在範囲はTERM-001〜TERM-057（TERM-042・047廃止）。参照記載を修正（RES-REQ-002） |
| project-ai-steering.md 1.4 3〜7章 | 技術指定（Python 3.12、Django 5.2 LTS、DRF 3.15以上、PostgreSQL 16、Docker Compose app・db、pytest＋pytest-django、ruff）、配置、ネットワーク、外部MOCK、禁止事項 | project-ai-steering.md 1.5 3〜7章 | 既存参照 | 指定元（NFR-EN-01/02/03/09/11、NFR-OM-06、受領Steering）付き。設計判断の先取りなし。scope_id・completion_basisを3章の参照文に追記 |
| project-ai-steering.md 1.4 8.1 | OQ-PJ-001〜003 の状態が「対象外（本比較実験）」（テンプレート区分外） | project-ai-steering.md 1.5 8.1 | 重複整理 | テンプレートの状態区分 N/A に整合し、確認先に既存の未決ID（NOQ-01、BOQ-01・XOQ-01〜05、NOQ-04）を明記（RES-REQ-003） |
| project-ai-steering.md 1.4 8.2 | 2026-12-15の変更記録が表外の箇条書き | project-ai-steering.md 1.5 8.2 | 再配置 | Change Notes表の行へ移設し、本工程の変更行を追加（RES-REQ-003） |
| provided-project-constraints.md 2.1 | API Style（REST/JSON、/api・/api/admin）、X-Request-ID、日時ISO 8601+09:00、Error Response形式、Pagination（page、page_size 20/50）、Bearer認証、金額整数円、成功ステータス、HTTP Status Mapping | 設計引継ぎ DH-01、DH-02、DH-05（本書5章）。Steering 5章・6.2から本資料を参照 | 設計引継ぎ | 受領済みPJ指定。要件本文（FR/NFR/UC）は実装非依存のまま維持し、API物理表現はArchitectureで具体化。page_size 20/50はFR-011・FR-032・FR-041（20件）、FR-040（50件）、NFR-PF-08（50件以下）と一致 |
| provided-project-constraints.md 2.2 | エラー判定順序、エラー時の無変更（FR-031否認・連携エラー時の決済記録、FR-002失敗時の監査ログを除く）、模擬決済の応答待ち10秒・自動再送なし、同時実行の逐次等価性、ログ必須項目・禁止項目・JSON Lines・保管90日、監査ログ1年、監視指標 | 設計引継ぎ DH-02、DH-04、DH-06、DH-07。正本はFR 6・10章、NFR-OM-01〜03、NFR-SC-06、IFR-001、MON-01〜10 | 設計引継ぎ | 要件側の数値（10秒、90日、1年、1.0秒/2.0秒）と一致。監視は本番運用時の設定で検証環境は対象外（FUTURE_OPERATIONS） |
| provided-project-constraints.md 2.3 | 認証・認可・ネットワーク・秘密情報管理、PostgreSQL 16（db、5432）、トランザクション境界（FR-030/031/034/043/044/045/060）、情報区分CLS-01〜04、保存期間 | 設計引継ぎ DH-03、DH-05。正本はNFR-SC-01〜09、data_requirements.md 7〜8章 | 設計引継ぎ | 要件と一致（無操作30分、24時間、128ビット以上、TLS 1.2以上、7年保存） |
| provided-project-constraints.md 2.4 | 実行・試験コマンド（docker compose build/up -d、migrate、load_initial_data --reset、ruff check、run_scoped_tests.py unit/integration） | 設計引継ぎ DH-09、DH-11、DH-12。Steering 4章は本資料を参照（コマンド本文をSteeringへ複製しない） | 設計引継ぎ | 受領済み指定を保持。具体的なBuild/Test手順はSteeringで新規決定しない |
| provided-project-constraints.md 2.5 | 決済サービスMOCK（MOCK-＋英数字16桁、DECLINED、1秒以内、応答待ち10秒、自動再送なし）、外部接続なし、他システム連携なし | external_interface_requirements.md IFR-001・IF-01-*、Steering 6.1。設計引継ぎ DH-07 | 既存参照 | 外部IF要件・Steeringと一致 |
| docs/ai-sdlc/experiment-execution-scope.md | 実施：機能・静的品質/セキュリティ・機能セキュリティ・トレーサビリティ。対象外：性能・負荷・耐久・運用系実測（ケース設計は全件） | test-execution-scope.json、Steering 3章、requirements.md冒頭、non_functional_requirements.md 1章 | 既存参照 | build/validateコマンドを実行しPASS。要件ID・目標値は維持。除外は要件削除・達成を意味しない |
| Orchestrator依頼（2026-12-16） | 人レビューは実施しない。確認事項は仮決めで進める | 本書4章 ASM-REQ-001〜ASM-REQ-004、requirements_quality_checklist.md（未実施のまま） | 未決 | 仮決めの内容・理由・影響・確認先を記録。数値・Actor・ACは新規確定しない |

## 3. 双方向確認

| 確認 | 結果 | 内容 |
| --- | --- | --- |
| 入力→出力（取りこぼし） | OK | 全入力ファイルの全章・主ID系列を2章の対応表へ割り当てた。主ID（FR 26、NFR 115、DR 15、IFR 1、SCR 14、ACT 5、US 20、UC 13、AC 240、TERM 55）の件数は入力と出力で同一 |
| 出力→入力（出典のない追加） | OK | 本工程の追加はDR主行の関連FR（同書9.1/9.2・機能要件6章からの転記）、Steeringの参照範囲・状態区分・変更記録、チェックリストの表整形・版整合のみ。新規の要求・数値・Actor・ACの追加なし |
| ID保持 | OK | 既存ID・数値・優先度・UC/ACは改変なし。欠番（BOQ-05、NFR-AV-06、NFR-OM-07・12、AC欠番、BR-UC欠番、TERM-042・047）は再利用しない |
| FR網羅 | OK | 機能要件4章26件＝expected-fr.txt 26件＝requirements.md 26件＝scope JSON FR 26件。全FRが6章詳細・5章権限・UC関連を持つ |
| NFR網羅 | OK | 非機能要件表115件＝requirements.md 115件＝scope JSON NFR 115件（重複0件） |
| 生プレースホルダー・空欄 | OK | 全成果物で `{{ }}`・TBD・TODO・空セルなし（空セル検出はデータ要件2.2のmermaid ER図記法のみで表ではない） |
| 表構造 | 1件残存 | non_functional_requirements.md 0.1改訂履歴の空行による分断（CR-REQ-001）。他の分断はチェックリストで修正済み |

## 4. RESOLVED／ASSUMPTION／BLOCKED

### 4.1 RESOLVED

| ID | 内容 | 出典・解決内容 | 影響 |
| --- | --- | --- | --- |
| RES-REQ-001 | DR-001〜DR-015 の意味・説明に関連FRがない（データ要件テンプレート記入ガイド違反） | data_requirements.md 9.1 UPD・9.2 REF・機能要件6章の明示記載から関連FRを転記し版1.4へ | データ・機能のトレース。値域・ID・件数は変更なし |
| RES-REQ-002 | SteeringのGlossary参照範囲（TERM-001〜053）が用語集の実在範囲（〜057）と不一致 | glossary.md 3章・5章（TCH-04〜06でTERM-054〜057追加）に合わせてSteering 2.2を修正 | 参照整合のみ |
| RES-REQ-003 | Steering 8.1の状態値がテンプレート区分外、8.2の変更記録が表外 | テンプレート（OPEN/RESOLVED/N/A）に合わせN/Aへ。表外記載を表行へ移設 | 構造整合のみ。前提・制約の内容は不変 |
| RES-REQ-004 | チェックリスト改訂履歴表の空行分断、3章のデータ要件版が旧版 | 表を連結し、データ要件1.4へ整合。人レビュー判定（BLOCKED 24件）は維持 | 人レビュー記録の内容は不変 |
| RES-REQ-005 | expected-fr.txt と機能要件正本の照合 | 機能要件4章26件と完全一致。OOS-01〜16はFR IDではなく対象外事項のため列挙対象外（ファイル冒頭コメントに記載済み） | 変更なし |
| RES-REQ-006 | test-execution-scope.json の妥当性 | `build` 再生成でsha256不変、`validate` PASS。Recorder固定値と一致 | 既存scopeを維持 |
| RES-REQ-007 | 「認証トークン」（受領済みPJ指定）と用語集の廃止語（TERM-042→TERM-056） | 要件本文はTERM-056を使用し、受領済みPJ指定のBearerトークンはTERM-056のAPI表現として設計で扱う。要求値（NFR-SC-08）は一致 | 用語・文書の変更なし。設計引継ぎDH-05 |
| RES-REQ-008 | UC内のAC・BR-UC欠番 | 各UCに削除理由（応答時間・処理能力をNFR-PF-01/02/04へ移管）が記録済み | 再利用禁止を確認。変更なし |

### 4.2 ASSUMPTION（仮決め）

| ID | 仮定 | 理由 | 影響 | 確認先 |
| --- | --- | --- | --- | --- |
| ASM-REQ-001 | commit c2c3c14 で格納された要件一式（本工程の整合修正を含む）を、本比較実験の実装・試験の基準とする。人レビューは未実施のまま後続へ渡し、チェックリストは BLOCKED（未実施）を維持する | ユーザーが人レビューを実施しないと指示。チェックリスト1.2に「追加人承認Gateではない」と明記済み | 要件品質は人により保証されていない。Agentの品質・トレーサビリティ検査で補う | MiniCommerce 要件定義チーム、EC事業責任者（取締役）（将来の人レビュー時） |
| ASM-REQ-002 | 後続フェーズの未決事項（BOQ-01〜04・06・07、FOQ-01、DOQ-01〜03、XOQ-01〜06、NOQ-01〜07、SOQ-01〜05、OQ-PJ-001〜003）は本リリースでは確定済みの現行条件で進める：決済はMOCKのみ、返金は本システム外（記録機能なし）、退会・訂正・在庫補充・帳票・メール・スマートフォン専用画面の機能なし、本番基盤に依存しない | 各文書が「本リリースの実装には影響しない」と明記し、BCN-02・OOS系列で対象外が定義済み | 実装対象FR26件は変わらない。将来の本番受入・商用化時に別途確認が必要 | 各未決IDの担当（EC事業責任者、EC運営担当、システム運用担当） |
| ASM-REQ-003 | NOQ-01・NOQ-06（期限2026-12-25）は回答待ちにせず、アプリケーションでは送信元単位のリクエスト数制限を行わない（NFR-SC-27 該当なし）、本番の基盤固有機能に依存しない（NFR-EN-03）とする | 期限前で未回答。NFR-SC-27・NFR-EN-03に本リリースの扱いが既に記載済み | 本番基盤選定後に追加要件が出る可能性。scopeではNOT_APPLICABLE/FUTURE_OPERATIONS扱い | システム運用担当（情報システム課） |
| ASM-REQ-004 | 受領済みPJ指定（API表現・ログ項目・コマンド）は要件の変更ではなく後続工程が従う制約として扱い、未記載のエンドポイント・APIエラーコード・context詳細は既存FR/UC/ACの範囲でArchitectureが決める | 受領済みPJ指定1章に「後続工程で具体化」と明記 | API設計の自由度。要件・ACは変更しない | SDLC Orchestrator（Architecture工程） |

### 4.3 BLOCKED

なし。重要な振る舞い・権限・合否条件・Scopeの未確定・矛盾は検出されなかった。人レビュー未実施（ISSUE-REVIEW-001）はチェックリスト上のBLOCKEDとして記録を維持するが、本比較実験の工程Gateではない（ASM-REQ-001）。

## 5. 設計引継ぎ（Architecture/ADDRへ委ねる事項）

| ID | 委ねる事項 | 根拠要件ID | 出典 | 対象 |
| --- | --- | --- | --- | --- |
| DH-01 | Web APIのエンドポイント・要求/応答項目の具体化（REST/JSON、/api・/api/admin、成功ステータス、ページング応答形式、FR-010は全件配列） | FR-001〜FR-045、NFR-PF-08 | provided-project-constraints.md 2.1、functional_requirements.md 6章 | API設計 |
| DH-02 | APIエラーコード名・context詳細・HTTPステータス対応・複数エラー時の判定順序の実現 | ERR-01〜ERR-08、各FRのE-nnn-nn、MSG-01〜07、NFR-SC-10 | provided-project-constraints.md 2.1・2.2.1、functional_requirements.md 6・10章 | API・エラー処理設計 |
| DH-03 | 論理データの物理設計（テーブル・制約・インデックス）、トランザクション境界の実現、コード値の物理表現 | DR-001〜DR-015、CD-01〜CD-08、DQ-01〜50、UPD-01〜33、FR-030・031・034・043・044・045・060 | data_requirements.md、provided-project-constraints.md 2.3.2 | データ設計 |
| DH-04 | 同時更新・二重送信の排他方式（在庫0未満禁止、承認決済1注文1件、同一カート二重送信で注文1件、利用中カート1件） | UPD-08・09・11・14・20・21・28、CMN（排他）、NFR-PF-07、NFR-US-10 | data_requirements.md 9.1、functional_requirements.md 6.x.9・7章 | 業務ロジック設計 |
| DH-05 | 認証・セッションの実現（Bearerトークン＝TERM-056のAPI表現、128ビット以上・24時間・ログアウト無効化、画面セッション無操作30分・HttpOnly/Secure、パスワードのソルト付き一方向ハッシュ、CSRF・エスケープ、サーバー側認可） | FR-002〜FR-004、NFR-SC-01・03・04・05・08・09・18・19、PRM-01 | provided-project-constraints.md 2.1・2.3.1、glossary.md TERM-056 | セキュリティ設計 |
| DH-06 | アプリケーションログ（JSON Lines、必須項目、禁止項目、X-Request-ID引継ぎ）と監査ログ（DR-015、CD-07）の出力方式 | NFR-OM-01〜03、NFR-SC-06、NFR-SC-22、LOG-01〜07、DR-015 | provided-project-constraints.md 2.2.2 | ログ設計 |
| DH-07 | 決済サービス（模擬）の内部実装、応答待ち10秒・自動再送なし、試験用の遅延・接続不可・応答不正の再現手段、現在日時の設定手段 | IFR-001、IF-01-EXC-01〜06、FR-031、NFR-OM-06 | external_interface_requirements.md 5章、provided-project-constraints.md 2.5 | 外部IF・試験容易性設計 |
| DH-08 | 画面の配置・UI部品・テンプレート構成（Djangoテンプレート、外部CDN不使用）、UI-44の常時表示の実現 | SCR-001〜SCR-901、UI-01〜UI-44、NFR-US-01〜10、NFR-EN-05 | ui_report_requirements.md、Steering 3章 | 画面設計 |
| DH-09 | 初期データ一括投入の定義ファイル形式・管理コマンド・--reset の実現と監査ログ記録 | FR-060、NFR-OM-04、NFR-OM-13、INI-01〜08、DCN-08、UPD-33 | provided-project-constraints.md 2.4、data_requirements.md 10章 | 運用機能設計 |
| DH-10 | app/配下の単一Djangoプロジェクト内のモジュール分割・依存方向（画面とAPIで業務ルールを共有） | FR-026、NFR-EN-01・09 | Steering 4・5章 | アーキテクチャ |
| DH-11 | 試験計画：全FR/NFRのscope categoriesごとのケース設計（性能・負荷・耐久・運用実測はEXCLUDEDとして設計のみ）、run_scoped_tests.pyによる実施対象の実行 | 全FR 26件、全NFR 115件 | test-execution-scope.json、experiment-execution-scope.md、provided-project-constraints.md 2.4 | Unit/Integration工程 |
| DH-12 | 静的品質・静的セキュリティ検査（ruff指摘0件、依存ライブラリ脆弱性、秘密情報の非格納、.env.example） | NFR-EN-11、NFR-SC-07、NFR-SC-11、NFR-SC-21、VUL-01〜13 | non_functional_requirements.md 8・10章、provided-project-constraints.md 2.3.1・2.4 | 品質/セキュリティレビュー |

## 6. 変更要求（change_requests）

| ID | 対象 | 現状 | 提案 | 理由 |
| --- | --- | --- | --- | --- |
| CR-REQ-001 | docs/requirements/non_functional_requirements.md 0.1 改訂履歴 | 1.2行と1.3行の間に空行があり表が分断 | 空行を削除して1つの表にする（内容変更なし）。次にscope正本を再生成できる時点（新しい実験コピー）で実施し、`execution_scope.py build/validate` を再実行する | NFR文書はscope正本のsourceで、本RunのRecorderがscope sha256を開始時に固定済み。本Run内で変更すると固定scopeと不一致になる |

## 7. 検証実行記録

| コマンド（リポジトリルート） | 終了コード | 結果 |
| --- | --- | --- |
| `python .github/skills/requirements/scripts/validate_requirements_structure.py`（修正前） | 0 | [PASS] Requirements structure is valid |
| `python .github/execution_scope.py validate --repo-root .`（修正前） | 0 | [PASS] FUNCTIONAL_STATIC_20261215 |
| `python .github/execution_scope.py build --repo-root .` | 0 | [PASS] FUNCTIONAL_STATIC_20261215。再生成前後のsha256同一（8a9759d1…4277） |
| `python .github/execution_scope.py validate --repo-root .`（修正後） | 0 | [PASS] FUNCTIONAL_STATIC_20261215 |
| `python .github/skills/requirements/scripts/validate_requirements_structure.py`（修正後） | 0 | [PASS] Requirements structure is valid（7章の最終結果を参照） |

構造検証PASSは意味の妥当性・出典の十分性・人レビュー完了を示さない。完了はEXPERIMENT_EXECUTION_TARGETS内の要件定義工程の作業完了であり、全NFR達成・本番受入を意味しない。
