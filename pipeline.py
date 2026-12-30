"""D3D Modeling Process. 이 파일이 있는 폴더를 기준으로만 작업한다."""
import argparse
import subprocess
import sys

sys.dont_write_bytecode = True
from scripts import environment
from scripts.base import job


def parser():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = p.add_subparsers(dest="action", required=True)
    p.add_argument("--version", action="version", version="D3D Modeling Process 1.7")
    from scripts.candidates import cli as candidate_commands
    candidate_commands.arguments(sub)
    sub.add_parser("doctor", help="설치 상태 확인")
    sub.add_parser("shapes", help="일반 사람형의 스타일·체형 조절 목록")
    q = sub.add_parser("render-setup", help="프로젝트 안에 외부 GLB 검수 도구 준비")
    q.add_argument("--offline", help="lut.png와 npm-cache가 들어 있는 오프라인 폴더")
    q = sub.add_parser("inspect-glb", help="기존 인계본을 변경하지 않고 GLB 외관 진단")
    q.add_argument("job")
    q.add_argument("--compare", help="이전 인계 작업 ID 또는 보존한 inspect-0001 진단 ID. 같은 구도로 비교")
    q.add_argument("--settings", help="구형 인계본 진단에만 추가할 부위·접촉·구도 설정 JSON")
    q = sub.add_parser("setup", help="이 폴더에만 Python 이미지 도구 준비")
    q.add_argument("--wheels", help="오프라인 wheel 폴더")
    q = sub.add_parser("init", help="원본을 보존하고 작업지와 계획을 엽니다")
    q.add_argument("name")
    q.add_argument("images", nargs="+")
    from scripts.form.contract import INPUTS
    q.add_argument("--input-kind", choices=INPUTS, action="append",
                   help="illustration 참고 그림 / measured 실측. 전체 한 번 또는 원본별 순서대로 지정")
    q.add_argument("--kind", choices=("character","animal","prop","custom"), default="custom")
    q.add_argument("--style",choices=("neutral","anime","semi_real","realistic"),default="neutral",
                   help="hm08 시작 형태, 신규 사람형에만 지정")
    q.add_argument("--date", help="최초 제작일 YYYYMMDD, 생략하면 현지 오늘")
    q.add_argument("--rig", action=argparse.BooleanOptionalAction, default=None, help="아마추어 필요 여부")
    from scripts.handoff import MODES
    q.add_argument("--handoff", choices=MODES, help="가동 사람형 기본 active · preview는 화면 시범, study는 부분 연구")
    q.add_argument("--handoff-reason", help="연구 또는 화면 시범으로 범위를 지정한 이유")
    q = sub.add_parser("bases", help="동작을 시험한 소체 목록과 체형·표정 조건 조회")
    q.add_argument("--kind", choices=("character", "animal", "prop", "custom"), default="character")
    q.add_argument("--profile", choices=("male", "female", "child"))
    q.add_argument("--face", action="store_true", help="표정 키가 있는 후보만 표시")
    q = sub.add_parser("base", help="원화 등록 전에 독립 소체 사본과 선정 근거를 보관")
    q.add_argument("job")
    q.add_argument("base_id")
    q.add_argument("--reason", required=True)
    q.add_argument("--part", default="BodyBase")
    q = sub.add_parser("reference", help="외부 구조·동작 자료를 열람 근거로 추가")
    q.add_argument("job")
    q.add_argument("ref_id")
    for field in ("url", "license", "observed", "use", "exclude"):
        q.add_argument("--" + field, required=True)
    q = sub.add_parser("check-bases", help="동봉한 BLEND와 GLB를 열어 소체 동작 재시험")
    q.add_argument("ids", nargs="*")
    q = sub.add_parser("strain", help="기존 인계본을 수정하지 않고 두 형식의 국소 변형을 측정")
    q.add_argument("job")
    q.add_argument("--compare", help="동일 조건으로 대조할 이전 작업 폴더명")
    from scripts.cloth import commands
    commands.arguments(sub)
    for name,desc in [
        ("prepare","원화 영역과 마스크 준비, 변경 시 새 차수 생성"),
        ("lock","조형 전 카메라와 입력을 잠급니다"),
        ("status","현재 단계와 보류 이유 확인"),
        ("build","다음 단계 또는 특정 단계의 조립과 실제 렌더"),
        ("audit","점수 대조 전 최종 외관 관찰을 기록합니다"),
        ("review","작성한 review.draft.json 판정 적용"),
        ("publish","검토된 원본을 보관하고 모델 폴더에 최신 결과를 정리"),
        ("collect","검증한 인계본으로 모델 폴더의 사본과 검토 시작 화면을 갱신"),
        ("verify","보관본을 읽기 전용으로 검증"),
    ]:
        q = sub.add_parser(name, help=desc)
        q.add_argument("job", help="작업 ID, models 아래 경로 또는 인계된 모델명")
        if name == "lock":
            q.add_argument("--observed",required=True,help="원화와 마스크 방향·경계의 확인 기록")
        if name in ("build","review"):
            q.add_argument("--stage", help="작업지에 지정한 단계 ID")
        if name == "publish":
            q.add_argument("--video",action="store_true",help="FFmpeg 회전 영상도 만들기")
    return p


def main():
    a = parser().parse_args()
    if sys.version_info < (3,11):
        raise ValueError("일반 Python 3.11 이상이 필요합니다.")
    environment.use_library()
    if a.action == "doctor":
        return environment.doctor()
    if a.action == "render-setup":
        from scripts.appearance.runtime import setup
        setup(a.offline)
        return 0
    if a.action == "setup":
        environment.setup(a.wheels)
        return 0
    if a.action == "cloth-setup":
        from scripts.cloth.runtime import setup
        setup(a.webgpu, a.offline)
        return 0
    if a.action in ("bases", "base", "reference", "check-bases"):
        from scripts.bases import library
        if a.action == "bases":
            return library.listing(a)
        if a.action == "check-bases":
            from scripts.bases.maintenance import recheck
            return recheck(a.ids)
        return (library.choose if a.action == "base" else library.record)(job(a.job), a)
    environment.modules()
    if a.action == "shapes":
        import json
        from scripts.appearance.shape import catalog, PRESETS
        data = catalog()
        print(json.dumps(dict(presets=PRESETS, measures=sorted(k[:-5] for k in data["targets"] if k.endswith("-incr")),
                              topology=data["topology"],license="CC0-1.0"),ensure_ascii=False,indent=2))
        return 0
    if a.action == "cloth-use":
        from scripts.cloth.commands import adopt
        return adopt(job(a.job), a)
    if a.action in ("cloth-test", "cloth-bake"):
        from scripts.cloth.commands import trial
        return trial(a, job(a.job) if a.action == "cloth-bake" else None)
    from scripts.reference import inputs
    from scripts.candidates import policy
    if a.action == "init":
        return policy.initialize(a)
    base = job(a.job)
    if a.action == "candidate":
        from scripts.candidates.commands import run
        return run(base, a)
    if a.action == "inspect-glb":
        from scripts.appearance.run import diagnostic
        return diagnostic(base, a.compare, a.settings)
    if a.action == "strain":
        from scripts.deform.run import diagnostic
        return diagnostic(base, job(a.compare) if a.compare else None)
    has_candidates = policy.enabled(base)
    if a.action in ("collect", "publish", "verify"):
        from scripts.outputs import deliver
        return deliver(base, a, has_candidates)
    if a.action == "prepare":
        return inputs.prepare(base)
    if a.action == "lock":
        return inputs.lock(base, a.observed)
    if has_candidates:
        from scripts.candidates.gates import dispatch
        return dispatch(base, a)
    from scripts import workflow
    if a.action in ("status","verify"):
        return workflow.status(base, final=a.action=="verify")
    if a.action=="audit":
        return workflow.audit(base)
    if a.action in ("build","review"):
        return getattr(workflow, a.action)(base,a.stage)
    return workflow.publish(base, a.video)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, TypeError, KeyError, IndexError, OSError, subprocess.SubprocessError, OverflowError) as exc:
        print("중단 · "+str(exc), file=sys.stderr)
        sys.exit(2)
