# ダミーデータ検証：期待結果

手計算による期待値。tests/01〜05 は DuckDB 変換でのローカル実行（全ASSERT通過）まで確認済みで、BigQueryの実測値は未取得。

## 実行方法
同じBigQueryセッションで tests/01〜05 を順番に実行する（または連結して1スクリプトとして実行）。TEMP TABLEのみ使用。06は独立した新規セッションで実行する。ASSERT失敗時は原因を調査する。

## 入力概要
|販売集約|年シーズン・部門|指数（3週）|週数量|限定|発注明細|対象|
|---|---|---|---:|---:|---|---|
|A|26Sp / D1: Dept1|1,1,1|10|0|5,5|○|
|B|26Sp / D1: Dept1|1.2,1.3,1.3|20|0|20|○|
|C|26Su / D2: Dept2|1.2,1.2,1.2|30|0|7（無効ステータスで除外）|○|
|D|26Su / D2: Dept2|1.2,1.2,1.2|40|1|0（数量0で除外）|○|
|E|2025年|1.2,1.2,1.2|40|0|なし|対象外|

## 段階別の期待件数
|CTE|期待行数|
|---|---:|
|sku_bridge|5|
|item_master|4（Eは2025年で除外）|
|target_sls_sum|4|
|plan_filtered / plan_lag / plan_run_id / plan_run_length / plan_weekly|12|
|plan_agg|4|
|order_lines / order_mapped|3|
|order_sku_agg / order_agg|2|
|usage_panel / usage_base|4|
|usage_agg / usage_summary|2（26Sp、26Su）|

## usage_panel
|販売集約|年シーズン|部門|週数|意思入れ週数|plan_qty|is_adjusted|order_qty|has_order|
|---|---|---|---:|---:|---:|---|---:|---|
|A|26Sp|D1: Dept1|3|0|30|FALSE|10|TRUE|
|B|26Sp|D1: Dept1|3|3|60|TRUE|20|TRUE|
|C|26Su|D2: Dept2|3|0|90|FALSE|0|FALSE|
|D|26Su|D2: Dept2|3|0|120|FALSE|0|FALSE|

## usage_summary（年シーズン別）
|項目|26Sp|26Su|
|---|---:|---:|
|total_count|2|2|
|unadjusted_count|1|2|
|ordered_count|2|0|
|ordered_unadjusted_count|1|0|
|total_plan_qty|90|210|
|unadjusted_plan_qty|30|210|
|ordered_plan_qty|90|0|
|ordered_unadjusted_plan_qty|30|0|
|ordered_count_usage_rate|0.5|NULL|
|ordered_qty_usage_rate|1/3|NULL|
|overall_count_usage_rate|0.5|1|
|overall_qty_usage_rate|1/3|1|

全体合計：total_count=4、unadjusted_count=3、ordered_count=2、total_plan_qty=300、unadjusted_plan_qty=240。

エッジケース（境界0.9/1.1、条件0〜3、欠週、NULL、負数量、複数事業・断面、分母0）は tests/06 を参照。
