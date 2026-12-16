---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-010"
title: "アプリケーションログ・監査ログの出力方式と要求識別子の検証"
design_type: "非機能"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "アプリケーションログはPython標準loggingの許可項目だけのJSON Linesフォーマッタでコンテナの標準出力へ出し、監査ログは監査記録部品だけがDBへ追記し、X-Request-IDは形式に合格した値だけを引き継ぐ"
---

# ADDR：アプリケーションログ・監査ログの出力方式と要求識別子の検証

## 1. 決定内容

LOG-01〜LOG-03・LOG-05・LOG-06は `common` のログ部品がPython標準loggingで許可項目だけを1行1件のJSON（UTF-8）にしてコンテナの標準出力へ出し、要求識別子は共通ミドルウェアが要求ごとに決めてコンテキスト変数で全ログに付与する。監査ログ（LOG-04）は `audit` の記録部品だけがENT-015へ追記し、受信した `X-Request-ID` は `^[A-Za-z0-9._-]{1,64}$` に一致する場合だけ引き継ぎ、未指定・不一致ではUUIDv4を生成して応答ヘッダーとログに使う。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | FR-002、FR-003、FR-031、FR-060、NFR-OM-01、NFR-OM-11、NFR-OM-18、NFR-SC-06、NFR-SC-22、NFR-SC-23 | ログの形式・必須項目・禁止項目、要求識別子での追跡、監査ログの記録と改ざん防止 |
| 受入条件 | AC-UC-001-016、AC-UC-002-007、AC-UC-002-008、AC-UC-013-008（docs/requirements/use-cases/） | ログに個人情報・パスワード・ログイン状態を出さない、監査ログの記録 |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）6.2 | 記録禁止情報・ログの要求は非機能要件を正本とし、監視方式を先取りしない |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | ログはappコンテナの標準出力 |
| データモデル | LDB-001 docs/architecture/db-logical-design.md（版1.1）ENT-015、7.15 LDC-ENT-015-002・LDC-ENT-015-003、17章 PHY-HO-009 | 監査ログの追記のみ、記録禁止の情報、対象の利用者の参照 |
| 関連ADDR | ADDR-003、ADDR-005、ADDR-009、ADDR-011、ADDR-017 | トランザクション境界（ADDR-003）、LOG-06の出力契機（ADDR-005）、イベント種別の値（ADDR-009）、投入失敗の監査ログ（ADDR-011）、Web/APサーバー自身のログを本書のフォーマッタへ接続しアクセスログを出させないこと（ADDR-017） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-003、TASK-005、TASK-006、TASK-007、TASK-009、TASK-011、TASK-012、TASK-014、TASK-016 | ログ・要求識別子・監査記録部品と、その出力契機を持つTaskに適用（TASK-006・TASK-007・TASK-009・TASK-014は版1.2で追加されたLOG-01の完了条件） |
| 受領指定 | inputs/minicommerce/provided-project-constraints.md 2.1（Request Correlation）・2.2.2 | X-Request-IDの引継ぎ（形式検証付きで適用する解釈。4章）・生成、必須・禁止項目、JSON Lines、監査ログはDB |
| 非機能要件 | docs/requirements/non_functional_requirements.md 6.3（LOG-01〜LOG-07） | ログ種別ごとの項目・出力契機 |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-010、ARCH-CI-023 | 委譲された未決事項CK-10 |

## 3. 決定理由

項目・契機・形式は要件で定まるが出力先と方式は未決であり、本番基盤が未選定（NOQ-01）のため、コンテナの標準出力へ出せば収集・保管（90日）を基盤側へ委ねられ、アプリにファイルの回転や保管を持たせずに済む。受信値をそのまま引き継ぐと改行・制御文字によるログ注入や巨大な値を許すため、形式に合わない値は破棄して生成値に置き換える（SecurityReviewの確認点）。

## 4. 後続AIが守る制約（該当時のみ）

- フォーマッタは定義した項目だけを出力し、`extra` の任意項目・例外メッセージ・要求本文・クエリ文字列・`Authorization`・Cookie・トークン・メールアドレス・氏名・住所・電話番号を出力しない。`path` はクエリ文字列を除き、`user_id` は利用者IDの整数だけとする。
- 受領指定2.1の「`X-Request-ID` を受け取った場合はその値を引き継ぐ」は、`^[A-Za-z0-9._-]{1,64}$` に一致する値に限って引き継ぐと狭めて解釈して適用する（受領指定の文言より狭い解釈）。根拠は、受信値をそのまま使うと改行・制御文字でJSON Linesの1行1件（NFR-OM-01）を壊すログ注入や巨大な値を許し、禁止項目を含む任意の文字列をログへ持ち込める（NFR-SC-06）ためで、形式に合う値の追跡（NFR-OM-18）は損なわない。後続の試験は、形式に合う値の引継ぎと、合わない値の生成値への置換の両方を期待値とする。
- 各行に `log_type`（`access`＝LOG-03、`application`＝LOG-01、`error`＝LOG-02、`payment`＝LOG-06、`job`＝LOG-05）を付け、アクセスログには受領指定2.2.2の必須項目（timestamp、level、request_id、method、path、status、user_id（ログイン時）、duration_ms）を全件含める。timestampは+09:00付きISO 8601とする。
- LOG-02は例外の型名と発生箇所（モジュール・関数・行番号）だけを出し、例外メッセージ・トレースバック本文・SQL・パラメータ値を出さない。
- LOG-01（開始・終了）とLOG-03は画面・APIの全要求に共通のミドルウェアで出し、各機能は処理名と結果（業務エラー時はエラーコード）だけを与える。LOG-05は初期データ一括投入コマンドがジョブ実行ログとして出す。
- 監査ログは記録部品の追記（INSERT）だけとし、更新・削除する処理を書かない（NFR-SC-23）。ログイン失敗の監査ログはエラー応答を返す前に独立した自動コミットで確定し、応答側の失敗で取り消されないようにする。対象の利用者は利用者IDの値として保持し参照先の存在を強制しない（PHY-HO-009）。

## 5. 共有コンポーネント境界（該当時のみ）

| コンポーネント | 責務 | 入力 | 出力 | 主要な依存・禁止事項 |
|---|---|---|---|---|
| ログ出力部品・要求識別子ミドルウェア（common） | 要求識別子の決定と付与、LOG-01〜LOG-03・LOG-05・LOG-06の整形と標準出力 | ログ種別、処理名・結果・エラーコード、LOG-06の項目（注文番号・決済金額・通貨・結果・取引参照番号・所要時間） | JSON Lines 1行、応答ヘッダーX-Request-ID | TASK-003が提供し、TASK-005〜TASK-007・TASK-009〜TASK-016が利用する。禁止項目を受け付ける汎用の引数を持たない |
| 監査記録部品（audit） | ENT-015への監査ログ1件の追記 | イベント種別、対象の利用者ID、結果、詳細（データ別の投入件数） | 監査ログ1件 | TASK-003が提供し、TASK-005・TASK-016が利用する。更新・削除の手段を持たない。入力メールアドレス・パスワード・トークンを受け取らない |
