"""원단 재표본의 재단선·방향·색과 본·가동 여유 검증."""
from pathlib import Path
import sys
import unittest
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.environment import use_library
from scripts.base import Problem
use_library()
import numpy as np
from tools.geometry import cloth_grid as cg


def plain(h=11,w=10):
    x,y=np.meshgrid(np.arange(w),np.arange(h))
    a=np.zeros((x.size,9))
    a[:,:2]=np.column_stack([x.ravel(),y.ravel()])*.01
    a[:,3:7]=.3
    a[:,7]=1.
    f=[(i,i+1,i+w+1,i+w)for y in range(h-1)for j in range(w-1)for i in [y*w+j]]
    edges={tuple(sorted((q[k-1],q[k])))for q in f for k in range(4)}
    return a,f,np.array(sorted(edges))


class Panels(unittest.TestCase):
    def test_perimeter_and_orientations(self):
        for h,w in ((9,9),(10,9),(9,10),(10,10),(11,11)):
            a,f,edges=plain(h,w)
            targets=cg.grids(len(a),edges,minimum=1)
            self.assertEqual(targets,[(0,h,w)])
            for sign in (1,-1):
                ids,ff,_=cg.regrid(a,[row[::sign]for row in f],targets,(.15,.03,.03))
                self.assertLess(len(ids),.8*len(a))
                seen=Counter()
                for cell in ff:
                    v=a[ids[list(cell)],:2]
                    twice=v[:,0]@np.roll(v[:,1],-1)-v[:,1]@np.roll(v[:,0],-1)
                    self.assertGreater(twice*sign,1.e-8)
                    for j in range(len(cell)):
                        seen[tuple(sorted((ids[cell[j-1]],ids[cell[j]])))]+=1
                rim=cg.perimeter(0,h,w)
                self.assertEqual({k for k,v in seen.items() if v==1},
                                 {tuple(sorted((rim[j-1],rim[j])))for j in range(len(rim))})
                self.assertLessEqual(max(seen.values()),2)

    def test_check_stripe_and_skin_break(self):
        a,_,_=plain(11,10)
        p=a.reshape(11,10,-1)
        p[:,3,3]=.8
        p[3,:,7:9]=[0.,1.]
        x=cg.kept(cg.axis_bounds(p,False),[.2,.04,.03])
        y=cg.kept(cg.axis_bounds(p,True),[.2,.04,.03])
        self.assertIn(3,x)
        self.assertIn(3,y)

    def test_restore_twisted_center(self):
        a,_,_=plain(9,9)
        faces=[(20,22,40,38)]
        self.assertEqual(cg.center_fans(a,faces,.2,9),faces)
        a[30,2]=.001
        repaired=cg.center_fans(a,faces,.2,9)
        self.assertEqual(len(repaired),4)
        self.assertTrue(all(30 in q for q in repaired))

    def test_rim_and_bad_input(self):
        a,f,edges=plain()
        self.assertFalse(cg.grids(len(a),np.vstack((edges,[0,9])),minimum=1))
        with self.assertRaises(Problem):cg.regrid(a,f[:-1],[(0,11,10)],(.14,.03,.02))
        with self.assertRaises(Problem):cg.regrid(a,f,[(0,11,10)]*2,(.14,.03,.02))
        with self.assertRaises(Problem):list(cg.weave(0,11,10,[0,3,10],[0,1,9]))


if __name__=="__main__":
    unittest.main()
