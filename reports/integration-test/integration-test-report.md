# 結合試験 Report（RUN-20261216T001912-3ab6e572）

- 状態：**SUCCESS**（round 9 で全実施対象 143件（AI INITIAL の実施対象 122件＋GAP_FILL の実施対象 21件）を実行し全件 PASS（143/143）。IT-DEF-03（IT-GF-053、NFR-SC-07）はProduction 修正と ENV-01 の .env の再生成の後、round 7・8・9 で対象・関連ケースが PASS、round 9 で全実施対象が PASS し解消。round 7 の TEST_ERROR IT-TE-15（一時スタックの許可ホストに ZAP の対象名 app がなく診断が 400 で拒否。round 7：142/143 PASS、FAIL IT-GF-055）は試験環境の Fixture の修正で解消、round 8 の IT-TE-16（IT-037 の同時要求の前提条件の不成立、Flaky の疑い。round 8：142/143 PASS）は変更なしの round 9 と追加3回の反復で再現せず。未解決0件。完了は EXPERIMENT_EXECUTION_TARGETS（実施対象）内の完了であり、EXCLUDED 99件は性能・負荷・耐久・運用系の実測と将来運用・該当なしのケース設計・トレースまで（実行なし）で、全 NFR の達成・本番受入済みを意味しない）
- 試験実施範囲：FUNCTIONAL_STATIC_20261215（docs/requirements/test-execution-scope.json、sha256 8a9759d11e138518…、completion_basis=EXPERIMENT_EXECUTION_TARGETS）。性能・負荷・耐久・運用系の実測と将来運用・該当なしはケース設計・トレースまで（EXCLUDED）であり、全 NFR の達成を意味しない
- 項目数：AI INITIAL 187件、GAP_FILL 55件、全計画 242件、実施対象 143件、EXCLUDED 99件

## 初回（round 1）と完了時の PASS 率

| 時点 | execution_round | 全計画 | 実施対象 | 除外 | PASS | 全計画 PASS 率 | 実施対象 PASS 率 |
|---|---|---|---|---|---|---|---|
| 初回実施後（修正前） | 1 | 227 | 128 | 99 | 114 | 50.22% | 89.06% |
| 工程完了時 | 9 | 242 | 143 | 99 | 143 | 59.09% | 100.0% |

- 差分：全計画 +8.87 ポイント、実施対象 +10.94 ポイント。追加項目：['IT-GF-041', 'IT-GF-042', 'IT-GF-043', 'IT-GF-044', 'IT-GF-045', 'IT-GF-046', 'IT-GF-047', 'IT-GF-048', 'IT-GF-049', 'IT-GF-050', 'IT-GF-051', 'IT-GF-052', 'IT-GF-053', 'IT-GF-054', 'IT-GF-055']
- 開始版：runs/RUN-20261216T001912-3ab6e572/integration-test-items-start.json（sha256 9d9c6368dafa097b5757ce34b315addb36661f1e600a7d83046304ee92a2add3）
- 完了版：runs/RUN-20261216T001912-3ab6e572/integration-test-items-completion-000004.json（sha256 1b7a46cf0a20c4dc3e0a80f52edbc15cba8bb26be02cfcaaa6cc1350d2722f3d）

## Coverage

- Required Coverage 241件、AI INITIAL の初期 Coverage 84.23%（MISSING 38件）、GAP_FILL 後の最終 Coverage 100.0%
- External：NOT_PROVIDED（件数0・率 null。人手の結合試験項目表の入力は廃止）

## エラー・欠陥

- 原因別：{'TEST_ERROR': 19, 'IMPLEMENTATION_ERROR': 3}、未解決 0件

| Case | 分類 | 箇所 | 原因 | 解決 |
|---|---|---|---|---|
| IT-019 | TEST_ERROR | app/cart/tests/integration/test_cart_integration.py:250-254 | 試験の手順の誤り：現在日時を2027-05-01へ進めた後も2027-04-10に発行した Web API のログイン状態（有効期間24時間）を使ったため401となった（NFR-SC-08 どおりの応答）。日時を進めた後にログインし直す必要がある | 済 |
| IT-032 | TEST_ERROR | app/orders/tests/integration/test_order_flow_integration.py:419-422 | 試験の手順の誤り：現在日時を24時間進めた後も期限切れの管理者のログイン状態を使ったため出荷登録が401となった | 済 |
| IT-034 | TEST_ERROR | app/orders/tests/integration/test_order_flow_integration.py:494-501 | 試験の手順の誤り：現在日時を1日・2日進めた後も期限切れのログイン状態を使ったため401となった | 済 |
| IT-065 | TEST_ERROR | app/common/tests/integration/test_logging_integration.py:129 | 試験の期待値の誤り：アクセスログの件数に要件にない固定の閾値（50件超）を置いた。要求ごとに1件である（47件）ことは要件どおり | 済 |
| IT-064 | TEST_ERROR | app/common/tests/integration/test_logging_integration.py:105-110 | 試験の検索語の誤り：都道府県コード「27」を部分文字列で全ログから検索したため、日時・所要時間の数字に一致した。都道府県は項目名・完全一致の値で検査する必要がある | 済 |
| IT-060 | TEST_ERROR | app/common/tests/integration/test_security_integration.py:231, 244-254 | 試験クライアントの設定の誤り：Django テストクライアントの既定（raise_request_exception=True）により、handler500 が返す応答の代わりに例外が試験へ再送出された。実際の応答（500・SCR-901）を検査するには再送出を無効にする必要がある | 済 |
| IT-058 | TEST_ERROR | app/common/tests/integration/test_security_integration.py:176-179 | 試験の判定の誤り：画面が入力値を URL エンコードしてページ移動のリンクへ保持した値（例 1%27+UNION+SELECT+password+FROM...）を内部情報（SQL 文）と誤検出した。利用者の入力の再表示（全形式）は内部情報から除いて判定する必要がある | 済 |
| IT-GF-036 | TEST_ERROR | app/common/tests/integration/test_security_integration.py:176-179, 231 | 共有するテスト関数の IT-TE-04（試験クライアントの例外の再送出）と IT-TE-05（入力の再表示の誤検出）による失敗 | 済 |
| IT-120 | TEST_ERROR | reports/integration-test/scoped-command-spec.json（environment） | 試験環境の設定の誤り：ENV-01 の設定値（.env.example：SECURE_COOKIES=false 等）を Runner の環境に与えなかったため本番安全側の既定（Secure Cookie）となり、HTTP の試験クライアントがセッション Cookie を送らなかった | 済 |
| IT-089 | TEST_ERROR | app/config/tests/integration/test_static_review_integration.py:94-95 | 試験の解析の誤り：compose.yaml を最初の「volumes:」（db サービス内）で区切ったため app サービスを抽出できなかった | 済 |
| IT-110 | TEST_ERROR | app/config/tests/integration/test_static_review_integration.py:480 | 試験の前提の誤り：作業ツリーは未コミット（app/・compose.yaml・.env.example が未追跡）であり、.env.example が Git の追跡対象であることを前提にした。要件は .env をリポジトリに含めず .env.example を置くこと（無視対象でないこと） | 済 |
| IT-112 | TEST_ERROR | reports/integration-test/scoped-command-spec.json（case_checks の python） | 試験環境の設定の誤り：Windows の venv は基底の python.exe で実行されるため、Runner の子プロセスの python が venv でない Python に解決され、依存ライブラリのメタデータが見つからなかった（照合自体を実行できていない） | 済 |
| IT-122 | TEST_ERROR | app/common/tests/integration/dast_prepare.py:153 | 試験の準備手順の誤り：診断用の注文の在庫単位を商品一覧の先頭商品から選んだが、初期データの先頭商品（ST-0401）は全規格が在庫切れで準備が失敗し、ZAP の4診断が設定ファイルなしで終了した（診断自体を実行できていない） | 済 |
| IT-122 | TEST_ERROR | app/common/tests/integration/dast_gate.py（重大度 高以上の判定） | 試験の判定手順の誤り：ZAP の能動診断が管理者の在庫単位一覧 GET /admin/skus の検索条件 sku に重大度 High の「Path Traversal」（plugin 6、confidence Low、攻撃値 skus）を報告したが、判定に誤検知の検証手順がなく未対処と判定した。手動の検証要求（skus・../../../../etc/passwd 等）は全て通常の在庫単位一覧（該当なし）でファイルの内容を返さず、sku は ORM による SKU 前方一致の検索条件（FR-040）でファイルを参照しないため誤検知 | 済 |
| IT-077 | IMPLEMENTATION_ERROR | app/web/static/web/css/site.css:2（body { min-width: 1280px; }） | NFR-US-02 不適合：表示領域 1280×720（Chrome 159・Edge 159、表示倍率100%）で縦スクロールバーが表示される画面（14画面中7画面、先頭 SCR-001 '/'）は表示幅が1265px となり、body の min-width 1280px により文書幅1280px＞表示幅1265px の横スクロールバーが出る。期待値：全画面で scrollWidth ≦ clientWidth（NFR-US-02 目標値・検証方法） | 済 |
| IT-112 | IMPLEMENTATION_ERROR | app/requirements.txt（djangorestframework==3.16.1） | NFR-SC-11（VUL-09、ADDR-017）不適合：依存ライブラリ djangorestframework 3.16.1 に CVSS 7.0 以上の既知脆弱性3件（GHSA-33wh-fxxf-88vv／CVE-2026-114138 7.5、GHSA-3547-9m27-7rxg／CVE-2026-114136 7.5、GHSA-xw6w-gcfp-cf8m／CVE-2026-114137 7.4、いずれも 3.18.2 で修正、2026-10-22 公開）。期待値：CVSS 7.0 以上の未対処 0件（NFR-SC-11 目標値）。ADDR-017 は同じ製品の修正版への更新を定める | 済 |
| IT-097 | TEST_ERROR | reports/integration-test/scoped-command-spec.json（case_checks.IT-097 の argv[0]） | 試験の実行環境（Runner の実検査コマンド）の誤り：case_checks の IT-097 が ruff をコマンド名だけで呼び、round 4 の Runner の 起動環境の PATH にあった別の ruff 0.17.1（ホストの Python の Scripts、既定の規則が多い）が使われ116件を報告した。プロジェクトの静的解析ツールは app/requirements-dev.txt の ruff==0.14.14（NFR-EN-11、app/pyproject.toml の規則）で、この版では0件 | 済 |
| IT-GF-049 | TEST_ERROR | app/common/tests/integration/dast_server_error_gate.py（判定条件） | 試験の判定の誤り：ZAP の pluginid 100000 は「A Server Error response code…」（5xx）と「A Client Error response code…」（4xx）の両方に使われるが、判定が pluginid だけで数えたため、期待どおりの 4xx（400・401・404・405・409）の98件をシステムエラーとして数えた。5xx の指摘は0件 | 済 |
| IT-122 | TEST_ERROR | app/common/tests/integration/dast_gate.py（重大度 高以上の判定）・dast_triage.json | 試験の判定手順の誤り：ZAP の能動診断（API・購入者）が POST /api/orders の recipient_name に重大度 High の「SQL Injection」（plugin 40018、confidence Medium、真偽条件 AND 1=1／AND 1=2）を報告したが、状態を変える API の誤検知を検証する手順がなく未対処と判定した。同じカートの状態から送った真偽条件の対はどれも 201 で値が文字列のまま保存され、カートが空ではどれも 409 CART_EMPTY（条件で結果が変わらない）。応答の差は並行要求によるカートの状態の違いで、recipient_name は ORM のパラメーター渡しで保存される（Production Code の生の SQL は定数・バインド変数だけ）ため誤検知 | 済 |
| IT-GF-053 | IMPLEMENTATION_ERROR | .env.example（POSTGRES_USER の行。L13）、README.md（環境別設定一覧 L65「DB名・ユーザーは記入例」） | NFR-SC-07 不適合：設定の記入例 .env.example が秘密情報（8.1 節：DB への接続に用いる利用者名）の POSTGRES_USER に値を持つ（ADDR-013：.env.example は秘密情報の空の記入欄だけを持つ・秘密情報の値を書かない）。README の環境別設定一覧（L65）も「DB名・ユーザーは記入例」と案内しており、ENV-01 の .env（リポジトリ直下、Git 管理外）の POSTGRES_USER は記入例と同じ値で、その値が作業ツリーの 27ファイル（Git 追跡 2件。Production の .env.example, app/common/apps.py, app/common/jsonlog.py、設計文書・報告書等）と Git の履歴 9コミットに含まれる（値はプロジェクト名と同じ公開の語）。一時スタックの .env の値（架空）は0件。秘密鍵・パスワードは0件 | 済 |
| IT-GF-055 | TEST_ERROR | %TEMP%/mc-it-3ab6e572-r7/stack-override.yaml（一時スタックの app の environment。round 7 は許可ホストの指定なし） | 試験環境（一時スタック）の設定の誤り：round 7 で一時スタックの秘密情報を ENV-01 の .env（リポジトリ直下）から与える構成に変えた際、app の許可ホスト DJANGO_ALLOWED_HOSTS が .env の値（localhost・127.0.0.1）のままとなり、ZAP が一時ネットワーク内の名前で要求する http://app:8000（Host：app:8000）を Django が全て 400（DisallowedHost）で拒否した。補足の診断（screens）の判定が全14画面を『診断の期間に表示されていない』と判定（round 1〜6 は一時 .env で app を許可していた）。round 7 の診断の期間のアクセスログ：400 が 9277件（Host 検査：app:8000 → 400、127.0.0.1・localhost → 200）。同じ原因で IT-122・IT-GF-049・IT-GF-054 の診断も実際の応答に到達しておらず、round 7 の PASS は診断の証跡として無効 | 済 |
| IT-037 | TEST_ERROR | app/orders/tests/integration/test_concurrency_integration.py:74（assert spread <= 0.01。app/common/tests/integration/_helpers.py の run_simultaneously） | 試験の同時要求の前提条件の不成立（Flaky の疑い）：IT-037 の10試行のうち1試行で、Barrier の解放後の10スレッドの送信開始時刻の差が 0.0453s となり、計画の実施条件『送信開始時刻の差（10ms 以内）を記録・判定する』の判定（試験の前提の確認。製品の期待結果の判定の前）で停止した。製品の期待結果（201 3件・INSUFFICIENT_STOCK 7件・在庫0 等）の不一致は検出していない。ホスト（Windows）のスレッドのスケジューリングの揺らぎによるもので、round 1〜7 は PASS、round 8 の直後の開発時の確認・round 9 の Runner・追加の反復でも PASS（再現せず）。実施条件（INITIAL）・試験コードは変更していない | 済 |

## 修正と再試験

- IT-TE-01（TEST_ERROR、cycle 1）：日時を進めた後にログインし直す（cart・orders の試験） → round 2 PASS（失敗ケース・関連ケース・全実施対象を再実行し、当該原因の失敗 0件）
- IT-TE-02（TEST_ERROR、cycle 1）：要件にない閾値を削除し「要求ごとにアクセスログ1件（request_id 単位）」を検査 → round 2 PASS（失敗ケース・関連ケース・全実施対象を再実行し、当該原因の失敗 0件）
- IT-TE-03（TEST_ERROR、cycle 1）：都道府県コードを項目名・完全一致の値で検査、禁止項目名を追加 → round 2 PASS（失敗ケース・関連ケース・全実施対象を再実行し、当該原因の失敗 0件）
- IT-TE-04（TEST_ERROR、cycle 1）：画面・障害時の試験クライアントを raise_request_exception=False にして実際の 500 応答を検査 → round 2 PASS（失敗ケース・関連ケース・全実施対象を再実行し、当該原因の失敗 0件）
- IT-TE-05（TEST_ERROR、cycle 1）：攻撃文字列の再表示（生・HTML エスケープ・JSON・URL エンコード）を除いて内部情報を判定 → round 2 PASS（失敗ケース・関連ケース・全実施対象を再実行し、当該原因の失敗 0件）
- IT-TE-06（TEST_ERROR、cycle 1）：Runner の spec の environment に ENV-01 の設定値（SECURE_COOKIES=false 等）を設定 → round 2 PASS（失敗ケース・関連ケース・全実施対象を再実行し、当該原因の失敗 0件）
- IT-TE-07（TEST_ERROR、cycle 1）：compose.yaml の services を正しく区切って app サービスを解析 → round 2 PASS（失敗ケース・関連ケース・全実施対象を再実行し、当該原因の失敗 0件）
- IT-TE-08（TEST_ERROR、cycle 1）：.env.example は存在し無視対象でないことを検査（追跡の前提を削除） → round 2 PASS（失敗ケース・関連ケース・全実施対象を再実行し、当該原因の失敗 0件）
- IT-TE-09（TEST_ERROR、cycle 1）：case_checks の python を venv の絶対パスに変更 → round 2 PASS（失敗ケース・関連ケース・全実施対象を再実行し、当該原因の失敗 0件）
- IT-TE-10（TEST_ERROR、cycle 1）：診断用の注文に在庫のある商品を選ぶ（dast_prepare.py） → round 2 PASS（失敗ケース・関連ケース・全実施対象を再実行し、当該原因の失敗 0件）
- IT-TE-11（TEST_ERROR、cycle 1）：誤検知の記録（app/common/tests/integration/dast_triage.json、DAST-FP-01）と検証付きの判定を dast_gate.py に追加。記録に一致し、かつ毎回の検証要求（パストラバーサルの値8種）が全て通常の画面でファイルの内容を含まない場合だけ対処済みとし、一致しない・検証に失敗した高以上の指摘は従来どおり FAIL（閾値は弱めていない） → round 3 PASS（IT-122：未対処の高以上 0件、誤検知（検証済み）1件。全実施対象を再実行）
- IT-DEF-01（IMPLEMENTATION_ERROR、cycle 1）：Implementation Agent：app/web/static/web/css/site.css の body の min-width を削除（Production Code。結合試験工程では変更していない） → round 4 PASS（IT-077 Chrome・Edge とも全14画面 scrollWidth ≦ clientWidth。round 5 の全実施対象も PASS）
- IT-DEF-02（IMPLEMENTATION_ERROR、cycle 1）：Implementation Agent：app/requirements.txt の djangorestframework を 3.18.3 へ更新（ADDR-017）。結合試験は Runner の venv を pip install -r app/requirements.txt -r app/requirements-dev.txt で更新し、一時スタックのイメージを再ビルド → round 4 PASS（IT-112：19件照合、CVSS 7.0 以上 0件。round 5 も PASS）
- IT-TE-12（TEST_ERROR、cycle 1）：case_checks.IT-097 の ruff を venv（app/requirements-dev.txt の ruff==0.14.14）の絶対パスに変更（IT-TE-09 の python と同じ扱い）。計画の planned_checks（ruff check .）と期待値（指摘0件）は不変 → round 5 PASS（All checks passed!）
- IT-TE-13（TEST_ERROR、cycle 1）：dast_server_error_gate.py の判定を、alert 名が Server Error または応答の状態が 5xx の指摘だけを数えるよう修正（4xx の Client Error は数えない）。閾値（5xx 0件）・鮮度の確認は不変 → round 5 PASS（システムエラーの応答 0件）
- IT-TE-14（TEST_ERROR、cycle 1）：誤検知の記録 DAST-FP-02（dast_triage.json）と、状態を変える API の真偽条件の対を同じ状態から送る検証（kind=api_post_same_state_pair）を dast_gate.py に追加。記録（pluginid 40018・POST・/api/orders・recipient_name）に一致し、毎回の検証（4条件×カートあり／空）が全て期待どおりの場合だけ対処済み。一致しない・検証に失敗した高以上の指摘は従来どおり FAIL → round 5 PASS（IT-122：未対処の高以上 0件。修正後の判定を round 4 の診断結果へ適用した開発時の確認で未対処0件・誤検知（検証済み）2件。round 5 の再診断では SQL Injection の指摘は再現せず、高以上は DAST-FP-01 の1件を検証付きで対処）
- IT-DEF-03（IMPLEMENTATION_ERROR、cycle 1）：Implementation Agent：.env.example の POSTGRES_USER を空欄にし、README.md の環境別設定一覧・手順を『DB の利用者名・パスワードは秘密情報。各環境で個別に推測困難な値を生成し、README・コミット・試験コードに書かない』に改訂（Production。結合試験工程では変更していない）。ENV-01 の .env は Orchestrator が再生成 → round 7 IT-GF-053 round 7 PASS・round 8 PASS・round 9 PASS、関連 IT-104・IT-110 PASS、全実施対象 round 9 143/143 PASS
- IT-TE-15（TEST_ERROR、cycle 1）：一時スタックの上書きファイル（%TEMP%/mc-it-3ab6e572-r7/stack-override.yaml。リポジトリ外の試験環境のFixture）の app に environment DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,app を追加（compose の environment は env_file より優先）。ENV-01 の .env・Production・試験コード・計画・期待値・Runner の実検査コマンドは不変。app を再作成し初期データを --reset で再投入。写し：reports/integration-test/round-8/pre-execution/stack-override.yaml → round 8 IT-GF-055 round 8 PASS・round 9 PASS、関連（同じ診断の経路）IT-122・IT-GF-049・IT-GF-054 round 8・9 PASS、全実施対象 round 9 143/143 PASS
- IT-TE-16（TEST_ERROR、cycle 1）：変更なし（Flaky の疑いの反復。policy flaky_test.repeat_count_when_suspected=3）。試験コード・実施条件（10ms 以内の判定）・期待値は INITIAL のため変更せず、round 9 で全実施対象を再実行し、同じ明示ノードを3回反復 → round 9 IT-037 round 9 PASS、反復 3/3 PASS、全実施対象 143/143 PASS

## round 6 の申し送り（Quality Review・Security Review）への対応

- QR-IT-001（定義の文字化けの記録と読める代替）：IT-GF-039・040 の定義（開始時から固定）は変更せず、known_definition_defects に破損の事実・原因・扱いを記録。読める代替 IT-GF-050（FR-004、AC-UC-002-013）・IT-GF-051（FR-025、AC-UC-005-018・019）を追加。test_static_review_integration.py の docstring 2か所（_routes・_secret_values）を正しい日本語に修正（コメントのみ） → IT-GF-050, IT-GF-051
- QR-IT-002（未検証の AC の追加）：test_cart_integration.py に AC-UC-005-018・019 の Given・Then の全項目（金額内訳6項目・明細・在庫・クーポンの適用・未適用の解除の前後の一致）を確認する試験を追加 → IT-GF-051
- QR-IT-003（診断範囲の不足）：dast_supplement_prepare.py・dast_supplement_gate.py（api）を追加し、明細削除・ログアウトを診断専用の別のログイン状態で1操作ずつ ZAP で診断。ADDR-008 4章の24操作の定義・要求・5xx をアクセスログで判定。dast_prepare.py の説明を更新（IT-122 の手順・閾値は不変） → IT-GF-054
- QR-IT-004（実測結果の記録）：IT-122 の actual_result を判定結果（件数・誤検知の検証・要件との差異）から作成。dast_gate.py で誤検知の記録を指摘の有無にかかわらず毎回検証（triage_verifications）し、検証の失敗を不合格にした（閾値は不変） → IT-122
- QR-IT-005（NFR の測定条件での実施）：test_concurrency_integration.py に VDC-05（在庫5・購入者10人・試行ごとに初期化指定の初期データ一括投入）の10並列×10回の試験を追加 → IT-GF-052
- QR-IT-006（round ごとの計画の保存）：round-5/integration-test-plan.json（round 5 の実行版、plan_sha256 一致）と round-6/pre-execution/（実行前の計画・Runner 仕様・Coverage）を保存。round 6 の実行直後・入力変更前に trace の記録を取り、round-6/ に実行結果一式を保存
- SR-IT-001（要件に照らした検査対象の見直し）：test_static_review_integration.py に要件 8.1 節の秘密情報（秘密鍵・DB の利用者名・パスワード）で記入例・作業ツリー・履歴を検査する試験を追加。test_http_dynamic_integration.py の DB の利用者名の固定値を試験環境の値の参照に変更（試験コードから秘密情報の値を除く）。.env.example（Production 側）は変更しない → IT-GF-053
- SR-IT-002（画面の到達と 5xx の確認）：dast_supplement_prepare.py・dast_supplement_gate.py（screens）で全画面の URL を明示して ZAP で診断し、アクセスログで全画面の表示（巡回での到達を区別）と診断の期間全体の 5xx・LOG-02 を判定 → IT-GF-055

## ケース定義の文字化け（QR-IT-001）

- 対象：IT-GF-039, IT-GF-040（title, steps, expected_result, integration_point（矢印）, execution_scope.reason）
- 事実：GAP_FILL のケース定義の日本語が「?」に置き換わり元に戻せない。round 1 の前の計画（round-1/pre-execution）の時点ですでに破損しており、開始版の項目表・execution-scope-lock.json・完了版の項目表・Evidence・scoped-execution.json に固定されている。原因は GAP_FILL の定義を UTF-8 でない経路（コンソールのコードページ等）で書き出したことと、書出し後に読めるかを確かめなかったこと
- 扱い：開始時の項目・ID・期待値・実施区分は契約により削除・上書きしない（IT-GF-039・040 は計画に残し、従来どおり実行する）。要件・AC から導いた読める代替の GAP_FILL として IT-GF-050（FR-004、AC-UC-002-013）と IT-GF-051（FR-025、AC-UC-005-018・019）を追加し、同等以上の検証を実施対象にした。以後の書込みは UTF-8（ensure_ascii=False）で行い、書込み後に計画・証跡・試験コードの「??」・U+FFFD を検査する
- 書込み後の検査（「?」が2文字以上続く文字列・U+FFFD・不正な UTF-8）：対象 369 ファイル、新規の文字化け 0件、既知（IT-GF-039・040 の固定済みの文字列の転記）190件（reports/integration-test/execution-scope-lock.json, reports/integration-test/integration-test-evidence.json, reports/integration-test/integration-test-plan.json, reports/integration-test/integration-test-report.json, reports/integration-test/integration-test-report.md, reports/integration-test/round-6/execution-scope-lock.json, reports/integration-test/round-6/integration-test-plan.json, reports/integration-test/round-6/pre-execution/integration-test-plan.json, reports/integration-test/round-6/scoped-execution.json, reports/integration-test/round-7/execution-scope-lock.json, reports/integration-test/round-7/integration-test-plan.json, reports/integration-test/round-7/pre-execution/integration-test-plan.json, reports/integration-test/round-7/scoped-execution.json, reports/integration-test/round-8/execution-scope-lock.json, reports/integration-test/round-8/integration-test-plan.json, reports/integration-test/round-8/pre-execution/integration-test-plan.json, reports/integration-test/round-8/scoped-execution.json, reports/integration-test/round-9/execution-scope-lock.json, reports/integration-test/round-9/integration-test-plan.json, reports/integration-test/round-9/pre-execution/integration-test-plan.json, reports/integration-test/round-9/scoped-execution.json, reports/integration-test/runs/RUN-20261216T001912-3ab6e572/integration-test-items-completion-000001.json, reports/integration-test/runs/RUN-20261216T001912-3ab6e572/integration-test-items-completion-000002.json, reports/integration-test/runs/RUN-20261216T001912-3ab6e572/integration-test-items-completion-000003.json, reports/integration-test/runs/RUN-20261216T001912-3ab6e572/integration-test-items-start.json, reports/integration-test/scoped-execution.json）、診断ツールの出力（ZAP の攻撃値の転記）4件（reports/integration-test/round-6/dast/dast-summary.json, reports/integration-test/round-6/dast/zap-api-buyer.json）

## 申し送り（Security/Quality Review・Traceability）への対応

- Implementation 変更1（site.css：body min-width 削除、IT-DEF-01）：IT-077（Chrome・Edge）、関連 IT-076・IT-078〜IT-081 → PASS（round 4・5）
- Implementation 変更2（djangorestframework 3.18.3、IT-DEF-02）：IT-112（venv 更新後に照合） → PASS（CVSS 7.0 以上 0件、round 4・5）
- SecurityReview SR-IMPL-005 上限超過（本文・クエリ）→ 400 field=body/query、LOG-02 なし、判定順序 401→403→400、境界：IT-GF-041（テストクライアント）、IT-GF-048（waitress の HTTP、chunked を含む） → PASS
- SecurityReview SR-IMPL-007 深い入れ子の JSON → 400 field=body、LOG-02 なし、判定順序：IT-GF-042、IT-GF-048 → PASS
- SecurityReview SR-IMPL-006 NUL・対になっていないサロゲート（API の本文・クエリ、画面のフォーム、セッション Cookie、next）→ 400／入力エラー表示／未ログイン、LOG-02 0・DB エラー0・データ変更0：IT-GF-043、IT-GF-044、IT-GF-048 → PASS
- QualityReview・SR-IMPL-006 ログインの使用できない文字（画面・API）→ E-002-02（401／共通の文言）、監査ログ1件（特定時 user_id）、未入力との組合せは E-002-01：IT-GF-045、IT-GF-048 → PASS
- QualityReview・SR-IMPL-008 注文日（終了）9999-12-31 の API・画面 → 200 上限なし、LOG-02 0：IT-GF-046 → PASS
- Implementation 変更6（accounts/middleware.py：形式外のセッション Cookie は未ログイン）：IT-GF-044、IT-GF-048 → PASS
- Implementation 変更8（jsonlog：LOG-05 の孤立サロゲートをエスケープ）：IT-GF-047 → PASS（UTF-8 で厳格に符号化しても1件1行、値なし）
- QualityReview IT-037（NFR-PF-07 の機能面：10並列の注文確定の整合）：IT-037 → round 8 FAIL（IT-TE-16：同時要求の前提条件の不成立、Flaky の疑い）→ round 9 PASS・追加3回の反復 PASS（性能・負荷の実測は IT-EX-049・IT-EX-050 で EXCLUDED）
- SecurityReview DAST 再実施で Server Error 0：IT-122（再診断）、IT-GF-049（同じ実行の4件の結果で 5xx を判定） → PASS（round 5 の再診断で 5xx 0件。High は DAST-FP-01 の1件を検証付きで対処（round 4 の SQL Injection の誤検知 DAST-FP-02 は再現せず）。Medium（CSP 未設定等）は Security Review で受容済みのため記録のみ）
- Traceability C10（UNIT_TEST scope で単体試験未紐付けの実施対象内 37件）：36件は結合試験コードの trace 注釈付き実施対象ケース（実行・PASS）、NFR-EN-11 は実検査コマンド IT-097（ruff check .）でトレース。実測の観点は既存の EXCLUDED ケース（IT-EX-001・010・012・014・015・025・049・050・065、IT-GF-025）で設計・トレース済み（新規の除外追加なし） → TRACED（INTEGRATION_TEST・FULL の監査で C10 0件。C06 の注釈の不整合18件は試験コードの先頭の注釈を補って解消）
- QualityReview QR-IT-001（IT-GF-039・040 の定義の文字化け）：IT-GF-050（FR-004）、IT-GF-051（FR-025） → IT-GF-050 PASS、IT-GF-051 PASS（破損した定義は変更せず known_definition_defects に記録）
- QualityReview QR-IT-002（AC-UC-005-018・019 の未検証）：IT-GF-051 → PASS
- QualityReview QR-IT-003（Web API の診断が ADDR-008 の24操作中22操作）：IT-GF-054（IT-122 と合わせて全24操作） → PASS
- QualityReview QR-IT-004（IT-122 の実測結果・DAST-FP-02 の検証の証跡）：IT-122 → PASS（actual_result を判定結果から記録、誤検知の記録を毎回検証）
- QualityReview QR-IT-005（NFR-PF-07 の VDC-05 の条件）：IT-GF-052 → PASS
- QualityReview QR-IT-006（round ごとの計画の保存）：round-5/・round-6/ に計画を保存 → 保存済み（round 4 の実行版の計画は残っていないことを制約に記録）
- SecurityReview SR-IT-001（秘密情報の定義に照らした IT-104・IT-110 の検査対象の見直し）：IT-GF-053 → round 6 FAIL（Production 起因 IT-DEF-03）→ round 7 PASS・round 8 PASS・round 9 PASS（Implementation の修正・ENV-01 の .env の再生成の後）
- SecurityReview SR-IT-002（画面の診断の全画面への到達・画面の 5xx）：IT-GF-055 → round 6 PASS → round 7 FAIL（IT-TE-15：一時スタックの許可ホスト）→ round 8 PASS・round 9 PASS
- Implementation 変更（IT-DEF-03：.env.example の POSTGRES_USER を空欄、README の案内の改訂）・Orchestrator による ENV-01 の .env の再生成：IT-GF-053（対象）、関連 IT-104・IT-110、全実施対象 → IT-GF-053 round 7・8・9 PASS、IT-104 PASS、IT-110 PASS、全実施対象 round 9 143/143 PASS

## 制約・残課題

- Runner は一時 compose のコンテナ内ではなくホスト（Windows 11、Python 3.12.9 venv）で実行した。実ブラウザ（Chrome 159・Edge 159）、docker CLI（一時スタックの停止・再起動、ZAP）、git を使うため。DB は一時 compose の PostgreSQL 16（127.0.0.1:15432、round 7〜9 は project mc-it-3ab6e572-r7-testdb）
- NFR-US の試験は Chrome 159・Edge 159 のヘッドレス（--hide-scrollbars を外して実際のスクロールバー幅を再現）で、表示倍率100%のみ
- NFR-SC-11 の照合は OSV（外部接続）を使用。pytest 8.4.2 の CVSS 6.8 等、閾値未満の指摘は記録のみ
- round 4 の trace 実行記録は、記録の前に試験コードを修正したため登録していない（round 5 で記録）
- EXCLUDED 99件（IT-EX-001〜065：性能・負荷・耐久・運用系の実測、IT-GF-001〜034：将来運用・該当なし）は実行していない
- NFR-SC-29 の ZAP High の誤検知を dast_triage.json に記録し（DAST-FP-01：/admin/skus の sku の Path Traversal、DAST-FP-02：POST /api/orders の recipient_name の SQL Injection）、round 6 から指摘の有無にかかわらず毎回の判定で全記録の検証要求を実行して確かめる（結果は dast-summary.json の triage_verifications）。中の指摘（CSP 未設定等）は閾値外で Security Review が受容済みのため記録のみ
- IT-122（INITIAL）の Web API の定義は状態を終わらせる2操作（明細削除・ログアウト）を含まない（手順は INITIAL のため変えない）。2操作は IT-GF-054 で診断専用の別のログイン状態で診断し、IT-122 と合わせて ADDR-008 の24操作を網羅する。画面のログアウトの操作は巡回から除いている（画面ではなく操作のため。画面の全14種は IT-GF-055 で表示を確認）
- IT-GF-039・040 の定義の文字化けは開始時から固定のため変更していない（読める代替 IT-GF-050・051）。round 4 の実行版の計画（plan_sha256 c1e50975…）は保存されておらず復元できない（round 5 以降は round-N/ に保存）
- 開始後の GAP_FILL 15件（round 4：IT-GF-041〜049、round 6：IT-GF-050〜055）は既存の Required Coverage の観点の確認を深めるもので、初期 Coverage 指標（GAP_FILL 前に固定）と Required Coverage は変えていない
- round 7〜9 の一時スタック・試験 DB の資格情報は ENV-01 の .env（リポジトリ直下、Git 管理外）の値。値は証跡・ログ・Report に記録していない（IT-GF-053・IT-110 は値を出力せず件数だけを検査）
- 一時スタックの app は ZAP の対象名 app を試験用に許可ホストへ加えて起動した（IT-TE-15。ENV-01 の .env の DJANGO_ALLOWED_HOSTS は変更していない）。round 7 の IT-122・IT-GF-049・IT-GF-054 の PASS は診断が応答に到達していないため診断の証跡として扱わない（round 8・9 の結果を有効とする）
- IT-037 は round 8 に同時要求の前提条件（送信開始時刻の差 10ms 以内）がホストのスレッドのスケジューリングで満たされず停止した（IT-TE-16）。round 9 と追加3回の反復で再現しなかったが、ホストの負荷により再び前提の判定で停止しうる（製品の不適合の見逃しではなく試験の不成立として表れる）

推奨対応先：なし（結合試験工程の完了候補。親は Quality Review・Security Review・Traceability Auditor の INTEGRATION_TEST Scope を実行する）
