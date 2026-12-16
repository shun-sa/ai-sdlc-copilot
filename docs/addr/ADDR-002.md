---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-002"
title: "画面のログインセッション保持・戻り先の制限・CSRF保護の適用範囲"
design_type: "権限・認証"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "画面のログイン状態をDjango標準の認証・セッション（DB保存、ログイン時のキー再生成）で保持し、無操作30分を共通の現在日時で判定し、戻り先を自サイト内パスに限定し、CSRF保護を未ログイン画面を含む全画面POSTに適用し、応答時のセッション保存が並行処理による削除で失敗した場合は400にせずセッションCookieを削除して業務処理の応答をそのまま返す"
---

# ADDR：画面のログインセッション保持・戻り先の制限・CSRF保護の適用範囲

## 1. 決定内容

画面のログイン状態はDjango標準の認証・セッション機構（DBバックエンド、`login()` によるセッションキー再生成、`logout()` による当該セッションだけの破棄）で保持し、最終受付時刻をセッションに記録してADDR-006の現在日時との差が30分以上なら当該セッションをログアウトさせる。ログイン後の戻り先は自サイト内の相対パスだけを受け付け、CSRF保護（Django標準のCSRFミドルウェア）はログイン・会員登録・ログアウトを含む全画面の更新要求（POST）に適用する。応答時のセッション保存で当該レコードが並行処理（初期化指定の投入（ADDR-011）・同じセッションのログアウト）により削除済みと確認できた場合だけは、400（`SessionInterrupted`）にせず、レコードを再作成せずにセッションCookieを削除して、業務処理の応答をそのまま返し、それ以外のDB障害による保存失敗はシステムエラーとする。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | FR-001、FR-002、FR-003、FR-020、FR-060、NFR-SC-05、NFR-SC-09、NFR-SC-19、NFR-SC-02、NFR-PF-16、NFR-SC-21、NFR-OM-01、NFR-SC-06 | 無操作30分・HttpOnly・本番Secure・固定化防止・戻り先・CSRF対策・増強時に失われないこと、カート照会での空カート作成とGETの関係、初期化指定の投入と画面要求の同時実行での逐次等価（FR-060 6.26.9、CMN-19・CMN-02）の判断根拠。セッション保存時のDB障害のLOG-02と、ログにセッションキー・Cookie値を出さないこと |
| 受入条件 | AC-UC-002-015、AC-UC-002-016、AC-UC-002-018、AC-UC-002-021、AC-UC-004-024（docs/requirements/use-cases/UC-002.md、UC-004.md） | 29分維持・31分切断、元画面への復帰、ログアウト、スクリプトから参照不可、未ログイン操作からの誘導 |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）3章・6.2 | Djangoテンプレートの画面、追加の認証基盤なし |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | 構成情報はSteeringと受領指定を参照 |
| データモデル | LDB-001 docs/architecture/db-logical-design.md（版1.1）ENT-001、9章 LDM-DEC-007・17章 PHY-HO-015・18章 OQ-LDB-001 | セッションはEntity外（データ要件1.2）で利用者ENT-001を指す。OQ-LDB-001の画面側の解決 |
| 関連ADDR | ADDR-001、ADDR-006、ADDR-008、ADDR-010、ADDR-011、ADDR-013、ADDR-014 | API側の保持とAPI識別印（ADDR-001）、無操作判定の時刻（ADDR-006）、カート照会のエンドポイントと `INTERNAL_ERROR`（ADDR-008）、LOG-02の出力方式（ADDR-010）、初期化指定の投入でのセッション全件削除と共有勧告ロック・利用者の読み直し（ADDR-011）、Cookie Secure等の環境別設定（ADDR-013）、二重送信防止（ADDR-014） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-005、TASK-017、TASK-018、TASK-019 | ログイン・ログアウト、画面共通基盤（CSRF・ログイン誘導）、購入者・管理者画面に適用 |
| 受領指定 | inputs/minicommerce/provided-project-constraints.md 2.3.1 | 画面はログインセッション、HttpOnly・本番Secure、画面からの更新操作のCSRF対策 |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-002、ARCH-CI-018、ARCH-CI-027 | 委譲された未決事項CK-02とCSRF範囲の引継ぎ（SR-ARCH-003） |

## 3. 決定理由

要件は無操作30分・HttpOnly・本番Secure・固定化防止を定めるが保持方式と戻り先・CSRF範囲は未決であり、Django標準機構はキー再生成による固定化防止と当該セッションだけの破棄を備え、DB保存により処理能力の増強時もログイン状態を失わない（NFR-PF-16）。CSRFをNFR-SC-05の最低範囲（ログイン状態の更新操作）に留めると他サイトからのログイン・会員登録の強制送信を許すため、受領指定2.3.1の「画面からの更新操作のCSRF対策」に合わせて未ログイン画面のPOSTにも適用する。
Django標準の `SessionMiddleware` は応答時の保存対象行が削除済みだと400（`SessionInterrupted`）を返し、これは逐次実行では生じない競合専用のエラーとなる（FR-060 6.26.9、CMN-19）ため、保存失敗は「要求の処理後にログイン状態が無効になった」逐次順序の結果として扱う。ただし `UpdateError` はDB接続断等のDB障害でも送出されるため、行の不在を確認できた場合に限ってこの扱いとし、DB障害を正常応答で隠さない（LOG-02の出力契機。NFR-OM-01）。

不採用：最終受付時刻の記録を共有勧告ロック下のservicesのトランザクションへ移す方式は、投入の確定後に削除済みの行を更新する失敗（利用者不在を検出した要求を含む）を避けられず、全画面のservicesにセッション保存を持ち込む。

## 4. 後続AIが守る制約（該当時のみ）

- `SESSION_ENGINE` はDBバックエンドとし、cache・signed_cookies・fileを使わない。`SESSION_COOKIE_HTTPONLY=True`、`SESSION_COOKIE_SAMESITE="Lax"`、`SESSION_COOKIE_SECURE` と `CSRF_COOKIE_SECURE` はADDR-013の環境別設定（本番true）に従う。
- 無操作判定の境界は「最終受付時刻から30分0秒以上経過で切断」とし、時刻はADDR-006の取得点を使う。`SESSION_COOKIE_AGE` は判定に使わず30分より長い値とする。切断時の誘導はSCR-004の文言（SCR-004-V02）で未ログインと区別しない。
- ログイン画面のPOST成功時は必ず `django.contrib.auth.login()` を呼んでセッションキーを再生成し、ログイン前のキーでの要求を未ログインとして扱う（NFR-SC-19）。画面の要求でAPI専用の識別印（ADDR-001）を持つセッションを受信した場合は、認証の判定より前に、当該レコードを変更・削除せずに要求のセッションを空の新しいセッションへ置き換える（画面では未ログインとして扱い、`login()` の `cycle_key()` で識別印・有効期限等のAPI用の値を画面セッションへ引き継がない。APIトークンはCMN-11のとおり有効のまま）。画面の処理はセッションへAPI専用の識別印を書き込まない。ログアウトは `logout()` で当該セッションだけを破棄し、他の端末のセッションを消さない（CMN-12）。
- 戻り先は `next` パラメータで受け、`url_has_allowed_host_and_scheme`（許可ホストは要求ホストのみ、本番はhttps必須）に合格し、`/` で始まり `//` と `\` を含まないパスだけを採用し、それ以外は既定の遷移先（購入者SCR-001、管理者SCR-102）とする。GETの認証エラーは要求パスを、POSTの認証エラーはそのフォームを表示した画面のパスを戻り先とし、POSTを再実行しない（CMN-10）。
- 画面ビューに `@csrf_exempt` を付けない。CSRF検証の失敗はSCR-901系のエラー画面で内部情報なしに通知し、データを変更しない。Web API（ADDR-001のBearer）はCookie認証を受け付けないためCSRF保護の対象外とする。
- 参照用の要求（GET）でデータを更新しない（VUL-06）。ただし、FR-020（カート照会）で利用中カートがない場合に明細0件・クーポンなしの利用中カートを1件作成すること（ST-CART-01。要件が照会の処理として定める登録）は対象外とし、`GET /api/cart`（ADDR-008）と画面のカート照会（SCR-005・SCR-006）で行う。それ以外のGETではカートを作成しない。
- 設定 `MIDDLEWARE` のセッションミドルウェアは、Django標準の `SessionMiddleware` を継承した派生（TASK-005が提供）に置き換える。応答時の保存がDBバックエンドの `UpdateError`（標準では `SessionInterrupted`、400）となった場合は、当該セッションキーの行の有無を改めて照会し、照会が成功して行が無いと確認できた場合だけ、400にせず、セッションを再作成・再保存せず（削除済みのログイン状態を復活させない）、要求のセッションCookieを削除して、ビューが返した応答（ステータス・本文・リダイレクト先）をそのまま返す。照会が失敗した場合・行が存在する場合（DB接続断等のDB障害）は、システムエラー（画面はSCR-901、Web APIは `INTERNAL_ERROR`（500、ADDR-008））の応答とし、LOG-02（ADDR-010。エラーの種類はシステムエラー、例外の型名と発生箇所だけ）を記録する。このLOG-02と応答にセッションキー・Cookie値を含めない（NFR-SC-06）。他の例外は従来どおり扱い、Web API（Bearer）の照合・発行（ADDR-001）には影響させない。
- 画面の処理がADDR-011の読み直しで利用者不在を検出して認証エラーとする場合は、`logout()` で当該セッションを破棄してからSCR-004へ誘導する（戻り先は上記の規則）。この破棄はFR-003のログアウトとして扱わず、ログアウトの監査ログを記録しない。
- 初期化指定の投入と同時の画面要求の期待値（試験で検証する）：(a) 投入の排他ロック保持中に届き、共有ロックの取得後に利用者不在となった要求はSCR-004への誘導、(b) 投入の直前にservicesが確定した要求（注文確定・キャンセル等）は逐次実行「要求→投入」と同じ業務処理の結果画面（リダイレクトを含む）を返し、次の要求からSCR-004へ誘導される。いずれも400・競合専用のエラーにしない（FR-060 6.26.9、CMN-19）。
