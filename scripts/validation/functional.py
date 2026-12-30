"""각 작업에서 필요한 검사만 실행하고 동일한 증거로 재판정한다."""
from pathlib import Path
import json
import sys

if __name__=="__main__":
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))

from scripts.base import need,safe,read
from scripts.model_pipeline import rig_review
from scripts.environment import blender


def profiles(job,plan):
    joint=safe(job,"joints.json",file=True) if plan["rig"] else None
    cloth=safe(job,"clothing.json",file=True) if plan["wardrobe"] else None
    return joint,cloth


def run(job,plan,d):
    joint,cloth=profiles(job,plan)
    if joint or cloth:
        runner=_scheduled if joint and len(read(job,"joints.json").get("clips",[]))>1 else rig_review.run
        runner(blender(),d/"candidate.blend",d/"exchange/asset.glb",joint,cloth,d/"checks")


def results(job,plan,d):
    joint,cloth=profiles(job,plan)
    out={}
    if joint or cloth:
        report=read(d,"checks/result.json")
        report.pop("created")
        actual=rig_review.assess(d/"candidate.blend",d/"exchange/asset.glb",joint,cloth,d/"checks")
        need(report==actual,"관절·의상 재검사 결과 불일치")
        for mode in ("native","glb"):
            for name,info in actual[mode].items():
                out[mode+"_"+name]=info["passed"]
    return out


class ClipSlots:
    """편집본의 보관 트랙과 재수입한 GLB의 실제 키 슬롯을 같은 액션으로 전환한다.

    원래 관절 검사기의 축, 단면, 비교, 촬영과 판정은 그대로 쓴다.
    한 동작이 끝나면 그 동작에서 사용한 키와 본의 영향을 함께 해제한다.
    """
    def _collect_slots(self):
        bound={}
        def record(keys,action,slot):
            if action is None:
                return
            need(slot is not None and slot.target_id_type=="KEY",
                 "표정·관절 보정의 동작 슬롯이 비었습니다. "+keys.name+"/"+action.name)
            key=(keys.name,action.name)
            need(key not in bound or bound[key][2]==slot,
                 "같은 동작에 둘 이상의 키 슬롯이 있습니다. "+keys.name+"/"+action.name)
            bound[key]=(keys,action,slot)
        for keys,action,slot in self.animated_keys:
            record(keys,action,slot)
        self._motion_keys=[]
        planned={x.get(self.mode,x["name"]) for x in self.profile["clips"]}
        for ob in self.obs.values():
            keys=ob.data.shape_keys
            if not keys or not keys.animation_data:
                continue
            ad=keys.animation_data
            if ad.action and ad.action.name in planned:
                record(keys,ad.action,ad.action_slot)
            for track in ad.nla_tracks:
                for strip in track.strips:
                    if strip.action and strip.action.name in planned:
                        record(keys,strip.action,strip.action_slot)
                track.mute=True
            self._motion_keys.append(keys)
        self.animated_keys=list(bound.values())
        if self.rig.animation_data:
            for track in self.rig.animation_data.nla_tracks:
                track.mute=True
        self._clear_slots(initial=True)

    def _clear_slots(self,initial=False):
        for keys in self._motion_keys:
            ad=keys.animation_data
            if not initial and not ad.action:
                continue
            ad.action=None
            for block in keys.key_blocks[1:]:
                block.value=0.

    def reset(self):
        if len(self.profile.get('clips',[]))<2:
            return super().reset()
        if not hasattr(self,"_motion_keys"):
            self._collect_slots()
        else:
            self._clear_slots()
        super().reset()

    def clip(self,entry):
        if len(self.profile.get('clips',[]))<2:
            return super().clip(entry)
        self._clear_slots()
        try:
            row=super().clip(entry)
            action=entry.get(self.mode,entry["name"])
            row["shape_slots"]=sorted(keys.name for keys,clip,_ in self.animated_keys if clip.name==action)
            return row
        finally:
            self._clear_slots()


def _scheduled(exe,blend,glb,profile,cloth,folder):
    """다중 동작의 슬롯을 분리하고 종전 검사와 같은 증거 형식으로 다시 판정한다."""
    from datetime import datetime
    import os
    import subprocess
    folder.mkdir(parents=True,exist_ok=False)
    jobs=[("joint_probe",Path(__file__).resolve(),profile)]
    if cloth:
        jobs.append(("clothing_probe",rig_review.HOME/"clothing_probe.py",cloth))
    env={k:v for k,v in os.environ.items() if k.upper() not in ("PYTHONPATH","PYTHONHOME","PYTHONSTARTUP")}
    for label,worker,setup in jobs:
        for mode in ("native","glb"):
            args=[str(exe),"-b","--factory-startup","--disable-autoexec"]
            if mode=="native":
                args.append(str(blend.resolve()))
            args.extend(["--python-exit-code","1","-P",str(worker),"--",mode,str(setup.resolve()),str(folder.resolve())])
            if mode=="glb":
                args.append(str(glb.resolve()))
            print(label,mode,flush=True)
            log=folder/(mode+"_"+label+".log")
            with log.open("xb") as stream:
                sub=subprocess.run(args,cwd=folder,env=env,stdout=stream,stderr=subprocess.STDOUT)
            if sub.returncode:
                raise ValueError("동작 검사 중단\n"+"\n".join(log.read_text("utf8",errors="replace").splitlines()[-16:]))
    data=rig_review.assess(blend,glb,profile,cloth,folder)
    out=dict(created=datetime.now().astimezone().isoformat(timespec="seconds"),**data)
    (folder/"result.json").write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+"\n","utf8")
    return data


if __name__=="__main__":
    import bpy
    from scripts.model_pipeline.joint_probe import Probe

    class MotionProbe(ClipSlots,Probe):
        pass

    mode,profile,path,*extra=sys.argv[sys.argv.index("--")+1:]
    need(bpy.app.background and mode in {"native","glb"},"분리한 편집본 또는 교환본 프로세스가 필요합니다.")
    MotionProbe(mode,Path(profile),Path(path),Path(extra[0] if extra else bpy.data.filepath)).run()
