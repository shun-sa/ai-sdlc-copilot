---
name: traceability-audit
description: >
  成果物内のID参照とtrace注釈を正本としてC01〜C12を機械検査し、
  Trace Mapと3種の表を再生成する。元成果物は修正せず原因工程へ返す。
user-invocable: false
disable-model-invocation: false
---

## 比較実験の試験実施範囲（優先適用）

`docs/requirements/test-execution-scope-policy.json` で本モードを指定した場合、`docs/ai-sdlc/experiment-execution-scope.md` の契約を優先する。性能・耐久・負荷・運用系の実測は全要件のケース設計・トレースを残して実施対象外とし、結果はEXCLUDED（実行なし）で記録する。機能・静的品質／セキュリティ・トレーサビリティを維持する。NFR分類名による一括除外をしない。本文・例の全件実施／全スイート／full_suiteは「全実施対象」を意味し、対象外の長時間fixture・大規模データ準備を開始条件にしない。

プロジェクト用policyと生成scope JSONがない他実験では除外モードを有効にしない。今回の業務要件・Steering・個別NFR IDを共通Agentへ持ち込まない。Requirementsはプロジェクト用policyと要件からscopeを生成・検証し、Unit／Integrationは計画の各ケースにcategory・basis_requirement_id・reasonを追加する。実施対象だけを `.github/run_scoped_tests.py` の明示ノード／実検査コマンドで実行する。除外ケースを収集するpytest全体実行は禁止。修正前の初回round=1後と完了時の項目表JSONに全計画PASS率・実施対象PASS率・除外数を記録する。途中の除外変更・初回結果の上書きは禁止。

品質／セキュリティ報告・試験証跡・Agent返却には共通のexecution_scope参照を含める。Integration証跡はRunnerのcase_results・execution_summaryをそのまま保持する。対象外をAUTOMATION_BLOCKEDや修正失敗にせず、対象内の不合格・未実施は既存のGateと原因別3回修正を継続する。完了はEXPERIMENT_EXECUTION_TARGETS内の完了と明示し、全NFR達成としない。既存の工程条件・ID・参照表・親子Agent返却・人レビュー記録・受入データ隔離は維持する。



# Traceability Audit Skill

## 正本と境界

正本は要件・ADDR・設計・TASK・CRのID参照と、コード・テストのtrace注釈です。
推測した意味リンク、AST、FQN、呼出し解析は使いません。
既存IDを改番せず、表やTrace Mapを手編集しません。
AI駆動開発の正本FR（例: `FR-001`）からの全件到達検査は `docs/requirements/expected-fr.txt` を独立分母にします。
ファイルはRequirementsで要件正本から確定し、実装開始前にレビュー・版固定すること。
書式は1行1FR、対象外FRは `EXCLUDE FR-002: 承認済み対象外理由`、`#`行はコメントです。
元のFR全件を対象／対象外に分類し、対象が空のままPASSにしません。
この一覧をTrace Mapやコードの注釈から自動生成してはいけません。Producerが成果物作成時に参照を記入します。
Auditorは元成果物・注釈・テスト結果を修正しません。生成・検証対象はPolicyのoutputs.dirのみです。

要件の正本は分割された要件本文・UC・ACです。requirements.mdは派生索引なので定義から除外します。
旧features、業務背景、用語集、品質チェックリスト、Steeringはグラフ対象外ですが設計の入力として保持します。
正本テンプレート・要件再構成を維持し、通常順序はRequirements→Architecture→ADDR→Implementationです。
新しい設計参照はADDR正本2章の明示的ENT/DBD/FILE/TASK参照を使い、検証済み派生handoffから関連付けます。
論理DB設計はdocs/architecture/db-logical-design.mdまたは同名ディレクトリを読み、ENTをEntity IDとして扱います。既存DBDも引き続き読みます。
将来ADDRのために凍結済み設計書へ自動追記せず、推測した参照も作りません。
FILEは既存テンプレートの「File Interface ID」欄、ENT/DBDはArchitectureの論理DB設計書を読みます。
Auditorは設計書や設計テンプレートを作成しません。配置・接頭辞はpolicy/traceability-policy.yamlで指定します。

## 作成時の参照

- ADDR: 正本の2章「関連要件・参照成果物」の「要件」行に実在要件IDを記入します。
  他種成果物行のIDは要件リンクに代用しません。ACだけでは関連要件を満たしません。
- 設計・TASK: 要件・ADDR・ENT/DBDへの参照を既存欄で維持します。TASKだけを実装根拠にしません。
  ENT/DBDにはFR/DRの根拠、FILEにはFR/IFRの根拠を明示します。
  DR/IFRとFRの親子関係は要件正本（DRの意味・説明／IFRの連携目的欄）に明記します。
- Production: ファイル先頭、docstring/importより前に `# trace: ADDR-001, FILE-001`。
  Djangoは `{# trace: ADDR-001 #}`。TASK/要件を通常のコード注釈へ書きません。
- Test: `# trace: FR-001, ADDR-001` のように要件と関連判断を記入します。
  実際にassertする要件のみを書きます。ADDRだけを参照してもFRを検証したとはカウントしません。
  AC・FILEだけでは要件への参照を満たしません。
- Pythonの先頭IDが2つ以上、かつトップレベルclass/defが2つ以上なら、
  private/helperを含む全トップレベル定義の直前（decoratorより前）にもtraceを記入します。
  定義注釈は先頭IDの部分集合です。メソッドごと・FQN単位の永続IDは作りません。
- 既存のArchitecture Gateを検証でき、ADDR結果がneeded=falseとした対象だけは、
  その対象のbasis_idsの要件へ直接参照できます。有効ADDRが覆う要件は例外から除外します。
  Gateなし・古いGate・未承認対象には例外を適用しません。空のADDRは作りません。
- コミットを行うよう依頼された場合だけ、件名先頭に既存の `[TASK-001]` / `[CR-001]`。
  注釈維持のための自動コミットはしません。

## 実行

Python 3.10以上とPyYAMLを利用します。Orchestratorから受領したaudit_scopeを変更しません。
REQUIREMENTS / ARCHITECTURE / ADDR / IMPLEMENTATION / UNIT_TEST / INTEGRATION_TEST / FULLに対応します。
ADDR Scopeでは設計Gateとhandoffを検証し、まだ実装/テストが存在しないことを不合格にしません。
ADDRのbaselineはhandoffのSHA-256、ARCHITECTUREのbaselineはFINAL manifestです。

```text
python .github/skills/traceability-audit/scripts/trace_check.py --scope ARCHITECTURE
python .github/skills/traceability-audit/scripts/trace_check.py --scope ARCHITECTURE --no-write
```

1回目で現在の正本から表・Map・機械Reportを生成します。
2回目で同じScope・Policy・コミット範囲を指定し、独立再計算してC11を検証します。
`--no-write` は派生成果物を修復せず、validation-result.jsonだけを更新します。
`--commits main..HEAD` はC08用の任意入力です。指定しない場合はコミット監査未実施とします。
終了値0=PASS（警告可）、1=FAIL、2=入力/設定/読取りエラー。0以外で先に進みません。

| 検査 | 内容 |
| --- | --- |
| C01 | ID実在・重複・計画参照。実装以降は既存Architecture Gateも検証 |
| C02 | 下流から廃止・未確定判断を参照しない |
| C03 | ADDRの状態・関連要件欄 |
| C04 | TASKの要件/ADDR/ENT/DBD根拠 |
| C05 | 先頭注釈と許可ID種別 |
| C06 | 定義ごとの注釈と先頭との整合 |
| C07 | 各テストの要件参照 |
| C08 | コミット件名先頭のTASK/CR（警告） |
| C09 | 有効ADDRの実装漏れ（開発中警告、FULL不合格） |
| C10 | FR/NFR/SECのテスト漏れ（開発中警告、FULL不合格） |
| C11 | 保存済み派生成果物と再計算結果の一致 |
| C12 | 実装対象FR全件がコードへ到達し、コード注釈から正本要件へ逆引きできるか。未記載／重複／未定義の対象FRも検出 |

## AI駆動開発での全件引渡し検査

1. 要件確定時に `docs/requirements/expected-fr.txt` を正本FRから作成し、レビューと版固定を行います。
2. Implementation以降のC12では、対象FR→有効ADDRまたはENT/DBD/FILE→実在コードの経路を検証します。
   Gateで`needed=false`が承認した要件だけ、例外の直接参照を従来どおり許可します。
   Codeに有効な要件到達経路がなければFAILです。要件・設計から推測して注釈を補いません。
3. FULLでは既存C01〜C11とC12を必須FAIL検査にします。FR到達率と未到達IDは
   `reports/traceability/traceability-report.json` の `coverage.expected_fr_to_implementation` を参照します。
4. `trace-map.json` の `sources[].resolved_requirements` と `sources[].resolved_fr` は各コード／テストの逆引き結果です。
   テストは注釈内の要件IDからのみ辿り、ADDRの関連FRをテスト済みと誤認しません。
5. C12 FAILは `issues[].route` の工程（要件／設計／実装）で正本を直し、関連Gateと下流テストを再実行します。
   検査失敗後も3回修正ループにより工程継続する場合、FULL充足と取り違えず未解決を引き渡します。
6. 出力PASSでも「要件本文・ACと実装ロジック／assertが意味的に合致するか」は
   トレーサビリティチームが実際の対象コミットで確認します。自動監査は意味的一致を保証しません。

最終引渡しは `--scope FULL` の生成／同一条件 `--no-write` がともに0であることに加え、
検査用FR一覧・Policy・実装ブランチ・コミットSHA・JUnitと記録版・未解決事項を共有します。

## テスト結果と実行版

JUnit XMLは各テスト担当が実際にテストを実行して生成します。
直後、成果物を変更する前に次でその入力とJUnitのSHA-256を結び付けます。
このコマンド自体はテストを実行しません。過去のJUnitを現在の実行結果として登録してはいけません。

```text
python .github/skills/traceability-audit/scripts/trace_check.py --record-test-run unit_test
python .github/skills/traceability-audit/scripts/trace_check.py --record-test-run integration_test
```

結果は各reports/<test>/trace-execution.jsonです。
確認表は記録された実行版のみを使用し、現在HEADをテスト実行版として代入しません。
実行記録なし・入力/JUnitハッシュ不一致・未実行・skipは充足にしません。
JUnitは役割と正確なモジュール名・テスト名で照合し、同名別ファイルのPASSを流用しません。
Integration Planのrequirement_id/related_adrは既存契約名を維持し、実在要件/判断IDを使います。
外部ケースを改変したり計画だけを実行成功と見なしたりしません。

## 派生成果物

reports/traceability/以下に生成します。

- trace-map.json: version=3、elements/sources/integration_test_cases、実装対象FR、逆引き結果と入力ハッシュ
- traceability-report.json/.md: 機械検査の結果・Issue・Coverage（独立分母の実装対象FR到達率を含む）・注釈量
- requirements-traceability-matrix.md/.csv: 要件→判断/設計/実装/テスト/AC
- requirements-traceability-check.md/.csv: UNIT_TEST以降、実行版・JUnit結果・確認判定
- addr-index.md/.csv: 判断別の参照一覧
- validation-result.json: 既存Assurance契約のstatus/audit_scope/errors/warnings、
  source_baseline_sha256（現在のFINAL manifestのハッシュ）、issues

Semantic Reviewは任意の別文書semantic-review.mdに助言として記録します。
traceability-reportの機械statusやvalidation-resultを意味判断で上書きしません。
Trace PASSは仕様の意味的充足・品質・安全性やテスト成功を保証しません。
独立したQuality/Security/Test ValidatorのGateは従来どおり必須です。

## 差戻し・完了

validation-resultのissues[].routeとclassification/locationを親へ返します。
REQUIREMENTS、ARCHITECTURE、ADDR、IMPLEMENTATION、UNIT_TEST、INTEGRATION_TESTの原因工程が修正します。
重要判断/判断参照の不備はADDR、設計資料/TASKの不備はArchitecture、
要求入力の不備はRequirementsへ親が振り分けます。変更後は影響するGateと下流を再検証します。
TRACEABILITY_REGENERATEはAuditorが現在の正本から派生物のみを再生成します。

同じ原因を3回修正しても残れば、共通ループ台帳の未解決結果を親へ返し、継続判定で次工程へ進みます。
検査PASSは生成・独立検証とも成功した場合のみです。工程継続と区別します。
台帳のUNRESOLVEDを機械Reportと確認表へ投影し、該当要件の判定は「未解決あり」にします。
OBSERVEによる履歴更新だけでC11を再び古くしないよう、派生Mapには安定した未解決状態を記録します。


## 共通DAST契約

`docs/ai-sdlc/unified-dynamic-security.md` を優先適用する。新しい比較条件のTool/Setting/Target/Rerun契約、native再認証、同一Runの実診断／証跡再利用の区別、両PASS率と親返却を維持する。詳細は同文書と共通Runner/Validatorを使用し、独自の診断経路へ置換しない。


## 共通の試験基盤と監査入力

`docs/ai-sdlc/common-test-foundation.md` を優先適用する。実行入力・原本JUnit・機械事実・Agent判断・現在の全正本packetを束縛し、独立検査と研究対象の生成能力・工程差を維持する。
