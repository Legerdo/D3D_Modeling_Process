"""가동본의 실제 변형, 인계 지문과 회귀 경계를 모델 없이 시험한다."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts import environment
environment.use_library()
import numpy as np
from scripts import active_proof, handoff, orbit, review_package as package, stage_inputs
from scripts.base import ROOT, read, sha, write
from scripts.candidates import registry
from scripts.form import provenance
from tools.review import film, pose_batch, hand_port

HELLO="WaveHop"


def make_plan():
    return dict(kind="character",rig=True,handoff=dict(version=1, mode="active", reason=""))


def profile():
    return dict(fps=24,clips=[dict(name=n,id=n,bands=["Hip"],samples=t)
                              for n,t in handoff.durations(HELLO).items()])


def room_data():
    durations=handoff.durations(HELLO)
    clips={k:dict(moving=["thigh_l"],frames=f)for k,f in durations.items()}
    motion={}
    for name,count in durations.items():
        rows=[dict(frame=fi+1,sample=dict(bone_mm=.001)) for fi in range(count)]
        motion[name]=dict(tests=dict.fromkeys(package.BASIC_TESTS,True),frames=rows,checkpoints=count,
                          max_joint_mm=.005,max_mesh_mm=.05,comparison="vertices",
                          shape_tracks=dict(frames=count,passed=True))
    for key in (HELLO,"Yoga"):
        motion[key]["tests"]["performance"]=True
        motion[key]["performance"]=dict(passed=True,hops=[dict(passed=True)]*3,
                                        stretch=dict(side_l=dict(passed=True),side_r=dict(passed=True)))
    return dict(asset="glb",native="blend",fps=24,quick=False,conform=True,
                stored=dict(native=clips,glb=clips,schedule=durations),movements=motion,
                playback=dict(asset="glb",samples={k:dict(frames=f,frame=3,delta=.45)for k,f in durations.items()}))


class Model:
    def __init__(self):
        self.nodes=[dict(name="thigh_l"),dict(name="Camera")]
        self.doc=dict(skins=[dict(joints=[0])],animations=[])
        self.tables={}
        for i,(k,samples) in enumerate(handoff.durations(HELLO).items()):
            self.tables[2*i]=np.array([0.,(samples-1)/24])
            self.tables[2*i+1]=np.array([[0.,0.,0.,1.],[0.,.6,0.,.8]])
            self.doc["animations"].append(dict(name=k,samplers=[dict(input=2*i,output=2*i+1)],
                channels=[dict(sampler=0,target=dict(path="rotation",node=0))]))

    def array(self,k):
        return self.tables[k]


class HandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / "runtime/transient").mkdir(parents=True, exist_ok=True)

    def test_only_cropped_motion_requires_supplement(self):
        from tools.review.motion_frames import targets
        view=dict(shots=[dict(id="still",category="face",edge=True),
                         dict(id="ok",category="motion",edge=False),
                         dict(id="jump",category="motion",edge=False),
                         dict(id="salute",category="motion",edge=True)])
        samples={k:dict(matched=True,crop=[],bounds_m=[[0,0,0],[1,1,1]])for k in ("ok","jump","salute")}
        samples["jump"]["crop"]=["Hair"]
        self.assertEqual(targets(view,samples),["jump","salute"])
        samples["salute"]["matched"]=False
        with self.assertRaises(ValueError):targets(view,samples)
        del samples["salute"]
        with self.assertRaises(ValueError):targets(view,samples)

    def test_default_and_scope(self):
        args=SimpleNamespace(kind="character",rig=True)
        self.assertEqual(handoff.requested(args)["mode"],"active")
        args.rig=False
        self.assertIsNone(handoff.requested(args))
        args.handoff="study"
        with self.assertRaises(ValueError):handoff.requested(args)
        args.rig=None
        with self.assertRaises(ValueError):handoff.requested(args)
        args.handoff_reason="얼굴 단독 시험"
        self.assertEqual(handoff.requested(args)["mode"],"study")

    def test_frozen_scope(self):
        handoff.registration({}, {})
        handoff.registration(make_plan(),make_plan())
        for other in ({},dict(handoff=dict(version=True, mode="active",reason="")),
                      dict(handoff=dict(version=1,mode="preview",reason="화면만"))):
            with self.assertRaises(ValueError):handoff.registration(make_plan(),other)

    def test_deep_motion_is_required(self):
        self.assertEqual(sum(handoff.check_schedule(profile(),HELLO).values()),1315)
        for index in (0,-1):
            p=profile()
            p["clips"][index]["samples"]-=1
            with self.assertRaises(ValueError):handoff.check_schedule(p,HELLO)
        p=profile()
        p["clips"].append(p["clips"][0])
        with self.assertRaises(ValueError):handoff.check_schedule(p,HELLO)
        with self.assertRaises(ValueError):handoff.durations("Walk")

    def test_actual_limb_animation(self):
        g=Model()
        records=active_proof.exchange(g,HELLO)
        self.assertEqual(records[HELLO]["moving"],["thigh_l"])
        self.assertEqual(active_proof.compare(records,records,HELLO),handoff.durations(HELLO))
        with self.assertRaises(ValueError):active_proof.compare({},records,HELLO)
        g.doc["animations"].pop()
        with self.assertRaises(ValueError):active_proof.exchange(g,HELLO)

    def test_camera_cannot_replace_a_joint(self):
        g=Model()
        g.doc["animations"][1]["channels"][0]["target"]["node"]=1
        with self.assertRaises(ValueError):active_proof.exchange(g,HELLO)

    def test_static_and_opposite_quaternion(self):
        g=Model()
        for point in ((0,0,0,1),(0,0,0,-1),(0,0,0,0),(0,0,0,float("nan"))):
            g.tables[1][1]=point
            with self.assertRaises(ValueError):active_proof.exchange(g,HELLO)

    def test_duration_duplicate_and_empty(self):
        g=Model()
        g.tables[0][-1]+=.05
        with self.assertRaises(ValueError):active_proof.exchange(g,HELLO)
        g=Model()
        g.doc["animations"].append(g.doc["animations"][0])
        with self.assertRaises(ValueError):active_proof.exchange(g,HELLO)
        g.doc["animations"]=[]
        with self.assertRaises(ValueError):active_proof.exchange(g,HELLO)

    def test_activity_limits_and_real_hands(self):
        cfg=handoff.activity()
        handoff.check_activity(cfg,cfg["hands"])
        with self.assertRaises(ValueError):handoff.check_activity(dict(cfg,hops=1),cfg["hands"])
        with self.assertRaises(ValueError):handoff.check_activity(dict(cfg,knee_deg=0),cfg["hands"])

    def test_building_a_schedule_keeps_input(self):
        groups=("pelvis","thigh_l","thigh_r","calf_l","calf_r","foot_l","foot_r","upperarm_l",
                "upperarm_r","lowerarm_l","lowerarm_r","neck_01","head","clavicle_l","clavicle_r",
                "spine_01","spine_02","spine_03","hand_l","hand_r")
        spec=dict(joints={k:dict(bands=[k])for k in groups},bands=dict.fromkeys(groups),clips=[])
        bound=handoff.register(spec,HELLO)
        self.assertEqual(spec["clips"],[])
        self.assertEqual(len(bound["clips"]),7)
        self.assertEqual(bound["clips"][0]["bands"],list(groups))
        with self.assertRaises(ValueError):handoff.register(bound,HELLO)

    def test_candidate_reuse_rejects_new_appearance_tool(self):
        from scripts.candidates import gates
        p=dict(make_plan(),stages=[dict(id="head")])
        key=dict(tools={"shader":"old"},job_files={"source/head.py":"x"})
        selected={"head":dict(request=dict(stage="head",stage_source=stage_inputs.selection_key(key)),proof="ready")}
        with patch.object(gates,"selection",return_value=selected),patch.object(gates.workflow,"source_key",return_value=key),patch.object(gates.workflow,"newest",return_value=None):
            self.assertEqual(gates.check(ROOT,p,"head"),"head")
            key["tools"]["shader"]="new"
            with self.assertRaisesRegex(ValueError,"선발 근거"):gates.check(ROOT,p,"head")

    def test_hand_omission_or_conflict_is_not_a_pass(self):
        title={k:k for k in hand_port.POSES+hand_port.GRIPS}
        clips={k:dict(frames=[0]*25,offsets=[0]*25,unresolved=[],area=[1,1],mm=0,gap=1,raw=0,
                      prop=k if k in hand_port.GRIPS else None) for k in title}
        data=dict(asset="g",held=[],objects=dict.fromkeys(hand_port.GRIPS),titles=title,
                  sides={s:dict(clips=clips,bones=list(range(15)))for s in "lr"})
        self.assertEqual(hand_port.summary(data,"g")["samples"],600)
        with self.assertRaises(ValueError):hand_port.summary(data,"h")
        clips["Card"]["conflict"]=[5]
        with self.assertRaises(ValueError):hand_port.summary(data,"g")
        del clips["Card"]
        with self.assertRaises(ValueError):hand_port.summary(data,"g")

    def test_sampled_does_not_equal_complete(self):
        def check(record,split=False):
            return package.motion_checks(record,handoff.durations(HELLO),"blend","glb",HELLO,split=split)
        self.assertTrue(check(room_data()))
        with self.assertRaises(ValueError):check(room_data(),True)
        for change in (lambda x:x.update(quick=True),lambda x:x.update(native="wrong"),
                       lambda x:x["movements"]["Run"]["frames"].pop(),
                       lambda x:x["movements"]["Yoga"]["tests"].pop("width"),
                       lambda x:x["movements"]["SitStand"].update(comparison="bones"),
                       lambda x:x["playback"]["samples"]["Run"].update(delta=0),
                       lambda x:x["movements"][HELLO]["performance"]["hops"].pop()):
            data=room_data()
            change(data)
            with self.assertRaises(ValueError):check(data)

    def test_movie_cannot_be_a_preview(self):
        steps=[]
        at=0
        for k,name,n,*_ in film.ACTIVE:
            steps.append(dict(name=k,label=name,count=n,start=at))
            at+=n
        meta=dict(hash="A",asset="A",video="v",size=4,count=at,chapters=steps,duration=40.,fps=24,audio=False)
        package.film_checks(meta,"A","v",4)
        for changed in (dict(video="x"),dict(asset="B"),dict(hash="B"),dict(count=600),dict(audio=True)):
            with self.assertRaises(ValueError):package.film_checks({**meta,**changed},"A","v",4)

    def test_joined_shoes_follow_original_sides(self):
        g=SimpleNamespace(surface=lambda _: (np.array([[.2,1.,0],[-.21,.17,0],[.1,.2,0]]),None))
        rest=dict(foot_l=[.12,0,0],foot_r=[-.12,0,0])
        table=pose_batch.sole_groups(g,["Shoes"],rest)
        # 걸음 중 발이 반대편을 통과해도 지지점의 원래 소속을 따른다.
        points={"Shoes":np.array([[-.3,.2,0],[.24,1.,0],[-.1,.1,0]])}
        self.assertEqual(pose_batch.sole_heights(table,points),[.1,1.])
        with self.assertRaises(ValueError):pose_batch.sole_groups(g,[],rest)

    def test_manifest_does_not_accept_mixed_versions(self):
        changes=read(ROOT,"scripts/compatibility/source_delivery.json")
        current=dict(job_files={"source/head.py":"a"},tools={k:v["current"]for k,v in changes.items()})
        old=dict(job_files=current["job_files"],tools={k:v["previous"]for k,v in changes.items()})
        self.assertTrue(provenance.same_source({},old,current))
        self.assertFalse(provenance.same_source(make_plan(),old,current))
        self.assertFalse(provenance.same_source({},dict(old,job_files={}),current))
        current["tools"]["scripts/workflow.py"]="0"*64
        self.assertFalse(provenance.same_source({},old,current))
        self.assertFalse(registry.compatible("0"*64,registry.tools(),"handoff"))

    def test_assembly_data_scope_and_read_guard(self):
        with tempfile.TemporaryDirectory(dir=ROOT/"runtime/transient")as t:
            folder=Path(t)
            path=folder/"source/assembly_data/footwear.json"
            write(path,{"x":1})
            self.assertFalse(stage_inputs.includes(folder,make_plan(),path,"head"))
            self.assertTrue(stage_inputs.includes(folder,make_plan(),path,"assembly"))
            self.assertTrue(stage_inputs.includes(folder,{},path,"head"))
            self.assertTrue(stage_inputs.includes(folder,make_plan(),path.parent.parent/"paint.json","head"))
            with self.assertRaises(ValueError):
                stage_inputs.includes(folder,make_plan(),path.with_suffix(".py"),"head")
            code=("from pathlib import Path;from scripts.stage_inputs import observe;"
                  f"enter=observe(Path({str(folder)!r}),{{'handoff':1}});"
                  f"enter('assembly');p=Path({str(path)!r});p.read_text();enter('head');p.read_text()")
            proc=subprocess.run([sys.executable,"-B","-c",code],cwd=ROOT,capture_output=True)
            self.assertNotEqual(proc.returncode,0)
            self.assertIn(b"ValueError",proc.stderr)

    def test_video_receipt_checks_approved_data(self):
        with tempfile.TemporaryDirectory(dir=ROOT/"runtime/transient")as t:
            root=Path(t)
            a,v=root/"approval",root/"video"
            write(v/"reopen.json",{"marker":1})
            write(v/"orbit.mp4","sample")
            for i in range(144):write(v/f"frames/{i:04d}.png","sample")
            for key in ("candidate.blend","exchange/asset.glb","exchange/reopen.json",
                        "exchange/shots.json","exchange/roundtrip.json","exchange/exchange.json"):
                write(a/key,{"marker":1})
            write(a/"capture.json",dict(files={x.relative_to(a).as_posix():sha(x)for x in a.rglob("*")if x.is_file()}))
            self.assertEqual(len(orbit.receipt(a,v,v/"orbit.mp4")["frames"]),144)
            write(a/"exchange/asset.glb","changed",replace=True)
            with self.assertRaises(ValueError):orbit.receipt(a,v,v/"orbit.mp4")

    def test_manifest_protects_trial(self):
        with tempfile.TemporaryDirectory(dir=ROOT/"runtime/transient")as t:
            root=Path(t)
            write(root/"checksums.sha256","0"*64+"  ../other.html")
            with self.assertRaises(ValueError):package.index(root)
            write(root/"checksums.sha256","",replace=True)
            with self.assertRaises(ValueError):package.index(root)

    def test_trial_lineup_requires_explicit_jobs_and_revisions(self):
        from tools.review.trial_lineup import selection
        one="Actor_20261230_Blender"
        two=one+"_02"
        self.assertEqual(selection([two+"/r0002",one+"/r0001"]),[(two,"r0002"),(one,"r0001")])
        for group in ([],["Actor/r0001"],[one+"/../r0001"],[one+"/r0"],["../"+one+"/r0001"],
                      [two+"/r0001",two.lower().replace("blender","Blender")+"/r0001"]):
            with self.assertRaises(ValueError):selection(group)


if __name__=="__main__":
    unittest.main()
