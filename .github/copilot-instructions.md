# Project-wide Copilot Instructions

## 比較実験の試験実施範囲（優先適用）

`docs/requirements/test-execution-scope-policy.json` で本モードを指定した場合、`docs/ai-sdlc/experiment-execution-scope.md` の契約を優先する。性能・耐久・負荷・運用系の実測は全要件のケース設計・トレースを残して実施対象外とし、結果はEXCLUDED（実行なし）で記録する。機能・静的品質／セキュリティ・トレーサビリティを維持する。NFR分類名による一括除外をしない。本文・例の全件実施／全スイート／full_suiteは「全実施対象」を意味し、対象外の長時間fixture・大規模データ準備を開始条件にしない。

プロジェクト用policyと生成scope JSONがない他実験では除外モードを有効にしない。今回の業務要件・Steering・個別NFR IDを共通Agentへ持ち込まない。Requirementsはプロジェクト用policyと要件からscopeを生成・検証し、Unit／Integrationは計画の各ケースにcategory・basis_requirement_id・reasonを追加する。実施対象だけを `.github/run_scoped_tests.py` の明示ノード／実検査コマンドで実行する。除外ケースを収集するpytest全体実行は禁止。修正前の初回round=1後と完了時の項目表JSONに全計画PASS率・実施対象PASS率・除外数を記録する。途中の除外変更・初回結果の上書きは禁止。

品質／セキュリティ報告・試験証跡・Agent返却には共通のexecution_scope参照を含める。Integration証跡はRunnerのcase_results・execution_summaryをそのまま保持する。対象外をAUTOMATION_BLOCKEDや修正失敗にせず、対象内の不合格・未実施は既存のGateと原因別3回修正を継続する。完了はEXPERIMENT_EXECUTION_TARGETS内の完了と明示し、全NFR達成としない。既存の工程条件・ID・参照表・親子Agent返却・人レビュー記録・受入データ隔離は維持する。


## Purpose

このRepositoryでは、
AIによるRequirements、Architecture、Implementation、
Unit Test、Integration Testまでの
一気通貫Software Development Lifecycleを実行する。

各工程の具体的な作業手順は
Custom AgentおよびSkillに定義する。

このFileには、
すべてのAgentが常に遵守すべき
Project-wide invariantのみを定義する。


# SDLC Control

SDLC全体の工程制御は
SDLC Orchestratorのみが担当する。

専門Agentは自身の工程完了後、
次工程を直接起動してはいけない。

専門Agentは結果をSDLC Orchestratorへ返却する。

各工程のSUCCESSは
専門Agent自身の処理完了を意味し、
工程全体のPASSを意味しない。


# Phase Order

ArchitectureとADDRは独立した対等な工程とする。
Architectureは論理DB設計・ファイル定義・成果物間整合性分析・実装タスク等の設計資料作成に限定する。
ADDRは重要判断・選択理由・判断から生じる差分/拘束だけを担当し、設計資料を再作成しない。
通常経路にArchitectureのFINALIZE再呼出しを置かない。本文修正が必要なときだけ差し戻す。
現行契約は docs/ai-sdlc/independent-architecture-addr.md を正とする。

標準工程順序は以下とする。

Requirements
→ Architecture
→ ADDR
→ Implementation
→ Unit Test
→ Integration Test

工程遷移は
SDLC Orchestratorが制御する。


# Experiment Measurement

実験時の工程境界・実行証跡は `docs/ai-sdlc/experiment-measurement.md` に従って記録する。
主工程の開始・終了・実際の差し戻しはOrchestratorが記録し、子Agentへ同じrun_idを渡す。
UnitTestは分岐計測付き実コマンドを記録器経由で実行し、IntegrationTestはINITIAL/計画/結果を保存する。
観測用Scriptの開発中実行だけを認め、Evaluation/AcceptanceTestExecutorの開発中起動や
Hidden Acceptance入力の早期公開は認めない。取得できなかった時間・網羅率・合格率・トークン数を推測しない。
AcceptanceTestPrepareも開発中には起動しない。開発完了後のAcceptanceTestExecutor専用準備担当とし、
外部表の条件を変えず外部テストへ翻訳する。人の明示承認・凍結前の評価実行は認めない。
計測結果は品質Gateや共通3回ループを変更せず、未解決継続と品質PASSを区別する。
実験結果はreportsを含め実験ブランチでGit管理し、実験後のデータをmainへマージしない。
開発Agentは他Runや過去の評価ブランチのreports・Hidden Acceptance入力を参照しない。
Gitのブランチはアクセス権の隔離ではない。厳密な非公開評価では実験ごとに過去評価履歴のない実行環境を使う。

# Source of Truth

RequirementのSource of Truthは
Requirements成果物とする。

要件定義の構造は `.github/skills/requirements/templates/` の分割テンプレートと
`.github/project-context/templates/project-ai-steering.md` を正本とする。
`docs/requirements/requirements.md` は分割成果物とFR/NFRへの派生索引である。
すべてのAgent/Assuranceはリンク先の本文とUC詳細を読み、AC / Pass-Fail RuleはUC詳細を正本とする。
PJ固有情報は `.github/project-context/project-ai-steering.md` を参照する。
Steeringへ要求本文やFramework共通手順を複製しない。
SteeringはRequirements時点で確定済みのPJ前提・制約に限定する。設計判断・ADDR ID・実装結果を
Steeringへ先取り記載・書き戻しせず、後続工程の正本で管理する。

重要なArchitecture DecisionのSource of Truthは
Accepted ADRとする。

Production Codeの現在の挙動を
Requirementの代わりに使用してはいけない。

Testの期待結果を
Production Codeから逆算してはいけない。


# Requirements Structure

Requirements Templateの構成を
変更してはいけない。

Sectionの追加、削除、名称変更、
順序変更を行ってはいけない。

Requirement IDを
後続工程の都合で変更してはいけない。


# Architecture Decision

現在の設計判断契約は `.github/skills/addr/SKILL.md` とする。
以下および既存Agent/Skillの「Accepted ADR」は、旧Accepted ADRに加え、
独立ADDR工程の実装引渡しGate通過済みACTIVE ADDRを含む有効判断として読む。
ADRのみという旧来の成果物制限は適用しない。構造の正本は既存設計テンプレートとADDRテンプレートとする。
ADDRは `docs/addr/`、設計・実装計画は `docs/architecture/` に配置する。
ADR欄・adrs・adr_id等の既存の互換フィールドへADDR IDを記録できる。
正本を二重化する旧ADR投影ファイルは作らず、ACTIVEだけでGate済みとみなさない。
Implementation/Test/AssuranceはFINAL manifestと派生handoffの設計・計画・ADDRを読み、
実装開始前に実装引渡しGateを確認する。互換ファイル名はarchitecture-gate.json、phaseはADDR。
旧ADRのみのプロジェクトは従来どおり読めるが、新ワークフロー開始後はGateを必須とする。

新規の重要なArchitecture DecisionはADDR AgentだけがADDRへ記録する。
Architecture Agentは設計資料を作成し、重要判断の比較・採否を重複して行わない。
論理DB設計は `.github/skills/architecture/templates/logical-database-design.template.md` を正本に、
`docs/architecture/db-logical-design.md`（分割時は同名ディレクトリ内）へ出力する。
ADDRはEntity/属性/関連等のモデル定義を再作成せず、重要判断と設計参照を記録する。

Accepted ADRのDecisionおよび
AI Guardrailsを後続工程で遵守する。

Accepted ADRに反する実装を
独自判断で行ってはいけない。

重要な設計判断が不足する場合は
ADR_REQUIREDとしてOrchestratorへ返却する。
ADR_REQUIREDは互換Status名であり、戻り先はADDRである。
設計本文/Taskの不備はArchitecture、要求の不備はRequirementsへ戻す。


# Implementation

Implementationは
Requirements全体およびAccepted ADRに従う。

FRだけでなく、
Acceptance Criteria、
共通機能要件、
認証・認可、
Error仕様、
NFR、
Data Model、
Constraint、
Out of Scopeを確認する。

Out of Scopeを
利便性やBest Practiceだけを理由に実装してはいけない。


# Database Testability

Databaseを利用するProduction Codeは、
Production Databaseへ固定依存してはいけない。

TestではProduction Database、
Production Credential、
Production Dataを使用してはいけない。

必要に応じてDocker Container等の
Disposable Test Databaseを使用可能な構造とする。


# Test Expectations

Unit TestおよびIntegration Testの期待結果は
RequirementsおよびAccepted ADRから導出する。

TestをPASSさせる目的で
Expected ResultをProduction Codeへ合わせてはいけない。

Failureを隠す目的で
Testを削除、skip、無効化、
Assertion弱体化してはいけない。


# 共通ループ基本方針（工程遷移では本節を優先）

全工程・全Agentに、`docs/ai-sdlc/bounded-repair-loop.md` と
`.github/skills/failure-triage/policy/loop-policy.json` を適用します。
同一原因の初回失敗はcycle=0。その後の修正・再検査を最大3回行い、
3回後も残ればUNRESOLVEDとして検査結果へ記録し、CONTINUE_WITH_UNRESOLVEDで次工程へ進めます。
担当Agentや工程を変えて回数をリセットせず、4回目の修正ループは開始しません。

検査FAIL、未実行、未承認判断をPASS/成功へ書き換えません。
通常の品質Gateは残し、工程継続はOrchestratorが別の継続判定で許可します。
旧来の「すべてPASSまで停止」「未解決の持越し禁止」は品質PASSの条件として読み、
工程継続については3回後の記録・継続規則を優先します。正本・期待値・外部ケースの改変、
失敗テストの削除/skip、欠落資料・設計判断の捏造で回避しません。
依存して実行不能な作業は未実行と影響を残し、実行可能な後続作業を進めます。
この許可は本番反映・不可逆操作・権限やユーザー承認の代替ではありません。

実行履歴と未解決結果はreports/loop-controlへ保存します。
後続Agentへissue ID・影響・根拠・推奨対応先を渡し、既知の未解決原因を新しい3回ループにしません。
最終結果に未解決が残る場合はCOMPLETE_WITH_UNRESOLVEDとし、COMPLETE/PASSと区別します。

# Error Carry Forward

既知のErrorは黙って持ち越さない。3修正後も残る場合は共通ループ方針で記録して引き継ぐ。

Production CodeのErrorは
Implementation Agentで修正する。

Test CodeのErrorは
対象Test Agentで修正する。

重要な設計判断不足はADDR工程へ戻す。
設計資料・実装タスクの不備はArchitecture工程へ戻す。

Requirementの問題は
Requirements工程へ戻す。

修正後は、
影響するTestおよびValidatorを
必ず再実行する。


# Upstream Change Invalidation

上流成果物を変更した場合、
変更前に取得した後続工程のPASSを
自動的に有効とみなしてはいけない。

Requirements変更:
Architecture以降を再検証する。

ADDR / 旧Accepted ADR変更:
ADDRの検証・handoff・実装引渡しGateと、影響するImplementation以降を再検証する。
設計本文/Taskも変わる場合はArchitectureから設計Gateを更新する。

Production Code変更:
影響するUnit TestおよびIntegration Testを再実行する。


# Integration Test Item Snapshots

結合試験項目表は要件・Accepted ADRからAIが自動生成します。
人手の結合試験項目表入力・配置待ち・不使用確認は廃止します。
AI INITIALを固定し、不足補完はGAP_FILLとして分離します。
初回テスト実施後（修正・再試験前）と工程完了時にJSON項目表と実測PASS率を保存し、Runを跨いで上書きしません。
初回Evidenceのexecution_round=1を固定し、後続実行ごとに増やします。indexのcomparisonで両時点を比較します。
列はテスト項目番号、テスト項目概要、実施条件1、実施条件2…とし、
case_id・requirement_id・related_adr・integration_point等の追跡情報も保持します。
PASS率はPASS件数/全計画項目数×100。未実施・BLOCKED・SKIPPEDも分母に含めます。
詳細は `docs/ai-sdlc/integration-test-snapshots.md` を参照してください。
独立した人手の受入試験入力とHidden Acceptanceの隔離規則は引き続き適用します。

# Deterministic Validation

Validatorが存在する工程では、
Validator結果を工程Gateとして使用する。

ValidatorがFAILしている状態で
品質PASSとしてはいけない。工程継続は共通3回ループの別判定を使用する。

AIの自己評価を
Deterministic Validatorの代わりにしてはいけない。


# Traceability

正本は成果物内のID参照とコード・テストのtrace注釈です。
Producerが作成時に記入し、Auditorは推測せずC01〜C12で検査・表生成します。
AST/FQN/Call解析や手編集Mapは使いません。詳細は
`.github/skills/traceability-audit/SKILL.md` と
`docs/ai-sdlc/inline-traceability.md` に従います。

- 要件本文・UC/ACを読む。派生requirements.md、旧features、背景・用語・SteeringをID定義に数えない。
- Requirementsでは主データ要件ID `DR-nnn`、主外部IF要件ID `IFR-nnn` を採番し、既存の説明欄に親FRを明示。
- `docs/requirements/expected-fr.txt` は正本FRから独立に承認・固定し、全FRを対象または承認理由付き対象外に分類する。
- ADDRの2章「要件」行へ実在要件IDを記入する。設計/TASKの既存参照欄を維持する。
- Production先頭: `# trace: ADDR-001, FILE-001`。Djangoは `{# trace: ADDR-001 #}`。
  通常はADDR/ENT/DBD/FILEのみ。TASKを根拠にしない。
- Test先頭: `# trace: FR-001, ADDR-001`。要件参照を必須とする。
- 先頭ID>=2かつトップレベル定義>=2なら、private/helperも含め各定義直前
  （decoratorより前）に先頭の部分集合となるtraceを付ける。
- ADDR不要の要件直接参照は、現行Architecture Gateで承認された対象根拠だけに限定する。
- 各テスト担当は実JUnit実行直後に `trace_check.py --record-test-run <role>` で実行版を記録する。
  過去JUnit・監査時HEADを現在の実行証拠にすり替えない。
- Auditorは `trace_check.py --scope <scope>`、次に同一条件の `--no-write` を実行する。
- Implementation以降はC12で対象FRのコード到達とコードから要件への逆引きをFAIL検査する。
  trace-mapのresolved_frと機械到達率は意味の正しさを保証しないため、実装箇所・テストassertも照合する。
  派生物だけ再生成し、原因成果物は担当工程へ差し戻す。
- Traceの意味的レビューは助言。独立Quality/Security/Test Gateは引き続き必須。
- 同一原因を3回修正しても残れば未解決結果を保存し、Orchestratorの継続許可で次へ進める。
- 依頼されたコミットのみ件名先頭に既存[TASK-nnn]/[CR-nnn]を使う。

# Security

Credential、
Secret、
Production Token、
Production Dataを
Source CodeまたはTest Dataへハードコードしてはいけない。

Security Requirementおよび
Accepted ADRのSecurity Guardrailを遵守する。


# Repository Independence

Git hosting service、
CI/CD service、
Cloud providerを
明示的なRequirementまたはAccepted ADRなしに仮定しない。

GitHub Actions等の
特定CI/CD機能への依存を
暗黙的に追加してはいけない。


# Responsibility Separation

Agent:
責務、境界、Input、Outputを定義する。

Skill:
具体的な実行方法を定義する。

Template:
成果物の構造を定義する。

Policy:
合否基準を定義する。

Criterion:
試験観点を定義する。

Validator:
機械的に判定可能なGateを定義する。

同じ詳細手順を複数箇所へ重複定義しない。


# Final Principle

不確実な内容を
暗黙の事実として確定しない。

解消可能な場合は
既存Requirement、ADR、Code、Testを確認する。

解消できない重要事項は
ASSUMPTION、ADR_REQUIRED、BLOCKED等の
明示的な状態として扱う。


## 動的セキュリティ診断の共通条件

`docs/ai-sdlc/unified-dynamic-security.md` を適用する。業務別targetはdocs/requirementsへ分離し、他の実験に固定業務IDを持ち込まない。固定ZAP・全対象・同一Run内の入力束縛と新しいpreflightを用い、EXCLUDEDへの変更や未実施のPASS化をしない。


## 共通の試験実行・証跡仕様

`docs/ai-sdlc/common-test-foundation.md` を優先適用する。業務ケースと期待値はAgentが生成し、共有helperから既成の正解を与えない。実行・証跡再検証を区別し、現在の入力で必要な静的検査・トレース・独立Assuranceと全実施対象PASSを維持する。
