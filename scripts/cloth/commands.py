"""솔버 결과와 별도 시험본을 시간·구조·관통 기준으로 확인한다."""
import json
import re
import subprocess

from ..base import ROOT, safe, read, write, sha, need, nonempty, next_folder, hashes, digest, verify_hashes, token
from ..deform.run import run_blender
from . import runtime


def arguments(sub):
    setup = sub.add_parser("cloth-setup", help="선택형 NeDO Cloth를 프로젝트 안에만 준비")
    setup.add_argument("--webgpu", action="store_true")
    setup.add_argument("--offline", help="고정 파일과 선택 wheel이 있는 로컬 폴더")
    adopt = sub.add_parser("cloth-use", help="검토한 계산본을 재계산 없이 새 원단 캐시로 보관")
    adopt.add_argument("job")
    adopt.add_argument("run", help="계산 차수. 예: bake-0001")
    adopt.add_argument("--save-as", required=True, help="source 아래에 쓸 새 이름")
    for name in ("cloth-test", "cloth-bake"):
        cmd = sub.add_parser(name, help="시험용 원단으로 계산·재생 확인" if name == "cloth-test" else "작업의 대리 원단을 시험")
        cmd.add_argument("--device", choices=("webgpu", "cpu"), default="cpu")
        cmd.add_argument("--video", action="store_true", help="검수 MP4도 생성")
        if name == "cloth-bake":
            cmd.add_argument("job")
            cmd.add_argument("--recipe", default="cloth.json", help="작업 안의 설정 파일")
            cmd.add_argument("--save-as", help="검증을 통과한 결과만 source 아래에 새 이름으로 고정")
        else:
            cmd.add_argument("--frames", type=int, default=25)


def extract(folder, recipe, out):
    from .data import options, read_input, save_input
    cfg = read(folder, recipe)
    common = {"version", "options"}
    need(isinstance(cfg, dict) and type(cfg.get("version")) is int and cfg["version"] == 1, "의상 시험 형식은 1입니다.")
    opts = cfg.get("options", {})
    need(isinstance(opts, dict), "의상 options 형식 확인")
    settings = options(**opts)
    if "input" in cfg:
        need(cfg.keys() - common == {"input"}, "입력 배열과 장면 설정을 혼합하지 마세요.")
        source = safe(folder, cfg["input"], file=True)
        need(source.suffix == ".npz", "원단 자료는 NPZ만 허용합니다.")
        write(out/"source.json", dict(job=folder.name, file=cfg["input"], sha256=sha(source), recipe=cfg, settings=recipe))
        save_input(out/"input.npz", **read_input(source))
    else:
        fields = {"source", "cloth", "pins", "colliders", "frames", "fps"}
        need(cfg.keys() - common - {"action"} == fields, "원단 프로파일의 필수 항목을 확인하세요.")
        source = safe(folder, cfg["source"], file=True)
        need(source.suffix.lower() == ".blend", "별도의 대리면 BLEND를 지정하세요.")
        a, b = cfg["frames"]
        need(type(a) is type(b) is int and 0 <= a < b <= 1048574 and type(cfg["fps"]) is int
             and 1 <= cfg["fps"] <= 240, "프레임 또는 속도 오류")
        nonempty(cfg["cloth"], "천 메시 이름")
        if "action" in cfg:
            nonempty(cfg["action"], "리그 동작 이름")
        colliders = cfg["colliders"]
        need(isinstance(colliders, list) and colliders and all(isinstance(x, str) and x.strip() for x in colliders)
             and len(set(colliders)) == len(colliders) and cfg["cloth"] not in colliders, "충돌체를 확인하세요.")
        need(isinstance(cfg["pins"], (list, str)) and cfg["pins"], "고정점 목록이나 그룹을 지정하세요.")
        write(out/"extraction.json", cfg)
        write(out/"source.json", dict(job=folder.name, file=cfg["source"], sha256=sha(source), recipe=cfg, settings=recipe))
        run_blender("cloth/blender_io.py", ["extract", out.relative_to(ROOT).as_posix()], out/"extract.log", source)
    need(sha(source) == read(out, "source.json")["sha256"], "추출 중 입력이 바뀌었습니다.")
    return settings


def preview(out, video):
    result = read(out, "result.json")
    need(result["source"] == sha(out/"input.npz") and result["sha256"] == sha(out/"cloth.npz"),
         "해석기 입출력 변경")
    need(result["steps"] == (result["frames"] - 1) * result["options"]["substeps"], "계산 표본 누락")
    for mode in ("preview", "native", "glb"):
        print("옷감", mode, flush=True)
        args = [mode, out.relative_to(ROOT).as_posix()]
        if mode == "native" and video:
            args.append("video")
        run_blender("cloth/blender_io.py", args, out / (mode + ".log"),
                    out / "preview.blend" if mode == "native" else None)
    if video:
        subprocess.run(["ffmpeg","-loglevel","error","-n","-framerate",str(result["fps"]),
                        "-i",str(out/"frames/%04d.png"),"-pix_fmt","yuv420p","-movflags","+faststart",
                        str(out/"preview.mp4")], cwd=ROOT, check=True)
    checks = {k: read(out, k+".json") for k in ("native","glb")}
    passed = all(v["passed"] and v["frames"] == result["frames"] for v in checks.values())
    if not read(out, "source.json").get("job"):
        passed &= result["max_free_mm"] > 2.
    proof = {"passed": passed, "checks":checks, "engine":digest(runtime.lock()),
             "files": hashes(out, [p for p in out.iterdir() if p.is_file() and p.suffix != ".log"])}
    write(out/"verification.json", proof)
    verify_hashes(out, read(out,"verification.json")["files"])
    return proof


def save_cache(folder, out, name):
    """검증을 마친 별도 원단만 명시적으로 채택한다. 기성품과 이전 차수는 덮어쓰지 않는다."""
    import numpy as np
    proof = read(out, "verification.json")
    need(proof["passed"] is True and proof["engine"] == digest(runtime.lock()), "미검증 원단")
    required = {"source.json","input.npz","options.json","result.json","cloth.npz",
                "preview.blend","preview.glb","native.json","glb.json","morphs.json"}
    need(required <= proof["files"].keys(), "필수 근거가 없는 원단 차수")
    verify_hashes(out, proof["files"])
    source = read(out, "source.json")
    need(source.get("job") == folder.name and not (folder/"delivery.json").exists(),
         "해당 작업의 인계 전 결과만 채택할 수 있습니다.")
    need(sha(safe(folder, source["file"], file=True)) == source["sha256"] and
         read(folder, source["settings"]) == source["recipe"], "원단 또는 설정이 계산 이후 변경됐습니다.")
    path = safe(folder, "source/" + token(name) + ".drape.npz")
    info = read(out, "result.json")
    need(info["sha256"] == proof["files"]["cloth.npz"] and info["source"] == proof["files"]["input.npz"],
         "원단 계산 해시 불일치")
    for mode in ("native","glb"):
        check = read(out, mode + ".json")
        need(check == proof["checks"][mode] and check["passed"] and check["frames"] == info["frames"]
             and not check["garment_body"] and not check["self_contact"] and check["max_error_mm"] < .05,
             "원단 재생 검사를 통과하지 않았습니다.")
    with np.load(out / "input.npz", allow_pickle=False) as sample, np.load(out / "cloth.npz", allow_pickle=False) as packet:
        with path.open("xb") as f:
            np.savez_compressed(f, positions=packet["positions"], triangles=packet["triangles"],
                                guide=sample["guide"], fps=packet["fps"], engine=proof["engine"],
                                backend=info["backend"], proof=sha(out/"verification.json"),
                                result=info["sha256"], source=source["sha256"])
    print("선택한 원단 보정", path.relative_to(ROOT))


def adopt(folder, args):
    need(re.fullmatch(r"bake-[0-9]{4}", args.run), "원단 계산 차수 이름을 확인하세요.")
    out = safe(ROOT, "projects/_checks/cloth/" + args.run)
    save_cache(folder, out, args.save_as)


def trial(args, folder=None):
    from .data import options, example
    if folder and args.save_as:
        target = safe(folder, "source/" + token(args.save_as) + ".drape.npz")
        need(target.parent.is_dir() and not target.exists() and not (folder/"delivery.json").exists(),
             "인계 전 작업의 source에서 새 캐시 이름을 지정하세요.")
    runtime.selected(args.device == "webgpu")
    out = next_folder(safe(ROOT, "projects/_checks/cloth"), "bake-" if folder else "test-")
    print("결과 위치", out, flush=True)
    if folder is None:
        example(out / "input.npz", args.frames)
        settings = options()
        write(out / "source.json", {"fixture": "pinned_sheet", "frames": args.frames})
    else:
        settings = extract(folder, args.recipe, out)
    write(out / "options.json", settings)
    result = runtime.solve(out, args.device)
    proof = preview(out, args.video)
    if folder and args.save_as and proof["passed"]:
        save_cache(folder, out, args.save_as)
    print(json.dumps({k:result[k] for k in ("backend","seconds","fps","frames","vertices","max_pin_mm","max_free_mm")}
                     | {"passed":proof["passed"],"replay":proof["checks"]}, ensure_ascii=False, indent=2))
    return 0 if proof["passed"] else 1
