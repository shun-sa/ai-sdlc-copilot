---
name: addr
description: >
  独立した重要判断工程。設計資料を再作成せず、判断・差分・実装拘束と明示的な参照を記録する。
user-invocable: false
disable-model-invocation: false
---

## 比較実験の試験実施範囲（優先適用）

`docs/requirements/test-execution-scope-policy.json` で本モードを指定した場合、`docs/ai-sdlc/experiment-execution-scope.md` の契約を優先する。性能・耐久・負荷・運用系の実測は全要件のケース設計・トレースを残して実施対象外とし、結果はEXCLUDED（実行なし）で記録する。機能・静的品質／セキュリティ・トレーサビリティを維持する。NFR分類名による一括除外をしない。本文・例の全件実施／全スイート／full_suiteは「全実施対象」を意味し、対象外の長時間fixture・大規模データ準備を開始条件にしない。

プロジェクト用policyと生成scope JSONがない他実験では除外モードを有効にしない。今回の業務要件・Steering・個別NFR IDを共通Agentへ持ち込まない。Requirementsはプロジェクト用policyと要件からscopeを生成・検証し、Unit／Integrationは計画の各ケースにcategory・basis_requirement_id・reasonを追加する。実施対象だけを `.github/run_scoped_tests.py` の明示ノード／実検査コマンドで実行する。除外ケースを収集するpytest全体実行は禁止。修正前の初回round=1後と完了時の項目表JSONに全計画PASS率・実施対象PASS率・除外数を記録する。途中の除外変更・初回結果の上書きは禁止。

品質／セキュリティ報告・試験証跡・Agent返却には共通のexecution_scope参照を含める。Integration証跡はRunnerのcase_results・execution_summaryをそのまま保持する。対象外をAUTOMATION_BLOCKEDや修正失敗にせず、対象内の不合格・未実施は既存のGateと原因別3回修正を継続する。完了はEXPERIMENT_EXECUTION_TARGETS内の完了と明示し、全NFR達成としない。既存の工程条件・ID・参照表・親子Agent返却・人レビュー記録・受入データ隔離は維持する。



# ADDR Skill

## 責務

通常順序はRequirements→Architecture→ADDR→Implementation。親はSDLCOrchestrator。
Architectureは既存テンプレートによる設計資料、ADDRは重要判断の唯一の作成者である。
仕様で確定している項目表・手順・Taskや全体整合性分析をADDRへ丸ごと複製しない。
入力の章構成を作り直したり、ADDRを詳細設計書の代わりにしたりしない。
論理DB設計書のEntity一覧・ER図・属性・識別子・関連/多重度・論理制約・正規化結果はArchitectureが作成する。
ADDRにこれらの定義表・モデルを生成しない。データモデル参照は論理DB設計書のパス・版・Entity IDとして使用する。
データに関する重要判断は、中心判断に合う既存design_typeで比較・採否・決定理由・必要な固有制約だけを記録する。
旧ADDRのDD/INV/ASM等の既存IDは改番・削除せず、必要な既存参照を保持する。
モデル本文の変更が必要ならdesign_change_requestsを返す。論理DB設計専用のdesign_typeや章を追加しない。

## Input

Architectureのversion=2 FINAL manifestと設計Gateを検証後、親が以下を実行する。

```text
python .github/skills/addr/scripts/validate_addr.py --prepare-request
```

互換パスreports/architecture/addr-request.jsonはsource_revision、design_input_sha256、
design_input_path=reports/architecture/design-manifest.json、workflow_version=2、予約IDプール、
target_criticality、recovery_policy.max_attempts=3、attemptを持つ。
design_input_sha256という既存フィールド名は「受領FINAL manifestのハッシュ」を意味する。
同一版は再利用。変更時は親が旧未公開候補を退避し--renew-requestで再予約する。
予約外ID・過去の予約IDを使わず、実施済み共通ループ回数を維持する。

## 判断と生成

1. 要件・UC/AC・Steering・設計成果物・既存判断を照合し、全対象のADDR要否と理由を記録する。
2. 一意に定まる定型処理は不要。複数の合理的方式、重要な責任/例外/保証/非機能等だけを比較・決定する。
   要件で設計に委ねられた事項は、確定済みの業務条件・外部指定の制約と実在要件IDを根拠に判断する。
   要求・権限・AC自体が未決で判断に影響する場合は、影響対象と確認事項を親へ返す。
3. 1 ADDR = 1中心判断 = 1既存design_type。実在する合理的な選択肢だけを比較し、架空の代替案を追加しない。
   同じtarget_id/design_typeの複数TASKで重なる判断はまとめる。異なるtarget_idを既存契約に反して統合しない。
4. 正本templates/addr.mdを使いdocs/addr/ADDR-xxx.mdへ生成する。
   1章は決定内容、2章は現行の関連要件・参照成果物表、3章は決定理由とする。
   決定内容・理由は原則各1〜2文。不採用案は重大な誤判断の防止に必要な場合だけ短く補足する。
   4章の固有制約、5章の共有コンポーネント境界は該当時だけ残す。非該当の節・空欄を出力しない。
   共有境界は複数TASKで共有し、責務/入力/出力が非一意で、再判断が不整合を生む場合だけ記録する。
   クラス・メソッド・詳細処理、一般的なテスト方針、技術一覧、要件/モデル/外部契約/Task本文は転記しない。
   メタデータのキー・ADDR/要件/設計/TASKのID体系と2章の表形式を維持する。
   旧9章文書はtemplates/addr-legacy.mdによる互換検証を維持し、移行を強制しない。
   要件・受入条件・根拠のない値を補完せず、既存仕様はID/Pathで参照する。
5. 2章の既存「関連要件・参照成果物」へ実在要件IDと、影響するENT/DBD/FILE/TASK ID・設計パスを記載する。
   related-artifactsという新しい章やTrace専用表は追加しない。
6. 前工程を変更せず、artifact_link_updatesでその明示的参照を機械可読にする。
   このLINK_ADDRは通常の設計書編集依頼ではなく、ADDR側からの関連付けである。
7. 設計本文・Taskの内容変更が本当に必要ならdesign_change_requestsへ対象/理由/変更内容を記録し、
   status=BLOCKEDとして親へ返す。Architectureへ実際に差し戻した後にADDRを再検査する。
   参照追加だけなら差し戻さず、通常FINALIZEも行わない。

## 作成要否と探索負荷

要件・共通制約で一意に決まらない複数の現実的な方式があり、選択が複数TASK・重要品質・手戻りへ
実質的に影響し、後続AIの再判断が不整合を生む判断を対象にする。
作成・再読込の負担に対する再推論/手戻り防止の効果も検討するが、架空のトークン値を置かない。
索引→対象箇所→必要な根拠の順で読み、同じ探索・比較を繰り返さない。全対象の要否判定は省略しない。

## Result

互換パスreports/architecture/addr-result.jsonへ、既存のstatus/result/source_revision/
design_input_sha256/output_artifacts/addr_creation_results/unused_addr_ids/artifact_link_updates/
assumptions/blocking_issues/human_intervention_requested/autonomous_recoveryを保持する。
追加するdesign_change_requestsは通常[]。

関連付け1件の形式例（IDは実在値へ置換）：

```json
{"artifact_id":"PLAN-001","target_id":"FR-001","related_addr_id":"ADDR-001","requested_action":"LINK_ADDR","element_ids":["TASK-001"]}
```

artifact_idは受領manifestの成果物ID、element_idsはその文書が定義する実在ENT/DBD/FILE/TASK ID。
論理DB設計は5章のEntity IDを指定する。属性・関連の詳細は同じ参照欄で節を示し、Entityに関連付ける。
正本2章にも同じ設計パスまたは成果物IDとelement_idsを記載する。別対象へ一括関連付けしない。
全生成ADDRには少なくとも1件の明示的関連付けが必要。不要ならneeded=false、addr_id=null、
出力/関連付けは空とし、全未使用IDを返す。空のADDRは作らない。

SUCCESS_WITH_ASSUMPTIONSは根拠付きassumptionsを持つstatus=SUCCESS。
assumptionsはassumption_id/statement/basis_ids/affected_target_ids/reversible/verification_methodを保持する。
要件変更・安全性低下で仮定を成立させない。PARTIAL_SUCCESSはstatus=BLOCKED、FAILUREはFAILED。
復旧回数・上限は受領契約と共通台帳を維持し、人への承認待ちを標準動作にしない。

```text
python .github/skills/addr/scripts/validate_addr.py --final
```

## 実装引渡しと検査

親が--write-handoffを実行し、機械的にreports/addr/implementation-handoff.jsonを生成する。
Architecture資料は変更しない。handoffは入力ハッシュ・明示的関連付け・ADDR出力を束ねる派生成果物で、
新たな判断や設計本文は含めない。Agentが手で補完しない。
Quality/Security/Traceabilityをaudit_scope=ADDRで独立実行し、handoffハッシュへ結び付ける。
その後の--write-gateで実装引渡しGateを固定する。Architectureの検査結果をADDR検査へ流用しない。

正本状態はACTIVE/SUPERSEDED。ACTIVEだけでは実装可能でなく、実装引渡しGateを必要とする。
旧Accepted ADRは維持する。判断変更時は新ADDRと置換理由を返し、SUPERSEDEDへの下流参照を更新対象とする。
設計を変えない判断変更ならADDRから、設計資料を変えるならArchitectureから再開する。

## 本文検証と互換性

新形式は決定・理由の実質的な記入、必須メタデータ、2章の参照表、必要時の制約/共有境界を検証する。
旧9章形式は章構造、design_type対応節、SELECTEDが1件の選択肢表等の既存ルールで検証する。
新形式に旧比較表やDD/INV/ASMの表を強制せず、独立Quality/Securityは判断の必要性・採否理由と拘束を確認する。
新旧どちらもID予約、要件の実在、source_revision、実ファイルhash、明示的関連付けとGateの既存条件を維持する。
両テンプレートをGateのhash対象とする。テンプレートの変更後は既存Gateを再利用せず、親の既存手順で再検証する。
詳細は `docs/ai-sdlc/addr-compact-template.md` を参照する。

## 共通ループと計測

初回失敗0＋修正/再検査1〜3で残れば未解決として親へ返し、継続判定で次工程へ進める。
検査FAIL/BLOCKEDをPASSへ変えず、既知原因を別工程の新しい3回ループにしない。
ADDRは独立主工程として時間・手戻りを記録する。同じ実験run_idを維持し、主工程記録は親が担当する。
総トークン評価には探索・比較・照合・生成・検証・修正/再実行に加え、後続実装での読込・再推論・テスト/手戻りも含める。
本文が短いだけで削減効果を達成したと判定せず、品質と合わせて実測する。
