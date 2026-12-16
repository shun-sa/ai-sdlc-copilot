# ファイル定義書

本書は初期データ一括投入（FR-060）の定義ファイルの仕様を定義する。ファイル形式（JSON）・配置例（seed/initial_data.json）・実行コマンドは受領済みプロジェクト指定（inputs/minicommerce/provided-project-constraints.md 2.4）に従い、項目の意味・値域・違反時の扱いは機能要件6.26とデータ要件3章・10章を正本とする。JSONの構造・キー名は要件で指定されていないため、受領済みの命名規約（snake_case）に合わせてArchitectureが定めた定型詳細であり、変更が必要な場合はADDRからの設計変更要求で本書を改訂する。

## 1. 文書情報

| 項目 | 内容 |
| --- | --- |
| Document ID | DOC-FILE-001 |
| File Interface ID | `FILE-001` |
| 対象システム | MiniCommerce |
| ファイル名／論理名 | 初期データ定義ファイル（受領指定の配置例 seed/initial_data.json） |
| Version | 1.1 |
| Status | REVIEW（ADDR・独立Assurance前。run_id RUN-20261216T001912-3ab6e572） |
| Owner | Architecture Agent（SDLC Orchestrator配下） |
| Last Updated | 2026-12-16 |

## 2. 関連情報

| 種別 | ID / Path | 関係 |
| --- | --- | --- |
| Requirement | FR-060、NFR-OM-04、NFR-OM-11、NFR-OM-13、NFR-EN-04、NFR-SC-04、NFR-SC-06、NFR-SC-01、NFR-SC-15、NFR-SC-16、NFR-SC-25 | 定義ファイルによる一括投入、1回の操作での完了・初期化、ジョブ実行ログ（LOG-05）、異常時の全件取消し、UTF-8、全入力の検証、ログ・通知への個人情報出力禁止、パスワードの一方向変換、管理者の作成は本ファイルの投入のみ、パスワード条件、検証データは架空の値のみ |
| Use Case | UC-013（AC-UC-013-001〜AC-UC-013-011） | 運用者が定義ファイルから初期データを一括投入する |
| ADR | None（既存の有効なADDR・旧ADRなし。コマンドの実現方式・初期化指定の本番抑止はADDR候補CK-11、割引方式の値はCK-09） | 方式・技術判断は後続ADDR |
| External IF | None（本システム外の連携先はない。運用者がサーバー上で指定する内部ファイル。データ要件1.2で定義ファイルそのものは管理対象外） | 該当なし |
| Glossary | docs/requirements/glossary.md | 用語（初期データ一括投入、定義ファイル、業務キー等） |

## 3. ファイル概要

| 項目 | 内容 |
| --- | --- |
| 目的 | 稼働開始前の利用者（管理者・購入者）・仕入先・商品分類・商品・商品分類所属・在庫単位・クーポンの登録と、検証環境の初期化（初期化指定）に用いる |
| 方向 | INBOUND |
| 送信元 | 運用者（ACT-005）が本システム外で作成・保管する定義ファイル（DCN-08） |
| 送信先 | 初期データ一括投入コマンド（受領指定 python manage.py load_initial_data、appコンテナ内） |
| 生成契機 | 運用者が定義ファイルを指定して初期データ一括投入を実行したとき（定期実行しない。機能要件9章） |
| 生成／受信頻度 | 随時（稼働開始前の1回、検証環境の初期化時、稼働後のクーポン追加時） |
| 想定最大件数 | 稼働開始時：利用者7件、仕入先20件、商品分類30件、商品300件（所属600件）、在庫単位800件、クーポン0件（INI-01〜INI-07）。件数上限は要件で定めない |
| 想定最大サイズ | 未定（要件で規定なし） |
| 保持期間 | 本システムでは保持しない（定義ファイルの保管は運用者が本システム外で行う：DCN-08） |
| 再送・再取込 | 可。初期化指定なしの再実行は業務キー重複のE-060-05で何も追加しない。初期化指定ありの再実行は1回実行と同じデータ状態になる（機能要件6.26.9） |

## 4. ファイル物理仕様

| 項目 | 内容 |
| --- | --- |
| ファイル形式 | JSON |
| 文字コード | UTF-8（NFR-EN-04） |
| BOM | NO（BOMを付けない。BOM付きファイルの受理可否はOQ-FILE-002） |
| 改行コード | OTHER（JSONとして解釈できればLF・CRLFを問わない） |
| 区切り文字 | None（JSONの構文に従う） |
| 囲み文字 | JSON文字列の二重引用符 |
| エスケープ規則 | JSON（RFC 8259）の文字列エスケープ |
| ヘッダ | NONE |
| トレーラ | NONE |
| 圧縮 | NONE |
| 暗号化 | NONE（平文のパスワードを含むため、保管・受渡しは運用者が本システム外で管理する：DCN-08） |
| 拡張子 | .json |
| MIME Type | application/json |

## 5. ファイル命名規則

| 項目 | 内容 |
| --- | --- |
| Naming Pattern | 運用者がコマンド引数で指定する任意のパス。受領指定の例は seed/initial_data.json（appの作業ディレクトリ基準。リポジトリ上は app/seed/initial_data.json） |
| 日時基準 | N/A（ファイル名に日時を含めない） |
| 連番 | なし |
| 再送識別 | なし（重複は各データの業務キーで判定する） |
| 重複判定Key | 業務キー（メールアドレス（正規化後）、仕入先コード、分類コード、商品コード、SKU、クーポンコード） |

### 5.1 命名例

```text
seed/initial_data.json
```

## 6. レコード構成

| Record ID | Record Type | 出現条件 | 繰返し | 説明 |
| --- | --- | --- | --- | --- |
| REC-001 | OTHER（ルートオブジェクト） | 必須 | 1 | JSONオブジェクト1個。キーは users、suppliers、categories、products、skus、coupons のみ |
| REC-002 | DETAIL（users） | 任意（キー省略時は0行） | 0..N | 利用者1行＝配列の要素1個（JSONオブジェクト） |
| REC-003 | DETAIL（suppliers） | 任意 | 0..N | 仕入先1行 |
| REC-004 | DETAIL（categories） | 任意 | 0..N | 商品分類1行 |
| REC-005 | DETAIL（products） | 任意 | 0..N | 商品1行（所属分類を含む） |
| REC-006 | DETAIL（skus） | 任意 | 0..N | 在庫単位1行 |
| REC-007 | DETAIL（coupons） | 任意 | 0..N | クーポン1行 |

## 7. 項目定義

| Field ID | Record ID | Column No. | 項目名 | 論理名 | 型 | 桁数／長さ | 必須 | Null | Format | Default | 制約／Code Set | 説明 |
| --- | --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| FLD-001 | REC-001 | 1 | users | 利用者 | ARRAY | 0件以上 | NO | DENY | JSON配列 | 空配列 | 要素はREC-002 | 省略時は0行 |
| FLD-002 | REC-001 | 2 | suppliers | 仕入先 | ARRAY | 0件以上 | NO | DENY | JSON配列 | 空配列 | 要素はREC-003 | 省略時は0行 |
| FLD-003 | REC-001 | 3 | categories | 商品分類 | ARRAY | 0件以上 | NO | DENY | JSON配列 | 空配列 | 要素はREC-004 | 省略時は0行 |
| FLD-004 | REC-001 | 4 | products | 商品 | ARRAY | 0件以上 | NO | DENY | JSON配列 | 空配列 | 要素はREC-005 | 省略時は0行 |
| FLD-005 | REC-001 | 5 | skus | 在庫単位 | ARRAY | 0件以上 | NO | DENY | JSON配列 | 空配列 | 要素はREC-006 | 省略時は0行 |
| FLD-006 | REC-001 | 6 | coupons | クーポン | ARRAY | 0件以上 | NO | DENY | JSON配列 | 空配列 | 要素はREC-007 | 省略時は0行 |
| FLD-007 | REC-002 | 1 | email | メールアドレス | STRING | 正規化後1〜254 | YES | DENY | メールアドレス形式 | None | 業務キー。正規化後に一意（DQ-01） | ATTR-ENT-001-002 |
| FLD-008 | REC-002 | 2 | password | パスワード（平文） | STRING | 8〜64 | YES | DENY | 英字・数字を各1文字以上。前後空白を除去しない | None | 英小文字化した値が正規化後のメールアドレスと一致しない | ATTR-ENT-001-003の元値。保持・出力しない |
| FLD-009 | REC-002 | 3 | name | 氏名 | STRING | 1〜50 | YES | DENY | 前後空白除去後 | None | None | ATTR-ENT-001-004 |
| FLD-010 | REC-002 | 4 | role | 利用者区分 | CODE | None | YES | DENY | buyer または admin | None | CODE-001 | ATTR-ENT-001-005 |
| FLD-011 | REC-003 | 1 | code | 仕入先コード | STRING | 1〜20 | YES | DENY | 半角英大文字・数字・ハイフン | None | 業務キー（DQ-02） | ATTR-ENT-002-002 |
| FLD-012 | REC-003 | 2 | name | 仕入先名 | STRING | 1〜100 | YES | DENY | None | None | None | ATTR-ENT-002-003 |
| FLD-013 | REC-004 | 1 | code | 分類コード | STRING | 1〜30 | YES | DENY | 半角英小文字・数字・ハイフン | None | 業務キー（DQ-03） | ATTR-ENT-003-002 |
| FLD-014 | REC-004 | 2 | name | 分類名 | STRING | 1〜50 | YES | DENY | None | None | 同じ親の中で一意（DQ-04） | ATTR-ENT-003-003 |
| FLD-015 | REC-004 | 3 | parent_code | 親分類（分類コード） | STRING | 1〜30 | NO | ALLOW | 分類コード | 値なし（最上位） | 定義ファイル内、初期化指定なしの場合は登録済みも含む分類コード。4階層目以降・循環は違反 | ATTR-ENT-003-004 |
| FLD-016 | REC-004 | 4 | display_order | 表示順 | INTEGER | 0〜999 | NO | DENY | JSONの整数 | 0 | None | ATTR-ENT-003-006 |
| FLD-017 | REC-005 | 1 | code | 商品コード | STRING | 1〜20 | YES | DENY | 半角英大文字・数字・ハイフン | None | 業務キー（DQ-05） | ATTR-ENT-004-002 |
| FLD-018 | REC-005 | 2 | name | 商品名 | STRING | 1〜100 | YES | DENY | None | None | None | ATTR-ENT-004-003 |
| FLD-019 | REC-005 | 3 | description | 商品説明 | STRING | 0〜2000 | NO | DENY | None | 0文字 | None | ATTR-ENT-004-004 |
| FLD-020 | REC-005 | 4 | is_published | 公開状態 | BOOLEAN | None | NO | DENY | JSONの true（公開）または false（非公開） | true | None | ATTR-ENT-004-005 |
| FLD-021 | REC-005 | 5 | category_codes | 所属分類 | ARRAY | 0件以上 | NO | DENY | 分類コード文字列の配列 | 空配列 | 各コードが存在し、同じ商品で重複しない（DQ-06） | ENT-005を所属分類ごとに1件生成 |
| FLD-022 | REC-005 | 6 | registered_at | 登録日時 | DATETIME | None | NO | ALLOW | ISO 8601、+09:00付き（例 2027-03-31T10:00:00+09:00） | 投入時刻 | 秒未満は切り捨て | ATTR-ENT-004-006 |
| FLD-023 | REC-006 | 1 | sku | SKU | STRING | 1〜32 | YES | DENY | 半角英大文字・数字・ハイフン | None | 業務キー（DQ-07） | ATTR-ENT-006-004 |
| FLD-024 | REC-006 | 2 | product_code | 商品（商品コード） | STRING | 1〜20 | YES | DENY | 商品コード | None | 定義ファイル内、初期化指定なしの場合は登録済みも含む | ATTR-ENT-006-002 |
| FLD-025 | REC-006 | 3 | supplier_code | 仕入先（仕入先コード） | STRING | 1〜20 | YES | DENY | 仕入先コード | None | 同上 | ATTR-ENT-006-003 |
| FLD-026 | REC-006 | 4 | spec_name | 規格名 | STRING | 1〜50 | YES | DENY | None | None | None | ATTR-ENT-006-005 |
| FLD-027 | REC-006 | 5 | price | 税抜価格 | INTEGER | 0〜9,999,999 | YES | DENY | JSONの整数（円） | None | None | ATTR-ENT-006-006。受領指定2.1の税抜価格の項目名 price に合わせる |
| FLD-028 | REC-006 | 6 | stock_quantity | 在庫数量 | INTEGER | 0〜99,999 | YES | DENY | JSONの整数 | None | None | ATTR-ENT-006-007 |
| FLD-029 | REC-007 | 1 | code | クーポンコード | STRING | 1〜20 | YES | DENY | 半角英大文字・数字・ハイフン | None | 業務キー（DQ-08） | ATTR-ENT-007-001 |
| FLD-030 | REC-007 | 2 | name | 表示名 | STRING | 1〜50 | YES | DENY | None | None | None | ATTR-ENT-007-002 |
| FLD-031 | REC-007 | 3 | discount_type | 割引方式 | CODE | None | YES | DENY | CODE-003の外部表現値（OQ-FILE-001） | None | 定額または定率 | ATTR-ENT-007-003 |
| FLD-032 | REC-007 | 4 | discount_value | 割引値 | INTEGER | 定額1〜9,999,999、定率1〜100 | YES | DENY | JSONの整数 | None | 割引方式の範囲（DQ-16） | ATTR-ENT-007-004 |
| FLD-033 | REC-007 | 5 | min_purchase_amount | 最低購入金額 | INTEGER | 0〜9,999,999 | NO | DENY | JSONの整数（円） | 0 | None | ATTR-ENT-007-005 |
| FLD-034 | REC-007 | 6 | valid_from | 有効開始日時 | DATETIME | None | YES | DENY | ISO 8601、+09:00付き | None | valid_to 以前（DQ-15） | ATTR-ENT-007-006 |
| FLD-035 | REC-007 | 7 | valid_to | 有効終了日時 | DATETIME | None | YES | DENY | ISO 8601、+09:00付き | None | valid_from 以降 | ATTR-ENT-007-007 |

### 7.1 固定長項目位置（固定長のみ）

| Field ID | Start Position | Length | Padding | Alignment | 備考 |
| --- | ---: | ---: | --- | --- | --- |
| 該当なし | 該当なし | 該当なし | 該当なし | 該当なし | JSON形式のため固定長の項目位置を持たない |

## 8. 編集・変換ルール

| Rule ID | 対象Field / Record | 条件 | 変換・編集内容 | 異常時 |
| --- | --- | --- | --- | --- |
| FILE-RULE-001 | REC-002〜REC-007の文字列項目（FLD-008を除く） | 常に | 前後の空白（半角スペース・全角スペース・タブ・改行）を除去してから判定・登録する（CMN-15）。全角・半角の相互変換はしない | 除去後に値域違反ならE-060-04 |
| FILE-RULE-002 | FLD-007 | 常に | 全体の英字を小文字に変換する。他のコードは大文字・小文字を変換しない（機能要件6.26.4手順4） | 形式違反はE-060-04 |
| FILE-RULE-003 | FLD-016、FLD-019〜FLD-022、FLD-033 | 省略時 | 既定値を設定（表示順0、商品説明0文字、公開状態は公開、所属分類なし、登録日時は投入時刻、最低購入金額0） | None |
| FILE-RULE-004 | REC-002〜REC-007 | 常に | 行番号＝各配列での記載順に1から付けた番号。違反通知（データ名・行番号・項目名・理由）に用いる | None |
| FILE-RULE-005 | FLD-015、FLD-021、FLD-024、FLD-025 | 常に | 参照は業務キーで解決する。初期化指定ありは定義ファイル内のみ、なしは登録済みデータも参照先に含める（DCN-08） | 参照先なし・4階層目以降・循環はE-060-05 |
| FILE-RULE-006 | REC-002〜REC-007 | 登録時 | 各データの行は記載順に登録し、これを登録順とする（CMN-39） | None |
| FILE-RULE-007 | REC-002、REC-006 | 登録時 | 利用者の登録日時・在庫単位の更新日時・監査ログの発生日時は投入時刻（処理開始時刻） | None |
| FILE-RULE-008 | FLD-008 | 登録時 | ソルト付き一方向変換した値だけを保持し、平文は保持・出力しない（CMN-06、NFR-SC-01） | None |
| FILE-RULE-009 | REC-001〜REC-007 | 解釈時 | JSONとして解釈できない、ルートがオブジェクトでない、未定義のトップレベルキーがある、FLD-001〜FLD-006が配列でない、配列の要素がオブジェクトでない場合は記載形式の誤りとする | E-060-03 |
| FILE-RULE-010 | REC-002〜REC-007の各項目 | 解釈時 | 必須項目の欠落、型の不一致（数値・日時・真偽として解釈できない）、未定義の項目キー、文字数・文字種・範囲・選択肢の違反は値域の違反とし、中断せず全件記録する | E-060-04 |

## 9. 整合性・Control情報

| 項目 | ルール |
| --- | --- |
| 件数整合 | 投入件数＝各配列の要素数（商品分類所属はFLD-021の要素数の合計）。成功時に運用者へ示す件数・監査ログの詳細と一致すること |
| 金額等の集計整合 | N/A（在庫数量の合計が定義ファイルの合計と一致することを投入後の確認で用いる：INI-06） |
| 一意性 | 業務キーの定義ファイル内重複は2回目以降の行を違反とする。初期化指定なしは登録済みデータとの重複も違反（E-060-05） |
| 並び順 | 各配列の記載順に登録する。配列間の記載順序は問わない（参照は業務キーで解決） |
| Checksum / Hash | N/A |
| Control ID | N/A |

## 10. 入出力・転送条件

| 項目 | 内容 |
| --- | --- |
| Transfer Method | サーバー上のファイルパスをコマンド引数で指定（Web画面・Web APIからは受け付けない：CMN-37） |
| Location / Path | 論理パス seed/initial_data.json（appの作業ディレクトリ基準）または運用者が指定するパス |
| 認証・認可 | サーバーへのログイン権限を持つ運用者（ACT-005）。本システムの認証機能の対象外 |
| Polling / Event | 運用者の実行（Event） |
| Timeout | N/A |
| Retry | 自動再試行なし（E-060-06）。運用者が定義ファイルを修正して再実行する（NFR-OM-13） |
| Atomicity | 削除（初期化指定時）と登録は全件成功か無変更。失敗時も監査ログ（結果＝失敗）を1件残す（CMN-21。実現方式はCK-11） |
| Archive | N/A（本システムは定義ファイルを保管しない） |
| Delete | N/A（運用者が本システム外で管理） |

## 11. 異常・Reject処理

| Error ID | 検出条件 | 処理 | 利用者／連携先への通知 | Log / Evidence | Retry |
| --- | --- | --- | --- | --- | --- |
| FILE-ERR-001 | 定義ファイル未指定、または初期化指定以外の実行条件の指定（E-060-01） | 全件Rollback（削除・登録しない） | 指定が誤っている旨と指定できる内容 | 監査ログ（初期データ一括投入、失敗、全データ0件） | 修正後に再実行可 |
| FILE-ERR-002 | 指定ファイルが存在しない・読み込めない（E-060-02） | 全件Rollback | 定義ファイルが見つからない旨と指定されたファイル | 監査ログ（失敗） | 修正後に再実行可 |
| FILE-ERR-003 | UTF-8でない、または記載形式の誤り（FILE-RULE-009、E-060-03） | 全件Rollback | 解釈できない旨と理由（文字コード・記載形式） | 監査ログ（失敗） | 修正後に再実行可 |
| FILE-ERR-004 | 値域の違反（FILE-RULE-010、E-060-04） | 全件Rollback（初期化指定ありでも削除しない） | 違反全件のデータ名・行番号・項目名・理由（値は示さない）と何も投入しなかった旨。FILE-ERR-005と同時はまとめて通知 | 監査ログ（失敗）。ジョブ実行ログ（LOG-05：違反内容。値は出力しない） | 修正後に再実行可 |
| FILE-ERR-005 | 一意性・参照整合性の違反（E-060-05） | 全件Rollback | FILE-ERR-004と同じ形式 | 監査ログ（失敗）。ジョブ実行ログ（LOG-05：違反内容。値は出力しない） | 修正後に再実行可 |
| FILE-ERR-006 | 参照・削除・登録・監査ログ記録中のシステム障害（E-060-06） | 全件Rollback（処理前の状態に戻す） | システム障害のため何も投入しなかった旨（内部の詳細は含めない） | アプリケーションログ（LOG-02）に障害の詳細。監査ログ（失敗。記録できない障害を除く） | 自動再試行なし。運用者が再実行 |

### 11.1 部分成功の扱い

- 全件成功のみ（行単位の部分成功は許可しない。FR-060、NFR-OM-13）。
- 違反を1件でも検出した場合、または障害が発生した場合は、監査ログ以外のデータを処理前の状態から変化させない（初期化指定ありでも既存データを削除しない）。失敗の監査ログ1件だけを残す。

## 12. Security / Privacy

- Data Classification: 機密（CLS-03：メールアドレス・氏名）と厳秘（CLS-04：パスワード平文）を含む。その他は公開（CLS-01）・社外秘（CLS-02）。
- Personal / Sensitive Data: 有（利用者のメールアドレス・氏名・平文パスワード）。検証環境では架空の値のみを用いる（DCN-15、Steering 7章、NFR-SC-25）。実値は本書・リポジトリに書かない。
- Verification File: リポジトリに含める検証用定義ファイル（seed/initial_data.json）の固定の架空パスワードはENV-01の検証専用とし、本番相当の投入（本番環境への初期データ一括投入）では使わない。本番の管理者の初期パスワードは運用者が管理者ごとにNFR-SC-16の条件で作成し、共通の値を使わない（VUL-08、NFR-MG-03）。
- Encryption at Rest: 本システムでは定義ファイルを保管しない。保管・受渡しは運用者が本システム外で管理する（DCN-08）。
- Encryption in Transit: N/A（サーバー上のファイルを直接読み込む）。
- Masking / Redaction: 結果通知・アプリケーションログ・監査ログにパスワード・メールアドレス・氏名・項目の値を出力しない（マスキングではなく出力しない。NFR-SC-06、CMN-25）。
- Access Control: サーバーにログインできる運用者のみが実行する。Web画面・Web APIからの起動手段を提供しない（CMN-37、NFR-SC-15）。初期化指定は検証環境に限り、本番環境では使わない（UPD-33、DCN-07。抑止手段はCK-11）。

## 13. 検証・テスト観点

| Verification ID | 観点 | 条件／入力 | 期待される設計上の結果 | 関連Requirement |
| --- | --- | --- | --- | --- |
| FILE-V-001 | 正常形式 | 全6種類を含む妥当な定義ファイル（初期化指定なし） | 全件登録、データ別件数を通知、監査ログ（成功・詳細に件数）1件、ジョブ実行ログ（LOG-05：データ別件数） | FR-060、UC-013、NFR-OM-11 |
| FILE-V-002 | 初期化指定 | 注文・カートが存在する検証環境で初期化指定ありの妥当なファイル | 監査ログ以外の全データ削除後に投入、注文・カート0件、既存の監査ログが残り1件増える | FR-060、NFR-OM-04 |
| FILE-V-003 | 形式不正 | JSON構文誤り・ルートが配列・未定義トップレベルキー | E-060-03、何も変更しない、監査ログ（失敗）1件 | FR-060、NFR-OM-13 |
| FILE-V-004 | 値域違反の全件通知 | 複数データ・複数行に値域違反と業務キー重複を混在 | E-060-04とE-060-05の違反を全件まとめて通知（値を含まない）、投入件数0 | FR-060、NFR-OM-13、NFR-SC-06 |
| FILE-V-005 | 参照・階層 | 存在しない親分類・4階層目・循環・存在しない商品コード | E-060-05、何も変更しない | FR-060 |
| FILE-V-006 | 再実行 | 同じファイルを初期化指定なしで2回実行 | 2回目はE-060-05でデータが追加されない | FR-060、NFR-OM-13 |
| FILE-V-007 | 機密情報 | パスワード・メールアドレス・氏名を含むファイルを投入 | 通知・アプリケーションログ・監査ログに値が出力されず、パスワードは一方向変換値のみ保持し、記載パスワードでログインできる | NFR-SC-01、NFR-SC-06 |
| FILE-V-008 | 文字コード | 日本語の値を含むUTF-8ファイル | 投入前と同じ文字で登録される | NFR-EN-04 |

## 14. Open Questions

| Question ID | 内容 | 影響 | 解決先 | 状態 |
| --- | --- | --- | --- | --- |
| OQ-FILE-001 | FLD-031（割引方式）の値。データ要件CD-03の外部表現が未確定（OQ-LDB-002） | クーポンを含む定義ファイルの作成・試験データ | ADDR（CK-09） | OPEN |
| OQ-FILE-002 | BOM付きUTF-8ファイルを受理するか（受理しない場合はE-060-03） | 運用者のファイル作成手順・試験 | ADDR（CK-11）または実装時に本書の差戻し | OPEN |
| OQ-FILE-003 | 初期化指定を本番環境で実行させない抑止手段（Steering 7章、DCN-07） | 本番データの7年保存（NFR-LG-03） | ADDR（CK-11、CK-13） | OPEN |

## 15. Change History

| Version | Date | Change | Reason | Related ID |
| --- | --- | --- | --- | --- |
| 1.0 | 2026-12-16 | 初版作成（REC-001〜REC-007、FLD-001〜FLD-035） | Architecture工程の新規Run（RUN-20261216T001912-3ab6e572）。FR-060の定義ファイル仕様 | FR-060、UC-013 |
| 1.1 | 2026-12-16 | ジョブ実行ログ（LOG-05）・エラーログ（LOG-02）の記録先をFILE-ERR-004〜FILE-ERR-006・FILE-V-001に明記。検証用定義ファイルの架空パスワードをENV-01専用とし本番の管理者初期パスワードは管理者ごとに作成する旨を12章に追加 | 独立Quality Review（QR-ARCH-002）とSecurity Review（SR-ARCH-001、SR-ARCH-002）の指摘。共通ループcycle=1 | NFR-OM-11、NFR-SC-15、NFR-SC-16、NFR-SC-25 |
