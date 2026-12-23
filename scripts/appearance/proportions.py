"""두상 단계에서 선택 소체와 관절의 배치를 별도 Blender로 읽는다. 편집본은 저장하지 않는다."""

from pathlib import Path
import os
import sys
import subprocess

sys.dont_write_bytecode = True
if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.base import ROOT, need, safe, sha, read, write, digest, job
from scripts.bases.library import SELECTED
from scripts.appearance import shape


def check(folder, d):
    data = read(d, "proportions.json")
    cfg = read(folder, "appearance.json")
    need(
        data["candidate"] == sha(d / "candidate.blend")
        and data["profile"] == digest([cfg["style"], cfg["fit"]]),
        "비례 기록과 두상 단계의 파일·설정 불일치",
    )
    return [d / "proportions.json", safe(d, "proportions.html", file=True)]


def run(folder, d):
    from scripts.environment import blender

    args = [
        blender(),
        "--background",
        "--factory-startup",
        "--disable-autoexec",
        "-t",
        "4",
        "--python-exit-code",
        "2",
        "-P",
        str(Path(__file__).resolve()),
        "--",
        folder.name,
        d.relative_to(folder).as_posix(),
    ]
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP")}
    with (d / "proportions.log").open("xb") as log:
        rc = subprocess.run(
            args, cwd=ROOT, timeout=240, env=env, stdout=log, stderr=subprocess.STDOUT
        ).returncode
    need(not rc, "두상 단계의 기준형·비례 검사 실패 " + str(d / "proportions.log"))
    check(folder, d)
    print("전신의 키·관절·목과 머리 비례 확인", d / "proportions.html")


def measure(folder, d):
    import bpy
    import numpy as np
    from scripts.appearance.display import top, table, esc
    from scripts.appearance.sections import contour

    cfg = read(folder, "appearance.json")
    chosen = read(folder, SELECTED)
    native = safe(d, "candidate.blend", file=True)
    bpy.ops.wm.open_mainfile(filepath=str(native), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    obj = scene.objects[chosen["part"]]
    key = digest([cfg["style"], cfg["fit"]])
    if shape.active(cfg):
        need(
            obj.get("d3d_shape") == key and obj.get("d3d_fitted") == key,
            "두상 단계에서 scripts.appearance.shape.attach로 잠근 설정을 적용하세요.",
        )
        need(not cfg["fit"]["normal_zones"] or obj.data.has_custom_normals, "사용자 지정 법선이 없습니다.")
    mesh = obj.data
    rig = next((o for o in scene.objects if o.type == "ARMATURE"), None)
    points = np.array([(obj.matrix_world @ v.co)[:] for v in mesh.vertices])
    low, high = points.min(0), points.max(0)
    height = high[2] - low[2]
    need(height > 1.0e-6, "소체 높이 소실")
    important = (
        "head",
        "neck_01",
        "clavicle_l",
        "clavicle_r",
        "upperarm_l",
        "upperarm_r",
        "pelvis",
        "thigh_l",
        "thigh_r",
        "hand_l",
        "hand_r",
        "foot_l",
        "foot_r",
        "ball_l",
        "ball_r",
    )
    joints = {}
    if rig:
        for b in rig.data.bones:
            if b.name in important:
                joints[b.name] = [(rig.matrix_world @ p)[:] for p in (b.head_local, b.tail_local)]
    observed = dict(height_m=float(height), bounds_m=[low.tolist(), high.tolist()], anchors_m=joints)
    if "head" in joints:
        h = high[2] - joints["head"][0][2]
        if h > 0:
            observed["height_per_head_joint"] = float(height / h)
    if "neck_01" in joints:
        center = np.mean(joints["neck_01"], axis=0)
        tri = np.array([t.vertices[:] for t in mesh.loop_triangles])
        try:
            observed["neck"] = contour(points[:, [0, 2, 1]] * [1, 1, -1], tri, center[[0, 2, 1]] * [1, 1, -1])
        except ValueError as e:
            observed["neck"] = dict(unavailable=str(e))
    record = dict(
        candidate=sha(native),
        profile=key,
        part=obj.name,
        style=cfg["style"],
        local_retention=dict(obj.get("d3d_expression_retained", {})),
        **observed,
    )
    write(d / "proportions.json", record)
    html = [
        top("두상 단계 · 전신 비례", chosen["model"]["id"] + " / " + cfg["style"]),
        "<p>휴식 자세의 기준 소체입니다. 회색 외곽과 녹색 관절을 원화의 자세·배율과 대조하고 손발, 목, 어깨와 골반 높이를 확인하세요.</p>",
    ]
    # 두 방향에 같은 배율을 고정한다. 면을 채우지 않고 각 높이의 외곽 범위만 표시한다.
    html.append('<div class="pairs">')
    for axis, label in ((0, "정면"), (1, "측면")):
        scale = 370 / max(height, float(np.max(high - low)))

        def xy(p, axis=axis, scale=scale):
            return (200 + (p[axis] - (low[axis] + high[axis]) / 2) * scale, 390 - (p[2] - low[2]) * scale)

        html.append(
            "<figure><figcaption>"
            + label
            + '</figcaption><svg width="100%" viewBox="0 0 400 410" aria-label="'
            + label
            + '">'
        )
        for y in np.linspace(low[2], high[2], 190):
            row = points[abs(points[:, 2] - y) < height / 190]
            if len(row):
                x1, v = xy(row[row[:, axis].argmin()])
                x2, _ = xy(row[row[:, axis].argmax()])
                for x in (x1, x2):
                    html.append(f'<circle cx="{x:.2f}" cy="{v:.2f}" r="1.1" fill="#506272"/>')
        for name, (a, b) in joints.items():
            x, y = xy(a)
            u, v = xy(b)
            html.append(
                f'<path d="M{x:.2f} {y:.2f}L{u:.2f} {v:.2f}" stroke="#0b7563" stroke-width="2"><title>{esc(name)}</title></path>'
            )
        html.append("</svg></figure>")
    html.append("</div>")
    values = [
        ["소체 높이", f"{height * 1000:.2f} mm"],
        ["본체 폭 / 깊이", " / ".join(f"{x * 1000:.2f} mm" for x in (high - low)[:2])],
    ]
    if "height_per_head_joint" in observed:
        values.append(
            [
                "키 ÷ 머리 관절에서 정수리까지의 높이",
                f"{observed['height_per_head_joint']:.2f} (턱 기준 등신과 구분)",
            ]
        )
    if "neck" in observed:
        neck = observed["neck"]
        values.append(
            [
                "목 단면 가로 / 깊이 / 둘레",
                neck.get("unavailable")
                or " / ".join(f"{x:.2f} mm" for x in [*neck["widths_mm"][:2], neck["perimeter_mm"]]),
            ]
        )
    html.append(table(["측정 위치", "값"], values))
    if joints:
        html.append(
            table(
                ["관절 시작점", "X (mm)", "Y (mm)", "Z (mm)"],
                [[name, *[round(x * 1000, 2) for x in a]] for name, (a, b) in joints.items()],
            )
        )
    else:
        html.append("<p>대응하는 인체 관절을 확인할 수 없습니다. 소체의 외곽과 높이만 표시합니다.</p>")
    html.append('<p><a href="proportions.json">원자료와 표정별 국소 보정</a></p></main></body></html>')
    write(d / "proportions.html", "".join(html))


if __name__ == "__main__":
    import bpy

    need(bpy.app.background and not bpy.data.filepath, "비어 있는 백그라운드 장면에서 실행하세요.")
    name, rel = sys.argv[sys.argv.index("--") + 1 :]
    folder = job(name)
    measure(folder, safe(folder, rel))
