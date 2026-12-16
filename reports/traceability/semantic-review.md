# Semantic Review（助言・機械判定外）

> この文書は助言です。traceability-report.json と validation-result.json の機械判定（ADDR Scope PASS）は変えません。

- run_id: RUN-20261216T001912-3ab6e572
- audit_scope: ADDR
- source_baseline_sha256: 67b402b1b389d4ed3fcd73098134f1ae6a2ae44a176d98730dd3aedef8deb76f（reports/addr/implementation-handoff.json）
- execution_scope: FUNCTIONAL_STATIC_20261215（docs/requirements/test-execution-scope.json, sha256 8a9759d11e138518b5ef5a24d064966565339ee7963f63c236b5912ba63d4277, completion_basis EXPERIMENT_EXECUTION_TARGETS）

## SR-TRACE-ADDR-001 既存ADDR-001〜015と設計要素の関連付けがhandoffに入っていない（助言）

- 事実: handoff の `artifact_links` は ADDR-017→PLAN-001（TASK-001、TASK-021）の1件だけで、`addr_artifacts` も ADDR-017 だけ。
  `design_common.py` は handoff を `artifact_link_updates`（今回新しく割り当てたADDRだけ）から作るため、ツールの契約どおり。
- addr-result.json の `retained_addr_bindings`（29件。TASK/ENT/FILE要素へのリンク150件）は、どのスクリプトも読んでいない。
  そのうち143件は、Trace MapのTASK/ENT/FILE要素からADDRへの参照としては出てこない。
  出てくるのは、凍結済みの設計本文に書かれた ADDR-007/010/013/015 の7件だけ。
- 失われていないもの: ADDR-001〜015 の要件リンクと、ADDR 2章のTASK/ENT/FILE参照は、ADDR要素の `references` として Trace Map に残っている。
  addr-index の要件列も、前回の生成結果から減っていない。ADDR-001〜015 の内容のハッシュも addr-result の `existing_addr_artifacts` と一致する。
- 影響: addr-index の「TASK」列は TASK→ADDR の向きだけから作る。そのため ADDR-001〜006、008、009、011、012、014 は「－」と表示される。
  実装者がこの列だけを見ると、関連TASKがないように見える。ENT/FILE→ADDR の結び付けも派生Mapには載らない。
- 推奨経路（親が判断）: ADDR。すべてのADDRの関連付けを handoff に引き継ぐ方式、または retained bindings を契約上どう扱うかを決める。
  Auditor はこれを補完せず、推測したリンクも作らない。
