# 処理フローとCTEの対応

[設計書2.2の元フロー](../usage-rate-design.md#22-修正後yrssn絞り込み追加) に、[01_create_usage_panel.sql](../sql/01_create_usage_panel.sql)（14 CTE）と[02_calculate_usage_rate.sql](../sql/02_calculate_usage_rate.sql)（3 CTE）の処理名を対応付けた図。**実装のデータ依存関係に従い、既存SQLは変更しない。**

```mermaid
flowchart TB
    subgraph S["共通マスタ"]
        M["sku_bridge<br/>販売集約・SKU対応"]
        G["item_master<br/>単品・年・シーズン属性"]
    end
    subgraph P["計画側"]
        A["販売集約別計画履歴TVF<br/>入力元"]
        A0["plan_snapshot<br/>断面蓄積済み"]
        subgraph T["26SS対象販売集約の特定"]
            P1["target_sls_sum<br/>属性JOIN・年シーズン絞り込み・DISTINCT"]
        end
        P2["plan_filtered<br/>対象計画の抽出"]
        subgraph W["週別意思入れ判定"]
            P3["plan_lag<br/>前週情報付与"]
            P4["plan_run_id<br/>連続区間の識別"]
            P5["plan_run_length<br/>連続週数算出"]
            P6["plan_weekly<br/>週別意思入れ判定"]
            P3 --> P4 --> P5 --> P6
        end
        P7["plan_agg<br/>販売集約・断面別集計"]
        A --> A0 --> P2
        P1 --> P2
        P2 --> P3
        P6 --> P7
    end
    subgraph O["発注側"]
        D["発注ヘッダー"]
        E["発注明細"]
        O1["order_lines<br/>SKU別発注明細"]
        O2["order_mapped<br/>SKUから販売集約へ変換"]
        subgraph Q["販売集約別の発注集計"]
            O3["order_sku_agg<br/>SKU別発注数量合算"]
            O4["order_agg<br/>販売集約・発注週別集計"]
            O3 --> O4
        end
        D --> O1
        E --> O1
        O1 --> O2 --> O3
    end
    M --> P1
    G --> P1
    M --> O2
    P7 --> K["usage_panel<br/>計画基準LEFT JOINと活用判定"]
    O4 --> K
    subgraph R["活用率指標の計算"]
        R0["usage_base<br/>必要カラム抽出"]
        R1["usage_agg<br/>分子・分母集計"]
        R2["usage_summary<br/>4種類の活用率"]
        R0 --> R1 --> R2
    end
    K --> R0
    classDef master fill:#fff3e0,stroke:#ef6c00,color:#78350f
    classDef plan fill:#e8f5e9,stroke:#43a047,color:#1b5e20
    classDef orders fill:#e3f2fd,stroke:#1976d2,color:#0d47a1
    classDef output fill:#f3e5f5,stroke:#8e24aa,color:#6a1b9a
    class M,G master
    class P1,P2,P3,P4,P5,P6,P7 plan
    class O1,O2,O3,O4 orders
    class K,R0,R1,R2 output
    style W fill:#f0fdf4,stroke:#388e3c,stroke-width:2px,color:#1b5e20
    style T fill:#f0fdf4,stroke:#388e3c,stroke-width:2px,color:#1b5e20
    style Q fill:#eff6ff,stroke:#1976d2,stroke-width:2px,color:#0d47a1
    style R fill:#faf5ff,stroke:#8e24aa,stroke-width:2px,color:#6a1b9a
```

## 設計書フローとの対応表

| 設計書2.2の工程 | 対応するCTE | 実装SQL |
|---|---|---|
| 販売集約に紐づくSKUを取得 | `sku_bridge` | 01 |
| SKU属性情報を付与 | `item_master` と `target_sls_sum` 内のJOIN | 01 |
| 26SSで絞り込み・対象販売集約一覧 | `target_sls_sum` | 01 |
| 対象の計画をINNER JOINし週別販売計画を抽出 | `plan_filtered` | 01 |
| 週別意思入れ判定 | `plan_lag` → `plan_run_id` → `plan_run_length` → `plan_weekly` | 01 |
| 事業・販売集約・断面別計画 | `plan_agg` | 01 |
| SKU別発注明細 | `order_lines` | 01 |
| SKUから販売集約へ変換 | `order_mapped` | 01 |
| 事業・販売集約・発注作成週別集計 | `order_sku_agg` → `order_agg` | 01 |
| 計画基準LEFT JOIN・活用率算出用データ | `usage_panel` | 01 |
| 全体・個数／数量、発注あり・個数／数量 | `usage_base` → `usage_agg` → `usage_summary` | 02 |

## 読み方・注意

- 図中の `plan_snapshot` は既存の断面蓄積テーブル、TVF・発注ヘッダー・明細も入力元であり、**17 CTEには含まれない**。
- `sku_bridge` と `item_master` は直接JOINして新しい独立CTEを作るのではなく、`target_sls_sum` 内でJOINして26SS対象の販売集約一覧を作る。
- `usage_panel` のJOINキーは `bu_cd`、`sls_sum_id`、計画断面日の月曜週 = 発注作成週。販売対象週と発注週を直接結ばない。
- 図は現在の実装を忠実に表すもので、**業務仕様の承認を意味しない**。特に発注有無の判定方法と数量ベース活用率の重みは設計書第1・6章と実装SQLの間に未解決差異がある。
- `usage_summary` は4指標の最終計算CTE名であり、出力テーブル名にも使用されている。中間CTEは本番SQLでは永続テーブルとして作成されない。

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

```mermaid
flowchart TD
 P[01 計画基準LEFT JOIN] --> F[is_adjusted と has_order を独立保持]
 F --> A[02 全対象集約]
 F --> B[02 発注あり集約]
 A --> C[個数・計画数量の分子分母]
 B --> D[個数・計画数量の分子分母]
 C --> E[Streamlit 再集計・可視化]
 D --> E
```
既存の上図は未改修SQLの実装記録として保持する。

### 2026-12-11 追加合意
数量指標は全体・発注ありとも既存の `plan_qty` を使用する。別の数量カラムは不要。01・02のSQLは修正済み、Streamlitは未修正。SQLのCTE別目的・入力・粒度、日本語コメント、インデントを維持する。段階別レビューを継続し、案件側01の属性付与後に02の集計粒度を拡張する。
