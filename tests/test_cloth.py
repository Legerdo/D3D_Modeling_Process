"""선택 솔버를 설치하지 않은 복사본에서도 실행하는 자료·재생·설치 무결성 검사."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.environment import use_library
use_library()
import numpy as np
from scripts.base import ROOT, sha, write
from scripts.cloth import data, runtime, commands
from scripts.cloth.bake import compress


class Cloth(unittest.TestCase):
    def setUp(self):
        (ROOT/"runtime/transient").mkdir(parents=True,exist_ok=True)
        tmp = TemporaryDirectory(dir=ROOT/"runtime/transient")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder/"sample.npz"
        data.example(self.path, 6)
        self.packet = data.read_input(self.path)

    def test_axis_winding_and_time(self):
        pts = self.packet["guide"]
        np.testing.assert_allclose(data.z_up(data.y_up(pts)), pts, atol=1.e-7)
        np.testing.assert_allclose(data.y_up(np.eye(3)), [[1,0,0],[0,0,-1],[0,1,0]])
        self.assertAlmostEqual(np.linalg.det(data.y_up(np.eye(3))), 1.)
        with self.assertRaises(ValueError):
            data.check(dict(self.packet, collider=self.packet["collider"][:-1]))
        with self.assertRaises(ValueError):
            data.check(dict(self.packet, fps=np.array(0)))

    def test_no_unbound_or_unusable_inputs(self):
        for value in (True,False):
            with self.assertRaises(ValueError):
                data.check(dict(self.packet, pinned=np.full_like(self.packet["pinned"],value)))
        for value in (-1, 0, 100000):
            faces=self.packet["triangles"].copy()
            faces[0,1]=value
            with self.assertRaises(ValueError):
                data.check(dict(self.packet, triangles=faces))
        pts=self.packet["guide"].copy()
        pts[1,1]=np.nan
        with self.assertRaises(ValueError):
            data.check(dict(self.packet,guide=pts))
        with self.assertRaises(ValueError):
            data.options(material={"density":0.})
        with self.assertRaises(ValueError):
            data.options(substeps=0)
        with self.assertRaises(ValueError):
            data.options(contact_mm=6.)
        with self.assertRaises(ValueError):
            data.options(material={"custom":3.})

    def test_exact_short_clip_or_low_rank(self):
        delta = np.random.default_rng(21).normal(size=(25,50,3))*.002
        delta[0]=0.
        for d in (delta, np.cos(np.linspace(0,4,50))[:,None,None]*delta[1]):
            keys, residual=compress(d,.001,32)
            self.assertLessEqual(residual,.001)
            self.assertLessEqual(len(keys),24 if len(d)==25 else 2)
            replay=sum(shape[None]*values[:,None,None] for shape,values in keys)
            self.assertTrue(all(w.min()>=0 and w.max()<=1 for _,w in keys))
            np.testing.assert_allclose(d,replay,atol=.000001)
        self.assertEqual(compress(np.zeros_like(delta),.01,2),([],0.))
        with self.assertRaises(ValueError):
            compress(delta,.0001,1)

    def test_reject_changed_dependency(self):
        files={"sample.npz":{"sha256":sha(self.path)}}
        with patch.object(runtime,"lock",return_value={"files":files}):
            runtime.verify(self.folder)
            self.path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                runtime.verify(self.folder)

    def test_no_unchecked_cache(self):
        write(self.folder/"verification.json",{"passed":False})
        with self.assertRaises(ValueError):
            commands.save_cache(self.folder,self.folder,"Sample")
        self.assertFalse((self.folder/"source").exists())

    def test_untrusted_run_location(self):
        from types import SimpleNamespace
        for path in ("../bake-0001", "test-0001", "bake-0001/other"):
            with self.assertRaisesRegex(ValueError, "차수 이름"):
                commands.adopt(self.folder, SimpleNamespace(run=path, save_as="New"))

    def test_corrupt_trial_receipt(self):
        write(self.folder/"verification.json",{"passed":True, "engine":runtime.digest(runtime.lock()), "files":{}})
        with self.assertRaisesRegex(ValueError, "필수 근거"):
            commands.save_cache(self.folder,self.folder,"Missing")


if __name__ == "__main__":
    unittest.main()
