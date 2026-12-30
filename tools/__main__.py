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
    q = add("gaze", "내장 GLB 또는 인계 작업에서 안구의 회전·가림·폐안과 실제 조작을 대조")
    q.add_argument("asset")
    q.add_argument("--settings", help="단독 GLB는 plan.json 또는 가동 안구 JSON을 지정합니다.")
    q = add("refresh-files","검토 폴더를 옮길 수 없을 때 기존 승인 사본을 파일별로 대조")
    q.add_argument("job")
    q.add_argument("--apply",action="store_true", help="바뀐 파일과 최신 대장 갱신")
    q.add_argument("--retire-copies",action="store_true",
                   help="새 인계에 없는 Review 사본 중 대장이 일치하고 이전 원본이 남은 파일만 함께 교체")
    q = add("video-workspace", "검증된 현재 회전 영상의 임시 제작본 대조")
    q.add_argument("job")
    q.add_argument("--apply",action="store_true", help="인계한 영상의 임시 재촬영만 제거")
    q = add("lineup", "전신 동작 확인을 마친 모델 검토실을 한 페이지에서 열기")
    q.add_argument("--bands",action="store_true",help="모프 포함 단면이 없는 이전 인계도 한 모델씩 재생해 함께 표시")
    q.add_argument("--faces",action="store_true",help="각 인계의 실제 17구도 얼굴을 같은 표정으로 나란히 대조")
    q.add_argument("--models",nargs="+",metavar="폴더",help="이름을 지정한 모델만 순서대로 비교하고 Selected.html에 기록")
    q.add_argument("--trials",nargs="+",metavar="작업ID/r0001",help="최신 모델 대신 명시한 독립 검토만 대조")
    q = add("film", "검증한 전신 동작과 가동 표정으로 짧은 무음 영상을 추가")
    q.add_argument("job")
    q = add("motion-frames","원래 구도에서 잘린 동작만 같은 시점의 전신 범위로 독립 대조")
    q.add_argument("job")
    q = add("ensemble", "인계한 40초 영상의 전신과 얼굴을 같은 시점에서 나란히 재생")
    q.add_argument("--models", nargs="+", required=True, metavar="폴더", help="왼쪽부터 2~7명")
    q.add_argument("--name", default="Ensemble", help="비교 폴더의 새 파일 이름. 확장자는 제외")
    q = add("greeting-eyes","인사의 실제 표정 키와 양쪽 홍채의 중심과 둘레를 프레임마다 판독")
    q.add_argument("job")
    q = add("face-turn","중립 얼굴을 착장·소체로 나란히 전회전 촬영")
    q.add_argument("job")
    q = add("face-sweep","인계 GLB의 안와·볼·윗입술 옆·아래턱 곡선을 표정과 좌우 각도별로 측정")
    q.add_argument("job")
    q.add_argument("--summary",action="store_true",help="부위별 재확인 각도 요약")
    q = add("face-sections","실제 교환본의 눈 아래·볼·턱을 양 사선의 수평 단면으로 대조")
    q.add_argument("job")
    q = add("body-publish","승인된 가동 전신을 작업지에 인계하고 검토판 완성 후 한 번만 수집")
    q.add_argument("job")
    q.add_argument("--video",action="store_true",help="기본 회전 영상도 작업지에서 준비")
    q = add("body-check","두상 파생망과 전신 연결, 안검·복원·의상 역할과 내보내기 예산 확인")
    q.add_argument("job")
    q.add_argument("--final",action="store_true",help="인계 GLB의 목·안구 외곽·실제 저장량도 확인")
    q = add("delivery-trial","기존 인계를 바꾸지 않고 실제 동작·손·영상까지 새 검토판에서 확인")
    q.add_argument("job")
    q.add_argument("--resume",metavar="r0001",help="같은 두 파일의 미완료 검토만 재개")
    q = add("delivery-check","가동 전신의 인계 파일, 검토판과 영상의 대응을 읽기 전용으로 검사")
    q.add_argument("job")
    q.add_argument("--trial",metavar="r0001",help="독립 검토판 번호")
    q = add("sole-check","발목 기준 밑창 가림과 피부 노출을 검사한다. 기존 자료는 유지한다.")
    q.add_argument("job")
    q.add_argument("--shoe",action="append",help="밑면을 가리는 신발 부품 ID. 여러 부품이면 반복")
    q.add_argument("--pose",nargs=2,action="append",metavar=("동작명","프레임"),help="중립 외에 확인할 24 fps 저장 동작, 1부터 시작")
    q.add_argument("--pitch-mm",type=float,default=1.,help="밑면 광선 간격(mm)")
    q = add("evidence","같은 색과 각도에서 화소가 완전히 같은 의상 사진을 원본 링크와 함께 묶기")
    q.add_argument("job")
    q.add_argument("--stage",default="assembly")
    q.add_argument("--save",action="store_true",help="작업 폴더에 대응표와 판독 화면 저장")
    q = add("camera-check","등록 투영, 작업 탭과 실제 촬영 행렬 대조")
    q.add_argument("job")
    q.add_argument("--details",action="store_true",help="시점별 거리, 높이, 렌즈와 배율")
    q = add("movement-between", "지정한 두 부품을 편집본과 GLB의 프레임 사이에서도 검사")
    q.add_argument("job")
    q.add_argument("--test", action="append", nargs=5, required=True,
                   metavar=("동작", "시작", "끝", "부품1", "부품2"))
    q.add_argument("--steps", type=int, default=4, choices=[2, 4, 8])
    q = add("movement-bands","편집본과 GLB를 전체 모프와 함께 재생하며 등록한 피부 단면 대조")
    q.add_argument("job")
    q = add("movement-check", "승인 착장에서 관절과 일반 동작·요가의 실제 교환을 사전 점검")
    q.add_argument("job")
    q.add_argument("--hip-reference",help="후보 생성 전, 같은 인물의 이전 인계 ID에서 밑창을 읽어 허벅지 단면 예측")
    q.add_argument("--folds",action="store_true",help="대표 자세의 의상 교차와 피부 단면 먼저 확인")
    q.add_argument("--panel",action="append",default=[],help="하의와 함께 확인할 추가 겉단")
    q = add("movement", "현재 인계의 전신 동작·요가와 관절 및 옷감 재생을 대조")
    q.add_argument("job",help="작업 ID")
    q.add_argument("--before",help="같은 인물·원화·동작의 직전 작업 ID로 관절 전후표 추가")
    q.add_argument("--origin-portrait",action="store_true",help="독립 파생 작업에서 입력 지문이 같은 선행 전신의 얼굴을 동일 카메라로 촬영")
    q.add_argument("--ribbon",help="안면 대조와 같은 작업에서 별도 재단한 허리 리본의 부품명")
    q.add_argument("--lid-before",help="안와 외곽 감기만 수정하기 직전의 인계 번호")
    q.add_argument("--earlier-depth",action="store_true",help="볼 수정 전부터 눈꺼풀 수정 직전까지 폭·턱 고정을 별도로 재검사")
    q.add_argument("--check-socket",action="store_true",help="별도 안와 윤곽의 깊이와 눈매·입·턱 고정 확인")
    q.add_argument("--keep-width",action="store_true",help="두 인계의 피부 정점별 좌우·높이와 턱선 고정 검증")
    q.add_argument("--face-before",help="같은 원화·눈을 사용한 인계 번호 또는 이 작업의 앞선 조립 차수")
    q = add("gaze-batch", "작업 ID 또는 GLB·설정 대장을 한 모델씩 순차 검사")
    q.add_argument("manifest")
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
    if name == "refresh-files":
        from .review.refresh import refresh
        return refresh(a.job,a.apply,retire=a.retire_copies)
    if name == "video-workspace":
        from .review.video_workspace import clean_video
        return clean_video(a.job,a.apply)
    if name == "lineup":
        if a.trials:
            if a.models or a.bands or a.faces:
                raise ValueError("독립 검토와 현재 인계 목록을 구분하세요.")
            from .review.trial_lineup import create
            return create(a.trials)
        from .review.lineup import create
        return create(bands=a.bands,faces=a.faces,models=a.models)
    if name == "film":
        from .review.film import attach
        return attach(a.job)
    if name == "motion-frames":
        from .review.motion_frames import run as frames_for_motion
        return frames_for_motion(a.job)
    if name == "ensemble":
        from .review.ensemble import create
        return create(a.models,a.name)
    if name == "greeting-eyes":
        from .review.iris_track import current
        return current(a.job)
    if name == "face-turn":
        from .review.face_turn import export
        return export(a.job)
    if name == "face-sweep":
        from .review.face_sweep import current,summary as face_summary
        ledger=current(a.job)
        return face_summary(ledger) if a.summary else ledger
    if name == "face-sections":
        from .review.face_section import current
        return current(a.job)
    if name == "body-publish":
        from .review.integration import prepare_delivery
        return prepare_delivery(a.job,video=a.video)
    if name == "body-check":
        from .review.integration import preflight
        return preflight(a.job,final=a.final)
    if name in ("delivery-trial","delivery-check"):
        from .review import delivery_trial
        if name=="delivery-check":
            return delivery_trial.check(a.job,a.trial)
        return delivery_trial.run(a.job,a.resume)
    if name == "sole-check":
        from .review.sole_coverage import check
        return check(a.job,shoes=a.shoe,poses=[(k,int(v)) for k,v in a.pose or []],pitch=a.pitch_mm)
    if name == "evidence":
        from .review.evidence import open_review
        return open_review(a.job,a.stage,save=a.save)
    if name == "camera-check":
        from scripts.reference.projection import report
        return report(a.job,a.details)
    if name == "movement-between":
        from .review.movement import inspect_motion
        return inspect_motion(a.job, dict(tests=a.test, steps=a.steps))
    if name == "movement-bands":
        from .review.movement import check_bands
        return check_bands(a.job)
    if name == "movement-check":
        from .review.movement_check import precheck
        return precheck(a.job,folds=a.folds,panels=a.panel,hip_reference=a.hip_reference)
    if name == "movement":
        from .review.movement import deliver_model
        return deliver_model(a.job, a.before, a.face_before, keep_width=a.keep_width, check_socket=a.check_socket,
                             ribbon=a.ribbon, lid_before=a.lid_before, earlier_depth=a.earlier_depth, origin_portrait=a.origin_portrait)
    if name == "gaze-batch":
        from .review.gaze import batch
        return batch(a.manifest)
    if name == "gaze":
        from .review.gaze import check
        return check(a.asset, a.settings)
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
