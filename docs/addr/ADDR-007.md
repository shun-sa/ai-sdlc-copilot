---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-007"
title: "app/配下のモジュール構成と画面・API共通の業務サービス層"
design_type: "非機能"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "app/を設定パッケージconfigと業務領域別のDjangoアプリに分け、入力判定以降の業務ルールと更新トランザクションを各アプリのservicesに置いて、画面（web）とAPI（各アプリのapi）から共通に呼び出す"
---

# ADDR：app/配下のモジュール構成と画面・API共通の業務サービス層

## 1. 決定内容

app/は設定パッケージ `config` とDjangoアプリ `common`・`accounts`・`audit`・`catalog`・`pricing`・`cart`・`payments`・`orders`・`operations`・`web` で構成し、Entityは accounts＝ENT-001、catalog＝ENT-002〜ENT-007、cart＝ENT-008・ENT-009、orders＝ENT-010〜ENT-014、audit＝ENT-015に置く。判定順序の③入力〜⑥業務ルールと更新トランザクションは各アプリの `services` だけに実装し、Web APIは各アプリの `api`（DRF）、画面は `web` が①認証・②権限の判定後にservicesを呼び出す薄い層とする。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | FR-026、NFR-EN-01、NFR-EN-09、NFR-SC-15、NFR-PF-17、NFR-EN-11 | 画面とAPIで同一の業務ルール、単一Djangoプロジェクト、管理サイト非公開、決済連携の分離、規約準拠 |
| 受入条件 | N/A（構成の判断。各UCのACは機能Taskが検証する） | 画面・APIで同じ判定順序・通知内容になること（CMN-34）を各ACで確認 |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）4章・5章 | app/配下の単一Djangoプロジェクト、業務ルールを画面側へ重複実装しない、内部分割は後続で決定 |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | appコンテナの作業ディレクトリはリポジトリのapp/ |
| データモデル | LDB-001 docs/architecture/db-logical-design.md（版1.1）ENT-001、ENT-002、ENT-003、ENT-004、ENT-005、ENT-006、ENT-007、ENT-008、ENT-009、ENT-010、ENT-011、ENT-012、ENT-013、ENT-014、ENT-015、4.2 Domain・17章 PHY-HO-001 | Entityの配置先（モジュール配置はPHY-HO-001でCK-07に委譲） |
| 関連ADDR | ADDR-003、ADDR-005、ADDR-006、ADDR-008、ADDR-010、ADDR-015 | servicesに置くトランザクション（ADDR-003）、payments境界（ADDR-005）、common部品（ADDR-006・ADDR-010）、エラー型と表現（ADDR-008）、利用者モデル（ADDR-015） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-001、TASK-002、TASK-003、TASK-004、TASK-005、TASK-006、TASK-007、TASK-008、TASK-009、TASK-010、TASK-011、TASK-012、TASK-013、TASK-014、TASK-015、TASK-016、TASK-017、TASK-018、TASK-019、TASK-020 | 各TaskのTarget Areaの具体的な配置先 |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-007 | 委譲された未決事項CK-07 |

## 3. 決定理由

Steeringは単一Djangoプロジェクトと業務ルールの非重複だけを定めて内部分割を委ねており、全TaskのTarget Areaとimportが分割に依存するため、データの所有と依存方向を先に固定しないとTaskごとに配置や判定の重複が分かれる（CMN-34）。画面とAPIが同じservicesを呼ぶ構成は判定順序・通知内容を1か所で保証し、業務ルールとAPIを機能群Taskに、画面を呼出し側Taskに分けた実装タスク一覧3章の分解と一致する。

## 4. 後続AIが守る制約（該当時のみ）

- アプリの依存方向は web・各api → services → models とし、api間・web内から他アプリのapiを呼ばない。アプリ間は orders→cart・catalog・pricing・payments・accounts・audit・common、cart→catalog・pricing・accounts・common、accounts→audit・common、operations→各モデルアプリ・audit・common とし、payments・pricing・audit・catalogはordersやcartに依存しない。commonはどのアプリにも依存しない。
- pricing（TASK-008）はモデルを持たない純粋な計算・判定関数とし、カート照会と注文確定が同じ関数を使う。
- 管理者向け機能は対象データを所有するアプリ（在庫単位一覧はcatalog、注文の管理はorders）のservices・apiに置き、`/api/admin` 配下へルーティングする。管理専用のアプリやDjango管理サイト（`django.contrib.admin`）を設けない。
- 初期データ一括投入の管理コマンドは `operations/management/commands/load_initial_data.py`、定義ファイルの例は `app/seed/initial_data.json` に置く。
- 共通の応答表現（カート表現はcart.api、購入者向け・管理者向けの注文詳細表現はorders.api）はそれぞれ1つのシリアライザで定義し、他のエンドポイントは再利用する。
- テストは各アプリの `tests/` 配下に `test_*.py` で置く。

## 5. 共有コンポーネント境界（該当時のみ）

| コンポーネント | 責務 | 入力 | 出力 | 主要な依存・禁止事項 |
|---|---|---|---|---|
| 業務サービス層（各アプリのservices） | ③入力の判定（正規化を含む）〜⑥業務ルールの判定、更新トランザクションとロック、LOG-07・監査ログの記録の呼出し | 実行者（利用者）と未加工の要求値（文字列・JSON値） | 結果の値、または業務例外（ADDR-008のエラーコード・details・context） | HTTPの要求オブジェクト・フォーム・シリアライザに依存しない。web・apiに判定を重複させない |
| Web API層（各アプリのapi） | ①認証（Bearer）・②権限の判定、servicesの呼出し、応答表現とエラー応答形式への変換 | HTTP要求（JSON本文・クエリ・パス） | JSON応答（ADDR-008） | 業務判定・入力判定をしない。Cookie認証を使わない（ADDR-001） |
| 画面層（web） | ①認証（セッション）・②権限の判定、servicesの呼出し、画面遷移・メッセージ表示・入力値の再表示 | HTTP要求（フォーム、CSRFトークン） | Djangoテンプレートで生成したHTML | 業務判定・入力判定をしない。SPAフレームワーク・ビルド工程・外部CDNを使わない |
| 共通層（common） | エラー型とコード、ページング、現在日時取得点と試験支援、要求識別子、ログ出力部品 | 各層からの呼出し | 共通の型・関数 | 他アプリに依存しない。業務ルールを持たない |
