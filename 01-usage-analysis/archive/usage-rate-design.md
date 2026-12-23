# CPP活用率 — データ設計・実装合意案

既存の [データ理解](data-understanding.md) と [原資料準拠設計](../../docs/cpp-retrospective.md) を補完する新規資料。今回のヒアリング結果を発注仕様に優先適用する。公開用の合成データのみ使用。SQLはBigQuery Standard SQLの例であり実環境未実行。

## 承認済み修正設計（2026-12-11、未実装）

元資料3-2を採用。意思入れなしを共通基準とし、発注有無は母集団の条件とする。01の `plan_used` はTRUEの意味を維持して `is_adjusted` に改名し、共通判定としての `is_utilized` は削除する。01はユーザー担当。週別OR条件・断面LOGICAL_OR・発注判定は今回変更しない。計画基準LEFT JOINと事業×販売集約×断面の一意性を維持する。yr_ssn、department_cdを保持し、数量指標はすべてplan_qtyを使用する。別の計画数量カラムは設けない。

02の候補粒度は事業×イヤーシーズン×部門×断面。以下の加算可能な分子分母を保持する。

| 指標 | 分子 | 分母 | 率カラム（維持） |
|---|---|---|---|
| 全体・個数 | unadjusted_count | total_count | overall_count_usage_rate |
| 発注あり・個数 | ordered_unadjusted_count | ordered_count | ordered_count_usage_rate |
| 全体・数量 | unadjusted_plan_qty | total_plan_qty | overall_qty_usage_rate |
| 発注あり・数量 | ordered_unadjusted_plan_qty | ordered_plan_qty | ordered_qty_usage_rate |

分母0はNULL/NaN。率の平均は禁止。発注数量は発注判定・診断用であり率の重みではない。4分類（意思入れなし/あり×発注あり/なし）の個数と計画数量を保持し、全体との一致を検証する。内訳と数量指標はplan_qtyで統一する。StreamlitはMETRICS、集計・KPI・推移・比較・ランキング・ヒートマップ・明細CSVを同期し、内訳を「意思入れ・発注状況の内訳」とする。本番ではダミー直接参照を除去する。既存UI/UXを維持する。

合成例 A/B/C/D（意思入れなし・発注あり／意思入れあり・発注あり／意思入れなし・発注なし／意思入れあり・発注なし）、計画数量200/400/100/300、発注数量270/80/0/0。期待値は全体個数50%、発注あり個数50%、全体数量30%、発注あり数量33.33%。SQL/Python突合、分母0、4分類合計、再集計、一意性を検証する。

段階別承認を維持：Phase 1 ユーザー作成01の契約確認 → Phase 2 設定化 → Phase 3 02の集計・実行結果レビュー → Phase 4 Streamlit → Phase 5 GCP。各完了時に停止し明示承認を待つ。デプロイ前にも承認を得る。01・02は新指標へ修正済み（事業×断面の集計）。Streamlitは旧定義のまま。

## 1. 目的・分析仕様

事業・販売集約・計画断面ごとに意思入れと当週発注の有無を判定し、4種類の活用率を算出する。

### 1.1 発注側

| 項目 | 仕様・処理内容 | 備考 |
|---|---|---|
| 事業粒度 | 原則として国別事業単位。欧州は一つの事業として扱う。 | bu_cdを使用 |
| SKUの特定 | 事業・単品コード・色・サイズ・レングスの5項目で特定する。 | |
| 発注明細 | 同一発注番号・同一SKUの異なる明細番号も合算する。 | 複数明細の発生理由は未確定 |
| 販売集約への変換 | 販売集約・SKU紐付けマスタを使用して直接変換する。 | 計画集約は経由しない |
| 集計粒度 | 事業・販売集約・発注作成週単位で発注数量を合算する。 | |
| 発注有無の判定 | 発注数量の合算値が正であれば発注ありとする。 | 発注数量自体は評価対象外 |

### 1.2 計画側

| 項目 | 仕様・処理内容 | 備考 |
|---|---|---|
| 計画情報の取得 | 販売集約別計画履歴TVFから直接取得する。 | 使用カラムは第3章参照 |
| 意思入れ判定 | 意思入れ指数・限定情報・売変率を用いて週別に判定する。 | 集約判定の閾値は暫定 |
| 集計粒度 | 事業・販売集約・計画断面単位に集計する。 | |
| 計画数量 | sls_qtyを対象販売週で合算する。 | 数量指標の共通重み |
| 対象範囲 | CPP連携対象・対象販売期間を抽出する。 | TVFの取得条件は要確認 |

### 1.3 計画と発注の紐付け

| 項目 | 仕様・処理内容 | 備考 |
|---|---|---|
| 断面の対応 | 発注作成日が属する週の月曜日を計画断面と対応させる。 | |
| 紐付けキー | 事業・販売集約・断面週の3項目を使用する。 | 実データでの一意性は未検証 |
| 結合方法 | 計画情報を基準にLEFT JOINする。 | 発注がない計画も保持する設計 |
| 未結合の扱い | 発注情報が対応しない計画は発注なしとする。 | 発注取得・SKU対応の完全性確認が前提 |

## 2. データフロー

### 2.1 修正前

```mermaid
flowchart TD
  subgraph O[発注側]
    D[発注ヘッダー<br/>*_hdr] --> H[SKU別発注明細]
    E[発注明細<br/>dtlc] --> H
    G["SKUマスタ<br/>事業・単品 *_itm・色 *_cl・サイズ *_sz・レングス *_le"] --> H
    H --> I[SKUから販売集約へ変換]
    M["販売集約・SKU紐付けマスタ<br/>*_skus_in_sls_sku"] --> I
    I --> J[事業・販売集約・発注作成週別集計]
  end
  subgraph P[計画側]
    A[販売集約別計画履歴TVF<br/>*_pln_hist_wk_sls_sum_cdi] --> B[週別意思入れ判定]
    B --> C[事業・販売集約・断面別計画]
  end
  
  C --> K[事業・販売集約・断面週でLEFT JOIN]
  J --> K
  K --> L[活用率算出用データ]
  
  subgraph R[活用率の指標]
    direction LR
    R1[全体・個数]
    R2[全体・数量]
    R3[発注あり・個数]
    R4[発注あり・数量]
  end

  L --> R1
  L --> R2
  L --> R3
  L --> R4
```

### 2.2 修正後（yrssn絞り込み追加）

緑色は追加処理、オレンジ色は共通マスタ。既存の発注処理・意思入れ判定・4指標は維持する。

```mermaid
flowchart TD
    subgraph S["共通マスタ"]
        M["販売集約・SKU紐付けマスタ<br/>w1_skus_in_sls_sku"]
        G["SKUマスタ<br/>単品 *_itm<br/>色 *_cl・サイズ *_sz・レングス *_le"]
    end

    subgraph P["計画側"]
        A["販売集約別計画履歴TVF<br/>*_pln_hist_wk_sls_sum_cdi"]
        A --> A0["断面蓄積の計画履歴<br/>{plan_snapshot}"]

        P1["事業・販売集約・SKUの一覧"]
        P1 --> P2["SKU属性情報を付与"]
        P2 --> P3["対象26SSで絞り込み<br/>yr_cd=2026<br/>ssn_cd IN (1,2)"]
        P3 --> P4["対象販売集約一覧<br/>DISTINCT 事業・販売集約"]

        A0 --> P5["INNER JOIN<br/>事業・販売集約"]
        P4 --> P5
        P5 --> P6["26SS対象の週別販売計画"]
        P6 --> B["週別意思入れ判定"]
        B --> C["事業・販売集約・断面別計画"]
    end

    subgraph O["発注側"]
        D["発注ヘッダー<br/>*_hdr"] --> H["SKU別発注明細"]
        E["発注明細<br/>*_dtlc"] --> H
        H --> I["SKUから販売集約へ変換"]
        I --> J["事業・販売集約・発注作成週別集計"]
    end

    M -->|販売集約に紐づくSKUを取得| P1
    M -->|発注週時点の販売集約対応| I
    G -->|商品属性・シーズン情報| P2
    G -->|SKU情報| H

    C --> K["事業・販売集約・断面週でLEFT JOIN"]
    J --> K
    K --> L["活用率算出用データ"]

    subgraph R["活用率の指標"]
        direction LR
        R1["全体・個数"]
        R2["全体・数量"]
        R3["発注あり・個数"]
        R4["発注あり・数量"]
    end

    L --> R1
    L --> R2
    L --> R3
    L --> R4

    classDef added fill:#e8f5e9,stroke:#43a047,color:#1b5e20
    classDef shared fill:#fff3e0,stroke:#ef6c00,color:#78350f
    class A0,P1,P2,P3,P4,P5,P6 added
    class M,G shared
```

### 2.3 共通マスタの利用目的

| 共通マスタ | 計画側 | 発注側 |
|---|---|---|
| 販売集約・SKU紐付けマスタ | 販売集約からSKUを特定 | SKUから販売集約を特定 |
| SKUマスタ | イヤーシーズン・商品属性を取得 | 発注明細のSKU情報を取得 |
| 参照時点 | 計画断面 | 発注作成週 |
| 目的 | 対象シーズンの販売集約を特定 | 発注数量を販売集約別に集計 |

### 2.4 計画側の追加処理

| Step | 処理 | 出力粒度 |
|---|---|---|
| 1 | 計画断面時点のSKU対応を結合 | 断面・事業・販売集約・SKU |
| 2 | 単品属性を付与し、yr_ssn = 2026、ssn_cd IN ('1', '2') で抽出 | 断面・事業・販売集約・SKU |
| 3 | DISTINCTで対象販売集約を一意化 | 断面・事業・販売集約 |
| 4 | 元の週別計画と共通3キーでINNER JOIN | 断面・事業・販売集約・販売週 |
| 5 | 既存の意思入れ判定・集計 | 断面・事業・販売集約 |

26SSのSKUを1つ以上含む販売集約を保持する。SKU粒度のまま計画へ結合せず、DISTINCTで計画行の増殖を防ぐ。断面時点の対応履歴・単品属性の参照条件と物理キーは実装時に確認する。断面蓄積の詳細は [断面蓄積設計](plan-snapshot-design.md) を参照（sales_plan_snapshot は図上の論理名）。

今回の更新は処理フローの追加。後続のER図・SQLは既存版を維持しており、シーズン抽出済みの plan_weekly を入力とする前提は変わらない。追加前処理の実SQLは未実装。

## 3. 入力テーブル・カラム

物理テーブル名は部分マスクし、SQLでは正規化済みの論理名を使用する。以下の対応表を社内実装時の置換リストとする。マスク名は実行可能なBigQueryワイルドカードではない。

### 物理取得元と論理テーブルの対応

| 物理取得元（部分マスク） | 種別・役割 | 生成先 | 使用情報・結合方針 |
|---|---|---|---|
| `*_pln_hist_wk_sls_sum_cdi` | 計画履歴TVF | plan_weekly | 事業・販売集約・断面・販売週・指数・数量・限定・売変 |
| `*_hdr` | 発注ヘッダー | order_lines | 事業・発注番号・作成日・状態。明細とのキーは確認 |
| `*_dtlc` | 発注明細 | order_lines | 発注番号・明細番号・商品属性・発注数量 |
| `*_itm` | 単品マスタ | order_lines | 単品コードへの変換。物理キー要確認 |
| `*_cl` | 色マスタ | order_lines | 色コードへの変換 |
| `*_sz` | サイズマスタ | order_lines | サイズコードへの変換 |
| `*_lgth` / `*_le` | レングスマスタ | order_lines | 資料間で接尾辞表記が異なる。実名要確認 |
| `*_skus_in_sls_sku_*` | SKU・販売集約対応 | sku_bridge | 事業・SKU構成・対応時点から販売集約IDを取得 |

参考のみ：`*_pln_wk_sls_sum_*`（計画構造参照）、`*_sls_sum_dy_id_incldng_cdi`（販売集約マスタ、追加情報の取得候補）。`*_attributes_item` と `*_pln_sum_sls_sum_lk_*` は旧代替経路であり、今回の直接対応設計では使用しない。参考候補を必須入力にしない。

### 論理入力と取得元

| SQL名 | 取得元・意味 | 粒度 |
|---|---|---|
| plan_weekly | 販売集約別計画履歴TVF `*_pln_hist_wk_sls_sum_cdi`（対象断面・対象シーズン抽出済み） | 事業・販売集約・断面・販売週 |
| order_lines |  `*_hdr`、`*_dtlc`、`*_itm`、`*_cl`、`*_sz`、レングスマスタから生成した有効発注明細 | 事業・発注番号・明細番号 |
| sku_bridge | SKU・販売集約対応履歴 `*_skus_in_sls_sku_*` | 事業・SKU構成・対応週 |

### 計画側

| カラム | 意味 |
|---|---|
| bu_cd | 事業 |
| sls_sum_id | 販売集約ID |
| if_mt_oprn_date | 計画断面日 |
| frst_dy_of_wk | 販売対象週 |
| adjst_val | 意思入れ指数 |
| sls_qty | 週別計画数量 |
| prom_perd | 限定期間指標 |
| mkdn_rtio | 売変率 |

### 発注側

| カラム | 意味・取得元 |
|---|---|
| bu_cd | 事業 |
| ord_num | 発注番号（ヘッダー・明細結合） |
| ord_dtlc_num | 明細番号 |
| item_cd | 単品コード（*_itm、仮の列名） |
| color_cd | 色コード（仮名） |
| size_cd | サイズコード（仮名） |
| length_cd | レングスコード（仮名） |
| ord_create_date | 発注作成日 |
| ord_qty_pcs | 発注数量 |

ヘッダーと明細の実際の複合キー、各マスタとの物理結合キー、有効発注抽出条件は原SQL・実スキーマで確認する。仮の物理キーを断定しない。order_lines はその結合後の入力で、明細を数量で重複排除しない。

sku_bridge は bu_cd、item_cd、color_cd、size_cd、length_cd、link_week（対応週）、sls_sum_id を持つ想定。発注週時点の対応を使う設計案。

## 4. ER図（論理モデル）

```mermaid
---
config:
  layout: elk
---
erDiagram
    direction TB

    PLAN_WEEKLY["販売集約別計画履歴TVF<br/>*_pln_hist_wk_sls_sum_cdi"]
    ORDER_LINES["SKU別発注明細"]
    SKU_BRIDGE["販売集約・SKU紐付けマスタ<br/>*_skus_in_sls_sku"]

    PLAN_AGG["断面別販売計画"]
    ORDER_AGG["週別販売集約発注"]

    USAGE_PANEL["活用率算出用データ"]

    PLAN_WEEKLY }|--|| PLAN_AGG : "事業・販売集約の意思入れ有無を集計"

    ORDER_LINES }o..|| SKU_BRIDGE : "販売集約IDを取得"
    ORDER_LINES }|--|| ORDER_AGG : "事業・販売集約の発注有無を集計"

    PLAN_AGG ||--|| USAGE_PANEL : "計画を基準に保持"
    ORDER_AGG |o..o| USAGE_PANEL : "共通3キーでLEFT JOIN"

    PLAN_AGG {
        string bu_cd PK "事業"
        string sls_sum_id PK "販売集約ID"
        date if_mt_oprn_date PK "計画断面週(月曜)"
        bool is_adjusted "意思入れ有無"
        numeric sls_qty "計画数量"
    }

    ORDER_AGG {
        string bu_cd PK "事業"
        string sls_sum_id PK "販売集約ID"
        date ord_create_date PK "発注作成日(月曜週に変換)"
        numeric ord_qty_pcs "発注合計数量"
        bool has_order "発注有無"
    }

    USAGE_PANEL {
        string bu_cd PK "事業"
        string sls_sum_id PK "販売集約ID"
        date if_mt_oprn_date PK "計画断面日"
        bool is_adjusted "意思入れ有無"
        bool has_order "発注有無"
        numeric sls_qty "計画数量"
    }
```

PKは複合論理キー。対応履歴の一意性と対象範囲を検証した場合の関係。計画なしの発注は別途監査し、活用率の母集団には加えない。

### ER図の読み方

- `||`：必ず1行（1対1）
- `o|`：0または1行
- `o{`：0行以上（0対多）
- `|{`：1行以上（1対多）
- `PK`：主キー。複数のPK列を組み合わせて1行を特定する。

例えば、断面別販売計画1行には複数の販売週が対応する。一方、集計後の発注は同じ事業・販売集約・断面週に最大1行だけ対応する。

図の日本語名はSQLの論理名に対応する。週別販売計画 = plan_weekly、断面別販売計画 = plan_agg、販売集約SKU対応マスタ = sku_bridge、SKU別発注明細 = order_lines、週別販売集約発注 = order_agg、活用率算出用データ = usage_panel。

計画と発注は集計後に共通3キーで最大1対1。計画のみ、発注のみのキーも存在し得る。計画を母集団とするためLEFT JOINを採用する。INNER JOINでは発注情報のない計画が消え、全体活用率の母集団が変わる。発注取得・対応の完全性確認後に限り未結合を発注なしとする。

マスタ名は公開用に部分マスク。レングスマスタの接尾辞は今回提示された表記を使用し、物理名は実装時に確認する。

## 5. ダミーデータと一連のSQL

以下のSQLブロックを同じBigQueryスクリプトで順番に実行する想定。合成例では全行CPP連携済み、販売期間は4週、対象シーズンは一つ、計画数量と計画数量は同じと仮定する。実際のTVF引数・型・対象抽出は未確認。

### 5.1 入力を作成

計画断面は2027-01-04、販売週は2027-02-01から4週。全て架空の事業・商品コード。

| 集約 | 週別指数 | 週別数量 | 限定・売変 |
|---|---|---|---|
| A | 1.00, 1.25, 1.25, 1.25 | 50,50,50,50 | なし |
| B | 1.00, 1.30, 1.00, 1.00 | 100,100,100,100 | なし |
| C | 1.00, 1.30, 1.00, 1.00 | 25,25,25,25 | 第2週限定 |
| D | 1.00, 0.80, 1.00, 1.00 | 75,75,75,75 | なし |

```sql
CREATE TEMP TABLE plan_weekly AS
SELECT
  'B01' AS bu_cd,
  g.id AS sls_sum_id,
  DATE '2027-01-04' AS if_mt_oprn_date,
  DATE_ADD(DATE '2027-02-01', INTERVAL w WEEK) AS frst_dy_of_wk,
  g.idx[OFFSET(w)] AS adjst_val,
  g.qty AS sls_qty,
  IF(g.id = 'C' AND w = 1, 1, 0) AS prom_perd,
  0 AS mkdn_rtio
FROM UNNEST([
  STRUCT('A' AS id, [NUMERIC '1',1.25,1.25,1.25] AS idx, 50 AS qty),
  STRUCT('B', [NUMERIC '1',1.30,1,1], 100),
  STRUCT('C', [NUMERIC '1',1.30,1,1], 25),
  STRUCT('D', [NUMERIC '1',0.80,1,1], 75)
]) AS g
CROSS JOIN UNNEST(GENERATE_ARRAY(0,3)) AS w;

-- ヘッダー・明細・商品マスタ結合後の合成入力
CREATE TEMP TABLE order_lines AS
SELECT 'B01' AS bu_cd, x.*,
  'RED' AS color_cd, 'M' AS size_cd, 'STD' AS length_cd
FROM UNNEST([
  STRUCT('O1' AS ord_num, 1 AS ord_dtlc_num, 'I1' AS item_cd,
         DATE '2027-01-05' AS ord_create_date, 100 AS ord_qty_pcs),
  STRUCT('O1', 2, 'I1', DATE '2027-01-05', 100),
  STRUCT('O1', 3, 'I1', DATE '2027-01-05', 50),
  STRUCT('O2', 1, 'I2', DATE '2027-01-06', 20),
  STRUCT('O3', 1, 'I3', DATE '2027-01-06', 80),
  STRUCT('O4', 1, 'I4', DATE '2027-01-07', 0)
]) AS x;

CREATE TEMP TABLE sku_bridge AS
SELECT 'B01' AS bu_cd, x.*,
  'RED' AS color_cd, 'M' AS size_cd, 'STD' AS length_cd,
  DATE '2027-01-04' AS link_week
FROM UNNEST([
  STRUCT('I1' AS item_cd, 'A' AS sls_sum_id),
  STRUCT('I2', 'A'), STRUCT('I3', 'B'), STRUCT('I4', 'C')
]) AS x;
```

### 5.2 計画：週別意思入れ判定

入力 plan_weekly → 出力 weekly_adjustment（同じ週別粒度）。

以下のいずれかに該当する週は意思入れなし（OR条件）。
1. 0.9 < adjst_val < 1.1（境界を含まない）。
2. 同じ指数が3週以上連続。
3. 限定期間指標または売変率が正。

```sql
ASSERT NOT EXISTS (
  SELECT 1 FROM plan_weekly
  GROUP BY bu_cd,sls_sum_id,if_mt_oprn_date,frst_dy_of_wk
  HAVING COUNT(*) > 1
) AS 'Duplicate plan week';
ASSERT NOT EXISTS (
  SELECT 1 FROM plan_weekly
  WHERE bu_cd IS NULL OR sls_sum_id IS NULL
    OR if_mt_oprn_date IS NULL OR frst_dy_of_wk IS NULL
    OR adjst_val IS NULL OR sls_qty IS NULL OR sls_qty < 0
    OR prom_perd IS NULL OR mkdn_rtio IS NULL
    OR if_mt_oprn_date != DATE_TRUNC(if_mt_oprn_date,WEEK(MONDAY))
    OR frst_dy_of_wk != DATE_TRUNC(frst_dy_of_wk,WEEK(MONDAY))
) AS 'Invalid plan input';

CREATE TEMP TABLE weekly_adjustment AS
WITH previous_week AS (
  SELECT *,
    LAG(adjst_val) OVER w AS prev_index,
    LAG(frst_dy_of_wk) OVER w AS prev_week
  FROM plan_weekly
  WINDOW w AS (
    PARTITION BY bu_cd,sls_sum_id,if_mt_oprn_date
    ORDER BY frst_dy_of_wk
  )
),
run_ids AS (
  SELECT *,
    SUM(IF(adjst_val = prev_index
      AND DATE_DIFF(frst_dy_of_wk,prev_week,DAY)=7,0,1))
    OVER (
      PARTITION BY bu_cd,sls_sum_id,if_mt_oprn_date
      ORDER BY frst_dy_of_wk ROWS UNBOUNDED PRECEDING
    ) AS run_id
  FROM previous_week
),
run_lengths AS (
  SELECT *,
    COUNT(*) OVER (
      PARTITION BY bu_cd,sls_sum_id,if_mt_oprn_date,run_id
    ) AS run_length
  FROM run_ids
)
SELECT *,
  NOT (
    (adjst_val > NUMERIC '0.9' AND adjst_val < NUMERIC '1.1')
    OR run_length >= 3
    OR prom_perd > 0 OR mkdn_rtio > 0
  ) AS has_manual_adjustment
FROM run_lengths;
```

| 集約 | W1 | W2 | W3 | W4 | 理由 |
|---|---|---|---|---|---|
| A | なし | なし | なし | なし | 許容範囲・3週連続 |
| B | なし | あり | なし | なし | W2のみ条件外 |
| C | なし | なし | なし | なし | W2限定 |
| D | なし | あり | なし | なし | W2のみ条件外 |

### 5.3 計画：販売集約・断面単位へ集計

意思入れ率 = 意思入れあり週数 / 全対象週数。0%なら活用あり、0%超なら活用なし（既存設計の暫定閾値。原資料の「0%以上」は要確認）。

```sql
CREATE TEMP TABLE plan_agg AS
SELECT bu_cd, sls_sum_id, if_mt_oprn_date AS snapshot_date,
  COUNT(*) AS target_weeks,
  COUNTIF(has_manual_adjustment) AS adjusted_weeks,
  SAFE_DIVIDE(COUNTIF(has_manual_adjustment),COUNT(*)) AS adjustment_rate,
  COUNTIF(has_manual_adjustment)>0 AS is_adjusted,
  SUM(sls_qty) AS plan_qty
FROM weekly_adjustment
GROUP BY bu_cd,sls_sum_id,snapshot_date;
```

| 集約 | 意思入れ週数 | 意思入れ率 | 意思入れなし | 計画数量 |
|---|---:|---:|---|---:|
| A | 0/4 | 0% | あり | 200 |
| B | 1/4 | 25% | なし | 400 |
| C | 0/4 | 0% | あり | 100 |
| D | 1/4 | 25% | なし | 300 |

### 5.4 発注：SKUから販売集約へ変換

入力 order_lines、sku_bridge → 出力 mapped_orders（明細粒度）。明細を維持し、同一SKUの異なる明細も合算対象とする。

```sql
ASSERT NOT EXISTS (
  SELECT 1 FROM order_lines
  GROUP BY bu_cd,ord_num,ord_dtlc_num HAVING COUNT(*) > 1
) AS 'Duplicate order line';
ASSERT NOT EXISTS (
  SELECT 1 FROM order_lines
  WHERE bu_cd IS NULL OR ord_num IS NULL OR ord_dtlc_num IS NULL
    OR ord_create_date IS NULL OR ord_qty_pcs IS NULL
) AS 'Invalid order input';

CREATE TEMP TABLE mapped_orders AS
SELECT o.*, b.sls_sum_id,
  DATE_TRUNC(o.ord_create_date,WEEK(MONDAY)) AS order_week
FROM order_lines AS o
LEFT JOIN sku_bridge AS b
  ON o.bu_cd=b.bu_cd
  AND o.item_cd=b.item_cd
  AND o.color_cd=b.color_cd
  AND o.size_cd=b.size_cd
  AND o.length_cd=b.length_cd
  AND DATE_TRUNC(o.ord_create_date,WEEK(MONDAY))=b.link_week;

ASSERT NOT EXISTS (
  SELECT 1 FROM mapped_orders
  GROUP BY bu_cd,ord_num,ord_dtlc_num
  HAVING COUNT(*) != 1 OR COUNTIF(sls_sum_id IS NULL)>0
) AS 'Missing or ambiguous SKU mapping';
```

| 発注番号 | 明細 | SKUの単品部分 | 集約 | 作成日 | 数量 |
|---|---:|---|---|---|---:|
| O1 | 1 | I1 | A | 1/5 | 100 |
| O1 | 2 | I1 | A | 1/5 | 100 |
| O1 | 3 | I1 | A | 1/5 | 50 |
| O2 | 1 | I2 | A | 1/6 | 20 |
| O3 | 1 | I3 | B | 1/6 | 80 |
| O4 | 1 | I4 | C | 1/7 | 0 |

### 5.5 発注：販売集約・週単位へ集計

```sql
CREATE TEMP TABLE order_agg AS
SELECT bu_cd,sls_sum_id,order_week,
  SUM(ord_qty_pcs) AS order_qty,
  SUM(ord_qty_pcs)>0 AS has_order
FROM mapped_orders
GROUP BY bu_cd,sls_sum_id,order_week;
```

| 集約 | 発注作成週 | 合算数量 | 発注あり |
|---|---|---:|---|
| A | 1/4 | 270 | TRUE |
| B | 1/4 | 80 | TRUE |
| C | 1/4 | 0 | FALSE |

Dは発注明細なし。発注取得が完全なら結合時にFALSEとなる。

### 5.6 計画と発注の結合

共通キーは bu_cd、sls_sum_id、snapshot_date = order_week。販売対象週と発注作成週を直接結合しない。

```sql
CREATE TEMP TABLE usage_panel AS
SELECT p.*,
  COALESCE(o.has_order,FALSE) AS has_order,
  COALESCE(o.order_qty,0) AS order_qty
FROM plan_agg AS p
LEFT JOIN order_agg AS o
  ON p.bu_cd=o.bu_cd
  AND p.sls_sum_id=o.sls_sum_id
  AND p.snapshot_date=o.order_week;

ASSERT (SELECT COUNT(*) FROM usage_panel)
     = (SELECT COUNT(*) FROM plan_agg) AS 'Join fanout';
```

全行事業B01・断面1/4。

| 集約 | is_adjusted（意思入れあり） | 発注あり | 計画数量 | 発注数量 |
|---|---|---|---:|---:|
| A | FALSE | TRUE | 200 | 270 |
| B | TRUE | TRUE | 400 | 80 |
| C | FALSE | FALSE | 100 | 0 |
| D | TRUE | FALSE | 300 | 0 |

## 6. 活用率の計算

原資料の4指標を維持する。発注数量は発注有無判定専用であり数量ベース活用率の重みではない。

| 指標 | 計算式（分子 / 分母） | 合成例 |
|---|---|---|
| 全体・件数 | 意思入れなし集約数 / 全対象集約数 | 2/4 = 50% |
| 全体・数量 | 意思入れなし計画数量 / 全対象計画数量 | 300/1000 = 30% |
| 発注あり・件数 | 発注ありかつ意思入れなし集約数 / 発注あり集約数 | 1/2 = 50% |
| 発注あり・数量 | 発注ありかつ意思入れなし計画数量 / 発注あり計画数量 | 200/600 = 33.33% |

④もplan_qty（sls_qtyの合計）を使用する。

補足指標（原資料4指標とは別）：発注ありかつ活用あり / 全対象 = 1/4 = 25%。全対象のうち実際に発注もあった割合を把握する場合に使用。採用は別途合意。

```sql
-- 入力 usage_panel、出力 usage_summary
-- plan_qtyを共通重みとする合成例
CREATE TEMP TABLE usage_summary AS
WITH totals AS (
  SELECT bu_cd,snapshot_date,
    COUNT(*) AS total_n,
    COUNTIF(NOT is_adjusted) AS used_n,
    SUM(plan_qty) AS total_qty,
    SUM(IF(NOT is_adjusted,plan_qty,0)) AS used_qty,
    COUNTIF(has_order) AS ordered_n,
    COUNTIF(has_order AND NOT is_adjusted) AS ordered_used_n,
    SUM(IF(has_order,plan_qty,0)) AS ordered_plan_qty,
    SUM(IF(has_order AND NOT is_adjusted,plan_qty,0)) AS ordered_used_plan_qty
  FROM usage_panel
  GROUP BY bu_cd,snapshot_date
)
SELECT *,
  SAFE_DIVIDE(used_n,total_n) AS count_rate,
  SAFE_DIVIDE(used_qty,total_qty) AS qty_rate,
  SAFE_DIVIDE(ordered_used_n,ordered_n) AS ordered_count_rate,
  SAFE_DIVIDE(ordered_used_plan_qty,ordered_plan_qty) AS ordered_qty_rate
FROM totals;

SELECT * FROM usage_summary ORDER BY bu_cd,snapshot_date;
```

分母0はNULL（算出対象なし）。事業横断の集計は分子・分母を合算して再計算し、率の単純平均はしない。

```mermaid
flowchart TD
  P[全対象4集約] --> U[活用あり A・C]
  P --> O[発注あり A・B]
  O --> OU[発注ありかつ活用あり A]
  U --> R1[件数 50%・数量 30%]
  OU --> R2[発注件数 50%・計画数量重み 33.33%]
```

図の計画数量重みは「発注あり集約の計画数量による重み」を意味し、実発注数量ではない。

## 7. 実装前の確認・合意

| 確認 | 判定基準 |
|---|---|
| 計画の一意性 | 事業・販売集約・断面・販売週で重複なし |
| 対象母集団 | TVF取得条件でCPP連携済み・対象年シーズンを抽出可能か |
| 対象販売期間 | TVFが開始〜終了週を欠測なく返すか。内部の週欠損だけでなく両端も確認 |
| 事業・販売集約ID | 両系統で同じコード体系か。年・シーズンでIDが再利用されるならキーを追加 |
| SKU対応 | 発注週の1SKUが1販売集約に対応し、未対応・多重対応がない |
| 発注の完全性 | 有効状態、取消、取得期間、週の締めを確認。未取得を発注なしにしない |
| 物理結合 | ヘッダー・明細・各マスタのキーとコード型、NULLレングスの扱いを確認 |
| 意思入れ閾値 | 0%超を意思入れありとする暫定案を合意 |
| 断面 | 月曜の日付で一致すること |

構造上は共通3キーで結合可能。実データでの一意性・完全性は未検証。上記の前提が成立すれば追加の計画集約経由処理は不要。旧設計は履歴として残し、本資料の発注仕様を新しい実装案とする。


## 8. 設計思想と責務分離

設計原則は、母集団を先に確定し、異なる粒度のデータをそれぞれ集計してから結合すること。計画側と発注側は独立して検証可能にする。物理テーブルの数は処理ステップ数と一致させる必要がない。以下は実装提案であり、未確認の業務仕様を確定するものではない。

| 原則 | 採用理由 | 実装への反映 |
|---|---|---|
| 粒度優先 | 多対多結合と数量の水増しを防ぐ | 各段階の論理キーを定義 |
| 母集団優先 | 発注なしの計画を評価から落とさない | plan_aggを基準にLEFT JOIN |
| 責務分離 | 意思入れと発注の判定を独立検証 | 計画系・発注系のCTEを分離 |
| 最小永続化 | 中間結果の管理負荷を抑える | usage_panelを基本の保存対象とし、usage_summaryはビュー候補 |
| 再現性 | 過去断面の再計算条件を追跡 | 入力版・取得条件・判定ルール版を記録 |
| 品質優先 | 未取得を発注なしと誤認しない | 品質検査失敗時は公開しない |

## 9. テーブル設計

### 9.1 論理テーブル一覧と保存方針

| 論理名 | 1行の意味 | 論理キー | 実装候補 |
|---|---|---|---|
| plan_weekly | 断面内の販売対象1週 | 事業・販売集約・断面・販売週 | TVF取得CTE |
| weekly_adjustment | 1販売週の判定結果 | 同上 | CTE |
| plan_agg | 1断面の販売集約計画 | 事業・販売集約・断面 | CTE |
| order_lines | 有効発注明細1行 | 事業・発注番号・明細番号（要検証） | CTE |
| sku_bridge | 対応週の1SKUの販売集約 | 事業・SKU4構成・対応週（要検証） | 取得CTE |
| mapped_orders | 販売集約対応後の1発注明細 | order_linesと同じ | CTE |
| order_agg | 1販売集約の1週の発注 | 事業・販売集約・発注作成週 | CTE |
| usage_panel | 1断面の1対象販売集約 | 事業・販売集約・断面 | 永続テーブル候補 |
| usage_summary | 1事業の1断面の4指標 | 事業・断面 | ビュー候補 |

複数シーズンでキーが衝突する場合は対象年・シーズンをキーに追加する。実スキーマで検証するまで物理主キーは確定しない。

### 9.2 usage_panel 出力スキーマ案

| カラム | 型（案） | NULL | 生成方法・意味 |
|---|---|---|---|
| bu_cd | STRING | 不可 | 計画側の事業 |
| sls_sum_id | STRING | 不可 | 計画側の販売集約ID |
| snapshot_date | DATE | 不可 | 計画断面日 |
| target_weeks | INT64 | 不可 | 対象販売週数。期待週数と一致すること |
| adjusted_weeks | INT64 | 不可 | 意思入れあり週数 |
| adjustment_rate | FLOAT64 | 不可 | adjusted_weeks / target_weeks |
| is_adjusted | BOOL | 不可 | TRUEは意思入れあり（断面判定） |
| plan_qty | NUMERIC | 不可 | 対象週のsls_qty合計 |
| has_order | BOOL | 不可 | 発注数量合計が正 |
| order_qty | NUMERIC | 不可 | 対応週の発注数量合計。発注なしは0 |
| rule_version | STRING | 不可 | 判定仕様の版（実装案） |
| processed_at | TIMESTAMP | 不可 | 処理時刻（実装案） |

数量指標はplan_qtyに統一する。型は論理設計案であり、実データの型・精度に合わせる。処理時刻は再実行で変わり得るため業務結果の同一性比較から除く。

### 9.3 usage_summary 出力スキーマ案

キーはbu_cd（STRING）、snapshot_date（DATE）。以下の分子・分母を保持し、率だけを保存しない。

| 指標 | 分子カラム | 分母カラム | 率カラム |
|---|---|---|---|
| 全体・件数 | used_n | total_n | count_rate |
| 全体・数量 | used_qty | total_qty | qty_rate |
| 発注あり・件数 | ordered_used_n | ordered_n | ordered_count_rate |
| 発注あり・数量 | ordered_used_plan_qty | ordered_plan_qty | ordered_qty_rate |

件数はINT64、数量はNUMERIC、率はFLOAT64を候補とする。分母0の率はNULL。第6章の合成SQLと本番設計はともにplan_qtyを使用する。

## 10. クエリ設計

### 10.1 処理単位と契約

| 処理 | 入力 | 出力 | 検証条件 |
|---|---|---|---|
| 計画取得 | 断面・事業・年シーズン | plan_weekly | CPP対象・販売期間・一意性 |
| 週別判定 | plan_weekly | weekly_adjustment | 行数維持、OR条件、連続週判定 |
| 計画集計 | weekly_adjustment | plan_agg | 期待週数一致、数量保存 |
| 発注取得 | ヘッダー・明細・SKUマスタ | order_lines | 有効状態、明細一意性、取得完了 |
| SKU変換 | order_lines・sku_bridge | mapped_orders | 明細1行に対応1件、数量保存 |
| 発注集計 | mapped_orders | order_agg | 共通キー一意、数量保存 |
| 結合 | plan_agg・order_agg | usage_panel | 計画行数・キー・数量維持 |
| 指標集計 | usage_panel | usage_summary | 分子分母整合、分母0処理 |

### 10.2 実行パラメータ案

snapshot_date（DATE、月曜）、対象事業（ARRAY<STRING>）、対象年・シーズン（型は実スキーマ確認）、rule_version（STRING）。発注取得範囲はsnapshot_date以上、7日後未満とする。TIMESTAMPの場合は業務日付への変換タイムゾーンを確認する。TVFの実引数は原SQLで確認する。販売対象週と発注作成週を混同しない。

### 10.3 物理入力の置換箇所

本番SQLでは次の3つの入力生成部分だけを実環境に合わせて実装する。第5章の合成入力生成を置き換え、後続の判定・集計SQLを再利用する。

| 入力生成 | FROM / JOIN の取得元（部分マスク） | 出力 |
|---|---|---|
| 計画取得 | FROM `*_pln_hist_wk_sls_sum_cdi`（TVF、引数要確認） | plan_weekly |
| 発注取得 | FROM `*_hdr` JOIN `*_dtlc`、単品 `*_itm`・色 `*_cl`・サイズ `*_sz`・レングスマスタを参照 | order_lines |
| SKU対応取得 | FROM `*_skus_in_sls_sku_*`（発注週の対応時点） | sku_bridge |

実際の物理結合キー・マスタ参照方法・TVF引数は確認後に記述する。未確認のJOIN条件を実行可能SQLとして捏造しない。上記は取得元を識別するための置換仕様である。

### 10.4 本番クエリの構成案

```mermaid
flowchart TD
  A[パラメータ・取得条件] --> B[計画取得と判定CTE]
  A --> C[発注取得とSKU変換CTE]
  B --> D[計画集計]
  C --> E[発注集計]
  D --> F[品質検査・LEFT JOIN]
  E --> F
  F --> G[検証済み断面の保存]
  G --> H[活用率集計ビュー]
```

第5章のTEMP TABLE方式は各段階を検証するための合成テスト用。本番はCTEを基本とするが、BigQueryのASSERTで複数段階を検査する際は一時テーブルを利用してもよい。CTEが必ず一度だけ評価されるとは仮定しない。

## 11. 実装・更新設計

| 項目 | 推奨案 |
|---|---|
| 実行単位 | 事業・対象シーズン・断面。発注週締めと取得完了後に確定 |
| 保存 | usage_panelをsnapshot_dateでパーティション化、bu_cd・sls_sum_idでクラスタ化する候補 |
| 再実行 | 検証済みの対象範囲をトランザクション内でDELETE/INSERTし、古い対象外行も除去する |
| 失敗時 | 既存の確定結果を維持し、異常内容を記録 |
| 履歴 | 入力取得時点、入力版（取得可能な場合）、ルール版、対象範囲を記録 |
| 可視化 | usage_summaryから4指標と分子分母を取得 |
| コスト | 断面・事業で入力を絞り、実行計画・処理バイト数を確認 |

再実行時に対象範囲が空の場合は正常な空母集団か取得失敗かを区別する。年シーズンが保存範囲の識別に必要なら出力にも保持する。保存先・権限・更新頻度・入力履歴の保持可能性は未確定。

## 12. 品質検査・テスト設計

| ケース | 期待結果 |
|---|---|
| 合成データA〜D | 4指標が50%、30%、50%、33.33% |
| 指数0.9、1.1 | 許容範囲条件はFALSE。他のOR条件は独立評価 |
| 同一指数2週・3週 | 連続条件はそれぞれFALSE・TRUE |
| 途中の販売週欠損 | 連続判定を分断し、期待週数不一致なら公開停止 |
| 限定・売変週 | 他の条件外でも意思入れなし |
| 同一SKU・別明細 | 全明細を合算 |
| SKU未対応・多重対応 | 品質検査失敗。黙って除外しない |
| 発注なし・数量0 | 取得完了確認後に発注なし |
| 負数量・取消 | 有効発注仕様を確定し、その条件に従う |
| 日曜・月曜発注 | 異なる月曜断面に対応 |
| 計画なしの発注 | 母集団に加えず件数・数量を監査 |
| 分母0 | NULL |
| 同じ断面の再実行 | 業務キー重複なし、同一入力・ルールなら業務結果一致 |

受入基準：対象母集団・計画数量・意思入れ閾値・有効発注・物理キーを確定し、合成テストと実データの件数・数量突合を通過すること。現時点ではBigQuery未実行のためテスト合格を宣言しない。

## 13. 実装順序

| 順序 | 作業 | 完了条件 |
|---|---|---|
| 1 | 入力仕様確定 | 第7章の未確定事項を解消 |
| 2 | 計画側クエリ | 週別判定と集約を単独検証 |
| 3 | 発注側クエリ | 明細・SKU対応・集計を単独検証 |
| 4 | 結合・4指標 | 母集団維持と分子分母突合 |
| 5 | 保存・再実行 | 対象範囲更新と重複防止を検証 |
| 6 | 可視化 | 事業・断面別の4指標を表示し元集計と一致 |

既存の合成SQLを出発点とし、物理入力の確定後に本番SQLへ移行する。設計合意前に永続テーブルを作成しない。

### 2026-12-11 追加合意
数量指標は全体・発注ありとも既存の `plan_qty` を使用する。別の数量カラムは不要。01・02のSQLは修正済み、Streamlitは未修正。SQLのCTE別目的・入力・粒度、日本語コメント、インデントを維持する。段階別レビューを継続し、案件側01の属性付与後に02の集計粒度を拡張する。
