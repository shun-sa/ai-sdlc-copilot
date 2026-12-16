---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-001"
title: "Web APIのログイン状態（Bearerトークン）の保持・照合・失効方式"
design_type: "権限・認証"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "APIのBearerトークンをDjango標準セッション機構（DB保存）のAPI専用レコードとして発行・照合・失効させ、Web APIではCookie認証を受け付けない"
---

# ADDR：Web APIのログイン状態（Bearerトークン）の保持・照合・失効方式

## 1. 決定内容

Web APIのログインごとに、Django標準セッション機構（`django.contrib.sessions`、DBバックエンド）へAPI専用の識別印・利用者ID・有効期限日時（ログイン時刻（秒）＋24時間）だけを持つレコードを新規作成し、そのセッションキーをBearerトークンとして返す。照合はAPI専用のBearer認証クラスだけで行い、ADDR-006の現在日時取得点で「処理時刻（秒）＜有効期限日時」を判定し、ログアウトは要求に使われた当該レコードだけを削除する。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | FR-002、FR-003、FR-004、FR-060、FR-001、FR-010、FR-011、FR-012、NFR-SC-08、NFR-SC-18、NFR-SC-03、NFR-PF-16、NFR-SC-06 | 128ビット以上・24時間・当該状態だけの失効・多重ログイン・初期化指定後の無効化・増強時に失われないことを満たす保持方式の判断根拠、認証不要API（FR-001・FR-002・FR-010〜FR-012）での401の不適用 |
| 受入条件 | AC-UC-002-001、AC-UC-002-009、AC-UC-002-010、AC-UC-002-011、AC-UC-002-012、AC-UC-002-020（docs/requirements/use-cases/UC-002.md） | 発行・ログアウト後の拒否・多重ログイン・有効期限ちょうど以降の拒否・未発行値の拒否・重複しない値の検証 |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）3章・6.2 | Django／DRF・PostgreSQL・app/dbの2サービス、追加の認証基盤を指定しない |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | 構成情報はSteeringと受領指定を参照 |
| データモデル | LDB-001 docs/architecture/db-logical-design.md（版1.1）ENT-001、2.4・9章 LDM-DEC-007・17章 PHY-HO-015・18章 OQ-LDB-001 | ログイン状態はEntity外（データ要件1.2）。トークンは利用者ENT-001を指す。OQ-LDB-001の解決 |
| 関連ADDR | ADDR-002、ADDR-006、ADDR-008、ADDR-010、ADDR-011、ADDR-013、ADDR-015 | 画面セッションと同じ保管先（ADDR-002）、現在日時（ADDR-006）、応答項目名（ADDR-008）、ログ禁止項目（ADDR-010）、初期化時の削除（ADDR-011）、利用者モデル（ADDR-015） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-005 | 認証・ログイン状態・権限判定の実装に適用 |
| 受領指定 | inputs/minicommerce/provided-project-constraints.md 2.1（Authentication Header）・2.3.1 | Bearer形式・AUTHENTICATION_REQUIRED（401）・推測困難な乱数128ビット以上相当 |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-001 | 委譲された未決事項CK-01 |

## 3. 決定理由

保持方式は要件で未決であり、署名付きのステートレストークンでは当該トークンだけの失効（NFR-SC-18）ができず、プロセス内保持は処理能力の増強時にログイン状態を失う（NFR-PF-16）ため、共有DB上に保持する方式に限られる。DBに保持する方式のうちDjango標準セッション機構は、画面セッション（ADDR-002）と同じ保管先で個別失効・多重ログイン・十分な乱数長を備え、追加ライブラリやアプリケーションEntityを増やさずに済むため採用する。

不採用：トークンのハッシュを保持する専用テーブルは、ハッシュ保存を要件が求めておらず論理DBモデルの追加（LDM-DEC-007）を伴う。DRF標準のTokenAuthenticationは利用者1名につき1トークンで多重ログインと両立しない。

## 4. 後続AIが守る制約（該当時のみ）

- トークン値は `SessionStore.create()` が生成するセッションキー（`secrets` による英小文字・数字32文字、約165ビット）をそのまま用い、独自の乱数・連番・利用者情報からの導出を使わない。ログインのたびに新しいレコードを作り、既存レコードを再利用・延長しない。
- DRFの `DEFAULT_AUTHENTICATION_CLASSES` はBearer専用クラスだけとし、`SessionAuthentication`・`BasicAuthentication`・`TokenAuthentication` を登録しない。API専用の識別印を持たないセッション（画面のログインセッション）をBearerとして受け付けず、APIトークンのレコードには `django.contrib.auth.login()` の認証キーを書き込まない（Cookieとして送られても画面では未ログイン）。
- Authorizationヘッダーなし・形式不正・レコードなし・識別印なし・利用者不在・期限到達はすべて `AUTHENTICATION_REQUIRED`（401）とし、理由を応答で区別しない。この401の規則は認証を要するAPI（CMN-02の適用対象）だけに適用し、認証不要のAPI（FR-001、FR-002、FR-010、FR-011、FR-012。受領指定2.1）はBearer認証クラスを適用せずAuthorizationヘッダーを解釈しないため、無効・期限切れのBearerが付いていても401にせず未ログインの要求として処理する。
- Bearerとして受け付けるのは、API専用の識別印を持ち、かつ `django.contrib.auth` の認証キー（`login()` が書き込むセッションの利用者ID・認証バックエンド・ハッシュの各キー）を持たないレコードだけとする。両方を持つレコード（API識別印付きのセッションCookieで画面ログインされ `cycle_key()` で識別印が引き継がれた場合等）は、識別印なしと同じく `AUTHENTICATION_REQUIRED` とする（画面のセッションキーをBearerとして使わせない。ADDR-002の画面側でのセッションの置換えと併用する）。
- 失効判定にDjangoのセッション有効期限（実時刻）を使わない。レコードの `set_expiry` は清掃用に24時間以上とし、判定はADDR-006の取得点の時刻で行う。
- ログイン応答はトークン・有効期限日時（ISO 8601、+09:00）・利用者情報を返す（項目名はADDR-008）。トークンをアプリケーションログ・監査ログ・エラー応答へ出力しない（ADDR-010）。
- 初期化指定付きの初期データ一括投入は、同じトランザクションでセッションの全レコードを削除する（ADDR-011）。
