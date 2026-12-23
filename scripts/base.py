"""상대 경로, 데이터 형식, 해시와 보존 규칙. 외부 패키지는 불러오지 않는다."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
SCHEMA = 3
END = "assembly"


class Problem(ValueError):
    """사용자에게 전달할 수 있는 입력 또는 검증 오류."""


def need(condition, why):
    if not condition:
        raise Problem(why)


def clock():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def token(value, title="식별자"):
    need(isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,47}", value)
         and not reserved(value), f"{title}는 영문자로 시작하는 48자 이내 영문·숫자·_·- 조합이어야 합니다. {value!r}")
    return value


def reserved(s):
    return s.split(".")[0].upper() in {"CON", "AUX", "NUL", "PRN", "CLOCK$", "CONIN$", "CONOUT$",
                                       *(f"{u}{n}" for u in ("COM", "LPT") for n in "0123456789¹²³")}


def title_name(s):
    need(isinstance(s, str) and 0 < len(s) <= 70 and s == s.strip(" .") and
         all(t.isalnum() or t in " _-." for t in s) and not reserved(s),
         "작업명은 문자, 숫자, 공백, 밑줄, 마침표, 하이픈만 쓰며 경로·예약어는 사용할 수 없습니다.")
    return s


def nonempty(text, title):
    need(isinstance(text, str) and text.strip() and not text.lstrip().startswith("<"), title+" 입력이 필요합니다.")
    return text


def finite(v):
    return type(v) in (float, int) and math.isfinite(v)


def vector(v, n, title):
    need(isinstance(v, list) and len(v) == n and all(map(finite, v)), title+f" 숫자 {n}개가 필요합니다.")
    return v


def names(values, title, minimum=0):
    need(isinstance(values, list) and len(values) >= minimum, title+" 목록을 확인하세요.")
    for s in values:
        token(s, title)
    need(len(values) == len(set(x.casefold() for x in values)), title+" 중복")
    return values


def link(path):
    try:
        s = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, "st_file_attributes", 0) & 1024)


def safe(base, rel, *, file=False):
    """데이터 파일에서 받은 경로는 하위 상대 경로만 허용한다. 링크를 따라 쓰지 않는다."""
    base = Path(base)
    need(not link(base), f"연결 경로는 사용할 수 없습니다. {base}")
    need(isinstance(rel, (str, Path)), "상대 경로가 필요합니다.")
    raw = str(rel).replace("\\", "/")
    if base == ROOT:
        # 이전 촬영이 봉인한 모듈 세 곳은 상대 이름도 검증 대상이다.
        # 이 도구들이 요청하는 고정 경로만 해석하며 사용자 파일의 일반 경로는 그대로 둔다.
        routes = {".work/appearance-engine":"runtime/appearance-engine",
                  ".work/appearance":"projects/_checks/appearance",
                  ".work/deformation":"projects/_checks/deformation"}
        if raw in routes:
            raw = routes[raw]
        elif re.fullmatch(r"\.work/appearance/inspect-[0-9]{4,}",raw):
            raw = "projects/_checks/appearance/" + raw.rsplit("/",1)[1]
    need(raw and ":" not in raw and all(c not in ("", ".", "..") and c == c.rstrip(" .") and not c.startswith(" ")
         and not reserved(c) for c in raw.split("/")), f"안전한 상대 경로가 필요합니다. {raw}")
    p = base
    for component in raw.split("/"):
        p = p / component
        need(not link(p), f"링크를 사용할 수 없습니다. {raw}")
    need(p.resolve().is_relative_to(base.resolve()), f"허용된 폴더 밖입니다. {raw}")
    if file:
        need(p.is_file(), f"파일이 없습니다. {p}")
    return p


def model_name(job_id):
    """마지막 날짜만 해석한다. 이름 안의 밑줄·숫자·날짜는 모델명의 일부다."""
    match = re.fullmatch(r"(.+)_([0-9]{8})_Blender(?:_[0-9]{2,4})?", job_id)
    return title_name(match.group(1)) if match else None


def projects():
    """작업별 원본과 승인 기록을 보관하는 영구 위치다."""
    return safe(MODELS.parent, "projects")


def job(arg):
    """단일 ID, 명시한 작업 경로 또는 마지막으로 인계한 모델명을 찾는다."""
    p = Path(arg)
    need(p.parts and ".." not in p.parts and not (p.drive and not p.is_absolute()), "작업 경로 오류")
    if not p.is_absolute():
        p = (MODELS if len(p.parts) == 1 else ROOT) / p
    storage = projects()
    if p.is_relative_to(storage) and p != storage:
        rel = p.relative_to(storage)
        need(len(rel.parts) == 2 and model_name(p.name) == rel.parts[0], "작업 ID 경로가 다릅니다.")
        p = safe(storage, rel)
    else:
        need(p.is_relative_to(MODELS) and p != MODELS, "작업 보관함 안의 경로만 지정하세요.")
        safe(ROOT, MODELS.relative_to(ROOT))
        rel = p.relative_to(MODELS)
        p = safe(MODELS, rel)
        if len(rel.parts) == 1:
            current_root = safe(storage,p.name)
            previous = safe(p,"work")
            if (current_root.is_dir() or previous.is_dir()) and not (p / "plan.json").is_file():
                need(not(current_root.is_dir() and previous.is_dir()), "새 보관함과 이전 work가 함께 있습니다. 작업 ID를 지정하세요.")
                directory = current_root if current_root.is_dir() else previous
                need(safe(directory,"current.json").is_file(), "아직 인계본이 없습니다. init에서 받은 작업 ID를 지정하세요.")
                key = read(directory,"current.json")["job"]
                need(model_name(key) == p.name and Path(key).name == key, "최신 인계 작업 ID 불일치")
                p = safe(directory,key)
            else:
                paths = [p]
                name = model_name(p.name)
                if name:
                    paths.extend((safe(storage, f"{name}/{p.name}"),
                                  safe(MODELS, f"{name}/work/{p.name}"),
                                  safe(MODELS, f"legacy_work/{p.name}")))
                found = [x for x in paths if x.is_dir()]
                need(len(found) <= 1, "같은 ID가 여러 위치에 있습니다. 명시한 작업 경로를 사용하세요.")
                if found:
                    p = found[0]
        else:
            valid = (len(rel.parts) == 3 and rel.parts[1] == "work" and model_name(p.name) == rel.parts[0])
            legacy = len(rel.parts) == 2 and rel.parts[0] == "legacy_work" and model_name(p.name)
            need(valid or legacy, "등록된 모델 작업 폴더만 지정하세요.")
    need(p.is_dir(), f"작업 폴더가 없습니다. {p}")
    return p


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def digest(data):
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()


def _unique(pairs):
    v = {}
    for k, x in pairs:
        need(k not in v, f"중복된 JSON 키 {k}")
        v[k] = x
    return v


def load(path):
    need(not link(path), f"링크는 입력이 될 수 없습니다. {path}")
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique,
                      parse_constant=lambda v: nonempty("", f"비정상 숫자 {v}"))


def read(base, rel):
    return load(safe(base, rel, file=True))


def write(path, data, *, replace=False):
    """기본은 새 파일만 쓴다. 프로그램이 관리하는 최신 포인터만 교체할 수 있다."""
    path = Path(path)
    need(path.is_relative_to(ROOT), f"저장은 프로젝트 안에서만 가능합니다. {path}")
    path = safe(ROOT, path.relative_to(ROOT))
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    if not payload.endswith("\n"):
        payload += "\n"
    if replace:
        nextfile = path.with_name(path.name+".new")
        with nextfile.open("x", encoding="utf8", newline="\n") as f:
            f.write(payload)
        os.replace(nextfile, path)
    else:
        with path.open("x", encoding="utf8", newline="\n") as f:
            f.write(payload)


def hashes(base, paths):
    return {p.relative_to(base).as_posix(): sha(safe(base, p.relative_to(base), file=True))
            for p in sorted(set(paths))}


def verify_hashes(base, values):
    need(isinstance(values, dict) and values, "확인할 파일 목록이 없습니다.")
    for name, expected in values.items():
        need(sha(safe(base, name, file=True)) == expected, f"등록 뒤 변경된 파일 {name}")


def next_folder(parent, prefix):
    safe(ROOT, parent.relative_to(ROOT))
    parent.mkdir(exist_ok=True, parents=True)
    for n in range(1, 10000):
        p = safe(parent, prefix+f"{n:04d}")
        try:
            p.mkdir()
            return p
        except FileExistsError:
            pass
    raise Problem("작업 차수가 너무 많습니다.")
