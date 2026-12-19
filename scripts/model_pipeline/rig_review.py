"""저장한 편집본과 교환본의 관절·옷감 검사를 별도 프로세스에서 실행하고 대조한다."""
import argparse,hashlib,json,struct,os,shutil,subprocess,sys
from datetime import datetime
from pathlib import Path

HOME=Path(__file__).resolve().parent


def expect(ok,message):
    if not ok:raise ValueError(message)


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()


def load(path):
    return json.loads(path.read_text("utf-8-sig"))


def validate_evidence(out,files):
    records={}
    for name,mark in files:
        p=(out/name).resolve(strict=True)
        expect(p.is_relative_to(out.resolve()) and p.is_file() and name not in records,
               "증거 경로 중복 또는 폴더 이탈 "+name)
        expect(p.suffix==".png" and digest(p)==mark,"관찰 이미지가 바뀌었습니다. "+name)
        records[name]=mark
    return records


def inspect_joint(folder,mode,path,profile):
    conf=load(profile)
    result=load(folder/(mode+".json"))
    expect(result["source"]==digest(path) and result["profile"]==digest(profile) and result["target"]==mode,"관절 검사 입력 변경")
    expected=[(b,axis) for b,spec in conf["joints"].items() for axis in spec["axes"]]
    expect(len(expected)==len(result["axes"]) and expected,"관절·축 목록 누락")
    expect(result["bones"]==len(conf["joints"]) and conf.get("exceptions",{})==result["listed_exceptions"],"뼈 개수·제외 목록 불일치")
    failed=[];poses=0;flags=0;shots=set()
    for (name,spec),axis in zip(expected,result["axes"]):
        expect(axis["bone"]==name and axis["id"]==spec["id"] and axis["limit"]==spec["limit"],"회전축 또는 한계 변경")
        samples=axis["samples"]
        expect([s["input"] for s in samples]==spec["sample"],"가동 시험 표본 누락")
        poses+=len(samples)
        for i,s in enumerate(samples):
            expect(set(s["bands"])==set(conf["joints"][name].get("bands",[])),"단면 일부 누락")
            if s["input"] in spec.get("images",[]):
                shots.add(f"{axis['id']}_{i}")
            if s["flags"]:flags+=1
        if not axis["passed"] or any(s["flags"] for s in samples):failed.append(axis["id"])
    expect(len(result["clips"])==len(conf.get("clips",[])),"동작 시험 누락")
    clips={}
    for spec,clip in zip(conf.get("clips",[]),result["clips"]):
        n=len(clip["sequence"])
        expect(clip["id"]==spec["id"] and n>=2 and n==spec.get("samples",n),"동작 검사 시점 불일치")
        for i,r in enumerate(clip["sequence"]):
            expect(r["index"]==i and set(r["bands"])==set(spec.get("bands",conf.get("bands",{}))),"동작 프레임 또는 표본 누락")
            if i in spec.get("images",[]):
                for j in range(len(spec["views"])):shots.add(f"{clip['id']}_{j}_{i}")
        bad=sum(bool(s["flags"]) for s in clip["sequence"])
        clips[clip["id"]]=dict(samples=n,failures=bad,passed=not bad and clip["passed"])
    found=validate_evidence(folder,result["images"])
    expect(set(found)=={mode+"_shots/"+k+".png" for k in shots},"요구한 관절 확대 이미지가 없습니다.")
    expect(all(j["mode"]!="skin" for j in conf["joints"].values()) or shots,
           "연성 관절에는 기준과 가동 자세의 확대 이미지를 지정하세요.")
    good=result["passed"] and not failed and all(c["passed"] for c in clips.values())
    return dict(bones=result["bones"],axes=len(expected),poses=poses,failed_axes=failed,flagged_poses=flags,
                clips=clips,shots=len(shots),max_match_mm=result["correspondence_max_mm"],passed=good)


def inspect_clothing(folder,mode,path,plan):
    conf=load(plan)
    data=load(folder/(mode+"_coverage.json"))
    expect(data["source"]==digest(path) and data["config"]==digest(plan) and data["mode"]==mode,"의상 검사 입력 변경")
    poses={a["id"] for a in conf["poses"]};views={v["id"] for v in conf["views"]}
    expect(set(data["shots"])==poses and views and poses,"의상 구도·동작 누락")
    expected={mode+"_coverage/"+p+"__"+v+"__"+layer+".png" for p in poses for v in views for layer in ("worn","clear","cloth","ids")}
    files=validate_evidence(folder,data["evidence"].items())
    expect(set(files)==expected,"의상 촬영 누락")
    stats={"poses":len(poses),"views":len(views),"images":len(files),"failed":[],"min_coverage":1.0,
           "max_exposed_pixels":0,"contact_pairs":0,"missing_edges":0,"open_rays":0}
    for k,rec in data["shots"].items():
        expect(set(rec["views"])==views and len(rec["sections"])==len(conf.get("rings",[])) and
               len(rec["joins"])==(len(conf.get("seams",[])) if mode=="native" else 0),"의상 점검 항목 미완료")
        stats["contact_pairs"]+=len(rec["contacts"])
        stats["open_rays"]+=sum(len(r["missed_deg"]) for r in rec["sections"])
        stats["missing_edges"]=max(stats["missing_edges"],sum(r["missing"] for r in rec["joins"]))
        ok=not rec["contacts"] and all(r["passed"] for r in rec["sections"]+rec["joins"])
        for v,q in rec["views"].items():
            stats["min_coverage"]=min(stats["min_coverage"],q["coverage"])
            stats["max_exposed_pixels"]=max(stats["max_exposed_pixels"],q["exposed"])
            ok=ok and q["passed"] and q["exposed"]==0 and q["cloth"]/q["pixels"]>=q["minimum"]
        if not ok:stats["failed"].append(k)
    stats["passed"]=data["passed"] and not stats["failed"]
    return stats


def check_tracks(path,profile):
    # 잠그지 않은 동작을 파일 안에 남겨 두고 재생까지 통과로 보고하지 않는다.
    with path.open("rb") as f:
        header=f.read(20)
        expect(len(header)==20,"교환 파일의 헤더 누락")
        tag,ver,num,size,kind=struct.unpack("<4sIII4s",header)
        expect(tag==b"glTF" and ver==2 and num==path.stat().st_size and 0<size<num and kind==b"JSON",
               "교환 파일의 형식 오류")
        doc=json.loads(f.read(size))
    names=[track.get("name") for track in doc.get("animations",[])]
    planned=[clip.get("glb",clip.get("name")) for clip in profile.get("clips",[])]
    expect(len(set(names))==len(names)==len(planned) and set(names)==set(planned),
           "교환본과 재생 검사 동작 목록이 다릅니다. "+str(names))


def assess(blend,glb,profile,garments,folder):
    expect(profile or garments,"관절 또는 의상 검사를 지정하세요.")
    files=dict(blend=blend,glb=glb,joints=profile,clothing=garments)
    report={"inputs":{k:digest(p) for k,p in files.items() if p},"passed":True}
    if profile:
        check_tracks(glb,load(profile))
        correspondence=load(folder/"correspondence.json")
        expect(correspondence["profile"]==digest(profile),"단면 대응표가 다릅니다.")
        expect(set(correspondence["heads"])==set(load(profile)["joints"]),"단면 대응표에 관절 누락")
    for key,p in [("native",blend),("glb",glb)]:
        report[key]=q={}
        if profile:q["joints"]=inspect_joint(folder,key,p,profile)
        if garments:q["clothing"]=inspect_clothing(folder,key,p,garments)
        if not all(v["passed"] for v in q.values()):report["passed"]=False
    return report

def run(blender,blend,glb,profile,garments,folder):
    expect(profile or garments,"검사 내용이 비어 있습니다.")
    for p in (blend,glb,profile,garments):
        if p is not None:expect(p.is_file(),"입력 파일을 찾지 못했습니다. "+str(p))
    folder.mkdir(parents=True,exist_ok=False)
    jobs=[]
    if profile:jobs.append(("joint_probe",profile))
    if garments:jobs.append(("clothing_probe",garments))
    env=dict(os.environ)
    for key in ("PYTHONPATH","PYTHONHOME","PYTHONSTARTUP"):env.pop(key,None)
    for name,settings in jobs:
        for mode in ("native","glb"):
            cmd=[str(blender),"-b","--factory-startup","--disable-autoexec"]
            if mode=="native":cmd.append(str(blend.resolve()))
            cmd+=["--python-exit-code","1","-P",str(HOME/(name+".py")),"--",mode,str(settings.resolve()),str(folder.resolve())]
            if mode=="glb":cmd.append(str(glb.resolve()))
            print(name,mode,flush=True)
            log=folder/(mode+"_"+name+".log")
            with log.open("xb") as f:
                res=subprocess.run(cmd,cwd=folder,env=env,stdout=f,stderr=subprocess.STDOUT)
            if res.returncode:
                tail=log.read_text("utf8",errors="replace").splitlines()[-16:]
                raise ValueError("시험 실패 "+str(log)+"\n"+"\n".join(tail))
    data=assess(blend,glb,profile,garments,folder)
    out=dict(created=datetime.now().astimezone().isoformat(timespec="seconds"),**data)
    (folder/"result.json").write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+"\n","utf8")
    return data


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("blend","glb","out"):parser.add_argument("--"+k,required=True,type=Path)
    parser.add_argument("--blender",default=os.environ.get("D3D_BLENDER") or shutil.which("blender"))
    parser.add_argument("--verify-existing",action="store_true",help="재촬영 없이 원래 결과와 증거를 확인합니다.")
    parser.add_argument("--profile",type=Path)
    parser.add_argument("--garments",type=Path)
    args=parser.parse_args()
    if not args.blender and not args.verify_existing:parser.error("--blender 경로를 지정하세요.")
    try:
        if args.verify_existing:
            result=assess(args.blend,args.glb,args.profile,args.garments,args.out)
            saved=load(args.out/"result.json")
            saved.pop("created")
            expect(result==saved,"저장한 결과와 원자료가 다릅니다.")
        else:
            result=run(args.blender,args.blend,args.glb,args.profile,args.garments,args.out)
    except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
        print("검사 불충분",exc,file=sys.stderr)
        return 2
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result["passed"] else 1


if __name__=="__main__":raise SystemExit(main())
