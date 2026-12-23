# Task 2 — 異常波形分析

タスク②「異常波形ケースの特定・影響範囲分析」の設計と、検討用のダミー波形パターンを管理する。

| 内容 | リンク |
|---|---|
| 分析設計書・想定パターン図・指標案 | [docs/design/01_anomaly_wave_design.md](docs/design/01_anomaly_wave_design.md) |
| ダミー図の生成コード | [scripts/generate_dummy_wave_patterns.py](scripts/generate_dummy_wave_patterns.py) |
| モック分析（ダミーデータで②-i〜②-iiiを一通り実行） | [mock/README.md](mock/README.md) |

想定パターン図・指標図は説明用のダミーであり、実データの結果や確定済みの異常判定ではない。再生成はリポジトリルートで次を実行する。

```bash
python analyses/cpp/cpp-26ss-retrospective/02-anomaly-wave-analysis/scripts/generate_dummy_wave_patterns.py
```
