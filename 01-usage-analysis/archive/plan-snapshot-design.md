# TVF計画履歴の断面蓄積設計

## 1. 目的・設計思想

販売集約別計画履歴TVF（`*_pln_hist_wk_sls_sum_cdi`）を週次断面ごとに呼び出し、活用率分析の入力として保存する。判定・集計は [活用率設計](usage-rate-design.md) に分離する。

| 原則 | 理由 |
|---|---|
| 断面単位で取得 | TVFの取得時点を明示する |
| 週別粒度を維持 | 後続の意思入れ判定に必要 |
| 最小構成 | TVF取得結果を直接INSERTする |
| 取得と分析を分離 | TVFを毎回呼び出さず分析を再実行できる |

## 2. テーブル作成フロー

### 2.1 全体像（最小構成）

```mermaid
flowchart TD
    A[断面日一覧生成] --> B[TVF取得]
    B --> C[INSERT・保存]
    C --> D[次の断面]
```

保存先テーブルを最初に1回作成し、スクリプトを1回実行する。TVF取得とINSERTを対象断面数分繰り返し、全断面を1つのテーブルに保存する。定期実行は想定しない。

### 2.2 詳細フロー

```mermaid
flowchart TD
    A["空の保存先テーブル作成<br/>CREATE TABLE plan_snapshot"]
    A --> B["断面週一覧生成<br/>GENERATE_DATE_ARRAY"]
    B --> C["断面別販売計画履歴取得<br/>TVF"]
    C --> D["断面別販売計画履歴テーブルへ保存<br/>INSERT INTO plan_snapshot"]
    D --> E{"次の断面？"}
    E -->|Yes| C
    E -->|No| F["全断面の保存完了<br/>plan_snapshot"]
```

## 3. テーブル設計

| テーブル | 種別 | 粒度 |
|---|---|---|
| `*_pln_hist_wk_sls_sum_cdi` | 既存TVF | 実スキーマ要確認 |
| plan_snapshot | 永続中間テーブル（新規案） | 事業・年・シーズン・販売集約・断面・販売週 |

以下は論理スキーマ案。元の提示SQLの英語名を維持し、確認済みの業務カラムとの対応を明記する。

| 保存カラム | 型案 | TVF取得元・生成方法 |
|---|---|---|
| snapshot_date | DATE | TVF引数の断面日。実際の if_mt_oprn_date と一致確認 |
| business_id | STRING | bu_cd |
| season_year | INT64 | 元カラム未確認 |
| season_id | STRING | 元カラム未確認 |
| sales_group_id | STRING | sls_sum_id |
| target_week | DATE | frst_dy_of_wk |
| adjustment_index | NUMERIC | adjst_val |
| promo_flag | BOOL | prom_perd から変換（条件・型要確認） |
| markdown_flag | BOOL | mkdn_rtio から変換（条件・型要確認） |
| plan_qty | NUMERIC | sls_qty |

キーは最初の6項目（断面、事業、年、シーズン、販売集約、販売週）。実データで一意性を検証する。限定・売変の原値を保持する必要があれば prom_perd、mkdn_rtio を追加する。CPP連携対象・販売期間の抽出は別途確定し、後続分析との契約を合わせる。

## 4. クエリ実装

### 4.1 初回のみ：保存先作成

```sql
CREATE TABLE IF NOT EXISTS `project.dataset.plan_snapshot` (
    snapshot_date DATE NOT NULL,
    business_id STRING NOT NULL,
    season_year INT64 NOT NULL,
    season_id STRING NOT NULL,
    sales_group_id STRING NOT NULL,
    target_week DATE NOT NULL,
    adjustment_index NUMERIC,
    promo_flag BOOL,
    markdown_flag BOOL,
    plan_qty NUMERIC
)
PARTITION BY snapshot_date
CLUSTER BY business_id, sales_group_id;
```

既存テーブルがある場合はスキーマを確認する。IF NOT EXISTS は既存スキーマを修正しない。

### 4.2 断面蓄積スクリプト

保存先作成後、未保存の断面を対象に実行する。TVFはDATE型引数を受け取る仮定。列名は仮の論理名で、実環境では第3章に従って置換する。保存先との対応を明確にするため列を明示する。

```sql
DECLARE start_date DATE DEFAULT DATE '2027-01-04';
DECLARE end_date DATE DEFAULT DATE '2027-03-29';

-- 月曜断面を古い順に取得
FOR s IN (
    SELECT d
    FROM UNNEST(
        GENERATE_DATE_ARRAY(start_date, end_date, INTERVAL 7 DAY)
    ) AS d
    ORDER BY d
) DO

    -- TVFから取得し、断面日を付与して直接保存
    INSERT INTO `project.dataset.plan_snapshot` (
        snapshot_date,
        business_id,
        season_year,
        season_id,
        sales_group_id,
        target_week,
        adjustment_index,
        promo_flag,
        markdown_flag,
        plan_qty
    )
    SELECT
        s.d AS snapshot_date,
        t.business_id,
        t.season_year,
        t.season_id,
        t.sales_group_id,
        t.target_week,
        t.adjustment_index,
        t.promo_flag,
        t.markdown_flag,
        t.plan_qty
    FROM `project.dataset.plan_history_tvf`(s.d) AS t;

END FOR;
```

## 5. 実環境への置換一覧

| 仮の記述 | 実環境での対応 |
|---|---|
| project.dataset.plan_snapshot | 新規保存先 |
| project.dataset.plan_history_tvf | `*_pln_hist_wk_sls_sum_cdi` の実名 |
| TVF引数 s.d | 実引数型・引数数を確認。STRINGならCAST等で変換 |
| t.business_id 等 | 第3章の対応表に従い実カラムに置換 |
| promo_flag、markdown_flag | 元の限定・売変条件を確認して変換 |
| start_date、end_date | 実分析期間（月曜） |
| TVF取得範囲 | 対象事業・年・シーズン、断面一致を確認 |

架空の販売計画行は生成しない。UNNESTは断面日一覧を作るためだけに使用する。

## 6. SQL文法と採用理由

| 文法 | 意味 | 採用理由 |
|---|---|---|
| CREATE TABLE IF NOT EXISTS | 未作成の場合のみテーブル作成 | 初回の保存先準備 |
| DECLARE / DEFAULT | 変数宣言・初期値 | 取得期間を一箇所で指定 |
| GENERATE_DATE_ARRAY | 日付配列生成 | 7日間隔の断面一覧 |
| UNNEST | 配列を行に展開 | FORで処理可能にする |
| FOR / DO / END FOR | 行ごとの反復 | 断面ごとにTVFを呼ぶ |
| ORDER BY | 並び順指定 | 古い断面から処理 |
| INSERT INTO / SELECT | 取得結果を追加 | 中間処理なしで直接保存 |
| AS | 別名指定 | 断面日・列名の明示 |
| PARTITION BY | 日付で物理分割 | 断面別検索の効率化 |
| CLUSTER BY | 指定列でデータを整理 | 事業・販売集約別検索の効率化 |

EXECUTE IMMEDIATE、stage、ASSERT、DELETE、TRANSACTIONは基本処理に含めない。

## 7. 実行後の確認

```sql
SELECT
    snapshot_date,
    COUNT(*) AS row_count
FROM `project.dataset.plan_snapshot`
GROUP BY snapshot_date
ORDER BY snapshot_date;
```

例示期間では13断面を期待する。取得漏れ・重複・元断面との一致は別途確認する。

注意：追記方式のため同じ断面を再実行すると重複する。未保存の断面のみを実行対象とし、途中失敗時も保存済み断面を確認してから再開する。自動重複防止・置換・品質検査は今回の最小構成には含めない。BigQueryでの実行は未検証。実TVFの引数・列・型・取得範囲を確認してから実行する。既存の活用率設計書は変更しない。
