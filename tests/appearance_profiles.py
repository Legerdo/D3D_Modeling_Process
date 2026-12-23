"""실제 기준 사본에서 스타일과 전신 변위·본·표정을 검사한다. 인물별 외관 승인은 하지 않는다."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bpy
import numpy as np
from scripts.base import ROOT, next_folder, safe, write
from scripts.appearance import shape, contract
from scripts.bases.sections import topology
from scripts.bases.tune import contacts


def points(ob):
    return np.array([v.co[:] for v in ob.data.vertices])


def test_base(base, style, adjust=False):
    bpy.ops.wm.open_mainfile(
        filepath=str(ROOT / "bases" / base / "base.blend"), use_scripts=False, load_ui=False
    )
    obj = bpy.data.objects["Base"]
    rig = bpy.data.objects["RIG"]
    pre = points(obj)
    before = {b.name: np.array([b.head_local[:], b.tail_local[:]]) for b in rig.data.bones}
    config = contract.defaults()
    config["style"] = style
    if adjust:
        config["fit"]["measures"] = {"shoulder-dist": 0.25, "waist-circ": -0.1}
    result = shape.apply(obj, rig, config)
    delta, shift = shape.offsets(config)
    raw = points(obj)
    faces = np.array([p.vertices[:] for p in obj.data.polygons])
    if style == "realistic":
        assert np.allclose(raw, pre + delta, atol=1e-6)
    else:
        head = shape.face_field(pre, delta)
        band, transfer = shape.neck_falloff(pre, delta, faces)
        assert np.allclose(raw, pre + transfer(head(pre)), atol=1e-6)
        main = np.array(
            [obj.vertex_groups[max(v.groups, key=lambda g: g.weight).group].name for v in obj.data.vertices]
        )
        outside = ~np.isin(main, ["head", "neck_01"])
        result["protected_boundary"] = int((outside & np.any(delta != 0, axis=1)).sum())
        result["torso_max_mm"] = float(np.linalg.norm(raw[outside] - pre[outside], axis=1).max() * 1000)
        assert result["protected_boundary"] == 91 and result["torso_max_mm"] == 0.0
        assert not np.any((raw - pre)[~np.any(delta != 0, axis=1)])
        bridge = faces[band[faces].any(1)]

        def normals(pts):
            a, b, c, d = pts[bridge].transpose(1, 0, 2)
            return np.cross(c - a, d - b)

        orig, changed = normals(pre), normals(raw)
        assert np.all((orig * changed).sum(axis=1) > 0)
        area = np.linalg.norm(changed, axis=1) / np.linalg.norm(orig, axis=1)
        result["transition_area"] = [float(area.min()), float(area.max())]
    assert np.allclose(
        [np.array([b.head_local[:], b.tail_local[:]]) - before[b.name] for b in rig.data.bones],
        [shift[b.name] for b in rig.data.bones],
        atol=1e-6,
    )
    if adjust:
        assert (
            abs((rig.data.bones["upperarm_l"].head_local.x - before["upperarm_l"][0, 0]) - 0.006225) < 1.0e-6
        )
    elif style == "realistic":
        assert np.max(abs(raw - pre)) < 1.0e-6
    else:
        assert (
            np.max(abs(raw - pre)) > 0.001
            and np.max(abs((raw - pre)[pre[:, 2] < 0.65 * pre[:, 2].max()])) < 1e-6
        )
    assert topology(faces) == shape.catalog()["topology"]
    result.update(id=base, style=style, crossings={}, travel_mm={})
    result["crossings"]["neutral"] = len(contacts(raw, faces))
    patch = faces[(raw[faces, 2].max(axis=1) > 0.75 * raw[:, 2].max())]
    variants = [
        patch,
        np.vstack((patch[:, [0, 1, 2]], patch[:, [0, 2, 3]])),
        np.vstack((patch[:, [0, 1, 3]], patch[:, [1, 2, 3]])),
    ]
    change_by_key = {}
    result["crossings"]["head"] = max(len(contacts(raw, f)) for f in variants)
    for block in obj.data.shape_keys.key_blocks[1:]:
        if block.name not in ("Blink_L", "Blink_R", "Smile", "JawOpen"):
            continue
        change = np.array([v.co[:] for v in block.data]) - raw
        change_by_key[block.name] = change
        assert np.linalg.norm(change, axis=1).max() > 1e-4
        result["travel_mm"][block.name] = float(1000 * np.linalg.norm(change, axis=1).max())
        for ratio in (0.25, 0.5, 0.75, 1.0):
            result["crossings"][block.name + str(ratio)] = max(
                len(contacts(raw + ratio * change, f)) for f in variants
            )
    combo = raw + 0.5 * (change_by_key["JawOpen"] + change_by_key["Smile"])
    result["crossings"]["mixed"] = max(len(contacts(combo, f)) for f in variants)
    print("STYLE", base, style, result["crossings"], flush=True)
    return result


if __name__ == "__main__":
    assert bpy.app.background
    out = next_folder(safe(ROOT, "projects/_checks/appearance"), "styles-")
    jobs = [
        test_base(base, style)
        for base in ("human_female", "human_male", "human_child")
        for style in ("anime", "semi_real", "realistic")
    ]
    jobs.append(test_base("human_female", "realistic", True))
    write(out / "result.json", jobs)
    print(out, flush=True)
    assert not any(any(j["crossings"].values()) for j in jobs), "기준 변형에서 교차 발견"
