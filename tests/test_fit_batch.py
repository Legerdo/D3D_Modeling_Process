"""단독 회전 합산의 범위·행 순서, 중립 통로 및 간섭 수를 고정한다."""
import sys
import unittest
from pathlib import Path
from collections import Counter
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.environment import use_library
from scripts.base import Problem
use_library()
from scripts.quality import fit_samples
from tools.review.fit_batch import schedule,inspect_group


def fixture():
    fits=[dict(id="rim",inside=["body","head"],shell=["crown"],bones=["head"],path_m=[0]),
          dict(id="collar",inside=["body","head"],shell=["shirt"],bones=["neck","head"],path_m=[1]),
          dict(id="bow",inside=["body"],shell=["strip"],bones=["neck"])]
    profile={"joints":{n:{"axes":[dict(id=k,vector=a,sample=[-3,0,3])
                                  for k,a in [("x",[1,0,0]),("y",[0,1,0])]]}for n in ["head","neck"]}}
    return fits,profile


class SingleAxis(unittest.TestCase):
    def test_split_contacts(self):
        from tools.review.integration import fitting_roles
        profile=dict(body_skin="body",face_skin="head")
        items,_=fixture()
        items[0]["inside"]=["body"]
        items[1]["bones"]=["neck_01"]
        plan=dict(quality=dict(fits=items))
        combined=dict(contacts=[dict(parts=["shirt","head"])])
        before=fitting_roles(plan,combined,profile)
        self.assertEqual(len(before),2)
        self.assertEqual([v["single_axis"]for v in before],[False,True])
        self.assertEqual([v["missing_combined"]for v in before],[["crown"],[]])
        items[0]["inside"].append("head")
        self.assertTrue(fitting_roles(plan,combined,profile)[0]["single_axis"])

    def test_replay(self):
        items,profile=fixture()
        result,groups=schedule(items,profile)
        self.assertEqual(len(groups),9)
        self.assertEqual(sum(map(len,result.values())),19)
        seen=Counter()
        passages=[]
        for state,group in groups.items():
            def tree(name):
                seen[(state,name)]+=1
                return SimpleNamespace(name=name,overlap=lambda b:[1,2] if
                                       name=="head" and b.name=="crown" and state and state[-1]>0 else [])
            def path(line,shell):
                passages.append((line,shell[0].name))
                return {"id":line}
            inspect_group(group,tree,path)
        self.assertEqual(set(seen.values()),{1})
        for item in items:
            rows=result[item["id"]]
            self.assertEqual(list(fit_samples(item,profile)),[r['pose']for r in rows])
            for r in rows:
                pairs={a+"/"+b for a in item["inside"]for b in item["shell"]}
                self.assertEqual(pairs,set(r["intersections"]))
        self.assertEqual(passages,[([0],"crown"),([1],"shirt")])
        self.assertEqual([r['intersections']['head/crown']for r in result['rim']],[0,0,2,0,2])

    def test_duplicate(self):
        items,profile=fixture()
        with self.assertRaises(Problem):schedule(items+[items[0]],profile)


class SelectedModels(unittest.TestCase):
    def test_scope(self):
        from tools.review.lineup import choose
        p,q,r=map(Path,("Name","Name_F6","Sample_Pilot"))
        group=[p,q,r]
        self.assertEqual(choose(group,None),(group,"Motion.html"))
        self.assertEqual(choose(group,[r.name,q.name]),([r,q],"Selected.html"))
        for names in ([],["Name_F6","Name_F6"],["../Name"],["missing"]):
            with self.assertRaises(Problem):choose(group,names)


if __name__=="__main__":
    unittest.main()
