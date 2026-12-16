---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-003"
title: "同時更新・二重送信の排他方式（行ロックとDB制約）"
design_type: "非機能"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "READ COMMITTEDのまま、サービス層のトランザクション内で対象行をSELECT FOR UPDATEで固定順序に取得して判定・更新し、DBの一意・検査制約を最後の防御とする"
---

# ADDR：同時更新・二重送信の排他方式（行ロックとDB制約）

## 1. 決定内容

更新を伴う業務処理はサービス層の `transaction.atomic()` 内で、購入者のカート系操作と注文確定は利用者行、注文の状態遷移は注文行、在庫の増減は対象の在庫単位行を `select_for_update()` で取得してから判定・更新し、取得順は利用者→注文→在庫単位（ID昇順）に固定する。利用中カート1件・承認の決済記録1件・メールアドレス一意・在庫数量0以上はDBの（条件付き）一意制約・検査制約でも保証し、制約違反は要件の業務エラーへ変換する。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | FR-001、FR-020、FR-021、FR-022、FR-023、FR-024、FR-025、FR-030、FR-031、FR-034、FR-043、FR-044、FR-045、NFR-PF-07、NFR-US-10 | 逐次実行と同じ結果・競合専用エラーなし・在庫0未満禁止・注文1件・在庫を1回だけ戻すことの実現方式 |
| 受入条件 | AC-UC-001-017、AC-UC-006-019、AC-UC-007-013、AC-UC-009-007、AC-UC-011-020、AC-UC-012-009、AC-UC-012-010（docs/requirements/use-cases/） | 同時登録・同時確定・同時支払・同時キャンセル・同時出荷登録の検証 |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）3章 | PostgreSQL 16・Django |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | 構成情報はSteeringと受領指定を参照 |
| データモデル | LDB-001 docs/architecture/db-logical-design.md（版1.1）ENT-001、ENT-006、ENT-008、ENT-009、ENT-010、ENT-013、17章 PHY-HO-002・PHY-HO-004〜PHY-HO-006・18章 OQ-LDB-005 | ロック対象と条件付き一意・検査制約の物理実現。OQ-LDB-005の解決 |
| 関連ADDR | ADDR-004、ADDR-007、ADDR-010、ADDR-011、ADDR-014 | 支払の外部呼出し境界（ADDR-004）、トランザクションを置く層（ADDR-007）、失敗時も残す監査ログ（ADDR-010）、初期データ一括投入の排他（ADDR-011）、画面の連打防止（ADDR-014） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-004、TASK-006、TASK-009、TASK-010、TASK-012、TASK-013、TASK-015 | 制約の定義、会員登録、カート、注文確定、支払、購入者・管理者の状態変更に適用 |
| 受領指定 | inputs/minicommerce/provided-project-constraints.md 2.2.1・2.3.2 | 同時実行の逐次等価、トランザクション境界 |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-003 | 委譲された未決事項CK-03 |

## 3. 決定理由

要件は逐次実行と同じ結果で競合専用のエラーを設けないこと（CMN-19）を求めるため、直列化失敗や版不一致の再試行・専用エラーを要するSERIALIZABLE分離や楽観ロックより、待ち合わせで逐次化できる行ロックが適する。注文確定は不足する全在庫単位を通知して一部だけ引き当てない（FR-030手順9）ため、ロック下で全明細を読んでから一括で減算する必要があり、条件付きUPDATEを1件ずつ行う方式は不足の全件列挙と両立しない。

## 4. 後続AIが守る制約（該当時のみ）

- `ATOMIC_REQUESTS` を使わず、トランザクション境界はADDR-007のサービス関数単位で明示する。エラー終了後も残す記録は、ADDR-004（決済記録）、ADDR-010（ログイン失敗の監査ログ）、ADDR-011（投入失敗の監査ログ）の方式で扱う。
- 分離レベルはPostgreSQL既定のREAD COMMITTEDとし、ロック取得後に判定対象を読み直す。`nowait`・`skip_locked` は使わず待ち合わせる。
- 各トランザクションは行ロックより前に、初期データ一括投入との直列化のための共有勧告ロック（ADDR-011）を最初のロックとして取得する。ロックの取得順は「共有勧告ロック→利用者→注文→在庫単位（ID昇順）」とする。
- 利用者行のロック：利用中カートの作成を伴うカート照会、FR-021〜FR-025、FR-030。注文確定はロック後に利用中カートを読み直し、明細0件ならE-030-04とする（同一カートの二重送信で注文1件）。
- 注文行のロック：FR-031、FR-034、FR-043、FR-044、FR-045。ロック後に状態を再判定し、状態不正は `INVALID_ORDER_STATUS` とする。キャンセルの在庫戻しは状態判定後にだけ行うため1回に限られる。
- 在庫単位行のロック：注文確定の減算、キャンセルの戻しで、対象の全在庫単位をID昇順に取得してから判定・更新する。
- DB制約：利用中カートの利用者ごとの条件付き一意（PHY-HO-004）、承認の決済記録の注文ごとの条件付き一意（PHY-HO-005）、在庫数量0以上の検査制約（PHY-HO-006）、正規化後メールアドレスの一意（PHY-HO-002）。会員登録の一意制約違反はE-001-02（`EMAIL_ALREADY_REGISTERED`）に変換し、それ以外の制約違反はロック漏れとしてシステムエラーにする。
