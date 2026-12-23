import unittest
import pandas as pd
from cpp_report import dummy_data as dd


def sample(qty,idx):
    return pd.DataFrame(dict(bu_cd="01",bu_name="UQJP",yrssn="26Sp",sls_sum_id="A",
        snapshot_week=pd.Timestamp("2025-08-25"),sales_week=pd.date_range("2025-11-03",periods=len(idx),freq="7D"),
        sls_qty=qty,adjst_val=idx,prom_perd=0,mkdn_rtio=0))


def data(w):
    a,b=dd.supplement(dd.derive(w))
    return a[a.bu_cd=="01"],b[b.bu_cd=="01"]


class SupplementTest(unittest.TestCase):
    def test_promo_flag_independent_of_priority(self):
        w=sample([1,1,1,1,1,0,2],[1,1.1,2,2,2,4,.9])
        w.loc[:5,"prom_perd"]=1
        ctx,_=data(w)
        g=ctx[ctx.view_id==1].set_index("flag")
        self.assertEqual(g.loc[1,["n","current_n","outside_n","hits"]].tolist(),[5,0,4,1])
        self.assertEqual(g.at[0,"hits"],1)
        self.assertEqual(g.at[0,"down_n"],1)
        self.assertEqual(ctx.query("view_id==2 and flag==1").n.sum(),6)

    def test_full_and_restricted(self):
        w=sample([1]*6,[1]*6)
        _,r=data(w)
        self.assertEqual(r.query("view_id==1").one_n.sum(),1)
        self.assertEqual(r.query("view_id==2").pos.tolist(),[0])
        _,r=data(sample([1]*6,[1.5]*6))
        self.assertEqual(r.query("view_id==2").full_n.sum(),1)
        self.assertEqual(r.query("view_id==3").longest.sum(),6)

    def test_ties_and_gap(self):
        w=sample([1]*8,[.9,.9,.9,1,1,2,2,2])
        _,r=data(w)
        self.assertEqual(r.query("view_id==2").band.tolist(),["[0.7,0.9]"])
        _,r=data(sample([1]*7,[2]*7).drop(index=3))
        self.assertEqual(r.query("view_id==3").n.sum(),2)
        self.assertEqual(r.query("view_id==3").items_n.sum(),1)
        self.assertEqual(r.query("view_id==1").full_n.sum(),0)

    def test_phase_boundaries_and_gaps(self):
        parts=[]
        for i,v in enumerate([70,94,95,105,106,130,0]):
            parts.append(sample([100,v],[.9,1.1]).assign(sls_sum_id=str(i)))
        parts.append(sample([0,100],[1,.9]).assign(sls_sum_id="Z"))
        parts.append(sample([100,1,110],[1,1,1]).drop(index=1).assign(sls_sum_id="G"))
        c,_=data(pd.concat(parts,ignore_index=True))
        self.assertEqual(c.query("view_id==3").groupby("pos").n.sum().tolist(),[1,1,2,1,1,1,1,10])
