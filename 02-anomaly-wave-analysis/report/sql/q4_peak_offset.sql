-- 図4は最寄りのピークからの距離別に、集約×週の候補率を集計する（負＝前、正＝後、近傍は±2週）。
-- 分母は候補＋限定・売変＋通常範囲＋同値3週以上連続。判定が「指数欠損」の行は除く。
-- 図4bは指数欠損を含む全5区分を total_week_cnt で割る。
SELECT
  bu_cd,
  bu_name,
  yrssn,
  weeks_from_peak,
  COUNTIF(is_intent_candidate AND index_direction = '上方') AS candidate_up_cnt,
  COUNTIF(is_intent_candidate AND index_direction = '下方') AS candidate_down_cnt,
  COUNTIF(is_intent_candidate) AS candidate_week_cnt,
  COUNTIF(reason IN (
      '限定・売変', '通常範囲', '同値3週以上連続', '意思入れ候補'
    )) AS classified_week_cnt,
  COUNTIF(reason IN (
      '限定・売変', '通常範囲', '同値3週以上連続'
    )) AS noncandidate_week_cnt,
  COUNTIF(reason = '限定・売変') AS promo_week_cnt,
  COUNTIF(reason = '通常範囲') AS normal_week_cnt,
  COUNTIF(reason = '同値3週以上連続') AS flat_week_cnt,
  COUNTIF(reason = '指数欠損') AS missing_week_cnt,
  COUNT(*) AS total_week_cnt
FROM `{table}`
WHERE weeks_from_peak IS NOT NULL
GROUP BY bu_cd, bu_name, yrssn, weeks_from_peak
ORDER BY bu_cd, yrssn, weeks_from_peak
