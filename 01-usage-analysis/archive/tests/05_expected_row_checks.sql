-- 正常系：件数だけでなく行単位の値を照合する。01〜04の後に実行。
ASSERT NOT EXISTS (
    SELECT 1 FROM plan_run_length
    WHERE run_length
        != CASE WHEN sls_sum_id = 'B' THEN IF(frst_dy_of_wk = DATE '2026-06-01', 1, 2) ELSE 3 END
        OR run_id
        != CASE WHEN sls_sum_id = 'B' AND frst_dy_of_wk > DATE '2026-06-01' THEN 2 ELSE 1 END
) AS 'run values';
ASSERT NOT EXISTS (
    SELECT 1 FROM plan_lag
    WHERE prev_week IS DISTINCT FROM IF(
            frst_dy_of_wk = DATE '2026-06-01', NULL, DATE_SUB(frst_dy_of_wk, INTERVAL 7 DAY)
        )
        OR prev_adjst_val IS DISTINCT FROM CASE
            WHEN frst_dy_of_wk = DATE '2026-06-01' THEN NULL WHEN sls_sum_id = 'A' THEN 1.0 WHEN
                sls_sum_id = 'B' AND frst_dy_of_wk = DATE '2026-06-15'
                THEN 1.3
            ELSE 1.2
        END
) AS 'lag values';
ASSERT NOT EXISTS (
    SELECT 1 FROM plan_weekly
    WHERE is_adjusted IS DISTINCT FROM (sls_sum_id = 'B')
) AS 'weekly values';
ASSERT NOT EXISTS (
    SELECT 1 FROM usage_panel
    WHERE plan_qty IS DISTINCT FROM CASE sls_sum_id
            WHEN 'A' THEN 30 WHEN 'B' THEN 60 WHEN 'C' THEN 90 WHEN 'D' THEN 120
        END
        OR order_qty IS DISTINCT FROM CASE sls_sum_id WHEN 'A' THEN 10 WHEN 'B' THEN 20 ELSE 0 END
        OR is_adjusted IS DISTINCT FROM (sls_sum_id = 'B')
        OR has_order IS DISTINCT FROM (sls_sum_id IN ('A', 'B'))
        OR adjusted_week_count != IF(sls_sum_id = 'B', 3, 0)
        OR unadjusted_week_count != IF(sls_sum_id = 'B', 0, 3)
        OR plan_week_count != 3
        OR adjustment_rate != IF(sls_sum_id = 'B', 1, 0)
) AS 'panel values';
ASSERT (SELECT
    total_count = 4 AND unadjusted_count = 3 AND ordered_count = 2 AND ordered_unadjusted_count = 1
    AND total_plan_qty = 300
    AND unadjusted_plan_qty = 240
    AND ordered_plan_qty = 90
    AND ordered_unadjusted_plan_qty = 30
FROM (
    SELECT
        SUM(total_count) AS total_count,
        SUM(unadjusted_count) AS unadjusted_count,
        SUM(ordered_count) AS ordered_count,
        SUM(ordered_unadjusted_count) AS ordered_unadjusted_count,
        SUM(total_plan_qty) AS total_plan_qty,
        SUM(unadjusted_plan_qty) AS unadjusted_plan_qty,
        SUM(ordered_plan_qty) AS ordered_plan_qty,
        SUM(ordered_unadjusted_plan_qty) AS ordered_unadjusted_plan_qty
    FROM usage_agg
)) AS 'all aggregates';
ASSERT NOT EXISTS (
    SELECT 1 FROM usage_panel
    WHERE yrssn IS DISTINCT FROM IF(sls_sum_id IN ('A', 'B'), '26Sp', '26Su')
        OR dept_cd_name IS DISTINCT FROM IF(sls_sum_id IN ('A', 'B'), 'D1: Dept1', 'D2: Dept2')
        OR bu_name IS DISTINCT FROM 'UQJP'
) AS 'propagated attributes';
