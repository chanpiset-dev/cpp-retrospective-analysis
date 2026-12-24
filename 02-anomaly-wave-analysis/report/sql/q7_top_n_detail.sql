-- 図5: 事業 × シーズンごとに、意思入れあり集約のうち評価期間内の補正後計画数量が大きい上位N集約の週次明細
-- {rank_expr}: 並べ替えに使う集約関数。SUM(sls_qty)=評価期間内の合計、MAX(sls_qty)=ピーク週の数量
-- @top_n: 事業 × シーズンごとの取得件数（0なら空）
-- @top_n_per_dept: 1部門あたりの上限（0以下なら無制限）。1にすると部門が重ならない上位N集約になる
WITH ranked AS (
    SELECT
        bu_cd,
        bu_name,
        yrssn,
        dept_cd_name,
        sls_sum_id,
        {rank_expr} AS rank_qty
    FROM `{table}`
    GROUP BY bu_cd, bu_name, yrssn, dept_cd_name, sls_sum_id
    HAVING LOGICAL_OR(is_adjusted)
),

in_dept AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY bu_cd, yrssn, dept_cd_name
            ORDER BY rank_qty DESC, sls_sum_id
        ) AS dept_rank
    FROM ranked
),

top_n AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY bu_cd, yrssn
            ORDER BY rank_qty DESC, sls_sum_id
        ) AS qty_rank
    FROM in_dept
    WHERE @top_n_per_dept <= 0 OR dept_rank <= @top_n_per_dept
    QUALIFY qty_rank <= @top_n
)

SELECT
    t.bu_cd,
    t.bu_name,
    t.yrssn,
    t.dept_cd_name,
    t.sls_sum_id,
    t.qty_rank,
    t.rank_qty,
    d.sales_week,
    d.sls_qty,
    d.adjst_val,
    d.reason,
    d.is_adjusted,
    d.is_peak_week,
    d.is_near_peak
FROM top_n AS t
INNER JOIN `{table}` AS d
    USING (bu_cd, yrssn, sls_sum_id)
ORDER BY t.bu_cd, t.yrssn, t.qty_rank, d.sales_week
