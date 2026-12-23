"""실제 모서리, 교차 영향, 비교 조건과 설정의 회귀 시험."""
import sys
import unittest
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.environment import use_library
use_library()
import numpy as np
from scripts.deform.contract import defaults, pairs, scenarios, validate
from scripts.deform.metrics import Area, neighborhood, assess_pair
from scripts.deform.report import contrast, index
from scripts.deform.run import summarize
from scripts.base import digest
from scripts.bases.laterality import clean_weights


def profile():
    joints, bands = {}, {}
    for name in ("calf_l","calf_r"):
        joints[name] = dict(axes=[dict(id=name+"Axis",vector=[1,0,0],sample=[0,30,60])],
                            mode="skin", bands=[name])
        bands[name] = dict(sections=[dict(mesh="Body", indices=[[0,1,2],[3,4,5]])])
    return dict(joints=joints,bands=bands)


class Cases(unittest.TestCase):
    def setUp(self):
        self.xyz = np.array([[0.,0.,0.],[1.,0.,0.],[1.,1.,0.],[0.,1.,0.]])
        self.e = np.array([[0,1],[1,2],[2,3],[3,0]])
        self.t = np.array([[0,1,2],[2,3,0]])
        self.zone = Area("Body",np.arange(4),self.e,self.t,self.xyz)
        self.rules = defaults()

    def test_same_quad_after_rotation(self):
        v = self.xyz @ np.array([[0,-1,0],[1,0,0],[0,0,1]]) + 3.
        a = self.zone.measure(v, self.rules)
        self.assertEqual(a["length"], [1]*4)
        self.assertEqual(a["area"], [1]*4)
        self.assertEqual(a["edges"], 4)
        self.assertFalse(a["collapsed"])
        ids, e, t = neighborhood(self.e, self.t, [0])
        self.assertEqual(len(ids), 4)
        self.assertEqual(len(e), 2)
        self.assertEqual(len(t), 2)

    def test_outlier_kept_when_filtering_short_edges(self):
        p = self.xyz.copy()
        p[1,0] = .0002
        q = Area("Tiny",np.arange(4),self.e,self.t,p).measure(self.xyz,self.rules)
        self.assertGreater(q["length"][3], 4000)
        self.assertEqual(q["stretch"],0)
        self.assertGreater(q["area_alerts"],0)

    def test_collapse_and_nan(self):
        v=self.xyz.copy()
        v[1]=v[0]
        self.assertTrue(self.zone.measure(v,self.rules)["collapsed"])
        with self.assertRaises(ValueError):
            Area("Bad",np.arange(4),self.e,self.t,v)
        v[0,0]=float("nan")
        with self.assertRaises(ValueError):
            self.zone.measure(v,self.rules)

    def test_pairs_with_coupled_exception(self):
        p=profile()
        self.assertEqual(pairs(self.rules,p),[("calf_l","calf_r")])
        self.rules["coupled"]=[dict(bones=["calf_r","calf_l"],reason="의도된 연결축")]
        self.assertFalse(pairs(self.rules,p))
        self.rules["pairs"]=deepcopy(self.rules["coupled"])
        with self.assertRaises(ValueError):
            validate(self.rules,p)

    def test_weight_on_pivot_and_motion_without_direct_weight(self):
        for w,mm,ok in [(0,0,True),(.001,0,False),(0,.3,False)]:
            r=assess_pair(self.xyz+np.array([mm/1000,0,0]),self.xyz,np.arange(4),w,self.rules)
            self.assertEqual(r["passed"],ok)

    def test_invalid_settings(self):
        for key,value in [("min_change_mm",-1.),("area_ratio",[.2,.3]),("length_ratio",[0,2]),
                          ("side_tolerance_mm",float("inf")),("layers",[dict(mesh="Body",bones=["X"])])]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(dict(self.rules,**{key:value}),profile())

    def test_motion_coverage_and_incompatible_axes(self):
        p=profile()
        self.rules["layers"]=[dict(mesh="Sleeve",bones=["calf_l"])]
        p["clips"]=[dict(id="wave",samples=5)]
        rows=list(scenarios(validate(self.rules,p),p))
        self.assertEqual(len(rows),11)
        self.assertEqual(rows[0]["regions"],["band/calf_l","layer/Sleeve"])
        self.assertEqual(rows[0]["fixed"],["calf_r"])
        self.assertEqual(len(rows[-1]["regions"]),3)
        value=self.zone.measure(self.xyz,self.rules)
        a=dict(samples=[dict(trial=rows[0],values={"band/calf_l":{"Body":value}})])
        b=deepcopy(a)
        self.assertEqual(contrast(index(a),index(b))["matched"],1)
        b["samples"][0]["trial"]["vector"]=[0,1,0]
        self.assertEqual(contrast(index(a),index(b))["matched"],0)

    def test_missing_frames_or_hidden_isolation_result(self):
        p = profile()
        schedule = list(scenarios(self.rules,p))
        rows = []
        pics = {}
        for s in schedule:
            name = s["regions"][0]
            side = s["fixed"][0]
            stop = assess_pair(self.xyz,self.xyz,np.arange(4),0.,self.rules)
            pics[name] = dict(index=len(rows), mesh="Body")
            rows.append(dict(trial=s, values={name:{"Body":self.zone.measure(self.xyz,self.rules)}},
                             opposite={side:{side:[dict(stop,mesh="Body")]}}))
        r = dict(mode="native",rules=digest(self.rules),samples=rows,pictures=pics,split_mm=0.,mapping_mm=0.)
        self.assertTrue(summarize(r,"native",self.rules,p,schedule)["passed"])
        self.assertFalse(summarize(dict(r,split_mm=.2),"native",self.rules,p,schedule)["passed"])
        with self.assertRaises(ValueError):
            summarize(dict(r,samples=rows[:-1]),"native",self.rules,p,schedule)
        rows[-1]["opposite"]["calf_l"]["calf_l"][0]["mm"] = .9
        with self.assertRaises(ValueError):
            summarize(r,"native",self.rules,p,schedule)


class TransferWeights(unittest.TestCase):
    def candidate(self):
        names={"calf_l": "thigh_l", "calf_r":"thigh_r","thigh_l":"root","thigh_r":"root"}
        xyz=np.array([[1.,0,0],[1.,1,0],[1.,1,1],[1.,0,1]])
        bones={n:(parent, np.array([1. if n.endswith("_l") else -1.,0,0])) for n,parent in names.items()}
        return SimpleNamespace(xyz=xyz,bones=bones,faces=np.array([[0,1,2,3]]),
                               weights=[[("calf_l",.6),("thigh_l",.395),("calf_r",.005)]]+
                                        [[("calf_l",1.)] for _ in range(3)])

    def test_local_support(self):
        d=self.candidate()
        self.assertEqual(len(clean_weights(d)),1)
        self.assertNotIn("calf_r",dict(d.weights[0]))
        self.assertAlmostEqual(sum(dict(d.weights[0]).values()),1.)
        self.assertFalse(clean_weights(d))

    def test_protect_root_and_ambiguous_support(self):
        for key in ("midline","unrelated","large","isolated"):
            d=self.candidate()
            if key=="midline":d.xyz[0,0]=0
            if key=="unrelated":d.weights[0]=[("thigh_l",.995),("thigh_r",.005)]
            if key=="large":d.weights[0]=[("calf_l",.9),("calf_r",.1)]
            if key=="isolated":d.weights[1]=[("root",1.)]
            before=deepcopy(d.weights)
            self.assertFalse(clean_weights(d),key)
            self.assertEqual(before,d.weights)


if __name__=="__main__":
    unittest.main()
