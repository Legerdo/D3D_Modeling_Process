"""시험 클립의 굽힘 전후에서 하의·앞섶과 팔·다리의 실제 교차를 빠르게 찾는다."""
import json
import bpy
import numpy as np

from scripts.base import read,need
from tools.geometry.strides import LENGTHS
from .movement_probe import Tests, Clearance, Native, _play, BONES, OBSERVE
from tools.geometry.yoga import marks


def position(x):
    return x[..., [0,2,1]]*[1.,1.,-1.]


def frames():
    focus={name:set(values)for name,values in OBSERVE.items()}
    focus["Walk"].update((5,8,22,26))
    focus["Run"].update(range(0,19,2))
    focus["SitStand"].update(range(16,69,4))
    focus["SitStand"].update(range(49,62,2))
    focus["Jump"].update(range(5,39,3))
    focus["Shuffle"].update(range(3,96,6))
    focus["Yoga"]={f for p in marks()for f in (p["frame"]-1,
             round((p["frame"]+p["start"])*.5)-1,round((p["frame"]+p["end"])*.5)-1)}
    return {k:sorted(v)for k,v in focus.items()}


def diagnosis(ctx, folder, additional=(), *, samples=None):
    spec=read(folder,"clothing.json")
    from scripts.fullbody import roles
    role=roles(ctx.plan,read(folder,"appearance.json"))
    body=role['body_skin']
    crown=role['face_skin']
    stored=json.loads(ctx.rig.get("DrapeWatch","[]"))
    panels=list(dict.fromkeys([*spec["garment"],*stored,*additional]))
    need(set(panels)<=set(ctx.objects) and body not in panels,"하의로 점검할 실제 부품을 지정하세요.")
    rest=Native(ctx.objects)
    rig=ctx.rig
    joints={k:position(np.asarray(rig.matrix_world@rig.data.bones[k].head_local))for k in BONES}
    pose_start,_=_play(rig,ctx.objects,"Yoga")
    scene=bpy.context.scene
    scene.frame_set(int(pose_start),subframe=0.)
    bpy.context.view_layer.update()
    sleeves=json.loads(rig.get("SleeveWatch","{}"))
    geo=Tests(rest,body,panels,joints,sleeves)
    equipment=json.loads(rig.get("EquipmentClearance","[]"))
    guard=Clearance(equipment,rest,contour=json.loads(rig.get("ContourWatch","null")))
    from tools.geometry.stitch import Seams
    seam=Seams(json.loads(rig.get("StitchWatch","[]")),
               {n:len(obj.data.vertices)for n,obj in ctx.objects.items()if obj.type=="MESH"})
    initial={n:rest.surface(n)[0]for n in guard.faces}
    neutral,faces=rest.surface(body)
    from .limb_guard import DraftBands,FittedProfile,segments,compress,first_flags
    bones=segments()
    ids=sorted(set(bones)|{n for n,count in bones.values()})
    def centers():
        dep=rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        return {k:position(np.asarray(dep.matrix_world@dep.pose.bones[k].head))for k in ids}
    skin_names=list(dict.fromkeys((body,crown)))
    ranges={body:(0,len(neutral))}
    combined=neutral
    if body!=crown:
        head,triangles=rest.surface(crown)
        ranges[crown]=(len(neutral),len(head))
        faces=np.vstack((faces,triangles+len(neutral)))
        combined=np.vstack((neutral,head))
    fitted=FittedProfile(combined,faces,centers())
    profile=read(folder,"joints.json")
    bands=DraftBands(profile,body,combined,ranges=ranges)
    table={};widths={}
    def box(x):
        return (np.r_[x.min(0),x.max(0)]*1000.).round(2).tolist()
    selected=frames()
    if equipment:
        from tools.geometry.posture_cloth import balance_frames
        selected["Yoga"]=balance_frames(selected["Yoga"])
    lengths=dict(LENGTHS)
    for row in profile["clips"]:
        label=row["name"]
        if label not in lengths:
            n=lengths[label]=row["samples"]-1
            selected[label]=sorted(set(row.get("images",()))|{0,n//4,n//2,3*n//4,n})
    if samples is not None:
        need(samples and all(n in lengths and ix and all(0<=i<=lengths[n]for i in ix)
                             for n,ix in samples.items()),"검사할 동작 시점이 없습니다.")
        selected=samples
    for key,selection in selected.items():
        start,end=_play(rig,ctx.objects,key)
        need(round(end-start)==lengths[key],"가동 시점 수가 다릅니다.")
        hits={}
        seam.clear()
        stations=[]
        for i in selection:
            scene.frame_set(round(start)+i)
            bpy.context.view_layer.update()
            cached={}
            def points(name):
                if name not in cached:
                    cached[name]=rest.surface(name)[0]
                return cached[name]
            skin=points(body)
            current_skin=skin if body==crown else np.vstack([points(n)for n in skin_names])
            stations.append(dict(frame=i+1,profile=fitted.inspect(current_skin,centers())))
            for title,reading in bands.failures(key,current_skin):
                entry=hits.setdefault("band/"+title,dict(peak=1,frame=i+1,region=[],samples=[],reading=reading))
                entry["samples"].append(i+1)
            for title,coords in geo.folded(skin,locations=True).items():
                amount=len(coords)//2
                if amount:
                    entry=hits.setdefault(title,dict(peak=0,samples=[]))
                    entry["samples"].append(i+1)
                    if amount>entry["peak"]:
                        entry.update(peak=amount,frame=i+1,region=box(neutral[coords].mean(1)),
                                     now=box(skin[coords].mean(1)))
            for name,(f,layer) in geo.sleeves.items():
                pairs=geo.tree(skin,f).overlap(geo.tree(points(name),layer))
                if pairs:
                    entry=hits.setdefault("sleeve/"+name,dict(peak=0,samples=[]))
                    entry["samples"].append(i+1)
                    if len(pairs)>entry["peak"]:
                        coords=f[np.array(pairs)[:,0]]
                        entry.update(peak=len(pairs),frame=i+1,region=box(neutral[coords].mean(1)),
                                     now=box(skin[coords].mean(1)))
            current={n:points(n)for n in guard.faces}
            if seam.names:
                seams={n:points(n)for n in seam.names}
                seam.inspect(seams,i+1)
            for title,coords in guard.test(geo,current,locations=True):
                if not len(coords):
                    continue
                name=title.split("/")[1]
                entry=hits.setdefault(title,dict(peak=0,samples=[]))
                entry["samples"].append(i+1)
                if len(coords)>entry["peak"]:
                    entry.update(peak=len(coords),frame=i+1,region=box(initial[name][coords].mean(1)),
                                 now=box(current[name][coords].mean(1)))
            layers={n:geo.tree(points(n),geo.cloth[n])for n in panels}
            for kind,f in [("lap",geo.seam),("arm",geo.hands)]:
                member=geo.tree(skin,f)
                for name in panels:
                    garment=layers[name]
                    pairs=member.overlap(garment)
                    if not pairs:
                        continue
                    entry=hits.setdefault(kind+"/"+name,dict(peak=0,samples=[]))
                    entry["samples"].append(i+1)
                    if len(pairs)>entry["peak"]:
                        coords=f[np.array(pairs)[:,0]]
                        entry.update(peak=len(pairs),frame=i+1,region=box(neutral[coords].mean(1)),now=box(skin[coords].mean(1)))
        if seam.names and selection:
            for title,peak in seam.outcome()["seams"].items():
                if peak["mm"]>.2:
                    hits["stitch/"+title]=dict(peak=peak["mm"],frame=peak["frame"],
                        samples=[peak["frame"]],region=[],units="mm",pair=peak["pair"])
        widths[key]=compress(stations)
        for segment,problem in first_flags(widths[key]).items():
            thin=problem["thin"]
            stamp=problem["first_escape"] or thin["frame"]
            hits["axis/"+segment]=dict(peak=1,frame=stamp,samples=[stamp],region=[],reading=problem)
        if hits:
            table[key]=hits
    return dict(scope="대표 자세의 편집본 교차와 피부 단면. 전체 프레임과 교환본은 별도로 확인하세요.",
                positions=sum(map(len,selected.values())),panels=panels,sleeves=sleeves,hits=table,limbs=widths)
