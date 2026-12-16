---
document_type: "ADDR（Architecture Decision & Design Record）"
system_name: "MiniCommerce"
addr_id: "ADDR-008"
title: "Web APIの物理設計（エンドポイント・項目名・エラーコード・context）"
design_type: "外部インターフェース"
target_id: "MINICOMMERCE-APP"
status: "ACTIVE"
generated_by: "ADDR Agent（SDLC Orchestrator配下、addr Skill 簡潔テンプレート）"
generated_at: "2026-12-16T01:50:00Z"
source_revision: "c2c3c14e027d4404dc7fbb5dde0cf4ed0b84a98e+requirements-worktree-RUN-20261216T001912-3ab6e572"
generation_id: "RUN-20261216T001912-3ab6e572"
primary_decision: "/api配下を資源指向の固定エンドポイントとし、FR-001〜FR-045の要求・応答・contextの全項目の物理名と型を5章の表で確定し（受領指定・FILE-001の既存名に揃えたsnake_case、可否・在庫有無はbool）、業務エラーはERR-02の種類ごとの固定コードで返す"
---

# ADDR：Web APIの物理設計（エンドポイント・項目名・エラーコード・context）

## 1. 決定内容

Web APIのエンドポイントは4章のとおり資源指向で固定し（末尾スラッシュなし、操作対象のIDはパス、検索条件はクエリ、更新内容はJSON本文）、FR-001〜FR-045の要求・応答・contextの全項目（導出値を含む）の物理名と型を5章の表で確定する（受領指定2.1・FILE-001の既存名を優先した英語snake_case、可否・在庫有無・低在庫は真偽値）。受領済みの5コードに加え、権限・対象なし・システムエラーとERR-02の業務エラーの種類ごとに4章のコードを用い、判定順序はADDR-007のservicesの判定順で実現する。

## 2. 関連要件・参照成果物

本ADDRの判断または設計差分に直接関係する成果物だけを記載する。
論理DB設計はArchitectureの正本をパス・版・Entity IDで参照し、Entity/属性/識別子/関連/制約の定義表やER図を本書へ複製しない。

| 区分 | 参照先 | 関係 |
|---|---|---|
| 要件 | FR-001、FR-002、FR-003、FR-004、FR-010、FR-011、FR-012、FR-020、FR-021、FR-022、FR-023、FR-024、FR-025、FR-030、FR-031、FR-032、FR-033、FR-034、FR-040、FR-041、FR-042、FR-043、FR-044、FR-045、FR-060、NFR-SC-10、NFR-SC-03、NFR-SC-04、NFR-PF-08、NFR-EN-04 | 各API機能の入出力・例外表、内部情報の非表示、権限判定、全入力の検証、件数上限、日時形式、FR-040の仕入先の指定値（FR-060の業務キーの仕入先コード） |
| 受入条件 | AC-UC-001-001、AC-UC-002-001、AC-UC-004-027、AC-UC-005-030、AC-UC-006-032（docs/requirements/use-cases/） | Web APIでの登録・ログイン応答、複数エラー時の判定順序 |
| AIステアリング文書 | .github/project-context/project-ai-steering.md（版1.5）5章 | API項目名snake_case、URLパス小文字・ハイフン区切り |
| システム構成図 | N/A（システム構成図は未提供。構成は受領指定2.4・Steering 3章のapp・db） | 構成情報はSteeringと受領指定を参照 |
| データモデル | N/A（API表現の項目名はLDBの属性に対応させるがモデルは変更しない） | 論理DBモデルに影響しない |
| 関連ADDR | ADDR-001、ADDR-007、ADDR-009、ADDR-012 | ログイン応答とBearer（ADDR-001）、servicesの判定順と表現の配置（ADDR-007）、列挙値（ADDR-009）、内部IDを巻き戻さない採番（ADDR-012） |
| 設計資料 | PLAN-001 docs/architecture/implementation-task-list.md（版1.2）TASK-002、TASK-005、TASK-006、TASK-007、TASK-009、TASK-010、TASK-012、TASK-013、TASK-014、TASK-015 | API共通基盤（エラー形式・ページング）と各API機能に適用 |
| 設計資料 | FDF-001 docs/architecture/files/FILE-001.md（版1.1）FILE-001 | 同じ意味の項目名（price、stock_quantity、discount_type、valid_from、supplier_code等）を揃える |
| 受領指定 | inputs/minicommerce/provided-project-constraints.md 2.1・2.2.1 | ベースパス・エラー応答形式・ページング形式・HTTPステータス対応・受領済みエラーコード（変更しない） |
| 整合性分析 | ANALYSIS-001 reports/architecture/cross-artifact-consistency.md ARCH-CI-008、ARCH-CI-016、ARCH-CI-026 | 委譲された未決事項CK-08、API設計書テンプレートの未提供 |

## 3. 決定理由

受領指定2.1・2.2.1はエンドポイント・未記載のエラーコード・context詳細を後続で具体化するとし、API設計書のテンプレートもなく（ARCH-CI-016）、論理DB設計は日本語の論理名だけで導出値（在庫有無・可否・階層等、LDM-DEC-002）を属性に持たないため、TASK-005〜TASK-015と試験で名称・型が分かれることを防ぐには、全項目の名前と型を1か所で列挙して固定する必要がある。エラーコードはERR-02が列挙する業務エラーの種類と1対1にし、contextには各例外表が「判定に用いた値」として通知を定める値だけを機械判読用に返す。

## 4. 後続AIが守る制約（該当時のみ）

- 会員・認証：`POST /api/auth/register`（FR-001、201）、`POST /api/auth/login`（FR-002、200）、`POST /api/auth/logout`（FR-003、204本文なし）、`GET /api/auth/me`（FR-004）。
- 商品カタログ：`GET /api/categories`（FR-010、ページングなしの配列）、`GET /api/products`（FR-011）、`GET /api/products/{product_id}`（FR-012）。
- カート（すべて200でカート表現を返す）：`GET /api/cart`（FR-020）、`POST /api/cart/items`（FR-021）、`PATCH /api/cart/items/{cart_item_id}`（FR-022）、`DELETE /api/cart/items/{cart_item_id}`（FR-023）、`POST /api/cart/coupon`（FR-024）、`DELETE /api/cart/coupon`（FR-025）。
- 注文：`POST /api/orders`（FR-030、201）、`POST /api/orders/{order_id}/payment`（FR-031）、`GET /api/orders`（FR-032）、`GET /api/orders/{order_id}`（FR-033）、`POST /api/orders/{order_id}/cancel`（FR-034）。
- 管理者：`GET /api/admin/skus`（FR-040）、`GET /api/admin/orders`（FR-041）、`GET /api/admin/orders/{order_id}`（FR-042）、`POST /api/admin/orders/{order_id}/ship`（FR-043）、`POST /api/admin/orders/{order_id}/deliver`（FR-044）、`POST /api/admin/orders/{order_id}/cancel`（FR-045）。
- パスのIDはURL定義で整数に限定せず文字列として受け、認証・権限・入力の判定の後に整数として解釈できない値も `NOT_FOUND` とする（CMN-14、CMN-18）。
- 要求・応答・contextの項目名と型は5章の表で全APIについて確定する。表にない項目を応答へ追加せず、LDB・FILE-001の属性からの類推や別名で項目名を決めない。同じ意味の項目は全表現で同じ名前とし、関連先の属性を平らに並べる場合は関連先の名前を接頭辞にする（例：`product_name`、`supplier_name`、`buyer_email`）。入れ子のオブジェクト（`coupon`、`buyer`、`user`、`categories` の要素）は関連先の項目名（`code`・`name` 等）をそのまま使う。
- 型の表記：`int`＝JSONの整数、`str`＝JSONの文字列、`bool`＝JSONの `true`／`false`、`datetime`＝秒単位の+09:00付きISO 8601文字列、`date`＝`YYYY-MM-DD` 文字列、`code`＝ADDR-009または本書で定めたコード値の文字列、`[...]`＝配列、`{...}`＝オブジェクト、型の末尾の `?`＝値なし（「なし」）のとき `null`。可否・在庫有無・低在庫・クーポンの適用可否はコード値でなく `bool` とする。
- 要求本文はJSONオブジェクトとし、入力を持たないAPI（5章で要求「本文なし」）は本文を解釈しない。本文の `int` 項目はJSONの整数だけを受け付け、`true`／`false`・文字列・小数部や指数表記を持つ数は `VALIDATION_ERROR` とする。`str` 項目にJSON文字列以外が来た場合も `VALIDATION_ERROR` とする。任意項目の省略と `null` は同じ扱い（指定なし）とし、未定義のキーは無視する（会員登録の利用者区分の項目を含む）。クエリの `int` は半角数字だけからなる値を10進で解釈し、それ以外は `VALIDATION_ERROR` とする。
- クエリの全項目（`page`・`category_id`・`sort`・`keyword`・日付・コード値等を含む）に共通して、値が0文字の場合（CMN-15の前後の空白の除去後に0文字となる場合を含む）は省略と同じに扱い、省略時の既定値（`page` は1（CMN-35）、`sort` は `newest`）を適用するか指定なしとする（例：`category_id=`・`page=` は `VALIDATION_ERROR` にしない）。5章の項目ごとの「0文字は指定なし」はこの共通規則の再掲である。
- `requested_quantity`（contextの `QUANTITY_LIMIT_EXCEEDED` と `INSUFFICIENT_STOCK` の要素）は例外表の「要求後の数量・要求数量」であり、FR-021は合算数量（カート内の現在の数量＋要求本文の `quantity`）、FR-022は変更後の数量（要求本文の `quantity`）、FR-030は明細の数量（カート内の現在の数量と同じ値）とする。要求本文の `quantity` そのものを意味しない（例：既存8個に3個追加→`current_quantity`＝8、`requested_quantity`＝11）。
- FR-040の仕入先の絞込みは内部ID（`supplier_id`）でなく業務キーの仕入先コード（`supplier_code`。FR-060の定義ファイル・FILE-001の `supplier_code` と同じ値）で受ける。どの応答も仕入先IDを返さず仕入先の一覧APIもないため、API利用者が知り得る値は定義ファイルの仕入先コードであり、初期化指定の投入後も採番を巻き戻さない（ADDR-012）内部IDと違って同じ値で指定できる。仕入先の一覧APIや応答項目は追加しない。
- 値なしは `null` で返しキーを省略しない。列挙値はADDR-009のコード値、一覧（FR-011・FR-032・FR-040・FR-041）は受領指定2.1のページング形式（`results`・`page`・`page_size`・`total_count`・`total_pages`）の `results` に5章の要素を入れる。
- エラーコード（HTTPステータス）：受領済みの `VALIDATION_ERROR`（400）・`AUTHENTICATION_REQUIRED`（401）・`INVALID_CREDENTIALS`（401）・`PAYMENT_DECLINED`（409）・`PAYMENT_SERVICE_ERROR`（502）に加え、`PERMISSION_DENIED`（403）、`NOT_FOUND`（404）、`INTERNAL_ERROR`（500）、業務エラー（409）の `EMAIL_ALREADY_REGISTERED`・`QUANTITY_LIMIT_EXCEEDED`・`INSUFFICIENT_STOCK`・`PRODUCT_NOT_AVAILABLE`・`CART_EMPTY`・`COUPON_ALREADY_APPLIED`・`COUPON_NOT_FOUND`・`COUPON_NOT_YET_VALID`・`COUPON_EXPIRED`・`MINIMUM_PURCHASE_NOT_MET`・`INVALID_ORDER_STATUS` を用いる。存在しないパスは `NOT_FOUND`、解析できないJSON本文・オブジェクトでない本文は `VALIDATION_ERROR`（`details` の `field` は `body`）とする。
- 定義済みパスへの未定義メソッドは `METHOD_NOT_ALLOWED`（405、`Allow` ヘッダー付き）とする。これはどのFRの業務・入力エラーでもないHTTPプロトコル上の誤りで、受領指定2.1の対応表（ERR-01〜ERR-08の区分）を変更・拡張するものではない。`NOT_FOUND` に寄せると存在するパスを存在しないと誤って通知し、DRF・HTTPの標準動作とも食い違うため405とする。OPTIONSも4章で定義しないメソッドとして認証の有無によらず同じ405とし、DRFのメタデータ（ビュー名・説明・レンダラー・パーサー等）を返さない（`DEFAULT_METADATA_CLASS` を `None` とする）。
- context の項目と型は5章の「エラーcontext」の行とする。他のコードは空オブジェクトとし、例外表が「判定に用いた値は含まない」とする場合（E-030-04、E-031-06、E-031-07）に値を加えない。
- `VALIDATION_ERROR` の `details` は不備のある全項目を要求項目名（5章）の `field` と日本語の `reason` で列挙する。FR-041の注文日（開始）＞注文日（終了）は `field` を `ordered_from` とする。
- DRFのレンダラー・パーサーはJSONだけとし、ブラウザ表示APIを提供しない。共通の例外ハンドラーでフレームワーク由来の404・405・解析エラーを含む全エラーを受領指定のエラー形式に変換し、スタックトレース・SQL・ファイルパス・ライブラリ名と版を含めない（NFR-SC-10）。

## 5. 共有コンポーネント境界（該当時のみ）

| コンポーネント | 責務 | 入力 | 出力 | 主要な依存・禁止事項 |
|---|---|---|---|---|
| 利用者・認証API（FR-001〜FR-004） | 会員登録・ログイン・ログアウト・利用者情報照会の要求・応答 | FR-001本文：`email`(str)・`password`(str)・`password_confirmation`(str)・`name`(str)。FR-002本文：`email`(str)・`password`(str)。FR-003・FR-004：本文なし | 利用者表現＝`user_id`(int)・`email`(str)・`name`(str)・`role`(code：`buyer`／`admin`)。FR-001（201）＝利用者表現＋`registered_at`(datetime)。FR-002（200）＝`token`(str)・`expires_at`(datetime)・`user`(利用者表現)。FR-003＝204本文なし。FR-004（200）＝利用者表現 | TASK-006がFR-001、TASK-005がFR-002〜FR-004を実装する。パスワード・パスワードハッシュを応答しない |
| 商品分類表現（FR-010） | 商品分類一覧の応答 | 本文なし・クエリなし | ページング形式でない配列（0件は空配列。FR-010手順2の順）。各要素＝`category_id`(int)・`code`(str)・`name`(str)・`parent_category_id`(int?、最上位はnull)・`level`(int、最上位が1の1〜3)・`display_order`(int) | TASK-007が実装する |
| 商品一覧・商品詳細表現（FR-011・FR-012） | 公開商品の検索結果と詳細の要求・応答 | FR-011クエリ：`category_id`(int)・`keyword`(str)・`sort`(code：`newest`／`price_asc`／`price_desc`／`name`、省略時`newest`)・`page`(int)。FR-012：パス`product_id`、本文なし | FR-011の`results`要素＝`product_id`(int)・`code`(str)・`name`(str)・`min_price`(int)・`min_price_incl_tax`(int)・`in_stock`(bool、在庫数量1以上の在庫単位があればtrue)・`categories`([{`category_id`(int)・`name`(str)}]、分類IDの昇順)。FR-012＝`product_id`(int)・`code`(str)・`name`(str)・`description`(str、0文字は空文字列)・`categories`(FR-011と同じ)・`skus`([{`sku_id`(int)・`sku`(str)・`spec_name`(str)・`price`(int)・`price_incl_tax`(int)・`stock_quantity`(int)・`in_stock`(bool、在庫数量1以上でtrue)}]、SKUの昇順) | TASK-007が実装する。仕入先・公開状態・登録日時を返さない |
| カート表現（FR-020〜FR-025） | カート照会・更新の要求と、更新後も同じ形のカート表現 | FR-021本文：`sku_id`(int)・`quantity`(int)。FR-022：パス`cart_item_id`、本文`quantity`(int)。FR-023：パス`cart_item_id`、本文なし。FR-024本文：`coupon_code`(str)。FR-020・FR-025：本文なし | `items`([{`cart_item_id`(int)・`sku_id`(int)・`sku`(str)・`product_id`(int)・`product_name`(str)・`spec_name`(str)・`unit_price`(int、現在の税抜単価)・`quantity`(int)・`line_amount`(int)・`stock_quantity`(int、現在の在庫数量)}]、追加した順)・`total_quantity`(int)・`coupon`({...}?、未適用はnull。`code`(str)・`name`(str)・`discount_type`(code)・`discount_value`(int)・`min_purchase_amount`(int)・`valid_from`(datetime)・`valid_to`(datetime)・`applicable`(bool)・`inapplicable_reason`(code?：`not_yet_valid`／`expired`／`minimum_purchase_not_met`／`cart_empty`、`applicable`がtrueのときnull))・`subtotal`・`discount_amount`・`discounted_subtotal`・`shipping_fee`・`tax_amount`・`total_amount`(いずれもint) | TASK-009が実装し、金額・適用可否はTASK-008の算出結果を使う。カートID・カート状態（ADDR-009）を返さない |
| 購入者向け注文詳細表現（FR-030・FR-031・FR-033・FR-034） | 注文確定・支払・照会・キャンセルの要求と、同じ形の注文詳細表現 | FR-030本文：`recipient_name`(str)・`postal_code`(str)・`prefecture`(str、CODE-006の2桁)・`address1`(str)・`address2`(str、任意)・`phone_number`(str)。FR-031：パス`order_id`、本文`mock_instruction`(code：`approve`／`decline`、任意で省略時`approve`。本文自体も省略可)。FR-033・FR-034：パス`order_id`、本文なし | `order_id`(int)・`order_number`(str)・`status`(code)・`ordered_at`(datetime)・`paid_at`・`shipped_at`・`delivered_at`・`cancelled_at`(いずれもdatetime?)・`tracking_number`(str?)・`items`([{`sku_id`(int)・`sku`(str)・`product_name`(str)・`spec_name`(str)・`unit_price`(int)・`quantity`(int)・`line_amount`(int)}]、追加した順、注文確定時点の値)・`coupon`({`code`(str)・`discount_type`(code)・`discount_value`(int)}?)・`subtotal`・`discount_amount`・`discounted_subtotal`・`shipping_fee`・`tax_amount`・`total_amount`(いずれもint)・`shipping_address`({`recipient_name`(str)・`postal_code`(str、半角数字7桁)・`prefecture`(str、2桁)・`address1`(str)・`address2`(str?)・`phone_number`(str、半角数字10桁または11桁)})・`status_history`([{`from_status`(code?、注文確定時はnull)・`to_status`(code)・`changed_at`(datetime)・`actor_role`(code：`buyer`／`admin`)}]、変更日時の昇順・同値は記録順)・`can_pay`(bool)・`can_cancel`(bool)。FR-030は201、他は200 | TASK-010が提供し、TASK-012・TASK-013が同じ表現を使う。`payments`・`actor_user_id`・`buyer` を含めない（MSG-04） |
| 管理者向け注文詳細表現（FR-042〜FR-045） | 管理者の注文照会・状態変更の要求と、同じ形の管理者向け注文詳細表現 | FR-042・FR-044・FR-045：パス`order_id`、本文なし。FR-043：パス`order_id`、本文`tracking_number`(str、任意。省略・null・0文字は記録しない) | 購入者向け注文詳細表現の全項目（`can_pay`を含む）に加え、`status_history`の各要素に`actor_user_id`(int)、`buyer`({`user_id`(int)・`email`(str)・`name`(str)})・`payments`([{`result`(code：`approved`／`declined`／`error`)・`amount`(int)・`transaction_reference`(str?、承認以外はnull)・`processed_at`(datetime)}]、処理日時の昇順・同値は記録順、なければ空配列)・`can_ship`(bool)・`can_deliver`(bool) | TASK-015が実装し、購入者向けの項目はTASK-010の表現と同じ名前・型にする |
| 一覧表現（FR-032・FR-040・FR-041） | 注文履歴・在庫単位一覧・管理者の注文一覧の要求と`results`の要素 | FR-032クエリ：`page`(int)。FR-040クエリ：`sku`(str)・`product_name`(str)・`supplier_code`(str、仕入先コードの完全一致。省略・0文字は指定なし、登録済みの仕入先コードでなければ`VALIDATION_ERROR`)・`low_stock_only`(`true`／`false`、0文字は指定なし)・`page`(int)。FR-041クエリ：`order_number`(str)・`status`(code、クエリの繰返しで複数、値なしは無視、重複は1つ)・`ordered_from`(date)・`ordered_to`(date)・`email`(str)・`page`(int) | FR-032要素＝`order_id`(int)・`order_number`(str)・`ordered_at`(datetime)・`status`(code)・`total_amount`(int)・`total_quantity`(int)。FR-040要素＝`sku_id`(int)・`sku`(str)・`product_id`(int)・`product_code`(str)・`product_name`(str)・`spec_name`(str)・`product_is_published`(bool)・`supplier_name`(str)・`price`(int)・`stock_quantity`(int)・`is_low_stock`(bool、在庫数量5以下でtrue)。FR-041要素＝`order_id`(int)・`order_number`(str)・`ordered_at`(datetime)・`buyer_email`(str)・`buyer_name`(str)・`status`(code)・`total_amount`(int)・`total_quantity`(int) | TASK-013がFR-032、TASK-014がFR-040、TASK-015がFR-041を実装する。`page_size`はFR-040が50、他は20 |
| エラーcontext（全API） | 業務エラーの判定に用いた値の機械判読用表現 | 各servicesの業務エラーと判定に用いた値 | `QUANTITY_LIMIT_EXCEEDED`＝{`sku_id`(int)・`max_quantity`(int、10)・`current_quantity`(int、カート内の当該在庫単位の現在の数量、明細なしは0)・`requested_quantity`(int、要求後の数量。4章)}。FR-030は追加した順で最初に該当した1明細。`INSUFFICIENT_STOCK`＝{`items`([{`sku_id`(int)・`sku`(str)・`requested_quantity`(int、要求後の数量。4章)・`stock_quantity`(int、現在の在庫数量)}]、追加した順。FR-021・FR-022は1件)}。`PRODUCT_NOT_AVAILABLE`＝{`sku_ids`([int]、追加した順)}。`COUPON_ALREADY_APPLIED`＝{`applied_coupon_code`(str)}。`COUPON_NOT_YET_VALID`・`COUPON_EXPIRED`＝{`valid_from`(datetime)・`valid_to`(datetime)}。`MINIMUM_PURCHASE_NOT_MET`＝{`min_purchase_amount`(int)・`subtotal`(int)}。`INVALID_ORDER_STATUS`＝{`current_status`(code)}。その他のコード＝{} | TASK-002が共通のエラー表現を提供し、各機能Taskが値を与える。キーの追加・改名をTaskで行わない |
