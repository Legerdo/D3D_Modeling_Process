"""형식 3의 입력·세부 검출·감사 차단 회귀. 사용자 작업을 열지 않는다."""
from pathlib import Path
import copy
import sys
import tempfile
import unittest

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts import environment,quality
environment.use_library()
from PIL import Image,ImageDraw
from scripts.base import write,read
from scripts.plan import coverage,defaults,validate
from scripts.validation import details,inspection


def design(kind="prop"):
    manifest=dict(version=3,kind=kind,name="study",rig=False,sources=[dict(size=[160,120])])
    p=defaults(manifest)
    p.update(scope="구조와 표식을 구별한다.",scale_note="원본 1픽셀당 1cm",sources_note="출처 하나",
             primary="front",wardrobe=False,wardrobe_note="단순한 시험용 장치")
    p["views"]=[dict(id="front",image=1,crop=[0,0,160,120],level="look",direction="front",
                 camera=dict(yaw=0,elevation=0,span_m=1.6,distance_m=None,target_m=[0,0,0]),
                 show=[],hide=[],restore=[],note="정면 검토",pose="rest",mask=dict(mode="alpha"),
                 landmarks=[dict(id=k,stage=p["stages"][0]["id"],xy=[x,30],basis_px=90)
                            for k,x in (("edgeA",24),("edgeB",56))])]
    for stage in p["stages"]:
        stage["views"]=["front"]
        if "garment" in stage["checks"]:stage["checks"].remove("garment")
    p["stages"][0]["parts"]=[dict(id=k,group="Outer",role=k+" 시험") for k in ("cover","core")]
    first=p["stages"][0]["id"]
    p["quality"].update(author="Maker",alignment_note="한 시점만 제공됨",surface_note="고정 평판",
        fit_note="외피 없음",sources=[dict(image=1,role="mixed",use="외곽과 표식",exclude="글자")],
        details=[dict(id="mark",view="front",stage=first,focus="표식의 너비와 위치",box=[10,10,80,80],
            spans=[dict(id="rows",axis="x",offsets=[20,25,30],max_error_px=2,rgb=[[200,160,0],[255,218,95]])],
            distances=[dict(id="gap",points=["edgeA","edgeB"],max_error_px=1)])])
    return manifest,p


class Planning(unittest.TestCase):
    def test_types_and_v2(self):
        for kind in ("character","animal","prop","custom"):
            m,p=design(kind)
            self.assertTrue(coverage(validate(m,p))["missing"])
            self.assertEqual(len(quality.details_at(p,"assembly")),1)
            del p["quality"]
            with self.assertRaises((KeyError,ValueError)):validate(m,p)
            p["version"]=m["version"]=2
            self.assertEqual(quality.details_at(validate(m,p),"assembly"),[])

    def test_roles_bounds_and_missing_data(self):
        m,p=design()
        for change in ("role","source","box","samples","points","applicability","early","secondary","color"):
            a=copy.deepcopy(p)
            q=a["quality"];r=q["details"][0]
            if change=="role":q["sources"][0]["role"]="unknown"
            if change=="source":q["sources"].clear()
            if change=="box":r["box"][2]=160
            if change=="samples":r["spans"][0]["offsets"]=[80]
            if change=="points":r["distances"][0]["points"]=["edgeA","other"]
            if change=="applicability":q["fit_note"]=""
            if change=="early":r["stage"]="assembly"
            if change=="secondary":r.update(spans=[],distances=[])
            if change=="color":r["spans"][0]["rgb"][0][1]=234
            with self.subTest(change=change), self.assertRaises(ValueError):validate(m,a)
        p["quality"]["details"][0].update(spans=[],distances=[],visual_only="자료에 표식의 한쪽 경계가 없다.")
        self.assertIn("국소 계측 mark",coverage(validate(m,p))["missing"])

    def test_alignment_conflicts(self):
        m,p=design()
        front=p["views"][0]
        close=copy.deepcopy(front)
        close.update(id="zoom",level="detail",image=2)
        close["camera"]["span_m"]=.8
        p["views"].append(close)
        q=p["quality"]
        with self.assertRaisesRegex(ValueError,"대응 길이"):quality.alignment(p)
        seg=[dict(id="a",a=[[0,0],[12,0]],b=[[1,0],[25,0]]),
             dict(id="b",a=[[0,0],[0,20]],b=[[0,0],[0,40]])]
        link=dict(id="check",views=["front","zoom"],decision="채택 길이 비교",segments=seg)
        q["alignment"]=[link]
        self.assertFalse(quality.alignment(p)["check"]["conflict"])
        seg[1]["b"][1][1]=34
        with self.assertRaisesRegex(ValueError,"배율 상충"):quality.alignment(p)
        link["resolution"]="수직 길이 차이를 확인하고 수평 자를 따른다."
        self.assertTrue(quality.alignment(p)["check"]["conflict"])
        seg[1]["a"]=seg[0]["a"][::-1]
        with self.assertRaisesRegex(ValueError,"중복"):quality.alignment(p)
        link.update(segments=[],unavailable="사선으로 눕힌 그림이라 공통 길이를 판별할 수 없다.")
        self.assertIn("unavailable",quality.alignment(p)["check"])
        self.assertIn("축척 대조 check",coverage(p)["missing"])

    def test_fit_cross_product_and_motion(self):
        m,p=design()
        item=dict(id="guide",inside=["core"],shell=["cover"],bones=[],why="관통구",path_m=[[0,0,-1],[0,0,1]])
        p["quality"]["fits"]=[item]
        self.assertEqual(validate(m,p)["clearance"],[["core","cover"]])
        p["clearance"]=[["cover","core"]]
        self.assertEqual(validate(m,p)["clearance"],p["clearance"])
        item["bones"]=["joint"]
        with self.assertRaises(ValueError):quality.validate_bones(p,{})
        profile={"joints":{"joint":{"axes":[{"id":"bend","vector":[1,0,0],"sample":[-15,0,7,14]}]}}}
        poses=list(quality.fit_samples(item,profile))
        self.assertEqual([q and q["degrees"] for q in poses],[None,-15,7,14])
        item["inside"]=["cover"]
        with self.assertRaises(ValueError):validate(m,p)

    def test_continuous_requires_matching_skin(self):
        _,p=design()
        p["rig"]=True
        p["quality"]["surfaces"]=[dict(id="joint",parts=["core"],mode="continuous",bones=["main"])]
        profile=dict(joints=dict(main=dict(mode="rigid",bands=[])),bands={})
        with self.assertRaisesRegex(ValueError,"단면"):quality.validate_bones(p,profile)
        profile["joints"]["main"].update(mode="skin",bands=["a"])
        profile["bands"]["a"]=dict(sections=[dict(mesh="cover")])
        with self.assertRaisesRegex(ValueError,"단면"):quality.validate_bones(p,profile)
        profile["bands"]["a"]["sections"][0]["mesh"]="core"
        quality.validate_bones(p,profile)


class LocalMeasures(unittest.TestCase):
    def test_color_shift_width_missing_and_one_row(self):
        def draw(start,end,bad=False):
            img=Image.new("RGBA",(80,80),"#123456")
            pen=ImageDraw.Draw(img)
            pen.rectangle((start,12,end,45),fill="#edb946")
            if bad:pen.line((0,25,79,25),fill="#123456")
            return img
        _,p=design()
        item=p["quality"]["details"][0]
        orig=draw(14,46)
        marks={"edgeA":[24,30],"edgeB":[56,30]}
        for render,passed in [(orig,True),(draw(15,47),True),(draw(17,49),False),(draw(14,43),False),
                              (draw(14,46,True),False),(draw(14,46).convert("L").convert("RGBA"),False)]:
            self.assertEqual(orig.getchannel("A").tobytes(),render.getchannel("A").tobytes())
            self.assertEqual(details.measure(item,orig,render,marks,marks)["passed"],passed)
        projected=dict(marks,edgeB=[58,30])
        self.assertFalse(details.measure(item,orig,orig,marks,projected)["passed"])

    def test_vertical_no_rgb_and_clipped(self):
        im=Image.new("RGBA",(16,18))
        ImageDraw.Draw(im).rectangle((3,6,8,11),fill="white")
        check=dict(id="height",offsets=[4],axis="y",max_error_px=12)
        self.assertEqual(list(details.samples(im,check)),[[6,11]])
        modified=im.copy()
        ImageDraw.Draw(modified).line((4,0,4,7),fill="white")
        self.assertFalse(details.measure({"id":"vertical","spans":[check]},im,modified,{}, {})["passed"])


class FirstObservation(unittest.TestCase):
    def test_separation_hold_and_changed_record(self):
        m,p=design()
        final=validate(m,p)["stages"][-1]
        (ROOT/"runtime/transient").mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/"runtime/transient") as folder:
            d=Path(folder)
            write(d/"capture.json",{"id":"assembly"})
            a=inspection.draft(p,final,d)
            a.update(reviewer=" MAKER ",defects=["보이는 표식이 가려졌다."])
            a["observations"]={k:"시험용 관찰. 가림판이 표식을 일부 가린다." for k in a["observations"]}
            with self.assertRaisesRegex(ValueError,"역할"):inspection.validate(p,final,d,a)
            a["reviewer"]="test-auditor"
            wrong=copy.deepcopy(a);wrong["observations"].pop("detail/mark")
            with self.assertRaisesRegex(ValueError,"누락"):inspection.validate(p,final,d,wrong)
            write(d/"audit.draft.json",a)
            inspection.seal(p,final,d)
            with self.assertRaisesRegex(ValueError,"보류한"):inspection.confirm(p,final,d,{"decision":"pass"},saving=True)
            inspection.confirm(p,final,d,{"decision":"hold"},saving=True)
            changed=read(d,"audit.json");changed.update(decision="pass",defects=[])
            write(d/"audit.json",changed,replace=True)
            with self.assertRaisesRegex(ValueError,"바뀌었"):inspection.confirm(p,final,d,{"decision":"pass"},saving=True)


if __name__=="__main__":
    unittest.main(verbosity=2)
