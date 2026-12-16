---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-014"
title: "画面の二重送信防止方式"
design_type: "画面"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "画面の全更新フォームを同梱の共通JavaScriptで送信後に応答まで再送不可にし、成功時はPOST-Redirect-GETで遷移し、注文・支払・状態変更の重複はサーバー側の排他と状態の再判定で最終的に防ぐ"
---

# ADDR：画面の二重送信防止方式

## 1. 決定内容

画面の更新フォーム（FR-001〜FR-003、FR-021〜FR-025、FR-030、FR-031、FR-034、FR-043〜FR-045）は共通テンプレートの属性で指定し、同梱の静的JavaScriptが送信時に当該フォームの送信ボタンを無効化して処理中の表示にし、応答画面が表示されるまで同じフォームを再送させない。成功時はPOST-Redirect-GETで遷移し、注文確定・支払・状態変更の重複はADDR-003・ADDR-004のサーバー側の排他と状態の再判定で最終的に防ぐ。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | NFR-US-10、FR-021、FR-022、FR-030、FR-031、FR-034、FR-043、NFR-EN-05、NFR-EN-09 | 処理完了までの繰返し操作を1回分だけ反映、支払の決済要求1回、外部CDN・ビルド工程なし |
| 受入条件 | N/A（NFR-US-10の互換性・操作性テスト：注文確定と支払を処理完了までに繰り返し操作し注文・決済記録が1件） | 画面操作での二重送信の検証 |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）3章 | Djangoテンプレート、JavaScriptは最小限、外部CDNに依存しない |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | 構成情報はSteeringと受領指定を参照 |
| データモデル | N/A（送信トークン等をDBに保持しない） | 論理DBモデルに影響しない |
| 関連ADDR | ADDR-002、ADDR-003、ADDR-004 | CSRFトークン付きフォーム（ADDR-002）、同時実行の排他（ADDR-003）、支払の直列化（ADDR-004） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-017、TASK-018、TASK-019 | 画面共通基盤の二重送信防止と、購入者・管理者画面の更新フォームに適用 |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-014 | 委譲された未決事項CK-14 |

## 3. 決定理由

同一内容の連続追加は正当な操作でもあり（FR-021 6.9.9）、サーバー側の再判定だけでは処理完了前の繰返しと完了後の再操作を区別できないため、操作の区切りを知るブラウザ側で処理中の再送を止める。

不採用：セッションに一回限りの送信トークンを置く案は、同時に届いた2つの要求が同じセッションを読むため排他にならず、DBで管理すると論理DBモデルの追加が必要になる。

## 4. 後続AIが守る制約（該当時のみ）

- JavaScriptは `web` の静的ファイルとして同梱し、外部CDN・ビルド工程・SPAフレームワークを使わない。インラインスクリプトに業務データを埋め込まない。
- 無効化は送信を妨げない方法（submitイベント内で送信後に無効化）で行い、エラー表示・入力値を保持した再表示（CMN-17）では再び操作可能にする。ブラウザの戻る操作で表示された画面（bfcache）でも `pageshow` で解除する。
- MSG-01の確認で承諾しなかった場合は送信も無効化もしない。
- 処理完了後の再操作は新たな操作として通常どおり判定する（CMN-22・CMN-23）。サーバー側の排他・状態判定（ADDR-003・ADDR-004）を省略しない。
