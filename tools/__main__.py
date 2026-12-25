"""D3D 공용 도구 · 제작과 분리한 복구, 보존, 기하 및 렌더 진단"""

import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
from scripts import environment
from scripts.base import ROOT, safe, load, read
from . import preservation, toolchain


def parser():
    p = argparse.ArgumentParser(prog="python -B -m tools", description=__doc__, allow_abbrev=False)
    commands = p.add_subparsers(dest="command", required=True)

    def add(name, help):
        return commands.add_parser(name, help=help, description=help, allow_abbrev=False)

    q = add("list", "용도·입출력·출처와 실행법 검색")
    q.add_argument("term", nargs="?", default="")
    q = add("check", "공용 파일 등록과 참조 무결성, Git 누락 점검")
    q.add_argument("--require-git", action="store_true", help="Git 작업 트리가 없으면 실패")
    q = add("scan", "로컬 임시 코드·문서 중 새로 검토할 자료 탐색")
    q.add_argument("--models", action="store_true", help="개별 작업의 임시 의존 경로도 보고")
    q = add("setup", "프로젝트 전용 라이브러리와 선택 도구 복구")
    q.add_argument("--wheels", help="오프라인 wheel 폴더")
    q.add_argument("--native", action="store_true", help="C++17 직교 투영 가속 빌드")
    q.add_argument("--fit", action="store_true", help="SciPy 깊이 보간 지원")
    q.add_argument("--rebuild", action="store_true", help="선택한 추가 도구를 새 차수로 재구축")
    q = add("restore", "클론 후 계산·외부 촬영·원단 라이브러리와 공용 기준 자료 일괄 준비")
    q.add_argument("--webgpu", action="store_true", help="원단 GPU 의존성 추가")
    q.add_argument("--offline", help="wheels, renderer, cloth 하위 폴더를 준비한 위치")
    add("doctor", "기본 계산과 선택 모듈의 실제 실행 확인")
    q = add("sources", "공용 소체와 변위 자료, 선택한 원자료의 해시 대조")
    mode = q.add_mutually_exclusive_group()
    mode.add_argument("--cache", help="저장해 둔 원자료 폴더를 대조")
    mode.add_argument("--fetch", action="store_true", help="고정된 원자료를 프로젝트 캐시에 복구")
    q = add("asset", "작업 ID 또는 내장 GLB의 부품·삼각형·표정·리그 목록")
    q.add_argument("asset")
    q = add("sheet", "읽어 둔 행·열 배치에 따라 구도 경계 제안. 계획과 원본을 변경하지 않습니다.")
    q.add_argument("job")
    q.add_argument("--image", type=int, default=1)
    q.add_argument("--columns", type=int, nargs="+", required=True, help="행별로 보이는 구도 수")
    q.add_argument("--rows", type=float, nargs="+", help="예상 행 경계의 상대 위치")
    q.add_argument("--cuts", type=float, nargs="+", help="예상 열 경계의 상대 위치")
    q = add("variants", "인계본의 원래 후보가 목표 영역에서 실제로 다른지 대조")
    q.add_argument("job")
    q.add_argument("--part", default="head")
    q.add_argument("--focus", choices=("selected", "region", "lower_face"), default="selected")
    q.add_argument("--morph", action="append", help="조형 대상 메시에서 실제 GLB 키와 값을 이름=값으로 추가 대조")
    q = add("profile", "원화에 대한 실제 GLB와 선발 후보의 지정 단면 비교")
    q.add_argument("job")
    q.add_argument("--part", required=True)
    q.add_argument(
        "--edge", action="append", required=True, help="구도ID:left 또는 구도ID:right, 여러 번 지정 가능"
    )
    region = q.add_mutually_exclusive_group(required=True)
    region.add_argument("--row", type=int, help="등록한 크롭에서 0부터 시작하는 중심 행")
    region.add_argument("--height-m", type=float, help="월드 Z 높이(m), 수평 촬영만 사용")
    q.add_argument("--radius", type=int, default=0, help="위아래 추가 행 수")
    q.add_argument("--candidate", help="부위 대장의 대상 ID")
    q.add_argument("--compare", help="같은 원화와 카메라의 대조 작업 ID")
    q = add("cage", "편집본 실제 모서리와 GLB 분할점·가중치 대응 점검")
    q.add_argument("job")
    q.add_argument("--part", required=True)
    q.add_argument("--include-map", action="store_true", help="전체 정점 대응과 원본 면·변도 출력")
    q = add("contact", "부품 쌍의 중립·모프·회전·클립 교차와 부호 거리 검사")
    q.add_argument("asset")
    q.add_argument("--parts", nargs=2, required=True)
    q.add_argument("--poses", help="자세 배열 JSON. 생략 시 중립만 확인")
    q = add("transition", "공용 소체의 목 경계 누출과 표정 자기 교차 진단")
    q.add_argument("base")
    q.add_argument("--style", choices=("anime", "semi_real", "realistic", "neutral"), default="anime")
    q.add_argument("--strength", type=float)
    q = add("frames", "정식 외부 렌더러에서 추가 각도·표정·클립 시점만 확인")
    q.add_argument("job")
    q.add_argument("--plan", required=True, help="진단 촬영 계획 JSON")
    q = add("page", "신뢰하는 로컬 HTML의 화면 폭·링크·오프라인 실행 확인")
    q.add_argument("file")
    q.add_argument("--ready", help="준비 완료를 나타내는 CSS 선택자")
    q.add_argument("--key", action="append", default=[], help="확인할 키. 여러 번 지정 가능")
    q.add_argument("--capture", action="store_true", help="진단 화면 저장")
    return p


def doctor():
    info = {"target": toolchain.TARGET, "optional": {}}
    try:
        environment.use_library()
        info["python"] = environment.modules()
        from tools.geometry.projection import raster

        result = raster([[0, 0, 1], [2, 0, 1], [0, 2, 1]], [[0, 1, 2]], 2, 2, backend="numpy")
        info["passed"] = bool(result[1][0, 0] == 0)
    except (ImportError, ValueError, OSError) as exc:
        info.update(passed=False, error=str(exc))
    for name in ("fit", "native"):
        try:
            path = toolchain.selected(name)
            if path is None:
                info["optional"][name] = "not_installed"
            elif name == "fit":
                scipy = toolchain.use_fit()
                from scipy.interpolate import PchipInterpolator

                if float(PchipInterpolator([0.0, 1.0], [1.0, 2.0])(0.5)) != 1.5:
                    raise ValueError("보간 재현 실패")
                info["optional"][name] = scipy.__version__
            else:
                from .geometry.projection import selfcheck

                selfcheck(path)
                info["optional"][name] = "tested"
        except (ImportError, ValueError, OSError, KeyError) as exc:
            info["optional"][name] = {"error": str(exc)}
            info["passed"] = False
    return info


def run(a):
    name = a.command
    if name == "check":
        return preservation.check(a.require_git)
    if name == "scan":
        return preservation.scan(
            [safe(ROOT, k) for k in (".work", "tmp", "output", "runtime", "projects/_checks")],
            read(ROOT, preservation.HISTORY),
            a.models,
        )
    if name == "list":
        return [
            row
            for row in preservation.catalog().values()
            if a.term.casefold() in json.dumps(row, ensure_ascii=False).casefold()
        ]
    if name == "doctor":
        return doctor()
    if name == "setup":
        toolchain.setup(a)
        return None
    if name == "restore":
        toolchain.restore(a)
        return None
    environment.use_library()
    environment.modules()
    if name == "sources":
        return toolchain.sources(a.cache, a.fetch)
    from .review import runner, assets

    if name == "asset":
        return assets.summary(assets.asset_file(a.asset))
    if name == "sheet":
        from .geometry.sheets import propose
        return propose(a.job, a.image, a.columns, a.rows, a.cuts)
    if name == "variants":
        from .review.variants import check
        return check(a.job, a.part, a.focus, a.morph)
    if name == "profile":
        from .geometry.profile import profile

        return profile(
            a.job, a.part, a.edge, a.row, a.radius, target=a.candidate, height_m=a.height_m, baseline=a.compare
        )
    if name == "cage":
        return runner.cage(a.job, a.part, a.include_map)
    if name == "transition":
        return runner.invoke(command=name, base=a.base, style=a.style, strength=a.strength)
    if name == "contact":
        from .review.pose import series

        poses = load(Path(a.poses)) if a.poses else [{"id": "rest"}]
        return runner.invoke(
            command=name, glb=str(assets.asset_file(a.asset)), parts=a.parts, poses=series(poses)
        )
    if name == "frames":
        from .review.frames import frames

        return frames(a.job, load(Path(a.plan)))
    if name == "page":
        from .review.page import check_page

        return check_page(a.file, a.ready, a.key, a.capture)
    raise ValueError("도구 이름을 확인하세요.")


def main():
    try:
        result = run(parser().parse_args())
        if result is not None:
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return int(isinstance(result, dict) and not result.get("passed", True))
    except (
        KeyError,
        IndexError,
        TypeError,
        OSError,
        ValueError,
        ImportError,
        subprocess.SubprocessError,
        OverflowError,
    ) as exc:
        print("도구 중단 · " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
