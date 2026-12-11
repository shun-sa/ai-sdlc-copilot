# ADDRの簡潔テンプレートと互換性

受領したADDR_Template.mdとADDR_Creation_Agent.mdを、現行の独立ADDR工程へ統合した。
新しい正本は `.github/skills/addr/templates/addr.md`、Agentは既存のaddr.agent.md、手順はaddr/SKILL.mdを使う。
入力資料のファイル名を実行時の必須パスにせず、現行の参照パスを維持する。

## 新規ADDRの本文

| 章 | 内容 |
| --- | --- |
| 1. 決定内容 | 採用方式や責務境界を原則1〜2文で明記 |
| 2. 関連要件・参照成果物 | 現行の表・列・参照方式を維持 |
| 3. 決定理由 | 一意に決まらない点と採用理由を原則1〜2文で記録 |
| 4. 後続AIが守る制約 | 判断から直接読み取れない固有の必須事項・禁止事項がある場合のみ |
| 5. 共有コンポーネント境界 | 複数TASKで共有し、責務・入力・出力が非一意な境界を記録する場合のみ |

添付の関連情報は現行2章の表で保持し、決定内容を1章へ置く。新しい参照記法は導入しない。
4・5章が非該当なら章ごと省略する。空欄、プレースホルダー、非該当だけの節を出力しない。
決定内容・理由と2章は必須。比較・採否はAgentが実施し、本文への詳細比較表の出力は強制しない。
不採用案は採用理由だけでは重大な誤判断を防げない場合に短く補足する。
要件・データモデル・外部契約・実装Task、一般的な処理やテスト方針を転記しない。

## 維持する契約

- front matterの全既存キー、design_typeの6種、ACTIVE/SUPERSEDED、予約ADDR-IDを維持する。
- 要件・設計・TASKと既存DC/DD/INV/ASM等のIDを改番しない。旧局所ID表を新規本文へ強制作成しない。
- 2章の要件行に実在要件ID、設計参照に実在成果物パス・ENT/DBD/FILE/TASK IDを明記する。
- artifact_link_updatesのartifact_id/target_id/related_addr_id/requested_action/element_idsは現行形式を維持する。
- 全対象の要否判断、未使用ID返却、source_revision、hash、修正履歴、親へのstatus/resultを維持する。
- Architecture/OrchestratorのAgent、トレーサビリティの読み取り処理・Policyは変更しない。
- 設計本文の変更が必要な場合だけdesign_change_requestsで親へ返し、他Agentを直接起動しない。
- prepare-request → final → handoff → ADDR Scopeの独立検査 → Gateの既存順序を維持する。
- 同一run_id、共通3回ループのissue IDと回数、未解決継続と品質PASSを区別する規則を維持する。

## 既存文書と検証

旧テンプレートを `.github/skills/addr/templates/addr-legacy.md` として保持する。
新しい1章の決定内容を持つ文書は簡潔形式として検証し、旧9章文書は旧形式として検証する。
旧形式のdesign_type節、選択肢表のSELECTEDが1件という条件、拘束種別、局所ID重複検査を維持する。
新形式もメタデータ・参照・ID・版・hash・明示関連付けの検証は省略しない。
既存ADDRを簡潔版へ自動変換せず、旧文書内の既存ID・下流参照を保持する。
Quality/Securityは新旧の本文を読み分け、表の有無ではなく判断の必要性・根拠・拘束の妥当性を独立検査する。

両テンプレートを実装引渡しGateのhash対象とするため、適用前のGateは再利用しない。
適用後は親の既存手順でADDRの検証・handoff・独立検査・Gateを再生成する。
Architecture資料や実装コードをテンプレート変更だけを理由に書き換えない。

## 配布ファイルの適用

ZIPの相対パスを維持し、既存リポジトリの直下へ変更・追加ファイルをコピーする。.githubを含める。
この変更による削除対象はない。直前の結合試験変更には触れない。

確認例:

```text
python .github/skills/addr/scripts/test_compact_addr.py
python .github/skills/architecture/scripts/test_design_split.py
python .github/skills/architecture/scripts/test_independent_addr.py
python .github/skills/architecture/scripts/test_logical_database_design.py
python .github/skills/traceability-audit/scripts/test_trace_check.py
```

## 探索・生成負荷

manifestとTASK/設計要素の索引から対象箇所へ進み、同じ探索・比較を繰り返さない。
本文だけでなく、探索・採否・照合・生成・検証・再実行と、後続実装・テスト・手戻りを含めて総トークン量を測定する。
短文化だけを根拠にトークン削減・品質改善を達成したとは判定しない。
