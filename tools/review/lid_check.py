"""마지막 조립에서 안와 외곽의 감기와 상하 추종만 바꾼 경우를 재생하고 검증한다."""
import numpy as np

from scripts.appearance import motion
from scripts.appearance.glb import GLB
from scripts.base import need, read, safe, sha
from scripts.fullbody import eye_part
from tools.geometry.ocular_rig import lid_falloff
from . import assets, face_section, face_sweep
from .iris_track import _posed

LIMIT = .001  # mm


def options(lid_before, face_before, earlier_depth, keep_width, check_socket):
    if earlier_depth:
        need(lid_before and face_before and lid_before != face_before,
             "볼을 고치기 전과 눈꺼풀을 고치기 전의 다른 두 인계를 지정하세요.")
    if lid_before is not None:
        need(lid_before and not keep_width and not check_socket,
             "눈꺼풀 단독 수선과 안면 깊이·윤곽선 조정을 구분하세요.")
    return face_before or lid_before


def envelope(home, before, after, center, radius, edges, grid=None):
    """이전 키와 중립으로 정답을 재계산한다. 이동량이 작은 것만으로 통과시키지 않는다."""
    need(after.shape == home.shape and np.isfinite(after).all(), "눈꺼풀 보정 키가 비었거나 변경됐습니다.")
    expected = lid_falloff(home, before, center, radius, edges, grid)
    inner = grid["inner"] * grid["width"] if grid else 960
    edge = grid["border"] * grid["width"] if grid else 3200
    error = float(np.max(np.abs(expected - after)) * 1000.)
    original = float(np.max(np.abs(before[:inner] - after[:inner])) * 1000.)
    boundary = float(np.max(np.abs(after[edge:] - home[edge:])) * 1000.)
    need(max(error, original, boundary) < LIMIT, "안와 안단, 피부 경계 또는 지정한 감기 곡선이 달라졌습니다.")
    return error


def compare_keys(side, old, new, m0, m1, cfg, control, transition, grid=None):
    name = eye_part(cfg,side)
    sign = 1. if side == "L" else -1.
    # GLB는 위가 Y이고 정면이 +Z다. 계산은 미터 단위다.
    center = np.array([sign * cfg["c"][0], cfg["z"], cfg["c"][1]]) / 1000.
    keys = control["lids"][name][side]

    def shape(g, tab, weights):
        pts = np.vstack([g.sample(p, weights, normals=False)[0] for p in g.parts[name]])
        result = face_section.fixed_vertices(pts * 1000., tab[name + "__vertex"]) / 1000.
        if grid:
            result=result[grid["start"]:grid["start"]+grid["rows"]*grid["width"]]
        return result

    home = shape(old, m0, {})
    errors = {}
    for label in [*keys["blink"], keys["up"], keys["down"]]:
        a = shape(old, m0, {label: 1.})
        b = shape(new, m1, {label: 1.})
        errors[label] = envelope(home, a, b, center, cfg["r"] / 1000., transition,grid)
    return errors


def rest_shape(old, new):
    need(old.parts.keys() == new.parts.keys(), "부품 구성이 달라졌습니다.")
    largest = 0.
    for part in old.parts:
        a, fa = old.surface(part)
        b, fb = new.surface(part)
        need(a.shape == b.shape and len(a) and np.array_equal(fa, fb),
             "중립 메시의 삼각형 또는 정점 순서가 달라졌습니다. " + part)
        difference = float(np.max(np.abs(a - b)) * 1000.)
        need(difference < LIMIT, "중립 정점이 이동했습니다. " + part)
        largest = max(largest, difference)
    return largest


def protected_rows(plan, name, length):
    result=np.ones(length,dtype=bool)
    integrated=plan.get('integration')
    if not integrated:
        need(length==4320,"기존 감기 단면 수가 다릅니다.")
        result[960:]=False
    else:
        for row in integrated['eyelids'].values():
            if row['part']!=name:continue
            lo=row['start']+row['inner']*row['width']
            hi=row['start']+row['rows']*row['width']
            need(0<lo<hi<=length,"등록된 눈꺼풀 바깥의 정점")
            result[lo:hi]=False
    need(result.any() and not result.all(),"보호 영역·변경 영역 누락")
    return result


def pose_delta(old, new, m0, m1, plan, cfg):
    poses, _ = face_sweep.settings(old, plan)
    current, _ = face_sweep.settings(new, plan)
    need(poses.keys() == current.keys() and {"neutral", "closed", "wink", "winkOther"} <= poses.keys(),
         "전후 표정의 감기와 양 윙크를 확인하세요.")
    sides = {eye_part(cfg,s) for s in ("L", "R")}
    parts = set(cfg["faceparts"]) | set(plan["gaze"]["skin"])
    need(sides <= parts, "양쪽 눈꺼풀을 피부 대장에 등록하세요.")
    out = {}
    for label, earlier in poses.items():
        after = current[label]
        need(earlier.get("rotations") == after.get("rotations"), "눈과 얼굴의 회전 지시가 다릅니다. " + label)
        u = motion.state(old, earlier)
        v = motion.state(new, after)
        peak = change = 0.
        for name in sorted(parts):
            a = _posed(old, name, *u)
            b = _posed(new, name, *v)
            need(a.shape == b.shape and np.isfinite([a, b]).all(), "표정별 정점 대응 오류 " + name)
            if name in sides:
                a = face_section.fixed_vertices(a, m0[name + "__vertex"])
                b = face_section.fixed_vertices(b, m1[name + "__vertex"])
                protect = protected_rows(plan,name,len(a))
                need(a.shape==b.shape,"분리 전 정점 수 불일치")
                change = max(change, float(np.max(np.abs(b[~protect] - a[~protect]))))
                a, b = a[protect], b[protect]
            peak = max(peak, float(np.max(np.abs(a - b))))
        need(peak < LIMIT, "눈매 안쪽 또는 다른 얼굴 부품이 변경됐습니다. " + label)
        out[label] = dict(protected_mm=peak, lid_mm=change)
    need(out["neutral"]["lid_mm"] < LIMIT and out["closed"]["lid_mm"] > LIMIT,
         "감기 보정 전후의 중립과 닫힘을 구분할 수 없습니다.")
    return out


def compare(folder, capture, prior_id, current, active, scan, original, photo, *, earlier_depth=False):
    # 볼을 먼저 고쳤다면 사진 비교의 시작점과 눈꺼풀 고정 검사의 시작점이 다르다.
    selected = face_section.source(folder, capture, prior_id)
    base, prior_plan, old_capture, file = assets.delivery(prior_id)
    need(file == selected and current.sha == scan["asset"], "눈꺼풀 직전 인계 또는 현재 검토 지문 오류")
    table = safe(old_capture, "appearance/mapping.npz", file=True)
    need(read(base, "delivery.json")["files"][table.relative_to(base).as_posix()] == sha(table),
         "이전 눈꺼풀 정점 대응표가 달라졌습니다.")
    plan = read(folder, "plan.json")
    cfg = read(folder, "source/optics.json")
    need(prior_plan["gaze"] == plan["gaze"] and read(base, "source/optics.json") == cfg
         and read(base, "appearance.json")["cheek"] == read(folder, "appearance.json")["cheek"],
         "같은 시선, 피부, 입술 기준으로 비교하세요.")
    old = GLB(file)
    rest = rest_shape(old, current)
    first = face_sweep.lid_report(base, old, table)
    last = scan["eyelids"]
    need(set(first) == set(last) == {"L", "R"}, "양안의 감기·시선 추종 키가 필요합니다.")
    errors = {}
    with np.load(table, allow_pickle=False) as m0, np.load(active, allow_pickle=False) as m1:
        for side in ("L", "R"):
            edges = last[side]["transition"]
            need(edges and not first[side]["transition"], "최초 외곽 감기 수선의 두 인계를 지정하세요.")
            need(first[side].get("grid")==last[side].get("grid"),"다른 안검 격자")
            errors[side] = compare_keys(side, old, current, m0, m1, cfg, plan["gaze"], edges, last[side].get("grid"))
        delta = pose_delta(old, current, m0, m1, plan, cfg)
    need(delta.keys() == scan["poses"].keys(), "검토실의 표정 수가 다릅니다.")

    def largest(items):
        return max(row["outer_mm"] for eye in items.values() for row in eye["keys"].values())

    result = dict(prior=old.sha, current=current.sha, source=sha(photo), tolerance_mm=LIMIT,
                  parts=len(old.parts), rest_mm=rest, before_mm=largest(first), after_mm=largest(last),
                  key_error_mm=errors, poses=delta)
    need(result["before_mm"] > LIMIT > result["after_mm"], "안와 바깥 등록 영역의 감기 변위를 확인하세요.")
    if earlier_depth:
        # 이전 두 인계의 실제 GLB를 다시 계산한다. 현재 눈꺼풀에 이 수치를 사용하지 않는다.
        prior = face_section.depth_delivery(folder, original, photo, old, table)
        need(prior["prior"] == result["source"] and prior["current"] == old.sha
             and prior["poses"].keys() == delta.keys(), "앞볼과 눈꺼풀의 중간 인계가 다릅니다.")
        result["earlier_depth"] = prior
    return result


def description(data):
    rows = data["poses"]
    peak = max(p["protected_mm"] for p in rows.values())
    heading = "<h3>눈꺼풀 수정 전후</h3>"
    body = (f'<p>표정 {len(rows)}개의 눈매 안쪽 등록 영역과 나머지 얼굴의 최대 위치 차이는 '
            f'{peak:.5f} mm입니다. 안와 바깥 등록 영역의 최대 이동량은 '
            f'{data["before_mm"]:.2f} mm에서 {data["after_mm"]:.2f} mm로 줄었습니다. '
            f'중립은 {data["parts"]}개 부품의 삼각형과 정점 위치를 대조했습니다.</p>')
    if data.get("earlier_depth"):
        poses = data["earlier_depth"]["poses"]
        width = max(p["lateral_mm"] for p in poses.values())
        chin = max(p["lower_mm"] for p in poses.values())
        body += (f'<p>앞볼을 먼저 다듬었던 단계에서도 {len(poses)}개 표정을 다시 확인했습니다. '
                 f'가로 방향 최대 차이는 {width:.5f} mm, 입선 아래 최대 차이는 {chin:.5f} mm입니다. '
                 '아래 사진은 볼 수정 전과 현재를 비교합니다.</p>')
    return heading + body
