"""곡면의 발등부터 발바닥까지 이어지는 단면, 굽이 있을 때의 단위 및 옆면 여유."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.environment import use_library
use_library()
import numpy as np
from tools.geometry.knit_sole import panel, rays, reverse_panel, section


class Knit(unittest.TestCase):
    def setUp(self):
        n=42
        t=np.arange(n)*np.pi*2./n
        disk = np.c_[25.*np.sin(t)+63., -58.*np.cos(t)-16.]
        self.p=np.array([np.c_[disk,np.full(n,z)] for z in (50.,105.,186.)])
        self.cuff=self.p[-1]+np.c_[4.*np.sin(t),-4.*np.cos(t),np.zeros(n)]
        self.edges=np.c_[np.arange(2*n),np.arange(2*n)+n]
        self.floor=[[-.1,.042],[.07,.042]]

    def test_inset_body_and_visible_edge(self):
        q,sign=panel(self.cuff,self.p.reshape(-1,3),self.edges,self.floor,3.2)
        self.assertEqual(sign,1)
        self.assertEqual(q.shape[1:],(42,3))
        self.assertLess(q[:,:,2].min(),47.)
        self.assertGreater(np.min(q[8,:,0]),30.)
        self.assertGreater(q[8,:,0].max(),88.)
        self.assertTrue(np.isfinite(q).all())
        self.assertTrue(np.all(np.diff(q[:,:,2],axis=0)<0))
        b=reverse_panel(self.cuff,self.cuff[::-1],q,sign,.45)
        self.assertLess(b[-1,:,2].mean(),q[-1,:,2].mean()-.4)
        self.assertEqual(rays(self.cuff[::-1])[1],-1)

    def test_heel_profile_meters(self):
        p=self.p.copy()
        p[0,:,2]+=np.interp(p[0,:,1],[-100.,70.],[0.,24.])
        q,_=panel(self.cuff,p.reshape(-1,3),self.edges,[[-.1,.05],[.07,.074]],3.)
        self.assertGreater(np.ptp(q[-8,:,2]),13.)

    def test_heights_and_direction(self):
        with self.assertRaises(ValueError):
            panel(self.cuff,self.p.reshape(-1,3),self.edges,self.floor[::-1],1.)
        with self.assertRaises(ValueError):
            panel(self.cuff,self.p.reshape(-1,3),self.edges,self.floor,.01)
        with self.assertRaises(ValueError):
            section(self.p.reshape(-1,3),self.edges,10.,np.eye(2),2.)


if __name__=='__main__':unittest.main()
