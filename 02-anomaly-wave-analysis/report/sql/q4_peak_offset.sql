-- 図4: 最も近いピーク週からの距離（週）別の意思入れ候補週数
-- weeks_from_peak: 負=ピーク前、0=ピーク週、正=ピーク後。±2週が「ピーク近傍」。
-- 候補週率は分母を「限定・売変を除く週数」(nonpromo_week_cnt) にする。限定・売変の週は意思入れの有無を
-- 判定できず、ピーク週が売変で埋まると率が構造的に下がるため。reason別の週数も返す（積み上げ図用）。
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
