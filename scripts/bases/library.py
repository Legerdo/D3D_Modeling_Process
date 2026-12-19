"""읽기 전용 소체 목록과 작업별 동결 사본. 이 경로에서는 네트워크를 사용하지 않는다."""
import json
import shutil
from urllib.parse import urlsplit

from scripts.base import (ROOT, clock, hashes, need, nonempty, read, safe, sha,
                          token, verify_hashes, write)

AREA = "reference/d3d-topology"
SELECTED = AREA + "/selection.json"
SURFACE = AREA + "/base.blend"
FILES = {"base.blend", "base.glb", "wireframe.jpg", "probe.json"}


def passed(report):
    return (not report["section_warnings"] and report["max_drift_mm"] < .05
            and all(r["crossings"] and not any(r["crossings"].values())
                    for r in (report["native"], report["glb"])))


def catalog():
    root = safe(ROOT, "bases")
    data = read(root, "registry.json")
    profiles = read(root, "profiles.json")
    sources = read(root, "sources.json")
    need(data["version"] == 1 and set(data["models"]) == set(profiles), "소체 목록과 체형 불일치")
    need(set(data["shared"]) == {"profiles.json", "sources.json", "tuning.json", "gallery.jpg",
                                 "expressions.jpg", "hands.jpg"}, "소체 공통 파일 목록 오류")
    verify_hashes(root, data["shared"])
    for key, files in data["models"].items():
        folder = safe(root, token(key, "소체 ID"))
        need(set(files) == FILES, key + " 소체 구성 불일치")
        verify_hashes(folder, files)
        profile = profiles[key]
        source = sources[profile["family"]]
        report = read(folder, "probe.json")
        need(source["license"] == "CC0-1.0" and report["id"] == key and passed(report),
             key + " 배포 근거나 검사 기록을 확인하세요.")
        info = report["native"]
        yield {"id": key, **profile, "license": source["license"], "origin": source["origin"],
               "page": source["page"], "license_source": source["license_source"],
               "revision": source["revision_path"].split("/")[2],
               "sha256": files["base.blend"], "probe_sha256": files["probe.json"],
               **{k: info[k] for k in ("vertices", "faces", "triangles", "bones", "keys", "topology", "height_m")}}


def listing(args):
    found = []
    for item in catalog():
        if (args.kind != "character" or (args.profile and args.profile != item["profile"])
                or (args.face and not item["keys"])):
            continue
        key = item["id"]
        found.append({k: item[k] for k in ("id", "label", "family", "license", "triangles", "bones", "keys")}
                     | {"preview": f"bases/{key}/wireframe.jpg"})
    next_step = ("외형과 용도에 맞으면 base 명령으로 선정하세요. 실제 조형 후 다시 검사합니다." if found else
                 "일치하는 소체가 없습니다. 대상의 가동 구조를 조사하고 reference 명령으로 근거를 남기세요.")
    print(json.dumps({"models": found, "next": next_step}, ensure_ascii=False, indent=2))


def editable(folder):
    need(not safe(folder, "review_lock.json").exists(), "잠긴 작업에는 추가할 수 없습니다.")
    manifest = read(folder, "reference_manifest.json")
    need(manifest["version"] == 3, "3형식 신규 작업에만 등록할 수 있습니다.")
    return manifest


def choose(folder, args):
    need(editable(folder)["kind"] == "character", "사람형 작업에서만 인체 소체를 선택하세요.")
    key = token(args.base_id)
    choices = {item["id"]: item for item in catalog()}
    need(key in choices, "미등록 소체입니다. bases 목록에서 선택하세요.")
    item = choices[key]
    selection = {"model": item, "part": token(args.part), "reason": nonempty(args.reason, "선정 이유"),
                 "selected": clock()}
    dest = safe(folder, SURFACE)
    need(not safe(folder, SELECTED).exists() and not dest.exists(), "선정 기록·소체 사본을 덮어쓰지 않습니다.")
    source = safe(ROOT, f"bases/{key}/base.blend", file=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as src, dest.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    need(sha(dest) == item["sha256"], "소체 복사 중 원본 변경")
    write(safe(folder, SELECTED), selection)
    print(f"{key} · {SELECTED} · head 단계에 {args.part} 부품을 선언하세요. docs/BASES.md 참조")


def check_ref(entry):
    token(entry["id"])
    url = nonempty(entry["url"], "출처 링크")
    parts = urlsplit(url)
    need(parts.scheme == "https" and parts.hostname and not parts.username and not parts.password
         and not any(c.isspace() for c in url), "공개 HTTPS 출처를 사용하세요.")
    need(entry["mode"] == "reference", "외부 자료는 열람 근거로만 기록합니다.")
    for field in ("observed", "use", "exclude", "license", "recorded"):
        nonempty(entry[field], field)


def record(folder, args):
    editable(folder)
    entry = dict(id=token(args.ref_id), mode="reference", recorded=clock(), url=args.url,
                 observed=args.observed, use=args.use, exclude=args.exclude, license=args.license)
    check_ref(entry)
    path = safe(folder, AREA + "/" + entry["id"] + ".ref.json")
    write(path, entry)
    print(path.relative_to(folder).as_posix())


def assets(folder, plan, *, require_catalog=False):
    if plan["version"] < 3:
        return []
    directory = safe(folder, AREA)
    if not directory.exists():
        return []
    need(directory.is_dir(), "소체 등록 폴더가 잘못됐습니다.")
    files = []
    for path in sorted(directory.glob("*.ref.json")):
        entry = read(directory, path.name)
        check_ref(entry)
        need(path.name == entry["id"] + ".ref.json", "참조 ID와 파일명 불일치")
        files.append(path)
    if safe(folder, SELECTED).exists() or safe(folder, SURFACE).exists():
        selected = read(folder, SELECTED)
        nonempty(selected["reason"], "선정 이유")
        model = selected["model"]
        token(model["id"])
        token(selected["part"])
        if require_catalog:
            need(model in list(catalog()), "선정 기록이 승인된 소체 목록과 다릅니다.")
        body = safe(folder, SURFACE, file=True)
        need(plan["kind"] == "character" and selected["part"] in
             {p["id"] for p in plan["stages"][0]["parts"]}, "소체를 head 단계의 부품으로 선언하세요.")
        need(model["license"] == "CC0-1.0" and model["sha256"] == sha(body), "소체 사본과 선정 기록 불일치")
        files.extend((safe(folder, SELECTED, file=True), body))
    need(set(directory.iterdir()) == set(files), "등록 폴더에 확인되지 않은 항목이 있습니다.")
    return files


def frozen(folder, plan, inputs):
    if plan["version"] >= 3:
        expected = {k: v for k, v in inputs.items() if k.startswith(AREA + "/")}
        need(hashes(folder, assets(folder, plan)) == expected, "참조·소체 목록이 달라졌습니다. 준비 기록을 확인하세요.")
