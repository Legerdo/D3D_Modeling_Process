"""초기 설치와 도움말은 Blender, NumPy, Pillow 없이도 열려야 한다."""

PROFILES = {
    "face": ("cheek", "socket"),
    "finger": ("straighten", "taper"),
    "ornament": ("width", "depth"),
    "surface": ("smooth", "depth"),
}
AXES = ("cheek", "socket", "width", "depth", "taper", "straighten", "smooth", "field")
CURVE_AXES = ("cheek_curve", "lip_support")
FACE_AXES = ("lip_arc", "oral_depth", "cheek_roll", "jaw_width", "chin_plane") + CURVE_AXES
CLAY = (45, 0, -45, -90, 90, -30, 30, -60, 60, -135, 135, 180)
FLAT = (0, -45, 45, -90, 90)


def arguments(sub):
    p = sub.add_parser("candidate", help="얼굴 기본 선발과 부위별 조형 교정", allow_abbrev=False)
    commands = p.add_subparsers(dest="command", required=True)
    for key, hint in [
        ("generate", "공통 초안과 네 안을 촬영"),
        ("compare", "비교 화면과 다음 작업 확인"),
        ("observe", "첫인상을 고정한 뒤 계측 공개"),
        ("select", "본 조형 시작점 선발"),
        ("hold", "모든 안 보류"),
        ("expand", "교정 방향에 따라 후보 추가"),
        ("swap", "기존 선발본 교체"),
        ("status", "부위별 차수와 상태 확인"),
    ]:
        q = commands.add_parser(key, help=hint, allow_abbrev=False)
        q.add_argument("job")
        if key != "status":
            q.add_argument("--part", default="head", help="후보 대장의 대상 ID")
        if key == "generate":
            q.add_argument("--reuse", action="store_true",
                           help="등록 근거·조형 소스·도구가 모두 같으면 최근 선발을 재사용")
            q.add_argument("--object", help="계획에 등록한 실제 메시 ID")
            q.add_argument("--profile", choices=tuple(PROFILES), help="부위의 조형 방법")
            q.add_argument("--settings", help="영역, 고정점과 구조 축을 담은 작업 폴더 기준 JSON")
            q.add_argument("--reason", help="사용자가 지적한 형태 또는 반복된 조형 문제")
            q.add_argument(
                "--restart", action="store_true", help="초안이 바뀌면 이전 차수를 보존하고 새로 시작"
            )
        if key == "expand":
            strategy = q.add_mutually_exclusive_group(required=True)
            strategy.add_argument("--axis", choices=AXES + FACE_AXES)
            strategy.add_argument("--options", help="작업 기준 JSON의 추가 해석 배열. 여러 축 조합 가능")
            q.add_argument("--amount", type=float, help="단일 축의 부호 있는 강도, -1~1")
            q.add_argument("--count", type=int, default=1)
            q.add_argument("--directive", required=True, help="변형 의도와 보호할 특징")
            q.add_argument("--field", help="field 축에 사용할 작업 상대 JSON")
        if key in ("select", "hold", "swap"):
            q.add_argument("--reason", required=True)
            if key != "hold":
                q.add_argument("--id", required=True, help="예: cand_03")
