# 結合試験 Error Report（RUN-20261216T001912-3ab6e572、execution_round=1）

- 実施範囲：FUNCTIONAL_STATIC_20261215（completion_basis=EXPERIMENT_EXECUTION_TARGETS）
- エラー件数：14（原因別 {'TEST_ERROR': 13, 'IMPLEMENTATION_ERROR': 1}）

| Case ID | 段階 | 要件 | 結果 | 原因分類 | 箇所 | 原因 | 解決 |
|---|---|---|---|---|---|---|---|
| IT-019 | INITIAL | FR-026, FR-030 | FAIL | TEST_ERROR | app/cart/tests/integration/test_cart_integration.py:250-254 | 試験の手順の誤り：現在日時を2027-05-01へ進めた後も2027-04-10に発行した Web API のログイン状態（有効期間24時間）を使ったため401となった（NFR-SC-08 どおりの応答）。日時を進めた後にログインし直す必要がある | 未 |
| IT-032 | INITIAL | FR-042, FR-043, FR-044 | FAIL | TEST_ERROR | app/orders/tests/integration/test_order_flow_integration.py:419-422 | 試験の手順の誤り：現在日時を24時間進めた後も期限切れの管理者のログイン状態を使ったため出荷登録が401となった | 未 |
| IT-034 | INITIAL | FR-001, FR-002, FR-011, FR-012, FR-021, FR-024, FR-030, FR-031, FR-032, FR-033, FR-041, FR-042, FR-043, FR-044 | FAIL | TEST_ERROR | app/orders/tests/integration/test_order_flow_integration.py:494-501 | 試験の手順の誤り：現在日時を1日・2日進めた後も期限切れのログイン状態を使ったため401となった | 未 |
| IT-058 | INITIAL | NFR-SC-04, FR-001, FR-002, FR-011, FR-021, FR-024, FR-030, FR-031, FR-040, FR-041, FR-043 | FAIL | TEST_ERROR | app/common/tests/integration/test_security_integration.py:176-179 | 試験の判定の誤り：画面が入力値を URL エンコードしてページ移動のリンクへ保持した値（例 1%27+UNION+SELECT+password+FROM...）を内部情報（SQL 文）と誤検出した。利用者の入力の再表示（全形式）は内部情報から除いて判定する必要がある | 未 |
| IT-060 | INITIAL | NFR-SC-10 | FAIL | TEST_ERROR | app/common/tests/integration/test_security_integration.py:231, 244-254 | 試験クライアントの設定の誤り：Django テストクライアントの既定（raise_request_exception=True）により、handler500 が返す応答の代わりに例外が試験へ再送出された。実際の応答（500・SCR-901）を検査するには再送出を無効にする必要がある | 未 |
| IT-064 | INITIAL | NFR-SC-06 | FAIL | TEST_ERROR | app/common/tests/integration/test_logging_integration.py:105-110 | 試験の検索語の誤り：都道府県コード「27」を部分文字列で全ログから検索したため、日時・所要時間の数字に一致した。都道府県は項目名・完全一致の値で検査する必要がある | 未 |
| IT-065 | INITIAL | NFR-OM-01 | FAIL | TEST_ERROR | app/common/tests/integration/test_logging_integration.py:129 | 試験の期待値の誤り：アクセスログの件数に要件にない固定の閾値（50件超）を置いた。要求ごとに1件である（47件）ことは要件どおり | 未 |
| IT-077 | INITIAL | NFR-US-02 | FAIL | IMPLEMENTATION_ERROR | app/web/static/web/css/site.css:2（body { min-width: 1280px; }） | NFR-US-02 不適合：表示領域 1280×720（Chrome 159・Edge 159、表示倍率100%）で縦スクロールバーが表示される画面（14画面中7画面、先頭 SCR-001 '/'）は表示幅が1265px となり、body の min-width 1280px により文書幅1280px＞表示幅1265px の横スクロールバーが出る。期待値：全画面で scrollWidth ≦ clientWidth（NFR-US-02 目標値・検証方法） | 未 |
| IT-089 | INITIAL | NFR-AV-01 | FAIL | TEST_ERROR | app/config/tests/integration/test_static_review_integration.py:94-95 | 試験の解析の誤り：compose.yaml を最初の「volumes:」（db サービス内）で区切ったため app サービスを抽出できなかった | 未 |
| IT-110 | INITIAL | NFR-SC-07 | FAIL | TEST_ERROR | app/config/tests/integration/test_static_review_integration.py:480 | 試験の前提の誤り：作業ツリーは未コミット（app/・compose.yaml・.env.example が未追跡）であり、.env.example が Git の追跡対象であることを前提にした。要件は .env をリポジトリに含めず .env.example を置くこと（無視対象でないこと） | 未 |
| IT-112 | INITIAL | NFR-SC-11 | FAIL | TEST_ERROR | reports/integration-test/scoped-command-spec.json（case_checks の python） | 試験環境の設定の誤り：Windows の venv は基底の python.exe で実行されるため、Runner の子プロセスの python が venv でない Python に解決され、依存ライブラリのメタデータが見つからなかった（照合自体を実行できていない） | 未 |
| IT-120 | INITIAL | NFR-SC-19 | FAIL | TEST_ERROR | reports/integration-test/scoped-command-spec.json（environment） | 試験環境の設定の誤り：ENV-01 の設定値（.env.example：SECURE_COOKIES=false 等）を Runner の環境に与えなかったため本番安全側の既定（Secure Cookie）となり、HTTP の試験クライアントがセッション Cookie を送らなかった | 未 |
| IT-122 | INITIAL | NFR-SC-29 | FAIL | TEST_ERROR | app/common/tests/integration/dast_prepare.py:153 | 試験の準備手順の誤り：診断用の注文の在庫単位を商品一覧の先頭商品から選んだが、初期データの先頭商品（ST-0401）は全規格が在庫切れで準備が失敗し、ZAP の4診断が設定ファイルなしで終了した（診断自体を実行できていない） | 未 |
| IT-GF-036 | GAP_FILL | NFR-LG-07 | FAIL | TEST_ERROR | app/common/tests/integration/test_security_integration.py:176-179, 231 | 共有するテスト関数の IT-TE-04（試験クライアントの例外の再送出）と IT-TE-05（入力の再表示の誤検出）による失敗 | 未 |
