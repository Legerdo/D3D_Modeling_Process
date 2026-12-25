"""검토가 끝난 form_smoke 시편의 사본만 사용해 재개·인계 시 거절 사유를 시험한다."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
from base_smoke import setup
from scripts.base import ROOT, link, need, read, safe, sha


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def trial(original):
    source = safe(ROOT, original.absolute().relative_to(ROOT))
    need(ROOT / "projects/_checks" in source.parents and source.parent.name == "FormFixture",
         "격리된 기술 시편 경로가 필요합니다.")
    need(not any(link(p) for p in source.rglob("*")), "시험 사본은 연결 파일을 허용하지 않습니다.")
    need(read(source,"plan.json")["name"] == "FormFixture", "지정한 계측기 시편만 검증합니다.")
    root = setup()
    job = root / "models" / source.name
    shutil.copytree(source, job)
    stages = job / read(job,"delivery.json")["exchange"]
    stage = stages.parent
    archive = job / "candidates/head"
    reg = read(archive, "registry.json")
    selected = reg["rounds"][-1]
    d = archive / selected["round"]
    capture = stage / "capture.json"
    params = (sys.executable, "-B", str(root / "pipeline.py"), "verify", job.name)

    def run():
        return subprocess.run(params, cwd=root.parent, capture_output=True, encoding="utf8",
                              errors="replace", timeout=240)

    def verify():
        r = run()
        need(r.returncode == 0 and json.loads(r.stdout)["published"], "정상 시편이 아닙니다. " + (r.stdout+r.stderr)[-500:])

    def reject(title, edits, message):
        before = {}
        try:
            for f, content in edits.items():
                path = safe(job, f.relative_to(job), file=True)
                before[path] = path.read_bytes()
                path.write_bytes(content)
            r = run()
            text = r.stdout + r.stderr
            need(r.returncode in (1,2) and message in text, title + "이 다른 사유로 끝났습니다. " + text[-500:])
            print("거절 확인", title, flush=True)
        finally:
            for f, content in before.items():
                f.write_bytes(content)

    def changed_capture(rel, data):
        rec = read(stage, capture.name)
        rec["files"][rel] = sha256(data).hexdigest()
        return {stage/rel:data, capture:encode(rec)}

    verify()
    p = read(job,"plan.json")
    p["form"]["sources"][0] = "measured"
    reject("원본 역할 변경", {job/"plan.json":encode(p)}, "원본의 참고·실측")
    p = read(job,"plan.json")
    del p["form"]
    reject("신규 계약 제거", {job/"plan.json":encode(p)}, "조형 계약")
    reject("마감 원좌표 훼손", {stage/"finish.npz":b"damaged"}, "등록 뒤 변경된 파일 finish.npz")
    reject("판독 쌍 파일 변경", {d/"pairs.json":b"{}"}, "등록 뒤 변경된 파일 pairs.json")
    path = d / f"decision-{len(selected['decisions']):04d}.json"
    for mode in ["누락", "잘못된 선택"]:
        history = read(archive, "registry.json")
        evt = read(d, path.name)
        if mode == "누락":
            del evt["qualification"]["pairs"]["2/4"]
            reason = "여섯 쌍"
        else:
            # 원형을 포함한 네 안도 전체 선발 규칙을 따른다. 대장 안의 미채택안이 있으면 먼저 쓴다.
            ids = read(d, "request.json")["recipes"]
            evt["id"] = next((k for k in ids if k not in evt["qualification"]["finalists"]), "cand_99")
            reason = "최초 판독"
        history["rounds"][-1]["decisions"][-1] = sha256(encode(evt)).hexdigest()
        reject("판정 재해시 " + mode, {path:encode(evt), archive/"registry.json":encode(history)}, reason)
    view = read(stage,"appearance/views.json")
    pic = next(v for v in view["shots"] if v["id"] == "face_body_060")
    pic["weights"] = {}
    reject("소체 키 제거", changed_capture("appearance/views.json", encode(view)), "카메라·표시 부품·표정·시점 불일치")
    view = read(stage,"appearance/views.json")
    pic = next(v for v in view["shots"] if v["id"] == "face_body_060")
    for row in pic["actual_weights"].values():
        if 1 in row:
            row[row.index(1)] = 0
            break
    reject("렌더러의 실제 소체 값 변경", changed_capture("appearance/views.json", encode(view)), "재생 기록 변경")
    outcome = read(stage,"appearance/result.json")
    outcome["form"]["closures"][0]["max_mm"] += 1.
    reject("입술 간격 결과 변경", changed_capture("appearance/result.json", encode(outcome)), "외관 검사 종합 결과 변경")
    if outcome["form"].get("refinement", {}).get("isolation"):
        view = read(stage,"appearance/views.json")
        expected = next(s for s in view["shots"] if s["id"] == "oral_skin_045")
        expected["nodes"] = expected["visible"] = next(
            s["nodes"] for s in view["shots"] if s["id"] == "oral_rim_045")
        reject("피부 분리 사진을 받침 포함 목록으로 바꿈",
               changed_capture("appearance/views.json",encode(view)), "카메라·표시 부품")
        outcome = read(stage,"appearance/result.json")
        outcome["form"]["refinement"]["regions"][0]["samples"][0]["max_mm"] += 4.
        reject("영역별 가동량 재해시",changed_capture("appearance/result.json",encode(outcome)), "외관 검사 종합 결과 변경")
        outcome = read(stage,"appearance/result.json")
        outcome["form"]["refinement"]["isolation"][0]["changed_px"] += 1
        reject("구강 대조값 재해시",changed_capture("appearance/result.json",encode(outcome)), "외관 검사 종합 결과 변경")
        seam = read(stage,"appearance/seams.json")
        del seam["glb"]["samples"][0]["shape"]
        reject("가동 고리 누락",changed_capture("appearance/seams.json",encode(seam)), "가동 중 단면 기록 누락")
        seam = read(stage,"appearance/seams.json")
        seam["native"]["samples"][0]["checks"][0]["reach"][0]["purpose"] = "touch"
        reject("최소 이격을 접촉으로 바꿈",changed_capture("appearance/seams.json",encode(seam)), "접촉 의미 또는 분할점")
        pairs = read(d,"pairs.json")
        pairs["contours"]["cand_02"]["roll"] += .1
        sealed = read(d,"seal.json")
        sealed["pairs.json"] = sha256(encode(pairs)).hexdigest()
        history = read(archive,"registry.json")
        history["rounds"][-1]["seal"] = sha256(encode(sealed)).hexdigest()
        observed = read(d,"observation.json")
        observed["seal"] = history["rounds"][-1]["seal"]
        history["rounds"][-1]["observed"]["observation.json"] = sha256(encode(observed)).hexdigest()
        reject("재봉인한 후보 기울기 변경",
               {d/"pairs.json":encode(pairs),d/"seal.json":encode(sealed),d/"observation.json":encode(observed),
                archive/"registry.json":encode(history)}, "후보 단면과 입 옆 투영")
    verify()
    print("원본과 분리한 시편의 전후 verify 통과", sha(source/"delivery.json")[:12], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path, help="검토를 마친 시험 사본의 FormFixture 작업 폴더")
    trial(parser.parse_args().job)
