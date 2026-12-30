"""공용 입력과 출력의 회귀 검사. 개인 모델 또는 외부 서비스 불필요."""
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts import environment, presentation
from scripts.base import ROOT, read, sha
from scripts.form import provenance
environment.use_library()
import numpy as np
from PIL import Image
from tools.geometry.facial_hair import inspect_face, intake, stipple
from tools.review.standard_motion import build


class PortraitMotion(unittest.TestCase):
    def setUp(self):
        home=ROOT/"runtime/transient"
        home.mkdir(exist_ok=True,parents=True)
        temp=TemporaryDirectory(dir=home)
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)

    def test_infer_from_pixels_without_prompt(self):
        folder=self.home
        pix=np.full((510,420),180,dtype=np.uint8)
        Image.fromarray(pix).save(folder/"front.png")
        Image.new("L",(420,510),255).save(folder/"front_mask.png")
        view=dict(id="front",level="head",direction="front",landmarks=[])
        plan=dict(views=[view])
        self.assertEqual(intake(plan,folder)["views"]["front"]["state"],"unresolved")
        view["landmarks"]=[dict(id="Chin",xy=[210,460])]
        self.assertEqual(intake(plan,folder)["state"],"visual_check")
        pix[325:360:2,155:265:2]=125
        pix[379:410:2,180:240:2]=120
        Image.fromarray(pix).save(folder/"front.png")
        got=intake(plan,folder)
        self.assertEqual(got["state"],"stubble_candidate")
        self.assertIn("upper_lip",got["views"]["front"]["textured"])
        self.assertEqual(inspect_face(Image.fromarray(pix),0,(210,95))["state"],"unresolved")

    def test_stipple_mask_and_repeat(self):
        def make(k):
            p=self.home/k
            stipple(p,(-20,0,20,40),lambda x,z:(x<0)*.85,seed=57,samples_mm2=2,
                    diameter_mm=.4,strength=.7)
            return p
        a,b=make("a.png"),make("b.png")
        self.assertEqual(sha(a),sha(b))
        with Image.open(a) as img:
            data=np.asarray(img)
            self.assertTrue((data[:,140:]==255).all())
            self.assertTrue((data[:,:100]<160).any())

    def test_delivery_keeps_custom_viewer(self):
        def extra(_,dest):
            (dest/"Review").mkdir()
            (dest/"Review/Showroom.html").write_text("custom")
        with patch.object(presentation,"_gallery"),patch.object(presentation,"_extras",extra),patch("scripts.motion_preview.prepare_motion") as generate:
            result=presentation.prepare(self.home,self.home/"Preview",dict(files={}))
            generate.assert_not_called()
            self.assertIn("Review/Showroom.html",result)
        with patch.object(presentation,"_gallery"),patch.object(presentation,"_extras"),patch("scripts.motion_preview.prepare_motion") as generate:
            presentation.prepare(self.home,self.home/"NoPage",dict(files={}))
            generate.assert_called_once()

    def test_native_and_demo_viewer(self):
        data=self.home/"input.glb"
        data.write_bytes(b"glTF")
        page=self.home/"room.html"
        cfg=dict(face=[0,0,1.64],name="</script>",native=["Step"])
        build(page,data,cfg,None)
        body=page.read_text("utf8")
        self.assertIn('id="poses"></script>',body)
        self.assertNotIn('"name": "</script>"',body)
        self.assertIn("function prepareClip(",body)
        self.assertIn("if(!rest&&demo)applyDemo(nodes);",body)
        bank=self.home/"samples.json"
        bank.write_text("{}")
        build(page,data,dict(cfg,native=[]),bank)
        self.assertNotIn('id="poses"></script>',page.read_text("utf8"))

    def test_before_after_no_mixed_or_changed_job(self):
        versions=read(ROOT,"scripts/compatibility/source_portrait.json")
        old=dict(job_files={"model":"a"},tools={k:v["previous"] for k,v in versions.items()})
        now=dict(job_files={"model":"a"},tools={k:sha(ROOT/k) for k in versions})
        self.assertTrue(provenance.same_source({"gaze":{}},old,now))
        self.assertFalse(provenance.same_source({"gaze":{}},old,dict(now,job_files={"model":"b"})))
        now["tools"]["scripts/outputs.py"]="0"*64
        self.assertFalse(provenance.same_source({"gaze":{}},old,now))


if __name__=="__main__":
    unittest.main()
