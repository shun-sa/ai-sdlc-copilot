---
name: quality-review
description: >
  Requirements、Architecture、Implementation、
  Unit Test、Integration Test成果物を対象として、
  構造チェックでは判定できない意味的品質をレビューするSkill。
  Requirementとの整合性、設計妥当性、実装の過不足、
  Testの有効性、工程間の意味的矛盾を評価する。
user-invocable: false
disable-model-invocation: false
---

## 比較実験の試験実施範囲（優先適用）

`docs/requirements/test-execution-scope-policy.json` で本モードを指定した場合、`docs/ai-sdlc/experiment-execution-scope.md` の契約を優先する。性能・耐久・負荷・運用系の実測は全要件のケース設計・トレースを残して実施対象外とし、結果はEXCLUDED（実行なし）で記録する。機能・静的品質／セキュリティ・トレーサビリティを維持する。NFR分類名による一括除外をしない。本文・例の全件実施／全スイート／full_suiteは「全実施対象」を意味し、対象外の長時間fixture・大規模データ準備を開始条件にしない。

プロジェクト用policyと生成scope JSONがない他実験では除外モードを有効にしない。今回の業務要件・Steering・個別NFR IDを共通Agentへ持ち込まない。Requirementsはプロジェクト用policyと要件からscopeを生成・検証し、Unit／Integrationは計画の各ケースにcategory・basis_requirement_id・reasonを追加する。実施対象だけを `.github/run_scoped_tests.py` の明示ノード／実検査コマンドで実行する。除外ケースを収集するpytest全体実行は禁止。修正前の初回round=1後と完了時の項目表JSONに全計画PASS率・実施対象PASS率・除外数を記録する。途中の除外変更・初回結果の上書きは禁止。

品質／セキュリティ報告・試験証跡・Agent返却には共通のexecution_scope参照を含める。Integration証跡はRunnerのcase_results・execution_summaryをそのまま保持する。対象外をAUTOMATION_BLOCKEDや修正失敗にせず、対象内の不合格・未実施は既存のGateと原因別3回修正を継続する。完了はEXPERIMENT_EXECUTION_TARGETS内の完了と明示し、全NFR達成としない。既存の工程条件・ID・参照表・親子Agent返却・人レビュー記録・受入データ隔離は維持する。



# Purpose

このSkillは、
SDLC成果物の意味的品質を
独立してレビューするために使用します。

成果物を修正するSkillではありません。


# Policy

以下を唯一の合否基準として使用してください。

`.github/skills/quality-review/policy/quality-review-policy.yaml`


# Criteria

以下のDirectoryから、
Policyで指定されたすべてのCriterionを読み込んでください。

`.github/skills/quality-review/criteria/`

Criterionの追加・削除によって
Review観点を変更できる構造とします。


# Output

以下を生成してください。

`reports/quality-review/quality-review-report.json`

`reports/quality-review/quality-review-report.md`


# Procedure

## Step 1. Audit Scopeを確認する

以下のいずれかを取得してください。

- REQUIREMENTS
- ARCHITECTURE
- ADDR
- IMPLEMENTATION
- UNIT_TEST
- INTEGRATION_TEST
- FULL


## Step 2. Policyを読み込む

`quality-review-policy.yaml`

を読み込みます。


## Step 3. Criteriaを読み込む

Policyで指定されたPatternに一致する
Criterionをすべて読み込んでください。


## Step 4. Requirementsを読み込む

以下を読み込んでください。

`docs/requirements/requirements.md`

`docs/requirements/features/`

Requirementsを
Expected BehaviorのSource of Truthとして扱います。


## Step 5. Requirements Qualityを評価する

ScopeがREQUIREMENTS以上の場合、
Requirements Criterionを評価してください。


## Step 6. ADRを読み込む

新ワークフローではFINAL設計manifest、設計書、実装タスク、`docs/addr/` のACTIVE ADDRも読む。
共通Instructionsの設計判断契約に従い、旧ADRのみという読み方をしない。
ARCHITECTUREでは現在の設計資料とADDRへの引渡し品質を、ADDRでは新しい重要判断と全体整合を検査する。
ADDRではACTIVEは実装引渡しGate前の監査候補。IMPLEMENTATION以降では有効な実装引渡しGateを要求する。
新しい簡潔ADDRは1章の決定・3章の理由、必要時の4章の制約・5章の共有境界を確認する。
2章の既存参照表から要件・設計・TASKとの整合を確認する。比較表やDD/INV/ASM表の追加出力を強制しない。
旧9章ADDRは従来どおり4章を判断根拠、5〜6章を差分、7章をGuardrailとして確認し、既存IDを維持する。
どちらも重要判断の必要性、現実的な選択肢の検討と採否理由、後続AIが守る拘束を意味的に検査する。
Architectureの整合性分析資料は読取り専用とし、独立検査結果を既存quality-review-reportへ記録する。
Producerの分析を独立PASSの代替にせず、同じ分析文書を上書き・複製しない。
ARCHITECTUREのJSON Reportへsource_baseline_sha256としてFINAL manifestのSHA-256を記録する。
ADDRのJSON Reportはreports/addr/implementation-handoff.jsonのSHA-256へ結び付ける。
重要判断不備はADDR_QUALITY_ISSUE→ADDR、設計資料不備はARCHITECTURE_QUALITY_ISSUE→ARCHITECTUREへ戻す。

新規判断はdocs/addrの正本ADDRから読み、既存設計資料と組み合わせて検査する。
ARCHITECTUREは設計資料とADDRへの引渡し準備、ADDRは重要判断と全体整合の検査である。
ADDR ScopeのACTIVEはGate前候補。実装以降では実装引渡しGate済みの判断だけを有効とする。
旧docs/adrのAccepted ADRは互換入力として読む。新規ADRのProposed→Accepted操作は要求しない。
SUPERSEDEDや旧Supersededを現在有効な判断として扱わない。


## Step 7. Architecture Qualityを評価する

ScopeがARCHITECTURE以上の場合、
Architecture Criterionを評価してください。


## Step 8. Production Codeを確認する

ScopeがIMPLEMENTATION以上の場合、
Production Codeを読み込んでください。


## Step 9. Implementation Qualityを評価する

Requirementと、
現在のScopeで有効なADRに対して、
実装内容が意味的に妥当か確認してください。

Implementation以降では、
Accepted ADRのみを使用してください。


## Step 10. Unit Testを確認する

ScopeがUNIT_TEST以上の場合、
Unit Test CodeとEvidenceを読み込んでください。


## Step 11. Unit Test Qualityを評価する

Expected Result、
Assertion、
Boundary、
Invalid、
Exception、
Dependency Isolation等を確認します。


## Step 12. Integration Testを確認する

ScopeがINTEGRATION_TEST以上の場合、
Integration Test Case、Code、Evidenceを読み込んでください。


## Step 13. Integration Test Qualityを評価する

Integration Point、
Business Flow、
Error Propagation、
State Transition、
AI INITIAL / GAP_FILL / EXTERNALの意味的妥当性を確認します。


## Step 14. Cross Phase Consistencyを確認する

現在のScopeまでについて、

Requirements
→ ADR
→ Implementation
→ Test

の意味が変化していないか確認してください。


## Step 15. Expected BehaviorのSourceを確認する

Test Expected Resultを
Production Codeから導出していないか確認してください。

Expected Resultは
Requirementsおよび現在のScopeで有効なADRから導出してください。


## Step 16. Scope Expansionを確認する

Requirementや現在のScopeで有効なADRに根拠のない
機能追加・Technology追加・Behavior追加がないか確認してください。


## Step 17. Complexityを確認する

Requirementを満たすために必要なComplexityか確認してください。

明確な理由のない
Over-engineeringをIssueとしてください。


## Step 18. Criteria Resultを決定する

各Criterionを、

- PASS
- NOT_APPLICABLE
- FAIL

のいずれかで評価してください。

NOT_APPLICABLEの場合は
理由を必須としてください。


## Step 19. Issueを作成する

FAILまたは品質上の問題を検出した場合、
Issueを作成してください。


## Step 20. Root Causeを特定する

問題が検出された工程ではなく、
問題が最初に作られた工程を特定してください。


## Step 21. Recommended Routeを決定する

Root Causeに応じて、

- REQUIREMENTS
- ARCHITECTURE
- ADDR
- IMPLEMENTATION
- UNIT_TEST
- INTEGRATION_TEST

を指定してください。


## Step 22. 同一Root Causeを集約する

同一原因による複数Issueは、
必要に応じて集約してください。

影響Artifactは失わないでください。


## Step 23. JSON Reportを生成する

以下へ生成してください。

`reports/quality-review/quality-review-report.json`


## Step 24. Markdown Reportを生成する

以下へ生成してください。

`reports/quality-review/quality-review-report.md`

最低限以下を含めてください。

- Audit Scope
- Criteria Results
- Quality Summary
- Issues
- Evidence
- Recommended Route


## Step 25. Final判定

Policyを使用して判定してください。

Applicable CriterionがFAILの場合、
または未解決Blocking Issueが存在する場合は
PASSとしてはいけません。


# Review Principles

Quality Reviewは
「もっと良くできる」という理由だけで
FAILにしてはいけません。

Requirementを満たしており、
Accepted ADRに従い、
不必要なRiskやComplexityがなく、
TestがBehaviorを十分に確認している場合は
PASSとしてください。


# Do Not Rewrite Requirements

RequirementsのCanonical Structureを
変更提案してはいけません。

Requirement内容自体に問題がある場合のみ
IssueとしてRequirements工程へ返してください。


# Do Not Fix

Issueを発見しても、
このSkill内で成果物を修正してはいけません。

SDLC Orchestratorへ返却してください。


# Completion

以下が完了するまで終了してはいけません。

- Policy読込
- Criteria読込
- Scopeに応じたArtifact確認
- Criteria評価
- Cross Phase確認
- Issue分類
- Root Cause判定
- Recommended Route決定
- JSON Report
- Markdown Report


## 共通DAST契約

`docs/ai-sdlc/unified-dynamic-security.md` を優先適用する。新しい比較条件のTool/Setting/Target/Rerun契約、native再認証、同一Runの実診断／証跡再利用の区別、両PASS率と親返却を維持する。詳細は同文書と共通Runner/Validatorを使用し、独自の診断経路へ置換しない。


## 共通の試験基盤と監査入力

`docs/ai-sdlc/common-test-foundation.md` を優先適用する。実行入力・原本JUnit・機械事実・Agent判断・現在の全正本packetを束縛し、独立検査と研究対象の生成能力・工程差を維持する。
