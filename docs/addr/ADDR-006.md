---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-006"
title: "試験用状態（現在日時・障害の差込み）の設定手段と本番での無効化"
design_type: "非機能"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "業務処理の現在日時をcommonの単一の取得点（TASK-002が提供）から得て、試験用の固定日時・障害状態はcommonの試験支援レジストリ（TASK-020が提供）に置き、設定TEST_SUPPORT_ENABLEDが真のときに同一プロセス内（pytest）からだけ取得点の置換と障害状態の設定をできるようにする"
---

# ADDR：試験用状態（現在日時・障害の差込み）の設定手段と本番での無効化

## 1. 決定内容

業務の判定・記録に使う現在日時は `common` の現在日時取得点（TASK-002が提供。JSTの `datetime`、秒未満を保持）からだけ取得し、TASK-020が提供する同じ `common` の試験支援レジストリが現在日時の固定値（取得点の試験用置換）、模擬決済の障害状態（ADDR-005）、注文確定途中の障害点を保持する。レジストリへの設定は設定値 `TEST_SUPPORT_ENABLED` が真のときに同一プロセス内のPython API（pytestのfixture）からだけ行え、偽のときは設定操作が例外となり、取得点は実時刻・通常動作だけを返す。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | NFR-OM-06、NFR-OM-17、FR-002、FR-024、FR-026、FR-030、FR-031、NFR-SC-08、NFR-SC-09 | (1)現在日時の任意設定、(2)模擬決済の障害、(3)注文確定途中の障害の再現と本番での設定不可、有効期限・無操作・クーポン期間の境界 |
| 受入条件 | AC-UC-002-011、AC-UC-002-015、AC-UC-005-014、AC-UC-006-022、AC-UC-007-014（docs/requirements/use-cases/） | 24時間ちょうど、29分・31分、有効終了日時ちょうど、確定途中のシステムエラー、11秒の遅延 |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）3章 | pytest＋pytest-django、試験範囲はtest-execution-scope.jsonに従う |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | 構成情報はSteeringと受領指定を参照 |
| データモデル | N/A（試験用状態はDB・Entityに保持しない） | 論理DBモデルに影響しない |
| 関連ADDR | ADDR-001、ADDR-002、ADDR-005、ADDR-013 | 有効期限・無操作判定の時刻（ADDR-001・ADDR-002）、模擬決済の障害（ADDR-005）、TEST_SUPPORT_ENABLEDの既定値（ADDR-013） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-002、TASK-005、TASK-006、TASK-008、TASK-009、TASK-010、TASK-011、TASK-012、TASK-013、TASK-015、TASK-016、TASK-017、TASK-020 | 現在日時の取得点の提供（TASK-002）、取得点を利用する判定・記録（TASK-005 ログイン状態、TASK-006 登録日時、TASK-009 カート、TASK-010 注文確定、TASK-011 模擬決済、TASK-012 支払日時、TASK-013 キャンセル日時、TASK-015 出荷・配達完了・キャンセル日時、TASK-016 投入時刻、TASK-017 無操作判定）、処理時刻を引数で受けるクーポン判定（TASK-008）、確定途中の差込み点（TASK-010）、模擬決済の差込み点（TASK-011）、試験支援レジストリと取得点の試験用置換（TASK-020）に適用 |
| 試験範囲 | docs/requirements/test-execution-scope.json（scope_id FUNCTIONAL_STATIC_20261215） | 試験はrun_scoped_tests.pyのpytestノードとして同一プロセスで実行 |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-006 | 委譲された未決事項CK-06 |

## 3. 決定理由

NFR-OM-06は(1)〜(3)の再現と本番での設定不可を求めるが手段は未決であり、試験は明示ノードのpytestとしてアプリと同一プロセスで実行されるため、HTTPの設定口やDB保持（Entity追加）を設けずに再現でき、本番には外部から設定する経路そのものが存在しない。さらに既定で偽の設定値で閉じることで、構成・設定レビューで本番無効を確認できる。

## 4. 後続AIが守る制約（該当時のみ）

- services・api・webは判定・記録に `django.utils.timezone.now()`・`datetime.now()`・`time.time()` を直接使わず、共通の取得点を使う（ruffのbanned-api（TID251）で検出してよい）。秒未満の切り捨ては判定・記録の時点で行う（CMN-29）。ログの `timestamp`・`duration_ms` は実時刻でよい。
- 注文確定途中の障害（NFR-OM-06(3)）は、TASK-010が在庫減算の後と注文の一部登録の後に名前付きの差込み点を置き、試験で有効にした点で `django.db.DatabaseError` を送出してトランザクション全体を取り消す（E-030-11）。
- 試験支援のHTTPエンドポイント・管理コマンド・画面を作らない。レジストリの状態はプロセス内メモリだけに置き、DB・ファイル・環境変数に持たない。
- `TEST_SUPPORT_ENABLED` の既定値は偽とし、pytest用の設定でだけ真にする（ADDR-013）。偽の状態でレジストリを設定しようとした場合は例外を送出する。
- 同時実行の試験（同時支払・同時確定）は同一プロセス内のスレッドから要求を送り、レジストリは全スレッドで共有する。
- 取得点（TASK-002）は既定で実時刻を返す時刻供給を1つだけ持ち、試験用の置換口を1つだけ公開する（`TEST_SUPPORT_ENABLED` が偽なら置換口は例外）。TASK-002は試験支援レジストリ（TASK-020）を参照せず、TASK-020のレジストリがこの置換口を通して固定日時を供給する（TASK-020→TASK-002の依存の向きを保つ）。
- pricing（TASK-008）は取得点を直接呼ばず、呼出し元（TASK-009・TASK-010）が取得点から得た処理時刻を引数で受け取る（ADDR-007の純粋関数。TASK-008の「処理時刻はTASK-002の取得点から得る」はこの形で満たす）。注文確定は確定時刻を取得点から1回だけ取得し、クーポン再判定・金額確定・各日時の記録に同じ値を使う（FR-030）。

## 5. 共有コンポーネント境界（該当時のみ）

| コンポーネント | 責務 | 入力 | 出力 | 主要な依存・禁止事項 |
|---|---|---|---|---|
| 現在日時取得点（common） | 業務の判定・記録に使う現在日時の提供 | 通常は入力なし。試験時はTASK-020のレジストリからの置換口経由の固定日時 | 業務処理への現在日時（JST、秒未満を保持） | TASK-002が提供し、業務の判定・記録に現在日時を使うTASK-005・TASK-006・TASK-009〜TASK-013・TASK-015〜TASK-017が利用する（TASK-008は呼出し元から処理時刻を受け取る）。TASK-020に依存しない。置換口はTEST_SUPPORT_ENABLEDが偽なら例外 |
| 試験支援レジストリ（common） | 試験用の固定日時・障害状態・障害点の保持と、取得点の試験用置換 | 試験からの固定日時、模擬決済の障害種別・遅延秒数、有効にする障害点名 | 取得点への固定日時、差込み点での障害の有無・種別 | TASK-020が提供し（TASK-002に依存）、TASK-010・TASK-011の差込み点とpytestのfixtureが利用する。TEST_SUPPORT_ENABLEDが偽なら設定不可。外部からの設定口を持たない |
