"""실제 CLI와 Blender에서 판독할 후보를 만든다. 관찰·선발·작품 승인은 생성하지 않는다."""

import argparse
import json
import shutil
import sys

sys.dont_write_bytecode = True
from base_smoke import setup, silhouette, command, static_job
from scripts.base import ROOT, read, write
from scripts.appearance.runtime import selected
from PIL import Image, ImageDraw
import numpy as np


def engine(root):
    directory, _ = selected()
    dest = root / "runtime/appearance-engine"
    shutil.copytree(directory, dest / directory.name)
    shutil.copyfile(directory.parent / "current.json", dest / "current.json")


def face(root):
    folder = static_job(root, silhouette(root), compare_face=True)
    result = command(root, "status", folder.name, expected=1)
    assert "candidate generate" in result
    command(root, "build", folder.name, expected=2)
    return folder, ["--part", "head"]


def ornament(root):
    # 정면에서는 같은 폭으로 보이지만 사선으로 돌리면 두께 차이가 분명한 장식이다.
    tile = Image.new("RGBA", (256, 256))
    ImageDraw.Draw(tile).rectangle((96, 64, 159, 191), fill="#28847d")
    path = root.parent / "oval.png"
    tile.save(path)
    result = json.loads(command(root, "init", "Pendant", str(path), "--kind", "prop"))
    folder = root / result["job"]
    plan = read(folder, "plan.json")
    assert plan["candidates"]["face"] is False
    plan.update(
        scope="단일 투영에서 장식의 장착 고리를 고정하고 횡단면을 비교한다.",
        primary="front",
        scale_note="정면 1 cm/px",
        sources_note="독립 정면 실루엣",
    )
    plan["views"] = [
        dict(
            id="front",
            image=1,
            crop=[0, 0, 256, 256],
            direction="front",
            pose="rest",
            mask={"mode": "alpha"},
            show=[],
            hide=[],
            restore=[],
            landmarks=[],
            note="좌우 폭과 끝단 위치",
            camera=dict(yaw=0, elevation=0, span_m=2.56, target_m=[0, 0, 1], distance_m=None),
        )
    ]
    plan["stages"] = [plan["stages"][0], plan["stages"][-1]]
    for s in plan["stages"]:
        s["views"] = ["front"]
    plan["stages"][0]["parts"] = [dict(id="Barrel", group="Jewels", role="단면 가공용 장식")]
    plan["quality"].update(
        author="기술 시험",
        audit_mode="recheck",
        audit_note="실루엣 시편의 제작자 재검토",
        sources=[dict(image=1, role="structure", use="폭과 길이", exclude="두께와 광택")],
        alignment_note="단일 도면",
        surface_note="한 부품의 연속 표면",
        fit_note="별도 장착품 없음",
        details=[
            dict(
                id="width",
                stage="form",
                view="front",
                focus="위와 아래의 가로 폭 유지",
                box=[72, 50, 112, 160],
                spans=[dict(id="cuts", axis="x", offsets=[40, 95], max_error_px=2)],
            )
        ],
    )
    write(folder / "plan.json", plan, replace=True)
    write(
        folder / "source/form.py",
        """def build(ctx):
    rows = [(.36 + 1.28*i/12, 0, 0, .32, .17 + .08*(1-((i-6)/6)**2)) for i in range(13)]
    ctx.loft("Barrel", rows, "#28847d", n=24)

def finish(ctx):
    ctx.objects["Barrel"]["checked"] = True
""",
    )
    cfg = read(folder, "appearance.json")
    cfg["size"] = 320
    write(folder / "appearance.json", cfg, replace=True)
    write(folder / "mount.json", dict(fixed=[*range(24), 312]))
    command(root, "prepare", folder.name)
    command(root, "lock", folder.name, "--observed", "단일 독립 정면의 폭과 장식 위치를 고정")
    return folder, [
        "--part",
        "stone",
        "--object",
        "Barrel",
        "--profile",
        "ornament",
        "--settings",
        "mount.json",
        "--reason",
        "정면 폭과 접합을 두고 깊이를 늘려 납작한 인상을 교정",
    ]


def finger(root):
    from strain_fixture import prepare

    path = root.parent / "finger.png"
    tile = Image.new("RGBA", (256, 256))
    for x in (80, 176):
        ImageDraw.Draw(tile).rectangle((x - 23, 60, x + 22, 195), fill="#30758b")
    tile.save(path)
    folder = prepare(root, "Digits", path)
    # 가동 패치의 가운데만 앞으로 굽힌다. 기준 카메라의 정면 실루엣은 유지된다.
    path = folder / "source/assembly.py"
    body = path.read_text("utf8").replace(".23*sin(tau*i/24)", ".23*sin(tau*i/24)+.08*sin(tau*j/16)")
    write(path, body, replace=True)
    command(root, "lock", folder.name, "--observed", "두 가동 부품의 전면 폭과 간격을 확인한 시험")
    write(folder / "digit.json", dict(vertices=list(range(24, 216)) + [217], fixed=[*range(24, 48)]))
    return folder, [
        "--part",
        "digit",
        "--object",
        "Left",
        "--profile",
        "finger",
        "--settings",
        "digit.json",
        "--reason",
        "검지 대리면의 휜 중심선과 끝으로 가는 굵기를 비교",
    ]


def paired(root, folder):
    """1 m hm08 시험에서 한쪽 손가락 섬을 골라 이미 비교한 두상과 같은 메시에서 검증한다."""
    with np.load(folder / "candidates/head/r0001/surfaces.npz", allow_pickle=False) as archive:
        matrix = archive["matrix"]
        points = archive["cand_01"] @ matrix[:3, :3].T + matrix[:3, 3]
        edges = archive["edges"]
        locked = archive["gain"] == 0
    axis = np.array([1.0, -0.5, -0.7])
    dist = points @ (axis / np.linalg.norm(axis))
    dist[points[:, 0] < 0.22] = -1
    remaining = set(np.flatnonzero(dist >= dist.max() - 0.035))
    adjacency = [set() for _ in points]
    for a, b in edges:
        adjacency[a].add(b)
        adjacency[b].add(a)
    islands = []
    while remaining:
        stack = [remaining.pop()]
        group = []
        while stack:
            index = stack.pop()
            group.append(index)
            others = adjacency[index] & remaining
            remaining -= others
            stack.extend(others)
        if len(group) > 10:
            islands.append(group)
    finger = sorted(islands, key=lambda group: points[group, 1].mean())[2]
    assert len(finger) == 264 and locked[finger].all()
    _, _, basis = np.linalg.svd(points[finger] - points[finger].mean(0), full_matrices=False)
    up = basis[0] * -np.sign(basis[0, 2])
    write(folder / "digit.json", dict(vertices=sorted(map(int, finger)), up=up.tolist(), front=[-1, 0, 0]))
    print(
        command(
            root,
            "candidate",
            "generate",
            folder.name,
            "--part",
            "fingerL",
            "--object",
            "BodyBase",
            "--profile",
            "finger",
            "--settings",
            "digit.json",
            "--reason",
            "같은 소체의 손가락만 바꿔 인접점 보호 확인",
        )
    )
    d = folder / "candidates/fingerL/r0001"
    assert not list(d.glob("V*/pose_*.png")), "손가락에 얼굴 표정이 촬영됐습니다."
    with np.load(d / "surfaces.npz", allow_pickle=False) as archive:
        for k in read(d, "samples.json")["cards"]:
            keep = archive["gain"] == 0
            assert np.array_equal(archive[k][keep], archive["cand_01"][keep])
            assert not np.any(~locked & ~keep)
    for photo in d.glob("V*/flat_*.png"):
        with Image.open(photo) as im:
            x0, y0, x1, y1 = im.getchannel("A").getbbox()
            assert 0 < x0 < x1 < im.width and 0 < y0 < y1 < im.height, photo
    print("손가락 접합부 보존과 무조명 검사", d.relative_to(ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=("face", "finger", "ornament", "paired"))
    parser.add_argument("--engine", action="store_true")
    args = parser.parse_args()
    root = setup(keep=True)
    if args.engine:
        engine(root)
    folder, options = {"face": face, "paired": face, "finger": finger, "ornament": ornament}[args.case](root)
    print(command(root, "candidate", "generate", folder.name, *options))
    reg = read(folder, "candidates/" + options[1] + "/registry.json")
    d = folder / "candidates" / options[1] / reg["rounds"][-1]["round"]
    cards = read(d, "samples.json")["cards"]
    assert len({card["geometry"] for card in cards.values()}) == 4
    assert len({card["proxy"] for card in cards.values()}) == 1
    assert not (d / "comparison.html").exists()
    assert not (d / "observation.json").exists()
    command(
        root,
        "candidate",
        "select",
        folder.name,
        "--part",
        options[1],
        "--id",
        "cand_01",
        "--reason",
        "관찰 전 거부 동작을 확인한다.",
        expected=2,
    )
    print("검토 대기", (d / "inspection.html").relative_to(ROOT))
    if args.case == "paired":
        paired(root, folder)


if __name__ == "__main__":
    main()
