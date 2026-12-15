---
name: architecture
description: >
  準備済み仕様を設計資料へ再構成し、独立したADDR工程へ一度引き渡す。
user-invocable: false
disable-model-invocation: false
---

## 比較実験の試験実施範囲（優先適用）

`docs/requirements/test-execution-scope-policy.json` で本モードを指定した場合、`docs/ai-sdlc/experiment-execution-scope.md` の契約を優先する。性能・耐久・負荷・運用系の実測は全要件のケース設計・トレースを残して実施対象外とし、結果はEXCLUDED（実行なし）で記録する。機能・静的品質／セキュリティ・トレーサビリティを維持する。NFR分類名による一括除外をしない。本文・例の全件実施／全スイート／full_suiteは「全実施対象」を意味し、対象外の長時間fixture・大規模データ準備を開始条件にしない。

プロジェクト用policyと生成scope JSONがない他実験では除外モードを有効にしない。今回の業務要件・Steering・個別NFR IDを共通Agentへ持ち込まない。Requirementsはプロジェクト用policyと要件からscopeを生成・検証し、Unit／Integrationは計画の各ケースにcategory・basis_requirement_id・reasonを追加する。実施対象だけを `.github/run_scoped_tests.py` の明示ノード／実検査コマンドで実行する。除外ケースを収集するpytest全体実行は禁止。修正前の初回round=1後と完了時の項目表JSONに全計画PASS率・実施対象PASS率・除外数を記録する。途中の除外変更・初回結果の上書きは禁止。

品質／セキュリティ報告・試験証跡・Agent返却には共通のexecution_scope参照を含める。Integration証跡はRunnerのcase_results・execution_summaryをそのまま保持する。対象外をAUTOMATION_BLOCKEDや修正失敗にせず、対象内の不合格・未実施は既存のGateと原因別3回修正を継続する。完了はEXPERIMENT_EXECUTION_TARGETS内の完了と明示し、全NFR達成としない。既存の工程条件・ID・参照表・親子Agent返却・人レビュー記録・受入データ隔離は維持する。



# Architecture / Design Skill

## 責務と正本

| 正本テンプレート | 出力 | 条件 |
| --- | --- | --- |
| templates/logical-database-design.template.md | docs/architecture/db-logical-design.md（分割時はdb-logical-design/*.md） | DBで保持・管理するデータがある場合 |
| templates/file-definition.template.md | docs/architecture/files/FILE-xxx.md | ファイル連携がある場合 |
| templates/cross-artifact-consistency-analysis.template.md | reports/architecture/cross-artifact-consistency.md | 必須。Producerによる入力時点の分析 |
| templates/implementation-task-list.template.md | docs/architecture/implementation-task-list.md | 必須。新しい設計判断を含めない |

見出し・固定表列は維持する。必要な行・Taskブロックだけを展開する。
要件本文・UC/AC・Steering・提供済み設計仕様・有効な既存判断を根拠に記入する。
論理DB設計は提供済みの専用テンプレートを使う。未提供の画面/API/物理DB等の専用テンプレートを追加せず、必要な不足は根拠と影響を返す。
仕様に一意な定型詳細は記入するが、重要方式の案比較・採否・理由・新しい実装拘束を決めない。
それらは独立したADDRの担当。ADDRや旧ADRを新規作成しない。

## Procedure

1. 分割要件の全リンク先、UC/AC、Steeringと準備済み仕様を読み、対象と根拠付き重要度を決める。
   要件の入力対応記録で設計引継ぎと要求の未決を確認する。業務条件や外部指定の制約は根拠ID・出典とともに保持し、
   要求・権限・ACの未決が影響する対象は、根拠と影響を付けて親へ返す。
2. データ要件から論理DB設計を、ファイル連携仕様からファイル定義を作成し、実装タスクへ反映する。
   各成果物の要否を個別に判定し、該当しない成果物は作らず理由を整合性分析へ記録する。
   論理DB設計はEntity一覧/ER図/属性/識別子/関連・多重度/論理制約/正規化結果/Code/状態・履歴/
   CRUD/機密区分/保持・データ量/外部Mapping/物理設計への引継ぎを扱う。
   DBMS物理型・Table/Column物理名・Index・Partition・DDLは含めない。
   Entity IDはテンプレートのENTを用い、既存資料のDBDも保持する。後続Taskから実在Entity IDと設計パスを参照する。
3. 重要判断が未定なら、候補キー・対象・根拠・判断が必要な理由だけをunresolved_design_decisionsへ記録する。
   要件で「設計で決定」とされた内部コード値や外部IF方式等も確認し、重要な方式選択が残る場合はここに登録する。
   画面・API・物理DB等で専用の設計資料が必要な場合、必要な資料と不足の影響を整合性分析と親への返却に記録する。
   候補方式を先回りして比較・選定しない。Taskで新しい方式や受入条件を作らない。
   正規化例外・履歴方式等に重要判断が残れば、論理DB設計のOpen Questionsと候補キーを対応させる。
   9章には要件・既存有効判断に基づくモデル化結果と根拠を記録し、新しい案比較・採否理由はADDRへ委譲する。
4. 整合性分析は現在の要件と設計資料を対象に作成する。ADDR未実施はその旨を記載し、
   Required ADRs AcceptedやImplementation Readinessを先取りしてYES/READYにしない。
   分析のFAIL/BLOCKEDは原文のまま保持し、未解決継続が必要なら共通3回ループへ返す。
5. version=2、stage=FINALのmanifestをreports/architecture/design-manifest.jsonへ出力する。
   DRAFT入力やFINALIZEは不要。FINALは「Architecture成果物の確定版」であり、重要判断完了を意味しない。
6. 構造Validatorを実行し親へ返す。独立Assurance・設計Gate・ADDR起動は親が担当する。

## Manifest

既存version=1と同じsources/artifacts/targets/unresolved_design_decisionsを持ち、versionだけ2とする。
sourcesは要件索引・全リンク先・Steering・参照した既存設計/判断の実SHA-256を固定する。
source_revision、target_id、criticality（MANDATORY/OPTIONAL）、basis_idsは必須。
artifactsはartifact_id/path/template/sha256/target_id/related_requirement_ids/related_addr_idsを持つ。
templateはlogical-database-design / file-definition / cross-artifact-consistency-analysis / implementation-task-list / provided。
providedは本当に受領した他設計資料だけで、sourcesへも登録する。
task一覧は1件、整合性分析は1件必須。論理DB設計は該当時に登録し、対象・要件・実SHA-256を固定する。
論理DB設計のENT（既存DBDを含む）、FILEのFile Interface IDとTASKの実在ID・依存・Waveを保持する。
新規ADDRはまだないので将来IDを予約・推測して関連欄へ記入しない。既存判断だけを参照する。
新規ADDRとの関連付けは後続ADDRの正本2章と機械可読結果に記録し、派生handoffで接続する。
design_input_sha256は付けない（自己参照/DRAFT依存を作らない）。

```text
python .github/skills/architecture/scripts/validate_design.py --stage final
```

## Gateと修正

Quality/Security/TraceabilityはARCHITECTURE Scopeで現在の資料の品質を独立検査する。
Producerの整合性分析をそのまま独立検査のPASS証拠にはしない。同じ分析文書を上書きしない。
設計GateはADDRへの引渡しを固定し、Implementation開始許可とは区別する。

ADDRから設計本文・Taskの具体的修正が要求されたときだけ、親がArchitectureへ差し戻す。
要求された資料だけを修正し、ADDR本体を編集しない。新manifest/Assurance/設計Gateを作り、
旧ADDR入力・handoff・実装引渡しGateと影響する後続結果を無効化する。
参照を追加するだけのために通常FINALIZEを行わない。

## 共通ループ・トレーサビリティ・計測

初回失敗0＋実修正/再検査1〜3で残ればFAIL/BLOCKEDと影響を親へ返す。PASSに偽装せず4回目を開始しない。
正本の既存ID欄を使用し、Trace専用章やFQN欄を追加しない。表はAuditorが派生生成する。
実験run_idを維持する。Architecture/ADDRは独立主工程で、開始・終了・実際の手戻りは親が記録する。
