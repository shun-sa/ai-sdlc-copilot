---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-012"
title: "注文番号とシステム付与識別子の採番・記録順"
design_type: "非機能"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "システム付与識別子はPostgreSQLのIDENTITY（bigint）で採番して再利用せず、注文番号は専用シーケンスの値をPO-＋8桁で表し、記録順・登録順は同じ日時の中で識別子の昇順で判定する"
---

# ADDR：注文番号とシステム付与識別子の採番・記録順

## 1. 決定内容

システム付与の識別子（利用者ID、カート・カート明細・注文・決済記録・注文状態履歴・監査ログの識別子等）はPostgreSQLのIDENTITY（bigint、単調増加）で採番し、注文番号は注文確定のトランザクション内で専用シーケンスから取得した値を `PO-`＋8桁ゼロ埋めで表す。「記録した順」「登録順」「カートへ追加した順」は、同じ日時の中では識別子の昇順で判定する。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | FR-030、FR-033、FR-042、FR-060、FR-010、FR-011、FR-020 | 注文番号（確定順に増加・欠番許容・一意）、状態履歴・決済記録の記録順、登録順・追加順の並べ替え、削除後の利用者IDの非再利用 |
| 受入条件 | AC-UC-006-001、AC-UC-013-004（docs/requirements/use-cases/UC-006.md、UC-013.md） | 注文の作成、初期化指定後の再投入 |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）3章 | PostgreSQL 16 |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | 構成情報はSteeringと受領指定を参照 |
| データモデル | LDB-001 docs/architecture/db-logical-design.md（版1.1）ENT-001、ENT-003、ENT-004、ENT-009、ENT-010、ENT-013、ENT-014、ENT-015、7.10 LDC-ENT-010-007、17章 PHY-HO-007〜PHY-HO-009・PHY-HO-012、18章 OQ-LDB-003 | 採番・記録順の物理表現。OQ-LDB-003の解決 |
| 関連ADDR | ADDR-003、ADDR-011 | 注文確定の排他（ADDR-003）、初期化指定で採番を巻き戻さない（ADDR-011） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-004、TASK-010、TASK-012、TASK-013、TASK-016 | モデル定義、注文番号の発行、決済記録・状態履歴の並べ替え、初期データの登録順に適用 |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-012 | 委譲された未決事項CK-12 |

## 3. 決定理由

要件は注文番号が確定の順に大きく一意で欠番を許すこと（LDC-ENT-010-007）と記録順の判定を求めるだけで方式を委ねており、シーケンスは同時の注文確定を直列化せずに一意・増加を保証し、欠番許容によりその唯一の欠点が問題にならない。採番表を行ロックして欠番なく発行する案は要件上不要な利点のために全注文確定を直列化し、MAX＋1は同時確定で重複するため採らない。

## 4. 後続AIが守る制約（該当時のみ）

- 注文番号に `MAX()+1`・注文IDからの導出・アプリ内のカウンタを使わない。シーケンス値が99,999,999を超える場合はシステムエラーとし、8桁を超える番号を発行しない。
- 初期化指定の削除や試験の初期化でIDENTITY・シーケンスを巻き戻さない（`TRUNCATE ... RESTART IDENTITY`・`flush`・`sqlsequencereset` の適用をしない）。削除した利用者の利用者IDを再利用しない（LDC-ENT-001-004、PHY-HO-009）。試験は注文番号・識別子の絶対値に依存せず、作成した値を参照する。
- 初期データ一括投入は各データを定義ファイルの記載順に登録し、識別子の昇順が記載順（登録順、CMN-39）と一致するようにする。
- 決済記録・注文状態履歴の並べ替えは（処理日時または変更日時、識別子）の昇順、カート明細・注文明細は追加順（カート明細は（追加日時、識別子）、注文明細は明細の並び順属性）とする。
