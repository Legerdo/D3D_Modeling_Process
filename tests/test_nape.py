"""절단 고리는 일치해도 그 위가 홀쭉한 회귀를 재현한다."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.environment import use_library
use_library()
import numpy as np
from tools.geometry.nape import grid, relief, summarize, displace


class Neck(unittest.TestCase):
    def setUp(self):
        t = np.arange(42)*np.pi/21
        seam = np.array([38*np.sin(t),39*np.cos(t),1274+20*np.cos(t)]).T
        self.h, self.x = grid(seam,1390.)
        self.old = 39.+.53*(self.h[:,None]-1294.)-self.x[None,:]**2/72
        self.spec = dict(height_mm=self.h.tolist(),traces_mm=self.x.tolist(),skin_mm=self.old.tolist())
        self.lost = self.old-15.*np.exp(-((self.h[:,None]-1355.)/32.)**2)
        self.lost[:5] = self.old[:5]

    def test_join_does_not_prove_nape(self):
        self.assertEqual(float(np.abs(self.lost[4]-self.old[4]).max()),0.)
        self.assertTrue(summarize(self.spec,self.lost)['review'])
        shift = relief(self.spec,self.lost)
        self.assertGreater(shift.max(),12.)
        self.assertFalse(summarize(self.spec,self.lost+shift[:,None])['review'])

    def test_seam_front_and_mount_locked(self):
        shift = relief(self.spec,self.lost)
        pts=np.array([[.016,-.025,1.348],[-.024,.037,1.334],[0.,.039,1.294],
                      [.07,.065,1.485],[.021,.056,1.357],[-.021,.056,1.357]])
        d=displace(pts,self.spec,shift,[1])
        np.testing.assert_array_equal(d[:4],0.)
        self.assertEqual(d[4],d[5])
        self.assertGreater(d[4],.010)

    def test_matching_source_does_not_expand(self):
        for p in [self.old, self.old+3.]:
            np.testing.assert_array_equal(relief(self.spec,p),0.)

    def test_missing_and_misregistered_input(self):
        for current in [self.old*np.nan,self.old[:45],self.old-41.]:
            with self.assertRaises(ValueError):
                relief(self.spec,current)

    def test_noncentral_probe(self):
        altered = self.old.copy()
        altered[11:19,3] -= 8.
        self.assertTrue(summarize(self.spec,altered)['review'])
        self.assertAlmostEqual(summarize(self.spec,altered)['x_mm'],self.x[3],places=3)
        np.testing.assert_array_equal(relief(self.spec,altered),0.)

    def test_root_vs_penetration(self):
        from tools.review.hairline import difference, checkpoints
        self.assertEqual(len(checkpoints()),34)
        self.assertTrue(difference([-.45,1.],[-6.17,1.])["review"])
        self.assertFalse(difference([-.45,1.],[-.59,.95])["review"])
        self.assertTrue(difference([-3.,4.],[-3.,-1.2])["review"])

    def test_weights_are_local(self):
        import subprocess
        from scripts.environment import blender
        body = """
import numpy as np
import sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
sys.dont_write_bytecode=True
from tools.geometry.nape_mount import transfer
initial = np.r_[1.,np.zeros(5)]
adjacent = np.array([.3,.5,.1,.05,.03,.02])
np.testing.assert_array_equal(transfer(initial,adjacent,0.),initial)
a=transfer(initial,adjacent,.89)
assert (a>0).sum()<=4 and abs(a.sum()-1.)<1.e-8
"""
        test=subprocess.run([str(blender()),'-b','--factory-startup','--disable-autoexec','--python-exit-code','1',
                             '--python-expr',body],capture_output=True,cwd=Path(__file__).resolve().parents[1],timeout=90)
        self.assertEqual(test.returncode,0,(test.stdout+test.stderr).decode("utf8","replace")[-512:])

    def test_section_targets_are_not_positional(self):
        from tools.review.nape import section_roles
        rows=[dict(id=k,part="Skin",center_m=[0.,0.,h],step_mm=3.)
              for k,h in (("Jaw",1.321),("Waist",.904),("Nape",1.271),("Top",1.469))]
        out=section_roles(rows,"Skin","Face",1.267,1.274)
        self.assertEqual([r["part"] for r in out],["Face","Skin","Skin","Face"])
        self.assertEqual(out[3]["center_m"][2],1.469)
        self.assertAlmostEqual(out[2]["center_m"][2],1.256)
        self.assertEqual(rows[2]["center_m"][2],1.271)
        with self.assertRaises(ValueError):
            section_roles([dict(rows[3],center_m=[0.,0.,1.24])],"Skin","Face",1.267,1.274)

    def test_rear_is_farthest_visible_skin(self):
        from tools.review.nape import sample
        xy=np.array([[0.,1.,-13.],[2.,1.,-17.],[0.,3.,-23.]])
        inner=xy+[0.,0.,7.]
        layers=np.array([xy,inner,xy[[0,0,1]]])
        np.testing.assert_allclose(sample(layers,[1.,1.5,2.],.5), [14.,16.5,19.])
        self.assertTrue(np.isneginf(sample(layers,[1.],5.)).all())

    def test_both_states_and_six_directions(self):
        from tools.review.nape import VIEWS
        self.assertEqual({p for _,_,wear,p in VIEWS if wear=='base' and isinstance(p,int)}, {17,49,81,113,145,177})
        self.assertTrue({(n,180) for n in ('base','worn')} <= {(v,a) for _,a,v,p in VIEWS})
        self.assertTrue({('base',135),('base',-135)} <= {(v,a) for _,a,v,p in VIEWS})

if __name__=="__main__":unittest.main()
