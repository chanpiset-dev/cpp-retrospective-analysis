"""モック分析の一括実行。`mock/` 配下で `python src/run_all.py` を実行する。

1. ダミーデータ生成 → 2. ②-i → 3. ②-ii → 4. ②-iii
レポートは reports/ に出力する。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gen_dummy_data  # noqa: E402
import task_i_intent  # noqa: E402
import task_ii_wave_error  # noqa: E402
import task_iii_cross  # noqa: E402
from common import REPORT_DIR  # noqa: E402


def main():
    REPORT_DIR.mkdir(exist_ok=True)
    gen_dummy_data.main()
    ri = task_i_intent.run()
    task_i_intent.write_report(ri, REPORT_DIR / "01_intent_mock.md")
    rii = task_ii_wave_error.run()
    task_ii_wave_error.write_report(rii, REPORT_DIR / "02_wave_error_mock.md")
    res = task_iii_cross.build(ri, rii)
    task_iii_cross.figs(res, rii)
    task_iii_cross.write_report(ri, rii, res, REPORT_DIR / "03_cross_impact_mock.md")
    print("done:", sorted(p.name for p in REPORT_DIR.glob("*.md")))


if __name__ == "__main__":
    main()
