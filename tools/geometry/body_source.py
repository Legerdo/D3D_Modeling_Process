"""이전 전신 복원 키를 새 목 경계 설정에 맞춘 뒤 동일한 파생 함수로 조립한다."""
import numpy as np
from scripts.base import need,read,safe,sha


def split_profile(ref, original, seam, interval, extent):
    """절단면 바로 아래의 원래 복원 키가 새 두상을 밀지 않도록 바탕으로 잇는다."""
    low, high = interval
    need(0. < low < high and extent>0 and len(seam)>2,"목 주변 완충 구간이 잘못되었습니다.")
    radius=np.linalg.norm(ref[:,:2],axis=1)
    need(max(radius[seam])<extent and min(ref[seam,2])>=high,"등록한 목 고리가 완충 바깥에 있습니다.")
    t=np.clip((ref[:,2]-low)/(high-low),0.,1.)
    w=np.clip((extent*1.8-radius)/(.8*extent),0.,1.)
    amount=(t*t*(3.-2.*t))*(w*w*(3.-2.*w))
    out=original+(ref-original)*amount[:,None]
    need(np.allclose(out[seam],ref[seam],atol=1.e-8) and np.isfinite(out).all(),"목 경계의 복원량 오류")
    return out


def _restore(obj,names,seam,limits):
    from .transplant import vertices
    mesh=obj.data
    blocks=mesh.shape_keys.key_blocks
    need(names and all(k in blocks for k in names),"원래 소체 복원 키 누락 "+obj.name)
    ref=vertices(blocks[0].data)
    original=ref+sum(vertices(blocks[name].data)-ref for name in names)
    fixed=split_profile(ref,original,seam,limits['interval'],limits['radius']) if seam else original
    if "Bare" not in blocks:
        blocks[names[0]].name="Bare"
    for key in names[1:]:
        if key!="Bare":
            obj.shape_key_remove(blocks[key])
    mesh.shape_keys.key_blocks["Bare"].data.foreach_set("co",np.ascontiguousarray(fixed,"f4").ravel())
    mesh.update()
    print("복원 키 합성",obj.name,"변경 최대 mm",float(np.linalg.norm(fixed-original,axis=1).max()*1000.))


def mount_source(ctx,folder,source_keys,limits):
    """한 리그만 남긴다. 서명한 원본은 읽기만 하고 작업 장면의 복사본에만 성형한다."""
    from . import transplant as t
    cfg=read(folder,"source/junction.json")
    setup=ctx.plan["integration"]
    cfg.update(setup.get("finish",{}))
    paths={k:safe(folder,"reference/"+k,file=True)for k in cfg["inputs"]}
    need(all(sha(p)==cfg["inputs"][k]for k,p in paths.items()),"파생 입력이 달라졌습니다.")
    all_body=[q["id"]for phase in ctx.plan["stages"]for q in phase["parts"] if q["id"] not in cfg["top_set"]]
    origin=t.import_parts(paths[setup["body_input"]],all_body,setup["rig_source"])
    source=t.import_parts(paths[setup["face_input"]],cfg["top_set"])
    t.use_skeleton(ctx,origin.pop(setup["rig_source"]),cfg["eye_pivots"])
    ctx.waiting_parts=origin
    trunk=cfg["parts"]["trunk"]
    for part in ctx.plan["form"]["body"]["supports"]:
        _restore(origin[part],source_keys[part],cfg["neck_ring"] if part==trunk else [],limits)
    with np.load(folder/"source/junction.npz",allow_pickle=False) as data:
        need(str(data["source_hash"])==sha(folder/"source/junction.json"),"목의 좌표가 달라졌습니다.")
        body=t.trunk(ctx,origin.pop(trunk),data,cfg)
        t.footwear(body,setup["footwear"])
        pivots={v["part"]:v["bone"]for v in ctx.plan["gaze"]["eyes"].values()}
        for name in cfg["top_set"]:
            obj=source[name]
            if name in (cfg["parts"]["crown"],cfg["parts"]["ink"]):
                t.graft(ctx,obj,name,body,cfg,data)
            else:
                t.shift(obj,data["offset"])
                t.link(ctx,name,obj,bone=pivots.get(name,ctx.plan["gaze"]["head"]))
        t.unwrap([ctx.objects[n]for n in cfg["top_set"]],cfg["iris_uv"])
        for name,original in cfg["landmarks"].items():
            new=int(data["crown_mapping"][original])
            need(new>=0,"머리 고정점이 잘렸습니다.")
            ctx.pin(name,cfg["parts"]["crown"],new)
