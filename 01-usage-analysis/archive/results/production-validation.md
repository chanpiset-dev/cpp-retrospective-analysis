# 本番BigQuery段階別検証記録

実行前に物理テーブル名と業務仕様を確定する。実測未取得。以下は記録テンプレートであり合格報告ではない。
各CTEを単独SELECTまたは検証用TEMP TABLEにして確認する。ダミーの固定件数ASSERTは本番では使わない。

|CTE|確認内容|合格基準|実測値・証跡|判定|
|---|---|---|---|---|
|sku_bridge|対応キー一意・参照日|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|item_master|単品属性の多重性|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|target_sls_sum|E除外・対象参照日|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|plan_filtered|対象週・計画重複|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|plan_lag|断面内の前行・週順序|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|plan_run_id|7日間隔・指数変化|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|plan_run_length|連続週数|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|plan_weekly|3条件OR・NULL|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|plan_agg|断面閾値・数量保存|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|order_lines|ヘッダー一意・有効発注|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|order_mapped|未紐付け・多重紐付け|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|order_sku_agg|同一SKU明細合算|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|order_agg|正数量SKU・取消|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|usage_panel|LEFT JOIN件数・数量|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|usage_base|出力キー・NULL|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|usage_agg|分子分母・数量重み|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|
|usage_summary|分母0・指標定義|論理キー重複0、必須キーNULL 0、業務上の期待値と一致|未取得|未実施|

## 追加の照合
- plan_filtered → plan_weekly: 件数と計画数量が一致。断面内週キー一意。
- order_lines → order_mapped: 未紐付け件数と多重紐付け件数を別々に確認。数量差の理由を説明できること。
- order_mapped → order_sku_agg → order_agg: 発注数量保存。
- plan_agg → usage_panel: 件数・計画数量保存。断面週重複による発注数量の断面横断二重集計に注意。
- usage_summary: 分子分母を独立集計して照合。負数量・分母0・NULLを確認。

## 本番チェックSQL例
各CTEを一時テーブルとして作成後に実行する。
```sql
-- sku_bridge
SELECT COUNT(*) AS row_count FROM sku_bridge;
SELECT snapshot_date,bu_cd,sls_sum_id,itm_cd,cl_cd,sz_cd,le_cd, COUNT(*) AS n FROM sku_bridge
GROUP BY snapshot_date,bu_cd,sls_sum_id,itm_cd,cl_cd,sz_cd,le_cd HAVING COUNT(*) > 1;
SELECT COUNTIF(snapshot_date IS NULL OR bu_cd IS NULL OR sls_sum_id IS NULL OR itm_cd IS NULL OR cl_cd IS NULL OR sz_cd IS NULL OR le_cd IS NULL) AS null_key_count FROM sku_bridge;

-- item_master
SELECT COUNT(*) AS row_count FROM item_master;
SELECT bu_cd,itm_cd,yr_cd,ssn_cd, COUNT(*) AS n FROM item_master
GROUP BY bu_cd,itm_cd,yr_cd,ssn_cd HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR itm_cd IS NULL OR yr_cd IS NULL OR ssn_cd IS NULL) AS null_key_count FROM item_master;

-- target_sls_sum
SELECT COUNT(*) AS row_count FROM target_sls_sum;
SELECT bu_cd,sls_sum_id, COUNT(*) AS n FROM target_sls_sum
GROUP BY bu_cd,sls_sum_id HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR sls_sum_id IS NULL) AS null_key_count FROM target_sls_sum;

-- plan_filtered
SELECT COUNT(*) AS row_count FROM plan_filtered;
SELECT bu_cd,sls_sum_id,if_mt_oprn_date,frst_dy_of_wk, COUNT(*) AS n FROM plan_filtered
GROUP BY bu_cd,sls_sum_id,if_mt_oprn_date,frst_dy_of_wk HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR sls_sum_id IS NULL OR if_mt_oprn_date IS NULL OR frst_dy_of_wk IS NULL) AS null_key_count FROM plan_filtered;

-- plan_lag
SELECT COUNT(*) AS row_count FROM plan_lag;
SELECT bu_cd,sls_sum_id,if_mt_oprn_date,frst_dy_of_wk, COUNT(*) AS n FROM plan_lag
GROUP BY bu_cd,sls_sum_id,if_mt_oprn_date,frst_dy_of_wk HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR sls_sum_id IS NULL OR if_mt_oprn_date IS NULL OR frst_dy_of_wk IS NULL) AS null_key_count FROM plan_lag;

-- plan_run_id
SELECT COUNT(*) AS row_count FROM plan_run_id;
SELECT bu_cd,sls_sum_id,if_mt_oprn_date,frst_dy_of_wk, COUNT(*) AS n FROM plan_run_id
GROUP BY bu_cd,sls_sum_id,if_mt_oprn_date,frst_dy_of_wk HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR sls_sum_id IS NULL OR if_mt_oprn_date IS NULL OR frst_dy_of_wk IS NULL) AS null_key_count FROM plan_run_id;

-- plan_run_length
SELECT COUNT(*) AS row_count FROM plan_run_length;
SELECT bu_cd,sls_sum_id,if_mt_oprn_date,frst_dy_of_wk, COUNT(*) AS n FROM plan_run_length
GROUP BY bu_cd,sls_sum_id,if_mt_oprn_date,frst_dy_of_wk HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR sls_sum_id IS NULL OR if_mt_oprn_date IS NULL OR frst_dy_of_wk IS NULL) AS null_key_count FROM plan_run_length;

-- plan_weekly
SELECT COUNT(*) AS row_count FROM plan_weekly;
SELECT bu_cd,sls_sum_id,if_mt_oprn_date,frst_dy_of_wk, COUNT(*) AS n FROM plan_weekly
GROUP BY bu_cd,sls_sum_id,if_mt_oprn_date,frst_dy_of_wk HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR sls_sum_id IS NULL OR if_mt_oprn_date IS NULL OR frst_dy_of_wk IS NULL) AS null_key_count FROM plan_weekly;

-- plan_agg
SELECT COUNT(*) AS row_count FROM plan_agg;
SELECT bu_cd,sls_sum_id,if_mt_oprn_date, COUNT(*) AS n FROM plan_agg
GROUP BY bu_cd,sls_sum_id,if_mt_oprn_date HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR sls_sum_id IS NULL OR if_mt_oprn_date IS NULL) AS null_key_count FROM plan_agg;

-- order_lines
SELECT COUNT(*) AS row_count FROM order_lines;
SELECT bu_cd,ord_num,ord_dtlc_num, COUNT(*) AS n FROM order_lines
GROUP BY bu_cd,ord_num,ord_dtlc_num HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR ord_num IS NULL OR ord_dtlc_num IS NULL) AS null_key_count FROM order_lines;

-- order_mapped
SELECT COUNT(*) AS row_count FROM order_mapped;
SELECT bu_cd,ord_num,ord_dtlc_num,sls_sum_id, COUNT(*) AS n FROM order_mapped
GROUP BY bu_cd,ord_num,ord_dtlc_num,sls_sum_id HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR ord_num IS NULL OR ord_dtlc_num IS NULL OR sls_sum_id IS NULL) AS null_key_count FROM order_mapped;

-- order_sku_agg
SELECT COUNT(*) AS row_count FROM order_sku_agg;
SELECT bu_cd,sls_sum_id,order_week,itm_cd,cl_cd,sz_cd,le_cd, COUNT(*) AS n FROM order_sku_agg
GROUP BY bu_cd,sls_sum_id,order_week,itm_cd,cl_cd,sz_cd,le_cd HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR sls_sum_id IS NULL OR order_week IS NULL OR itm_cd IS NULL OR cl_cd IS NULL OR sz_cd IS NULL OR le_cd IS NULL) AS null_key_count FROM order_sku_agg;

-- order_agg
SELECT COUNT(*) AS row_count FROM order_agg;
SELECT bu_cd,sls_sum_id,order_week, COUNT(*) AS n FROM order_agg
GROUP BY bu_cd,sls_sum_id,order_week HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR sls_sum_id IS NULL OR order_week IS NULL) AS null_key_count FROM order_agg;

-- usage_panel
SELECT COUNT(*) AS row_count FROM usage_panel;
SELECT bu_cd,sls_sum_id,if_mt_oprn_date, COUNT(*) AS n FROM usage_panel
GROUP BY bu_cd,sls_sum_id,if_mt_oprn_date HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR sls_sum_id IS NULL OR if_mt_oprn_date IS NULL) AS null_key_count FROM usage_panel;

-- usage_base
SELECT COUNT(*) AS row_count FROM usage_base;
SELECT bu_cd,sls_sum_id,if_mt_oprn_date, COUNT(*) AS n FROM usage_base
GROUP BY bu_cd,sls_sum_id,if_mt_oprn_date HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR sls_sum_id IS NULL OR if_mt_oprn_date IS NULL) AS null_key_count FROM usage_base;

-- usage_agg
SELECT COUNT(*) AS row_count FROM usage_agg;
SELECT bu_cd,if_mt_oprn_date, COUNT(*) AS n FROM usage_agg
GROUP BY bu_cd,if_mt_oprn_date HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR if_mt_oprn_date IS NULL) AS null_key_count FROM usage_agg;

-- usage_summary
SELECT COUNT(*) AS row_count FROM usage_summary;
SELECT bu_cd,if_mt_oprn_date, COUNT(*) AS n FROM usage_summary
GROUP BY bu_cd,if_mt_oprn_date HAVING COUNT(*) > 1;
SELECT COUNTIF(bu_cd IS NULL OR if_mt_oprn_date IS NULL) AS null_key_count FROM usage_summary;
```
実行日、対象事業・断面、入力テーブル、Job ID、実行者、例外理由を記録する。業務仕様4点は既存README参照。
