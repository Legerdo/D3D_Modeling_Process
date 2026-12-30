"""참조 이미지를 보존하고 새 작업지와 시점별 측정용 마스크를 준비한다."""
from datetime import date, datetime
import json
from pathlib import Path
from shutil import copyfile
import numpy as np
from PIL import Image, ImageOps, ImageDraw
from ..base import ROOT, MODELS, SCHEMA, clock, need, read, safe, title_name, sha, write, hashes, verify_hashes, next_folder
from ..environment import call_blender
from .. import quality
from ..plan import defaults, validate, coverage

EXTENSIONS = {"PNG":("png",),"JPEG":("jpg","jpeg","jfif"),"WEBP":("webp",),
              "BMP":("bmp",),"TIFF":("tif","tiff")}


def picture(path):
    with Image.open(path) as a:
        need(a.format in EXTENSIONS and not getattr(a,"is_animated",False),f"{path.name}은 지원하는 정지 이미지가 아닙니다.")
        return ImageOps.exif_transpose(a).convert("RGBA")


def source_entry(path, i):
    need(path.is_file(), f"이미지를 찾지 못했습니다. {path.name}")
    with Image.open(path) as a:
        fmt=a.format
        suffix=path.suffix[1:].lower()
        need(fmt in EXTENSIONS and suffix in EXTENSIONS[fmt], path.name+"의 실제 형식과 확장자를 확인하세요.")
        original=a.size
        orient=a.getexif().get(274,1)
    size=picture(path).size
    stem="reference" if i==1 else f"reference_{i:02d}"
    return {"path":stem+path.suffix, "format":fmt,"size":list(size),"encoded_size":list(original),
            "exif_orientation":orient,"sha256":sha(path)}


def template(name, fields):
    s=safe(ROOT,"templates/"+name,file=True).read_text("utf8")
    for k,value in fields.items():
        s=s.replace("{{"+k+"}}",str(value))
    return s


def initialize(args):
    name=title_name(args.name)
    need(getattr(args,"style","neutral")=="neutral" or args.kind=="character","체형 스타일은 사람형 전용입니다.")
    day=date.today() if not args.date else datetime.strptime(args.date,"%Y%m%d").date()
    need(not args.date or len(args.date)==8,"날짜는 YYYYMMDD 형식입니다.")
    paths=[Path(n).expanduser().resolve(strict=True) for n in args.images]
    sources=[source_entry(p,i+1) for i,p in enumerate(paths)]
    need(len({v["sha256"] for v in sources})==len(sources),"동일한 원본이 두 번 지정됐습니다.")
    rig=args.rig if args.rig is not None else args.kind in ("character","animal")
    manifest={"version":SCHEMA,"name":name,"date":day.strftime("%Y%m%d"),"kind":args.kind,
              "rig":rig,"sources":sources,"started":clock()}
    if rig:
        from ..deform import contract
        manifest["deformation"] = contract.REV
    from ..appearance import contract as visual
    manifest["appearance"] = visual.REV
    plan=defaults(manifest)
    safe(ROOT,"models").mkdir(exist_ok=True)
    base=name+"_"+manifest["date"]+"_Blender"
    for i in range(1,10000):
        dest=safe(MODELS,base+("" if i==1 else f"_{i:02d}"))
        try:
            dest.mkdir()
            break
        except FileExistsError:
            continue
    else:
        raise ValueError("같은 이름의 작업이 너무 많습니다.")
    for d in ("source","reference","masks","validation","previews","source_analysis"):
        (dest/d).mkdir()
    listing=[]
    for entry,p in zip(sources,paths):
        out=dest/entry["path"]
        copyfile(p,out)
        need(sha(out)==entry["sha256"],"복사 중 원본 변경")
        w,h=entry["size"]
        listing.append(f"| [{out.name}](../{out.name}) | {w} × {h} | {entry['sha256']} |")
        im=picture(out)
        im.thumbnail((1400,1000),Image.Resampling.LANCZOS)
        im.save(dest/"source_analysis"/(out.stem+"_index.png"))
    fields={"name":name,"kind":args.kind,"time":manifest["started"],"rig":"리그 포함" if rig else "고정 모델",
            "references":"\n".join(listing),"stages":" → ".join(s["title"] for s in plan["stages"])}
    write(dest/"reference_manifest.json",manifest)
    write(dest/"source_analysis/registration.json",
          dict(appearance=visual.REV,manifest=sha(dest/"reference_manifest.json")))
    inspect=visual.defaults()
    inspect["style"]=getattr(args,"style","neutral")
    write(dest/visual.FILE, inspect)
    if rig:
        write(dest / contract.FILE, contract.defaults())
    write(dest/"plan.json",plan)
    for file in ("PRODUCTION","PARTS","VALIDATION","REFERENCES"):
        rel=file+".md" if file!="REFERENCES" else "reference/README.md"
        write(dest/rel, template(file+".md", fields))
    print(json.dumps({"job":dest.relative_to(ROOT).as_posix(),"sources":sources,
                      "next":"bases --kind "+args.kind+"로 소체를 검토하고 자료가 없으면 조사해 reference로 남기세요. appearance.json과 docs/APPEARANCE.md도 확인하세요."},ensure_ascii=False,indent=2))
    return 0


def originals(folder):
    manifest=read(folder,"reference_manifest.json")
    registration=safe(folder,"source_analysis/registration.json")
    if registration.exists() or "appearance" in manifest:
        need("appearance" in manifest and read(folder,"source_analysis/registration.json")==
             dict(appearance=manifest["appearance"],manifest=sha(folder/"reference_manifest.json")),
             "최초 등록한 대장과 외관 검사 버전이 다릅니다.")
    checked=set()
    for i,entry in enumerate(manifest["sources"],1):
        p=safe(folder,entry["path"],file=True)
        need(source_entry(p,i)==entry, f"원본 파일 또는 정보 변경 {p.name}")
        need(entry["sha256"] not in checked,"중복된 원화")
        checked.add(entry["sha256"])
    need(checked,"원본이 없습니다.")
    return manifest


def isolate(folder, key, rgba, config):
    """외곽 계측은 정수 이진 마스크다. 흰 천의 내부는 경계 연결 배경에서 제외한다."""
    mode=config["mode"]
    if mode=="alpha":
        need(rgba.getchannel("A").getextrema()[0]<128, key+" 투명 배경이 없습니다. manual 또는 background로 지정하세요.")
        mask=np.asarray(rgba.getchannel("A"))>127
    elif mode=="manual":
        file=safe(folder,"masks/"+key+".png",file=True)
        with Image.open(file) as m:
            need(m.size==rgba.size and m.mode in ("1","L"),key+" 이진 마스크의 모드와 크기 오류")
            a=np.asarray(m.convert("L"))
            need(np.all((a==0)|(a==255)),key+" 마스크에 0과 255만 사용하세요.")
            mask=a>0
    else:
        rgb=config.get("rgb")
        tol=config.get("tolerance")
        need(isinstance(rgb,list) and len(rgb)==3 and all(type(c) is int and 0<=c<=255 for c in rgb)
             and type(tol) is int and 0<=tol<=255,key+" 배경 RGB와 허용차를 지정하세요.")
        data=np.asarray(rgba)
        bg=(np.abs(data[:,:,:3].astype(np.int16)-np.array(rgb,dtype=np.int16)).max(2)<=tol)|(data[:,:,3]<=127)
        # 가장자리의 한 점에서 연결되는 배경만 지워서 흰 옷을 보존한다.
        edge=Image.fromarray(np.pad(bg,1,constant_values=True).astype(np.uint8)).copy()
        ImageDraw.floodfill(edge,(0,0),2)
        mask=(np.asarray(edge)[1:-1,1:-1]!=2)&(data[:,:,3]>127)
    need(mask.any() and not mask.all(),key+" 전경과 배경이 모두 보여야 합니다.")
    return Image.fromarray(mask.astype(np.uint8)*255)


def input_files(folder, manifest, plan):
    from ..bases import library
    from ..deform import contract
    refs=[folder/"reference_manifest.json", folder/"plan.json", *library.assets(folder, plan, require_catalog=True)]
    from .. import handoff
    refs.extend(handoff.preflight(folder, plan))
    refs.extend(contract.frozen(folder, plan))
    if "integration" in plan:
        from ..fullbody import dependencies
        refs.extend(dependencies(folder,plan))
    if "appearance" in plan:
        from ..appearance.contract import frozen
        refs.extend(frozen(folder, plan))
        refs.append(safe(folder,"source_analysis/registration.json",file=True))
    else:
        need(not safe(folder,"appearance.json").exists(), "이전 작업에 외관 설정을 추가할 수 없습니다.")
    refs.extend(folder/src["path"] for src in manifest["sources"])
    refs.extend(folder/"masks"/(v["id"]+".png") for v in plan["views"] if v["mask"]["mode"]=="manual")
    from ..validation.functional import profiles
    joint,cloth=profiles(folder,plan)
    spec={}
    if joint:
        spec=read(folder,joint.name)
        need(spec.get("joints"),"회전할 관절을 지정하세요.")
        refs.append(joint)
    if plan["version"]>=3:
        quality.validate_bones(plan,spec)
    if cloth:
        spec=read(folder,cloth.name)
        need(spec.get("garment") and spec.get("views") and spec.get("poses"),"의상 부품·구도·자세를 지정하세요.")
        need(bool(spec.get("static"))== (not plan["rig"]),"의상의 정적·가동 구분이 리그 계획과 다릅니다.")
        refs.append(cloth)
    return list(dict.fromkeys(refs))


def prepare(folder):
    need(not (folder/"review_lock.json").exists(),"이미 잠긴 작업입니다. 수정은 새 작업 번호에서 진행하세요.")
    manifest=originals(folder)
    plan=validate(manifest,read(folder,"plan.json"))
    for key in ("PRODUCTION.md","PARTS.md","reference/README.md"):
        safe(folder,key,file=True)
    out=next_folder(safe(folder,"source_analysis"),"prep-")
    from .projection import registration
    projection=registration(plan)
    files=input_files(folder,manifest,plan)
    details={}
    if plan["version"]>=3:
        report=out/"alignment.json"
        compare=quality.alignment(plan)
        write(report,compare)
        print("도면 대조",json.dumps(compare,ensure_ascii=False))
        files.append(report)
    for n,src in enumerate(manifest["sources"],1):
        page=picture(folder/src["path"])
        for v in plan["views"]:
            if v["image"]!=n:
                continue
            key=v["id"]
            x,y,w,h=v["crop"]
            rgba=page.crop((x,y,x+w,y+h))
            mask=isolate(folder,key,rgba,v["mask"])
            subject=rgba.copy()
            subject.putalpha(mask)
            for suffix,im in (("",rgba),("_mask",mask),("_subject",subject)):
                path=out/(key+suffix+".png")
                im.save(path)
                files.append(path)
            border=mask.convert("L")
            from PIL import ImageFilter
            a=np.asarray(border.filter(ImageFilter.MaxFilter(3)))
            b=np.asarray(border.filter(ImageFilter.MinFilter(3)))
            display=np.asarray(rgba.convert("RGB")).copy()
            display[a!=b]=[0,195,122]
            path=out/(key+"_outline.png")
            Image.fromarray(display).save(path)
            files.append(path)
            details[key]={"size":[w,h],"bbox":list(mask.getbbox()),"pixels":int(np.count_nonzero(mask))}
    if plan["kind"]=="character":
        from tools.geometry.facial_hair import intake
        facial_hair = intake(plan, out)
        write(out / "facial_hair.json", facial_hair)
        files.append(out / "facial_hair.json")
        print("수염·피부 원화 판독", facial_hair["state"], facial_hair["note"])
    if plan["version"]>=3:
        from ..validation.details import check_reference
        check_reference(plan,out)
    if "form" in plan:
        from ..form.intake import evidence
        notes = evidence(folder, plan, out)
        write(out / "form.json", notes)
        files.append(out / "form.json")
        print("원본별 역할과 가시선 대조", json.dumps(dict(sources=notes["uses"], features=notes["features"],
              conflicts=sum(v["conflict"] for v in notes["limits_60"])), ensure_ascii=False))
        if "common" in notes:
            print("같은 중립점 추정", sum("xyz_m" in v for v in notes["common"]["points"].values()),
                  "자동점 묶음 제외", sum(bool(v["reasons"]) for v in notes["proposals"]),
                  "· 구도별 잔차와 미확인은 form.json 참조")
    for stage in plan["stages"]:
        p=safe(folder,"source/"+stage["id"]+".py")
        if not p.exists():
            write(p,template("stage.py",{"title":stage["id"]}))
    path=out/"prepared.json"
    data={"created":clock(),"path":out.relative_to(folder).as_posix(),"views":details,"projection":projection,
          "inputs":hashes(folder,files),"scope":coverage(plan)}
    write(path,data)
    write(folder/"source_analysis"/"current.json",{"path":data["path"],"sha256":sha(path)},replace=True)
    print(json.dumps({"directory":data["path"],"projection_review":projection["conflicts"],"coverage":data["scope"],
         "next":"각 *_outline.png를 원본과 비교하세요. 문제가 없을 때 lock 명령에 관찰을 기록하세요."},ensure_ascii=False))


def lock(folder, observation=None):
    need(not (folder/"review_lock.json").exists(),"기준이 이미 고정되어 있습니다.")
    manifest=originals(folder)
    plan=validate(manifest,read(folder,"plan.json"))
    ref=read(folder,"source_analysis/current.json")
    prep=safe(folder,ref["path"])
    path=safe(prep,"prepared.json",file=True)
    need(sha(path)==ref["sha256"],"준비 결과 변경")
    p=read(prep,"prepared.json")
    need(p["path"]==ref["path"],"시점 자료 폴더 불일치")
    verify_hashes(folder,p["inputs"])
    from .. import handoff
    handoff.preflight(folder,plan,p["inputs"])
    if "integration" in plan:
        from ..fullbody import dependencies
        need(all(x.relative_to(folder).as_posix() in p["inputs"] for x in dependencies(folder,plan)),
             "통합 원형과 안검·목 연결 기록을 prepare에서 다시 확인하세요.")
    from ..bases import library
    library.frozen(folder, plan, p["inputs"])
    from ..deform import contract
    contract.frozen(folder, plan, p["inputs"])
    if "appearance" in plan:
        from ..appearance.contract import frozen
        frozen(folder, plan, p["inputs"])
    else:
        need(not safe(folder,"appearance.json").exists(), "과거 작업의 외관 설정 불일치")
    need(isinstance(observation,str) and len(observation.strip())>=8,"--observed에 원화·전경·방향을 확인한 내용을 적으세요.")
    out=next_folder(safe(folder,"source_analysis"),"camera-")
    call_blender("lock",folder,out)
    cameras=read(out,"cameras.json")
    need(cameras["meshes"]==0 and cameras["rigs"]==0, "빈 장면에서 등록하세요.")
    need(set(cameras["views"])=={v["id"] for v in plan["views"]},"카메라가 빠졌습니다.")
    from .projection import registration,validate_lock
    projection=registration(plan)
    need(p.get("projection",projection)==projection,"준비 이후 투영 등록이 변경됐습니다.")
    validate_lock(plan,cameras,projection)
    targets=[path,out/"cameras.json",folder/"source_analysis/current.json"]
    token={"version":plan["version"],"locked":clock(),"observation":observation.strip(),"cameras":cameras,"projection":projection,
           "reference":p["path"],"coverage":coverage(plan),
           "inputs":{**p["inputs"],**hashes(folder,targets)}}
    write(folder/"review_lock.json",token)
    print(json.dumps({"locked":len(cameras["views"]),"meshes":0,"rigs":0,
                      "scope":token["coverage"],"file":"review_lock.json"},ensure_ascii=False))
