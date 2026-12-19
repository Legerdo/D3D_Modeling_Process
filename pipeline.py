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
    sub.add_parser("doctor", help="설치 상태 확인")
    q = sub.add_parser("setup", help="이 폴더에만 Python 이미지 도구 준비")
    q.add_argument("--wheels", help="오프라인 wheel 폴더")
    q = sub.add_parser("init", help="원본을 보존하고 작업지와 계획을 엽니다")
    q.add_argument("name")
    q.add_argument("images", nargs="+")
    q.add_argument("--kind", choices=("character","animal","prop","custom"), default="custom")
    q.add_argument("--date", help="최초 제작일 YYYYMMDD, 생략하면 현지 오늘")
    q.add_argument("--rig", action=argparse.BooleanOptionalAction, default=None, help="아마추어 필요 여부")
    for name,desc in [
        ("prepare","원화 영역과 마스크 준비, 변경 시 새 차수 생성"),
        ("lock","조형 전 카메라와 입력을 잠급니다"),
        ("status","현재 단계와 보류 이유 확인"),
        ("build","다음 단계 또는 특정 단계의 조립과 실제 렌더"),
        ("audit","점수 대조 전 최종 외관 관찰을 기록합니다"),
        ("review","작성한 review.draft.json 판정 적용"),
        ("publish","검토된 편집본과 교환본을 작업 폴더에 인계"),
        ("verify","보관본을 읽기 전용으로 검증"),
    ]:
        q = sub.add_parser(name, help=desc)
        q.add_argument("job", help="models 아래 작업 폴더명 또는 경로")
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
    if a.action == "setup":
        environment.setup(a.wheels)
        return 0
    environment.modules()
    from scripts.reference import inputs
    if a.action == "init":
        return inputs.initialize(a)
    base = job(a.job)
    if a.action == "prepare":
        return inputs.prepare(base)
    if a.action == "lock":
        return inputs.lock(base, a.observed)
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
