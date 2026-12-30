"""수치의 범위와 검출력을 시험한다. 실제 3D 조립은 gaze_smoke.py가 담당한다."""

from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import environment
environment.use_library()
import numpy as np

from scripts.base import ROOT, Problem, read
from scripts.candidates import registry
from scripts.form import provenance
from scripts.gaze import contract, states
from scripts.appearance.motion import state
from tools.geometry import eyes


def config():
    g = contract.defaults()
    for side, sign in [("L",1),("R",-1)]:
        g["eyes"][side]["iris_xz_m"] = [sign*.028,1.4]
        g["lids"]["BodyBase"][side]["blink"] = ["Q"+side,"H"+side,"T"+side,"B"+side]
    return g


def model(g):
    nodes = [dict(name="head",children=[1,2])]
    parts = {}
    for i,k in enumerate(contract.SIDES, 1):
        item = g["eyes"][k]
        nodes.append(dict(name=item["bone"],translation=[.03 if i==1 else -.03,1.4,0.]))
        part = SimpleNamespace(skin=(np.array([[1,0]]), np.array([[1.,0.]]), ["head",item["bone"]]),targets={})
        parts[item["part"]] = [part]
    keys = list(contract.drive(g)[2]["BodyBase"])
    parts["BodyBase"] = [SimpleNamespace(targets=dict.fromkeys(keys),weights=[0.]*len(keys),node=3)]
    nodes.append(dict(name="BodyBase"))
    return SimpleNamespace(parts=parts,nodes=nodes,root=dict(nodes=[0,3]),matrices={i:np.eye(4) for i in range(4)})


class Geometry(unittest.TestCase):
    def test_chord_and_fit(self):
        self.assertAlmostEqual(eyes.radius_from_chord(.040,.003), .06816666666666667)
        for h in (0,-.01,.03):
            with self.assertRaises(ValueError):
                eyes.radius_from_chord(.040,h)
        rim = [[.01,.0],[.025,.01],[.038,0],[.025,-.01]]
        pairs = eyes.fit([[.026,0.,0.],[.005,0,0],[-.03,0.,0.]], [.022,.009,.032],
                         rim,[.026,.0],margin=.0005)
        self.assertEqual(len(pairs),1)
        self.assertAlmostEqual(pairs[0]["radius_m"],.0215)

    def test_continuous_color_and_cover(self):
        for drop in (0.,.0005):
            g = eyes.globe([.03,-.04,1.2], .022, [.033,1.2], [.008,.009],
                           segments=24, rings=6, drop_m=drop)
            p,f = g["points"],g["triangles"]
            r = np.linalg.norm(p-[.03,-.04,1.2],axis=1)
            self.assertAlmostEqual(r.max(),.022)
            self.assertAlmostEqual(r.min(),.022-drop)
            self.assertAlmostEqual(r[g["iris_center"]],.022-drop)
            e = np.concatenate([f[:,[i,(i+1)%3]] for i in range(3)])
            self.assertTrue(np.array_equal(np.unique(e,axis=0),np.unique(e[:,::-1],axis=0)))
            self.assertEqual(len(p)-len(e)//2+len(f),2)
        with self.assertRaises(ValueError):
            eyes.globe([0,0,0],.01,[0,0],[.012,.006])

    def test_recess_keeps_outer_vertices(self):
        p = np.array([[0.,-.03,0.],[.01,-.03,0.],[.02,-.03,0.],[.04,-.03,0.],[0,.03,0.]])
        q = eyes.recess(p,[0,1,2,3],[0.,0.,0.],.022,[0,0],[.03,.027],clearance_m=.001)
        self.assertEqual(q.shape,p.shape)
        np.testing.assert_equal(p[3:],q[3:])
        self.assertLess(p[0,1],0)
        self.assertGreater(q[0,1],0)
        self.assertTrue((np.linalg.norm(q,axis=1) >= .023-1.e-9).all())

    def test_triangle_can_cut_a_sphere_even_if_its_vertices_clear(self):
        points=np.array([[-.01,-.019,-.01],[.01,-.019,-.01],[0.,-.019,.01],[0.,.045,0.]])
        self.assertGreater(np.min(np.linalg.norm(points,axis=1)), .020)
        args=(points, [[0,1,2]], [0,1,2], [0,0,0], .020)
        r=eyes.clear_faces(*args,clearance_m=.00025,max_expand_m=.002)
        np.testing.assert_equal(r[3],points[3])
        self.assertGreaterEqual(-r[:3,1].max(),.02025)
        with self.assertRaisesRegex(ValueError,"고정"):
            eyes.clear_faces(points,args[1],[0,1],[0,0,0],.02,clearance_m=.00025,max_expand_m=.002)
        with self.assertRaisesRegex(ValueError,"한도"):
            eyes.clear_faces(*args,clearance_m=.00025,max_expand_m=.00001)

    def test_lid_ends_are_supported(self):
        angles=np.arange(48)*np.pi/24
        a=np.stack([np.cos(angles),np.sin(angles)],1)
        outer=np.column_stack([a[:,0]*.03,np.full(48,-.028),a[:,1]*.027])
        base=a*[.014,.008]
        for weight in (0.,.5,1.):
            p,q=eyes.lid_surface([0.,0.,0.],.022,outer,base,base*[1.,0.],weight,
                                 clearance_m=.0003,thickness_m=.002)
            self.assertGreater(np.linalg.norm(p,axis=2).min(),.022)
            np.testing.assert_allclose(p[-1],outer)
            self.assertGreater(np.linalg.norm(p[0,1]-p[0,-1]),0.)
            self.assertGreater(len(q),0)


class Controls(unittest.TestCase):
    def test_contract_and_opt_out(self):
        v = config()
        contract.validate(v,contract.required(v))
        for mutate in (lambda g:g["eyes"]["L"].update(bone=g["head"]),
                       lambda g:g["lids"]["BodyBase"].pop("R"),
                       lambda g:g["limits_deg"].update(left=-12),
                       lambda g:g["eyes"]["R"].update(iris_xz_m=[1,1])):
            broken=deepcopy(v)
            mutate(broken)
            with self.assertRaises(Problem):
                contract.validate(broken)
        contract.validate(dict(version=1,mode="fixed",reason="기계 마스크의 고정 표시"))
        with self.assertRaises(Problem):
            contract.validate(dict(version=1,mode="fixed",reason=""))
        contract.registration({}, {})
        with self.assertRaises(Problem):
            contract.registration({},dict(gaze=v))
        with self.assertRaises(Problem):
            contract.registration(dict(gaze=1,kind="character",rig=True),{})

    def test_drive(self):
        g=config()
        g["limits_deg"].update(left=10,down=6)
        x,y,effects=contract.drive(g,-100,90,.125)
        self.assertEqual((x,y),(-10,8))
        values=effects["BodyBase"]
        self.assertEqual((values["QL"],values["HL"],values["Lift_L"]),(.5,0.,.5))
        self.assertEqual(contract.drive(g,1,-10,1)[2]["BodyBase"]["Lower_R"],0.)
        self.assertEqual(contract.drive(g,1,-10,.5)[2]["BodyBase"]["HL"],1.)
        with self.assertRaises(Problem):
            contract.drive(g,float("nan"),0.,0.)
        rows=list(contract.sweep(g))
        self.assertEqual(len(rows),98)
        self.assertEqual(rows[-1],(0.,0.,0.))
        self.assertEqual(len([v for v in rows if v[2]==1.]),9)
        self.assertIn((-10,-6,1.),rows)
        self.assertIn((0,8,.125),rows)

    def test_nonrigid_scale_or_stationary_lens_fails(self):
        g=config()
        m=model(g)
        states.inspect(m,g)
        m.parts["Globe_L"][0].skin[1][0]=[.66,.34]
        with self.assertRaisesRegex(Problem,"하나의 시선 본"):
            states.inspect(m,g)
        m=model(g)
        m.matrices[0][2,2]=.8
        with self.assertRaisesRegex(Problem,"비균일"):
            states.inspect(m,g)
        m=model(g)
        m.parts["BodyBase"][0].targets.pop("HL")
        with self.assertRaises(Problem):
            states.inspect(m,g)

    def test_correct_roll_and_return(self):
        g=config()
        m=model(g)
        for k in (1,2):
            m.nodes[k]["rotation"]=[0.,0.,np.sqrt(.5),np.sqrt(.5)]
        pose = states.controls(m,g,14.,8.,.5)
        rest=state(m,states.controls(m,g,0.,0.,0.))[0]
        after=state(m,pose)[0]
        for k in (1,2):
            ray=(after[k]@np.linalg.inv(rest[k]))[:3,2]
            self.assertGreater(ray[0],0.)
            self.assertGreater(ray[1],0.)
            np.testing.assert_allclose(after[k][:3,3],rest[k][:3,3])

    def test_active_candidate_does_not_inherit_previous_approval(self):
        table=read(ROOT,"scripts/compatibility/candidates_1_5.json")
        self.assertTrue(registry.compatible(table["form_1_7"],registry.tools(),2))
        self.assertFalse(registry.compatible(table["form_1_7"],registry.tools(),"gaze"))
        changes=read(ROOT,"scripts/compatibility/source_1_7.json")
        current=dict(job_files={"source/head.py":"a"},tools={k:v["current"] for k,v in changes.items()})
        prior=dict(job_files=current["job_files"],tools={k:v["previous"] for k,v in changes.items()})
        plan={"form":{"version":2}}
        self.assertTrue(provenance.same_source(plan,prior,current))
        self.assertFalse(provenance.same_source(dict(plan,gaze=config()),prior,current))
        current["tools"]["scripts/workflow.py"]="0"*64
        self.assertFalse(provenance.same_source(plan,prior,current))


if __name__=="__main__":
    unittest.main()
