from pathlib import Path
from data_logic import generate,summarize
if __name__=="__main__":
    out=Path(__file__).parent/"data"
    out.mkdir(exist_ok=True)
    p=generate()
    p.to_csv(out/"usage_panel_dummy.csv",index=False)
    summarize(p).to_csv(out/"usage_summary_dummy.csv",index=False)
