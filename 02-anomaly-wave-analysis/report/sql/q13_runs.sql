-- 図10。区間は除外条件適用前に切る。通常範囲を取り除いて別の区間を接続しない。
WITH lagged AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sls_sum_id,
        sales_week,
        adjst_val,
        index_band,
        LAG(sales_week) OVER w AS prev_week,
        LAG(adjst_val) OVER w AS prev_idx,
        COUNT(*) OVER (PARTITION BY bu_cd, yrssn, sls_sum_id) AS observed,
        MIN(sales_week) OVER (PARTITION BY bu_cd, yrssn) AS first_week,
        MAX(sales_week) OVER (PARTITION BY bu_cd, yrssn) AS last_week
    FROM `{table}`
    WINDOW w AS (
        PARTITION BY bu_cd, yrssn, sls_sum_id
        ORDER BY sales_week
    )
),

numbered AS (
    SELECT
        *,
        SUM(IF(DATE_DIFF(sales_week, prev_week, DAY) = 7 AND adjst_val = prev_idx, 0, 1))
            OVER (
                PARTITION BY bu_cd, yrssn, sls_sum_id
                ORDER BY sales_week
                ROWS UNBOUNDED PRECEDING
            )
            AS run_id
    FROM lagged
),

segments AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        sls_sum_id,
        run_id,
        adjst_val,
        index_band,
        MAX(observed) AS observed,
        COUNT(*) AS len_w,
        DIV(DATE_DIFF(MAX(last_week), MIN(first_week), DAY), 7) + 1 AS span_w
    FROM numbered
    GROUP BY bu_cd, bu_name, yrssn, sls_sum_id, run_id, adjst_val, index_band
),

ranked AS (
    SELECT
        *,
        adjst_val <= 0.9 OR adjst_val >= 1.1 AS outside_flag,
        ROW_NUMBER()
            OVER (
                PARTITION BY bu_cd, yrssn, sls_sum_id
                ORDER BY len_w DESC, run_id
            )
            AS overall_rank,
        ROW_NUMBER() OVER (
            PARTITION BY bu_cd, yrssn, sls_sum_id
            ORDER BY IF(adjst_val <= 0.9 OR adjst_val >= 1.1, len_w, 0) DESC, run_id
        ) AS outside_rank
    FROM segments
),

expanded AS (
    SELECT
        IF(combined, '99', bu_cd) AS bu_cd,
        IF(combined, '全事業', bu_name) AS bu_name,
        yrssn,
        TO_JSON_STRING(STRUCT(bu_cd, sls_sum_id)) AS item_key,
        view_id,
        IF(view_id = 2 AND NOT outside_flag, 0, len_w) AS length_w,
        IF(view_id = 2 AND NOT outside_flag, 'none', index_band) AS band,
        IF(view_id = 3, adjst_val, NULL) AS exact_idx,
        adjst_val,
        span_w,
        observed
    FROM ranked
    CROSS JOIN UNNEST([FALSE, TRUE]) AS combined
    CROSS JOIN UNNEST([0, 1, 2, 3]) AS view_id
    WHERE view_id = 0
        OR (view_id = 1 AND overall_rank = 1)
        OR (view_id = 2 AND outside_rank = 1)
        OR (view_id = 3 AND len_w >= 3)
),

counts AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        view_id,
        IF(view_id = 3, -1, length_w) AS pos,
        band,
        exact_idx,
        COUNT(*) AS n,
        COUNT(DISTINCT item_key) AS items_n,
        SUM(length_w) AS sum_w,
        MAX(length_w) AS longest,
        COUNTIF(length_w * 2 >= span_w) AS half_n,
        COUNTIF(length_w = span_w AND observed = span_w) AS full_n,
        COUNTIF(length_w = span_w AND observed = span_w AND adjst_val = 1) AS one_n
    FROM expanded
    GROUP BY bu_cd, bu_name, yrssn, view_id, pos, band, exact_idx
)

SELECT *
FROM counts
QUALIFY view_id != 3 OR ROW_NUMBER() OVER (
        PARTITION BY bu_cd, yrssn, view_id
        ORDER BY n DESC, items_n DESC, exact_idx
    ) <= 10
