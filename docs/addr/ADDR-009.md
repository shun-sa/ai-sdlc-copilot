---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-009"
title: "設計に委ねられたコード値の外部表現"
design_type: "外部インターフェース"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "未確定のコード値を受領済み値と同じ英小文字snake_caseの英語で確定し、DB保存値・API・定義ファイル・ログで同じ文字列を使う"
---

# ADDR：設計に委ねられたコード値の外部表現

## 1. 決定内容

CODE-002の支払済・出荷済・配達完了・キャンセル済を `paid`・`shipped`・`delivered`・`cancelled`、CODE-003の定額・定率を `fixed_amount`・`percentage`、CODE-004の利用中・注文済を `active`・`ordered`、CODE-007のログイン成功・ログアウトを `login_success`・`logout`、CODE-008の成功・失敗を `success`・`failure` とする。CODE-005は `approved`・`declined`・`error` を決済記録・API・ログで共通に用い、これらと受領済み値を、DB保存値・API応答・FILE-001の値・ログで同じ文字列として使う。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | FR-002、FR-003、FR-024、FR-031、FR-032、FR-033、FR-041、FR-042、FR-060、NFR-SC-22 | 注文状態・割引方式・決済結果・監査イベントの値を返す・受け付ける機能 |
| 受入条件 | AC-UC-011-003、AC-UC-013-001、AC-UC-002-007（docs/requirements/use-cases/） | 注文状態の複数指定検索、定義ファイルの投入、監査ログの記録 |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）5章 | 受領済みのAPI項目名snake_case |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | 構成情報はSteeringと受領指定を参照 |
| データモデル | LDB-001 docs/architecture/db-logical-design.md（版1.1）ENT-007、ENT-008、ENT-010、ENT-013、ENT-014、ENT-015、10章 CODE-002〜CODE-005・CODE-007・CODE-008、17章 PHY-HO-014・18章 OQ-LDB-002 | 未確定のコード値（10.1）の決定。OQ-LDB-002の解決 |
| 関連ADDR | ADDR-008 | API応答・要求の列挙値として用いる |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-004、TASK-005、TASK-010、TASK-015、TASK-016 | コード値の定義、監査ログ、注文状態、管理者の状態検索、定義ファイルの検証に適用 |
| 設計資料 | FDF-001 docs/architecture/files/FILE-001.md（版1.1）FILE-001 | FLD-031 discount_typeの値（OQ-FILE-001の解決） |
| データ要件 | docs/requirements/data_requirements.md 4章（CD-02〜CD-05、CD-07、CD-08） | コード値の外部表現は「設計で決定」 |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-009 | 委譲された未決事項CK-09 |

## 3. 決定理由

データ要件4章は外部表現を設計に委ね、受領済みの値（buyer・admin・created・declined・error・login_failure・initial_data_load）がいずれも英小文字snake_caseの英語であるため、同じ規則で残りを決めると利用者区分・注文状態・決済結果・監査イベントの値の集合が一貫する。DB保存値と外部表現を同じにすることで、API・定義ファイル・試験の期待値の間で変換表を持たずに済み、Taskごとの表記の揺れ（例：canceled／cancelled）を防げる。

## 4. 後続AIが守る制約（該当時のみ）

- コード値は各アプリの `TextChoices` で1か所に定義し、文字列リテラルを各所に重複させない。表示名（MSG-06の注文受付／支払済／出荷済／配達完了／キャンセル済など）への変換は画面だけで行う。
- `cancelled` はlを2つとし、項目名（`cancelled_at`）を含め全所で統一する。
- カート状態（`active`・`ordered`）はDB保存値だけに用い、Web APIの応答に出さない。
- 受領済みの値は変更しない。FILE-001のdiscount_typeは `fixed_amount`・`percentage` 以外を値域の違反（E-060-04）とする。
