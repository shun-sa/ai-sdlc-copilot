# 実験測定結果 RUN-20261216T001912-3ab6e572

- 試験範囲: FUNCTIONAL_STATIC_20261215 / EXPERIMENT_EXECUTION_TARGETS
- 全計画PASS率: 59.09%
- 実施対象PASS率: 100.0%
- 全計画／実施対象／対象外: 242 / 143 / 99
- 対象外は未検証。全NFR達成／本番受入を意味しない。

- Run状態: COMPLETE
- 設計開始→最後の結合試験終了（秒）: 59193.447175
- 結合試験の終了状態: PASS
- 手戻り総数: 5
- 分岐網羅率: 98.54 / MEASURED
- 受入テスト合格率: None / NOT_YET_IMPORTED
- トークン数: VSCodeで取得（未入力を0とみなさない）

## 工程別（待機・同一工程内の修正を含む。子活動は二重加算しない）

- REQUIREMENTS: 953.526213 秒 / 1 visits / MEASURED
- ARCHITECTURE: 4984.394981 秒 / 2 visits / MEASURED
- ADDR: 6304.448171 秒 / 2 visits / MEASURED
- IMPLEMENTATION: 13765.372221 秒 / 5 visits / MEASURED
- UNIT_TEST: 7028.730814 秒 / 4 visits / MEASURED
- INTEGRATION_TEST: 27110.500988 秒 / 4 visits / MEASURED
- FULL: 946.745661 秒 / 1 visits / MEASURED

## 設計開始→最後の結合試験終了の区間内だけの工程時間

- REQUIREMENTS: None 秒 / NOT_ENTERED
- ARCHITECTURE: 4984.394981 秒 / MEASURED
- ADDR: 6304.448171 秒 / MEASURED
- IMPLEMENTATION: 13765.372221 秒 / MEASURED
- UNIT_TEST: 7028.730814 秒 / MEASURED
- INTEGRATION_TEST: 27110.500988 秒 / MEASURED
- FULL: None 秒 / NOT_ENTERED

## 子活動（親工程へ加算しない）

- QualityReview: 13094.630551 秒 / 22 visits
- SecurityReview: 12244.550676 秒 / 22 visits
- TraceabilityAuditor: 3129.395571 秒 / 23 visits
- UNIT_TEST_EXECUTION: 642.510428 秒 / 6 visits
- Validator: 105.329357 秒 / 29 visits

## 手戻り：実際に戻した工程別

- IMPLEMENTATION → ARCHITECTURE: 1
- INTEGRATION_TEST → IMPLEMENTATION: 2
- INTEGRATION_TEST → UNIT_TEST: 1
- UNIT_TEST → IMPLEMENTATION: 1

## 注意

nullは未取得・未確認・非該当。0や100%に補完しない。
計測は開発Gateや品質合格を代替しない。
