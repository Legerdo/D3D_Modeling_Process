"""마지막으로 승인한 착장에 해당 작업의 조립 코드를 적용하는 격리된 배경 장면."""
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import bpy
from scripts.base import ROOT, need, read, safe, sha, job
from scripts.blender.assembly import Assembly
from scripts.model_pipeline.joint_probe import Probe
from scripts.validation.functional import ClipSlots


def build_preview(folder, path, out, *, panels=None):
    plan=read(folder,"plan.json")
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    bpy.context.preferences.filepaths.save_version=0
    scene=bpy.context.scene
    ctx=Assembly(plan,"assembly",existing=True)
    ctx.pins=json.loads(scene["d3d_points"])
    spec=importlib.util.spec_from_file_location("part_assembly",safe(folder,"source/assembly.py",file=True))
    module=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=module
    spec.loader.exec_module(module)
    # 편집본을 바로 열어 보는 진단도 정식 선발에서 고정한 소체 구조와 같은 조건으로 비교한다.
    from scripts.candidates.surface import structure
    from scripts.fullbody import body
    name=body(folder)
    actor=ctx.objects[name]
    mesh=actor.data
    binding=dict(bones=[b.name for b in ctx.rig.data.bones],initial_groups=len(actor.vertex_groups),
                 initial_keys=len(mesh.shape_keys.key_blocks) if mesh.shape_keys else 0)
    before=structure(actor,ctx.rig,**binding)
    module.build(ctx)
    bpy.context.view_layer.update()
    need(actor==ctx.objects[name] and before==structure(actor,ctx.rig,**binding),
         "조립이 선발한 소체의 위상·본·가중치·표정 구성을 변경했습니다. 소체 등록에서 수정하고 재선발하세요.")
    rig=ctx.rig
    home=out/"candidate.blend"
    asset=out/"exchange/asset.glb"
    need(rig and bpy.app.background,"리그가 있는 전신 작업만 지원합니다.")
    if panels is not None:
        from tools.review.drape_probe import diagnosis
        return diagnosis(ctx,folder,panels)
    (out/"exchange").mkdir(exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(home),copy=True,compress=False)
    if hasattr(module,"pose"):
        module.pose(ctx,"rest")
    scene.frame_set(1)
    bpy.ops.object.select_all(action="DESELECT")
    for ob in ctx.objects.values():
        if ob.data.shape_keys:
            for block in ob.data.shape_keys.key_blocks[1:]:
                block.value=0.
        ob.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active=rig
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(filepath=str(asset),export_format="GLB",use_selection=True,
        export_cameras=False,export_lights=False,export_extras=True,export_yup=True,export_skins=True,
        export_influence_nb=4,export_def_bones=False,export_morph=True,export_apply=False,
        export_normals=True,export_texcoords=True,export_animations=True,
        export_vertex_color="ACTIVE",export_materials="EXPORT")
    return dict(asset=sha(asset),native=sha(home))


class ProbeWithoutPictures(ClipSlots,Probe):
    """같은 회전량·단면·가중치·복귀를 측정한다. 정식 촬영만 조립 단계에 남긴다."""
    def shoot(self, description, code):
        return None


def test_profiles(mode, folder, out):
    profile=safe(folder,"joints.json",file=True)
    asset=out/("candidate.blend" if mode=="native" else "exchange/asset.glb")
    if mode=="native":
        bpy.ops.wm.open_mainfile(filepath=str(asset),load_ui=False,use_scripts=False)
    probe=ProbeWithoutPictures(mode,profile,out,asset)
    failed=[]
    poses=0
    def inspect(source, name, row, stamp):
        problem={k:{x:round(v[x],5)for x in ("area_min","width_min","volume_ratio")}
                 for k,v in row["bands"].items() if v["flags"]}
        return dict(type=source,name=name,at=stamp,flags=row["flags"],bands=problem)
    neutral=probe.violations(probe.monitor())
    axes=probe.manual()
    for axis in axes:
        poses+=len(axis["samples"])
        if not axis["passed"]:
            bad=[x for x in axis["samples"] if x["flags"]]
            failed.append(inspect("axis",axis["bone"],bad[0],bad[0]["input"]) if bad else
                          dict(type="axis",name=axis["bone"],flags=["return"]))
    count=0
    # 본만 동작한 경우와 같은 액션의 보정까지 재생한 경우를 모두 확인한다.
    bound=probe.animated_keys
    for source,bindings in (("rig",[]),("clip",bound)):
        probe.animated_keys=bindings
        for contract in probe.profile["clips"]:
            clip=probe.clip(contract)
            if source=="clip":count+=len(clip["sequence"])
            bad=[x for x in clip["sequence"] if x["flags"]]
            groups={}
            for row in bad:
                marker=tuple(row["flags"]),tuple(sorted(k for k,v in row["bands"].items() if v["flags"]))
                groups.setdefault(marker,[]).append(row)
            for rows in groups.values():
                first=rows[0]
                failed.append(dict(count=len(rows),**inspect(source,clip["id"],first,first["index"]+1)))
    # 축을 하나씩 돌리는 검사는 동작 전용 모프가 적용되지 않는 별개 조건이다.
    # 정식 조립과 같은 부품쌍으로 새로 열되, 동일한 단독축 자세끼리 표면을 공유한다.
    from tools.review.fit_batch import evaluate
    (out/"checks").mkdir(exist_ok=True)
    if mode=="native":
        bpy.ops.wm.open_mainfile(filepath=str(asset),load_ui=False,use_scripts=False)
    batches=evaluate(mode,folder,out)
    details=read(out,"checks/"+mode+"_fit.json")["items"]
    failures=[]
    for group,rows in details.items():
        for item in rows:
            hits={k:v for k,v in item["intersections"].items()if v}
            blockage=any(item.get("path",{}).values())
            if hits or blockage:
                failures.append(dict(group=group,pose=item["pose"],cross=hits,passage=item.get("path")))
    return dict(passed=not (failed or neutral or failures),poses=poses,frames=count,failed=failed,neutral=neutral,
                fits=len(details),fit_poses=sum(len(rows)for rows in details.values()),fit_errors=failures,batches=batches)


def main():
    action,jid,_,dirname,*opts=sys.argv[sys.argv.index("--")+1:]
    folder=job(jid)
    out=Path(dirname).resolve(strict=True)
    need(bpy.app.background and out.parent==safe(ROOT,"runtime/transient").resolve()
         and out.name.startswith("pose-"),"격리한 임시 작업 폴더가 필요합니다.")
    if action=="hips":
        from scripts.candidates.worker import compose
        from tools.review.hip_draft import check
        draft=compose("head",True)[0]
        result=check(draft,folder,opts[0])
    elif action in ('assemble','folds'):
        src=Path(opts[0]).resolve(strict=True)
        need(src.is_relative_to(folder) and src.name=="candidate.blend","확인할 선행 장면 경로 오류")
        result=build_preview(folder,src,out,panels=opts[1:] if action=='folds' else None)
    else:
        need(action in ("native_check","glb_check"),"알 수 없는 검사 형식")
        result=test_profiles(action.split("_")[0],folder,out)
    (out/(action+".json")).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding="utf8")


if __name__=="__main__":
    main()
