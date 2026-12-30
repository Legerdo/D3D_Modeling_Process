"""공용 안구 두 개만으로 편집·GLB 재수입·Khronos·오프라인 화면을 함께 검사한다."""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import environment
from scripts.base import ROOT, next_folder, read, safe, sha, write

environment.use_library()
from scripts.appearance import contract, run, display
from scripts.form import contract as form
from scripts.gaze import contract as gaze
from scripts.gaze.evidence import summarize


def fixture(facial=False):
    cfg = contract.defaults()
    cfg.update(size=320, face=dict(center_m=[0.,0.,0.],span_m=.158), face_parts=["MaskL","MaskR"])
    g = gaze.defaults()
    g.update(head="Pivot", limits_deg=dict(left=16, right=13, up=9, down=7), skin=["MaskL","MaskR"], lids={})
    skin = form.defaults(["illustration"])
    skin["expressions"] = {"blink":{},"smile":{},"open":{}}
    joints = {}
    for k, name, x in [("L","Star",.035),("R","Port",-.035)]:
        eye = g["eyes"][k]
        eye.update(bone=name, part="Ball"+k, iris_xz_m=[x,0.])
        g["lids"]["Mask"+k] = {k:dict(blink=["Quarter","Half","Near","Close"], up="Rise", down="Fall")}
        skin["expressions"]["blink"]["Mask"+k] = ["Close"]
        skin["expressions"]["smile"]["Mask"+k] = ["Warm"]
        skin["expressions"]["open"]["Mask"+k] = ["Part"]
        joints[name] = dict(mode="rigid",witness=["Ball"+k],
                            axes=[dict(vector=[0,0,1],limit=[-16,13]),dict(vector=[1,0,0],limit=[-9,7])])
    parts = [dict(id=k,group="Portrait",role="검사 부품") for k in sorted(gaze.required(g))]
    if facial:
        import face_fixture
        face_fixture.register(skin,g,parts,cfg)
    cfg["base_parts"] = [p["id"] for p in parts]
    plan = dict(name="GazeFixture",kind="character",wardrobe=True,rig=True,views=[],
                stages=[dict(id="head",parts=parts), dict(id="body",parts=[]),
                        dict(id="hair",parts=[dict(id="Fringe",group="Hair",role="장착 간섭 표본")]),
                        dict(id="assembly",parts=[])],
                form=skin, candidates={"face":True}, gaze=g)
    return plan, cfg, dict(joints=joints, aliases={})



def verify_viewer(file):
    """실제 오프라인 브라우저에서 시선·각도·폐안과 첫 재생 프레임을 확인한다."""
    from scripts.appearance import runtime
    engine,_=runtime.selected()
    js=r"""
const [engine,browser,url]=process.argv.slice(1);
const {chromium}=require(require("node:path").join(engine,"node_modules","playwright-core"));
(async()=>{
  const b=await chromium.launch({executablePath:browser,headless:true,args:['--enable-webgl','--disable-background-networking']});
  try{
    const p=await b.newPage({offline:true,viewport:{width:1100,height:720}});
    const errors=[];
    p.on("pageerror",e=>errors.push(String(e)));
    await p.goto(url);
    await p.waitForFunction(()=>['ready','failed'].includes(document.body.dataset.state),null,{timeout:18000});
    if(await p.locator('body').getAttribute('data-state')!=='ready')throw Error(await p.locator('#error').innerText());
    for(const btn of await p.locator('[data-aim]').all())await btn.click();
    await p.locator('[data-yaw="90"]').click();
    await p.locator('#blink').evaluate(el=>{el.value=1;el.dispatchEvent(new Event("input"))});
    await p.waitForFunction(()=>document.getElementById('bb').textContent==='100%');
    const ok=await p.evaluate(()=>{
      if(state.x!==13 || state.y!==-7 || state.yaw!==90)return false;
      const before=JSON.stringify(parts.map(p=>controls(p)));
      for(const side of [-1,1,0]){
        document.querySelector('[data-side="'+side+'"]').click();
        draw(performance.now());
        if(state.side!==side || $("profile").hidden!==!side || $("oblique").hidden!==!side)return false;
        if(side && (!$("profile").textContent.endsWith(side*90+"°") ||
                    !$("oblique").textContent.endsWith(side*45+"°")))return false;
        if(before!==JSON.stringify(parts.map(p=>controls(p)))||state.yaw!==90)return false;
      }
      // 이전 RAF 시각보다 클릭 시각이 큰 실제 브라우저 경계 조건.
      start=performance.now();
      draw(start-1);
      if(state.x!==0 || state.y!==0)return false;
      draw(start+820);
      if(!facial && state.x!==-16)return false;
      if(facial){
        if(state.y!==9*.625 || meta.mouth?.span<=.02 || $("mouthZoom").hidden)return false;
        stop();
        $("preset").value="wink"; $("preset").onchange();
        if(state.shutR!==1||state.shutL!==0||state.open!==.2)return false;
        $("mouthZoom").click();draw(performance.now());
        const lip=parts.find(p=>p.name==="Slot");
        if(state.frame!==3||controls(lip)[0]!==.2)return false;
        $("mouthRest").click();draw(performance.now());
        if(controls(lip).some(v=>v!==0)||state.shutR!==1)return false;
        $("mouthRest").click();
        $("preset").value="talkU";$("preset").onchange();draw(performance.now());
        if(!$("poseGuide").textContent.includes("오므림"))return false;
        for(const level of [0,.5,1]){
          document.querySelector('[data-wide="'+level+'"]').click();
          draw(performance.now());
          if(state.open!==1||state.thrust!==1||state.corner!==level||state.smile!==0)return false;
        }
        start=performance.now();
      }
      draw(start+820*14);
      return start===null && state.blink===0 && gl.getError()===0;
    });
    if(!ok||errors.length)throw Error("시선 조작·재생 실패 "+errors.join('|'));
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run(["node","-e",js,str(engine),str(runtime.browser()),file.as_uri()],
                   env=runtime.clean_env(),cwd=ROOT,check=True,timeout=90)


def check_transfer(asset, frames):
    """모델은 그대로 유지하고 GLB의 JSON 공백만 늘려 분할 읽기 전후를 비교한다."""
    import struct
    from scripts.appearance import runtime

    raw = asset.read_bytes()
    assert raw[:4] == b"glTF" and raw[16:20] == b"JSON"
    n, = struct.unpack_from("<I",raw,12)
    pad = 8 * 1024 * 1024
    padded = (raw[:8] + struct.pack("<II",len(raw)+pad,n+pad)
              + raw[16:20+n] + b" "*pad + raw[20+n:])
    original = [next(r for r in frames["shots"] if r["category"]==k) for k in ("face","gaze")]
    with TemporaryDirectory(dir=asset.parent,prefix="transfer-") as folder:
        dest = Path(folder)
        enlarged = dest/"repeat.glb"
        enlarged.write_bytes(padded)
        out = runtime.invoke(dict(action="capture",asset=str(enlarged),hash=sha(enlarged),
                                  size=frames["size"],dest=str(dest),shots=original,verify_accessors=[]))
        assert not out["validation"]["issues"]["numErrors"]
        assert out["environment_id"]==frames["environment"]
        for first, second in zip(original,out["frames"],strict=True):
            for key in ("id","projection","view","sha256"):
                assert first[key]==second[key],(first["id"],key)


def check(home, facial=False):
    head, cfg, joints = fixture(facial)
    write(home/"plan.json", head)
    write(home/"joints.json", joints)
    write(home/"clothing.json", dict(poses=[],seams=[],allowed_contacts=[]))
    write(home/"appearance.json", cfg)
    command = [environment.blender(),"-b","--factory-startup","--disable-autoexec","-t","3",
               "--python-exit-code","55","-P",str(ROOT/"tests/gaze_blender.py"),"--",str(home)]
    subprocess.run(command, cwd=ROOT, check=True, timeout=180)
    asset = home/"asset.glb"
    result = run.run(home,head,home/"candidate.blend",asset,home,cfg,diagnostic=True)
    display.board(home, None, head)
    assert result["passed"], result["flags"][:4]
    assert result["gaze"]["samples"] == 98 and result["gaze"]["shots"] == 20
    assert result["gaze"]["eyes"]["L"]["up_mm"] > .8
    block = result["gaze"]["combined"]
    assert block["worn_photos"] == (15 if facial else 9) and block["nearby"] == ["Fringe"]
    assert block["samples"] == (86 if facial else 50)
    if facial:
        assert block["oral"]==dict(samples=19,cuts=[],manual=[],passed=True)
        assert block["limited_presets"]["talkU"]==["pucker"] and block["lip_pairs"]=="mapped"
    assert not block["missing"] and block["passed"]
    folder = home/"appearance"
    verify_viewer(folder/"gaze.html")
    frames = read(folder,"views.json")
    if facial:
        check_transfer(asset, frames)
    blink = next(s for s in frames["shots"] if s["id"]=="blink_50_pbr")
    assert all(sum(w)==1. and w[1]==1. for w in blink["weights"].values())
    assert "gaze.html" in (home/"inspection.html").read_text("utf8")
    assert {p.name for p in run.files(home)} >= {"gaze.json","gaze.html"}
    out = read(folder, "gaze.json")
    assert not any(v["visible"] for r in out["rows"] if r["input"][2]==1.
                   for eye in r["eyes"].values() for v in eye["views"].values())
    mixed = out["combined"]["rows"]
    assert any(r["id"] == "wear_up" and any(c["added"] and "Fringe" in c["parts"] for c in r["contacts"])
               for r in mixed), "올려보며 처음 닿는 앞머리 대조 실패"
    assert any(r["id"]=="smile_shut" and r["input"][-1]==1. for r in mixed)
    assert len([f for f in run.files(home) if f.parent.name=="worn_gaze"])==block["worn_photos"]
    if facial:
        assert all(len(r["lips"])==1 and len(r["brows"])==2 for r in mixed)
        assert any(r["id"]=="between_laugh_talkA" and r["lips"][0]["center_mm"]>4. for r in mixed)
        assert all(r["brows"]["R"]["part"]=="ArcB" for r in mixed)
        assert min(r["brows"]["L"]["minimum_mm"] for r in mixed) > 0.
    # 정면 중립만 확인했거나 극단 가림 근거가 사라진 자료로는 통과할 수 없다.
    missing = dict(out,rows=[r for r in out["rows"] if r["input"] != [-16,9,1.]])
    write(folder/"gaze.json",missing,replace=True)
    try:
        summarize(folder, sha(asset), head["gaze"], frames)
    except ValueError as e:
        assert "표본" in str(e)
    else:
        raise AssertionError("극단 폐안 누락을 판별하지 못함")
    finally:
        write(folder/"gaze.json",out,replace=True)
    print(json.dumps(dict(gaze=result["gaze"], folder=home.relative_to(ROOT).as_posix()),ensure_ascii=False))


if __name__ == "__main__":
    facial = "--face" in sys.argv[1:]
    if "--keep" in sys.argv[1:]:
        check(next_folder(safe(ROOT,"projects/_checks/gaze"),"run-"),facial)
    else:
        base = safe(ROOT,"runtime/transient")
        base.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(dir=base,prefix="gaze-") as folder:
            check(Path(folder),facial)
